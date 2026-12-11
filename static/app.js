(() => {
  "use strict";

  const CURRENCY_SYMBOLS = { USD: "$", EUR: "€", GBP: "£", JPY: "¥" };
  const STAGE_ORDER = ["resolve", "xbrl_fx", "filings_ir", "python_sandbox", "synthesis", "persist"];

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
  };

  // DOM helpers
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
    healthDot: $("health-dot"),
    healthLabel: $("health-label"),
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
    traceDot: $("trace-dot"),
    traceStatus: $("trace-status"),
    stageRail: $("stage-rail"),
    traceEvents: $("trace-events"),
    toggleTraceLog: $("toggle-trace-log"),
    emptyDesk: $("empty-desk"),
    tearSheet: $("tear-sheet"),
    sheetTicker: $("sheet-ticker"),
    sheetCompanyName: $("sheet-company-name"),
    sheetVerdict: $("sheet-verdict"),
    sheetMeta: $("sheet-meta"),
    kpiStrip: $("kpi-strip"),
    telemetryBar: $("telemetry-bar"),
    chartStage: $("chart-stage"),
    chartBadge: $("chart-badge"),
    fxBadge: $("fx-badge"),
    flagsCount: $("flags-count"),
    flagsList: $("flags-list"),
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

  // Theme management synced across tabs via meta[name="color-scheme"]
  function applyTheme(scheme) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = scheme;
    document.documentElement.dataset.theme = scheme;
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      localStorage.setItem("color-scheme", next);
    } catch (_) {
      // ignore storage errors in private frames
    }
  }

  window.addEventListener("storage", (e) => {
    if (e.key === "color-scheme" && (e.newValue === "light" || e.newValue === "dark")) {
      applyTheme(e.newValue);
    }
  });

  // Progressive enhancement fallback for <dialog closedby="any">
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

  // Error helpers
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
      const data = await res.json();
      if (data.ok) {
        els.healthDot.className = "status-dot ok";
        els.healthLabel.textContent = `SQLite ${data.db} · v${data.version || "1.0"}`;
        els.demoBadge.hidden = !data.demo_mode;
      } else {
        els.healthDot.className = "status-dot err";
        els.healthLabel.textContent = "DB unavailable";
      }
    } catch (_) {
      els.healthDot.className = "status-dot err";
      els.healthLabel.textContent = "Server offline";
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
      // non-fatal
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
        const verdict = item.verdict || (item.status === "failed" ? "FAILED" : item.status.toUpperCase());
        const vClass =
          verdict === "CLEAN"
            ? "verdict-CLEAN"
            : verdict === "WATCH"
            ? "verdict-WATCH"
            : verdict === "ELEVATED_RISK" || verdict === "FAILED"
            ? "verdict-ELEVATED_RISK"
            : "";
        const kpiSnippet =
          item.headline_revenue !== null && item.headline_revenue !== undefined
            ? `${formatMoney(item.headline_revenue, item.currency)} · YoY ${formatPct(item.headline_yoy_pct, true)}`
            : item.status;

        return `
          <div class="history-item${active}" role="listitem" data-id="${escapeHtml(item.id)}">
            <button type="button" class="history-item-main" data-open="${escapeHtml(item.id)}">
              <div class="history-top">
                <span class="history-ticker mono">${ticker}</span>
                <span class="history-verdict mono ${vClass}">${escapeHtml(verdict.replaceAll("_", " "))}</span>
              </div>
              <div class="history-name">${name}</div>
              <div class="history-meta mono">${escapeHtml(kpiSnippet)} · ${escapeHtml(item.currency || "USD")}</div>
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
              <span><span class="suggestion-ticker mono">${escapeHtml(ticker)}</span>${escapeHtml(c.name)}</span>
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

  function resetTraceUI() {
    state.seenEventSeqs.clear();
    els.tracePanel.hidden = false;
    els.traceEvents.innerHTML = "";
    els.traceEvents.hidden = false;
    els.toggleTraceLog.textContent = "Hide Log";
    els.traceDot.className = "pulse-dot running";
    els.traceStatus.textContent = "STREAMING";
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

  function subscribeToStream(analysisId) {
    closeEventSource();
    resetTraceUI();
    let finalized = false;

    const finalizeCompleted = async () => {
      if (finalized) return;
      finalized = true;
      els.traceDot.className = "pulse-dot done";
      els.traceStatus.textContent = "VERIFIED";
      els.runBtn.disabled = false;
      els.runBtn.querySelector(".btn-label").textContent = "Run Forensics";
      closeEventSource();
      await loadHistory();
      await openAnalysis(analysisId, { keepTrace: true });
    };

    const finalizeFailed = async (errObj, fallbackMsg) => {
      if (finalized) return;
      finalized = true;
      els.traceDot.className = "pulse-dot failed";
      els.traceStatus.textContent = "FAILED";
      els.runBtn.disabled = false;
      els.runBtn.querySelector(".btn-label").textContent = "Run Forensics";
      const err = errObj || {};
      showError(
        `Forensics Error (${err.code || "upstream_error"})`,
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
        els.runBtn.querySelector(".btn-label").textContent = "Run Forensics";
      }
    };

    // Lightweight polling fallback guarantees live trace & completion behind SSE-buffering proxies.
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
        // ignore transient poll failures while stream is active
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
      els.runBtn.querySelector(".btn-label").textContent = "Run Forensics";
      showError("Could not start analysis", err.message || String(err));
    }
  }

  // Open & Render Complete Tear Sheet
  async function openAnalysis(analysisId, opts = {}) {
    clearError();
    closeEventSource();
    state.activeId = analysisId;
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
        resetTraceUI();
        (analysis.events || []).forEach(appendTraceEvent);
        els.traceDot.className = "pulse-dot failed";
        els.traceStatus.textContent = "FAILED";
        const err = analysis.error || {};
        showError(`Run Failed (${err.code || "error"})`, err.detail || "Analysis did not complete.");
        return;
      }

      if (opts.keepTrace) {
        els.tracePanel.hidden = false;
      } else if (analysis.events && analysis.events.length) {
        resetTraceUI();
        analysis.events.forEach(appendTraceEvent);
        els.traceDot.className = "pulse-dot done";
        els.traceStatus.textContent = "VERIFIED";
        els.traceEvents.hidden = true;
        els.toggleTraceLog.textContent = "Show Log";
      } else {
        els.tracePanel.hidden = true;
      }

      renderTearSheet(analysis);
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

    els.emptyDesk.hidden = true;
    els.tearSheet.hidden = false;

    els.sheetTicker.textContent = company.ticker || analysis.ticker || "N/A";
    els.sheetCompanyName.textContent = company.name || analysis.company_name || "Unknown Issuer";
    els.sheetVerdict.textContent = verdict.replaceAll("_", " ");
    els.sheetVerdict.className = `verdict-pill mono verdict-${verdict}`;

    const metaParts = [
      `CIK ${company.cik || analysis.cik || "—"}`,
      company.sic ? `SIC ${company.sic} (${company.sic_description || ""})` : null,
      company.category || null,
      company.fiscal_year_end ? `FYE ${company.fiscal_year_end}` : null,
      p.timing && p.timing.total_ms ? `Completed in ${(p.timing.total_ms / 1000).toFixed(1)}s` : null,
    ].filter(Boolean);
    els.sheetMeta.textContent = metaParts.join(" · ");

    els.exportMdLink.href = `./api/analyses/${encodeURIComponent(analysis.id)}/export.md`;

    // 5-Tile KPI Strip
    const yoy = kpis.yoy_revenue_growth_pct;
    const yoyClass = yoy === null || yoy === undefined ? "" : yoy >= 0 ? " pos" : " neg";
    const opBps = kpis.yoy_op_margin_bps;
    const opSub =
      opBps !== null && opBps !== undefined
        ? `${opBps >= 0 ? "+" : ""}${opBps.toFixed(0)} bps YoY · Gross ${formatPct(kpis.gross_margin_pct)}`
        : `Gross ${formatPct(kpis.gross_margin_pct)}`;

    const kpiTiles = [
      {
        label: `REVENUE (${cur})`,
        value: formatMoney(kpis.revenue_display, cur),
        cls: "",
        sub: kpis.period_basis || kpis.latest_fy_label || "Latest FY",
      },
      {
        label: "YOY REVENUE GROWTH",
        value: formatPct(yoy, true),
        cls: yoyClass,
        sub: `Latest FY end ${kpis.latest_period_end || "—"}`,
      },
      {
        label: "OPERATING MARGIN",
        value: formatPct(kpis.operating_margin_pct),
        cls: "",
        sub: opSub,
      },
      {
        label: "NET MARGIN",
        value: formatPct(kpis.net_margin_pct),
        cls: "",
        sub: `FCF Conv ${formatPct(kpis.fcf_conversion_pct)}`,
      },
      {
        label: `CASH POSITION (${cur})`,
        value: formatMoney(kpis.cash_display, cur),
        cls: "",
        sub: `Cash / Assets ${formatPct(kpis.cash_to_assets_pct)}`,
      },
    ];

    els.kpiStrip.innerHTML = kpiTiles
      .map(
        (k) => `
        <div class="kpi-card">
          <div class="kpi-label mono">${escapeHtml(k.label)}</div>
          <div class="kpi-value${k.cls}">${escapeHtml(k.value)}</div>
          <div class="kpi-sub">${escapeHtml(k.sub)}</div>
        </div>
      `
      )
      .join("");

    // Secondary Forensics Telemetry Strip
    const telemetryItems = [
      ["FREE CASH FLOW", `${formatMoney(kpis.fcf_display, cur)} (${formatPct(kpis.fcf_margin_pct)})`],
      ["RULE-OF-40", kpis.rule_of_40 !== null && kpis.rule_of_40 !== undefined ? `${Number(kpis.rule_of_40).toFixed(1)} (${kpis.rule_of_40_basis})` : "N/A"],
      ["ALTMAN Z''-SCORE", kpis.altman_z_double_prime !== null && kpis.altman_z_double_prime !== undefined ? `${Number(kpis.altman_z_double_prime).toFixed(2)} · ${String(kpis.altman_zone || "").replace("_", " ")}` : "N/A"],
      ["SBC % REVENUE", formatPct(kpis.sbc_pct_revenue)],
      ["SHARE DILUTION YOY", formatPct(kpis.yoy_share_dilution_pct, true)],
      ["CURRENT RATIO", kpis.current_ratio !== null && kpis.current_ratio !== undefined ? `${Number(kpis.current_ratio).toFixed(2)}x` : "N/A"],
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

    // SVG Chart
    els.chartStage.innerHTML = p.svg_chart || "";
    els.chartBadge.textContent = audit.verified_in_sandbox ? "PYTHON SANDBOX SVG" : "DETERMINISTIC PYTHON SVG";
    els.fxBadge.textContent =
      cur !== "USD" && fx.rate
        ? `ECB FX 1 USD = ${Number(fx.rate).toFixed(4)} ${cur} (${fx.date || ""})`
        : "NATIVE SEC EDGAR USD";

    // Red-Flag Checklist
    els.flagsCount.textContent = `${flags.length} CHECK${flags.length === 1 ? "" : "S"}`;
    els.flagsList.innerHTML = flags
      .map((fl) => {
        const sev = String(fl.severity || "info").toLowerCase();
        const src = fl.source === "python_xbrl" ? "Python XBRL" : "Filing Review";
        return `
          <li class="flag-item sev-${escapeHtml(sev)}">
            <div class="flag-top mono">
              <span class="flag-sev">${escapeHtml(sev.toUpperCase())} · ${escapeHtml(fl.category || "Forensics")}</span>
              <span class="muted-tag">${escapeHtml(src)}</span>
            </div>
            <div class="flag-title">${escapeHtml(fl.title || "")}</div>
            <div class="flag-evidence">${escapeHtml(fl.evidence || "")}</div>
            <div class="flag-ref mono">${escapeHtml(fl.metric_ref || "")}</div>
          </li>
        `;
      })
      .join("");

    // Multi-Period XBRL Table
    els.xbrlTableUnit.textContent = cur;
    els.restatementBadge.textContent = restatements.length
      ? `${restatements.length} XBRL REVISION(S) FLAGGED`
      : `${periods.length} FY PERIODS VERIFIED`;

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
              <th scope="row">${escapeHtml(row.label)} <span class="muted-tag">${escapeHtml(row.period_end || "")}</span></th>
              <td class="num" data-label="Revenue">${escapeHtml(formatMoney(row.revenue_display, cur))}</td>
              <td class="num${gCls}" data-label="YoY %">${escapeHtml(formatPct(g, true))}</td>
              <td class="num" data-label="Gross %">${escapeHtml(formatPct(row.gross_margin_pct))}</td>
              <td class="num" data-label="Op %">${escapeHtml(formatPct(row.operating_margin_pct))}</td>
              <td class="num" data-label="Net %">${escapeHtml(formatPct(row.net_margin_pct))}</td>
              <td class="num" data-label="FCF">${escapeHtml(formatMoney(row.fcf_display, cur))}</td>
              <td class="num" data-label="FCF Conv">${escapeHtml(formatPct(row.fcf_conversion_pct))}</td>
              <td class="num" data-label="SBC %">${escapeHtml(formatPct(row.sbc_pct_revenue))}</td>
              <td class="num" data-label="Cash">${escapeHtml(formatMoney(row.cash_display, cur))}</td>
            </tr>
          `;
        })
        .join("");
    }

    // Memo
    els.memoModelTag.textContent = memo.model ? `MODEL: ${memo.model}` : "";
    els.execCallout.textContent = memo.executive_summary || analysis.executive_summary || "";
    els.memoBody.innerHTML = renderSafeMarkdown(memo.markdown || "");

    // Risk-Factor Shifts
    els.shiftsList.innerHTML = shifts.length
      ? shifts
          .map((s) => {
            const dir = String(s.direction || "unchanged").toLowerCase();
            const linkHtml = s.index_url
              ? `<a href="${escapeHtml(s.index_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.filing_ref || "EDGAR Index")} ↗</a>`
              : `<span>${escapeHtml(s.filing_ref || "No recent hits")}</span>`;
            return `
              <div class="shift-row">
                <div class="shift-head">
                  <span class="shift-topic">${escapeHtml(s.topic || "")}</span>
                  <span class="shift-dir mono dir-${escapeHtml(dir)}">${escapeHtml(dir)}</span>
                </div>
                <div class="shift-counts mono">
                  <span>12m: <strong>${escapeHtml(s.recent_12m_hits)}</strong> vs prior: <strong>${escapeHtml(s.prior_12m_hits)}</strong></span>
                  ${linkHtml}
                </div>
              </div>
            `;
          })
          .join("")
      : `<div class="muted-tag mono">No risk-factor probes recorded.</div>`;

    // Filings & IR Excerpts
    els.filingsCount.textContent = `${filings.length} FILINGS`;
    els.filingsList.innerHTML = filings.length
      ? filings
          .slice(0, 10)
          .map((f) => {
            const link = f.index_url
              ? `<a class="filing-link mono" href="${escapeHtml(f.index_url)}" target="_blank" rel="noopener noreferrer">EDGAR ↗</a>`
              : `<span class="muted-tag mono">${escapeHtml(f.accession_number || "")}</span>`;
            return `
              <li class="filing-row">
                <div>
                  <span class="filing-form-tag mono">${escapeHtml(f.form || "")}</span>
                  <span class="mono">${escapeHtml(f.filing_date || "")}</span>
                </div>
                ${link}
              </li>
            `;
          })
          .join("")
      : `<li class="filing-row"><span class="muted-tag">No matching filings indexed.</span></li>`;

    if (irExcerpts.length) {
      els.irSection.hidden = false;
      els.irList.innerHTML = irExcerpts
        .map(
          (ir) => `
          <li class="ir-card">
            <a href="${escapeHtml(ir.url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(ir.title || ir.url || "IR Source")} ↗</a>
            <p>${escapeHtml(String(ir.excerpt || "").slice(0, 220))}…</p>
          </li>
        `
        )
        .join("");
    } else {
      els.irSection.hidden = true;
    }
  }

  // Python Sandbox Audit Drawer
  function openAuditDrawer() {
    if (!state.activeAnalysis) return;
    const p = state.activeAnalysis.payload || {};
    const audit = p.audit_log || {};
    const tags = p.tags_used || {};

    els.auditMetaLine.textContent = `${audit.execution_mode || "verified"} · egress: ${audit.egress_policy || "deny"}`;
    els.auditBadges.innerHTML = [
      ["SANDBOX ID", audit.sandbox_id || "local"],
      ["EGRESS", audit.egress_policy || "deny"],
      ["DURATION", audit.duration_ms ? `${audit.duration_ms} ms` : "—"],
      ["CLEANUP", audit.sandbox_deleted ? "DELETED" : "PENDING"],
    ]
      .map(([k, v]) => `<div class="audit-pill"><span>${escapeHtml(k)}</span>${escapeHtml(v)}</div>`)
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
    const theme = document.documentElement.dataset.theme === "light" ? "light" : "dark";

    els.renderActions.hidden = true;
    els.renderMetaLine.textContent = "Calling B3IQ Render (/v1/render/screenshots)…";
    els.renderStage.innerHTML = `<div class="mono muted-tag">Rendering 2x tear-sheet card…</div>`;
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
        els.renderMetaLine.textContent = "Demo HTML preview (live deploys capture 2x PNG via B3IQ Render)";
        const iframe = document.createElement("iframe");
        iframe.className = "render-iframe";
        iframe.setAttribute("sandbox", "");
        iframe.srcdoc = card.html_preview;
        els.renderStage.innerHTML = "";
        els.renderStage.appendChild(iframe);
      } else {
        els.renderStage.innerHTML = `<div class="mono muted-tag">Render succeeded without a signed artifact URL.</div>`;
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

  // Mobile sidebar controls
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
    els.toggleTraceLog.textContent = els.traceEvents.hidden ? "Show Log" : "Hide Log";
  });

  els.historyFilter.addEventListener("input", renderHistory);

  // Quick ticker chips
  for (const chip of document.querySelectorAll(".chip[data-ticker]")) {
    chip.addEventListener("click", () => {
      els.tickerInput.value = chip.dataset.ticker || "";
      startAnalysis();
    });
  }

  // Debounced EDGAR company autocomplete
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

  // History list clicks & delete confirmation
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
        els.copyScriptBtn.textContent = "Copy Script";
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
        els.renderCopyUrl.textContent = "Copy Signed URL";
      }, 1400);
    } catch (_) {
      // ignore
    }
  });

  // Keyboard shortcuts: "/" focuses search, "Esc" closes suggestions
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

  // Boot: auto-load the newest completed tear sheet if SQLite already has saved runs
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
