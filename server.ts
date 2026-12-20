import "dotenv/config";
import crypto from "node:crypto";
import path from "node:path";
import { fileURLToPath } from "node:url";
import express, { Request, Response, NextFunction } from "express";
import cors from "cors";
import multer from "multer";
import bcrypt from "bcryptjs";
import jwt from "jsonwebtoken";
import {
  buildExtractiveAnswer,
  chunkDocumentPages,
  classifyDocument,
  computeEmbedding,
  computeTfIdfVectors,
  cosineSimMap,
  cosineSimVector,
  extractDocumentText,
  extractKeywords,
  extractTopics,
  meanVector,
  RetrievedSource,
} from "./src/nlp.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.basename(__dirname) === "dist" ? path.resolve(__dirname, "..") : __dirname;

const PORT = Number(process.env.PORT || 3000);
const JWT_SECRET = process.env.JWT_SECRET || crypto.randomBytes(32).toString("hex");
const ALLOWED_EXTENSIONS = new Set([".pdf", ".docx", ".txt"]);
const MAX_FILE_SIZE = 10 * 1024 * 1024;

type ProcessingStatus = "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";

interface UserRecord {
  id: number;
  username: string;
  email: string;
  passwordHash: string;
  role: "USER" | "ADMIN";
  createdAt: string;
}

interface ChunkRecord {
  id: number;
  documentId: number;
  chunkIndex: number;
  content: string;
  pageNumber: number | null;
  embedding: number[] | null;
  createdAt: string;
}

interface DocumentRecord {
  id: number;
  userId: number;
  title: string;
  fileName: string;
  fileBuffer: Buffer;
  fileType: string;
  fileSize: number;
  processingStatus: ProcessingStatus;
  extractedText: string | null;
  uploadedAt: string;
}

interface SourceRef {
  source?: number;
  chunk_id: number;
  chunk_index: number;
  page_number: number | null;
  similarity_score: number;
  excerpt: string;
}

interface ChatMessageRecord {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources: SourceRef[];
  created_at: string;
}

interface ConversationRecord {
  id: number;
  userId: number;
  documentId: number;
  title: string;
  createdAt: string;
  updatedAt: string;
  messages: ChatMessageRecord[];
}

interface AuthedRequest extends Request {
  user?: UserRecord;
}

// In-memory store (mirrors the original Django models without requiring native SQLite or Python)
let nextUserId = 1;
let nextDocId = 1;
let nextChunkId = 1;
let nextConvId = 1;
let nextMsgId = 1;

const users = new Map<number, UserRecord>();
const documents = new Map<number, DocumentRecord>();
const chunksByDoc = new Map<number, ChunkRecord[]>();
const conversations = new Map<number, ConversationRecord>();

function serializeDocument(doc: DocumentRecord) {
  return {
    id: doc.id,
    title: doc.title,
    file: `/media/documents/user_${doc.userId}/${encodeURIComponent(doc.fileName)}`,
    file_type: doc.fileType,
    file_size: doc.fileSize,
    processing_status: doc.processingStatus,
    uploaded_at: doc.uploadedAt,
    total_chunks: (chunksByDoc.get(doc.id) || []).length,
  };
}

function serializeConversation(conv: ConversationRecord) {
  return {
    id: conv.id,
    document: conv.documentId,
    title: conv.title,
    created_at: conv.createdAt,
    updated_at: conv.updatedAt,
    messages: conv.messages,
  };
}

function signTokens(user: UserRecord) {
  const access = jwt.sign(
    { sub: user.id, username: user.username, type: "access" },
    JWT_SECRET,
    { expiresIn: "2h" }
  );
  const refresh = jwt.sign(
    { sub: user.id, username: user.username, type: "refresh" },
    JWT_SECRET,
    { expiresIn: "7d" }
  );
  return { access, refresh };
}

function requireAuth(req: AuthedRequest, res: Response, next: NextFunction) {
  const header = req.headers.authorization || "";
  if (!header.startsWith("Bearer ")) {
    return res.status(401).json({ detail: "Authentication credentials were not provided." });
  }
  const token = header.slice(7).trim();
  try {
    const payload = jwt.verify(token, JWT_SECRET) as { sub?: number; type?: string };
    if (payload.type !== "access" || typeof payload.sub !== "number") {
      return res.status(401).json({ detail: "Given token not valid for any token type." });
    }
    const user = users.get(payload.sub);
    if (!user) {
      return res.status(401).json({ detail: "User not found." });
    }
    req.user = user;
    return next();
  } catch {
    return res.status(401).json({ detail: "Token is invalid or expired." });
  }
}

function searchSimilarChunks(doc: DocumentRecord, query: string, topK = 3): RetrievedSource[] {
  if (!query || !query.trim()) {
    throw new Error("Search query cannot be empty.");
  }
  if (topK < 1 || topK > 20) {
    throw new Error("top_k must be between 1 and 20.");
  }
  const chunks = (chunksByDoc.get(doc.id) || []).filter((c) => Array.isArray(c.embedding));
  if (chunks.length === 0) {
    throw new Error("No embedded chunks found. Generate embeddings first.");
  }
  const queryVec = computeEmbedding(query);
  const scored = chunks
    .map((c) => ({
      chunk_id: c.id,
      chunk_index: c.chunkIndex,
      content: c.content,
      page_number: c.pageNumber,
      similarity_score: Number(cosineSimVector(queryVec, c.embedding!).toFixed(4)),
    }))
    .sort((a, b) => b.similarity_score - a.similarity_score);

  return scored.slice(0, topK);
}

async function generateRagAnswer(
  question: string,
  sources: RetrievedSource[],
  history: ChatMessageRecord[]
): Promise<string> {
  const ollamaBase = (process.env.OLLAMA_BASE_URL || "").trim().replace(/\/+$/, "");
  const ollamaModel = (process.env.OLLAMA_MODEL || "llama3.2:3b").trim();

  if (ollamaBase) {
    const context = sources
      .map(
        (item, i) =>
          `[Source ${i + 1} | Chunk ${item.chunk_index} | Page ${item.page_number ?? "N/A"}]\n${item.content}`
      )
      .join("\n\n");
    const historyText = history
      .slice(-8)
      .map((item) => `${item.role === "user" ? "USER" : "ASSISTANT"}: ${item.content.slice(0, 1200)}`)
      .join("\n");
    const prompt = `You are InsightAI, a careful research assistant.
Answer the user's question using ONLY the supplied document context.
If the context does not contain the answer, say that the document does not provide enough information.
Do not invent facts. Cite supporting sources inline as [Source 1], [Source 2].
Be clear and concise.

DOCUMENT CONTEXT:
${context}

RECENT CONVERSATION:
${historyText || "No previous messages."}

USER QUESTION:
${question}

ANSWER:`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
      const resp = await fetch(`${ollamaBase}/api/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: ollamaModel,
          prompt,
          stream: false,
          options: { temperature: 0.2 },
        }),
        signal: controller.signal,
      });
      if (resp.ok) {
        const data = (await resp.json()) as { response?: string };
        const answer = (data.response || "").trim();
        if (answer) return answer;
      }
    } catch {
      // Fall back to grounded extractive response when Ollama is unreachable
    } finally {
      clearTimeout(timer);
    }
  }

  return buildExtractiveAnswer(question, sources);
}

const app = express();
const allowedOrigins = (process.env.CORS_ALLOWED_ORIGINS || "")
  .split(",")
  .map((o) => o.trim())
  .filter(Boolean);

app.use(
  cors({
    origin: allowedOrigins.length > 0 ? allowedOrigins : true,
    credentials: true,
  })
);
app.use(express.json({ limit: "2mb" }));

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: MAX_FILE_SIZE },
});

app.get("/api/health", (_req, res) => {
  res.json({ status: "ok" });
});

// ---- Auth routes ----
app.post("/api/auth/register", async (req: Request, res: Response) => {
  const username = String(req.body?.username || "").trim();
  const email = String(req.body?.email || "").trim().toLowerCase();
  const password = String(req.body?.password || "");
  const passwordConfirm = String(req.body?.password_confirm || "");

  const errors: Record<string, string[]> = {};
  if (!username) errors.username = ["This field is required."];
  if (!email || !email.includes("@")) errors.email = ["Enter a valid email address."];
  if (!password || password.length < 6) {
    errors.password = ["Password must be at least 6 characters long."];
  }
  if (password !== passwordConfirm) {
    errors.password_confirm = ["Passwords do not match."];
  }

  for (const existing of users.values()) {
    if (existing.username.toLowerCase() === username.toLowerCase()) {
      errors.username = ["A user with that username already exists."];
    }
    if (existing.email.toLowerCase() === email) {
      errors.email = ["User with this email already exists."];
    }
  }

  if (Object.keys(errors).length > 0) {
    return res.status(400).json(errors);
  }

  const passwordHash = await bcrypt.hash(password, 10);
  const user: UserRecord = {
    id: nextUserId++,
    username,
    email,
    passwordHash,
    role: "USER",
    createdAt: new Date().toISOString(),
  };
  users.set(user.id, user);

  return res.status(201).json({
    id: user.id,
    username: user.username,
    email: user.email,
  });
});

app.post("/api/auth/login", async (req: Request, res: Response) => {
  const username = String(req.body?.username || "").trim();
  const password = String(req.body?.password || "");

  const user = Array.from(users.values()).find(
    (u) => u.username.toLowerCase() === username.toLowerCase()
  );
  if (!user) {
    return res.status(401).json({ detail: "No active account found with the given credentials." });
  }
  const match = await bcrypt.compare(password, user.passwordHash);
  if (!match) {
    return res.status(401).json({ detail: "No active account found with the given credentials." });
  }
  return res.json(signTokens(user));
});

app.post("/api/auth/token/refresh", (req: Request, res: Response) => {
  const refresh = String(req.body?.refresh || "");
  if (!refresh) {
    return res.status(400).json({ refresh: ["This field is required."] });
  }
  try {
    const payload = jwt.verify(refresh, JWT_SECRET) as { sub?: number; type?: string };
    if (payload.type !== "refresh" || typeof payload.sub !== "number") {
      return res.status(401).json({ detail: "Token is invalid or expired." });
    }
    const user = users.get(payload.sub);
    if (!user) {
      return res.status(401).json({ detail: "User not found." });
    }
    const access = jwt.sign(
      { sub: user.id, username: user.username, type: "access" },
      JWT_SECRET,
      { expiresIn: "2h" }
    );
    return res.json({ access });
  } catch {
    return res.status(401).json({ detail: "Token is invalid or expired." });
  }
});

// ---- Document routes ----
app.get("/api/documents", requireAuth, (req: AuthedRequest, res: Response) => {
  const owned = Array.from(documents.values())
    .filter((d) => d.userId === req.user!.id)
    .sort((a, b) => b.uploadedAt.localeCompare(a.uploadedAt));
  return res.json(owned.map(serializeDocument));
});

app.post(
  "/api/documents",
  requireAuth,
  (req: AuthedRequest, res: Response, next: NextFunction) => {
    upload.single("file")(req, res, (err: unknown) => {
      if (err) {
        return res.status(400).json({ file: ["File size cannot exceed 10 MB."] });
      }
      return next();
    });
  },
  (req: AuthedRequest, res: Response) => {
    const file = req.file;
    if (!file) {
      return res.status(400).json({ file: ["No file was submitted."] });
    }
    const ext = path.extname(file.originalname).toLowerCase();
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      return res.status(400).json({ file: ["Only PDF, DOCX and TXT files are allowed."] });
    }
    if (file.size === 0) {
      return res.status(400).json({ file: ["Empty files are not allowed."] });
    }
    if (file.size > MAX_FILE_SIZE) {
      return res.status(400).json({ file: ["File size cannot exceed 10 MB."] });
    }

    const title =
      String(req.body?.title || "").trim() ||
      path.basename(file.originalname, ext) ||
      "Untitled document";

    const doc: DocumentRecord = {
      id: nextDocId++,
      userId: req.user!.id,
      title,
      fileName: file.originalname,
      fileBuffer: file.buffer,
      fileType: ext.replace(".", ""),
      fileSize: file.size,
      processingStatus: "PENDING",
      extractedText: null,
      uploadedAt: new Date().toISOString(),
    };
    documents.set(doc.id, doc);
    chunksByDoc.set(doc.id, []);
    return res.status(201).json(serializeDocument(doc));
  }
);

function getOwnedDocument(req: AuthedRequest, idParam: string | string[]): DocumentRecord | null {
  const raw = Array.isArray(idParam) ? idParam[0] : idParam;
  const id = Number(raw);
  const doc = documents.get(id);
  if (!doc || doc.userId !== req.user!.id) return null;
  return doc;
}

app.get("/api/documents/:pk", requireAuth, (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.pk);
  if (!doc) return res.status(404).json({ detail: "Not found." });
  return res.json(serializeDocument(doc));
});

app.delete("/api/documents/:pk", requireAuth, (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.pk);
  if (!doc) return res.status(404).json({ detail: "Not found." });
  documents.delete(doc.id);
  chunksByDoc.delete(doc.id);
  for (const [cid, conv] of conversations) {
    if (conv.documentId === doc.id) conversations.delete(cid);
  }
  return res.status(204).send();
});

app.post("/api/documents/:pk/process", requireAuth, async (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.pk);
  if (!doc) return res.status(404).json({ detail: "Not found." });

  doc.processingStatus = "PROCESSING";
  try {
    const extracted = await extractDocumentText(doc.fileBuffer, doc.fileType);
    if (!extracted.trim()) {
      throw new Error("No readable text found in document.");
    }
    doc.extractedText = extracted;
    doc.processingStatus = "COMPLETED";
    return res.json({
      message: "Document processed successfully.",
      document_id: doc.id,
      processing_status: doc.processingStatus,
      total_characters: extracted.length,
      preview: extracted.slice(0, 500),
    });
  } catch (err) {
    doc.processingStatus = "FAILED";
    const message = err instanceof Error ? err.message : "Failed to extract document text.";
    return res.status(400).json({
      error: message,
      processing_status: doc.processingStatus,
    });
  }
});

app.post("/api/documents/:pk/chunks", requireAuth, (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.pk);
  if (!doc) return res.status(404).json({ detail: "Not found." });
  if (doc.processingStatus !== "COMPLETED") {
    return res.status(400).json({ error: "Process the document before creating chunks." });
  }
  if (!doc.extractedText) {
    return res.status(400).json({ error: "Document has no extracted text." });
  }
  const parts = chunkDocumentPages(doc.extractedText);
  const now = new Date().toISOString();
  const created: ChunkRecord[] = parts.map((part, index) => ({
    id: nextChunkId++,
    documentId: doc.id,
    chunkIndex: index,
    content: part.content,
    pageNumber: part.pageNumber,
    embedding: null,
    createdAt: now,
  }));
  chunksByDoc.set(doc.id, created);
  return res.json({
    message: "Document chunked successfully.",
    document_id: doc.id,
    total_chunks: created.length,
  });
});

app.post("/api/documents/:pk/embeddings", requireAuth, (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.pk);
  if (!doc) return res.status(404).json({ detail: "Not found." });
  if (doc.processingStatus !== "COMPLETED") {
    return res.status(400).json({ error: "Process the document before generating embeddings." });
  }
  const chunks = chunksByDoc.get(doc.id) || [];
  if (chunks.length === 0) {
    return res.status(400).json({ error: "No chunks found. Process and chunk the document first." });
  }
  for (const chunk of chunks) {
    chunk.embedding = computeEmbedding(chunk.content);
  }
  return res.json({
    message: "Embeddings generated successfully.",
    document_id: doc.id,
    embedded_chunks: chunks.length,
    dimensions: 384,
  });
});

app.post("/api/documents/:pk/search", requireAuth, (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.pk);
  if (!doc) return res.status(404).json({ detail: "Not found." });
  const query = String(req.body?.query || "").trim();
  const topK = Math.min(Math.max(Number(req.body?.top_k || 3), 1), 10);
  if (!query) {
    return res.status(400).json({ query: ["This field may not be blank."] });
  }
  try {
    const results = searchSimilarChunks(doc, query, topK);
    return res.json({
      document_id: doc.id,
      document_title: doc.title,
      query,
      total_results: results.length,
      results,
    });
  } catch (err) {
    return res.status(400).json({ error: err instanceof Error ? err.message : "Search failed." });
  }
});

// ---- RAG routes ----
app.post("/api/rag/documents/:document_id/ask", requireAuth, async (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.document_id);
  if (!doc) return res.status(404).json({ detail: "Not found." });

  const question = String(req.body?.question || "").trim();
  const topK = Math.min(Math.max(Number(req.body?.top_k || 4), 1), 10);
  const conversationIdRaw = req.body?.conversation_id;

  if (!question) {
    return res.status(400).json({ question: ["This field may not be blank."] });
  }

  let sources: RetrievedSource[];
  try {
    sources = searchSimilarChunks(doc, question, topK);
  } catch (err) {
    return res.status(400).json({ error: err instanceof Error ? err.message : "Search failed." });
  }
  if (sources.length === 0) {
    return res.status(404).json({ error: "No relevant document context found." });
  }

  let conv: ConversationRecord | undefined;
  if (conversationIdRaw !== undefined && conversationIdRaw !== null && conversationIdRaw !== "") {
    const cid = Number(conversationIdRaw);
    const found = conversations.get(cid);
    if (!found || found.userId !== req.user!.id || found.documentId !== doc.id) {
      return res.status(404).json({ detail: "Conversation not found." });
    }
    conv = found;
  } else {
    const now = new Date().toISOString();
    conv = {
      id: nextConvId++,
      userId: req.user!.id,
      documentId: doc.id,
      title: question.slice(0, 70) || "Document Q&A",
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    conversations.set(conv.id, conv);
  }

  const answer = await generateRagAnswer(question, sources, conv.messages);
  const sourceRefs: SourceRef[] = sources.map((item, idx) => ({
    source: idx + 1,
    chunk_id: item.chunk_id,
    chunk_index: item.chunk_index,
    page_number: item.page_number,
    similarity_score: item.similarity_score,
    excerpt: item.content.slice(0, 500),
  }));

  const now = new Date().toISOString();
  conv.messages.push(
    {
      id: nextMsgId++,
      role: "user",
      content: question,
      sources: [],
      created_at: now,
    },
    {
      id: nextMsgId++,
      role: "assistant",
      content: answer,
      sources: sourceRefs.map(({ source: _s, ...rest }) => rest),
      created_at: now,
    }
  );
  conv.updatedAt = now;

  return res.json({
    conversation_id: conv.id,
    document_id: doc.id,
    question,
    answer,
    sources: sourceRefs,
  });
});

app.get("/api/rag/conversations", requireAuth, (req: AuthedRequest, res: Response) => {
  const docIdParam = req.query.document_id ? Number(req.query.document_id) : null;
  const list = Array.from(conversations.values())
    .filter((c) => c.userId === req.user!.id && (!docIdParam || c.documentId === docIdParam))
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  return res.json(list.map(serializeConversation));
});

app.get("/api/rag/conversations/:pk", requireAuth, (req: AuthedRequest, res: Response) => {
  const conv = conversations.get(Number(req.params.pk));
  if (!conv || conv.userId !== req.user!.id) {
    return res.status(404).json({ detail: "Not found." });
  }
  return res.json(serializeConversation(conv));
});

app.delete("/api/rag/conversations/:pk", requireAuth, (req: AuthedRequest, res: Response) => {
  const cid = Number(req.params.pk);
  const conv = conversations.get(cid);
  if (!conv || conv.userId !== req.user!.id) {
    return res.status(404).json({ detail: "Not found." });
  }
  conversations.delete(cid);
  return res.status(204).send();
});

// ---- ML Engine routes ----
app.get("/api/ml/documents/:document_id/analyze", requireAuth, (req: AuthedRequest, res: Response) => {
  const doc = getOwnedDocument(req, req.params.document_id);
  if (!doc) return res.status(404).json({ detail: "Not found." });
  if (!doc.extractedText) {
    return res.status(400).json({ error: "Process the document before analysis." });
  }
  const text = doc.extractedText;
  return res.json({
    document_id: doc.id,
    title: doc.title,
    classification: classifyDocument(text),
    keywords: extractKeywords(text),
    topics: extractTopics(text),
    characters: text.length,
    word_count: text.trim() ? text.trim().split(/\s+/).length : 0,
  });
});

app.post("/api/ml/documents/compare", requireAuth, (req: AuthedRequest, res: Response) => {
  const firstId = req.body?.document_a;
  const secondId = req.body?.document_b;
  if (!firstId || !secondId) {
    return res.status(400).json({ error: "document_a and document_b are required." });
  }
  const first = getOwnedDocument(req, String(firstId));
  const second = getOwnedDocument(req, String(secondId));
  if (!first || !second) {
    return res.status(404).json({ detail: "Not found." });
  }
  if (first.id === second.id) {
    return res.status(400).json({ error: "Choose two different documents." });
  }

  const embA = (chunksByDoc.get(first.id) || [])
    .map((c) => c.embedding)
    .filter((e): e is number[] => Array.isArray(e));
  const embB = (chunksByDoc.get(second.id) || [])
    .map((c) => c.embedding)
    .filter((e): e is number[] => Array.isArray(e));

  let score: number;
  let method: string;
  if (embA.length > 0 && embB.length > 0) {
    score = cosineSimVector(meanVector(embA), meanVector(embB));
    method = "Cosine similarity of mean semantic embeddings";
  } else {
    if (!first.extractedText || !second.extractedText) {
      return res.status(400).json({ error: "Both documents must be processed before comparison." });
    }
    const [vecA, vecB] = computeTfIdfVectors([first.extractedText, second.extractedText]);
    score = cosineSimMap(vecA, vecB);
    method = "TF-IDF cosine similarity (embeddings unavailable)";
  }

  const clamped = Math.max(0, Math.min(1, score));
  return res.json({
    document_a: { id: first.id, title: first.title },
    document_b: { id: second.id, title: second.title },
    similarity: Number(clamped.toFixed(4)),
    similarity_percent: Number((clamped * 100).toFixed(2)),
    method,
  });
});

// ---- Static assets & web dashboard ----
app.use("/static", express.static(path.join(ROOT_DIR, "static")));

app.get("/", (_req, res) => {
  res.sendFile(path.join(ROOT_DIR, "templates", "index.html"));
});

// Error handler
app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
  console.error("Unhandled error:", err);
  res.status(500).json({ error: "Internal server error." });
});

app.listen(PORT, "0.0.0.0", () => {
  console.log(`InsightAI server running on http://0.0.0.0:${PORT}`);
});
