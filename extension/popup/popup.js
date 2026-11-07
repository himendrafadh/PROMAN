/**
 * AI Privacy Shield popup (extension/popup/popup.js)
 *
 * Settings live in chrome.storage.local (three non-sensitive switches only).
 * Per-tab data (counts, restore, clear) is requested from the page through
 * content_isolated.js. Placeholder values and prompt text never reach this popup.
 */
(() => {
  "use strict";

  const HEALTH_URL = "http://127.0.0.1:8000/health";
  const SUPPORTED_HOSTS = ["chatgpt.com", "gemini.google.com", "claude.ai"];

  const $ = (id) => document.getElementById(id);
  const els = {
    enabled: $("toggle-enabled"),
    restore: $("toggle-restore"),
    debug: $("toggle-debug"),
    pill: $("status-pill"),
    line: $("status-line"),
    mapped: $("stat-mapped"),
    sent: $("stat-sent"),
    replaced: $("stat-replaced"),
    blocked: $("stat-blocked"),
    btnRestore: $("btn-restore"),
    btnClear: $("btn-clear"),
    feedback: $("restore-feedback"),
    version: $("foot-version"),
  };

  let activeTabId = null;
  let pageReady = false;
  let backendUp = false;

  function setStorage(key, value) {
    try {
      chrome.storage.local.set({ [key]: value });
    } catch (_) {}
  }

  function feedback(text, tone) {
    els.feedback.textContent = text || "";
    els.feedback.className = "feedback" + (tone ? " " + tone : "");
  }

  function renderStatus() {
    const enabled = els.enabled.checked;
    let pillText = "Aktif";
    let pillClass = "pill pill-ok";
    let line = "Prompt kamu dilindungi";

    if (!enabled) {
      pillText = "Mati";
      pillClass = "pill pill-off";
      line = "Perlindungan dimatikan";
    } else if (!backendUp) {
      pillText = "Backend mati";
      pillClass = "pill pill-bad";
      line = "Jalankan server lokal di 127.0.0.1:8000";
    } else if (!pageReady) {
      line = "Buka ChatGPT, Gemini, atau Claude";
    }

    els.pill.textContent = pillText;
    els.pill.className = pillClass;
    els.line.textContent = line;

    const canAct = pageReady && enabled;
    els.btnRestore.disabled = !canAct;
    els.btnClear.disabled = !canAct;
  }

  // ---- Page bridge ---------------------------------------------------------
  function askPage(type) {
    return new Promise((resolve) => {
      if (activeTabId === null) return resolve(null);
      try {
        chrome.tabs.sendMessage(activeTabId, { type }, (res) => {
          if (chrome.runtime.lastError || !res || !res.ok) return resolve(null);
          resolve(res);
        });
      } catch (_) {
        resolve(null);
      }
    });
  }

  function num(n) {
    return typeof n === "number" ? String(n) : "–";
  }

  async function refreshPageState() {
    const res = await askPage("AIPS_POPUP_STATE");
    pageReady = !!res;
    if (res) {
      els.mapped.textContent = num(res.mapped);
      els.sent.textContent = num(res.sent);
      els.replaced.textContent = num(res.replaced);
      els.blocked.textContent = num(res.blocked);
    } else {
      els.mapped.textContent = "–";
      els.sent.textContent = "–";
      els.replaced.textContent = "–";
      els.blocked.textContent = "–";
    }
    renderStatus();
  }

  async function restoreNow() {
    els.btnRestore.disabled = true;
    feedback("Memulihkan…");
    const res = await askPage("AIPS_POPUP_RESTORE");
    if (!res) {
      feedback("Halaman tidak merespons. Muat ulang tab lalu coba lagi.", "warn");
    } else if (res.mapped === 0) {
      feedback("Belum ada data yang disamarkan di percakapan ini.", "warn");
    } else if (res.restored > 0) {
      feedback(`${res.restored} placeholder dipulihkan.`, "ok");
    } else {
      feedback("Tidak ada placeholder yang perlu dipulihkan.");
    }
    await refreshPageState();
  }

  async function clearMapping() {
    const res = await askPage("AIPS_POPUP_CLEAR");
    feedback(res ? "Pemetaan percakapan dihapus." : "Halaman tidak merespons.", res ? "ok" : "warn");
    await refreshPageState();
  }

  // ---- Backend health ------------------------------------------------------
  async function checkBackend() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1500);
    try {
      const resp = await fetch(HEALTH_URL, { signal: controller.signal });
      backendUp = resp.ok;
    } catch (_) {
      backendUp = false;
    } finally {
      clearTimeout(timer);
    }
    renderStatus();
  }

  // ---- Init ----------------------------------------------------------------
  function bindToggle(el, key) {
    el.addEventListener("change", () => {
      setStorage(key, el.checked);
      renderStatus();
    });
  }

  async function init() {
    try {
      els.version.textContent = "v" + chrome.runtime.getManifest().version;
    } catch (_) {}

    chrome.storage.local.get({ aips_enabled: true, aips_restore: true, aips_debug: false }, (cfg) => {
      els.enabled.checked = cfg.aips_enabled !== false;
      els.restore.checked = cfg.aips_restore !== false;
      els.debug.checked = !!cfg.aips_debug;
      renderStatus();
    });

    bindToggle(els.enabled, "aips_enabled");
    bindToggle(els.restore, "aips_restore");
    bindToggle(els.debug, "aips_debug");
    els.btnRestore.addEventListener("click", restoreNow);
    els.btnClear.addEventListener("click", clearMapping);

    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (tab && tab.url) {
        const host = new URL(tab.url).hostname;
        if (SUPPORTED_HOSTS.some((h) => host === h || host.endsWith("." + h))) {
          activeTabId = tab.id;
        }
      }
    } catch (_) {}

    renderStatus();
    await Promise.all([checkBackend(), refreshPageState()]);
  }

  init();
})();
