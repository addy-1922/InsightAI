const API = "";
localStorage.removeItem("insight_access");
localStorage.removeItem("insight_refresh");
localStorage.removeItem("insight_user");
let currentUser = "Researcher";
let refreshPromise = null;
let documents = [];
let activeConversation = null;
let registerMode = false;

const $ = (id) => document.getElementById(id);
const escapeText = (value) => String(value ?? "");
function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.add("show");
  setTimeout(() => node.classList.remove("show"), 2800);
}
function getCookie(name) {
  const prefix = name + "=";
  const item = document.cookie.split(";").map(value => value.trim()).find(value => value.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}
function csrfHeaders(extra = {}) {
  const token = getCookie("csrftoken");
  return token ? {...extra, "X-CSRFToken": token} : extra;
}
function clearClientAuth() {
  currentUser = "Researcher";
  documents = [];
  showAuth();
}
async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = {...(options.headers || {})};
  if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
    Object.assign(headers, csrfHeaders());
  }
  const response = await fetch(API + path, {
    ...options, headers, credentials: "same-origin"
  });
  let data = {};
  try { data = await response.json(); } catch (_) {}
  if (response.status === 401 && path !== "/api/auth/token/refresh/" && !options.noRefresh) {
    if (!refreshPromise) {
      refreshPromise = fetch("/api/auth/token/refresh/", {
        method: "POST",
        headers: csrfHeaders({"Content-Type":"application/json"}),
        credentials: "same-origin"
      }).finally(() => { refreshPromise = null; });
    }
    const refreshed = await refreshPromise;
    if (refreshed.ok) return api(path, {...options, noRefresh: true});
    if (refreshed.status === 401) clearClientAuth();
  }
  if (!response.ok) {
    const detail = data.detail || data.error || Object.values(data).flat().join(" ") || `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return data;
}
function showAuth() {
  $("authScreen").classList.remove("hidden");
  $("appScreen").classList.add("hidden");
}
function showApp() {
  $("authScreen").classList.add("hidden");
  $("appScreen").classList.remove("hidden");
  $("userName").textContent = currentUser;
  $("avatar").textContent = currentUser.slice(0,1).toUpperCase();
  loadDocuments();
}
function setRegisterMode(value) {
  registerMode = value;
  $("authTitle").textContent = value ? "Create your account" : "Welcome back";
  $("authSubtitle").textContent = value ? "Set up your private research workspace." : "Sign in to continue to your document intelligence workspace.";
  $("nameField").classList.toggle("hidden", !value);
  $("emailField").classList.toggle("hidden", !value);
  $("confirmField").classList.toggle("hidden", !value);
  $("userLabel").textContent = "Username";
  $("authSubmit").textContent = value ? "Create account →" : "Sign in →";
  const switchText = document.createTextNode(value ? "Already have an account? " : "New to InsightAI? ");
  const switchButton = document.createElement("button");
  switchButton.type = "button";
  switchButton.className = "text-button";
  switchButton.id = "toggleAuth";
  switchButton.textContent = value ? "Sign in" : "Create an account";
  switchButton.addEventListener("click", () => setRegisterMode(!registerMode));
  $("authSwitch").replaceChildren(switchText, switchButton);
  $("authNotice").textContent = "";
}
$("toggleAuth").addEventListener("click", () => setRegisterMode(true));
$("authForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const username = $("username").value.trim();
  const password = form.get("password");
  $("authSubmit").disabled = true;
  $("authNotice").textContent = "Please wait…";
  try {
    if (registerMode) {
      const email = $("emailField").querySelector("input").value.trim();
      const password_confirm = $("confirmField").querySelector("input").value;
      await fetch("/api/auth/register/", {
        method: "POST",
        headers: csrfHeaders({"Content-Type":"application/json"}),
        credentials: "same-origin",
        body: JSON.stringify({username, email, password, password_confirm})
      }).then(async r => { const d = await r.json(); if (!r.ok) throw new Error(Object.values(d).flat().join(" ")); return d; });
      toast("Account created. Please sign in.");
      setRegisterMode(false);
      $("username").value = username;
      $("authNotice").textContent = "Account created. Sign in with your credentials.";
    } else {
      const response = await fetch("/api/auth/login/", {
        method: "POST",
        headers: csrfHeaders({"Content-Type":"application/json"}),
        credentials: "same-origin",
        body: JSON.stringify({username, password})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Invalid username or password.");
      currentUser = data.user.username;
      showApp();
    }
  } catch (error) { $("authNotice").textContent = error.message; }
  finally { $("authSubmit").disabled = false; }
});
async function logout() {
  try {
    await fetch("/api/auth/token/logout/", {
      method: "POST",
      headers: csrfHeaders(),
      credentials: "same-origin"
    });
  } finally {
    clearClientAuth();
  }
}
$("logoutBtn").addEventListener("click", logout);

function navigate(view) {
  document.querySelectorAll(".view").forEach(node => node.classList.add("hidden"));
  $(`${view}View`).classList.remove("hidden");
  document.querySelectorAll(".nav-item").forEach(node => node.classList.toggle("active", node.dataset.view === view));
  const labels = {overview:"Overview", documents:"My documents", assistant:"AI assistant", insights:"ML insights"};
  $("pageTitle").textContent = labels[view] || "Overview";
  if (view === "assistant" || view === "insights") populateDocumentSelects();
}
document.querySelectorAll(".nav-item").forEach(node => node.addEventListener("click", () => navigate(node.dataset.view)));
document.querySelectorAll("[data-goto]").forEach(node => node.addEventListener("click", () => navigate(node.dataset.goto)));
$("heroUpload").addEventListener("click", () => navigate("documents"));
$("uploadBtn").addEventListener("click", () => $("fileInput").click());
$("browseBtn").addEventListener("click", () => $("fileInput").click());
$("refreshDocs").addEventListener("click", loadDocuments);

async function loadDocuments() {
  try {
    documents = await api("/api/documents/");
    renderDocuments();
  } catch (error) { if (accessToken) toast(error.message); }
}
function fileType(doc) { return (doc.file_type || "FILE").toUpperCase().slice(0,4); }
function createDocRow(doc) {
  const row = document.createElement("div"); row.className = "doc-row";
  const icon = document.createElement("div"); icon.className = "file-icon"; icon.textContent = fileType(doc);
  const info = document.createElement("div"); info.className = "doc-info";
  const title = document.createElement("b"); title.textContent = doc.title;
  const meta = document.createElement("small"); meta.textContent = `${(doc.file_size/1024).toFixed(1)} KB · ${new Date(doc.uploaded_at).toLocaleDateString()} · ${doc.processing_status}`;
  info.append(title, meta);
  const pill = document.createElement("span"); pill.className = `pill ${doc.processing_status === "COMPLETED" ? "done" : ""}`; pill.textContent = doc.processing_status;
  const actions = document.createElement("div"); actions.className = "doc-actions";
  const process = document.createElement("button"); process.className = "mini-btn"; process.textContent = "Process + Index"; process.addEventListener("click", () => processDocument(doc.id));
  const analyze = document.createElement("button"); analyze.className = "mini-btn"; analyze.textContent = "Analyze"; analyze.addEventListener("click", () => {navigate("insights"); $("analysisDocument").value = String(doc.id); runAnalysis();});
  const remove = document.createElement("button"); remove.className = "mini-btn"; remove.textContent = "Delete"; remove.addEventListener("click", () => deleteDocument(doc.id));
  actions.append(process, analyze, remove); row.append(icon, info, pill, actions); return row;
}
function renderDocuments() {
  $("docCount").textContent = documents.length;
  $("statDocs").textContent = documents.length;
  $("statProcessed").textContent = documents.filter(d => d.processing_status === "COMPLETED").length;
  $("statChunks").textContent = documents.reduce((total, doc) => total + (doc.total_chunks || 0), 0);
  const list = $("documentsList"); list.replaceChildren();
  const recent = $("recentDocs"); recent.replaceChildren();
  if (!documents.length) {
    list.className = "docs-list empty-state";
    const empty = document.createElement("div"); empty.className = "empty-icon"; empty.textContent = "▤";
    const bold = document.createElement("b"); bold.textContent = "No documents yet";
    const p = document.createElement("p"); p.textContent = "Your uploaded files will appear here.";
    list.append(empty,bold,p);
    recent.className = "document-grid empty-state"; recent.append(empty.cloneNode(true),bold.cloneNode(true),p.cloneNode(true));
  } else {
    list.className = "docs-list";
    recent.className = "docs-list";
    documents.forEach((doc,index) => { list.append(createDocRow(doc)); if(index < 3) recent.append(createDocRow(doc)); });
  }
  populateDocumentSelects();
}
function populateSelect(id, includePrompt) {
  const select = $(id); const old = select.value;
  select.replaceChildren();
  const option = document.createElement("option"); option.value = ""; option.textContent = includePrompt; select.append(option);
  documents.forEach(doc => {
    if (doc.processing_status !== "COMPLETED") return;
    const opt = document.createElement("option"); opt.value = doc.id; opt.textContent = doc.title; select.append(opt);
  });
  if ([...select.options].some(o => o.value === old)) select.value = old;
}
function populateDocumentSelects() {
  ["chatDocument","analysisDocument","compareA","compareB"].forEach(id => populateSelect(id, id.startsWith("compare") ? (id==="compareA"?"Document A":"Document B") : "Choose a processed document"));
}
$("fileInput").addEventListener("change", async event => {
  const file = event.target.files[0]; if (!file) return;
  if (file.size > 10*1024*1024) { toast("File exceeds the 10 MB limit."); return; }
  const data = new FormData(); data.append("title", file.name.replace(/\.[^.]+$/,"")); data.append("file", file);
  try {
    await api("/api/documents/", {method:"POST", body:data});
    toast("Document uploaded successfully.");
    await loadDocuments();
  } catch(error) { toast(error.message); }
  event.target.value = "";
});
async function processDocument(id) {
  try {
    toast("Extracting document text…");
    await api(`/api/documents/${id}/process/`, {method:"POST"});
    toast("Creating searchable chunks…");
    await api(`/api/documents/${id}/chunks/`, {method:"POST"});
    toast("Generating AI embeddings…");
    await api(`/api/documents/${id}/embeddings/`, {method:"POST"});
    toast("Document is processed and ready for AI.");
    await loadDocuments();
  } catch(error) { toast(error.message); await loadDocuments(); }
}
async function deleteDocument(id) {
  if (!confirm("Delete this document and its indexed content?")) return;
  try { await api(`/api/documents/${id}/`, {method:"DELETE"}); toast("Document deleted."); await loadDocuments(); }
  catch(error) { toast(error.message); }
}

function addMessage(role, content, sources=[]) {
  const wrap = document.createElement("div"); wrap.className = `message ${role}`;
  const label = document.createElement("div"); label.className = "message-label"; label.textContent = role === "user" ? "YOU" : "INSIGHTAI";
  const bubble = document.createElement("div"); bubble.className = "bubble"; bubble.textContent = content;
  wrap.append(label,bubble);
  if (sources.length) {
    const sourceList = document.createElement("div"); sourceList.className = "source-list";
    sources.forEach((source,i) => {
      const chip = document.createElement("span"); chip.className = "source-chip";
      chip.textContent = `Source ${i+1} · Chunk ${source.chunk_index}${source.page_number ? ` · Page ${source.page_number}` : ""} · ${Math.round(source.similarity_score*100)}%`;
      chip.title = source.excerpt || "Retrieved document source";
      sourceList.append(chip);
    });
    wrap.append(sourceList);
  }
  $("chatMessages").append(wrap); $("chatMessages").scrollTop = $("chatMessages").scrollHeight;
}
document.querySelectorAll(".suggestions button").forEach(btn => btn.addEventListener("click", () => { $("chatQuestion").value = btn.textContent; $("chatQuestion").focus(); }));
$("chatForm").addEventListener("submit", async event => {
  event.preventDefault();
  const documentId = $("chatDocument").value, question = $("chatQuestion").value.trim();
  if (!documentId) return toast("Select a processed document first.");
  if (!question) return;
  const welcome = $("chatMessages").querySelector(".welcome-chat"); if (welcome) welcome.remove();
  addMessage("user",question); $("chatQuestion").value = "";
  const waiting = document.createElement("div"); waiting.className = "message"; waiting.textContent = "InsightAI is searching your document and preparing an answer…"; $("chatMessages").append(waiting);
  try {
    const result = await api(`/api/rag/documents/${documentId}/ask/`, {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question,top_k:4,...(activeConversation?{conversation_id:activeConversation}:{})})
    });
    activeConversation = result.conversation_id;
    waiting.remove(); addMessage("assistant",result.answer,result.sources || []);
  } catch(error) { waiting.remove(); addMessage("assistant",error.message); }
});
$("chatDocument").addEventListener("change", () => { activeConversation = null; $("chatMessages").replaceChildren(); });

$("analyzeBtn").addEventListener("click", runAnalysis);
async function runAnalysis() {
  const id = $("analysisDocument").value; if (!id) return toast("Select a document.");
  const box = $("analysisResult"); box.className = "analysis-result"; box.textContent = "Analyzing document…";
  try {
    const data = await api(`/api/ml/documents/${id}/analyze/`);
    box.replaceChildren();
    const grid = document.createElement("div"); grid.className = "analysis-grid";
    const category = document.createElement("div"); category.className = "analysis-card";
    const heading = document.createElement("h3"); heading.textContent = "Predicted document category";
    const label = document.createElement("div"); label.className = "category-label"; label.textContent = data.classification.label.replaceAll("_"," ");
    const confidence = document.createElement("p"); confidence.textContent = `Similarity confidence: ${(data.classification.confidence*100).toFixed(1)}%`;
    const method = document.createElement("small"); method.textContent = data.classification.method;
    category.append(heading,label,confidence,method);
    const keywords = document.createElement("div"); keywords.className = "analysis-card";
    const kh = document.createElement("h3"); kh.textContent = "Extracted keywords";
    const wrap = document.createElement("div"); wrap.className = "keyword-wrap";
    data.keywords.forEach(item => { const tag = document.createElement("span"); tag.className = "keyword"; tag.textContent = item.keyword; wrap.append(tag); });
    keywords.append(kh,wrap);
    const topics = document.createElement("div"); topics.className = "analysis-card";
    const th = document.createElement("h3"); th.textContent = "Discovered topics";
    const topicText = document.createElement("p");
    topicText.textContent = (data.topics || []).map(topic => `Topic ${topic.topic}: ${topic.keywords.join(", ")}`).join(" · ") || "Not enough text segments for topic discovery.";
    topics.append(th,topicText);
    const stats = document.createElement("div"); stats.className = "analysis-card";
    const sh = document.createElement("h3"); sh.textContent = "Document statistics";
    const st = document.createElement("p"); st.textContent = `${data.word_count.toLocaleString()} words · ${data.characters.toLocaleString()} characters`;
    stats.append(sh,st); grid.append(category,keywords,topics,stats); box.append(grid);
  } catch(error) { box.textContent = error.message; }
}
$("compareBtn").addEventListener("click", async () => {
  const a=$("compareA").value,b=$("compareB").value;
  if(!a||!b) return toast("Select two documents to compare.");
  try {
    const result=await api("/api/ml/documents/compare/",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({document_a:a,document_b:b})});
    $("compareResult").className="compare-result";
    $("compareResult").textContent=`${result.similarity_percent}% semantic similarity — ${result.method}`;
  } catch(error) { toast(error.message); }
});

(async function bootstrap() {
  try {
    const user = await api("/api/auth/me/");
    currentUser = user.username;
    showApp();
  } catch (_) {
    showAuth();
  }
})();
