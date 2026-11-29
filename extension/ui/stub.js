/**
 * AI-PromptSecurity UI Stub (extension/ui/stub.js)
 * 
 * Test stub with optional DOM preview/warning banner and test hooks.
 * Used for automated test execution and assertion verification.
 */
(() => {
  "use strict";

  // Global test state container
  window.__AIPS_TEST__ = window.__AIPS_TEST__ || {
    decision: undefined,
    events: [],
    reset() {
      this.events = [];
      this.decision = undefined;
      window.__aipsStubDecision = undefined;
      const el = document.getElementById("aips-stub-warning-banner");
      if (el) el.remove();
    },
  };

  function renderStubBanner(warnings, entities, onDecision) {
    if (typeof document === "undefined" || !document.body) return;

    const existing = document.getElementById("aips-stub-warning-banner");
    if (existing) existing.remove();

    const banner = document.createElement("div");
    banner.id = "aips-stub-warning-banner";
    banner.setAttribute("data-testid", "aips-warning-dialog");
    banner.style.position = "fixed";
    banner.style.top = "20px";
    banner.style.right = "20px";
    banner.style.zIndex = "999999";
    banner.style.maxWidth = "420px";
    banner.style.padding = "16px";
    banner.style.borderRadius = "8px";
    banner.style.boxShadow = "0 4px 12px rgba(0,0,0,0.15)";
    banner.style.fontFamily = "sans-serif";
    banner.style.fontSize = "13px";

    const hasWarnings = Array.isArray(warnings) && warnings.length > 0;
    if (hasWarnings) {
      // Yellow warning styling (bootstrap-like alert-warning)
      banner.style.backgroundColor = "#fff3cd";
      banner.style.border = "2px solid #ffeeba";
      banner.style.color = "#856404";
    } else {
      // Standard neutral preview styling
      banner.style.backgroundColor = "#e8f4fd";
      banner.style.border = "1px solid #b6d4fe";
      banner.style.color = "#084298";
    }

    const title = document.createElement("div");
    title.id = "aips-stub-dialog-title";
    title.style.fontWeight = "bold";
    title.style.marginBottom = "8px";
    title.innerText = hasWarnings
      ? "⚠️ Peringatan AI-PromptSecurity: Dokumen internal atau kode terdeteksi!"
      : "Pratinjau AI-PromptSecurity";
    banner.appendChild(title);

    if (hasWarnings) {
      const warnList = document.createElement("ul");
      warnList.id = "aips-stub-warning-list";
      warnList.style.margin = "4px 0 12px 20px";
      warnList.style.padding = "0";
      for (const w of warnings) {
        const li = document.createElement("li");
        li.innerText = String(w);
        warnList.appendChild(li);
      }
      banner.appendChild(warnList);
    }

    if (Array.isArray(entities) && entities.length > 0) {
      const entInfo = document.createElement("div");
      entInfo.id = "aips-stub-entity-count";
      entInfo.style.marginBottom = "10px";
      entInfo.innerText = `Entitas terdeteksi: ${entities.length}`;
      banner.appendChild(entInfo);
    }

    const btnContainer = document.createElement("div");
    btnContainer.style.display = "flex";
    btnContainer.style.justifyContent = "flex-end";
    btnContainer.style.gap = "8px";

    const cancelBtn = document.createElement("button");
    cancelBtn.id = "aips-stub-btn-cancel";
    cancelBtn.setAttribute("data-testid", "preview-cancel");
    cancelBtn.innerText = "Batal";
    cancelBtn.style.padding = "6px 12px";
    cancelBtn.style.cursor = "pointer";
    cancelBtn.onclick = () => {
      banner.remove();
      if (typeof onDecision === "function") onDecision("cancel");
    };

    const confirmBtn = document.createElement("button");
    confirmBtn.id = "aips-stub-btn-send";
    confirmBtn.setAttribute("data-testid", "preview-send");
    confirmBtn.innerText = "Kirim";
    confirmBtn.style.padding = "6px 12px";
    confirmBtn.style.fontWeight = "bold";
    confirmBtn.style.cursor = "pointer";
    confirmBtn.onclick = () => {
      banner.remove();
      if (typeof onDecision === "function") onDecision("send");
    };

    btnContainer.appendChild(cancelBtn);
    btnContainer.appendChild(confirmBtn);
    banner.appendChild(btnContainer);

    document.body.appendChild(banner);
  }

  function recordEvent(ev) {
    window.__AIPS_TEST__.events.push(ev);
    if (window.__AIPS_TEST__.events.length > 500) {
      window.__AIPS_TEST__.events.shift();
    }
  }

  const stubImplementation = {
    /**
     * Resolves to the user's decision ('send' or 'cancel').
     * If warnings is non-empty and no explicit hook is set (window.__aipsStubDecision and
     * window.__AIPS_TEST__.decision are undefined), defaults to interactive mode (real button click).
     * If explicit hook is set ('send', 'cancel', or 'interactive'), hook is respected.
     * If warnings is empty and no hook is set, defaults immediately to 'send' without rendering a dangling banner.
     */
    async showPreview({ entities, mode, warnings = [] } = {}) {
      const safeWarnings = Array.isArray(warnings) ? warnings.slice() : [];
      const eventRecord = {
        type: "showPreview",
        data: { entities, mode, warnings: safeWarnings },
        timestamp: Date.now(),
      };
      recordEvent(eventRecord);

      // Check for explicit test hooks
      const hasStubHook = typeof window.__aipsStubDecision !== "undefined" && window.__aipsStubDecision !== null;
      const hasTestDecisionHook = window.__AIPS_TEST__ && typeof window.__AIPS_TEST__.decision !== "undefined" && window.__AIPS_TEST__.decision !== null;

      let explicitHook = undefined;
      if (hasStubHook) {
        explicitHook = window.__aipsStubDecision;
      } else if (hasTestDecisionHook) {
        explicitHook = window.__AIPS_TEST__.decision;
      }

      // 1. If explicit hook is configured
      if (typeof explicitHook !== "undefined") {
        if (explicitHook === "interactive") {
          return new Promise((resolve) => {
            renderStubBanner(safeWarnings, entities, (choice) => {
              resolve(choice);
            });
          });
        }
        const finalDecision = (explicitHook === "cancel" || explicitHook === "send")
          ? explicitHook
          : "send";
        if (safeWarnings.length > 0) {
          renderStubBanner(safeWarnings, entities, () => {});
        }
        return finalDecision;
      }

      // 2. No explicit hook configured:
      // If warnings exist, default to interactive mode (real Kirim/Batal buttons clicked by user)
      if (safeWarnings.length > 0) {
        return new Promise((resolve) => {
          renderStubBanner(safeWarnings, entities, (choice) => {
            resolve(choice);
          });
        });
      }

      // 3. Warnings empty and no hook configured: proceed immediately without a dangling banner
      return "send";
    },

    /**
     * Records blocked banner event.
     */
    showBlockedBanner(reason) {
      recordEvent({
        type: "showBlockedBanner",
        reason: String(reason || ""),
        timestamp: Date.now(),
      });
    },

    /**
     * Records status change event.
     */
    setStatus(status) {
      recordEvent({
        type: "setStatus",
        status: String(status || ""),
        timestamp: Date.now(),
      });
    },
  };

  window.__AIPS_UI_STUB__ = stubImplementation;

  // Automatically register stub with adapter if adapter is loaded
  if (window.__AIPS_ADAPTER__) {
    window.__AIPS_ADAPTER__.registerImplementation(stubImplementation);
  }
})();
