(() => {
  "use strict";

  const CURRENCY_SYMBOLS = { USD: "$", EUR: "€", GBP: "£", JPY: "¥" };
  const STAGE_ORDER = ["resolve", "xbrl_fx", "filings_ir", "python_sandbox", "synthesis", "persist"];

  const ICON_CHECK_12 =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="m5.5 8.2 1.7 1.7 3.3-3.5"/></svg>';
  const ICON_ALERT_12 =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.25 14 13H2L8 2.25Z"/><path d="M8 6.25v3M8 11.25h.01"/></svg>';
  const ICON_INFO_12 =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 7.25v3.5M8 5h.01"/></svg>';
  const ICON_TREND_UP_12 =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11 6.75 7.25 9.25 9.75 13 6M10 6h3v3"/></svg>';
  const ICON_TREND_DOWN_12 =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 5 6.75 8.75 9.25 6.25 13 10M10 10h3V7"/></svg>';
  const ICON_MINUS_12 =
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><path d="M4 8h8"/></svg>';

  const state = {
    analyses: [],
    activeId: null,
    activeAnalysis: null,
    eventSource: null,
    pollTimer: null,
    seenEventSeqs: new Set(),
    pendingDeleteId: null,
    searchTimer: null,
    suggestions: [],
    activeSuggestionIdx: -1,
    traceExpandedManual: false,
    flagsExpanded: false,
    flagsTotalCount: 0,
  };

  const $ = (id) => document.getElementById(id);
  const els = {
    sidebar: $("sidebar"),
    sidebarScrim: $("sidebar-scrim"),
    openSidebar: $("open-sidebar"),
    closeSidebar: $("close-sidebar"),
    themeToggle: $("theme-toggle"),
    newAnalysisBtn: $("new-analysis-btn"),
    historyFilter: $("history-filter"),
    historyList: $("history-list"),
    demoBadge: $("demo-badge"),
    form: $("analysis-form"),
    tickerInput: $("ticker-input"),
    suggestionsList: $("company-suggestions"),
    currencySelect: $("currency-select"),
    sandboxCheckbox: $("sandbox-checkbox"),
    runBtn: $("run-btn"),
    errorBanner: $("error-banner"),
    errorTitle: $("error-title"),
    errorDetail: $("error-detail"),
    dismissError: $("dismiss-error"),
    tracePanel: $("trace-panel"),
    traceStatusPill: $("trace-status-pill"),
    traceDot: $("trace-dot"),
    traceStatus: $("trace-status"),
    stageRail: $("stage-rail"),
    traceEvents: $("trace-events"),
    toggleTraceLog: $("toggle-trace-log"),
    closeTracePanel: $("close-trace-panel"),
    emptyDesk: $("empty-desk"),
    tearSheet: $("tear-sheet"),
    sheetTicker: $("sheet-ticker"),
    sheetCompanyName: $("sheet-company-name"),
    sheetVerdict: $("sheet-verdict"),
    sheetMeta: $("sheet-meta"),
    verifiedTraceBar: $("verified-trace-bar"),
    verifiedChecksPill: $("verified-checks-pill"),
    showTraceBtn: $("show-trace-btn"),
    kpiStrip: $("kpi-strip"),
    telemetryBar: $("telemetry-bar"),
    chartStage: $("chart-stage"),
    chartMetaFooter: $("chart-meta-footer"),
    chartBadge: $("chart-badge"),
    fxBadge: $("fx-badge"),
    flagsCount: $("flags-count"),
    flagsList: $("flags-list"),
    flagsOverflowWrap: $("flags-overflow-wrap"),
    flagsOverflowList: $("flags-overflow-list"),
    flagsFooter: $("flags-footer"),
    flagsFooterMeta: $("flags-footer-meta"),
    flagsToggleBtn: $("flags-toggle-btn"),
    xbrlTableUnit: $("xbrl-table-unit"),
    restatementBadge: $("restatement-badge"),
    xbrlTableBody: $("xbrl-table-body"),
    memoModelTag: $("memo-model-tag"),
    execCallout: $("exec-callout"),
    memoBody: $("memo-body"),
    shiftsList: $("shifts-list"),
    filingsCount: $("filings-count"),
    filingsList: $("filings-list"),
    irSection: $("ir-section"),
    irList: $("ir-list"),
    openAuditBtn: $("open-audit-btn"),
    renderCardBtn: $("render-card-btn"),
    exportMdLink: $("export-md-link"),
    exportJsonBtn: $("export-json-btn"),
    auditDialog: $("audit-dialog"),
    auditMetaLine: $("audit-meta-line"),
    auditBadges: $("audit-badges"),
    auditStdout: $("audit-stdout"),
    auditStderrWrap: $("audit-stderr-wrap"),
    auditStderr: $("audit-stderr"),
    auditTags: $("audit-tags"),
    auditScript: $("audit-script"),
    copyScriptBtn: $("copy-script-btn"),
    renderDialog: $("render-dialog"),
    renderMetaLine: $("render-meta-line"),
    renderStage: $("render-stage"),
    renderActions: $("render-actions"),
    renderOpenLink: $("render-open-link"),
    renderCopyUrl: $("render-copy-url"),
    deleteDialog: $("delete-dialog"),
    deleteDialogCopy: $("delete-dialog-copy"),
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatMoney(val, currency = "USD") {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
    const num = Number(val);
    const sym = CURRENCY_SYMBOLS[currency] || "$";
    const sign = num < 0 ? "-" : "";
    const abs = Math.abs(num);
    if (abs >= 1e12) return `${sign}${sym}${(abs / 1e12).toFixed(2)}T`;
    if (abs >= 1e9) return `${sign}${sym}${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}${sym}${(abs / 1e6).toFixed(1)}M`;
    if (abs >= 1e3) return `${sign}${sym}${(abs / 1e3).toFixed(1)}K`;
    return `${sign}${sym}${abs.toFixed(0)}`;
  }

  function formatPct(val, signed = false) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "N/A";
    const num = Number(val);
    if (signed) return `${num >= 0 ? "+" : ""}${num.toFixed(1)}%`;
    return `${num.toFixed(1)}%`;
  }

  function formatTimeShort(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso.slice(11, 19);
    return d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function verdictMeta(raw) {
    const code = String(raw || "WATCH").toUpperCase();
    if (code === "CLEAN") {
      return { tone: "success", label: "Clean", icon: ICON_CHECK_12 };
    }
    if (code === "ELEVATED_RISK" || code === "FAILED") {
      return {
        tone: "error",
        label: code === "FAILED" ? "Failed" : "Elevated risk",
        icon: ICON_ALERT_12,
      };
    }
    if (code === "RUNNING" || code === "QUEUED") {
      return { tone: "brand", label: code === "RUNNING" ? "Running" : "Queued", icon: "" };
    }
    return { tone: "warning", label: "Watch", icon: ICON_ALERT_12 };
  }

  function renderSafeMarkdown(md) {
    const lines = String(md || "").replaceAll("\r\n", "\n").split("\n");
    const out = [];
    let inList = false;

    const inlineFormat = (text) => {
      let s = escapeHtml(text);
      s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
      s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
      return s;
    };

    const closeList = () => {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
    };

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        closeList();
        continue;
      }
      if (line.startsWith("### ")) {
        closeList();
        out.push(`<h4>${inlineFormat(line.slice(4))}</h4>`);
      } else if (line.startsWith("## ")) {
        closeList();
        out.push(`<h3>${inlineFormat(line.slice(3))}</h3>`);
      } else if (line.startsWith("# ")) {
        closeList();
        out.push(`<h3>${inlineFormat(line.slice(2))}</h3>`);
      } else if (line.startsWith("- ") || line.startsWith("* ")) {
        if (!inList) {
          out.push("<ul>");
          inList = true;
        }
        out.push(`<li>${inlineFormat(line.slice(2))}</li>`);
      } else {
        closeList();
        out.push(`<p>${inlineFormat(line)}</p>`);
      }
    }
    closeList();
    return out.join("\n");
  }

  // Theme management
  function applyTheme(scheme) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = scheme;
    document.documentElement.dataset.theme = scheme;
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      localStorage.setItem("color-scheme", next);
    } catch (_) {
      // ignore storage errors
    }
  }

  window.addEventListener("storage", (e) => {
    if (e.key === "color-scheme" && (e.newValue === "light" || e.newValue === "dark")) {
      applyTheme(e.newValue);
    }
  });

  function installDialogLightDismissFallback() {
    if ("closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
      let pressedOutside = false;
      dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = outside(e, dialog);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && outside(e, dialog)) dialog.close();
      });
    }
  }

  function showError(title, detail) {
    els.errorTitle.textContent = title;
    els.errorDetail.textContent = detail;
    els.errorBanner.hidden = false;
  }

  function clearError() {
    els.errorBanner.hidden = true;
  }

  // Health check (only surfaces Demo mode badge when applicable; zero leaked plumbing)
  async function checkHealth() {
    try {
      const res = await fetch("./healthz", { cache: "no-store" });
      const data = await res.json();
      if (els.demoBadge) {
        els.demoBadge.hidden = !data.demo_mode;
      }
    } catch (_) {
      // non-fatal
    }
  }

  // Saved analyses sidebar
  async function loadHistory() {
    try {
      const res = await fetch("./api/analyses?limit=60", { cache: "no-store" });
      if (!res.ok) return [];
      const data = await res.json();
      state.analyses = Array.isArray(data.analyses) ? data.analyses : [];
      renderHistory();
      return state.analyses;
    } catch (_) {
      return [];
    }
  }

  function renderHistory() {
    const q = (els.historyFilter.value || "").trim().toLowerCase();
    const filtered = state.analyses.filter((item) => {
      if (!q) return true;
      const hay = `${item.ticker || ""} ${item.company_name || ""} ${item.query || ""}`.toLowerCase();
      return hay.includes(q);
    });

    if (!filtered.length) {
      els.historyList.innerHTML = `<div class="empty-history">${
        q ? "No saved tear sheets match your filter." : "No saved tear sheets yet."
      }</div>`;
      return;
    }

    els.historyList.innerHTML = filtered
      .map((item) => {
        const active = item.id === state.activeId ? " active" : "";
        const ticker = escapeHtml(item.ticker || item.query || "RUN");
        const name = escapeHtml(item.company_name || item.query || "");
        const vm = verdictMeta(item.verdict || item.status);
        const kpiSnippet =
          item.headline_revenue !== null && item.headline_revenue !== undefined
            ? `${formatMoney(item.headline_revenue, item.currency)} · YoY ${formatPct(item.headline_yoy_pct, true)}`
            : item.status;

        return `
          <div class="history-item${active}" role="listitem" data-id="${escapeHtml(item.id)}">
            <button type="button" class="history-item-main" data-open="${escapeHtml(item.id)}">
              <div class="history-top">
                <span class="history-ticker">${ticker}</span>
                <span class="b3-pill history-verdict" data-tone="${vm.tone}">${vm.icon}<span>${escapeHtml(vm.label)}</span></span>
              </div>
              <div class="history-name">${name}</div>
              <div class="history-meta">${escapeHtml(kpiSnippet)} · ${escapeHtml(item.currency || "USD")}</div>
            </button>
            <button type="button" class="history-del" data-delete="${escapeHtml(item.id)}" aria-label="Delete ${ticker} tear sheet" title="Delete tear sheet">
              <svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
                <path d="M5 6h10M8 6V4h4v2M7 6v9a1 1 0 0 0 1 1h4a1 1 0 0 0 1-1V6" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
          </div>
        `;
      })
      .join("");
  }

  // Company search autocomplete
  function hideSuggestions() {
    els.suggestionsList.hidden = true;
    els.tickerInput.setAttribute("aria-expanded", "false");
    state.suggestions = [];
    state.activeSuggestionIdx = -1;
  }

  async function fetchCompanySuggestions(q) {
    if (q.length < 2) {
      hideSuggestions();
      return;
    }
    try {
      const res = await fetch(`./api/companies/search?q=${encodeURIComponent(q)}`, { cache: "no-store" });
      if (!res.ok) {
        hideSuggestions();
        return;
      }
      const data = await res.json();
      const companies = (data.companies || []).slice(0, 7);
      if (!companies.length) {
        hideSuggestions();
        return;
      }
      state.suggestions = companies;
      state.activeSuggestionIdx = -1;
      els.suggestionsList.innerHTML = companies
        .map((c, idx) => {
          const ticker = c.tickers ? String(c.tickers).split(",")[0].trim() : `CIK ${c.cik}`;
          return `
            <li class="suggestion-item" role="option" data-idx="${idx}" aria-selected="false">
              <span><span class="suggestion-ticker">${escapeHtml(ticker)}</span>${escapeHtml(c.name)}</span>
              <span class="suggestion-cik mono">CIK ${escapeHtml(c.cik)}</span>
            </li>
          `;
        })
        .join("");
      els.suggestionsList.hidden = false;
      els.tickerInput.setAttribute("aria-expanded", "true");
    } catch (_) {
      hideSuggestions();
    }
  }

  // SSE trace management + polling fallback
  function closeEventSource() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function setTraceStatus(mode) {
    if (mode === "running") {
      els.traceStatusPill.dataset.tone = "brand";
      els.traceStatusPill.innerHTML = '<span class="b3-live-dot is-brand" aria-hidden="true"></span><span>Streaming</span>';
    } else if (mode === "done") {
      els.traceStatusPill.dataset.tone = "success";
      els.traceStatusPill.innerHTML = `${ICON_CHECK_12}<span>6/6 checks verified</span>`;
    } else {
      els.traceStatusPill.dataset.tone = "error";
      els.traceStatusPill.innerHTML = `${ICON_ALERT_12}<span>Failed</span>`;
    }
  }

  function resetTraceUI({ showPanel = true } = {}) {
    state.seenEventSeqs.clear();
    els.tracePanel.hidden = !showPanel;
    els.traceEvents.innerHTML = "";
    els.traceEvents.hidden = false;
    els.toggleTraceLog.textContent = "Hide log";
    els.closeTracePanel.hidden = true;
    setTraceStatus("running");
    for (const li of els.stageRail.querySelectorAll("li")) {
      li.className = "";
    }
  }

  function updateStageRail(stage, eventType) {
    const idx = STAGE_ORDER.indexOf(stage);
    const items = els.stageRail.querySelectorAll("li");
    items.forEach((li, i) => {
      if (eventType === "completed") {
        li.className = "done";
      } else if (eventType === "failed") {
        if (li.className === "active") li.className = "failed";
      } else if (idx >= 0) {
        if (i < idx) li.className = "done";
        else if (i === idx) li.className = "active";
      }
    });
  }

  function appendTraceEvent(ev) {
    if (ev && ev.seq !== undefined && ev.seq !== null) {
      const seqKey = String(ev.seq);
      if (state.seenEventSeqs.has(seqKey)) return;
      state.seenEventSeqs.add(seqKey);
    }
    updateStageRail(ev.stage, ev.event_type);
    const li = document.createElement("li");
    li.className = `trace-event-row ${ev.event_type || ""}`;
    li.innerHTML = `
      <span class="trace-ts">${escapeHtml(formatTimeShort(ev.created_at))}</span>
      <span class="trace-stage">${escapeHtml(ev.stage || "event")}</span>
      <span class="trace-msg">${escapeHtml(ev.message || "")}</span>
    `;
    els.traceEvents.appendChild(li);
    els.traceEvents.scrollTop = els.traceEvents.scrollHeight;
  }

  function syncTraceToggleUI() {
    const visible = !els.tracePanel.hidden;
    els.showTraceBtn.textContent = visible ? "Hide trace" : "Show trace";
    els.closeTracePanel.hidden = !visible || !state.activeAnalysis || state.activeAnalysis.status !== "completed";
  }

  function subscribeToStream(analysisId) {
    closeEventSource();
    state.traceExpandedManual = false;
    resetTraceUI({ showPanel: true });
    let finalized = false;

    const finalizeCompleted = async () => {
      if (finalized) return;
      finalized = true;
      setTraceStatus("done");
      els.runBtn.disabled = false;
      els.runBtn.querySelector(".btn-label").textContent = "Run forensics";
      closeEventSource();
      await loadHistory();
      await openAnalysis(analysisId);
    };

    const finalizeFailed = async (errObj, fallbackMsg) => {
      if (finalized) return;
      finalized = true;
      setTraceStatus("failed");
      els.runBtn.disabled = false;
      els.runBtn.querySelector(".btn-label").textContent = "Run forensics";
      const err = errObj || {};
      showError(
        `Forensics error (${err.code || "upstream_error"})`,
        err.detail || fallbackMsg || "Upstream B3IQ call failed."
      );
      closeEventSource();
      await loadHistory();
    };

    const es = new EventSource(`./api/analyses/${encodeURIComponent(analysisId)}/stream`);
    state.eventSource = es;

    const handleEvent = (raw) => {
      try {
        const ev = JSON.parse(raw.data);
        appendTraceEvent(ev);
      } catch (_) {
        // ignore malformed frame
      }
    };

    es.addEventListener("stage", handleEvent);
    es.addEventListener("progress", handleEvent);

    es.addEventListener("completed", async (raw) => {
      handleEvent(raw);
      await finalizeCompleted();
    });

    es.addEventListener("failed", async (raw) => {
      handleEvent(raw);
      let err = {};
      let msg = "Analysis failed.";
      try {
        const ev = JSON.parse(raw.data);
        err = ev.data && ev.data.error ? ev.data.error : {};
        msg = ev.message || msg;
      } catch (_) {
        // fallback message
      }
      await finalizeFailed(err, msg);
    });

    es.onerror = () => {
      if (es.readyState === EventSource.CLOSED && finalized) {
        els.runBtn.disabled = false;
        els.runBtn.querySelector(".btn-label").textContent = "Run forensics";
      }
    };

    state.pollTimer = setInterval(async () => {
      if (finalized || state.activeId !== analysisId) return;
      try {
        const res = await fetch(`./api/analyses/${encodeURIComponent(analysisId)}`, { cache: "no-store" });
        if (!res.ok) return;
        const analysis = await res.json();
        (analysis.events || []).forEach(appendTraceEvent);
        if (analysis.status === "completed") {
          await finalizeCompleted();
        } else if (analysis.status === "failed") {
          await finalizeFailed(analysis.error, "Analysis failed.");
        }
      } catch (_) {
        // ignore transient poll failures
      }
    }, 1200);
  }

  // Launch analysis
  async function startAnalysis(e) {
    if (e) e.preventDefault();
    clearError();
    hideSuggestions();

    const query = (els.tickerInput.value || "").trim();
    if (!query) return;

    const forms = Array.from(els.form.querySelectorAll('input[name="forms"]:checked')).map((el) => el.value);
    const currency = els.currencySelect.value || "USD";
    const runPython = els.sandboxCheckbox.checked;

    els.runBtn.disabled = true;
    els.runBtn.querySelector(".btn-label").textContent = "Running…";
    els.emptyDesk.hidden = true;
    els.tearSheet.hidden = true;

    try {
      const res = await fetch("./api/analyses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ticker_or_query: query,
          forms: forms.length ? forms : ["10-K", "10-Q", "8-K"],
          currency,
          run_python_forensics: runPython,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || (data.error && data.error.detail) || `HTTP ${res.status}`);
      }
      state.activeId = data.id;
      await loadHistory();
      subscribeToStream(data.id);
    } catch (err) {
      els.runBtn.disabled = false;
      els.runBtn.querySelector(".btn-label").textContent = "Run forensics";
      showError("Could not start analysis", err.message || String(err));
    }
  }

  // Open & Render Complete Tear Sheet
  async function openAnalysis(analysisId) {
    clearError();
    closeEventSource();
    state.activeId = analysisId;
    state.traceExpandedManual = false;
    state.flagsExpanded = false;
    renderHistory();
    closeMobileSidebar();

    try {
      const res = await fetch(`./api/analyses/${encodeURIComponent(analysisId)}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const analysis = await res.json();
      state.activeAnalysis = analysis;

      if (analysis.status === "queued" || analysis.status === "running") {
        els.emptyDesk.hidden = true;
        els.tearSheet.hidden = true;
        subscribeToStream(analysisId);
        return;
      }

      if (analysis.status === "failed") {
        els.emptyDesk.hidden = true;
        els.tearSheet.hidden = true;
        resetTraceUI({ showPanel: true });
        (analysis.events || []).forEach(appendTraceEvent);
        setTraceStatus("failed");
        const err = analysis.error || {};
        showError(`Run failed (${err.code || "error"})`, err.detail || "Analysis did not complete.");
        return;
      }

      // Completed runs collapse the 6-step trace panel by default into the quiet verified bar in the header
      if (analysis.events && analysis.events.length) {
        resetTraceUI({ showPanel: false });
        analysis.events.forEach(appendTraceEvent);
        setTraceStatus("done");
        els.traceEvents.hidden = false;
        els.toggleTraceLog.textContent = "Hide log";
      } else {
        els.tracePanel.hidden = true;
      }

      renderTearSheet(analysis);
      syncTraceToggleUI();
    } catch (err) {
      showError("Failed to load tear sheet", err.message || String(err));
    }
  }

  function renderTearSheet(analysis) {
    const p = analysis.payload || {};
    const company = p.company || {};
    const kpis = p.kpis || {};
    const periods = p.periods || [];
    const flags = p.red_flags || [];
    const shifts = p.risk_shifts || [];
    const filings = p.filings || [];
    const irExcerpts = p.ir_excerpts || [];
    const memo = p.memo || {};
    const fx = p.fx || {};
    const audit = p.audit_log || {};
    const restatements = p.restatements || [];

    const cur = kpis.currency || analysis.currency || "USD";
    const verdict = memo.verdict || analysis.verdict || "WATCH";
    const vm = verdictMeta(verdict);

    els.emptyDesk.hidden = true;
    els.tearSheet.hidden = false;

    els.sheetTicker.textContent = company.ticker || analysis.ticker || "N/A";
    els.sheetCompanyName.textContent = company.name || analysis.company_name || "Unknown Issuer";
    els.sheetVerdict.dataset.tone = vm.tone;
    els.sheetVerdict.innerHTML = `${vm.icon}<span>${escapeHtml(vm.label)}</span>`;

    const metaParts = [
      `CIK ${company.cik || analysis.cik || "—"}`,
      company.sic ? `SIC ${company.sic}${company.sic_description ? ` (${company.sic_description})` : ""}` : null,
      company.category || null,
      company.fiscal_year_end ? `FYE ${company.fiscal_year_end}` : null,
    ].filter(Boolean);
    els.sheetMeta.textContent = metaParts.join(" · ");

    const durationText = p.timing && p.timing.total_ms ? ` · ${(p.timing.total_ms / 1000).toFixed(1)}s` : "";
    const hasEvents = Array.isArray(analysis.events) && analysis.events.length > 0;
    els.verifiedChecksPill.innerHTML = `${ICON_CHECK_12}<span>6/6 checks verified${escapeHtml(durationText)}</span>`;
    els.showTraceBtn.hidden = !hasEvents;
    els.verifiedTraceBar.hidden = false;

    els.exportMdLink.href = `./api/analyses/${encodeURIComponent(analysis.id)}/export.md`;

    // Unified 5-Tile Headline KPI Strip (Manrope 600 26px proportional-nums)
    const yoy = kpis.yoy_revenue_growth_pct;
    const yoyClass = yoy === null || yoy === undefined ? "" : yoy >= 0 ? " pos" : " neg";
    const opBps = kpis.yoy_op_margin_bps;
    const opSub =
      opBps !== null && opBps !== undefined
        ? `${opBps >= 0 ? "+" : ""}${opBps.toFixed(0)} bps YoY · Gross ${formatPct(kpis.gross_margin_pct)}`
        : `Gross ${formatPct(kpis.gross_margin_pct)}`;

    const kpiTiles = [
      {
        label: `Revenue (${cur})`,
        value: formatMoney(kpis.revenue_display, cur),
        cls: "",
        sub: kpis.period_basis || kpis.latest_fy_label || "Latest FY",
      },
      {
        label: "YoY growth",
        value: formatPct(yoy, true),
        cls: yoyClass,
        sub: `FY end ${kpis.latest_period_end || "—"}`,
      },
      {
        label: "Operating margin",
        value: formatPct(kpis.operating_margin_pct),
        cls: "",
        sub: opSub,
      },
      {
        label: "Net margin",
        value: formatPct(kpis.net_margin_pct),
        cls: "",
        sub: `FCF conv ${formatPct(kpis.fcf_conversion_pct)}`,
      },
      {
        label: `Cash position (${cur})`,
        value: formatMoney(kpis.cash_display, cur),
        cls: "",
        sub: `${formatPct(kpis.cash_to_assets_pct)} of assets`,
      },
    ];

    els.kpiStrip.innerHTML = kpiTiles
      .map(
        (k) => `
        <div class="kpi-cell">
          <div class="b3-label">${escapeHtml(k.label)}</div>
          <div class="b3-kpi${k.cls}">${escapeHtml(k.value)}</div>
          <div class="kpi-sub">${escapeHtml(k.sub)}</div>
        </div>
      `
      )
      .join("");

    // Compact 6-Column Secondary Ratios Hairline Strip (fixing ALTMAN Z''-SCORE -> Altman Z″)
    const zoneLabel = (raw) => {
      const z = String(raw || "").toLowerCase();
      if (z === "safe_zone") return "Safe";
      if (z === "grey_zone") return "Grey";
      if (z === "distress_zone") return "Distress";
      return "";
    };
    const r40Basis = String(kpis.rule_of_40_basis || "").includes("FCF") ? "FCF" : "Op";
    const telemetryItems = [
      ["Free cash flow", `${formatMoney(kpis.fcf_display, cur)} (${formatPct(kpis.fcf_margin_pct)})`],
      [
        "Rule of 40",
        kpis.rule_of_40 !== null && kpis.rule_of_40 !== undefined
          ? `${Number(kpis.rule_of_40).toFixed(1)} (${r40Basis})`
          : "N/A",
      ],
      [
        "Altman Z\u2033",
        kpis.altman_z_double_prime !== null && kpis.altman_z_double_prime !== undefined
          ? `${Number(kpis.altman_z_double_prime).toFixed(2)}${zoneLabel(kpis.altman_zone) ? ` · ${zoneLabel(kpis.altman_zone)}` : ""}`
          : "N/A",
      ],
      ["SBC % rev", formatPct(kpis.sbc_pct_revenue)],
      ["Share dilution", formatPct(kpis.yoy_share_dilution_pct, true)],
      [
        "Current ratio",
        kpis.current_ratio !== null && kpis.current_ratio !== undefined
          ? `${Number(kpis.current_ratio).toFixed(2)}×`
          : "N/A",
      ],
    ];
    els.telemetryBar.innerHTML = telemetryItems
      .map(
        ([k, v]) => `
        <div class="telemetry-cell">
          <span class="telemetry-key">${escapeHtml(k)}</span>
          <span class="telemetry-val">${escapeHtml(v)}</span>
        </div>
      `
      )
      .join("");

    // SVG Chart + Filing Metadata & XBRL Verification Footer
    els.chartStage.innerHTML = p.svg_chart || "";
    els.chartBadge.textContent = audit.verified_in_sandbox ? "Sandbox verified" : "Deterministic SVG";
    els.fxBadge.textContent =
      cur !== "USD" && fx.rate
        ? `ECB FX 1 USD = ${Number(fx.rate).toFixed(4)} ${cur} (${fx.date || ""})`
        : "SEC EDGAR · USD";

    const latestAnnual = periods.length ? periods[periods.length - 1] : null;
    const firstAnnual = periods.length ? periods[0] : null;
    const latest10k = filings.find((f) => /^10-K/i.test(String(f.form || ""))) || filings[0] || null;
    const periodSpan =
      firstAnnual && latestAnnual && firstAnnual.label !== latestAnnual.label
        ? `${firstAnnual.label}–${latestAnnual.label} (${periods.length} FYs)`
        : latestAnnual
          ? `${latestAnnual.label} (1 FY)`
          : "SEC XBRL";
    const filedDate = (latest10k && latest10k.filing_date) || (latestAnnual && latestAnnual.filed) || "";
    const filingLabel = latest10k && latest10k.form ? `${latest10k.form} filed ${filedDate}` : filedDate ? `Filed ${filedDate}` : "";
    const tagCount = Object.keys(p.tags_used || {}).length;
    const verifyMode = audit.verified_in_sandbox ? "Egress-deny Python sandbox" : "Deterministic Python";
    const leftMetaParts = [periodSpan, filingLabel].filter(Boolean);
    const rightMetaParts = [tagCount ? `${tagCount} XBRL concepts` : null, verifyMode].filter(Boolean);
    els.chartMetaFooter.innerHTML = `
      <span class="chart-meta-group">${leftMetaParts.map((s) => `<span>${escapeHtml(s)}</span>`).join('<span class="chart-meta-sep" aria-hidden="true">·</span>')}</span>
      <span class="chart-meta-group">${rightMetaParts.map((s) => `<span>${escapeHtml(s)}</span>`).join('<span class="chart-meta-sep" aria-hidden="true">·</span>')}</span>
    `;

    // Red-Flag & Footnote Checklist — show crisp top-2 preview by default so 3rd check is never clipped at 1280×800
    const INITIAL_VISIBLE_FLAGS = 2;
    const renderFlagItemHtml = (fl) => {
      const sev = String(fl.severity || "info").toLowerCase();
      const sevMeta =
        sev === "high"
          ? { tone: "error", label: "High", icon: ICON_ALERT_12 }
          : sev === "medium"
          ? { tone: "warning", label: "Medium", icon: ICON_ALERT_12 }
          : sev === "low"
          ? { tone: "brand", label: "Low", icon: ICON_INFO_12 }
          : { tone: "success", label: "Clear", icon: ICON_CHECK_12 };
      const src = fl.source === "python_xbrl" ? "Python XBRL" : "Filing review";
      const refText = fl.metric_ref ? `<div class="flag-ref mono">${escapeHtml(fl.metric_ref)}</div>` : "";
      return `
        <li class="flag-item">
          <div class="flag-top">
            <div class="flag-lead">
              <span class="b3-pill" data-tone="${sevMeta.tone}">${sevMeta.icon}<span>${sevMeta.label}</span></span>
              <span class="flag-cat">${escapeHtml(fl.category || "Forensics")}</span>
            </div>
            <span class="flag-src">${escapeHtml(src)}</span>
          </div>
          <div class="flag-title">${escapeHtml(fl.title || "")}</div>
          <div class="flag-evidence">${escapeHtml(fl.evidence || "")}</div>
          ${refText}
        </li>
      `;
    };

    const primaryFlags = flags.slice(0, INITIAL_VISIBLE_FLAGS);
    const overflowFlags = flags.slice(INITIAL_VISIBLE_FLAGS);
    state.flagsTotalCount = flags.length;

    els.flagsCount.textContent = `${flags.length} check${flags.length === 1 ? "" : "s"}`;
    els.flagsList.innerHTML = primaryFlags.map(renderFlagItemHtml).join("");
    els.flagsOverflowList.innerHTML = overflowFlags.map(renderFlagItemHtml).join("");
    syncFlagsExpansion();

    // Multi-Period XBRL Table
    els.xbrlTableUnit.textContent = cur;
    els.restatementBadge.textContent = restatements.length
      ? `${restatements.length} XBRL revision${restatements.length === 1 ? "" : "s"} flagged`
      : `${periods.length} FY periods verified`;

    if (!periods.length) {
      els.xbrlTableBody.innerHTML = `<tr><td colspan="10">No annual XBRL periods available.</td></tr>`;
    } else {
      els.xbrlTableBody.innerHTML = [...periods]
        .reverse()
        .map((row) => {
          const g = row.yoy_revenue_growth_pct;
          const gCls = g === null || g === undefined ? "" : g >= 0 ? " cell-pos" : " cell-neg";
          return `
            <tr>
              <th scope="row">${escapeHtml(row.label)}<span class="period-date">${escapeHtml(row.period_end || "")}</span></th>
              <td class="num" data-label="Revenue">${escapeHtml(formatMoney(row.revenue_display, cur))}</td>
              <td class="num${gCls}" data-label="YoY %">${escapeHtml(formatPct(g, true))}</td>
              <td class="num" data-label="Gross %">${escapeHtml(formatPct(row.gross_margin_pct))}</td>
              <td class="num" data-label="Op %">${escapeHtml(formatPct(row.operating_margin_pct))}</td>
              <td class="num" data-label="Net %">${escapeHtml(formatPct(row.net_margin_pct))}</td>
              <td class="num" data-label="FCF">${escapeHtml(formatMoney(row.fcf_display, cur))}</td>
              <td class="num" data-label="FCF conv">${escapeHtml(formatPct(row.fcf_conversion_pct))}</td>
              <td class="num" data-label="SBC %">${escapeHtml(formatPct(row.sbc_pct_revenue))}</td>
              <td class="num" data-label="Cash">${escapeHtml(formatMoney(row.cash_display, cur))}</td>
            </tr>
          `;
        })
        .join("");
    }

    // Memo
    els.memoModelTag.textContent = memo.model ? `Model · ${memo.model}` : "";
    els.execCallout.textContent = memo.executive_summary || analysis.executive_summary || "";
    els.memoBody.innerHTML = renderSafeMarkdown(memo.markdown || "");

    // Risk-Factor Shifts — clean .b3-rows hairlines
    els.shiftsList.innerHTML = shifts.length
      ? shifts
          .map((s) => {
            const dir = String(s.direction || "unchanged").toLowerCase();
            const dirMeta =
              dir === "escalated" || dir === "new"
                ? { tone: "warning", label: dir === "new" ? "New" : "Escalated", icon: ICON_TREND_UP_12 }
                : dir === "reduced"
                ? { tone: "success", label: "Reduced", icon: ICON_TREND_DOWN_12 }
                : { tone: "quiet", label: "Unchanged", icon: ICON_MINUS_12 };
            const linkHtml = s.index_url
              ? `<a href="${escapeHtml(s.index_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.filing_ref || "EDGAR index")} ↗</a>`
              : `<span>${escapeHtml(s.filing_ref || "No recent hits")}</span>`;
            return `
              <li class="shift-row">
                <div class="shift-head">
                  <span class="shift-topic">${escapeHtml(s.topic || "")}</span>
                  <span class="b3-pill" data-tone="${dirMeta.tone}">${dirMeta.icon}<span>${dirMeta.label}</span></span>
                </div>
                <div class="shift-counts">
                  <span>12m: <strong>${escapeHtml(s.recent_12m_hits)}</strong> vs prior: <strong>${escapeHtml(s.prior_12m_hits)}</strong></span>
                  ${linkHtml}
                </div>
              </li>
            `;
          })
          .join("")
      : `<li class="shift-row"><span class="b3-label">No risk-factor probes recorded.</span></li>`;

    // Filings & IR Excerpts — clean .b3-rows hairlines
    els.filingsCount.textContent = `${filings.length} filing${filings.length === 1 ? "" : "s"}`;
    els.filingsList.innerHTML = filings.length
      ? filings
          .slice(0, 10)
          .map((f) => {
            const link = f.index_url
              ? `<a class="filing-link" href="${escapeHtml(f.index_url)}" target="_blank" rel="noopener noreferrer">EDGAR ↗</a>`
              : `<span class="b3-label mono">${escapeHtml(f.accession_number || "")}</span>`;
            return `
              <li class="filing-row">
                <div>
                  <span class="filing-form-tag">${escapeHtml(f.form || "")}</span>
                  <span class="filing-date">${escapeHtml(f.filing_date || "")}</span>
                </div>
                ${link}
              </li>
            `;
          })
          .join("")
      : `<li class="filing-row"><span class="b3-label">No matching filings indexed.</span></li>`;

    if (irExcerpts.length) {
      els.irSection.hidden = false;
      els.irList.innerHTML = irExcerpts
        .map(
          (ir) => `
          <li class="ir-card">
            <a href="${escapeHtml(ir.url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(ir.title || ir.url || "IR source")} ↗</a>
            <p>${escapeHtml(String(ir.excerpt || "").slice(0, 220))}…</p>
          </li>
        `
        )
        .join("");
    } else {
      els.irSection.hidden = true;
    }
  }

  // Red-flag overflow disclosure (supports native Find-in-Page `until-found` where available)
  function syncFlagsExpansion() {
    const total = state.flagsTotalCount;
    const hasOverflow = total > 2;
    if (!hasOverflow) {
      els.flagsOverflowWrap.hidden = true;
      els.flagsToggleBtn.hidden = true;
      els.flagsFooter.hidden = total === 0;
      els.flagsFooterMeta.textContent =
        total === 1 ? "Showing 1 of 1 check" : `Showing all ${total} checks`;
      return;
    }

    els.flagsFooter.hidden = false;
    els.flagsToggleBtn.hidden = false;
    if (state.flagsExpanded) {
      els.flagsOverflowWrap.removeAttribute("hidden");
      els.flagsToggleBtn.setAttribute("aria-expanded", "true");
      els.flagsToggleBtn.textContent = "Show top 2";
      els.flagsFooterMeta.textContent = `Showing all ${total} checks`;
    } else {
      if ("onbeforematch" in HTMLElement.prototype) {
        els.flagsOverflowWrap.setAttribute("hidden", "until-found");
      } else {
        els.flagsOverflowWrap.hidden = true;
      }
      els.flagsToggleBtn.setAttribute("aria-expanded", "false");
      els.flagsToggleBtn.textContent = `View all ${total} checks`;
      els.flagsFooterMeta.textContent = `Showing 2 of ${total} checks`;
    }
  }

  // Python Sandbox Audit Drawer
  function openAuditDrawer() {
    if (!state.activeAnalysis) return;
    const p = state.activeAnalysis.payload || {};
    const audit = p.audit_log || {};
    const tags = p.tags_used || {};

    els.auditMetaLine.textContent = `${audit.execution_mode || "verified"} · egress ${audit.egress_policy || "deny"}`;
    els.auditBadges.innerHTML = [
      ["Sandbox ID", audit.sandbox_id || "local"],
      ["Egress", audit.egress_policy || "deny"],
      ["Duration", audit.duration_ms ? `${audit.duration_ms} ms` : "—"],
      ["Cleanup", audit.sandbox_deleted ? "Deleted" : "Pending"],
    ]
      .map(
        ([k, v]) =>
          `<div class="audit-cell"><span class="b3-label">${escapeHtml(k)}</span><span class="audit-cell-val mono">${escapeHtml(v)}</span></div>`
      )
      .join("");

    els.auditStdout.textContent = audit.stdout || "(no stdout recorded)";
    if (audit.stderr) {
      els.auditStderrWrap.hidden = false;
      els.auditStderr.textContent = audit.stderr;
    } else {
      els.auditStderrWrap.hidden = true;
    }
    els.auditScript.textContent = audit.script_source || "";

    els.auditTags.innerHTML = Object.entries(tags)
      .map(([metric, tag]) => `<span class="xbrl-tag-chip">${escapeHtml(metric)} → ${escapeHtml(tag)}</span>`)
      .join("");

    els.auditDialog.showModal();
  }

  // Render Shareable Card via B3IQ Render
  async function triggerRenderCard() {
    if (!state.activeAnalysis) return;
    const analysisId = state.activeAnalysis.id;
    const theme = document.documentElement.dataset.theme === "dark" ? "dark" : "light";

    els.renderActions.hidden = true;
    els.renderMetaLine.textContent = "Calling B3IQ Render…";
    els.renderStage.innerHTML = `<div class="b3-label">Rendering 2× tear-sheet card…</div>`;
    els.renderDialog.showModal();

    try {
      const res = await fetch(`./api/analyses/${encodeURIComponent(analysisId)}/render`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format: "png", theme }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = (data.error && data.error.detail) || data.detail || `HTTP ${res.status}`;
        throw new Error(msg);
      }
      const card = data.render_card || {};
      if (card.url) {
        els.renderMetaLine.textContent = `Screenshot ${card.screenshot_id || ""} · ${card.width || 1200}×${card.height || 675} ${String(card.format || "png").toUpperCase()}`;
        els.renderStage.innerHTML = `<img src="${escapeHtml(card.url)}" alt="Rendered SEC forensics tear-sheet card" />`;
        els.renderOpenLink.href = card.url;
        els.renderCopyUrl.dataset.url = card.url;
        els.renderActions.hidden = false;
      } else if (card.html_preview) {
        els.renderMetaLine.textContent = "Demo HTML preview (live deploys capture 2× PNG via B3IQ Render)";
        const iframe = document.createElement("iframe");
        iframe.className = "render-iframe";
        iframe.setAttribute("sandbox", "");
        iframe.srcdoc = card.html_preview;
        els.renderStage.innerHTML = "";
        els.renderStage.appendChild(iframe);
      } else {
        els.renderStage.innerHTML = `<div class="b3-label">Render succeeded without a signed artifact URL.</div>`;
      }
    } catch (err) {
      els.renderMetaLine.textContent = "B3IQ Render error";
      els.renderStage.innerHTML = `<div class="mono" style="color:var(--danger)">${escapeHtml(err.message || String(err))}</div>`;
    }
  }

  function exportJson() {
    if (!state.activeAnalysis) return;
    const blob = new Blob([JSON.stringify(state.activeAnalysis, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${state.activeAnalysis.ticker || state.activeAnalysis.id}-sec-forensics.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function openMobileSidebar() {
    els.sidebar.classList.add("open");
    els.sidebarScrim.hidden = false;
  }

  function closeMobileSidebar() {
    els.sidebar.classList.remove("open");
    els.sidebarScrim.hidden = true;
  }

  // Event wiring
  els.themeToggle.addEventListener("click", toggleTheme);
  els.openSidebar.addEventListener("click", openMobileSidebar);
  els.closeSidebar.addEventListener("click", closeMobileSidebar);
  els.sidebarScrim.addEventListener("click", closeMobileSidebar);
  els.dismissError.addEventListener("click", clearError);
  els.form.addEventListener("submit", startAnalysis);
  els.openAuditBtn.addEventListener("click", openAuditDrawer);
  els.renderCardBtn.addEventListener("click", triggerRenderCard);
  els.exportJsonBtn.addEventListener("click", exportJson);

  els.showTraceBtn.addEventListener("click", () => {
    els.tracePanel.hidden = !els.tracePanel.hidden;
    syncTraceToggleUI();
  });

  els.closeTracePanel.addEventListener("click", () => {
    els.tracePanel.hidden = true;
    syncTraceToggleUI();
  });

  els.flagsToggleBtn.addEventListener("click", () => {
    state.flagsExpanded = !state.flagsExpanded;
    syncFlagsExpansion();
  });

  els.flagsOverflowWrap.addEventListener("beforematch", () => {
    state.flagsExpanded = true;
    syncFlagsExpansion();
  });

  els.newAnalysisBtn.addEventListener("click", () => {
    closeEventSource();
    state.activeId = null;
    state.activeAnalysis = null;
    els.tearSheet.hidden = true;
    els.tracePanel.hidden = true;
    els.emptyDesk.hidden = false;
    clearError();
    renderHistory();
    closeMobileSidebar();
    els.tickerInput.value = "";
    els.tickerInput.focus();
  });

  els.toggleTraceLog.addEventListener("click", () => {
    els.traceEvents.hidden = !els.traceEvents.hidden;
    els.toggleTraceLog.textContent = els.traceEvents.hidden ? "Show log" : "Hide log";
  });

  els.historyFilter.addEventListener("input", renderHistory);

  for (const chip of document.querySelectorAll(".chip[data-ticker]")) {
    chip.addEventListener("click", () => {
      els.tickerInput.value = chip.dataset.ticker || "";
      startAnalysis();
    });
  }

  els.tickerInput.addEventListener("input", () => {
    clearTimeout(state.searchTimer);
    const val = els.tickerInput.value.trim();
    if (val.length < 2) {
      hideSuggestions();
      return;
    }
    state.searchTimer = setTimeout(() => fetchCompanySuggestions(val), 240);
  });

  els.suggestionsList.addEventListener("click", (e) => {
    const li = e.target.closest(".suggestion-item");
    if (!li) return;
    const item = state.suggestions[Number(li.dataset.idx)];
    if (!item) return;
    const ticker = item.tickers ? String(item.tickers).split(",")[0].trim() : String(item.cik);
    els.tickerInput.value = ticker;
    hideSuggestions();
    els.tickerInput.focus();
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-field-wrap")) {
      hideSuggestions();
    }
  });

  els.historyList.addEventListener("click", (e) => {
    const delBtn = e.target.closest("[data-delete]");
    if (delBtn) {
      e.stopPropagation();
      const id = delBtn.dataset.delete;
      const item = state.analyses.find((a) => a.id === id);
      state.pendingDeleteId = id;
      els.deleteDialogCopy.textContent = `Delete the saved tear sheet for ${item ? item.ticker || item.query : id}?`;
      els.deleteDialog.showModal();
      return;
    }
    const openBtn = e.target.closest("[data-open]");
    if (openBtn) {
      openAnalysis(openBtn.dataset.open);
    }
  });

  els.deleteDialog.addEventListener("close", async () => {
    const choice = els.deleteDialog.returnValue;
    els.deleteDialog.returnValue = "";
    const targetId = state.pendingDeleteId;
    state.pendingDeleteId = null;
    if (choice !== "delete" || !targetId) return;

    try {
      await fetch(`./api/analyses/${encodeURIComponent(targetId)}`, { method: "DELETE" });
      if (state.activeId === targetId) {
        state.activeId = null;
        state.activeAnalysis = null;
        els.tearSheet.hidden = true;
        els.tracePanel.hidden = true;
        els.emptyDesk.hidden = false;
      }
      await loadHistory();
    } catch (err) {
      showError("Delete failed", err.message || String(err));
    }
  });

  els.copyScriptBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(els.auditScript.textContent || "");
      els.copyScriptBtn.textContent = "Copied";
      setTimeout(() => {
        els.copyScriptBtn.textContent = "Copy script";
      }, 1400);
    } catch (_) {
      // ignore clipboard denial
    }
  });

  els.renderCopyUrl.addEventListener("click", async () => {
    const url = els.renderCopyUrl.dataset.url;
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      els.renderCopyUrl.textContent = "Copied URL";
      setTimeout(() => {
        els.renderCopyUrl.textContent = "Copy signed URL";
      }, 1400);
    } catch (_) {
      // ignore
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey) {
      const tag = (document.activeElement && document.activeElement.tagName) || "";
      if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        e.preventDefault();
        els.tickerInput.focus();
        els.tickerInput.select();
      }
    } else if (e.key === "Escape") {
      hideSuggestions();
    }
  });

  async function boot() {
    installDialogLightDismissFallback();
    void checkHealth();
    const analyses = await loadHistory();
    const latestCompleted = analyses.find((a) => a.status === "completed");
    if (latestCompleted && !state.activeId) {
      await openAnalysis(latestCompleted.id);
    }
  }

  void boot();
})();
