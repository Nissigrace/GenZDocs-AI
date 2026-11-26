// GenZDocs AI — Phase 4 Frontend Controller
// PostgreSQL history, FAISS document RAG + chunk inspector, inline voice input, and streaming Gemma replies.

const isLocalFastApiOrigin =
  window.location.origin.startsWith("http") &&
  (window.location.port === "8000" ||
    (!["127.0.0.1", "localhost"].includes(window.location.hostname) &&
      window.location.origin !== "null"));

const API_BASE = isLocalFastApiOrigin ? "" : "http://127.0.0.1:8000";

const THEME_STORAGE_KEY = "genzdocs_theme";
const VOICE_AUTOSEND_KEY = "genzdocs_voice_autosend";
const DEFAULT_HINT = "GenZDocs AI runs locally via Ollama (Gemma), PostgreSQL, and FAISS.";

const appShell = document.getElementById("appShell");
const sidebarBackdrop = document.getElementById("sidebarBackdrop");
const collapseSidebarBtn = document.getElementById("collapseSidebarBtn");
const expandSidebarBtn = document.getElementById("expandSidebarBtn");
const newChatBtn = document.getElementById("newChatBtn");
const searchInput = document.getElementById("searchInput");
const conversationList = document.getElementById("conversationList");
const chatTitle = document.getElementById("chatTitle");
const chatScroll = document.getElementById("chatScroll");
const chatContainer = document.getElementById("chatContainer");
const welcomeScreen = document.getElementById("welcomeScreen");
const messageInput = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const clearChatBtn = document.getElementById("clearChatBtn");
const composerBox = document.getElementById("composerBox");
const voiceInlineBar = document.getElementById("voiceInlineBar");
const voiceStatusLabel = document.getElementById("voiceStatusLabel");
const attachBtn = document.getElementById("attachBtn");
const micBtn = document.getElementById("micBtn");
const docFileInput = document.getElementById("docFileInput");
const sidebarUploadBtn = document.getElementById("sidebarUploadBtn");
const docsStatus = document.getElementById("docsStatus");
const docsList = document.getElementById("docsList");
const composerHint = document.getElementById("composerHint");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const ragToggleBtn = document.getElementById("ragToggleBtn");
const themeToggleBtn = document.getElementById("themeToggleBtn");
const starterPrompts = document.getElementById("starterPrompts");
const docPreviewModal = document.getElementById("docPreviewModal");
const docPreviewTitle = document.getElementById("docPreviewTitle");
const docPreviewMeta = document.getElementById("docPreviewMeta");
const docPreviewChunks = document.getElementById("docPreviewChunks");
const closeDocPreviewBtn = document.getElementById("closeDocPreviewBtn");

// Profile & Settings DOM
const openSettingsBtn = document.getElementById("openSettingsBtn");
const profileBtn = document.getElementById("profileBtn");
const settingsModal = document.getElementById("settingsModal");
const closeSettingsBtn = document.getElementById("closeSettingsBtn");
const saveSettingsBtn = document.getElementById("saveSettingsBtn");
const clearAllHistoryBtn = document.getElementById("clearAllHistoryBtn");
const settingName = document.getElementById("settingName");
const settingEmail = document.getElementById("settingEmail");
const settingTheme = document.getElementById("settingTheme");
const settingAutoSendVoice = document.getElementById("settingAutoSendVoice");
const settingModelInfo = document.getElementById("settingModelInfo");
const profileAvatar = document.getElementById("profileAvatar");
const profileName = document.getElementById("profileName");
const profileEmail = document.getElementById("profileEmail");

let conversations = [];
let activeConversationId = null;
let activeMessages = [];
let documentsList = [];
let useRag = true;
let activeAbortController = null;
let hintTimer = null;

// Inline voice dictation state (contained strictly inside .composer-box)
const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition || null;
const MIC_ICON_SVG =
  '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">' +
  '<path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>' +
  '<path d="M19 10v2a7 7 0 0 1-14 0v-2"/>' +
  '<line x1="12" y1="19" x2="12" y2="23"/>' +
  '<line x1="8" y1="23" x2="16" y2="23"/>' +
  '</svg>';
const STOP_REC_SVG =
  '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">' +
  '<rect x="5" y="5" width="14" height="14" rx="3"/>' +
  '</svg>';

let speechRecognition = null;
let isRecordingVoice = false;
let voicePrefixText = "";
let voiceFinalTranscript = "";
let voiceInterimTranscript = "";
let voiceTimerInterval = null;
let voiceSilenceTimer = null;
let voiceStartTime = 0;
let autoSendVoice = localStorage.getItem(VOICE_AUTOSEND_KEY) !== "false";

// ---------------- Utilities ----------------

function showHint(text, durationMs = 3500) {
  composerHint.textContent = text;
  if (hintTimer) clearTimeout(hintTimer);
  hintTimer = setTimeout(() => {
    composerHint.textContent = DEFAULT_HINT;
  }, durationMs);
}

function setDocsStatus(text, tone = "") {
  docsStatus.textContent = text;
  docsStatus.className = tone ? `docs-status ${tone}` : "docs-status";
}

function formatTime(isoString) {
  const date = isoString ? new Date(isoString) : new Date();
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function escapeHtml(text) {
  return String(text || "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

async function apiJson(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Request failed (HTTP ${res.status})`);
  }
  return res.json();
}

// Lightweight safe markdown formatter for bold, inline code, code blocks, and lists
function formatMarkdown(rawText) {
  const escaped = escapeHtml(rawText);
  const blocks = [];
  let text = escaped.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const token = `__CODE_BLOCK_${blocks.length}__`;
    const label = lang ? lang.toLowerCase() : "code";
    blocks.push(
      `<div class="code-block-wrap">` +
        `<div class="code-block-header"><span>${label}</span><button type="button" class="code-copy-btn">Copy</button></div>` +
        `<pre><code>${code.trim()}</code></pre>` +
      `</div>`
    );
    return token;
  });

  text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
  text = text.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");

  const lines = text.split("\n");
  let html = "";
  let inList = false;

  for (const line of lines) {
    const trimmed = line.trim();
    if (/^[-*]\s+/.test(trimmed)) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${trimmed.replace(/^[-*]\s+/, "")}</li>`;
    } else {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
      if (trimmed.startsWith("__CODE_BLOCK_")) {
        html += trimmed;
      } else if (trimmed.length > 0) {
        html += `<p>${trimmed}</p>`;
      }
    }
  }
  if (inList) html += "</ul>";

  blocks.forEach((block, i) => {
    html = html.replace(`__CODE_BLOCK_${i}__`, block);
  });
  return html || "<p></p>";
}

// ---------------- Theme, Profile & Health ----------------

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(THEME_STORAGE_KEY, theme);
  settingTheme.value = theme;
}

function renderProfile(user) {
  const displayName = user?.name || "Nissi Grace";
  const displayEmail = user?.email || "Personal Workspace";
  profileName.textContent = displayName;
  profileEmail.textContent = displayEmail;
  profileAvatar.textContent = displayName.trim().charAt(0).toUpperCase() || "U";
  settingName.value = user?.name || "";
  settingEmail.value = user?.email || "";
  if (user?.theme) {
    applyTheme(user.theme);
  }
}

async function loadUserProfile() {
  try {
    const user = await apiJson("/api/users/me");
    renderProfile(user);
  } catch {
    renderProfile({ name: "Nissi Grace", email: "" });
  }
}

async function refreshHealth() {
  try {
    const data = await apiJson("/api/health");
    const dbPart = data.postgres_online ? "PostgreSQL Online" : "PostgreSQL Offline";
    settingModelInfo.textContent = `${data.message} • ${dbPart}`;

    if (data.ollama_online && data.model_ready && data.postgres_online) {
      statusDot.className = "status-dot online";
      statusText.textContent = data.gemma_model;
    } else if (!data.postgres_online) {
      statusDot.className = "status-dot error";
      statusText.textContent = "DB Offline";
    } else if (data.ollama_online) {
      statusDot.className = "status-dot";
      statusText.textContent = `Pull ${data.gemma_model}`;
    } else {
      statusDot.className = "status-dot error";
      statusText.textContent = "Ollama Offline";
    }
  } catch {
    statusDot.className = "status-dot error";
    statusText.textContent = "Backend Offline";
    settingModelInfo.textContent = "FastAPI backend is unreachable.";
  }
}

// ---------------- Documents & RAG ----------------

function renderDocuments() {
  docsList.innerHTML = "";
  if (documentsList.length === 0) {
    setDocsStatus("Upload PDF, DOCX, or TXT files for grounded Q&A.");
    return;
  }

  setDocsStatus(`${documentsList.length} document(s) indexed in FAISS.`);

  for (const doc of documentsList) {
    const row = document.createElement("div");
    row.className = "doc-item";

    const meta = document.createElement("div");
    meta.className = "doc-meta";

    const nameEl = document.createElement("div");
    nameEl.className = "doc-name";
    nameEl.title = doc.filename;
    nameEl.textContent = doc.filename;

    const infoEl = document.createElement("div");
    infoEl.className = "doc-info";
    infoEl.textContent = `${doc.file_type.toUpperCase()} • ${formatFileSize(doc.file_size)} • ${doc.chunk_count} chunks`;

    meta.appendChild(nameEl);
    meta.appendChild(infoEl);

    const delBtn = document.createElement("button");
    delBtn.className = "doc-delete";
    delBtn.title = "Remove document";
    delBtn.textContent = "✕";
    delBtn.addEventListener("click", () => handleDeleteDocument(doc.id, doc.filename));

    row.appendChild(meta);
    row.appendChild(delBtn);
    row.addEventListener("click", (e) => {
      if (e.target === delBtn) return;
      openDocumentPreview(doc.id, null);
    });
    docsList.appendChild(row);
  }
}

async function openDocumentPreview(documentId, highlightChunkIndex) {
  if (!documentId) return;
  docPreviewTitle.textContent = "Loading...";
  docPreviewMeta.textContent = "";
  docPreviewChunks.innerHTML = "";
  docPreviewModal.classList.add("open");

  try {
    const detail = await apiJson(`/api/documents/${documentId}`);
    docPreviewTitle.textContent = detail.filename;
    docPreviewMeta.textContent =
      `${detail.file_type.toUpperCase()} • ${formatFileSize(detail.file_size)} • ` +
      `${detail.char_count.toLocaleString()} chars • ${detail.chunk_count} chunk(s)`;

    let highlightedEl = null;
    (detail.chunks || []).forEach((chunkText, idx) => {
      const chunkNum = idx + 1;
      const isMatch = highlightChunkIndex === chunkNum;
      const card = document.createElement("div");
      card.className = `chunk-card${isMatch ? " highlighted" : ""}`;

      const label = document.createElement("div");
      label.className = "chunk-card-label";
      label.textContent = isMatch ? `Chunk #${chunkNum} (Cited in Answer)` : `Chunk #${chunkNum}`;

      const body = document.createElement("div");
      body.textContent = chunkText;

      card.appendChild(label);
      card.appendChild(body);
      docPreviewChunks.appendChild(card);
      if (isMatch) highlightedEl = card;
    });

    if (highlightedEl) {
      highlightedEl.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  } catch (err) {
    docPreviewTitle.textContent = "Preview Error";
    docPreviewMeta.textContent = err.message;
  }
}

async function loadDocuments() {
  try {
    documentsList = await apiJson("/api/documents");
    renderDocuments();
  } catch (err) {
    setDocsStatus(err.message, "error");
  }
}

async function handleUploadFiles(fileList) {
  if (!fileList || fileList.length === 0) return;

  const formData = new FormData();
  for (const file of fileList) {
    formData.append("files", file);
  }

  setDocsStatus(`Processing ${fileList.length} file(s) & building FAISS index...`);
  try {
    const uploaded = await apiJson("/api/documents/upload", {
      method: "POST",
      body: formData,
    });
    await loadDocuments();
    setDocsStatus(`Indexed ${uploaded.length} file(s) successfully.`, "success");
    showHint(`Uploaded ${uploaded.map((d) => d.filename).join(", ")}. You can now ask questions about it.`);
  } catch (err) {
    setDocsStatus(err.message, "error");
    showHint(`Upload failed: ${err.message}`, 4500);
  } finally {
    docFileInput.value = "";
  }
}

async function handleDeleteDocument(documentId, filename) {
  try {
    setDocsStatus(`Removing ${filename}...`);
    await apiJson(`/api/documents/${documentId}`, { method: "DELETE" });
    await loadDocuments();
    showHint(`Removed ${filename} from knowledge base.`);
  } catch (err) {
    setDocsStatus(err.message, "error");
  }
}

// ---------------- Conversations ----------------

function startRenameConversation(itemEl, conv) {
  const input = document.createElement("input");
  input.type = "text";
  input.className = "conv-rename-input";
  input.value = conv.title;

  itemEl.innerHTML = "";
  itemEl.appendChild(input);
  input.focus();
  input.select();

  let finished = false;
  const finish = async (save) => {
    if (finished) return;
    finished = true;
    const nextTitle = input.value.trim();
    if (save && nextTitle && nextTitle !== conv.title) {
      try {
        await apiJson(`/api/conversations/${conv.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title: nextTitle }),
        });
        if (conv.id === activeConversationId) {
          chatTitle.textContent = nextTitle;
        }
      } catch (err) {
        showHint(`Rename failed: ${err.message}`);
      }
    }
    await loadConversations(searchInput.value.trim());
  };

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      finish(true);
    } else if (e.key === "Escape") {
      finish(false);
    }
  });
  input.addEventListener("blur", () => finish(true));
}

function renderSidebar() {
  const query = searchInput.value.trim();
  conversationList.innerHTML = "";

  if (conversations.length === 0) {
    const empty = document.createElement("div");
    empty.style.padding = "8px 6px";
    empty.style.fontSize = "0.78rem";
    empty.style.color = "var(--text-muted)";
    empty.textContent = query ? "No matching conversations." : "No conversations yet.";
    conversationList.appendChild(empty);
    return;
  }

  for (const conv of conversations) {
    const item = document.createElement("div");
    item.className = `conv-item${conv.id === activeConversationId ? " active" : ""}`;

    const titleSpan = document.createElement("span");
    titleSpan.className = "conv-title";
    titleSpan.textContent = conv.title;

    const actions = document.createElement("div");
    actions.className = "conv-actions";

    const renameBtn = document.createElement("button");
    renameBtn.className = "conv-action-btn";
    renameBtn.title = "Rename conversation";
    renameBtn.textContent = "✎";
    renameBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      startRenameConversation(item, conv);
    });

    const delBtn = document.createElement("button");
    delBtn.className = "conv-delete";
    delBtn.title = "Delete conversation";
    delBtn.textContent = "✕";
    delBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      await deleteConversationById(conv.id);
    });

    actions.appendChild(renameBtn);
    actions.appendChild(delBtn);

    item.appendChild(titleSpan);
    item.appendChild(actions);
    item.addEventListener("click", async () => {
      await selectConversation(conv.id);
      if (window.innerWidth <= 768) {
        appShell.classList.add("sidebar-collapsed");
      }
    });
    conversationList.appendChild(item);
  }
}

async function loadConversations(search = "") {
  try {
    const qs = search ? `?search=${encodeURIComponent(search)}` : "";
    conversations = await apiJson(`/api/conversations${qs}`);
    renderSidebar();
  } catch (err) {
    showHint(`Could not load conversations: ${err.message}`);
  }
}

async function selectConversation(conversationId) {
  try {
    const detail = await apiJson(`/api/conversations/${conversationId}`);
    activeConversationId = detail.id;
    activeMessages = detail.messages || [];
    chatTitle.textContent = detail.title;
    renderSidebar();
    renderMessages();
  } catch (err) {
    showHint(err.message);
  }
}

async function createConversation() {
  const detail = await apiJson("/api/conversations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "New Conversation" }),
  });
  activeConversationId = detail.id;
  activeMessages = [];
  chatTitle.textContent = detail.title;
  await loadConversations(searchInput.value.trim());
  renderMessages();
  return detail;
}

async function deleteConversationById(conversationId) {
  try {
    await apiJson(`/api/conversations/${conversationId}`, { method: "DELETE" });
    if (activeConversationId === conversationId) {
      activeConversationId = null;
      activeMessages = [];
    }
    await loadConversations(searchInput.value.trim());
    if (!activeConversationId && conversations.length > 0) {
      await selectConversation(conversations[0].id);
    } else {
      renderMessages();
    }
  } catch (err) {
    showHint(`Delete failed: ${err.message}`);
  }
}

// ---------------- Message Rendering ----------------

function createMessageElement(msg, isLastAssistant) {
  const row = document.createElement("div");
  row.className = `message-row ${msg.role}${msg.isError ? " error" : ""}`;

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  if (msg.streaming && !msg.content) {
    bubble.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';
  } else if (msg.role === "user") {
    bubble.textContent = msg.content;
  } else {
    bubble.innerHTML = formatMarkdown(msg.content);
  }

  row.appendChild(bubble);

  if (msg.role === "assistant" && Array.isArray(msg.references) && msg.references.length > 0) {
    const refsEl = document.createElement("div");
    refsEl.className = "message-refs";
    for (const ref of msg.references) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "ref-chip";
      const pct = typeof ref.score === "number" ? ` • ${Math.round(ref.score * 100)}%` : "";
      chip.textContent = `Source: ${ref.filename} (Chunk #${ref.chunk_index}${pct})`;
      chip.title = "Click to inspect cited document chunk";
      chip.addEventListener("click", () => {
        openDocumentPreview(ref.document_id, Number(ref.chunk_index));
      });
      refsEl.appendChild(chip);
    }
    row.appendChild(refsEl);
  }

  const meta = document.createElement("div");
  meta.className = "message-meta";

  const timeSpan = document.createElement("span");
  timeSpan.textContent = formatTime(msg.created_at || msg.timestamp);
  meta.appendChild(timeSpan);

  if (msg.role === "assistant" && !msg.streaming && msg.content) {
    const copyBtn = document.createElement("button");
    copyBtn.className = "meta-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(msg.content);
      copyBtn.textContent = "Copied ✓";
      setTimeout(() => (copyBtn.textContent = "Copy"), 1500);
    });
    meta.appendChild(copyBtn);

    if (isLastAssistant) {
      const regenBtn = document.createElement("button");
      regenBtn.className = "meta-btn";
      regenBtn.textContent = "Regenerate";
      regenBtn.addEventListener("click", regenerateLastResponse);
      meta.appendChild(regenBtn);
    }
  }

  row.appendChild(meta);
  return { row, bubble };
}

function renderMessages() {
  const activeConv = conversations.find((c) => c.id === activeConversationId);
  chatTitle.textContent = activeConv ? activeConv.title : "New Conversation";

  Array.from(chatContainer.children).forEach((child) => {
    if (child !== welcomeScreen) child.remove();
  });

  if (activeMessages.length === 0) {
    welcomeScreen.style.display = "block";
    return;
  }

  welcomeScreen.style.display = "none";
  let lastAssistantIndex = -1;
  activeMessages.forEach((m, idx) => {
    if (m.role === "assistant") lastAssistantIndex = idx;
  });

  activeMessages.forEach((msg, idx) => {
    const { row } = createMessageElement(msg, idx === lastAssistantIndex);
    chatContainer.appendChild(row);
  });
  chatScroll.scrollTop = chatScroll.scrollHeight;
}

// ---------------- Streaming Chat Logic ----------------

function setStreamingUI(isStreaming) {
  if (isStreaming) {
    sendBtn.classList.add("streaming");
    sendBtn.title = "Stop generating";
    sendBtn.innerHTML =
      '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><rect x="5" y="5" width="14" height="14" rx="2"/></svg>';
  } else {
    sendBtn.classList.remove("streaming");
    sendBtn.title = "Send message";
    sendBtn.innerHTML =
      '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>';
  }
}

async function consumeSSEStream(endpoint, bodyObj) {
  const aiMsg = {
    role: "assistant",
    content: "",
    references: [],
    created_at: new Date().toISOString(),
    streaming: true,
    isError: false,
  };
  activeMessages.push(aiMsg);
  renderMessages();

  const lastRow = chatContainer.lastElementChild;
  const bubbleEl = lastRow ? lastRow.querySelector(".message-bubble") : null;

  activeAbortController = new AbortController();
  setStreamingUI(true);

  try {
    const response = await fetch(`${API_BASE}${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bodyObj),
      signal: activeAbortController.signal,
    });

    if (!response.ok || !response.body) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || `Server returned HTTP ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() || "";

      for (const evt of events) {
        const line = evt.trim();
        if (!line.startsWith("data:")) continue;
        const payload = JSON.parse(line.slice(5).trim());

        if (payload.error) {
          throw new Error(payload.error);
        }
        if (payload.token) {
          aiMsg.content += payload.token;
          if (bubbleEl) {
            bubbleEl.innerHTML = formatMarkdown(aiMsg.content);
            chatScroll.scrollTop = chatScroll.scrollHeight;
          }
        }
        if (payload.done) {
          if (payload.conversation_id) activeConversationId = payload.conversation_id;
          if (payload.conversation_title) chatTitle.textContent = payload.conversation_title;
          aiMsg.references = payload.references || [];
        }
      }
    }

    if (!aiMsg.content.trim()) {
      throw new Error("No response received from Ollama.");
    }
  } catch (err) {
    if (err.name === "AbortError") {
      aiMsg.content = aiMsg.content || "_Generation stopped._";
    } else {
      aiMsg.isError = true;
      aiMsg.content = `**Connection / Model Error:** ${err.message}`;
    }
  } finally {
    aiMsg.streaming = false;
    activeAbortController = null;
    setStreamingUI(false);
    await loadConversations(searchInput.value.trim());
    renderMessages();
  }
}

async function handleSend() {
  if (isRecordingVoice) {
    stopVoiceRecording({ forceAutoSend: true });
    return;
  }

  if (activeAbortController) {
    activeAbortController.abort();
    return;
  }

  const text = messageInput.value.trim();
  if (!text) return;

  activeMessages.push({
    role: "user",
    content: text,
    created_at: new Date().toISOString(),
  });

  messageInput.value = "";
  messageInput.style.height = "auto";
  renderMessages();

  await consumeSSEStream("/api/chat/stream", {
    conversation_id: activeConversationId,
    message: text,
    use_rag: useRag,
  });
}

async function regenerateLastResponse() {
  if (!activeConversationId || activeAbortController) return;

  let lastUserIdx = -1;
  for (let i = activeMessages.length - 1; i >= 0; i -= 1) {
    if (activeMessages[i].role === "user") {
      lastUserIdx = i;
      break;
    }
  }
  if (lastUserIdx === -1) return;

  activeMessages = activeMessages.slice(0, lastUserIdx + 1);
  renderMessages();

  await consumeSSEStream(`/api/chat/regenerate/${activeConversationId}?use_rag=${useRag}`, {});
}

// ---------------- Event Wiring ----------------

sendBtn.addEventListener("click", handleSend);

messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    handleSend();
  }
});

messageInput.addEventListener("input", () => {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 170)}px`;
});

newChatBtn.addEventListener("click", async () => {
  if (activeAbortController) activeAbortController.abort();
  await createConversation();
  messageInput.focus();
});

clearChatBtn.addEventListener("click", async () => {
  if (!activeConversationId) {
    activeMessages = [];
    renderMessages();
    return;
  }
  try {
    await apiJson(`/api/conversations/${activeConversationId}/messages`, { method: "DELETE" });
    activeMessages = [];
    await loadConversations(searchInput.value.trim());
    renderMessages();
  } catch (err) {
    showHint(`Clear failed: ${err.message}`);
  }
});

let searchTimer = null;
searchInput.addEventListener("input", () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    loadConversations(searchInput.value.trim());
  }, 180);
});

collapseSidebarBtn.addEventListener("click", () => appShell.classList.add("sidebar-collapsed"));
expandSidebarBtn.addEventListener("click", () => appShell.classList.remove("sidebar-collapsed"));
sidebarBackdrop.addEventListener("click", () => appShell.classList.add("sidebar-collapsed"));

themeToggleBtn.addEventListener("click", async () => {
  const current = document.documentElement.getAttribute("data-theme") || "dark";
  const next = current === "dark" ? "light" : "dark";
  applyTheme(next);
  try {
    await apiJson("/api/users/me", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ theme: next }),
    });
  } catch {
    // Theme still applies locally if DB is offline.
  }
});

// ---------------- Phase 3: Inline Voice Input ----------------

function formatElapsedSeconds(totalSec) {
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

function setRecordingUI(active, label = "Listening 0:00") {
  composerBox.classList.toggle("is-recording", active);
  voiceInlineBar.hidden = !active;
  voiceStatusLabel.textContent = label;
  micBtn.classList.toggle("is-recording", active);
  micBtn.title = active ? "Stop recording" : "Voice input (click to speak)";
  micBtn.setAttribute("aria-label", active ? "Stop recording" : "Voice input");
  micBtn.innerHTML = active ? STOP_REC_SVG : MIC_ICON_SVG;
}

function clearVoiceTimers() {
  if (voiceTimerInterval) {
    clearInterval(voiceTimerInterval);
    voiceTimerInterval = null;
  }
  if (voiceSilenceTimer) {
    clearTimeout(voiceSilenceTimer);
    voiceSilenceTimer = null;
  }
}

function syncVoiceTranscriptToInput() {
  const spoken = [voiceFinalTranscript, voiceInterimTranscript].filter(Boolean).join(" ").trim();
  const combined = [voicePrefixText, spoken].filter(Boolean).join(" ");
  messageInput.value = combined;
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 170)}px`;
}

async function finalizeVoiceTranscript(rawSpoken, shouldAutoSend) {
  const trimmedSpoken = rawSpoken.trim();
  if (!trimmedSpoken) {
    setRecordingUI(false);
    return;
  }

  // Show inline refining feedback inside the composer box while local Gemma fixes phonetic slips
  setRecordingUI(true, "Refining...");
  let finalSpoken = trimmedSpoken;
  try {
    const res = await apiJson("/api/chat/clean-transcript", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript: trimmedSpoken }),
    });
    if (res?.cleaned_text) {
      finalSpoken = res.cleaned_text;
    }
  } catch {
    // Graceful fallback to raw transcript if Ollama is unavailable
  }

  setRecordingUI(false);
  const fullMessage = [voicePrefixText, finalSpoken].filter(Boolean).join(" ").trim();
  messageInput.value = fullMessage;
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 170)}px`;

  if (shouldAutoSend && fullMessage && !activeAbortController) {
    await handleSend();
  } else {
    messageInput.focus();
  }
}

function stopVoiceRecording({ cancel = false, forceAutoSend = null } = {}) {
  if (!isRecordingVoice) return;
  isRecordingVoice = false;
  clearVoiceTimers();

  const captured = [voiceFinalTranscript, voiceInterimTranscript].filter(Boolean).join(" ").trim();
  const rec = speechRecognition;
  speechRecognition = null;

  if (rec) {
    rec.onresult = null;
    rec.onerror = null;
    rec.onend = null;
    try {
      rec.stop();
    } catch {
      // Ignore already-stopped recognition errors
    }
  }

  if (cancel || !captured) {
    setRecordingUI(false);
    if (cancel) {
      messageInput.value = voicePrefixText;
    }
    return;
  }

  const shouldSend = forceAutoSend !== null ? forceAutoSend : autoSendVoice;
  finalizeVoiceTranscript(captured, shouldSend);
}

function startVoiceRecording() {
  if (!SpeechRecognitionAPI) {
    showHint(
      "Voice input requires Chrome, Edge, or Safari Web Speech API support.",
      4500
    );
    return;
  }

  if (activeAbortController) {
    showHint("Wait for the current response or stop streaming first.");
    return;
  }

  voicePrefixText = messageInput.value.trim();
  voiceFinalTranscript = "";
  voiceInterimTranscript = "";
  voiceStartTime = Date.now();
  isRecordingVoice = true;

  const rec = new SpeechRecognitionAPI();
  rec.lang = navigator.language || "en-US";
  rec.continuous = true;
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  speechRecognition = rec;

  setRecordingUI(true, "Listening 0:00");
  voiceTimerInterval = setInterval(() => {
    const elapsed = Math.floor((Date.now() - voiceStartTime) / 1000);
    voiceStatusLabel.textContent = `Listening ${formatElapsedSeconds(elapsed)}`;
  }, 500);

  rec.onresult = (event) => {
    let finals = "";
    let interims = "";
    for (let i = 0; i < event.results.length; i += 1) {
      const text = event.results[i][0]?.transcript || "";
      if (event.results[i].isFinal) {
        finals += `${text} `;
      } else {
        interims += `${text} `;
      }
    }
    voiceFinalTranscript = finals.trim();
    voiceInterimTranscript = interims.trim();
    syncVoiceTranscriptToInput();

    // Auto-stop smoothly ~2.2 seconds after the speaker finishes talking
    if (voiceSilenceTimer) clearTimeout(voiceSilenceTimer);
    if (voiceFinalTranscript || voiceInterimTranscript) {
      voiceSilenceTimer = setTimeout(() => {
        if (isRecordingVoice) {
          stopVoiceRecording();
        }
      }, 2200);
    }
  };

  rec.onerror = (event) => {
    const code = event.error || "unknown";
    if (code === "not-allowed" || code === "service-not-allowed") {
      stopVoiceRecording({ cancel: true });
      showHint("Microphone permission denied. Please allow mic access in browser settings.", 4500);
      return;
    }
    if (code === "no-speech") {
      stopVoiceRecording({ cancel: true });
      showHint("No speech detected. Click the mic and try again.");
      return;
    }
    stopVoiceRecording({ cancel: true });
    showHint(`Voice input stopped (${code}).`, 3500);
  };

  rec.onend = () => {
    if (isRecordingVoice) {
      stopVoiceRecording();
    }
  };

  try {
    rec.start();
  } catch (err) {
    stopVoiceRecording({ cancel: true });
    showHint(`Could not start microphone: ${err.message}`);
  }
}

// Document uploads + drag-and-drop
attachBtn.addEventListener("click", () => docFileInput.click());
sidebarUploadBtn.addEventListener("click", () => docFileInput.click());
docFileInput.addEventListener("change", () => handleUploadFiles(docFileInput.files));

composerBox.addEventListener("dragover", (e) => {
  e.preventDefault();
  composerBox.classList.add("is-dragover");
});
composerBox.addEventListener("dragleave", () => {
  composerBox.classList.remove("is-dragover");
});
composerBox.addEventListener("drop", (e) => {
  e.preventDefault();
  composerBox.classList.remove("is-dragover");
  if (e.dataTransfer?.files?.length) {
    handleUploadFiles(e.dataTransfer.files);
  }
});

// Delegated copy handler for Markdown code blocks
chatContainer.addEventListener("click", async (e) => {
  const btn = e.target.closest(".code-copy-btn");
  if (!btn) return;
  const code = btn.closest(".code-block-wrap")?.querySelector("code")?.textContent || "";
  if (!code) return;
  await navigator.clipboard.writeText(code);
  btn.textContent = "Copied ✓";
  setTimeout(() => (btn.textContent = "Copy"), 1500);
});

// Starter prompts & RAG toggle
starterPrompts?.addEventListener("click", (e) => {
  const chip = e.target.closest(".starter-chip");
  if (!chip) return;
  messageInput.value = chip.dataset.prompt || "";
  handleSend();
});

ragToggleBtn.addEventListener("click", () => {
  useRag = !useRag;
  ragToggleBtn.classList.toggle("active", useRag);
  ragToggleBtn.textContent = useRag ? "Docs RAG: On" : "Docs RAG: Off";
  showHint(
    useRag
      ? "Document RAG enabled: answers will search your uploaded files."
      : "Document RAG paused: Gemma will answer using general knowledge only."
  );
});

closeDocPreviewBtn.addEventListener("click", () => docPreviewModal.classList.remove("open"));
docPreviewModal.addEventListener("click", (e) => {
  if (e.target === docPreviewModal) docPreviewModal.classList.remove("open");
});

// Voice button toggles recording <-> stop cleanly inside .composer-box
micBtn.addEventListener("click", () => {
  if (isRecordingVoice) {
    stopVoiceRecording();
  } else {
    startVoiceRecording();
  }
});

// Settings Modal
openSettingsBtn.addEventListener("click", () => settingsModal.classList.add("open"));
profileBtn.addEventListener("click", () => settingsModal.classList.add("open"));
closeSettingsBtn.addEventListener("click", () => settingsModal.classList.remove("open"));
settingsModal.addEventListener("click", (e) => {
  if (e.target === settingsModal) settingsModal.classList.remove("open");
});

saveSettingsBtn.addEventListener("click", async () => {
  autoSendVoice = Boolean(settingAutoSendVoice.checked);
  localStorage.setItem(VOICE_AUTOSEND_KEY, String(autoSendVoice));
  const payload = {
    name: settingName.value.trim() || "Nissi Grace",
    email: settingEmail.value.trim(),
    theme: settingTheme.value,
  };
  try {
    const updated = await apiJson("/api/users/me", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    renderProfile(updated);
    settingsModal.classList.remove("open");
  } catch (err) {
    showHint(`Failed to save settings: ${err.message}`);
  }
});

clearAllHistoryBtn.addEventListener("click", async () => {
  try {
    await apiJson("/api/conversations", { method: "DELETE" });
    conversations = [];
    activeConversationId = null;
    activeMessages = [];
    renderSidebar();
    renderMessages();
    settingsModal.classList.remove("open");
  } catch (err) {
    showHint(`Failed to clear history: ${err.message}`);
  }
});

// ---------------- Initialize ----------------

async function initApp() {
  applyTheme(localStorage.getItem(THEME_STORAGE_KEY) || "dark");
  if (settingAutoSendVoice) {
    settingAutoSendVoice.checked = autoSendVoice;
  }
  await Promise.all([
    loadUserProfile(),
    loadConversations(),
    loadDocuments(),
    refreshHealth(),
  ]);
  if (conversations.length > 0 && !activeConversationId) {
    await selectConversation(conversations[0].id);
  } else {
    renderMessages();
  }
  setInterval(refreshHealth, 15000);
}

initApp();
