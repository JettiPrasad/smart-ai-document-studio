(() => {
  const state = {
    activeDoc: null,
    lastResult: null, // { title, docName, markdown, plainText, jsonData, isJson }
    lastFailedRetry: null,
  };

  // Elements
  const navItems = document.querySelectorAll(".nav-item");
  const views = document.querySelectorAll(".view");
  const sidebar = document.getElementById("sidebar");
  const sidebarBackdrop = document.getElementById("sidebarBackdrop");
  const fileInput = document.getElementById("fileInput");
  const dropzone = document.getElementById("dropzone");

  const emptyLandingState = document.getElementById("emptyLandingState");
  const uploadProgressCard = document.getElementById("uploadProgressCard");
  const uploadProgressTitle = document.getElementById("uploadProgressTitle");
  const activeWorkspace = document.getElementById("activeWorkspace");

  const alertBanner = document.getElementById("alertBanner");
  const alertMessage = document.getElementById("alertMessage");
  const alertRetryBtn = document.getElementById("alertRetryBtn");

  const aiLoadingBox = document.getElementById("aiLoadingBox");
  const aiLoadingText = document.getElementById("aiLoadingText");
  const resultPanel = document.getElementById("resultPanel");
  const resultTitle = document.getElementById("resultTitle");
  const resultDocName = document.getElementById("resultDocName");
  const resultOutput = document.getElementById("resultOutput");

  const extractConfigPanel = document.getElementById("extractConfigPanel");
  const qaChatPanel = document.getElementById("qaChatPanel");
  const chatMessages = document.getElementById("chatMessages");

  // Theme persistence
  function applyTheme(theme) {
    const resolved = theme === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = resolved;
    try {
      localStorage.setItem("smartcli_theme", resolved);
    } catch {
      // Ignore storage restrictions
    }
    const label = document.getElementById("themeToggleLabel");
    const settingsVal = document.getElementById("settingsThemeValue");
    if (label) label.textContent = resolved === "dark" ? "Light mode" : "Dark mode";
    if (settingsVal) settingsVal.textContent = resolved === "dark" ? "Dark" : "Light";
  }

  (function initTheme() {
    let saved = "light";
    try {
      saved = localStorage.getItem("smartcli_theme") || "light";
    } catch {
      saved = "light";
    }
    applyTheme(saved);
  })();

  document.getElementById("themeToggleBtn").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(next);
  });

  // Alerts
  function showAlert(message, isSuccess = false, retryFn = null) {
    alertMessage.textContent = message;
    alertBanner.classList.remove("hidden", "info");
    if (isSuccess) alertBanner.classList.add("info");
    if (retryFn) {
      state.lastFailedRetry = retryFn;
      alertRetryBtn.classList.remove("hidden");
    } else {
      state.lastFailedRetry = null;
      alertRetryBtn.classList.add("hidden");
    }
  }

  function clearAlert() {
    alertBanner.classList.add("hidden");
    alertRetryBtn.classList.add("hidden");
    state.lastFailedRetry = null;
  }

  alertRetryBtn.addEventListener("click", () => {
    const fn = state.lastFailedRetry;
    clearAlert();
    if (typeof fn === "function") fn();
  });

  function formatBytes(bytes) {
    if (!bytes && bytes !== 0) return "N/A";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  // Safe formatted renderer (no raw HTML injection)
  function renderSafeFormattedOutput(container, text, isJson = false) {
    container.innerHTML = "";
    if (isJson) {
      const pre = document.createElement("pre");
      pre.textContent = text;
      container.appendChild(pre);
      return;
    }

    const lines = String(text || "").split(/\r?\n/);
    let currentList = null;
    let inCodeBlock = false;
    let codeLines = [];

    const flushList = () => {
      if (currentList) {
        container.appendChild(currentList);
        currentList = null;
      }
    };

    for (const line of lines) {
      const trimmed = line.trim();
      if (trimmed.startsWith("```")) {
        flushList();
        if (!inCodeBlock) {
          inCodeBlock = true;
          codeLines = [];
        } else {
          const pre = document.createElement("pre");
          pre.textContent = codeLines.join("\n");
          container.appendChild(pre);
          inCodeBlock = false;
          codeLines = [];
        }
        continue;
      }

      if (inCodeBlock) {
        codeLines.push(line);
        continue;
      }

      if (!trimmed) {
        flushList();
        continue;
      }

      if (/^#{1,4}\s+/.test(trimmed)) {
        flushList();
        const h = document.createElement("h4");
        h.textContent = trimmed.replace(/^#{1,4}\s+/, "");
        container.appendChild(h);
      } else if (/^[-*•]\s+/.test(trimmed)) {
        if (!currentList) currentList = document.createElement("ul");
        const li = document.createElement("li");
        li.textContent = trimmed.replace(/^[-*•]\s+/, "");
        currentList.appendChild(li);
      } else {
        flushList();
        const p = document.createElement("p");
        p.textContent = trimmed;
        container.appendChild(p);
      }
    }
    flushList();
    if (inCodeBlock && codeLines.length) {
      const pre = document.createElement("pre");
      pre.textContent = codeLines.join("\n");
      container.appendChild(pre);
    }
  }

  // Navigation
  function closeMobileSidebar() {
    sidebar.classList.remove("open");
    sidebarBackdrop.classList.add("hidden");
  }

  function switchView(viewKey) {
    clearAlert();
    navItems.forEach((btn) => btn.classList.toggle("active", btn.dataset.view === viewKey));
    views.forEach((v) => v.classList.toggle("active", v.id === `view-${viewKey}`));
    if (viewKey === "history" || viewKey === "dashboard") {
      refreshHistory();
    }
    if (viewKey === "documents") {
      renderDocumentsPage();
    }
    closeMobileSidebar();
  }

  navItems.forEach((btn) => btn.addEventListener("click", () => switchView(btn.dataset.view)));
  document.getElementById("mobileMenuBtn").addEventListener("click", () => {
    sidebar.classList.toggle("open");
    sidebarBackdrop.classList.toggle("hidden", !sidebar.classList.contains("open"));
  });
  sidebarBackdrop.addEventListener("click", closeMobileSidebar);

  // Help panel
  const helpPanel = document.getElementById("helpPanel");
  document.getElementById("helpToggleBtn").addEventListener("click", () => helpPanel.classList.toggle("hidden"));
  document.getElementById("closeHelpBtn").addEventListener("click", () => helpPanel.classList.add("hidden"));

  // Document State Rendering
  function renderDocumentsPage() {
    const body = document.getElementById("documentsViewBody");
    body.innerHTML = "";
    if (!state.activeDoc) {
      const p = document.createElement("p");
      p.className = "empty-state";
      p.textContent = "No document is currently loaded. Upload a document from Dashboard or click Upload above.";
      body.appendChild(p);
      return;
    }

    const doc = state.activeDoc;
    const grid = document.createElement("div");
    grid.className = "settings-grid";
    [
      ["Filename", doc.filename],
      ["Format", String(doc.file_type).toUpperCase()],
      ["File size", formatBytes(doc.file_size)],
      ["Word count", String(doc.word_count)],
      ["Pages / Sections", String(doc.page_count)],
      ["Status", "READY"],
    ].forEach(([k, v]) => {
      const box = document.createElement("div");
      box.className = "setting-item";
      const s = document.createElement("span");
      s.textContent = k;
      const b = document.createElement("strong");
      b.textContent = v;
      box.append(s, b);
      grid.appendChild(box);
    });
    body.appendChild(grid);
  }

  function renderWorkspaceState(doc) {
    state.activeDoc = doc && doc.loaded ? doc : null;
    const topbarSub = document.getElementById("topbarContextText");

    if (!state.activeDoc) {
      emptyLandingState.classList.remove("hidden");
      activeWorkspace.classList.add("hidden");
      topbarSub.textContent = "Document-first AI workspace";
      renderDocumentsPage();
      return;
    }

    emptyLandingState.classList.add("hidden");
    activeWorkspace.classList.remove("hidden");
    topbarSub.textContent = `Active document: ${doc.filename}`;

    document.getElementById("wsFilename").textContent = doc.filename;
    const strip = document.getElementById("wsMetaStrip");
    strip.innerHTML = "";
    [
      ["Format", String(doc.file_type).toUpperCase()],
      ["Size", formatBytes(doc.file_size)],
      ["Words", String(doc.word_count)],
      ["Pages", String(doc.page_count)],
    ].forEach(([label, val]) => {
      const span = document.createElement("span");
      span.textContent = `${label}: `;
      const strong = document.createElement("strong");
      strong.textContent = val;
      span.appendChild(strong);
      strip.appendChild(span);
    });

    renderDocumentsPage();
  }

  async function refreshDocument() {
    const res = await fetch("/api/document");
    if (res.ok) renderWorkspaceState(await res.json());
  }

  async function removeDocument() {
    clearAlert();
    const res = await fetch("/api/document", { method: "DELETE" });
    if (res.ok) {
      state.lastResult = null;
      resultPanel.classList.add("hidden");
      extractConfigPanel.classList.add("hidden");
      qaChatPanel.classList.add("hidden");
      chatMessages.innerHTML = '<p class="empty-state">Ask a question below to start a conversation about this document.</p>';
      renderWorkspaceState({ loaded: false });
      showAlert("Document removed from current session.", true);
    }
  }

  async function uploadFile(file) {
    clearAlert();
    uploadProgressTitle.textContent = `Uploading and parsing ${file.name}...`;
    emptyLandingState.classList.add("hidden");
    uploadProgressCard.classList.remove("hidden");
    console.debug("[smartcli] UPLOAD_STARTED", { filename: file.name, size: file.size });

    const formData = new FormData();
    formData.append("file", file);
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 60000);

    try {
      const res = await fetch("/api/upload", {
        method: "POST",
        body: formData,
        signal: controller.signal,
      });
      const rawText = await res.text();
      let data = {};
      try {
        data = rawText ? JSON.parse(rawText) : {};
      } catch {
        throw new Error(`Server returned an unexpected response (HTTP ${res.status}).`);
      }
      if (!res.ok) throw new Error(data.detail || `Upload failed (HTTP ${res.status}).`);
      if (!data || data.loaded !== true) throw new Error("Server response did not confirm document load.");

      console.debug("[smartcli] UPLOAD_COMPLETED", { filename: data.filename, words: data.word_count });
      // Reset per-document panels for the newly loaded document
      resultPanel.classList.add("hidden");
      extractConfigPanel.classList.add("hidden");
      qaChatPanel.classList.add("hidden");
      chatMessages.innerHTML = '<p class="empty-state">Ask a question below to start a conversation about this document.</p>';

      renderWorkspaceState(data);
      switchView("dashboard");
      await refreshHistory();
      showAlert(`Ready: '${data.filename}' (${data.word_count} words) loaded locally.`, true);
    } catch (err) {
      const msg =
        err && err.name === "AbortError"
          ? "Upload timed out after 60 seconds. Please try again."
          : (err && err.message) || "Upload failed.";
      console.error("[smartcli] UPLOAD_FAILED", msg);
      renderWorkspaceState(state.activeDoc ? state.activeDoc : { loaded: false });
      showAlert(msg, false, () => fileInput.click());
    } finally {
      clearTimeout(timeoutId);
      uploadProgressCard.classList.add("hidden");
      fileInput.value = "";
    }
  }

  // Upload triggers
  document.getElementById("browseFileBtn").addEventListener("click", () => fileInput.click());
  document.getElementById("replaceDocBtn").addEventListener("click", () => fileInput.click());
  document.getElementById("docsUploadBtn").addEventListener("click", () => fileInput.click());
  document.getElementById("removeDocBtn").addEventListener("click", removeDocument);

  fileInput.addEventListener("change", (e) => {
    if (e.target.files.length) uploadFile(e.target.files[0]);
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]);
  });

  // AI Operations
  function setAiLoading(active, text = "Processing with Gemini AI...") {
    aiLoadingText.textContent = text;
    aiLoadingBox.classList.toggle("hidden", !active);
  }

  function displayOperationResult(title, displayText, markdown, plainText, jsonData, isJson = false) {
    state.lastResult = {
      title,
      docName: state.activeDoc ? state.activeDoc.filename : "",
      markdown,
      plainText,
      jsonData,
      isJson,
    };
    resultTitle.textContent = title;
    resultDocName.textContent = state.activeDoc ? `Document: ${state.activeDoc.filename}` : "";
    renderSafeFormattedOutput(resultOutput, displayText, isJson);
    document.getElementById("exportJsonBtn").classList.toggle("hidden", !jsonData);
    resultPanel.classList.remove("hidden");
    resultPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function runSummary(mode) {
    clearAlert();
    setAiLoading(true, `Generating ${mode} summary...`);
    try {
      const res = await fetch("/api/summarize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode, length: "medium" }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Summarization failed.");
      const label = `${mode.charAt(0).toUpperCase() + mode.slice(1)} Summary`;
      displayOperationResult(label, data.summary, data.markdown, data.plain_text, data.json_data, false);
      await refreshHistory();
    } catch (err) {
      showAlert(err.message, false, () => runSummary(mode));
    } finally {
      setAiLoading(false);
    }
  }

  async function runAnalyze() {
    clearAlert();
    setAiLoading(true, "Running complete document analysis...");
    try {
      const res = await fetch("/api/analyze", { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Document analysis failed.");
      displayOperationResult(
        "Complete Document Analysis",
        data.markdown,
        data.markdown,
        data.markdown,
        data.json_data,
        false
      );
      await refreshHistory();
    } catch (err) {
      showAlert(err.message, false, runAnalyze);
    } finally {
      setAiLoading(false);
    }
  }

  // Operation Cards click handler
  document.querySelectorAll(".op-card").forEach((card) => {
    card.addEventListener("click", () => {
      document.querySelectorAll(".op-card").forEach((c) => c.classList.remove("active-card"));
      card.classList.add("active-card");
      const op = card.dataset.op;

      extractConfigPanel.classList.toggle("hidden", op !== "extract");
      qaChatPanel.classList.toggle("hidden", op !== "ask");

      if (op === "summary-simple") runSummary("simple");
      else if (op === "summary-detailed") runSummary("detailed");
      else if (op === "summary-executive") runSummary("executive");
      else if (op === "analyze") runAnalyze();
      else if (op === "extract") extractConfigPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
      else if (op === "ask") {
        qaChatPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
        document.getElementById("chatInput").focus();
      }
    });
  });

  // Extract Config
  const extractModeSelect = document.getElementById("extractModeSelect");
  extractModeSelect.addEventListener("change", () => {
    document.getElementById("customFieldsRow").classList.toggle("hidden", extractModeSelect.value !== "fields");
    document.getElementById("customSchemaRow").classList.toggle("hidden", extractModeSelect.value !== "schema");
  });
  document.getElementById("closeExtractConfigBtn").addEventListener("click", () => {
    extractConfigPanel.classList.add("hidden");
  });

  async function runExtraction() {
    clearAlert();
    const mode = extractModeSelect.value;
    const payload = { mode };
    if (mode === "fields") {
      payload.fields = document.getElementById("customFieldsInput").value;
    } else if (mode === "schema") {
      try {
        payload.schema_json = JSON.parse(document.getElementById("customSchemaInput").value);
      } catch {
        showAlert("Invalid JSON in Custom JSON Schema field.");
        return;
      }
    }

    setAiLoading(true, "Extracting structured JSON...");
    try {
      const res = await fetch("/api/extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Extraction failed.");
      const pretty = JSON.stringify(data.data, null, 2);
      displayOperationResult("Structured Data Extraction", pretty, data.markdown, pretty, data.json_data, true);
      await refreshHistory();
    } catch (err) {
      showAlert(err.message, false, runExtraction);
    } finally {
      setAiLoading(false);
    }
  }
  document.getElementById("runExtractBtn").addEventListener("click", runExtraction);

  // Q&A Chat
  document.getElementById("clearChatBtn").addEventListener("click", () => {
    chatMessages.innerHTML = '<p class="empty-state">Ask a question below to start a conversation about this document.</p>';
  });
  document.getElementById("backToWorkspaceBtn").addEventListener("click", () => {
    qaChatPanel.classList.add("hidden");
    document.getElementById("opsGrid").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  document.getElementById("chatForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearAlert();
    const input = document.getElementById("chatInput");
    const question = input.value.trim();
    if (!question) return;

    const empty = chatMessages.querySelector(".empty-state");
    if (empty) empty.remove();

    const userBubble = document.createElement("div");
    userBubble.className = "chat-msg chat-user";
    userBubble.textContent = question;
    chatMessages.appendChild(userBubble);
    input.value = "";
    chatMessages.scrollTop = chatMessages.scrollHeight;

    setAiLoading(true, "Searching document and generating grounded answer...");
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Q&A request failed.");

      const aiBubble = document.createElement("div");
      aiBubble.className = "chat-msg chat-ai";
      const ansText = document.createElement("div");
      ansText.textContent = data.answer;
      aiBubble.appendChild(ansText);

      if (data.citations && data.citations.length) {
        const cite = document.createElement("div");
        cite.className = "chat-citations";
        cite.textContent = `References: ${data.citations.join(", ")}`;
        aiBubble.appendChild(cite);
      }
      chatMessages.appendChild(aiBubble);
      chatMessages.scrollTop = chatMessages.scrollHeight;
      await refreshHistory();
    } catch (err) {
      showAlert(err.message);
    } finally {
      setAiLoading(false);
    }
  });

  // Result Actions
  document.getElementById("copyResultBtn").addEventListener("click", async () => {
    if (!state.lastResult) return;
    await navigator.clipboard.writeText(state.lastResult.plainText || state.lastResult.markdown || "");
    showAlert("Result copied to clipboard.", true);
  });

  document.getElementById("runAnotherBtn").addEventListener("click", () => {
    document.getElementById("opsGrid").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  async function exportResult(format) {
    if (!state.lastResult) return;
    const res = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        format,
        title: state.lastResult.title,
        content_markdown: state.lastResult.markdown || "",
        content_text: state.lastResult.plainText || "",
        content_json: state.lastResult.jsonData || null,
      }),
    });
    if (!res.ok) {
      showAlert("Failed to export result.");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `smartcli_result.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  document.getElementById("downloadTxtBtn").addEventListener("click", () => exportResult("txt"));
  document.getElementById("exportMdBtn").addEventListener("click", () => exportResult("md"));
  document.getElementById("exportJsonBtn").addEventListener("click", () => exportResult("json"));

  // History
  async function refreshHistory() {
    const res = await fetch("/api/history");
    if (!res.ok) return;
    const data = await res.json();
    const items = data.history || [];

    const landingCard = document.getElementById("landingRecentCard");
    const landingList = document.getElementById("landingRecentList");
    landingList.innerHTML = "";
    if (items.length) {
      landingCard.classList.remove("hidden");
      const ul = document.createElement("ul");
      ul.className = "help-list";
      items.slice(0, 5).forEach((item) => {
        const li = document.createElement("li");
        li.textContent = `${item.operation} — ${item.document_name} (${item.timestamp})`;
        ul.appendChild(li);
      });
      landingList.appendChild(ul);
    } else {
      landingCard.classList.add("hidden");
    }

    const container = document.getElementById("historyTableContainer");
    container.innerHTML = "";
    if (!items.length) {
      const p = document.createElement("p");
      p.className = "empty-state";
      p.textContent = "No operations recorded in this session yet.";
      container.appendChild(p);
      return;
    }

    const table = document.createElement("table");
    table.className = "history-table";
    const thead = document.createElement("thead");
    thead.innerHTML = "<tr><th>Operation</th><th>Document</th><th>Time</th><th>Status</th></tr>";
    const tbody = document.createElement("tbody");
    items.forEach((row) => {
      const tr = document.createElement("tr");
      [row.operation, row.document_name, row.timestamp, row.available ? "Available" : "N/A"].forEach((val) => {
        const td = document.createElement("td");
        td.textContent = val;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.append(thead, tbody);
    container.appendChild(table);
  }

  // Initialize
  refreshDocument();
  refreshHistory();
})();
