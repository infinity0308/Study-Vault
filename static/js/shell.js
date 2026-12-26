function getCsrfToken() {
      const cookie = document.cookie.split("; ").find(r => r.startsWith("csrftoken="));
      return cookie ? cookie.split("=")[1] : "";
    }
    function escapeHtml(str) {
      if (!str) return "";
      return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }
    function showToast(message, type = "info") {
      const container = document.getElementById("toast-container");
      if (!container) return;
      const toast = document.createElement("div");
      toast.className = `toast toast-${type}`;
      toast.textContent = message;
      container.appendChild(toast);
      setTimeout(() => {
        toast.classList.add("toast-fadeout");
        setTimeout(() => toast.remove(), 300);
      }, 2500);
    }

    const appLayout = document.getElementById("app-layout");
    const mobileMenuBtn = document.getElementById("mobile-menu-btn");
    const sidebarBackdrop = document.getElementById("sidebar-backdrop");
    if (mobileMenuBtn && appLayout && sidebarBackdrop) {
      mobileMenuBtn.addEventListener("click", () => appLayout.classList.toggle("sidebar-mobile-open"));
      sidebarBackdrop.addEventListener("click", () => appLayout.classList.remove("sidebar-mobile-open"));
    }

    const openHelpBtn = document.getElementById("open-help-btn");
    const helpModal = document.getElementById("help-modal");
    const closeHelpBtn = document.getElementById("close-help-btn");
    if (openHelpBtn && helpModal) openHelpBtn.addEventListener("click", () => helpModal.style.display = "flex");
    if (closeHelpBtn && helpModal) closeHelpBtn.addEventListener("click", () => helpModal.style.display = "none");

    const searchModal = document.getElementById("search-modal");
    const sidebarSearchBtn = document.getElementById("sidebar-search-btn");
    const closeSearchBtn = document.getElementById("close-search-btn");
    const chatSearchInput = document.getElementById("chat-search-input");
    const searchResultsList = document.getElementById("search-results-list");
    function openSearchModal() {
      if (!searchModal) return;
      searchModal.style.display = "flex";
      chatSearchInput.focus();
      chatSearchInput.value = "";
      performSearch("");
    }
    function closeSearchModal() { if (searchModal) searchModal.style.display = "none"; }
    if (sidebarSearchBtn) sidebarSearchBtn.addEventListener("click", openSearchModal);
    if (closeSearchBtn) closeSearchBtn.addEventListener("click", closeSearchModal);

    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearchModal(); }
      if (e.key === "Escape") {
        closeSearchModal();
        if (helpModal) helpModal.style.display = "none";
        closeConvMenu();
        const renameModal = document.getElementById("rename-modal");
        if (renameModal) renameModal.style.display = "none";
        const deleteModal = document.getElementById("delete-conv-modal");
        if (deleteModal) deleteModal.style.display = "none";
      }
    });

    let searchDebounceTimer = null;
    if (chatSearchInput) {
      chatSearchInput.addEventListener("input", () => {
        clearTimeout(searchDebounceTimer);
        searchDebounceTimer = setTimeout(() => performSearch(chatSearchInput.value.trim()), 200);
      });
    }
    async function performSearch(query) {
      if (!searchResultsList) return;
      try {
        const res = await fetch(`/api/v1/conversations/?search=${encodeURIComponent(query)}`);
        if (!res.ok) return;
        const convs = await res.json();
        if (!convs.length) {
          searchResultsList.innerHTML = `<div class="search-hint">No conversations found matching "${escapeHtml(query)}"</div>`;
          return;
        }
        searchResultsList.innerHTML = convs.map(c => `
          <a href="/c/${c.id}/" class="search-result-item">
            <span class="result-title">${escapeHtml(c.title)}</span>
            <span class="result-meta">${escapeHtml(c.collection_name || "")}<span>${c.question_count || 0} question${c.question_count === 1 ? '' : 's'}</span><span>${new Date(c.updated_at).toLocaleDateString()}</span></span>
          </a>`).join("");
      } catch (err) {
        searchResultsList.innerHTML = `<div class="search-hint text-danger">Error loading search results</div>`;
      }
    }

    let targetConvId = null;
    let targetConvTitle = "";
    const ctxMenu = document.getElementById("history-context-menu");
    const ctxRenameBtn = document.getElementById("ctx-rename-btn");
    const ctxDeleteBtn = document.getElementById("ctx-delete-btn");
    function openConvMenu(event, id, title) {
      event.preventDefault();
      event.stopPropagation();
      targetConvId = id;
      targetConvTitle = title;
      const rect = event.currentTarget.getBoundingClientRect();
      ctxMenu.style.top = `${rect.bottom + 4}px`;
      ctxMenu.style.left = `${Math.min(rect.left, window.innerWidth - 170)}px`;
      ctxMenu.style.display = "block";
    }
    function closeConvMenu() { if (ctxMenu) ctxMenu.style.display = "none"; }
    document.addEventListener("click", closeConvMenu);

    const renameModal = document.getElementById("rename-modal");
    const renameForm = document.getElementById("rename-form");
    const renameInput = document.getElementById("rename-input");
    const closeRenameBtn = document.getElementById("close-rename-btn");
    const cancelRenameBtn = document.getElementById("cancel-rename-btn");
    if (ctxRenameBtn && renameModal) {
      ctxRenameBtn.addEventListener("click", () => {
        closeConvMenu();
        renameInput.value = targetConvTitle;
        renameModal.style.display = "flex";
        renameInput.focus();
      });
      if (closeRenameBtn) closeRenameBtn.addEventListener("click", () => renameModal.style.display = "none");
      if (cancelRenameBtn) cancelRenameBtn.addEventListener("click", () => renameModal.style.display = "none");
      renameForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const newTitle = renameInput.value.trim();
        if (!newTitle || !targetConvId) return;
        try {
          const res = await fetch(`/api/v1/conversations/${targetConvId}/`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json", "X-CSRFToken": getCsrfToken() },
            body: JSON.stringify({ title: newTitle }),
          });
          if (res.ok) {
            renameModal.style.display = "none";
            showToast("Conversation renamed", "success");
            document.querySelectorAll(`[data-conv-id="${targetConvId}"] .history-item-text`).forEach(el => { el.textContent = newTitle; });
            const topbarTitle = document.getElementById("topbar-title");
            if (topbarTitle && window.location.pathname.includes(targetConvId)) topbarTitle.textContent = newTitle;
          } else { showToast("Failed to rename conversation", "error"); }
        } catch (_) { showToast("Network error", "error"); }
      });
    }

    const deleteModal = document.getElementById("delete-conv-modal");
    const deleteTitleSpan = document.getElementById("delete-conv-title");
    const closeDeleteBtn = document.getElementById("close-delete-conv-btn");
    const cancelDeleteBtn = document.getElementById("cancel-delete-conv-btn");
    const confirmDeleteBtn = document.getElementById("confirm-delete-conv-btn");
    if (ctxDeleteBtn && deleteModal) {
      ctxDeleteBtn.addEventListener("click", () => {
        closeConvMenu();
        if (deleteTitleSpan) deleteTitleSpan.textContent = `"${targetConvTitle}"`;
        deleteModal.style.display = "flex";
      });
      if (closeDeleteBtn) closeDeleteBtn.addEventListener("click", () => deleteModal.style.display = "none");
      if (cancelDeleteBtn) cancelDeleteBtn.addEventListener("click", () => deleteModal.style.display = "none");
      confirmDeleteBtn.addEventListener("click", async () => {
        if (!targetConvId) return;
        try {
          const res = await fetch(`/api/v1/conversations/${targetConvId}/`, {
            method: "DELETE",
            headers: { "X-CSRFToken": getCsrfToken() },
          });
          if (res.ok) {
            deleteModal.style.display = "none";
            showToast("Conversation deleted", "success");
            document.querySelectorAll(`[data-conv-id="${targetConvId}"]`).forEach(el => el.remove());
            if (window.location.pathname.includes(targetConvId)) {
              setTimeout(() => { window.location.href = "/"; }, 900);
            }
          } else { showToast("Failed to delete conversation", "error"); }
        } catch (_) { showToast("Network error", "error"); }
      });
    }

    function triggerGlobalUpload() {
      const directInput = document.getElementById("direct-pdf-input");
      if (directInput) { directInput.click(); return; }
      const openUploadBtn = document.getElementById("open-upload-btn");
      if (openUploadBtn) { openUploadBtn.click(); return; }
      const globalInput = document.getElementById("global-pdf-input");
      if (globalInput) { globalInput.click(); return; }
      window.location.href = window.STUDYVAULT_LIBRARY_URL || "/library/";
    }
    async function handleGlobalPdfUpload(e) {
      const file = e.target.files[0];
      if (!file) return;
      showToast(`Uploading ${file.name}`, "info");
      const formData = new FormData();
      formData.append("file", file);
      formData.append("title", file.name.replace(/\.[^/.]+$/, ""));
      try {
        const res = await fetch("/api/v1/documents/", {
          method: "POST",
          headers: { "X-CSRFToken": getCsrfToken() },
          body: formData,
        });
        if (!res.ok) { showToast("PDF upload failed", "error"); return; }
        const data = await res.json();
        showToast(`Document uploaded: ${data.title}`, "success");
        setTimeout(() => window.location.reload(), 1200);
      } catch (err) { showToast("Error uploading file", "error"); }
    }
