from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import time
from collections.abc import AsyncIterator
from typing import Any

from app.b3iq_client import B3IQClient, B3IQError
from app.config import Settings
from app.db import AnalysisStore
from app.demo_data import DEMO_FX_RATES, demo_lookup_company
from app.edgar import (
    fetch_filings_and_risk_shifts,
    fetch_fx_rates,
    fetch_xbrl_concepts,
    resolve_company_profile,
)
from app.quant_math import (
    build_sandbox_verification_script,
    format_compact_money,
    parse_sandbox_json_stdout,
    run_forensics_computation,
)


class EventBroker:
    """In-process pub/sub fanout backed by SQLite event replay for SSE streams."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, analysis_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._subscribers.setdefault(analysis_id, set()).add(queue)
        return queue

    def unsubscribe(self, analysis_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(analysis_id)
        if not subs:
            return
        subs.discard(queue)
        if not subs:
            self._subscribers.pop(analysis_id, None)

    def publish(self, analysis_id: str, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(analysis_id, ())):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def close(self, analysis_id: str) -> None:
        for queue in list(self._subscribers.get(analysis_id, ())):
            try:
                queue.put_nowait({"event_type": "_closed"})
            except asyncio.QueueFull:
                pass


def _extract_json_block(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if not cleaned:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else cleaned
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        # Models put real line breaks inside long strings; strict JSON refuses those.
        parsed = json.loads(candidate[start : end + 1], strict=False)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _derive_default_verdict(flags: list[dict[str, Any]]) -> str:
    severities = {str(f.get("severity") or "").lower() for f in flags}
    if "high" in severities:
        return "ELEVATED_RISK"
    if "medium" in severities:
        return "WATCH"
    return "CLEAN"


def _build_metrics_memo(
    profile: dict[str, Any],
    quant: dict[str, Any],
    risk_shifts: list[dict[str, Any]],
    *,
    demo: bool = False,
) -> dict[str, Any]:
    """Use measured values and comparable search windows only."""
    kpis = quant["kpis"]
    cur = quant["currency"]
    ticker = profile["ticker"]
    name = profile["name"]
    rev = format_compact_money(kpis.get("revenue_display"), cur)
    yoy = kpis.get("yoy_revenue_growth_pct")
    op_m = kpis.get("operating_margin_pct")
    net_m = kpis.get("net_margin_pct")
    fcf_c = kpis.get("fcf_conversion_pct")
    r40 = kpis.get("rule_of_40")
    altman = kpis.get("altman_z_double_prime")
    verdict = _derive_default_verdict(quant["programmatic_flags"])
    yoy_str = f"{yoy:+.1f}%" if yoy is not None else "N/A"
    op_str = f"{op_m:.2f}%" if op_m is not None else "N/A"
    net_str = f"{net_m:.2f}%" if net_m is not None else "N/A"
    fcf_str = f"{fcf_c:.1f}%" if fcf_c is not None else "N/A"
    r40_str = f"{r40:.1f}" if r40 is not None else "N/A"
    zone = str(kpis.get("altman_zone") or "n/a").replace("_", " ")
    z_str = f"{altman:.2f} ({zone})" if altman is not None else "N/A"
    incomplete = [row for row in risk_shifts if row["direction"] == "unknown"]
    comparable = [row for row in risk_shifts if row["direction"] != "unknown"]
    coverage = ""
    if incomplete:
        coverage = f"Partial EDGAR coverage. {len(comparable)} of {len(risk_shifts)} topics comparable. "
        if verdict == "CLEAN":
            verdict = "INCOMPLETE"
    notes = [
        f"- {row['topic']} — {row['recent_12m_hits']} recent matches vs {row['prior_12m_hits']} prior."
        for row in comparable
    ]
    notes.extend(f"- {row['topic']} — comparison unavailable." for row in incomplete)
    shift_note = "\n".join(notes) or "No full-text comparisons available."
    summary = (
        f"{coverage}{name} ({ticker}, CIK {profile['cik']}) generated {rev} ({kpis['period_basis']}) with "
        f"{yoy_str} YoY revenue growth, {op_str} operating margin, and {net_str} net margin. "
        f"Free cash flow conversion stands at {fcf_str} with Rule-of-40 at {r40_str}."
    )
    memo_md = (
        f"### Executive Overview\n"
        f"{summary}\n\n"
        f"### Profitability & Cash Conversion\n"
        f"- **Revenue ({kpis['period_basis']}):** {rev} ({yoy_str} YoY)\n"
        f"- **Operating Margin:** {op_str} | **Net Margin:** {net_str}\n"
        f"- **FCF Conversion:** {fcf_str} | **Rule-of-40 ({kpis['rule_of_40_basis']}):** {r40_str}\n"
        f"- **Altman Z''-Score:** {z_str}\n\n"
        f"### Footnote & Risk-Factor Monitoring\n"
        f"{shift_note}\n"
    )
    return {
        "verdict": verdict,
        "executive_summary": summary,
        "memo_markdown": memo_md,
        "additional_flags": [],
        "model": "demo-offline" if demo else "metrics-only",
        "usage": {},
    }


def _build_synthesis_messages(
    profile: dict[str, Any],
    quant: dict[str, Any],
    filings: list[dict[str, Any]],
    risk_shifts: list[dict[str, Any]],
    ir_excerpts: list[dict[str, Any]],
) -> list[dict[str, str]]:
    kpis = quant["kpis"]
    periods_compact = [
        {
            "label": p["label"],
            "period_end": p["period_end"],
            "accession": p.get("accession_number"),
            "revenue": format_compact_money(p.get("revenue_display"), quant["currency"]),
            "yoy_growth_pct": p.get("yoy_revenue_growth_pct"),
            "gross_margin_pct": p.get("gross_margin_pct"),
            "operating_margin_pct": p.get("operating_margin_pct"),
            "net_margin_pct": p.get("net_margin_pct"),
            "fcf": format_compact_money(p.get("fcf_display"), quant["currency"]),
            "fcf_conversion_pct": p.get("fcf_conversion_pct"),
            "sbc_pct_revenue": p.get("sbc_pct_revenue"),
            "cash": format_compact_money(p.get("cash_display"), quant["currency"]),
        }
        for p in quant["periods"][-5:]
    ]
    evidence_bundle = {
        "company": {
            "name": profile["name"],
            "ticker": profile["ticker"],
            "cik": profile["cik"],
            "sic": f"{profile.get('sic') or ''} {profile.get('sic_description') or ''}".strip(),
            "category": profile.get("category"),
            "fiscal_year_end": profile.get("fiscal_year_end"),
        },
        "currency": quant["currency"],
        "fx_rate": quant["fx_rate"],
        "fx_date": quant.get("fx_date"),
        "verified_kpis": kpis,
        "verified_periods": periods_compact,
        "xbrl_tags_used": quant.get("tags_used", {}),
        "programmatic_flags": quant.get("programmatic_flags", []),
        "restatements": quant.get("restatements", []),
        "risk_factor_shifts": risk_shifts,
        "recent_filings": filings[:8],
        "ir_coverage_excerpts": [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "excerpt": str(item.get("excerpt") or "")[:900],
            }
            for item in ir_excerpts[:2]
        ],
    }

    system_prompt = (
        "You are a senior institutional equity-research and SEC accounting forensics analyst. "
        "Every number you cite MUST come verbatim from the Python-verified JSON bundle below. "
        "EDGAR totals count matching search results. More matches do not establish higher risk. "
        "Zero matches apply only to the exact query and date range. Never claim a new or absent risk from counts alone. "
        "Never invent, estimate, or recompute arithmetic that is not present in the bundle. "
        "Cite exact XBRL tags, fiscal periods, form types (10-K/10-Q/8-K), and accession numbers where available. "
        "Return STRICT JSON with keys:\n"
        '  "verdict": one of "CLEAN", "WATCH", or "ELEVATED_RISK"\n'
        '  "executive_summary": 2-3 crisp institutional sentences (no fluff)\n'
        '  "memo_markdown": structured Markdown memo with sections: '
        '"### Executive Thesis", "### Revenue & Margin Forensics", "### Cash Flow & Earnings Quality", '
        '"### Balance Sheet, SBC & Dilution", "### Footnote & Risk-Factor Shifts", and "### Diligence Questions"\n'
        '  "additional_flags": array of 0-4 objects { "severity": "high"|"medium"|"low"|"info", '
        '"category": string, "title": string, "evidence": string, "metric_ref": string } '
        "covering qualitative filing or risk-shift items not already listed in programmatic_flags."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(evidence_bundle, indent=2)},
    ]


class ForensicsPipeline:
    """Coordinates live SEC EDGAR + ECB FX + Vision + code-interpreter sandbox + Infer memo."""

    def __init__(
        self,
        settings: Settings,
        store: AnalysisStore,
        client: B3IQClient,
        *,
        max_concurrent_analyses: int = 2,
    ) -> None:
        self.settings = settings
        self.store = store
        self.client = client
        self.broker = EventBroker()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._analysis_semaphore = asyncio.Semaphore(max(1, int(max_concurrent_analyses)))

    def _emit(
        self,
        analysis_id: str,
        *,
        event_type: str,
        stage: str,
        message: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        try:
            event = self.store.append_event(
                analysis_id,
                event_type=event_type,
                stage=stage,
                message=message,
                data=data,
            )
        except sqlite3.IntegrityError:
            # Analysis row was deleted mid-run; skip event persistence cleanly.
            return None
        self.broker.publish(analysis_id, event)
        return event

    def start_analysis(
        self,
        *,
        analysis_id: str,
        query: str,
        forms: list[str],
        currency: str,
        run_python_forensics: bool,
        sample: bool = False,
    ) -> asyncio.Task[None]:
        task = asyncio.create_task(
            self._run_analysis(
                sample=sample,
                analysis_id=analysis_id,
                query=query,
                forms=forms,
                currency=currency,
                run_python_forensics=run_python_forensics,
            ),
            name=f"sec-forensics-{analysis_id}",
        )
        self._tasks[analysis_id] = task

        def _cleanup_task(done_task: asyncio.Task[None]) -> None:
            if self._tasks.get(analysis_id) is done_task:
                self._tasks.pop(analysis_id, None)

        task.add_done_callback(_cleanup_task)
        return task

    async def cancel_analysis(self, analysis_id: str) -> bool:
        task = self._tasks.pop(analysis_id, None)
        cancelled = False
        if task is not None and not task.done():
            task.cancel()
            cancelled = True
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        self.broker.close(analysis_id)
        return cancelled

    async def cancel_all(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    async def stream_events(self, analysis_id: str) -> AsyncIterator[str]:
        """Yield SSE frames, replaying persisted events first then streaming live until terminal state."""
        queue = self.broker.subscribe(analysis_id)
        last_seq = 0
        try:
            existing = self.store.list_events(analysis_id, after_seq=0)
            for ev in existing:
                last_seq = max(last_seq, int(ev["seq"]))
                yield self._format_sse(ev)
                if ev["event_type"] in {"completed", "failed"}:
                    return

            current = self.store.get_analysis(analysis_id)
            if current is None or current["status"] in {"completed", "failed"}:
                return

            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    # Heartbeat keeps SSE connections open across reverse proxies
                    yield ": keepalive\n\n"
                    current = self.store.get_analysis(analysis_id)
                    if current is None:
                        return
                    if current["status"] in {"completed", "failed"}:
                        # Flush any final events that raced before exiting
                        for missed in self.store.list_events(analysis_id, after_seq=last_seq):
                            last_seq = max(last_seq, int(missed["seq"]))
                            yield self._format_sse(missed)
                        return
                    continue

                if ev.get("event_type") == "_closed":
                    return

                seq = int(ev.get("seq") or 0)
                if seq <= last_seq:
                    continue
                last_seq = seq
                yield self._format_sse(ev)
                if ev.get("event_type") in {"completed", "failed"}:
                    return
        finally:
            self.broker.unsubscribe(analysis_id, queue)

    @staticmethod
    def _format_sse(event: dict[str, Any]) -> str:
        ev_name = str(event.get("event_type") or "progress")
        return f"id: {event['seq']}\nevent: {ev_name}\ndata: {json.dumps(event)}\n\n"

    async def _run_sandbox_verification(
        self,
        analysis_id: str,
        raw_input: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute deterministic Python financial math inside an isolated B3IQ code-interpreter sandbox."""
        script_source = build_sandbox_verification_script()
        sandbox_id: str | None = None
        sandbox_deleted = False
        audit_log: dict[str, Any] | None = None
        started = time.perf_counter()

        self._emit(
            analysis_id,
            event_type="stage",
            stage="python_sandbox",
            message="Spawning isolated code-interpreter sandbox (egress: deny) for exact XBRL arithmetic…",
            data={"template": "code-interpreter", "egress": "deny"},
        )

        try:
            sbx = await self.client.create_quant_sandbox(
                metadata={"analysis_id": analysis_id, "ticker": str(raw_input.get("ticker") or "")},
            )
            sandbox_id = str(sbx.get("id") or sbx.get("sandbox_id") or "")
            if not sandbox_id:
                raise B3IQError(
                    status=502,
                    code="sandbox_id_missing",
                    detail="B3IQ /v1/sandboxes response did not include a sandbox id.",
                    endpoint="/v1/sandboxes",
                )

            self._emit(
                analysis_id,
                event_type="progress",
                stage="python_sandbox",
                message=f"Sandbox {sandbox_id} online; staging XBRL facts and running Python verification script…",
                data={"sandbox_id": sandbox_id},
            )

            await self.client.write_sandbox_file(
                sandbox_id,
                "/tmp/xbrl_input.json",
                json.dumps(raw_input),
            )
            run_res = await self.client.run_sandbox_code(
                sandbox_id,
                script_source,
                language="python",
                timeout_ms=30_000,
            )

            if run_res.error:
                raise B3IQError(
                    status=500,
                    code="sandbox_execution_error",
                    detail=f"Python sandbox raised an error: {run_res.error}",
                    endpoint=f"/v1/sandboxes/{sandbox_id}/run_code",
                )

            parsed = parse_sandbox_json_stdout(run_res.stdout)
            if parsed is None:
                raise B3IQError(
                    status=502,
                    code="sandbox_parse_error",
                    detail=f"Sandbox stdout did not contain forensics JSON markers. stderr={run_res.stderr[:240]}",
                    endpoint=f"/v1/sandboxes/{sandbox_id}/run_code",
                )

            # Strip raw JSON payload from display stdout so the Audit Log drawer stays crisp and readable
            display_stdout = run_res.stdout.split("<<<FORENSICS_JSON_START>>>", 1)[0].strip()
            audit_log = {
                "execution_mode": "b3iq_code_interpreter",
                "verification_mode": "b3iq_code_interpreter",
                "verified_in_sandbox": True,
                "sandbox_id": sandbox_id,
                "egress_policy": "deny",
                "duration_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "run_code_ms": run_res.duration_ms,
                "stdout": display_stdout,
                "stderr": run_res.stderr.strip(),
                "script_source": script_source,
                "sandbox_deleted": False,
            }
            return parsed, audit_log
        except B3IQError as exc:
            is_concurrency_limited = not sandbox_id and (
                exc.status == 429
                or exc.code in {
                    "concurrency_limited",
                    "sandbox_concurrency_limited",
                    "rate_limited",
                    "too_many_requests",
                }
            )
            if not is_concurrency_limited:
                raise

            self._emit(
                analysis_id,
                event_type="progress",
                stage="python_sandbox",
                message=(
                    f"B3IQ sandbox concurrency limit reached ({exc.code}); "
                    "falling back to local deterministic Python verification for exact XBRL math."
                ),
                data={
                    "execution_mode": "local_fallback",
                    "verification_mode": "sandbox_concurrency_limited",
                    "fallback_reason": "sandbox_concurrency_limited",
                    "upstream_error": exc.to_dict(),
                },
            )
            t_local = time.perf_counter()
            parsed = run_forensics_computation(raw_input)
            audit_log = {
                "execution_mode": "local_fallback",
                "verification_mode": "sandbox_concurrency_limited",
                "fallback_reason": "sandbox_concurrency_limited",
                "verified_in_sandbox": False,
                "sandbox_id": None,
                "egress_policy": "in_process_fallback",
                "duration_ms": round((time.perf_counter() - t_local) * 1000.0, 2),
                "stdout": (
                    f"[local_fallback / sandbox_concurrency_limited] Verified "
                    f"{raw_input.get('ticker', '')} across {len(parsed.get('periods') or [])} "
                    "annual periods using deterministic XBRL math."
                ),
                "stderr": f"B3IQ sandbox concurrency limit reached ({exc.code}, HTTP {exc.status}): {exc.detail}",
                "script_source": script_source,
                "sandbox_deleted": True,
            }
            return parsed, audit_log
        finally:
            if sandbox_id:
                try:
                    await self.client.delete_sandbox(sandbox_id)
                    sandbox_deleted = True
                except (B3IQError, asyncio.CancelledError):
                    sandbox_deleted = False
                if audit_log is not None:
                    audit_log["sandbox_deleted"] = sandbox_deleted
                self._emit(
                    analysis_id,
                    event_type="progress",
                    stage="python_sandbox",
                    message=(
                        f"Isolated sandbox {sandbox_id} destroyed cleanly."
                        if sandbox_deleted
                        else f"Warning: cleanup delete for sandbox {sandbox_id} did not confirm 2xx."
                    ),
                    data={"sandbox_id": sandbox_id, "sandbox_deleted": sandbox_deleted},
                )

    async def _fetch_ir_coverage(
        self,
        analysis_id: str,
        company_name: str,
        ticker: str,
    ) -> list[dict[str, Any]]:
        """Pull latest earnings / IR coverage through B3IQ Browsers (non-fatal if unavailable)."""
        excerpts: list[dict[str, Any]] = []
        search_query = f'"{company_name}" {ticker} earnings release 10-K 10-Q investor relations'
        try:
            search_res = await self.client.vision_search(search_query, limit=4, freshness="year")
            results = (
                search_res.get("results")
                or search_res.get("data")
                or search_res.get("items")
                or []
            )
            urls: list[tuple[str, str]] = []
            for item in results:
                if not isinstance(item, dict):
                    continue
                url = str(item.get("url") or "").strip()
                title = str(item.get("title") or url).strip()
                if url.startswith("http"):
                    urls.append((title, url))
                if len(urls) >= 2:
                    break

            for title, url in urls:
                try:
                    scraped = await self.client.vision_scrape(url, only_main_content=True)
                    md = (
                        scraped.get("markdown")
                        or (scraped.get("data") or {}).get("markdown")
                        or scraped.get("content")
                        or ""
                    )
                    snippet = " ".join(str(md).split())[:1400]
                    if snippet:
                        excerpts.append({"title": title, "url": url, "excerpt": snippet})
                except B3IQError:
                    continue
        except B3IQError as exc:
            self._emit(
                analysis_id,
                event_type="progress",
                stage="filings_ir",
                message=f"B3IQ Browsers IR scan skipped ({exc.code}); continuing with primary SEC EDGAR filings.",
                data={"vision_warning": exc.to_dict()},
            )
        return excerpts

    async def _run_analysis(
        self,
        *,
        analysis_id: str,
        query: str,
        forms: list[str],
        currency: str,
        run_python_forensics: bool,
        sample: bool = False,
    ) -> None:
        try:
            if self._analysis_semaphore.locked():
                self._emit(
                    analysis_id,
                    event_type="progress",
                    stage="resolve",
                    message="Queued behind active forensics runs (max 2 concurrent analyses)…",
                    data={"queued": True},
                )

            async with self._analysis_semaphore:
                await self._run_analysis_locked(
                    sample=sample,
                    analysis_id=analysis_id,
                    query=query,
                    forms=forms,
                    currency=currency,
                    run_python_forensics=run_python_forensics,
                )
        except asyncio.CancelledError:
            try:
                self.store.update_status(
                    analysis_id,
                    status="failed",
                    error={"code": "cancelled", "detail": "Analysis cancelled.", "status": 499},
                )
            except sqlite3.Error:
                pass
            raise
        except B3IQError as exc:
            err = exc.to_dict()
            self.store.update_status(analysis_id, status="failed", error=err)
            self._emit(
                analysis_id,
                event_type="failed",
                stage="error",
                message=f"B3IQ upstream error ({exc.code}): {exc.detail}",
                data={"error": err},
            )
        except Exception as exc:
            err = {
                "status": 500,
                "code": "internal_error",
                "detail": f"{type(exc).__name__}: {exc}",
                "endpoint": "pipeline",
            }
            self.store.update_status(analysis_id, status="failed", error=err)
            self._emit(
                analysis_id,
                event_type="failed",
                stage="error",
                message=f"Forensics pipeline failed: {err['detail']}",
                data={"error": err},
            )

    async def _run_analysis_locked(
        self,
        *,
        analysis_id: str,
        query: str,
        forms: list[str],
        currency: str,
        run_python_forensics: bool,
        sample: bool = False,
    ) -> None:
        started_total = time.perf_counter()
        self.store.update_status(analysis_id, status="running")
        self._emit(
            analysis_id,
            event_type="stage",
            stage="resolve",
            message=f"Resolving SEC EDGAR filer for '{query}'…",
            data={"query": query, "forms": forms, "currency": currency},
        )

        sample = sample or self.settings.demo_mode
        if sample:
            await asyncio.sleep(0.05)
            demo = demo_lookup_company(query)
            if demo is None:
                raise ValueError("No sample available for this company.")
            profile = {k: v for k, v in demo.items() if k not in {"concepts", "filings", "risk_shifts"}}
            self.store.update_status(
                analysis_id,
                status="running",
                cik=profile["cik"],
                ticker=profile["ticker"],
                company_name=profile["name"],
            )
            self._emit(
                analysis_id,
                event_type="progress",
                stage="resolve",
                message=f"[DEMO MODE] Resolved {profile['name']} ({profile['ticker']}, CIK {profile['cik']}).",
                data={"cik": profile["cik"], "ticker": profile["ticker"], "name": profile["name"], "demo_mode": True},
            )
            fx_rate = DEMO_FX_RATES.get(currency.upper(), 1.0)
            fx_info = {
                "base": "USD",
                "target": currency.upper(),
                "rate": fx_rate,
                "date": "2026-10-23",
                "rates": DEMO_FX_RATES,
                "source": "demo_offline",
            }
            raw_input = {
                "ticker": profile["ticker"],
                "currency": currency.upper(),
                "fx_rate": fx_rate,
                "fx_date": fx_info["date"],
                "concepts": demo["concepts"],
            }
            quant = run_forensics_computation(raw_input)
            audit_log = {
                "execution_mode": "demo_local",
                "verification_mode": "demo_local",
                "verified_in_sandbox": False,
                "sandbox_id": None,
                "egress_policy": "offline_demo",
                "duration_ms": 12.0,
                "stdout": f"[DEMO MODE] Deterministic Python computation for {profile['ticker']} ({len(quant['periods'])} FY periods).",
                "stderr": "",
                "script_source": build_sandbox_verification_script(),
                "sandbox_deleted": True,
            }
            memo = _build_metrics_memo(profile, quant, demo["risk_shifts"], demo=True)
            filings = demo["filings"]
            risk_shifts = demo["risk_shifts"]
            ir_excerpts: list[dict[str, Any]] = []
            concept_log: list[dict[str, Any]] = [
                {"metric": m, "tag": f"{c['taxonomy']}:{c['tag']}", "fact_count": len(c["facts"]), "status": "demo"}
                for m, c in demo["concepts"].items()
            ]
        else:
            # 1. Resolve company profile via io.b3os/sec-edgar
            profile = await resolve_company_profile(self.client, query)
            self.store.update_status(
                analysis_id,
                status="running",
                cik=profile["cik"],
                ticker=profile["ticker"],
                company_name=profile["name"],
            )
            self._emit(
                analysis_id,
                event_type="progress",
                stage="resolve",
                message=(
                    f"Resolved {profile['name']} ({profile['ticker']}) · CIK {profile['cik']} "
                    f"· SIC {profile.get('sic') or 'N/A'} ({profile.get('sic_description') or 'Operating company'})."
                ),
                data={
                    "cik": profile["cik"],
                    "ticker": profile["ticker"],
                    "name": profile["name"],
                    "duration_ms": profile.get("duration_ms"),
                },
            )

            # 2. Fetch XBRL financial concepts + ECB FX normalization in parallel
            self._emit(
                analysis_id,
                event_type="stage",
                stage="xbrl_fx",
                message=(
                    f"Pulling XBRL us-gaap/dei financial series for CIK {profile['cik']}"
                    + (f" and ECB USD→{currency} FX rate…" if currency != "USD" else "…")
                ),
                data={"cik": profile["cik"], "currency": currency},
            )
            (concepts, concept_log), fx_info = await asyncio.gather(
                fetch_xbrl_concepts(self.client, profile["cik"]),
                fetch_fx_rates(self.client, currency),
            )

            if not concepts:
                raise B3IQError(
                    status=404,
                    code="xbrl_concepts_empty",
                    detail=(
                        f"SEC EDGAR returned no structured XBRL financial concepts for "
                        f"{profile['name']} (CIK {profile['cik']})."
                    ),
                    endpoint="/v1/actions/call",
                )

            self._emit(
                analysis_id,
                event_type="progress",
                stage="xbrl_fx",
                message=(
                    f"Extracted {len(concepts)} XBRL concept series"
                    + (
                        f"; ECB FX rate 1 USD = {fx_info['rate']:.4f} {currency} ({fx_info['date']})."
                        if currency != "USD"
                        else " in native USD."
                    )
                ),
                data={"concepts_loaded": sorted(concepts.keys()), "fx": fx_info},
            )

            # 3. Filings timeline, footnote/risk-factor shift probes, and B3IQ Browsers IR excerpts
            self._emit(
                analysis_id,
                event_type="stage",
                stage="filings_ir",
                message=f"Scanning {', '.join(forms)} filings for risk-factor shifts and recent IR releases…",
                data={"forms": forms},
            )
            (filings, risk_shifts), ir_excerpts = await asyncio.gather(
                fetch_filings_and_risk_shifts(
                    self.client,
                    profile["cik"],
                    forms,
                    profile.get("recent_filings") or [],
                ),
                self._fetch_ir_coverage(analysis_id, profile["name"], profile["ticker"]),
            )
            compared = sum(row["direction"] != "unknown" for row in risk_shifts)
            self._emit(
                analysis_id,
                event_type="progress",
                stage="filings_ir",
                message=(
                    f"Indexed {len(filings)} SEC filings, {compared} of {len(risk_shifts)} comparable topics, "
                    f"and {len(ir_excerpts)} Browsers IR excerpt(s)."
                ),
                data={
                    "filings_count": len(filings), "ir_count": len(ir_excerpts),
                    "comparable_topics": compared, "unavailable_topics": len(risk_shifts) - compared,
                },
            )

            # 4. Exact Python financial forensics & SVG chart (isolated code-interpreter sandbox by default)
            raw_input = {
                "ticker": profile["ticker"],
                "currency": currency.upper(),
                "fx_rate": fx_info["rate"],
                "fx_date": fx_info["date"],
                "concepts": concepts,
            }
            if run_python_forensics:
                quant, audit_log = await self._run_sandbox_verification(analysis_id, raw_input)
            else:
                self._emit(
                    analysis_id,
                    event_type="stage",
                    stage="python_sandbox",
                    message="Computing verified XBRL metrics and SVG chart in local deterministic Python mode…",
                    data={"execution_mode": "local_deterministic", "verification_mode": "local_deterministic"},
                )
                t0 = time.perf_counter()
                quant = run_forensics_computation(raw_input)
                audit_log = {
                    "execution_mode": "local_deterministic",
                    "verification_mode": "local_deterministic",
                    "verified_in_sandbox": False,
                    "sandbox_id": None,
                    "egress_policy": "in_process",
                    "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "stdout": (
                        f"[local deterministic] Verified {profile['ticker']} across "
                        f"{len(quant['periods'])} annual periods."
                    ),
                    "stderr": "",
                    "script_source": build_sandbox_verification_script(),
                    "sandbox_deleted": True,
                }

            kpis = quant["kpis"]
            self._emit(
                analysis_id,
                event_type="progress",
                stage="python_sandbox",
                message=(
                    f"Verified {len(quant['periods'])} fiscal years · Revenue "
                    f"{format_compact_money(kpis.get('revenue_display'), currency)} · "
                    f"Op Margin {kpis.get('operating_margin_pct')}% · "
                    f"{len(quant['programmatic_flags'])} quantitative check(s)."
                ),
                data={
                    "kpis": kpis,
                    "verified_in_sandbox": audit_log["verified_in_sandbox"],
                    "execution_mode": audit_log["execution_mode"],
                    "verification_mode": audit_log.get("verification_mode"),
                },
            )

            # Keep incomplete full-text evidence out of generated claims and qualitative flags.
            if compared < len(risk_shifts):
                self._emit(
                    analysis_id,
                    event_type="stage",
                    stage="synthesis",
                    message="Incomplete EDGAR searches. Summarizing measured metrics and comparable topics only.",
                    data={"model": "metrics-only"},
                )
                memo = _build_metrics_memo(profile, quant, risk_shifts)
            else:
                # 5. Institutional Forensics Memo grounded strictly in verified metrics
                self._emit(
                    analysis_id,
                    event_type="stage",
                    stage="synthesis",
                    message=f"Synthesizing institutional forensics memo via {self.settings.b3iq_model}…",
                    data={"model": self.settings.b3iq_model},
                )
                messages = _build_synthesis_messages(profile, quant, filings, risk_shifts, ir_excerpts)
                chat = await self.client.chat_completion(messages, temperature=0.15, max_tokens=2200)
                parsed_memo = _extract_json_block(chat.content)
                if parsed_memo:
                    verdict_raw = str(parsed_memo.get("verdict") or "").upper()
                    verdict = (
                        verdict_raw
                        if verdict_raw in {"CLEAN", "WATCH", "ELEVATED_RISK"}
                        else _derive_default_verdict(quant["programmatic_flags"])
                    )
                    memo = {
                        "verdict": verdict,
                        "executive_summary": str(parsed_memo.get("executive_summary") or "").strip(),
                        "memo_markdown": str(parsed_memo.get("memo_markdown") or chat.content).strip(),
                        "additional_flags": parsed_memo.get("additional_flags")
                        if isinstance(parsed_memo.get("additional_flags"), list)
                        else [],
                        "model": chat.model,
                        "usage": chat.usage,
                        "duration_ms": chat.duration_ms,
                    }
                else:
                    memo = {
                        "verdict": _derive_default_verdict(quant["programmatic_flags"]),
                        "executive_summary": (chat.content.splitlines()[0] if chat.content else "")[:320],
                        "memo_markdown": chat.content,
                        "additional_flags": [],
                        "model": chat.model,
                        "usage": chat.usage,
                        "duration_ms": chat.duration_ms,
                    }

        # Merge programmatic Python flags + LLM filing flags (avoid duplicate titles)
        merged_flags: list[dict[str, Any]] = list(quant.get("programmatic_flags") or [])
        seen_titles = {str(f.get("title") or "").lower() for f in merged_flags}
        for raw_flag in memo.get("additional_flags") or []:
            if not isinstance(raw_flag, dict):
                continue
            title = str(raw_flag.get("title") or "").strip()
            if not title or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())
            sev = str(raw_flag.get("severity") or "low").lower()
            if sev not in {"high", "medium", "low", "info"}:
                sev = "low"
            merged_flags.append(
                {
                    "severity": sev,
                    "category": str(raw_flag.get("category") or "Filing Forensics"),
                    "title": title,
                    "evidence": str(raw_flag.get("evidence") or ""),
                    "metric_ref": str(raw_flag.get("metric_ref") or "SEC Filing"),
                    "source": "llm_filing_review",
                }
            )

        non_info_flags = [f for f in merged_flags if f.get("severity") != "info"]
        total_ms = round((time.perf_counter() - started_total) * 1000.0, 2)

        payload = {
            "company": {
                "cik": profile["cik"],
                "name": profile["name"],
                "ticker": profile["ticker"],
                "tickers": profile.get("tickers") or [profile["ticker"]],
                "exchanges": profile.get("exchanges") or [],
                "sic": profile.get("sic"),
                "sic_description": profile.get("sic_description"),
                "category": profile.get("category"),
                "fiscal_year_end": profile.get("fiscal_year_end"),
                "state_of_incorporation": profile.get("state_of_incorporation"),
                "business_address": profile.get("business_address"),
                "former_names": profile.get("former_names") or [],
            },
            "fx": fx_info,
            "kpis": quant["kpis"],
            "periods": quant["periods"],
            "quarterly_revenue": quant.get("quarterly_revenue") or [],
            "tags_used": quant.get("tags_used") or {},
            "restatements": quant.get("restatements") or [],
            "svg_chart": quant["svg_chart"],
            "red_flags": merged_flags,
            "risk_shifts": risk_shifts,
            "filings": filings,
            "ir_excerpts": ir_excerpts,
            "memo": {
                "verdict": memo["verdict"],
                "executive_summary": memo["executive_summary"],
                "markdown": memo["memo_markdown"],
                "model": memo.get("model"),
                "usage": memo.get("usage") or {},
            },
            "audit_log": audit_log,
            "concept_fetch_log": concept_log,
            "timing": {"total_ms": total_ms},
            "demo_mode": sample,
        }

        self.store.save_completed_analysis(
            analysis_id,
            cik=profile["cik"],
            ticker=profile["ticker"],
            company_name=profile["name"],
            verdict=memo["verdict"],
            executive_summary=memo["executive_summary"],
            kpis=quant["kpis"],
            red_flag_count=len(non_info_flags),
            payload=payload,
        )

        self._emit(
            analysis_id,
            event_type="completed",
            stage="persist",
            message=f"Tear sheet saved for {profile['ticker']} ({memo['verdict']}) in {total_ms / 1000.0:.1f}s.",
            data={
                "analysis_id": analysis_id,
                "ticker": profile["ticker"],
                "verdict": memo["verdict"],
                "total_ms": total_ms,
            },
        )
