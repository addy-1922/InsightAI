import mammoth from "mammoth";
import { extractText } from "unpdf";

export const CATEGORIES: Record<string, string> = {
  research_paper:
    "abstract methodology literature review experiment results references academic research paper study hypothesis findings dataset citation",
  resume:
    "work experience education skills projects certifications career candidate employment resume curriculum vitae summary objective",
  invoice:
    "invoice bill amount due tax subtotal payment vendor customer quantity total price receipt balance billing",
  report:
    "executive summary findings analysis recommendations performance metrics report quarter annual overview conclusion strategy",
  legal_document:
    "agreement contract terms conditions parties obligations liability clause warranty governing law indemnification termination",
  technical_documentation:
    "installation configuration API endpoint code software developer technical guide architecture deployment SDK library reference",
};

const STOP_WORDS = new Set([
  "the", "and", "for", "are", "but", "not", "you", "all", "can", "had", "her",
  "was", "one", "our", "out", "day", "get", "has", "him", "his", "how", "its",
  "may", "new", "now", "old", "see", "two", "way", "who", "did", "let", "put",
  "say", "she", "too", "use", "that", "this", "with", "have", "from", "they",
  "been", "will", "more", "when", "some", "into", "than", "then", "them", "very",
  "also", "each", "made", "such", "many", "most", "only", "over", "said", "time",
  "were", "what", "your", "about", "after", "could", "first", "other", "their",
  "there", "these", "which", "would", "where", "while", "should", "through",
  "between", "because", "against", "before", "being", "during", "further",
  "having", "myself", "itself", "ourselves", "themselves", "using", "used",
  "does", "done", "just", "like", "make", "much", "need", "page", "well",
  "within", "without", "under", "above", "below", "both", "same", "still",
  "until", "upon", "here", "mine", "ours", "hers", "yours", "theirs", "whom",
  "whose", "those", "every", "never", "might", "must", "shall", "even", "back",
  "down", "away", "good", "high", "long", "last", "next", "part", "take", "work",
  "year", "years", "know", "look", "want", "give", "find", "tell", "very", "just",
]);

export function tokenize(text: string): string[] {
  const matches = (text || "").toLowerCase().match(/\b[a-z][a-z0-9_-]{2,}\b/g) || [];
  return matches.filter((t) => !STOP_WORDS.has(t));
}

function buildNgrams(tokens: string[]): string[] {
  const out = [...tokens];
  for (let i = 0; i < tokens.length - 1; i++) {
    out.push(`${tokens[i]} ${tokens[i + 1]}`);
  }
  return out;
}

function termFrequencies(terms: string[]): Map<string, number> {
  const tf = new Map<string, number>();
  for (const term of terms) {
    tf.set(term, (tf.get(term) || 0) + 1);
  }
  return tf;
}

export function cosineSimMap(a: Map<string, number>, b: Map<string, number>): number {
  let dot = 0;
  let normA = 0;
  let normB = 0;
  for (const [k, v] of a) {
    normA += v * v;
    const bv = b.get(k);
    if (bv !== undefined) dot += v * bv;
  }
  for (const v of b.values()) {
    normB += v * v;
  }
  if (normA === 0 || normB === 0) return 0;
  return dot / (Math.sqrt(normA) * Math.sqrt(normB));
}

export function cosineSimVector(a: number[], b: number[]): number {
  const len = Math.min(a.length, b.length);
  let dot = 0;
  let normA = 0;
  let normB = 0;
  for (let i = 0; i < len; i++) {
    dot += a[i] * b[i];
    normA += a[i] * a[i];
    normB += b[i] * b[i];
  }
  if (normA === 0 || normB === 0) return 0;
  return dot / (Math.sqrt(normA) * Math.sqrt(normB));
}

// Deterministic FNV-1a signed hash projection into 384 normalized dimensions
function hashFeature(feature: string): { bucket: number; sign: number } {
  let h = 2166136261;
  for (let i = 0; i < feature.length; i++) {
    h ^= feature.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const bucket = (h >>> 0) % 384;
  const sign = (h & 1) === 0 ? 1 : -1;
  return { bucket, sign };
}

export function computeEmbedding(text: string): number[] {
  const vec = new Array<number>(384).fill(0);
  const tokens = tokenize(text);
  const tf = termFrequencies(tokens);

  for (const [term, count] of tf) {
    const weight = 1 + Math.log(count);
    const { bucket, sign } = hashFeature(`w:${term}`);
    vec[bucket] += sign * weight * 1.4;

    // Character trigrams provide subword tolerance (e.g. "embed" vs "embeddings")
    if (term.length >= 4) {
      for (let i = 0; i <= term.length - 3; i++) {
        const tri = term.slice(i, i + 3);
        const tb = hashFeature(`c:${tri}`);
        vec[tb.bucket] += tb.sign * (weight * 0.22);
      }
    }
  }

  for (let i = 0; i < tokens.length - 1; i++) {
    const bg = hashFeature(`b:${tokens[i]}_${tokens[i + 1]}`);
    vec[bg.bucket] += bg.sign * 0.7;
  }

  let norm = 0;
  for (let i = 0; i < vec.length; i++) norm += vec[i] * vec[i];
  norm = Math.sqrt(norm);
  if (norm > 0) {
    for (let i = 0; i < vec.length; i++) vec[i] = Number((vec[i] / norm).toFixed(6));
  }
  return vec;
}

export async function extractDocumentText(buffer: Buffer, fileType: string): Promise<string> {
  const ext = fileType.toLowerCase();
  if (ext === "pdf") {
    const { text } = await extractText(new Uint8Array(buffer), { mergePages: false });
    const pages = Array.isArray(text) ? text : [String(text || "")];
    return pages
      .map((pageText, idx) => {
        const clean = pageText.trim();
        return clean ? `--- Page ${idx + 1} ---\n${clean}` : "";
      })
      .filter(Boolean)
      .join("\n")
      .trim();
  }
  if (ext === "docx") {
    const result = await mammoth.extractRawText({ buffer });
    return (result.value || "")
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean)
      .join("\n");
  }
  if (ext === "txt") {
    return buffer.toString("utf8").replace(/^\uFEFF/, "");
  }
  throw new Error("Unsupported document format.");
}

function splitText(text: string, chunkSize = 1000, overlap = 200): string[] {
  const chunks: string[] = [];
  let start = 0;
  while (start < text.length) {
    let end = Math.min(start + chunkSize, text.length);
    if (end < text.length) {
      const splitAt = text.lastIndexOf(" ", end);
      if (splitAt > start + Math.floor(chunkSize / 2)) {
        end = splitAt;
      }
    }
    const value = text.slice(start, end).trim();
    if (value) chunks.push(value);
    if (end >= text.length) break;
    start = Math.max(end - overlap, start + 1);
  }
  return chunks;
}

export function chunkDocumentPages(
  text: string,
  chunkSize = 1000,
  overlap = 200
): Array<{ content: string; pageNumber: number | null }> {
  const marker = /--- Page (\d+) ---/g;
  const matches = Array.from(text.matchAll(marker));
  if (matches.length === 0) {
    return splitText(text, chunkSize, overlap).map((content) => ({
      content,
      pageNumber: null,
    }));
  }

  const result: Array<{ content: string; pageNumber: number | null }> = [];
  for (let i = 0; i < matches.length; i++) {
    const match = matches[i];
    const pageNumber = Number(match[1]);
    const contentStart = (match.index ?? 0) + match[0].length;
    const contentEnd = i + 1 < matches.length ? (matches[i + 1].index ?? text.length) : text.length;
    const pageText = text.slice(contentStart, contentEnd).trim();
    for (const content of splitText(pageText, chunkSize, overlap)) {
      result.push({ content, pageNumber });
    }
  }
  return result;
}

export function computeTfIdfVectors(docs: string[]): Array<Map<string, number>> {
  const tokenizedDocs = docs.map((d) => buildNgrams(tokenize(d)));
  const docCount = tokenizedDocs.length;
  const df = new Map<string, number>();

  for (const terms of tokenizedDocs) {
    const unique = new Set(terms);
    for (const t of unique) {
      df.set(t, (df.get(t) || 0) + 1);
    }
  }

  return tokenizedDocs.map((terms) => {
    const tf = termFrequencies(terms);
    const vec = new Map<string, number>();
    let norm = 0;
    for (const [term, count] of tf) {
      const idf = Math.log((1 + docCount) / (1 + (df.get(term) || 0))) + 1;
      const weight = count * idf;
      vec.set(term, weight);
      norm += weight * weight;
    }
    norm = Math.sqrt(norm);
    if (norm > 0) {
      for (const [k, v] of vec) vec.set(k, v / norm);
    }
    return vec;
  });
}

export function extractKeywords(text: string, limit = 12): Array<{ keyword: string; score: number }> {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (clean.length < 30) return [];
  const [vec] = computeTfIdfVectors([clean]);
  return Array.from(vec.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([keyword, score]) => ({
      keyword,
      score: Number(score.toFixed(4)),
    }));
}

export function classifyDocument(text: string): {
  label: string;
  confidence: number;
  method: string;
  scores: Record<string, number>;
} {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (clean.length < 30) {
    return {
      label: "unknown",
      confidence: 0,
      method: "TF-IDF cosine similarity against category descriptions",
      scores: {},
    };
  }
  const labels = Object.keys(CATEGORIES);
  const corpus = [...labels.map((l) => CATEGORIES[l]), clean];
  const vectors = computeTfIdfVectors(corpus);
  const docVec = vectors[vectors.length - 1];

  const scored = labels
    .map((label, idx) => ({
      label,
      score: Number(cosineSimMap(docVec, vectors[idx]).toFixed(4)),
    }))
    .sort((a, b) => b.score - a.score);

  const scores: Record<string, number> = {};
  for (const item of scored) scores[item.label] = item.score;

  return {
    label: scored[0]?.label || "unknown",
    confidence: scored[0]?.score || 0,
    method: "TF-IDF cosine similarity against category descriptions",
    scores,
  };
}

export function extractTopics(
  text: string,
  topicCount = 4
): Array<{ topic: number; keywords: string[] }> {
  const segments = (text || "")
    .split(/\n{2,}|(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 35)
    .slice(0, 100);

  if (segments.length < 2) return [];

  const count = Math.min(topicCount, Math.max(2, Math.floor(segments.length / 2)));
  const bucketSize = Math.ceil(segments.length / count);
  const vectors = computeTfIdfVectors(segments);
  const topics: Array<{ topic: number; keywords: string[] }> = [];

  for (let i = 0; i < count; i++) {
    const start = i * bucketSize;
    const end = Math.min(start + bucketSize, vectors.length);
    if (start >= end) break;
    const agg = new Map<string, number>();
    for (let j = start; j < end; j++) {
      for (const [term, score] of vectors[j]) {
        agg.set(term, (agg.get(term) || 0) + score);
      }
    }
    const keywords = Array.from(agg.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6)
      .map(([k]) => k);
    if (keywords.length > 0) {
      topics.push({ topic: topics.length + 1, keywords });
    }
  }
  return topics;
}

export function meanVector(vectors: number[][]): number[] {
  const dims = vectors[0].length;
  const out = new Array<number>(dims).fill(0);
  for (const vec of vectors) {
    for (let i = 0; i < dims; i++) out[i] += vec[i];
  }
  for (let i = 0; i < dims; i++) out[i] /= vectors.length;
  return out;
}

export interface RetrievedSource {
  chunk_id: number;
  chunk_index: number;
  content: string;
  page_number: number | null;
  similarity_score: number;
}

export function buildExtractiveAnswer(question: string, sources: RetrievedSource[]): string {
  const qLower = question.toLowerCase();
  const isSummary = /summar|key point|overview|main finding|about|highlight/.test(qLower);
  const qTokens = new Set(tokenize(question));

  const candidates: Array<{ sentence: string; score: number; sourceNum: number }> = [];

  sources.forEach((src, idx) => {
    const sourceNum = idx + 1;
    const sentences = src.content
      .replace(/\s+/g, " ")
      .split(/(?<=[.!?])\s+/)
      .map((s) => s.trim())
      .filter((s) => s.length >= 25);

    sentences.forEach((sentence, sIdx) => {
      const sTokens = tokenize(sentence);
      let overlap = 0;
      for (const t of sTokens) {
        if (qTokens.has(t)) overlap++;
      }
      const positionalBoost = isSummary ? (sIdx === 0 ? 1.5 : 0.4) : 0;
      const score = overlap * 2 + src.similarity_score + positionalBoost;
      candidates.push({ sentence, score, sourceNum });
    });
  });

  candidates.sort((a, b) => b.score - a.score);

  const selected: Array<{ sentence: string; sourceNum: number }> = [];
  const seen = new Set<string>();
  for (const c of candidates) {
    const key = c.sentence.slice(0, 60).toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    selected.push({ sentence: c.sentence, sourceNum: c.sourceNum });
    if (selected.length >= 4) break;
  }

  if (selected.length === 0) {
    return "The document does not provide enough readable information to answer this question.";
  }

  const lines = selected.map((item) => `• ${item.sentence} [Source ${item.sourceNum}]`);
  const header = isSummary
    ? "Here are the key points found in your document:"
    : "Based on the most relevant passages in your document:";
  return `${header}\n\n${lines.join("\n\n")}`;
}
