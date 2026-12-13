(() => {
  "use strict";

  B3UI.mount();

  const CURRENCY_SYMBOLS = { USD: "$", EUR: "€", GBP: "£", JPY: "¥" };
  const STAGE_ORDER = ["resolve", "xbrl_fx", "filings_ir", "python_sandbox", "synthesis", "persist"];
  const PRESERVE_UPPER_WORDS = new Set([
    "NVIDIA", "AMD", "IBM", "TSMC", "ASML", "ARM", "SAP", "ADP", "AT&T", "GE",
    "GM", "HP", "HPE", "UPS", "CSX", "CVS", "LLC", "LLP", "LP", "PLC", "NV",
    "SA", "AG", "SE", "US", "USA", "UK", "AI", "IT", "IP", "II", "III",
  ]);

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
    searchTimer: null,
    suggestions: [],
    selectedCompany: null,
    activeSuggestionIdx: -1,
    flagsExpanded: false,
    flagsTotalCount: 0,
    demoMode: false,
    isSubmitting: false,
    startRequestSeq: 0,
  };

  const $ = (id) => document.getElementById(id);
  const els = {
    sidebar: $("sidebar"),
    sidebarScrim: $("sidebar-scrim"),
    openSidebar: $("open-sidebar"),
    closeSidebar: $("close-sidebar"),
    themeToggle: $("theme-toggle"),
    topbarTitle: $("topbar-title"),
    deskStatus: $("desk-status"),
    deskStatusLabel: $("desk-status-label"),
    newAnalysisBtn: $("new-analysis-btn"),
    historyFilter: $("history-filter"),
    historyList: $("history-list"),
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
    showTraceBtn: $("show-trace-btn"),
    showTraceLabel: $("show-trace-label"),
    kpiStrip: $("kpi-strip"),
    telemetryBar: $("telemetry-bar"),
    chartStage: $("chart-stage"),
    chartMetaFooter: $("chart-meta-footer"),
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
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatCompanyName(raw) {
    const clean = String(raw || "").trim();
    if (!clean) return "Unknown Issuer";
    // Only normalize all-uppercase SEC EDGAR names like "MICROSOFT CORP" -> "Microsoft Corp"
    if (/[A-Z]/.test(clean) && !/[a-z]/.test(clean)) {
      return clean
        .split(/\s+/)
        .map((word) => {
          const bare = word.replace(/[.,/]+$/g, "");
          if (PRESERVE_UPPER_WORDS.has(bare)) return word;
          return word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
        })
        .join(" ");
    }
    return clean;
  }

  function formatShortFy(fyLabel) {
    const m = /^FY(\d{4})$/i.exec(String(fyLabel || "").trim());
    return m ? `FY${m[1].slice(2)}` : String(fyLabel || "Latest FY");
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

  function setDeskStatus(tone, label) {
    if (!els.deskStatus || !els.deskStatusLabel) return;
    els.deskStatus.dataset.tone = tone;
    els.deskStatusLabel.textContent = label;
  }

  function syncIdleStatus() {
    if (state.demoMode) {
      setDeskStatus("warning", "Demo mode");
    } else {
      setDeskStatus("live", "Ready");
    }
  }

  function setRunControlsBusy(busy) {
    const isBusy = Boolean(busy);
    state.isSubmitting = isBusy;
    els.runBtn.disabled = isBusy;
    const labelEl = els.runBtn.querySelector(".btn-label");
    if (labelEl) {
      labelEl.textContent = isBusy ? "Analyzing…" : "Analyze";
    }
    for (const chip of document.querySelectorAll(".chip[data-ticker]")) {
      chip.disabled = isBusy;
    }
  }

  function formatTopbarTitle(analysis) {
    if (!analysis) return "SEC Analyst";
    const company = (analysis.payload && analysis.payload.company) || {};
    const ticker = String(company.ticker || analysis.ticker || "").trim();
    const rawName = String(company.name || analysis.company_name || "").trim();
    const displayName = rawName ? formatCompanyName(rawName) : "";
    if (ticker && displayName) return `${ticker} · ${displayName}`;
    if (ticker) return ticker;
    if (displayName) return displayName;
    const query = String(analysis.query || "").trim();
    return query ? query.toUpperCase() : "SEC Analyst";
  }

  function formatVerificationMode(audit) {
    const mode = String((audit && (audit.verification_mode || audit.execution_mode)) || "").trim();
    if (mode === "b3iq_code_interpreter") return "B3IQ code-interpreter";
    if (
      mode === "sandbox_concurrency_limited" ||
      mode === "local_fallback" ||
      (audit && audit.execution_mode === "local_fallback")
    ) {
      return "Local fallback (sandbox concurrency limit)";
    }
    if (mode === "local_deterministic") return "Local deterministic Python";
    if (mode === "demo_local") return "Demo offline Python";
    return mode || "verified";
  }

  async function parseJsonSafe(res) {
    const text = await res.text();
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch (_) {
      return null;
    }
  }

  async function extractHttpError(res) {
    const data = await parseJsonSafe(res);
    if (data && typeof data === "object") {
      if (data.error && typeof data.error === "object" && data.error.detail) {
        return String(data.error.detail);
      }
      if (data.error && typeof data.error === "object" && data.error.message) {
        return String(data.error.message);
      }
      if (typeof data.detail === "string" && data.detail) {
        return data.detail;
      }
      if (Array.isArray(data.detail) && data.detail.length) {
        return data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
      }
      if (typeof data.message === "string" && data.message) {
        return data.message;
      }
    }
    return `HTTP ${res.status}${res.statusText ? ` ${res.statusText}` : ""}`;
  }

  function closeMenus() {
    for (const menu of document.querySelectorAll("details.b3-menu[open]")) {
      menu.removeAttribute("open");
    }
  }

  function verdictMeta(raw) {
    const code = String(raw || "WATCH").toUpperCase();
    if (code === "INCOMPLETE") {
      return { tone: "quiet", label: "Incomplete", icon: ICON_MINUS_12 };
    }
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

  // Health check
  async function checkHealth() {
    try {
      const res = await fetch("./healthz", { cache: "no-store" });
      if (!res.ok) {
        if (!state.eventSource) {
          setDeskStatus("error", "Degraded");
        }
        return;
      }
      const data = await parseJsonSafe(res);
      if (!data || typeof data !== "object") {
        if (!state.eventSource) {
          setDeskStatus("error", "Degraded");
        }
        return;
      }
      state.demoMode = Boolean(data.demo_mode);
      if (state.demoMode) {
        document.querySelectorAll(".chip[data-ticker]").forEach(chip => {
          chip.hidden = !["NVDA", "AAPL"].includes(chip.dataset.ticker);
        });
        els.tickerInput.placeholder = "Sample company · NVDA or AAPL";
        els.sandboxCheckbox.closest("label").hidden = true;
      }
      if (!state.eventSource) {
        if (data.ok || data.demo_mode) {
          syncIdleStatus();
        } else {
          setDeskStatus("error", "Degraded");
        }
      }
    } catch (_) {
      if (!state.eventSource) {
        setDeskStatus("error", "Offline");
      }
    }
  }

  // Saved analyses sidebar
  async function loadHistory() {
    try {
      const res = await fetch("./api/analyses?limit=60", { cache: "no-store" });
      if (!res.ok) return [];
      const data = await parseJsonSafe(res);
      if (!data || typeof data !== "object") return [];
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
        const name = escapeHtml(formatCompanyName(item.company_name || item.query || ""));
        const vm = verdictMeta(item.verdict || item.status);
        const kpiSnippet =
          item.headline_revenue !== null && item.headline_revenue !== undefined
            ? `${formatMoney(item.headline_revenue, item.currency)} · ${formatPct(item.headline_yoy_pct, true)}`
            : item.status;

        return `
          <div class="history-item${active}" role="listitem" data-id="${escapeHtml(item.id)}">
            <button type="button" class="history-item-main" data-open="${escapeHtml(item.id)}">
              <div class="history-top">
                <span class="history-ticker">${ticker}${item.id.startsWith("sec_sample_") ? " · Sample" : ""}</span>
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
    clearTimeout(state.searchTimer);
    state.searchRequest?.abort();
    state.searchRequest = null;
    els.tickerInput.removeAttribute("aria-activedescendant");
    els.suggestionsList.hidden = true;
    els.tickerInput.setAttribute("aria-expanded", "false");
    state.suggestions = [];
    state.activeSuggestionIdx = -1;
  }

  async function fetchCompanySuggestions(q) {
    const request = state.searchRequest = new AbortController();
    if (q.length < 2) {
      hideSuggestions();
      return;
    }
    try {
      const res = await fetch(`./api/companies/search?q=${encodeURIComponent(q)}`, { cache: "no-store", signal: request.signal });
      if (state.searchRequest !== request) return;
      if (!res.ok) {
        hideSuggestions();
        return;
      }
      const data = await parseJsonSafe(res);
      if (state.searchRequest !== request) return;
      if (!data || typeof data !== "object") {
        hideSuggestions();
        return;
      }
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
            <li class="suggestion-item" role="option" id="company-option-${idx}" data-idx="${idx}" aria-selected="false">
              <span><span class="suggestion-ticker">${escapeHtml(ticker)}</span>${escapeHtml(c.name)}</span>
              <span class="suggestion-cik mono">CIK ${escapeHtml(c.cik)}</span>
            </li>
          `;
        })
        .join("");
      els.suggestionsList.hidden = false;
      els.tickerInput.setAttribute("aria-expanded", "true");
    } catch (_) {
      if (state.searchRequest === request) hideSuggestions();
    }
  }

  // Only pass fixed tool labels and aggregate counts to the activity dock.
  // Replayed SSE events and polling snapshots can contain the same stage.
  function startActivity(title, mode) {
    const run = window.B3Activity?.start({ title, mode });
    const seen = new Set();
    let ended = false;
    let partial = false;
    return {
      mode,
      log(tool, label, tone = "info", detail = "") {
        const key = tool + "/" + label;
        if (ended || seen.has(key)) return;
        seen.add(key);
        if (tone === "warning") partial = true;
        run?.log(tool, label, { tone, detail });
      },
      end(label, tone) {
        if (ended) return;
        ended = true;
        run?.end(label, { tone: tone || (partial ? "warning" : "success") });
      },
    };
  }

  function analysisProgress(activity, ev) {
    const { event_type: type, stage, data = {} } = ev;
    if (data?.queued) return activity.log("Queue", "Waiting for an analysis slot");
    if (activity.mode !== "live") {
      if (data?.demo_mode) activity.log("Library", "Loaded example figures", "success");
      if (type === "completed") activity.log("Python", "Calculated sample metrics locally", "success");
      return;
    }
    const log = activity.log;
    if (type === "stage") {
      switch (stage) {
        case "resolve": return log("SEC EDGAR", "Finding the company");
        case "xbrl_fx": return log("SEC EDGAR", "Reading XBRL facts");
        case "filings_ir": return log("SEC EDGAR", "Comparing disclosure periods");
        case "python_sandbox":
          return data.execution_mode === "local_deterministic"
            ? log("Python", "Calculating locally") : log("Sandbox", "Preparing isolated Python");
        case "synthesis":
          return data.model === "metrics-only"
            ? log("Summary", "Using comparable figures only", "warning")
            : log("Inference", "Writing the analyst memo");
      }
    }
    if (type !== "progress" || !data) return;
    if (stage === "resolve" && data.cik) log("SEC EDGAR", "Company identified", "success");
    if (stage === "xbrl_fx" && Array.isArray(data.concepts_loaded)) {
      log("XBRL", "Financial facts loaded", "success", data.concepts_loaded.length + " measures");
      if (data.fx?.source === "io.b3os/frankfurter/latest-rates") log("FX", "Exchange rate loaded", "success");
    }
    if (stage === "filings_ir") {
      if (data.vision_warning) log("Browsers", "Using filings without investor releases", "warning");
      if (data.ir_count > 0) log("Browsers", "Found investor releases", "success");
      if (data.unavailable_topics > 0) log("SEC EDGAR", "Some searches were incomplete", "warning");
      if (Number.isInteger(data.filings_count)) log("SEC EDGAR", "Filings indexed", "success", data.filings_count + " filings");
    }
    if (stage === "python_sandbox") {
      if (data.kpis) log("Python", data.verified_in_sandbox ? "Metrics calculated in sandbox" : "Metrics calculated locally", "success");
      else if (data.execution_mode === "local_fallback") log("Python", "Sandbox busy · calculating locally", "warning");
      else if (data.sandbox_deleted === true) log("Sandbox", "Released workspace", "success");
      else if (data.sandbox_deleted === false) log("Sandbox", "Cleanup unconfirmed", "warning");
      else if (data.sandbox_id) log("Python", "Computing financial ratios");
    }
  }

  // SSE trace management + polling fallback
  function closeEventSource() {
    state.analysisActivity?.end("Tracking paused", "warning");
    state.analysisActivity = null;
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
      els.traceStatusPill.innerHTML = `${ICON_CHECK_12}<span>Verified</span>`;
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
    li.className = B3UI.cn("trace-event-row", ev.event_type);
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
    els.showTraceLabel.textContent = visible ? "Hide trace" : "Trace";
    els.showTraceBtn.setAttribute("aria-expanded", visible ? "true" : "false");
    els.closeTracePanel.hidden = !visible || !state.activeAnalysis || state.activeAnalysis.status !== "completed";
  }

  function subscribeToStream(analysisId, activity) {
    closeEventSource();
    state.analysisActivity = activity;
    const request = state.startRequestSeq;
    const current = () => request === state.startRequestSeq && state.activeId === analysisId;
    let failures = 0;
    resetTraceUI({ showPanel: true });
    setRunControlsBusy(true);
    setDeskStatus("brand", "Analyzing…");
    let finalized = false;

    const finalizeCompleted = async () => {
      if (finalized || !current()) return;
      finalized = true;
      activity.end("Tear sheet ready");
      setTraceStatus("done");
      setRunControlsBusy(false);
      closeEventSource();
      syncIdleStatus();
      void loadHistory();
      if (current()) await openAnalysis(analysisId);
    };

    const finalizeFailed = async (errObj, fallbackMsg) => {
      if (finalized || !current()) return;
      finalized = true;
      activity.end("Analysis failed", "error");
      setTraceStatus("failed");
      setRunControlsBusy(false);
      const err = errObj || {};
      showError(
        `Forensics error (${err.code || "upstream_error"})`,
        err.detail || fallbackMsg || "Upstream B3IQ call failed."
      );
      closeEventSource();
      setDeskStatus("error", "Run failed");
      await loadHistory();
    };

    const es = new EventSource(`./api/analyses/${encodeURIComponent(analysisId)}/stream`);
    state.eventSource = es;

    const handleEvent = (raw) => {
      if (finalized || !current()) return;
      try {
        const ev = JSON.parse(raw.data);
        analysisProgress(activity, ev);
        appendTraceEvent(ev);
        if (ev.stage === "resolve" && ev.data && (ev.data.ticker || ev.data.name)) {
          els.topbarTitle.textContent = formatTopbarTitle({
            ticker: ev.data.ticker,
            company_name: ev.data.name,
          });
        }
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
      if (!finalized && current()) activity.log("Updates", "Checking progress by polling");
    };

    state.pollTimer = setInterval(async () => {
      if (finalized || !current()) return;
      try {
        const res = await fetch(`./api/analyses/${encodeURIComponent(analysisId)}`, { cache: "no-store" });
        if (!res.ok) throw new Error();
        const analysis = await parseJsonSafe(res);
        if (finalized || !current()) return;
        if (!analysis || typeof analysis !== "object") throw new Error();
        failures = 0;
        for (const ev of analysis.events || []) analysisProgress(activity, ev);
        els.topbarTitle.textContent = formatTopbarTitle(analysis);
        (analysis.events || []).forEach(appendTraceEvent);
        if (analysis.status === "completed") {
          await finalizeCompleted();
        } else if (analysis.status === "failed") {
          await finalizeFailed(analysis.error, "Analysis failed.");
        }
      } catch (_) {
        if (!finalized && current() && es.readyState !== EventSource.OPEN && ++failures >= 4) {
          finalized = true;
          activity.end("Updates unavailable", "warning");
          closeEventSource();
          setRunControlsBusy(false);
          setDeskStatus("warning", "Updates paused");
          showError("Tracking paused", "Reopen the analysis to check progress.");
        }
      }
    }, 1200);
  }

  // Launch analysis
  async function startAnalysis(e) {
    if (e) e.preventDefault();
    if (state.isSubmitting || els.runBtn.disabled) return;
    clearError();
    hideSuggestions();
    closeMenus();

    const sample = e?.currentTarget?.id === "sample-company";
    const query = sample ? "NVDA" : (els.tickerInput.value || "").trim();
    if (!query) return;
    const selected = !sample && state.selectedCompany?.ticker === query ? state.selectedCompany : null;

    const forms = [...els.form.querySelectorAll('[role="checkbox"][name="forms"]')]
      .filter(control => control.checked)
      .map(control => control.value);
    const currency = els.currencySelect.value || "USD";
    const runPython = els.sandboxCheckbox ? els.sandboxCheckbox.checked : true;
    const selectedForms = forms.length ? forms : ["10-K", "10-Q", "8-K"];
    // The explicit example uses fixed data. Reopen a matching saved sheet
    // without launching a duplicate job. Live submissions always fetch afresh.
    if (sample) {
      const existing = state.analyses.find(item =>
        item.id.startsWith("sec_sample_") && item.status === "completed" &&
        item.ticker === query && item.currency === currency &&
        item.run_python_forensics === runPython &&
        JSON.stringify(item.forms) === JSON.stringify(selectedForms));
      if (existing) return openAnalysis(existing.id);
    }
    const reqSeq = ++state.startRequestSeq;
    const activity = startActivity("SEC analysis", sample ? "sample" : state.demoMode ? "demo" : "live");
    activity.log("Analysis", activity.mode === "live" ? "Submitting analysis" : "Opening sample");

    setRunControlsBusy(true);
    els.emptyDesk.hidden = true;
    els.tearSheet.hidden = true;

    try {
      const res = await fetch("./api/analyses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sample,
          ticker_or_query: selected?.cik ? String(selected.cik) : query,
          forms: selectedForms,
          currency,
          run_python_forensics: runPython,
        }),
      });
      if (!res.ok) {
        throw new Error(await extractHttpError(res));
      }
      const data = await parseJsonSafe(res);
      if (!data || typeof data !== "object" || !data.id) {
        throw new Error("Server returned an unexpected response.");
      }
      if (reqSeq !== state.startRequestSeq) {
        activity.end("Tracking paused", "warning");
        await loadHistory();
        return;
      }
      state.activeId = data.id;
      state.activeAnalysis = data;
      els.topbarTitle.textContent = formatTopbarTitle(data);
      subscribeToStream(data.id, activity);
      void loadHistory();
    } catch (err) {
      activity.end("Could not start analysis", "error");
      if (reqSeq !== state.startRequestSeq) return;
      setRunControlsBusy(false);
      syncIdleStatus();
      if (state.activeAnalysis && state.activeAnalysis.status === "completed") {
        els.tearSheet.hidden = false;
        els.emptyDesk.hidden = true;
      } else if (state.activeAnalysis && state.activeAnalysis.status === "failed") {
        els.tracePanel.hidden = false;
        els.tearSheet.hidden = true;
        els.emptyDesk.hidden = true;
      } else {
        els.tearSheet.hidden = true;
        els.emptyDesk.hidden = false;
      }
      showError("Could not start analysis", err.message || String(err));
    }
  }

  // Open & Render Complete Tear Sheet
  async function openAnalysis(analysisId) {
    state.startRequestSeq += 1;
    clearError();
    closeEventSource();
    setRunControlsBusy(false);
    closeMenus();
    hideSuggestions();
    state.activeId = analysisId;
    state.flagsExpanded = false;
    // Never show the previous company's numbers under a newly selected name.
    els.tearSheet.hidden = true;
    els.tracePanel.hidden = true;
    els.emptyDesk.hidden = true;
    state.activeAnalysis = null;
    setDeskStatus("brand", "Loading…");
    const cachedSummary = state.analyses.find((a) => a.id === analysisId);
    if (cachedSummary) {
      els.topbarTitle.textContent = formatTopbarTitle(cachedSummary);
    }
    renderHistory();
    closeMobileSidebar();

    try {
      const res = await fetch(`./api/analyses/${encodeURIComponent(analysisId)}`, { cache: "no-store" });
      if (!res.ok) {
        throw new Error(await extractHttpError(res));
      }
      const analysis = await parseJsonSafe(res);
      if (!analysis || typeof analysis !== "object") {
        throw new Error("Server returned an unexpected response.");
      }
      if (state.activeId !== analysisId) return;
      state.activeAnalysis = analysis;
      els.topbarTitle.textContent = formatTopbarTitle(analysis);

      if (analysis.status === "queued" || analysis.status === "running") {
        els.emptyDesk.hidden = true;
        els.tearSheet.hidden = true;
        const isSample = analysis.id.startsWith("sec_sample_") || analysis.payload?.demo_mode;
        subscribeToStream(analysisId, startActivity("SEC analysis", state.demoMode ? "demo" : isSample ? "sample" : "live"));
        return;
      }

      if (analysis.status === "failed") {
        els.emptyDesk.hidden = true;
        els.tearSheet.hidden = true;
        resetTraceUI({ showPanel: true });
        (analysis.events || []).forEach(appendTraceEvent);
        setTraceStatus("failed");
        setDeskStatus("error", "Run failed");
        const err = analysis.error || {};
        showError(`Run failed (${err.code || "error"})`, err.detail || "Analysis did not complete.");
        return;
      }

      syncIdleStatus();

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
      if (state.activeId !== analysisId) return;
      setDeskStatus("error", "Couldn’t load analysis");
      showError("Failed to load tear sheet", err.message || String(err));
    }
  }

  // Resolve only the accession attached to the selected fact. The newest
  // issuer filing can cover a different year or form.
  function revenueSource(row, company) {
    const cik = String(company?.cik || "").replace(/^0+/, "");
    const id = String(row.accession_number || "");
    if (!/^\d{1,10}$/.test(cik) || !/^\d{10}-\d\d-\d{6}$/.test(id)) return "";
    return `https://www.sec.gov/Archives/edgar/data/${cik}/${id.replaceAll("-", "")}/${id}-index.htm`;
  }

  function selectYear(index) {
    const p = state.activeAnalysis?.payload;
    const row = p?.periods?.[index];
    const detail = $("year-detail");
    $("year-label").textContent = row ? "Revenue · " + row.label : "Revenue";
    const currency = p?.kpis?.currency || state.activeAnalysis?.currency || "USD";
    $("year-units").textContent = row ? currency : "";
    if (!row) {
      detail.textContent = "No annual period available.";
      return;
    }
    for (const button of els.chartStage.querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.period) === index));
    }
    const metric = $("margin-select").querySelector('[aria-pressed="true"]').dataset.margin;
    const net = metric === "net_margin_pct";
    const income = net ? row.net_income_usd : row.operating_income_usd;
    const margin = net ? "Net margin" : "Operating margin";
    const exact = value => Number.isFinite(value) ? value.toLocaleString("en-US",{maximumFractionDigits:2}) : "Unavailable";
    const hasRevenue = Number.isFinite(row.revenue_usd);
    const source = hasRevenue && revenueSource(row, p.company);
    const growth = row.yoy_revenue_growth_pct;
    const audit = p.audit_log;
    const mode = audit?.verification_mode || audit?.execution_mode ? formatVerificationMode(audit) : "Calculation mode unavailable";
    const fx = currency !== "USD" ? `<p>${Number.isFinite(p.fx?.rate) && hasRevenue
      ? `USD ${exact(row.revenue_usd)} × ${escapeHtml(p.fx.rate)} = ${escapeHtml(currency)} ${exact(row.revenue_display)}` : "Exchange rate unavailable"}</p>` : "";
    detail.innerHTML = `
      <div class="year-amount">${escapeHtml(formatMoney(row.revenue_display, currency))}</div>
      <span class="b3-label">${Number.isFinite(growth) ? escapeHtml(formatPct(growth,true))+" year over year" : "No prior-year comparison"}</span>
      <dl>
        <div><dt>Year ended</dt><dd>${escapeHtml(row.period_end || "Unknown")}</dd></div>
        <div><dt>${margin}</dt><dd>${escapeHtml(formatPct(row[metric]))}</dd></div>
        <div><dt>Filed</dt><dd>${escapeHtml(row.filed || "Unknown")}</dd></div>
        <div><dt>Revenue source</dt><dd>${source
          ? `<a target="_blank" rel="noopener noreferrer" href="${source}">Open ${escapeHtml(row.form || "filing")} ↗</a>`
          : "Filing link unavailable"}</dd></div>
      </dl>
      <div class="year-origin">${p.demo_mode ? "Illustrative figures · Offline sample" : "SEC EDGAR · XBRL"}</div>
      <details class="year-math">
        <summary>View calculation</summary>
        <p>Revenue · USD ${exact(row.revenue_usd)}</p>
        <code>${escapeHtml(p.tags_used?.revenue || "Revenue tag unavailable")}</code>
        ${fx}
        <p>${margin} · ${Number.isFinite(income) && hasRevenue && row.revenue_usd !== 0 && Number.isFinite(row[metric])
          ? `${exact(income)} ÷ ${exact(row.revenue_usd)} = ${escapeHtml(formatPct(row[metric]))}` : "Insufficient data"}</p>
        <code>${escapeHtml(p.tags_used?.[net ? "net_income" : "operating_income"] || "Income tag unavailable")}</code>
        <p>${escapeHtml(mode)}</p>
      </details>`;
  }

  els.chartStage.addEventListener("click", event => {
    const column = event.target.closest("button[data-period]");
    if (column) selectYear(Number(column.dataset.period));
  });

  // Revenue and margin share fiscal-year columns, each with its own scale.
  // Straight segments stop at missing periods rather than implying continuity.
  function renderAnnualTrend(periods, currency, selected = periods.length - 1) {
    const rows = periods.slice(-6);
    if (!rows.length) {
      selectYear(-1);
      els.chartStage.textContent = "No annual data in the selected filings.";
      return;
    }
    const metric = $("margin-select").querySelector('[aria-pressed="true"]').dataset.margin;
    const margins = rows.map(r => r[metric]).filter(Number.isFinite);
    const floor = Math.min(0, ...margins);
    const span = Math.max(0, ...margins) - floor || 1;
    const revenues = rows.map(r => r.revenue_display).filter(Number.isFinite);
    const low = Math.min(0, ...revenues);
    const high = Math.max(0, ...revenues);
    const scale = high - low || 1;
    const x = i => 100 * (i + 0.5) / rows.length;
    const y = v => 64 - 50 * (v - floor) / span;
    let lines = "";
    const columns = rows.map((row, i) => {
      const margin = row[metric];
      const rev = row.revenue_display;
      const previous = rows[i - 1]?.[metric];
      const present = Number.isFinite(margin);
      if (present && Number.isFinite(previous)) {
        lines += `<line x1="${x(i-1)}%" x2="${x(i)}%" y1="${y(previous)}" y2="${y(margin)}" />`;
      }
      const height = Number.isFinite(rev) ? 100 * Math.abs(rev) / scale : 0;
      const bottom = 100 * (Math.min(0, rev || 0) - low) / scale;
      return `<button type="button" class="annual-column" data-period="${periods.length - rows.length + i}" aria-controls="year-detail" aria-label="${escapeHtml(row.label)} revenue ${escapeHtml(formatMoney(rev, currency))}">
        <span class="margin-amount" ${present ? "" : "data-missing"} style="top:${present ? y(margin) : 40}px">${present ? escapeHtml(formatPct(margin)) : "—"}</span>
        <span class="annual-bar"><i style="height:${height}%;bottom:${bottom}%"></i></span>
        <strong>${escapeHtml(formatMoney(rev, currency))}</strong>
        <span>${escapeHtml(formatShortFy(row.label))}</span>
      </button>`;
    });
    els.chartStage.innerHTML = `<div class="annual-series" style="--years:${rows.length};--zero:${100 * high / scale}%">
      <svg aria-hidden="true" width="100%" height="80" stroke="currentColor" stroke-width="2">${lines}</svg>
      ${columns.join("")}
    </div>`;
    selectYear(selected);
    const active = els.chartStage.querySelector('[aria-pressed="true"]');
    if (active && els.chartStage.scrollWidth > els.chartStage.clientWidth) {
      els.chartStage.scrollLeft = active.offsetLeft - (els.chartStage.clientWidth - active.offsetWidth) / 2;
    }
  }

  $("margin-select").addEventListener("click", e => {
    const selected = e.target.closest("[data-margin]");
    if (!selected) return;
    for (const button of $("margin-select").children) button.setAttribute("aria-pressed", String(button === selected));
    const analysis = state.activeAnalysis;
    const p = analysis?.payload;
    const active = els.chartStage.querySelector('[aria-pressed="true"]');
    if (p) renderAnnualTrend(p.periods || [], p.kpis?.currency || analysis.currency || "USD", Number(active?.dataset.period ?? -1));
  });

  function searchCount(count, search) {
    if (search?.status === "lower_bound") return `≥${escapeHtml(search.minimum)}`;
    if (Number.isInteger(count) && count >= 0) return String(count);
    return "Unknown";
  }

  function sampleLink(search) {
    if (!search?.index_url) return "";
    try {
      const url = new URL(search.index_url);
      if (url.protocol !== "https:" || !/(^|\.)sec\.gov$/i.test(url.hostname)) return "";
      return `<a href="${escapeHtml(url.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(search.filing_ref || "EDGAR filing")} ↗</a>`;
    } catch {
      return "";
    }
  }

  function renderSearchWindow(label, search) {
    if (!search) return "";
    const note = search.status === "lower_bound" ? "Minimum only" :
      search.status !== "exact" ? "Exact count unavailable" :
      search.count === 0 ? "No matches" : sampleLink(search);
    return `<div class="search-window">
      <span>${label} · ${escapeHtml(search.start_date)} – ${escapeHtml(search.end_date)}</span>
      ${note ? `<span>${note}</span>` : ""}
    </div>`;
  }

  function renderRiskShifts(shifts) {
    const comparable = row =>
      Number.isInteger(row.recent_12m_hits) && Number.isInteger(row.prior_12m_hits) &&
      ["new", "escalated", "reduced", "unchanged"].includes(row.direction);
    const count = shifts.filter(comparable).length;
    $("risk-coverage").textContent = shifts.length ? `${count} of ${shifts.length} comparable` : "";
    const labels = {
      new: ["brand", "Recent only", ICON_TREND_UP_12],
      escalated: ["brand", "More", ICON_TREND_UP_12],
      reduced: ["quiet", "Fewer", ICON_TREND_DOWN_12],
      unchanged: ["quiet", "Same", ICON_MINUS_12],
      unknown: ["quiet", "Incomplete", ICON_MINUS_12],
    };
    els.shiftsList.innerHTML = shifts.map(row => {
      const direction = comparable(row) ? row.direction : "unknown";
      const [tone, label, icon] = labels[direction];
      const details = renderSearchWindow("Recent", row.recent_search) + renderSearchWindow("Prior", row.prior_search);
      return `<li class="shift-row" data-direction="${direction}">
        <div class="shift-head">
          <span class="shift-topic">${escapeHtml(row.topic)}</span>
          <span class="b3-pill" data-tone="${tone}">${icon}${label}</span>
        </div>
        <div class="shift-counts">
          <span>Recent <strong>${searchCount(row.recent_12m_hits, row.recent_search)}</strong></span>
          <span>Prior <strong>${searchCount(row.prior_12m_hits, row.prior_search)}</strong></span>
        </div>
        <details class="shift-search">
          <summary>Search evidence</summary>
          <p>${escapeHtml(row.query || "Search terms unavailable")}</p>
          ${details || sampleLink(row)}
        </details>
      </li>`;
    }).join("") || '<li class="shift-row">No full-text searches recorded.</li>';
  }

  function renderTearSheet(analysis) {
    const p = analysis.payload || {};
    $("sheet-sample").hidden = !p.demo_mode;
    try { localStorage.setItem("sec-last-open", analysis.id); } catch { /* ephemeral session */ }
    const company = p.company || {};
    const kpis = p.kpis || {};
    const periods = p.periods || [];
    const isNotice = flag => String(flag.severity || "info").toLowerCase() === "info";
    const notices = (p.red_flags || []).filter(isNotice);
    const flags = (p.red_flags || []).filter(flag => !isNotice(flag));
    const shifts = p.risk_shifts || [];
    const filings = p.filings || [];
    const irExcerpts = p.ir_excerpts || [];
    const memo = p.memo || {};
    const fx = p.fx || {};
    const restatements = p.restatements || [];

    const cur = kpis.currency || analysis.currency || "USD";
    const verdict = memo.verdict || analysis.verdict || "WATCH";
    const vm = verdictMeta(verdict);

    const ticker = company.ticker || analysis.ticker || "N/A";
    const displayName = formatCompanyName(company.name || analysis.company_name || "Unknown Issuer");
    const latestAnnual = periods.length ? periods[periods.length - 1] : null;
    const firstAnnual = periods.length ? periods[0] : null;
    const latest10k = filings.find((f) => /^10-K/i.test(String(f.form || ""))) || null;

    const audit = p.audit_log || {};
    const isLocalFallback =
      audit.execution_mode === "local_fallback" ||
      audit.verification_mode === "sandbox_concurrency_limited";

    els.emptyDesk.hidden = true;
    els.tearSheet.hidden = false;

    els.topbarTitle.textContent = formatTopbarTitle(analysis);
    els.tickerInput.value = ticker;
    state.selectedCompany = company.cik ? { ticker, cik: company.cik } : null;
    els.currencySelect.value = cur;
    els.sheetTicker.textContent = ticker;
    els.sheetCompanyName.textContent = displayName;
    els.sheetVerdict.dataset.tone = vm.tone;
    els.sheetVerdict.innerHTML = `${vm.icon}<span>${escapeHtml(vm.label)}</span>`;

    // Concise 1-line metadata: CIK 789019 · FY2026 10-K · Verified in 13.3s
    const fyTag = kpis.latest_fy_label && kpis.latest_fy_label !== "N/A" ? kpis.latest_fy_label : "";
    const formTag = latest10k?.form || "";
    const filingSummary = [fyTag, formTag].filter(Boolean).join(" ");
    const durationPart =
      p.timing?.total_ms ? `Analyzed in ${(p.timing.total_ms / 1000).toFixed(1)}s` : "";
    const metaParts = [
      `CIK ${company.cik || analysis.cik || "—"}`,
      filingSummary || null,
      isLocalFallback ? "Local fallback (sandbox busy)" : null,
      shifts.some(row => row.direction === "unknown") ? "Partial EDGAR coverage" : null,
      durationPart,
    ].filter(Boolean);
    els.sheetMeta.textContent = metaParts.join(" · ");

    const hasEvents = Array.isArray(analysis.events) && analysis.events.length > 0;
    els.showTraceBtn.hidden = !hasEvents;
    els.exportMdLink.href = `./api/analyses/${encodeURIComponent(analysis.id)}/export.md`;

    // 4 Hero KPIs: Revenue, Operating margin, Net margin, Free cash flow
    const isTtm = String(kpis.period_basis || "").startsWith("TTM");
    const revLabel = isTtm
      ? "Revenue (TTM)"
      : kpis.latest_fy_label && kpis.latest_fy_label !== "N/A"
        ? `Revenue (${kpis.latest_fy_label})`
        : `Revenue (${cur})`;
    const yoy = kpis.yoy_revenue_growth_pct;
    const yoyHtml =
      yoy !== null && yoy !== undefined
        ? `<span class="${yoy >= 0 ? "delta-pos" : "delta-neg"}">${escapeHtml(formatPct(yoy, true))} YoY</span>`
        : "YoY N/A";
    const revSubHtml = `${escapeHtml(formatShortFy(kpis.latest_fy_label))} · ${yoyHtml}`;

    const opBps = kpis.yoy_op_margin_bps;
    const opBpsStr =
      opBps !== null && opBps !== undefined ? ` · ${opBps >= 0 ? "+" : ""}${opBps.toFixed(0)} bps` : "";
    const opSubHtml = escapeHtml(`Gross ${formatPct(kpis.gross_margin_pct)}${opBpsStr}`);

    const latestNetIncome = latestAnnual ? latestAnnual.net_income_display : null;
    const netSubHtml =
      latestNetIncome !== null && latestNetIncome !== undefined
        ? escapeHtml(`${formatMoney(latestNetIncome, cur)} net income`)
        : escapeHtml(`FCF conv ${formatPct(kpis.fcf_conversion_pct)}`);

    const fcfMarginPart = kpis.fcf_margin_pct !== null && kpis.fcf_margin_pct !== undefined
      ? `${formatPct(kpis.fcf_margin_pct)} margin`
      : null;
    const cashPart = kpis.cash_display !== null && kpis.cash_display !== undefined
      ? `${formatMoney(kpis.cash_display, cur)} cash`
      : null;
    const fcfSubHtml = escapeHtml([fcfMarginPart, cashPart].filter(Boolean).join(" · ") || "Annual free cash flow");

    const kpiTiles = [
      { label: revLabel, value: formatMoney(kpis.revenue_display, cur), subHtml: revSubHtml },
      { label: "Operating margin", value: formatPct(kpis.operating_margin_pct), subHtml: opSubHtml },
      { label: "Net margin", value: formatPct(kpis.net_margin_pct), subHtml: netSubHtml },
      { label: "Free cash flow", value: formatMoney(kpis.fcf_display, cur), subHtml: fcfSubHtml },
    ];

    els.kpiStrip.innerHTML = kpiTiles
      .map(
        (k) => `
        <div class="kpi-cell">
          <div class="b3-label">${escapeHtml(k.label)}</div>
          <div class="b3-kpi">${escapeHtml(k.value)}</div>
          <div class="kpi-sub">${k.subHtml}</div>
        </div>
      `
      )
      .join("");

    // Clean Chart Panel + Concise Footer (`FY2023–FY2026 · SEC EDGAR (USD)`)
    renderAnnualTrend(periods, cur);
    els.fxBadge.textContent =
      cur !== "USD" && fx.rate ? `1 USD = ${Number(fx.rate).toFixed(4)} ${cur}` : "";

    const periodSpan =
      firstAnnual && latestAnnual && firstAnnual.label !== latestAnnual.label
        ? `${firstAnnual.label}–${latestAnnual.label}`
        : latestAnnual
          ? latestAnnual.label
          : "Annual";
    els.chartMetaFooter.textContent = `${periodSpan} · ${cur}`;
    const instruction = document.createElement("span");
    instruction.textContent = periods.length ? "Select a year for evidence" : "";
    els.chartMetaFooter.append(instruction);

    // Red Flags — crisp top-2 preview with unboxed count & `View all N →`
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
      const refAttr = fl.metric_ref ? ` title="${escapeHtml(fl.metric_ref)}"` : "";
      return `
        <li class="flag-item"${refAttr}>
          <div class="flag-top">
            <span class="b3-pill" data-tone="${sevMeta.tone}">${sevMeta.icon}<span>${sevMeta.label}</span></span>
            <span class="flag-cat">${escapeHtml(fl.category || "Forensics")}</span>
          </div>
          <div class="flag-title">${escapeHtml(fl.title || "")}</div>
          <div class="flag-evidence" title="${escapeHtml(fl.evidence || "")}">${escapeHtml(fl.evidence || "")}</div>
        </li>
      `;
    };

    $("flag-notes").replaceChildren();
    for (const notice of notices) {
      const note = document.createElement("div");
      note.className = "check-note";
      const title = document.createElement("strong");
      title.textContent = notice.title;
      note.append(title, notice.evidence || "");
      $("flag-notes").append(note);
    }
    if (!flags.length && !notices.length) $("flag-notes").textContent = "No findings reported.";
    const primaryFlags = flags.slice(0, INITIAL_VISIBLE_FLAGS);
    const overflowFlags = flags.slice(INITIAL_VISIBLE_FLAGS);
    state.flagsTotalCount = flags.length;

    els.flagsCount.textContent = String(flags.length);
    els.flagsList.innerHTML = primaryFlags.map(renderFlagItemHtml).join("");
    els.flagsOverflowList.innerHTML = overflowFlags.map(renderFlagItemHtml).join("");
    syncFlagsExpansion();

    // Below-the-fold Secondary Ratios Strip (5 clean ratios)
    const zoneLabel = (raw) => {
      const z = String(raw || "").toLowerCase();
      if (z === "safe_zone") return "Safe";
      if (z === "grey_zone") return "Grey";
      if (z === "distress_zone") return "Distress";
      return "";
    };
    const r40Basis = String(kpis.rule_of_40_basis || "").includes("FCF") ? "FCF" : "Op";
    const telemetryItems = [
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

    // Multi-Period XBRL Table
    els.xbrlTableUnit.textContent = cur;
    els.restatementBadge.textContent = restatements.length
      ? `${restatements.length} XBRL revision${restatements.length === 1 ? "" : "s"}`
      : `${periods.length} FY periods`;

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
    els.memoModelTag.textContent = memo.model === "metrics-only" ? "Metrics only"
      : memo.model ? `Model · ${memo.model}` : "";
    els.execCallout.textContent = memo.executive_summary || analysis.executive_summary || "";
    const text = memo.markdown || "";
    const intro = `### Executive Overview\n${els.execCallout.textContent}\n\n`;
    els.memoBody.innerHTML = renderSafeMarkdown(text.startsWith(intro) ? text.slice(intro.length) : text);

    renderRiskShifts(shifts);

    // Filings & IR Excerpts
    els.filingsCount.textContent = String(filings.length);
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
      els.flagsFooterMeta.textContent = total === 1 ? "1 finding" : `${total} findings`;
      return;
    }

    els.flagsFooter.hidden = false;
    els.flagsToggleBtn.hidden = false;
    if (state.flagsExpanded) {
      els.flagsOverflowWrap.removeAttribute("hidden");
      els.flagsToggleBtn.setAttribute("aria-expanded", "true");
      els.flagsToggleBtn.textContent = "Show top 2";
      els.flagsFooterMeta.textContent = `Showing all ${total}`;
    } else {
      if ("onbeforematch" in HTMLElement.prototype) {
        els.flagsOverflowWrap.setAttribute("hidden", "until-found");
      } else {
        els.flagsOverflowWrap.hidden = true;
      }
      els.flagsToggleBtn.setAttribute("aria-expanded", "false");
      els.flagsToggleBtn.textContent = `View all ${total} →`;
      els.flagsFooterMeta.textContent = `Showing 2 of ${total}`;
    }
  }

  // Python Sandbox Audit Drawer
  function openAuditDrawer() {
    closeMenus();
    if (!state.activeAnalysis) return;
    const p = state.activeAnalysis.payload || {};
    const audit = p.audit_log || {};
    const tags = p.tags_used || {};

    const isLocalFallback =
      audit.execution_mode === "local_fallback" ||
      audit.verification_mode === "sandbox_concurrency_limited";

    els.auditMetaLine.textContent = `${formatVerificationMode(audit)} · egress ${audit.egress_policy || "deny"}`;
    els.auditBadges.innerHTML = [
      ["Sandbox ID", audit.sandbox_id || (isLocalFallback ? "local fallback (quota)" : "local")],
      ["Egress", audit.egress_policy || "deny"],
      ["Duration", audit.duration_ms ? `${audit.duration_ms} ms` : "—"],
      ["Cleanup", audit.sandbox_id ? (audit.sandbox_deleted ? "Deleted" : "Pending") : "N/A (local)"],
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
    closeMenus();
    if (!state.activeAnalysis) return;
    const analysisId = state.activeAnalysis.id;
    const theme = document.documentElement.dataset.theme === "dark" ? "dark" : "light";

    els.renderActions.hidden = true;
    const sample = state.activeAnalysis.payload?.demo_mode;
    els.renderMetaLine.textContent = sample ? "Preparing local preview…" : "Calling B3IQ Render…";
    els.renderStage.innerHTML = `<div class="b3-label">Rendering 2× tear-sheet card…</div>`;
    els.renderDialog.showModal();
    const activity = startActivity("Tear sheet card", sample ? "sample" : "live");
    activity.log(sample ? "Preview" : "Render", "Preparing tear sheet card");

    try {
      const res = await fetch(`./api/analyses/${encodeURIComponent(analysisId)}/render`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format: "png", theme }),
      });
      if (!res.ok) {
        throw new Error(await extractHttpError(res));
      }
      const data = await parseJsonSafe(res);
      if (!data || typeof data !== "object") {
        throw new Error("Server returned an unexpected response.");
      }
      const card = data.render_card || {};
      const ready = Boolean(card.url || card.html_preview);
      activity.end(ready ? "Card ready" : "Card unavailable", ready ? "success" : "warning");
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
      activity.end("Card failed", "error");
      els.renderMetaLine.textContent = "B3IQ Render error";
      els.renderStage.innerHTML = `<div class="mono" style="color:var(--danger)">${escapeHtml(err.message || String(err))}</div>`;
    }
  }

  function exportJson() {
    closeMenus();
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
  $("sample-company").addEventListener("click", startAnalysis);
  els.form.addEventListener("submit", startAnalysis);
  els.openAuditBtn.addEventListener("click", openAuditDrawer);
  els.renderCardBtn.addEventListener("click", triggerRenderCard);
  els.exportJsonBtn.addEventListener("click", exportJson);
  els.exportMdLink.addEventListener("click", closeMenus);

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
    state.startRequestSeq += 1;
    closeEventSource();
    setRunControlsBusy(false);
    closeMenus();
    state.activeId = null;
    state.activeAnalysis = null;
    els.topbarTitle.textContent = "SEC Analyst";
    els.tearSheet.hidden = true;
    els.tracePanel.hidden = true;
    els.emptyDesk.hidden = false;
    syncIdleStatus();
    clearError();
    renderHistory();
    closeMobileSidebar();
    try { localStorage.removeItem("sec-last-open"); } catch { /* ephemeral session */ }
    hideSuggestions();
    state.selectedCompany = null;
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
      if (chip.disabled || state.isSubmitting || els.runBtn.disabled) return;
      state.selectedCompany = null;
      els.tickerInput.value = chip.dataset.ticker || "";
      startAnalysis();
    });
  }

  els.tickerInput.addEventListener("input", () => {
    state.selectedCompany = null;
    hideSuggestions();
    const val = els.tickerInput.value.trim();
    if (val.length < 2) {
      hideSuggestions();
      return;
    }
    state.searchTimer = setTimeout(() => fetchCompanySuggestions(val), 240);
  });

  function selectCompany(item) {
    if (!item) return;
    const ticker = item.tickers ? String(item.tickers).split(",")[0].trim() : String(item.cik);
    state.selectedCompany = { ticker, cik: item.cik };
    els.tickerInput.value = ticker;
    hideSuggestions();
    els.tickerInput.focus();
  }

  els.suggestionsList.addEventListener("click", (e) => {
    const li = e.target.closest(".suggestion-item");
    if (li) selectCompany(state.suggestions[Number(li.dataset.idx)]);
  });

  els.tickerInput.addEventListener("keydown", (e) => {
    const count = state.suggestions.length;
    if (!count || e.isComposing) return;
    if (e.key === "Escape") return hideSuggestions();
    if (e.key === "Enter" && state.activeSuggestionIdx >= 0) {
      e.preventDefault();
      return selectCompany(state.suggestions[state.activeSuggestionIdx]);
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const previous = state.activeSuggestionIdx;
    const next = e.key === "ArrowDown" ? (previous + 1) % count : previous <= 0 ? count - 1 : previous - 1;
    state.activeSuggestionIdx = next;
    const options = els.suggestionsList.children;
    options[previous]?.setAttribute("aria-selected", "false");
    options[next].setAttribute("aria-selected", "true");
    els.tickerInput.setAttribute("aria-activedescendant", options[next].id);
    options[next].scrollIntoView({ block: "nearest" });
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-field-wrap")) {
      hideSuggestions();
    }
    if (!e.target.closest("details.b3-menu")) {
      closeMenus();
    }
  });

  els.historyList.addEventListener("click", (e) => {
    const delBtn = e.target.closest("[data-delete]");
    if (delBtn) {
      e.stopPropagation();
      const id = delBtn.dataset.delete;
      const item = state.analyses.find((a) => a.id === id);
      void deleteAnalysis(id, item?.ticker || item?.query);
      return;
    }
    const openBtn = e.target.closest("[data-open]");
    if (openBtn) {
      openAnalysis(openBtn.dataset.open);
    }
  });

  async function deleteAnalysis(targetId, company) {
    if (!await B3UI.confirm({
      title: "Delete saved tear sheet?",
      description: company
        ? `The tear sheet for ${company} and its trace will be permanently removed.`
        : "This tear sheet and its trace will be permanently removed.",
      confirmLabel: "Delete tear sheet",
      cancelLabel: "Cancel",
      destructive: true,
    })) return;

    try {
      const res = await fetch(`./api/analyses/${encodeURIComponent(targetId)}`, { method: "DELETE" });
      if (!res.ok) {
        throw new Error(await extractHttpError(res));
      }
      if (state.activeId === targetId) {
        state.startRequestSeq += 1;
        closeEventSource();
        setRunControlsBusy(false);
        state.activeId = null;
        state.activeAnalysis = null;
        els.topbarTitle.textContent = "SEC Analyst";
        els.tearSheet.hidden = true;
        els.tracePanel.hidden = true;
        els.emptyDesk.hidden = false;
        syncIdleStatus();
        clearError();
      }
      await loadHistory();
    } catch (err) {
      showError("Delete failed", err.message || String(err));
    }
  }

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
    if (e.defaultPrevented || e.target.closest?.('[role="alertdialog"], [role="listbox"], [role="combobox"]')) return;
    if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey) {
      const tag = (document.activeElement && document.activeElement.tagName) || "";
      if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        e.preventDefault();
        els.tickerInput.focus();
        els.tickerInput.select();
      }
    } else if (e.key === "Escape") {
      hideSuggestions();
      closeMenus();
    }
  });

  async function boot() {
    installDialogLightDismissFallback();
    void checkHealth();
    const analyses = await loadHistory();
    let last;
    try { last = localStorage.getItem("sec-last-open"); } catch { /* ephemeral session */ }
    const latestCompleted = analyses.find((a) => a.id === last && a.status === "completed");
    if (latestCompleted && !state.activeId) {
      await openAnalysis(latestCompleted.id);
    }
  }

  void boot();
})();
