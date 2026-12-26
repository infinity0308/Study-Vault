  const initialData = JSON.parse(document.getElementById("chat-initial-data").textContent);
  let activeConversationId = initialData.activeConversationId || "";
  let activeScopeType = "all";
  let activeScopeId = "";
  let activeScopeName = "All documents";
  let lastQuestionAsked = "";
  let scopeDocProcessing = false;
  let currentSourcesMap = initialData.sourcesMap || {};

  const homeView = document.getElementById("home-view");
  const conversationView = document.getElementById("conversation-view");
  const conversationViewport = document.getElementById("conversation-viewport");
  const loadingTurn = document.getElementById("loading-turn");
  const errorBanner = document.getElementById("error-banner");
  const errorBannerText = document.getElementById("error-banner-text");
  const sourcePanel = document.getElementById("source-panel");
  const toggleSourcesBtn = document.getElementById("toggle-sources-btn");
  const closeSourcesBtn = document.getElementById("close-sources-btn");
  const sourceCountSpan = document.getElementById("source-count");
  const topbarSourceBadge = document.getElementById("topbar-source-badge");
  const sourcesListContainer = document.getElementById("sources-list-container");
  const input = document.getElementById("question-input");
  const sendBtn = document.getElementById("send-btn");
  const askForm = document.getElementById("ask-form");

  const initialDocParam = initialData.initialDocParam || "";
  const initialColParam = initialData.initialColParam || "";
  const wantedScope = initialDocParam || initialColParam;
  if (wantedScope) {
    const btn = document.querySelector(`.scope-item-btn[data-scope-id="${wantedScope}"]`);
    if (btn) btn.click();
  }

  if (initialData.lastTurnId && (currentSourcesMap[initialData.lastTurnId] || []).length) {
    showTurnSources(initialData.lastTurnId, false);
  }

  function setupAutoGrow(textarea) {
    if (!textarea) return;
    textarea.addEventListener("input", () => {
      textarea.style.height = "auto";
      textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
    });
    textarea.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        askForm.dispatchEvent(new Event("submit", { cancelable: true }));
      }
    });
  }
  setupAutoGrow(input);
  askForm.addEventListener("submit", handleFormSubmit);

  function toggleScopeMenu(e) {
    if (e) e.stopPropagation();
    const dropdown = document.getElementById("scope-dropdown");
    if (!dropdown) return;
    dropdown.style.display = dropdown.style.display === "flex" ? "none" : "flex";
  }
  document.addEventListener("click", () => {
    const dropdown = document.getElementById("scope-dropdown");
    if (dropdown) dropdown.style.display = "none";
  });

  function selectScope(type, label, id = "") {
    activeScopeType = type;
    activeScopeId = id;
    activeScopeName = label;
    document.querySelectorAll(".active-scope-text").forEach(el => el.textContent = label);
    const topbarLabel = document.getElementById("current-scope-label");
    if (topbarLabel) topbarLabel.textContent = label;
    document.querySelectorAll(".scope-item-btn").forEach(btn => {
      btn.classList.toggle("selected", btn.dataset.scopeId === id && btn.textContent.trim().includes(label));
    });
    const dropdown = document.getElementById("scope-dropdown");
    if (dropdown) dropdown.style.display = "none";
  }

  function triggerFileUpload() {
    const el = document.getElementById("direct-pdf-input");
    if (el) el.click();
  }

  async function handleDirectFileUpload(e) {
    const file = e.target.files[0];
    if (!file) return;
    const indicator = document.getElementById("upload-indicator");
    if (indicator) { indicator.style.display = "inline"; indicator.textContent = `Uploading ${file.name}`; }
    const formData = new FormData();
    formData.append("file", file);
    formData.append("title", file.name.replace(/\.[^/.]+$/, ""));
    try {
      const res = await fetch("/api/v1/documents/", {
        method: "POST",
        headers: { "X-CSRFToken": getCsrfToken() },
        body: formData,
      });
      if (!res.ok) {
        if (indicator) indicator.textContent = "Upload failed";
        showToast("PDF upload failed", "error");
        return;
      }
      const docData = await res.json();
      showToast(`Uploaded "${docData.title}"`, "success");
      selectScope("doc", docData.title, docData.id);
      const hint = document.querySelector(".upload-hint");
      if (hint) hint.style.display = "none";
      // Ingestion is async now: poll until READY so an immediate question
      // scoped to this document does not fail with "not ready".
      scopeDocProcessing = docData.status !== "READY";
      if (docData.status !== "READY") {
        if (indicator) indicator.textContent = `Processing ${docData.title}…`;
        const deadline = Date.now() + 600000;
        while (Date.now() < deadline) {
          await new Promise((r) => setTimeout(r, 2000));
          const pollRes = await fetch(`/api/v1/documents/${docData.id}/`);
          if (!pollRes.ok) break;
          const polled = await pollRes.json();
          if (polled.status === "READY") {
            if (indicator) indicator.textContent = `Ready: ${docData.title}`;
            showToast(`"${docData.title}" is ready`, "success");
            break;
          }
          if (polled.status === "FAILED") {
            if (indicator) indicator.textContent = "Processing failed";
            showToast(`"${docData.title}" failed to process`, "error");
            break;
          }
        }
        scopeDocProcessing = false;
      }
    } catch (err) {
      if (indicator) indicator.textContent = "Network error";
      showToast("Network error uploading PDF", "error");
    } finally {
      e.target.value = "";
      setTimeout(() => { if (indicator) indicator.style.display = "none"; }, 3000);
    }
  }

  function populatePrompt(text) {
    if (!input) return;
    input.value = text;
    input.focus();
    input.dispatchEvent(new Event("input"));
  }

  async function handleFormSubmit(e) {
    e.preventDefault();
    const qText = input.value.trim();
    if (!qText) return;
    if (scopeDocProcessing && activeScopeType === "doc") {
      showToast(`"${activeScopeName}" is still processing`, "info");
      return;
    }
    lastQuestionAsked = qText;
    input.value = "";
    input.style.height = "auto";
    sendBtn.disabled = true;

    if (homeView.style.display !== "none") {
      homeView.style.display = "none";
      conversationView.style.display = "flex";
    }
    appendUserMessage(qText);
    loadingTurn.style.display = "flex";
    errorBanner.style.display = "none";
    scrollToBottom();

    const payload = { question: qText, top_k: 5 };
    if (activeConversationId) payload.conversation_id = activeConversationId;
    if (activeScopeType === "doc" && activeScopeId) payload.document_ids = [activeScopeId];
    else if (activeScopeType === "collection" && activeScopeId) payload.collection_id = activeScopeId;

    try {
      const res = await fetch("/api/v1/ask/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
        body: JSON.stringify(payload),
      });
      loadingTurn.style.display = "none";
      sendBtn.disabled = false;
      if (!res.ok) {
        let errDetail = "An error occurred while answering your question.";
        try {
          const errJson = await res.json();
          errDetail = errJson.error || errDetail;
        } catch (_) { errDetail = `Server error HTTP ${res.status}`; }
        errorBannerText.textContent = errDetail;
        errorBanner.style.display = "flex";
        input.value = qText;
        input.focus();
        return;
      }
      const data = await res.json();
      if (data.conversation_id && data.conversation_id !== activeConversationId) {
        activeConversationId = data.conversation_id;
        window.history.pushState(null, "", `/c/${activeConversationId}/`);
        const topbarTitle = document.getElementById("topbar-title");
        if (topbarTitle && data.conversation_title) topbarTitle.textContent = data.conversation_title;
        addConversationToSidebar(data.conversation_id, data.conversation_title || qText);
      }
      const turnId = data.question_id || ("turn-" + Date.now());
      currentSourcesMap[turnId] = data.sources || [];
      appendAssistantMessage(turnId, data.answer, data.grounded, data.insufficient_context, data.sources || []);
      if (data.sources && data.sources.length) showTurnSources(turnId, false);
      scrollToBottom();
      input.focus();
    } catch (err) {
      loadingTurn.style.display = "none";
      sendBtn.disabled = false;
      errorBannerText.textContent = "Network error connecting to StudyVault.";
      errorBanner.style.display = "flex";
      input.value = qText;
    }
  }

  function retryLastQuestion() {
    errorBanner.style.display = "none";
    if (lastQuestionAsked) {
      input.value = lastQuestionAsked;
      askForm.dispatchEvent(new Event("submit", { cancelable: true }));
    }
  }

  function regenerateTurn(question) {
    input.value = question;
    askForm.dispatchEvent(new Event("submit", { cancelable: true }));
  }

  function appendUserMessage(text) {
    const turn = document.createElement("div");
    turn.className = "message-turn user-turn";
    const bubble = document.createElement("div");
    bubble.className = "user-message-bubble";
    bubble.textContent = text;
    turn.appendChild(bubble);
    conversationView.appendChild(turn);
  }

  function appendAssistantMessage(turnId, rawAnswer, isGrounded, isInsufficient, sources) {
    const turn = document.createElement("div");
    turn.className = "message-turn assistant-turn";
    turn.id = `turn-a-${turnId}`;
    turn.dataset.turnId = turnId;
    let abstentionHtml = "";
    if (isInsufficient || !isGrounded) {
      abstentionHtml = `
        <div class="abstention-banner">
          <div class="abstention-title">Not enough in your notes</div>
          <p class="abstention-text">The selected documents do not cover this yet. Try searching all documents, or rephrase with the exact terms from your notes.</p>
        </div>`;
    }
    const badgeClass = isGrounded ? "badge-grounded" : "badge-abstained";
    const badgeText = isGrounded ? "From your notes" : "No supporting passages";
    turn.innerHTML = `
      <div class="assistant-meta"><span>Answer</span><span class="turn-badge ${badgeClass}">${badgeText}</span></div>
      ${abstentionHtml}
      <div class="assistant-body rendered-markdown">${renderMarkdown(rawAnswer, sources)}</div>
      <div class="turn-actions">
        <button type="button" class="text-action-btn" onclick="copyTurnAnswer('${turnId}')">Copy</button>
        ${sources && sources.length ? `<button type="button" class="text-action-btn" onclick="showTurnSources('${turnId}')">Sources (${sources.length})</button>` : ''}
        <button type="button" class="text-action-btn" onclick="regenerateTurn('${escapeHtml(lastQuestionAsked)}')">Regenerate</button>
      </div>`;
    conversationView.appendChild(turn);
    renderMathIn(turn);
  }

  function scrollToBottom() {
    requestAnimationFrame(() => { conversationViewport.scrollTop = conversationViewport.scrollHeight; });
  }

  async function copyTurnAnswer(turnId) {
    const turnEl = document.getElementById(`turn-a-${turnId}`);
    if (!turnEl) return;
    const bodyEl = turnEl.querySelector(".assistant-body");
    if (!bodyEl) return;
    const text = bodyEl.innerText || bodyEl.textContent;
    try {
      await navigator.clipboard.writeText(text);
      showToast("Answer copied", "success");
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (__) { ok = false; }
      ta.remove();
      showToast(ok ? "Answer copied" : "Copy failed", ok ? "success" : "error");
    }
  }

  function toggleSourcePanel(forceOpen) {
    const open = forceOpen !== undefined ? forceOpen : sourcePanel.classList.contains("panel-closed");
    sourcePanel.classList.toggle("panel-closed", !open);
  }
  if (toggleSourcesBtn) toggleSourcesBtn.addEventListener("click", () => toggleSourcePanel());
  if (closeSourcesBtn) closeSourcesBtn.addEventListener("click", () => toggleSourcePanel(false));

  function showTurnSources(turnId, openPanel = true) {
    const sources = currentSourcesMap[turnId] || [];
    sourceCountSpan.textContent = sources.length;
    if (sources.length > 0) {
      topbarSourceBadge.style.display = "inline-flex";
      topbarSourceBadge.textContent = sources.length;
    } else {
      topbarSourceBadge.style.display = "none";
    }
    if (!sources.length) {
      sourcesListContainer.innerHTML = `<p class="source-empty-state">No document sources cited for this response.</p>`;
    } else {
      sourcesListContainer.innerHTML = sources.map((s, idx) => `
        <article class="source-card" id="source-card-${turnId}-${idx}">
          <div class="source-card-head">
            <span class="source-card-doc" title="${escapeHtml(s.document_title)}">${escapeHtml(s.document_title)}</span>
            <span class="source-card-page">${s.page ? `Page ${s.page}` : 'Section'}</span>
          </div>
          <p class="source-card-excerpt">&ldquo;${escapeHtml(s.excerpt)}&rdquo;</p>
          <a href="/library/documents/${s.document_id}/preview/" target="_blank" class="source-open-btn">View document</a>
        </article>`).join("");
    }
    if (openPanel) toggleSourcePanel(true);
  }

  function highlightSourceCard(cardId) {
    toggleSourcePanel(true);
    const card = document.getElementById(cardId);
    if (card) {
      card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      card.classList.add("highlighted");
      setTimeout(() => card.classList.remove("highlighted"), 2500);
    }
  }

  function addConversationToSidebar(id, title) {
    const placeholder = document.getElementById("history-empty-placeholder");
    if (placeholder) placeholder.remove();
    let todayGroup = document.querySelector(".history-group");
    if (!todayGroup || !todayGroup.textContent.includes("Today")) {
      const scrollable = document.getElementById("history-scrollable");
      todayGroup = document.createElement("div");
      todayGroup.className = "history-group";
      todayGroup.innerHTML = `<div class="history-group-label">Today</div>`;
      if (scrollable) scrollable.prepend(todayGroup);
    }
    const itemWrapper = document.createElement("div");
    itemWrapper.className = "history-item-wrapper active";
    itemWrapper.dataset.convId = id;
    itemWrapper.innerHTML = `
      <a href="/c/${id}/" class="history-item-link" title="${escapeHtml(title)}"><span class="history-item-text">${escapeHtml(title)}</span></a>
      <button type="button" class="history-menu-trigger" aria-label="Chat options" onclick="openConvMenu(event, '${id}', '${escapeHtml(title)}')"><svg aria-hidden="true" width="14" height="14" fill="currentColor" viewBox="0 0 24 24"><circle cx="12" cy="5" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="19" r="2"/></svg></button>`;
    todayGroup.appendChild(itemWrapper);
  }

  // Inline formatting with math and code protected from emphasis rules.
  // Math segments become tokens rendered directly by KaTeX (katex.render),
  // so only heuristic-approved $...$ counts as math and currency like
  // "$5 and $10" in prose stays literal.
  const mathTokenStore = [];
  function formatInline(text) {
    const codeTokens = [];
    let work = String(text);
    // Protect code spans first so dollar signs inside them stay literal,
    // then math so emphasis rules cannot mangle subscripts/superscripts.
    work = work.replace(/`([^`]+)`/g, (m, code) => {
      codeTokens.push(`<code>${escapeHtml(code)}</code>`);
      return `\u0003${codeTokens.length - 1}\u0004`;
    });
    work = work.replace(/\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$([^$\n]+?)\$/g, (m, singleInner) => {
      let tex = m;
      let display = false;
      if (m.startsWith("$$")) { tex = m.slice(2, -2); display = true; }
      else if (m.startsWith("\\[")) { tex = m.slice(2, -2); display = true; }
      else if (m.startsWith("\\(")) { tex = m.slice(2, -2); }
      else {
        const mathy = /\\|\^|_|=|<|>|\(|\)|\b(sin|cos|tan|log|ln|exp|sum|max|min|argmin|argmax|theta|alpha|beta|gamma|lambda|mu|sigma|pi|epsilon|delta|tau)\b|^\s*[a-zA-Z]\s*$/.test(singleInner);
        if (!mathy) return m; // e.g. prices like "$5 and $10" stay literal
        tex = singleInner;
      }
      mathTokenStore.push({ tex: tex, display: display });
      return `\u0001${mathTokenStore.length - 1}\u0002`;
    });
    let out = escapeHtml(work);
    out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (m, label, url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
    out = out.replace(/(^|[^"])(https?:\/\/[^\s<]+)/g, (m, pre, url) => `${pre}<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>`);
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/~~([^~]+)~~/g, "<del>$1</del>");
    out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
    out = out.replace(/(^|[^_\w])_([^_\n]+)_/g, "$1<em>$2</em>");
    out = out.replace(/\u0001(\d+)\u0002/g, (m, i) => `<span class="math-token" data-math-index="${i}"></span>`);
    out = out.replace(/\u0003(\d+)\u0004/g, (m, i) => codeTokens[Number(i)]);
    return out;
  }

  function renderMathIn(container) {
    if (!window.katex || !container) return;
    container.querySelectorAll(".math-token").forEach((span) => {
      const token = mathTokenStore[Number(span.dataset.mathIndex)];
      if (!token) return;
      try {
        if (token.display) span.classList.add("math-display-token");
        window.katex.render(token.tex, span, { displayMode: token.display, throwOnError: false });
      } catch (e) {
        span.textContent = token.tex;
      }
    });
  }

  function renderMarkdown(text, sources = []) {
    if (!text) return "";
    const lines = String(text).replace(/\r\n/g, "\n").split("\n");
    const html = [];
    let para = [];
    let list = null;
    let quote = [];
    let table = null;
    let inCode = false;
    let codeLang = "";
    let codeBuf = [];

    const flushPara = () => { if (para.length) { html.push(`<p>${formatInline(para.join(" "))}</p>`); para = []; } };
    const flushList = () => { if (list) { html.push(`<${list.type}>${list.items.map(i => `<li>${formatInline(i)}</li>`).join("")}</${list.type}>`); list = null; } };
    const flushQuote = () => { if (quote.length) { html.push(`<blockquote>${quote.map(q => formatInline(q)).join("<br>")}</blockquote>`); quote = []; } };
    const flushTable = () => {
      if (!table) return;
      const head = table.head.map(c => `<th>${formatInline(c)}</th>`).join("");
      const body = table.rows.map(r => `<tr>${r.map(c => `<td>${formatInline(c)}</td>`).join("")}</tr>`).join("");
      html.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`);
      table = null;
    };
    const flushAll = () => { flushPara(); flushList(); flushQuote(); flushTable(); };
    const isTableSep = (line) => /^\s*\|?[\s:|-]+\|?\s*$/.test(line) && line.includes("-") && line.includes("|");
    const splitRow = (line) => {
      let s = line.trim();
      if (s.startsWith("|")) s = s.slice(1);
      if (s.endsWith("|")) s = s.slice(0, -1);
      return s.split("|").map(c => c.trim());
    };

    for (let idx = 0; idx < lines.length; idx++) {
      const line = lines[idx];
      if (inCode) {
        if (/^\s*```/.test(line)) {
          html.push(`<pre><code class="language-${codeLang}">${escapeHtml(codeBuf.join("\n"))}</code></pre>`);
          inCode = false; codeBuf = [];
        } else {
          codeBuf.push(line);
        }
        continue;
      }
      const fence = line.trim().match(/^```([a-zA-Z0-9_-]*)/);
      if (fence) { flushAll(); inCode = true; codeLang = fence[1] || ""; codeBuf = []; continue; }

      if (line.includes("|") && idx + 1 < lines.length && isTableSep(lines[idx + 1])) {
        flushAll();
        table = { head: splitRow(line), rows: [] };
        idx++;
        continue;
      }
      if (table) {
        if (line.trim() && line.includes("|")) { table.rows.push(splitRow(line)); continue; }
        flushTable();
      }

      const heading = line.match(/^\s*(#{1,6})\s+(.*)$/);
      if (heading) { flushAll(); const lvl = Math.min(heading[1].length, 3); html.push(`<h${lvl}>${formatInline(heading[2].trim())}</h${lvl}>`); continue; }
      if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) { flushAll(); html.push("<hr>"); continue; }

      const quoteMatch = line.match(/^\s*>\s?(.*)$/);
      if (quoteMatch) { flushPara(); flushList(); quote.push(quoteMatch[1]); continue; }

      const ulMatch = line.match(/^\s*[-*•]\s+(.*)$/);
      if (ulMatch) {
        flushPara(); flushQuote();
        if (!list || list.type !== "ul") { flushList(); list = { type: "ul", items: [] }; }
        list.items.push(ulMatch[1]);
        continue;
      }
      const olMatch = line.match(/^\s*\d+[.)]\s+(.*)$/);
      if (olMatch) {
        flushPara(); flushQuote();
        if (!list || list.type !== "ol") { flushList(); list = { type: "ol", items: [] }; }
        list.items.push(olMatch[1]);
        continue;
      }
      if (!line.trim()) { flushAll(); continue; }
      flushList(); flushQuote(); flushTable();
      para.push(line.trim());
    }
    if (inCode) html.push(`<pre><code class="language-${codeLang}">${escapeHtml(codeBuf.join("\n"))}</code></pre>`);
    flushAll();

    let out = html.join("\n");
    out = out.replace(/\[([A-Z0-9a-z\s_-]+,\s*(?:p\.\s*\d+|Page\s*\d+))\]/g, (match, citeText) =>
      `<button type="button" class="inline-citation" onclick="toggleSourcePanel(true)" title="Inspect source">${citeText}</button>`);
    return out;
  }

  document.querySelectorAll(".rendered-markdown").forEach(el => {
    el.innerHTML = renderMarkdown(el.textContent.trim());
    renderMathIn(el);
  });
  scrollToBottom();
