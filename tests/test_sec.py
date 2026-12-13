from __future__ import annotations

import asyncio
import contextlib
import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.b3iq_client import B3IQClient, B3IQError
from app.config import Settings
from app.db import AnalysisStore
from app.main import create_app
from app.pipeline import ForensicsPipeline
from app.quant_math import (
    build_financial_svg_chart,
    compute_altman_z_double_prime,
    evaluate_financial_math,
    format_axis_money,
    run_forensics_computation,
)
from app.render_card import build_tear_sheet_card_html

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_company_resolution_pins_the_selected_cik_and_refuses_ambiguous_or_wrong_issuers(tmp_path: Path) -> None:
    from app.edgar import normalize_company_query, resolve_company_profile

    assert normalize_company_query("$nvda") == normalize_company_query("Nasdaq: nvda") == "NVDA"
    assert normalize_company_query("Apple Inc.") == "Apple Inc."
    gw = MockB3IQGateway()

    async def check() -> None:
        client = B3IQClient(_make_settings(tmp_path), transport=httpx.MockTransport(gw.handler))
        try:
            profile = await resolve_company_profile(client, "CIK 0001045810")
            assert profile["ticker"] == "NVDA"
            assert len(gw.calls) == 1
            with pytest.raises(B3IQError) as ambiguous:
                await resolve_company_profile(client, "Corp")
            assert ambiguous.value.code == "company_ambiguous"
            assert len(gw.calls) == 2
            with pytest.raises(B3IQError) as mismatch:
                await resolve_company_profile(client, "Apple Inc.")
            assert mismatch.value.code == "company_mismatch"
        finally:
            await client.close()

    asyncio.run(check())


def _make_settings(
    tmp_path: Path,
    *,
    demo_mode: bool = False,
    b3iq_api_key: str = "",
    retry_base_delay_s: float = 0.0,
) -> Settings:
    return Settings(
        app_name="b3-sec-analyst",
        app_version="1.0.0",
        b3iq_api_url="http://b3iq.test",
        b3iq_api_key=b3iq_api_key,
        b3iq_model="b3os/default",
        data_dir=tmp_path / "data",
        demo_mode=demo_mode,
        sandbox_id="sbx_head_01",
        request_timeout_s=15.0,
        sandbox_timeout_s=120,
        retry_base_delay_s=retry_base_delay_s,
    )


class MockB3IQGateway:
    """In-memory mock of B3IQ gateway endpoints (Actions, Vision, Sandboxes, Infer, Render)."""

    def __init__(
        self,
        *,
        fail_run_code: bool = False,
        fail_vision: bool = False,
        use_invoke_fallback: bool = False,
        sandbox_429_count: int = 0,
        render_use_url_expires_at: bool = False,
    ) -> None:
        self.fail_run_code = fail_run_code
        self.fail_vision = fail_vision
        self.use_invoke_fallback = use_invoke_fallback
        self.sandbox_429_count = sandbox_429_count
        self.render_use_url_expires_at = render_use_url_expires_at
        self.calls: list[dict[str, Any]] = []
        self.created_sandboxes: list[dict[str, Any]] = []
        self.deleted_sandboxes: list[str] = []
        self.sandbox_files: dict[tuple[str, str], bytes] = {}
        self._sbx_counter = 0
        self._sbx_create_attempts = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        body_bytes = request.read()
        body_json: Any = None
        if body_bytes and "application/json" in request.headers.get("content-type", ""):
            try:
                body_json = json.loads(body_bytes.decode("utf-8"))
            except ValueError:
                body_json = None

        self.calls.append(
            {
                "method": method,
                "path": path,
                "query": str(request.url.query),
                "auth": request.headers.get("authorization"),
                "json": body_json,
            }
        )

        # Action Packs
        if method == "POST" and path == "/v1/actions/call":
            if self.use_invoke_fallback:
                return httpx.Response(404, json={"detail": "Route not found"})
            return self._handle_action(body_json or {})

        if method == "POST" and path == "/v1/actions/invoke":
            return self._handle_action(body_json or {})

        # Vision / Browsers
        if method == "POST" and path == "/v1/vision/search":
            if self.fail_vision:
                return httpx.Response(503, json={"error": {"code": "vision_unavailable", "message": "Pool busy"}})
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "NVIDIA Announces Financial Results for Q4 and FY2025",
                            "url": "https://investor.nvidia.com/news/fy2025-results",
                        }
                    ]
                },
            )

        if method == "POST" and path == "/v1/vision/scrape":
            return httpx.Response(
                200,
                json={
                    "markdown": "NVIDIA reported FY2025 revenue of $130.5B, up 114% YoY, led by Blackwell and Hopper data center demand."
                },
            )

        # Sandboxes
        if method == "POST" and path == "/v1/sandboxes":
            self._sbx_create_attempts += 1
            if self._sbx_create_attempts <= self.sandbox_429_count:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "0"},
                    json={
                        "error": {
                            "code": "concurrency_limited",
                            "message": "Maximum concurrent sandboxes reached for this tenant",
                        }
                    },
                )
            self._sbx_counter += 1
            sbx_id = f"sbx_quant_{self._sbx_counter}"
            self.created_sandboxes.append({"id": sbx_id, "payload": body_json})
            return httpx.Response(201, json={"id": sbx_id, "status": "running"})

        if method == "PUT" and path.startswith("/v1/sandboxes/") and path.endswith("/files"):
            sbx_id = path.split("/")[3]
            file_path = request.url.params.get("path", "")
            self.sandbox_files[(sbx_id, file_path)] = body_bytes
            return httpx.Response(200, json={"ok": True, "path": file_path})

        if method == "POST" and path.startswith("/v1/sandboxes/") and path.endswith("/run_code"):
            sbx_id = path.split("/")[3]
            if self.fail_run_code:
                return httpx.Response(
                    500,
                    json={"error": {"code": "sandbox_crash", "message": "Simulated kernel crash in run_code"}},
                )
            code = str((body_json or {}).get("code") or "")
            raw_xbrl = self.sandbox_files.get((sbx_id, "/tmp/xbrl_input.json"), b"{}")
            # Actually execute the generated sandbox verification script in a temp-file-backed namespace!
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            # Patch /tmp/xbrl_input.json open call cleanly using a real temp file inside the sandbox mock
            import tempfile

            with tempfile.NamedTemporaryFile(mode="wb", suffix=".json", delete=False) as tf:
                tf.write(raw_xbrl)
                temp_path = tf.name
            try:
                patched_code = code.replace('"/tmp/xbrl_input.json"', json.dumps(temp_path))
                ns: dict[str, Any] = {"__name__": "__main__"}
                with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                    exec(compile(patched_code, "<sandbox_script>", "exec"), ns)
            finally:
                Path(temp_path).unlink(missing_ok=True)
            return httpx.Response(
                200,
                json={
                    "stdout": stdout_buf.getvalue(),
                    "stderr": stderr_buf.getvalue(),
                    "results": [],
                    "error": None,
                },
            )

        if method == "DELETE" and path.startswith("/v1/sandboxes/"):
            sbx_id = path.split("/")[3]
            self.deleted_sandboxes.append(sbx_id)
            return httpx.Response(204)

        # Infer Chat Completions
        if method == "POST" and path == "/v1/infer/chat/completions":
            memo_obj = {
                "verdict": "WATCH",
                "executive_summary": (
                    "NVIDIA CORP (NVDA, CIK 1045810) expanded annual revenue +114.2% YoY with 62.42% operating margin, "
                    "83.5% FCF conversion, and a safe Altman Z''-score of 11.94. Export-control disclosure frequency escalated YoY."
                ),
                "memo_markdown": (
                    "### Executive Thesis\n"
                    "NVIDIA delivered exceptional operating leverage across FY2024-FY2025 per `10-K` accession `0001045810-25-000023`.\n\n"
                    "### Revenue & Margin Forensics\n"
                    "- Revenue rose +114.2% YoY under `us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax`.\n"
                    "- Operating margin expanded to 62.42% (+830 bps YoY).\n\n"
                    "### Footnote & Risk-Factor Shifts\n"
                    "- Supply chain & export control mentions increased from 6 to 11 filings.\n"
                ),
                "additional_flags": [
                    {
                        "severity": "medium",
                        "category": "Geopolitical & Export Controls",
                        "title": "Export control disclosures escalated across trailing 12m filings",
                        "evidence": "EDGAR full-text mentions rose from 6 in prior 12m to 11 in trailing 12m (10-K 2025-02-26).",
                        "metric_ref": "10-K Item 1A Risk Factors",
                    }
                ],
            }
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl_mock_1",
                    "model": (body_json or {}).get("model", "b3os/default"),
                    "choices": [{"message": {"role": "assistant", "content": json.dumps(memo_obj)}}],
                    "usage": {"prompt_tokens": 900, "completion_tokens": 260, "total_tokens": 1160},
                },
            )

        # Render Screenshots
        if method == "POST" and path == "/v1/render/screenshots":
            expiry_field = (
                {"url_expires_at": "2026-12-20T12:34:56Z"}
                if self.render_use_url_expires_at
                else {"expires_at": "2026-12-18T00:00:00Z"}
            )
            return httpx.Response(
                200,
                json={
                    "id": "shot_mock_01",
                    "artifacts": [
                        {
                            "url": "https://cdn.b3iq.test/shots/shot_mock_01.png",
                            "content_type": "image/png",
                            "width": 2400,
                            "height": 1350,
                            "bytes": 184320,
                            **expiry_field,
                        }
                    ],
                    "timing": {"capture_ms": 420, "compose_ms": 85},
                },
            )

        return httpx.Response(404, json={"error": {"code": "not_found", "message": f"Unhandled mock route {method} {path}"}})

    def _handle_action(self, body: dict[str, Any]) -> httpx.Response:
        ref = str(body.get("ref") or "").split("@")[0]
        inp = body.get("input") or {}

        if ref == "io.b3os/sec-edgar/search-companies":
            q = str(inp.get("query") or "").upper()
            if "UNKNOWN_XYZ" in q:
                return httpx.Response(200, json={"ref": ref, "output": {"total": 0, "companies": []}})
            return httpx.Response(
                200,
                json={
                    "ref": f"{ref}@1.0.1",
                    "upstream_status": 200,
                    "output": {
                        "total": 2,
                        "companies": [
                            {"cik": 1045810, "name": "NVIDIA CORP (NVDA)", "tickers": "NVDA"},
                            {"cik": 320193, "name": "Apple Inc. (AAPL)", "tickers": "AAPL"},
                        ],
                    },
                },
            )

        if ref == "io.b3os/sec-edgar/get-company":
            return httpx.Response(
                200,
                json={
                    "ref": f"{ref}@1.0.1",
                    "upstream_status": 200,
                    "output": {
                        "cik": 1045810,
                        "name": "NVIDIA CORP",
                        "tickers": ["NVDA"],
                        "exchanges": ["Nasdaq"],
                        "sic": "3674",
                        "sic_description": "Semiconductors & Related Devices",
                        "entity_type": "operating",
                        "category": "Large accelerated filer",
                        "fiscal_year_end": "0126",
                        "state_of_incorporation": "DE",
                        "business_address": "2788 SAN TOMAS EXPRESSWAY, SANTA CLARA, CA 95051",
                        "former_names": [],
                        "recent_filings": [
                            {
                                "accession_number": "0001045810-25-000023",
                                "form": "10-K",
                                "filing_date": "2025-02-26",
                                "report_date": "2025-01-26",
                                "primary_document": "nvda-20250126.htm",
                                "description": "10-K",
                                "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-25-000023-index.htm",
                            }
                        ],
                    },
                },
            )

        if ref == "io.b3os/sec-edgar/search-filings":
            q = str(inp.get("query") or "")
            if not q:
                return httpx.Response(
                    200,
                    json={
                        "ref": f"{ref}@1.0.1",
                        "output": {
                            "total": 2,
                            "total_is_lower_bound": False,
                            "hits": [
                                {
                                    "accession_number": "0001045810-25-000023",
                                    "form": "10-K",
                                    "file_date": "2025-02-26",
                                    "period_ending": "2025-01-26",
                                    "file_type": "10-K",
                                    "file_description": "Annual 10-K",
                                    "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-25-000023-index.htm",
                                },
                                {
                                    "accession_number": "0001045810-24-000316",
                                    "form": "10-Q",
                                    "file_date": "2024-11-20",
                                    "period_ending": "2024-10-27",
                                    "file_type": "10-Q",
                                    "file_description": "Q3 10-Q",
                                    "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-24-000316-index.htm",
                                },
                            ],
                        },
                    },
                )
            # Differentiate recent vs prior date windows to test shift direction
            start_dt = str(inp.get("start_date") or "")
            is_recent = start_dt >= "2025-01-01"
            total = 11 if ("export controls" in q and is_recent) else (6 if "export controls" in q else 2)
            return httpx.Response(
                200,
                json={
                    "ref": f"{ref}@1.0.1",
                    "output": {
                        "total": total,
                        "total_is_lower_bound": False,
                        "hits": [
                            {
                                "accession_number": "0001045810-25-000023",
                                "form": "10-K",
                                "file_date": "2025-02-26",
                                "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-25-000023-index.htm",
                            }
                        ],
                    },
                },
            )

        if ref == "io.b3os/sec-edgar/get-concept":
            tag = str(inp.get("tag") or "")
            # Simulate ASC-606 Revenue fallback: first tag returns 404, second tag `Revenues` returns facts
            # plus a genuine comparative restatement revision on FY2023 to verify restatement detection!
            concept_map: dict[str, list[dict[str, Any]]] = {
                "Revenues": [
                    # Original FY2023 filing vs later revised comparative figure (+2.0% revision)
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 26445000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24", "accession_number": "0001045810-23-000017"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 26974000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21", "accession_number": "0001045810-24-000029"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 60922000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21", "accession_number": "0001045810-24-000029"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 130497000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26", "accession_number": "0001045810-25-000023"},
                ],
                "GrossProfit": [
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 44301000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 97858000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
                "OperatingIncomeLoss": [
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 4224000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 32972000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 81453000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
                "NetIncomeLoss": [
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 4368000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 29760000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 72880000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
                "NetCashProvidedByUsedInOperatingActivities": [
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 28090000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 64089000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
                "PaymentsToAcquirePropertyPlantAndEquipment": [
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 1069000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 3236000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
                "ShareBasedCompensation": [
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 3549000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 4737000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
                "CashAndCashEquivalentsAtCarryingValue": [
                    {"end": "2024-01-28", "value": 7280000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 8589000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "Assets": [
                    {"end": "2024-01-28", "value": 65728000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 111601000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "Liabilities": [
                    {"end": "2025-01-26", "value": 32274000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "LongTermDebt": [
                    {"end": "2025-01-26", "value": 8463000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "AssetsCurrent": [
                    {"end": "2025-01-26", "value": 60047000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "LiabilitiesCurrent": [
                    {"end": "2025-01-26", "value": 18047000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "RetainedEarningsAccumulatedDeficit": [
                    {"end": "2025-01-26", "value": 68000000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "StockholdersEquity": [
                    {"end": "2025-01-26", "value": 79327000000, "form": "10-K", "filed": "2025-02-26"},
                ],
                "WeightedAverageNumberOfDilutedSharesOutstanding": [
                    {"end": "2024-01-28", "value": 24940000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 24804000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            }
            if tag not in concept_map:
                return httpx.Response(
                    404,
                    json={
                        "error": {
                            "code": "upstream_error",
                            "message": "No such concept",
                            "pack_error": {"code": "not_found"},
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "ref": f"{ref}@1.0.1",
                    "output": {
                        "cik": 1045810,
                        "entity_name": "NVIDIA CORP",
                        "tag": tag,
                        "label": tag,
                        "unit": inp.get("unit", "USD"),
                        "facts": concept_map[tag],
                    },
                },
            )

        if ref == "io.b3os/frankfurter/latest-rates":
            return httpx.Response(
                200,
                json={
                    "ref": f"{ref}@1.0.1",
                    "output": {
                        "base": "USD",
                        "date": "2026-10-23",
                        "amount": 1,
                        "rates": {"EUR": 0.90, "GBP": 0.78, "JPY": 152.0},
                    },
                },
            )

        return httpx.Response(404, json={"error": {"code": "action_not_found", "message": f"Unknown ref {ref}"}})


def _parse_sse_frames(raw_text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        ev_type = None
        data_line = None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_type = line[6:].strip()
            elif line.startswith("data:"):
                data_line = line[5:].strip()
        if data_line:
            payload = json.loads(data_line)
            events.append({"event": ev_type, "payload": payload})
    return events


def test_healthz_and_static_assets(tmp_path: Path) -> None:
    gw = MockB3IQGateway()
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        r = tc.get("/healthz")
        assert r.status_code == 200
        assert r.headers["cache-control"] == "private, no-cache"
        body = r.json()
        assert body["ok"] is True
        assert body["app"] == "b3-sec-analyst"
        assert body["db"] == "ok"

        html = tc.get("/")
        assert html.status_code == 200
        assert html.headers["cache-control"] == "private, no-cache"
        assert './styles.css' in html.text
        assert './app.js' in html.text
        assert 'src="/app.js"' not in html.text

        css = tc.get("/styles.css")
        assert css.status_code == 200
        assert css.headers["cache-control"] == "private, no-cache"
        assert "tabular-nums" in css.text
        assert "align-items: stretch;" in css.text
        assert ".chart-meta-footer" in css.text
        assert ".flags-footer" in css.text

        assert 'id="chart-meta-footer"' in html.text
        assert 'id="flags-toggle-btn"' in html.text

        kit_css = tc.get("/b3iq-ui.css")
        assert kit_css.status_code == 200
        assert "text/css" in kit_css.headers["content-type"]

        manrope = tc.get("/manrope.woff2")
        assert manrope.status_code == 200
        assert "font/woff2" in manrope.headers["content-type"]
        assert manrope.content[:4] == b"wOF2"

        geist = tc.get("/geist-mono.woff2")
        assert geist.status_code == 200
        assert "font/woff2" in geist.headers["content-type"]
        assert geist.content[:4] == b"wOF2"

        js = tc.get("/app.js")
        assert js.status_code == 200
        assert js.headers["cache-control"] == "private, no-cache"
        assert "./api/analyses" in js.text
        assert "setRunControlsBusy" in js.text
        assert "formatTopbarTitle" in js.text
        assert "parseJsonSafe" in js.text
        assert "sandbox_concurrency_limited" in js.text

        # Favicon must never 404 and index.html must declare an icon link
        fav = tc.get("/favicon.ico")
        assert fav.status_code in (200, 204)
        assert '<link rel="icon"' in html.text
        assert ".chip:disabled" in css.text

        # Live Demo badges & links in README.md + assets
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        assert "https://sec-analyst.b3iq.app" in readme
        assert "./assets/try-live-demo-dark.svg" in readme
        assert "./assets/try-live-demo-light.svg" in readme
        assert "b3iq.org/platform/templates" in readme
        assert (REPO_ROOT / "assets" / "try-live-demo-dark.svg").is_file()
        assert (REPO_ROOT / "assets" / "try-live-demo-light.svg").is_file()


def test_company_search_and_invoke_fallback(tmp_path: Path) -> None:
    gw = MockB3IQGateway(use_invoke_fallback=True)
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        r = tc.get("/api/companies/search?q=NVDA")
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 2
        assert data["companies"][0]["cik"] == 1045810
        assert data["companies"][0]["tickers"] == "NVDA"
        # Verify fallback occurred cleanly from /v1/actions/call -> /v1/actions/invoke
        paths = [c["path"] for c in gw.calls]
        assert "/v1/actions/call" in paths
        assert "/v1/actions/invoke" in paths


def test_full_forensics_pipeline_fx_sandbox_sse_render_and_export(tmp_path: Path) -> None:
    gw = MockB3IQGateway()
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        create_res = tc.post(
            "/api/analyses",
            json={
                "ticker_or_query": "NVDA",
                "forms": ["10-K", "10-Q", "8-K"],
                "currency": "EUR",
                "run_python_forensics": True,
            },
        )
        assert create_res.status_code == 202
        created = create_res.json()
        analysis_id = created["id"]
        assert created["stream_url"] == f"./api/analyses/{analysis_id}/stream"

        # Consume SSE stream to completion
        stream_res = tc.get(f"/api/analyses/{analysis_id}/stream")
        assert stream_res.status_code == 200
        assert "text/event-stream" in stream_res.headers["content-type"]
        frames = _parse_sse_frames(stream_res.text)
        event_names = [f["event"] for f in frames]
        assert "stage" in event_names
        assert event_names[-1] == "completed"

        # Verify isolated code-interpreter sandbox contract (warm-pool shape) & cleanup
        assert len(gw.created_sandboxes) == 1
        sbx_req = gw.created_sandboxes[0]["payload"]
        assert sbx_req["template"] == "code-interpreter"
        assert sbx_req["vcpu"] == 1
        assert sbx_req["memory_mib"] == 1024
        assert sbx_req["egress"] == {"mode": "deny"}
        assert gw.deleted_sandboxes == [gw.created_sandboxes[0]["id"]]

        # Verify every /v1/actions/call uses @1 major ref format
        action_calls = [c for c in gw.calls if c["path"] == "/v1/actions/call"]
        assert len(action_calls) >= 5
        assert all(str(c["json"]["ref"]).endswith("@1") for c in action_calls)

        # Verify in-sandbox placeholder auth & b3os/default model on infer call
        infer_calls = [c for c in gw.calls if c["path"] == "/v1/infer/chat/completions"]
        assert len(infer_calls) == 1
        assert infer_calls[0]["auth"] == "Bearer in-sandbox"
        assert infer_calls[0]["json"]["model"] == "b3os/default"

        # Verify persisted tear sheet in SQLite
        detail_res = tc.get(f"/api/analyses/{analysis_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["status"] == "completed"
        assert detail["ticker"] == "NVDA"
        assert detail["currency"] == "EUR"
        assert detail["verdict"] == "WATCH"

        payload = detail["payload"]
        kpis = payload["kpis"]
        # Verify exact Python-computed ratios and EUR FX conversion (rate = 0.90)
        assert kpis["revenue_usd"] == 130497000000.0
        assert kpis["revenue_display"] == pytest.approx(130497000000.0 * 0.90, rel=1e-6)
        assert kpis["yoy_revenue_growth_pct"] == pytest.approx(114.2, abs=0.05)
        assert kpis["operating_margin_pct"] == pytest.approx(62.42, abs=0.02)
        assert kpis["net_margin_pct"] == pytest.approx(55.85, abs=0.02)
        assert kpis["fcf_conversion_pct"] == pytest.approx(83.5, abs=0.05)
        assert kpis["altman_z_double_prime"] == pytest.approx(11.94, abs=0.02)
        assert kpis["altman_zone"] == "safe_zone"

        # Verify XBRL comparative restatement detection caught the FY2023 revision
        assert len(payload["restatements"]) == 1
        assert payload["restatements"][0]["metric"] == "revenue"
        assert payload["restatements"][0]["delta_pct"] == pytest.approx(2.0, abs=0.05)

        # Verify SVG chart generated inside sandbox
        assert "<svg" in payload["svg_chart"]
        assert "NVDA" in payload["svg_chart"]
        assert "EUR" in payload["svg_chart"]

        # Verify sandbox audit log recorded execution and deletion
        assert payload["audit_log"]["verified_in_sandbox"] is True
        assert payload["audit_log"]["sandbox_deleted"] is True
        assert "Verified NVDA" in payload["audit_log"]["stdout"]

        # Verify list endpoint
        list_res = tc.get("/api/analyses")
        assert list_res.status_code == 200
        assert list_res.json()["count"] == 1

        # Verify Markdown export
        md_res = tc.get(f"/api/analyses/{analysis_id}/export.md")
        assert md_res.status_code == 200
        assert "text/markdown" in md_res.headers["content-type"]
        assert "# SEC Forensics Tear Sheet: NVIDIA CORP (NVDA)" in md_res.text
        assert "1 USD = 0.9000 EUR" in md_res.text
        assert "0001045810-25-000023" in md_res.text

        # Verify B3IQ Render Card request contract (dpr, style, no device_scale_factor)
        render_res = tc.post(f"/api/analyses/{analysis_id}/render", json={"format": "png", "theme": "dark"})
        assert render_res.status_code == 200
        card = render_res.json()["render_card"]
        assert card["screenshot_id"] == "shot_mock_01"
        assert card["url"] == "https://cdn.b3iq.test/shots/shot_mock_01.png"
        assert card["expires_at"] == "2026-12-18T00:00:00Z"
        render_calls = [c for c in gw.calls if c["path"] == "/v1/render/screenshots"]
        assert len(render_calls) == 1
        assert render_calls[0]["json"]["dpr"] == 2
        assert "device_scale_factor" not in render_calls[0]["json"]
        assert render_calls[0]["json"]["style"] == {"background": "auto", "frame": "browser"}

        # Verify delete
        del_res = tc.delete(f"/api/analyses/{analysis_id}")
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True
        assert tc.get(f"/api/analyses/{analysis_id}").status_code == 404


def test_sandbox_cleanup_guaranteed_when_run_code_fails(tmp_path: Path) -> None:
    gw = MockB3IQGateway(fail_run_code=True, fail_vision=True)
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        create_res = tc.post(
            "/api/analyses",
            json={"ticker_or_query": "NVDA", "currency": "USD", "run_python_forensics": True},
        )
        aid = create_res.json()["id"]
        stream_res = tc.get(f"/api/analyses/{aid}/stream")
        frames = _parse_sse_frames(stream_res.text)
        assert frames[-1]["event"] == "failed"

        # Even though run_code crashed with HTTP 500, DELETE /v1/sandboxes/{id} MUST have been executed!
        assert len(gw.created_sandboxes) == 1
        assert gw.deleted_sandboxes == [gw.created_sandboxes[0]["id"]]

        # Verify honest structured error persisted in SQLite (no silent fake data)
        detail = tc.get(f"/api/analyses/{aid}").json()
        assert detail["status"] == "failed"
        assert detail["error"]["code"] == "sandbox_crash"
        assert detail["error"]["status"] == 500


def test_eval_suite_all_cases_pass(tmp_path: Path) -> None:
    gw = MockB3IQGateway()
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    cases_path = REPO_ROOT / "evals" / "cases.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(cases) >= 10

    with TestClient(app) as tc:
        for case in cases:
            res = tc.post("/api/eval", json=case["input"])
            assert res.status_code == 200, f"Case {case['id']} failed: {res.text}"
            out = res.json()
            assert out["label"] == case["expected"]["label"], f"Case {case['id']} label mismatch"
            assert out["value"] == pytest.approx(case["expected"]["value"], abs=0.02), (
                f"Case {case['id']} value mismatch: got {out['value']}, expected {case['expected']['value']}"
            )


def test_opt_in_sample_never_uses_live_pipeline(tmp_path: Path) -> None:
    with TestClient(create_app(_make_settings(tmp_path))) as tc:
        assert tc.post("/api/analyses", json={"ticker_or_query": "AMD", "sample": True}).status_code == 422
        created = tc.post("/api/analyses", json={"ticker_or_query": "NVDA", "sample": True}).json()
        path = "/api/analyses/" + created["id"]
        assert _parse_sse_frames(tc.get(path + "/stream").text)[-1]["event"] == "completed"
        assert tc.get(path).json()["payload"]["demo_mode"] is True
        assert "Offline sample" in tc.get(path + "/export.md").text
        assert "Offline sample" in tc.post(path + "/render").json()["render_card"]["html_preview"]


def test_explicit_demo_mode_offline_preview(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path, demo_mode=True)
    app = create_app(cfg)

    with TestClient(app) as tc:
        health = tc.get("/healthz").json()
        assert health["demo_mode"] is True
        assert tc.get("/api/companies/search?q=MSFT").json()["companies"] == []
        assert tc.post("/api/analyses", json={"ticker_or_query": "MSFT"}).status_code == 422

        search = tc.get("/api/companies/search?q=AAPL").json()
        assert search["demo_mode"] is True
        assert search["companies"][0]["cik"] == 320193

        created = tc.post("/api/analyses", json={"ticker_or_query": "AAPL", "currency": "GBP"}).json()
        stream = tc.get(f"/api/analyses/{created['id']}/stream")
        frames = _parse_sse_frames(stream.text)
        assert frames[-1]["event"] == "completed"

        detail = tc.get(f"/api/analyses/{created['id']}").json()
        assert detail["status"] == "completed"
        assert detail["ticker"] == "AAPL"
        assert detail["payload"]["demo_mode"] is True
        assert detail["payload"]["kpis"]["currency"] == "GBP"
        # The inspector must distinguish an unlinked FY from the linked FY,
        # and keep the original USD values for transparent conversions.
        payload = detail["payload"]
        first, last = payload["periods"][0], payload["periods"][-1]
        assert first["accession_number"] is None
        assert last["accession_number"] == "0000320193-24-000123"
        assert last["revenue_display"] == round(last["revenue_usd"] * payload["fx"]["rate"], 2)
        assert last["operating_margin_pct"] == pytest.approx(
            100 * last["operating_income_usd"] / last["revenue_usd"], abs=.01
        )

        render_res = tc.post(f"/api/analyses/{created['id']}/render")
        assert render_res.status_code == 200
        assert render_res.json()["render_card"]["demo_mode"] is True


def test_quant_math_unit_edge_cases() -> None:
    score, zone = compute_altman_z_double_prime(
        working_capital=None,
        retained_earnings=100.0,
        ebit=50.0,
        book_equity=200.0,
        total_assets=500.0,
        total_liabilities=300.0,
    )
    assert score is None
    assert zone == "not_applicable"

    empty_out = run_forensics_computation({"ticker": "EMPTY", "currency": "USD", "fx_rate": 1.0, "concepts": {}})
    assert empty_out["periods"] == []
    assert "Insufficient multi-period XBRL" in empty_out["svg_chart"]

    with pytest.raises(ValueError):
        evaluate_financial_math({"task": "nonexistent_metric"})


def test_local_deterministic_mode_and_sse_replay_across_restart(tmp_path: Path) -> None:
    gw = MockB3IQGateway()
    cfg = _make_settings(tmp_path)
    client1 = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app1 = create_app(cfg, b3iq_client=client1)

    with TestClient(app1) as tc:
        created = tc.post(
            "/api/analyses",
            json={"ticker_or_query": "NVDA", "currency": "USD", "run_python_forensics": False},
        ).json()
        aid = created["id"]

        frames = _parse_sse_frames(tc.get(f"/api/analyses/{aid}/stream").text)
        assert frames[-1]["event"] == "completed"
        # No sandbox should be spawned when run_python_forensics is False
        assert gw.created_sandboxes == []

        detail = tc.get(f"/api/analyses/{aid}").json()
        assert detail["payload"]["audit_log"]["execution_mode"] == "local_deterministic"
        assert detail["payload"]["audit_log"]["verified_in_sandbox"] is False

    # Reopen a fresh app instance pointing at the same SQLite volume path
    client2 = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app2 = create_app(cfg, b3iq_client=client2)
    with TestClient(app2) as tc2:
        listed = tc2.get("/api/analyses").json()
        assert listed["count"] == 1
        assert listed["analyses"][0]["id"] == aid

        # Late SSE subscriber gets persisted event replay and closes immediately
        replayed = _parse_sse_frames(tc2.get(f"/api/analyses/{aid}/stream").text)
        assert len(replayed) >= 2
        assert replayed[-1]["event"] == "completed"


def test_unknown_company_returns_honest_structured_error(tmp_path: Path) -> None:
    gw = MockB3IQGateway()
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        created = tc.post(
            "/api/analyses",
            json={"ticker_or_query": "UNKNOWN_XYZ", "currency": "USD"},
        ).json()
        aid = created["id"]
        frames = _parse_sse_frames(tc.get(f"/api/analyses/{aid}/stream").text)
        assert frames[-1]["event"] == "failed"

        detail = tc.get(f"/api/analyses/{aid}").json()
        assert detail["status"] == "failed"
        assert detail["error"]["code"] == "company_not_found"
        assert detail["error"]["status"] == 404


def test_svg_chart_nice_ticks_bar_cap_and_unobstructed_right_axis() -> None:
    # Reproduce the exact MSFT FY2023-FY2026 numbers from production.
    msft_periods = [
        {"label": "FY2023", "period_end": "2023-06-30", "revenue_display": 211.91e9, "yoy_revenue_growth_pct": None, "operating_margin_pct": 41.8, "net_margin_pct": 34.1},
        {"label": "FY2024", "period_end": "2024-06-30", "revenue_display": 245.12e9, "yoy_revenue_growth_pct": 15.7, "operating_margin_pct": 44.6, "net_margin_pct": 36.0},
        {"label": "FY2025", "period_end": "2025-06-30", "revenue_display": 281.72e9, "yoy_revenue_growth_pct": 14.9, "operating_margin_pct": 45.6, "net_margin_pct": 36.1},
        {"label": "FY2026", "period_end": "2026-06-30", "revenue_display": 331.84e9, "yoy_revenue_growth_pct": 17.8, "operating_margin_pct": 46.8, "net_margin_pct": 40.3},
    ]
    svg = build_financial_svg_chart(msft_periods, ticker="MSFT", currency="USD")

    # 1. Left Y-axis ticks must be clean rounded nice numbers (never $460.89B / $345.67B).
    assert "$460.89B" not in svg
    assert "$345.67B" not in svg
    for expected_tick in ("$0", "$200B", "$400B", "$600B", "$800B"):
        assert f">{expected_tick}</text>" in svg

    # 2. All 5 right Y-axis ticks (0%, 15%, 30%, 45%, 60%) must remain completely unobstructed.
    for pct_tick in ("0%", "15%", "30%", "45%", "60%"):
        assert f">{pct_tick}</text>" in svg

    # 3. Right-side end-labels (46.8%, 40.3%) must sit strictly to the right of the axis tick column.
    tick_45_m = re.search(r'<text x="([0-9.]+)"[^>]*>45%</text>', svg)
    end_op_m = re.search(r'<text x="([0-9.]+)"[^>]*>46\.8%</text>', svg)
    end_net_m = re.search(r'<text x="([0-9.]+)"[^>]*>40\.3%</text>', svg)
    assert tick_45_m and end_op_m and end_net_m
    assert float(end_op_m.group(1)) >= float(tick_45_m.group(1)) + 36.0
    assert float(end_net_m.group(1)) >= float(tick_45_m.group(1)) + 36.0

    # 4. Max revenue bar height capped <= 62% of plot height (plot_h = 192), and FY2026 net margin dot
    #    (40.3%) sits cleanly ABOVE the FY2026 blue bar top with zero collision!
    blue_bar_m = re.search(r'<rect x="[0-9.]+" y="([0-9.]+)" width="[0-9.]+" height="([0-9.]+)" rx="4" fill="#306aff"', svg)
    net_dot_m = re.search(r'<circle cx="[0-9.]+" cy="([0-9.]+)" r="3\.4"[^>]*><title>Net margin: 40\.3%</title>', svg)
    assert blue_bar_m and net_dot_m
    bar_top_y = float(blue_bar_m.group(1))
    bar_height = float(blue_bar_m.group(2))
    net_dot_y = float(net_dot_m.group(1))
    assert bar_height <= 192.0 * 0.62 + 0.5
    assert net_dot_y + 10.0 < bar_top_y, f"Net margin dot y={net_dot_y} collided with blue bar top y={bar_top_y}"

    # Verify axis currency formatting strips ugly trailing zeros cleanly.
    assert format_axis_money(0.0, "USD") == "$0"
    assert format_axis_money(200e9, "USD") == "$200B"
    assert format_axis_money(2.5e9, "EUR") == "€2.5B"
    assert format_axis_money(1e12, "USD") == "$1T"


def test_b3iq_client_retries_429_and_503_with_retry_after_cap_and_no_retry_on_4xx(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded_sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded_sleeps.append(delay)

    monkeypatch.setattr("app.b3iq_client.asyncio.sleep", fake_sleep)

    async def _run() -> None:
        cfg = _make_settings(tmp_path, retry_base_delay_s=0.25)

        # 1) 429 concurrency_limited retries and respects Retry-After capped at 5s
        attempts_429 = 0

        def handler_429(request: httpx.Request) -> httpx.Response:
            nonlocal attempts_429
            attempts_429 += 1
            if attempts_429 == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "60"},
                    json={"error": {"code": "concurrency_limited", "message": "Busy"}},
                )
            if attempts_429 == 2:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "1.5"},
                    json={"error": {"code": "concurrency_limited", "message": "Still busy"}},
                )
            return httpx.Response(200, json={"ref": "io.b3os/sec-edgar/search-companies@1", "output": {"companies": []}})

        client_429 = B3IQClient(cfg, transport=httpx.MockTransport(handler_429))
        try:
            res = await client_429.call_action("io.b3os/sec-edgar/search-companies", {"query": "NVDA"})
            assert attempts_429 == 3
            assert res.output == {"companies": []}
            assert recorded_sleeps == [5.0, 1.5]
        finally:
            await client_429.close()

        # 2) 503 node_unavailable retries exactly 3 times (4 total attempts) then raises
        recorded_sleeps.clear()
        attempts_503 = 0

        def handler_503(request: httpx.Request) -> httpx.Response:
            nonlocal attempts_503
            attempts_503 += 1
            return httpx.Response(
                503,
                json={"error": {"code": "node_unavailable", "message": "No healthy node"}},
            )

        client_503 = B3IQClient(cfg, transport=httpx.MockTransport(handler_503))
        try:
            with pytest.raises(B3IQError) as exc_info:
                await client_503.call_action("io.b3os/sec-edgar/search-companies", {"query": "NVDA"})
            assert exc_info.value.status == 503
            assert exc_info.value.code == "node_unavailable"
            assert attempts_503 == 4
            assert recorded_sleeps == [0.25, 0.5, 1.0]
        finally:
            await client_503.close()

        # 3) Never retry 400, 401, 403, 404
        for status_code in (400, 401, 403, 404):
            recorded_sleeps.clear()
            attempts_4xx = 0

            def handler_4xx(request: httpx.Request, code: int = status_code) -> httpx.Response:
                nonlocal attempts_4xx
                attempts_4xx += 1
                return httpx.Response(
                    code,
                    json={"error": {"code": "not_found" if code == 404 else f"err_{code}", "message": "No retry"}},
                )

            client_4xx = B3IQClient(cfg, transport=httpx.MockTransport(handler_4xx))
            try:
                with pytest.raises(B3IQError) as exc_info:
                    await client_4xx.call_action("io.b3os/sec-edgar/search-companies", {"query": "NVDA"})
                assert exc_info.value.status == status_code
                assert attempts_4xx == 1
                assert recorded_sleeps == []
            finally:
                await client_4xx.close()

    asyncio.run(_run())


def test_placeholder_api_key_filtering_and_b3os_api_key_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("B3OS_API_KEY", raising=False)

    for placeholder in ("", "in-sandbox", "your-b3iq-api-key-here", "replace-me", "changeme", "<api-key>"):
        monkeypatch.setenv("B3IQ_API_KEY", placeholder)
        cfg = Settings.from_env()
        assert cfg.has_explicit_api_key is False
        assert cfg.b3iq_api_key == ""

    # Placeholder B3IQ_API_KEY falls back to real B3OS_API_KEY
    monkeypatch.setenv("B3IQ_API_KEY", "your-b3iq-api-key-here")
    monkeypatch.setenv("B3OS_API_KEY", "b3os_live_token_999")
    cfg_fallback = Settings.from_env()
    assert cfg_fallback.has_explicit_api_key is True
    assert cfg_fallback.b3iq_api_key == "b3os_live_token_999"

    # Real B3IQ_API_KEY takes precedence over B3OS_API_KEY
    monkeypatch.setenv("B3IQ_API_KEY", "b3iq_primary_token_111")
    cfg_primary = Settings.from_env()
    assert cfg_primary.has_explicit_api_key is True
    assert cfg_primary.b3iq_api_key == "b3iq_primary_token_111"

    # Verify non-infer endpoints strip placeholder Authorization headers while infer keeps Bearer in-sandbox
    seen_headers: list[tuple[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append((request.url.path, request.headers.get("authorization")))
        if request.url.path == "/v1/infer/chat/completions":
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        return httpx.Response(200, json={"output": {"ok": True}})

    async def _check_headers() -> None:
        placeholder_cfg = _make_settings(tmp_path, b3iq_api_key="replace-me")
        client = B3IQClient(placeholder_cfg, transport=httpx.MockTransport(handler))
        try:
            await client.call_action("io.b3os/sec-edgar/search-companies", {"query": "NVDA"})
            await client.chat_completion([{"role": "user", "content": "hi"}])
        finally:
            await client.close()

        fallback_client = B3IQClient(cfg_fallback, transport=httpx.MockTransport(handler))
        try:
            await fallback_client.call_action("io.b3os/sec-edgar/search-companies", {"query": "NVDA"})
        finally:
            await fallback_client.close()

    asyncio.run(_check_headers())
    assert seen_headers == [
        ("/v1/actions/call", None),
        ("/v1/infer/chat/completions", "Bearer in-sandbox"),
        ("/v1/actions/call", "Bearer b3os_live_token_999"),
    ]


def test_sandbox_concurrency_limited_429_falls_back_gracefully_and_completes(tmp_path: Path) -> None:
    # Case 1: sandbox 429 persists across all retries -> falls back cleanly to local deterministic XBRL math
    gw_exhausted = MockB3IQGateway(sandbox_429_count=99)
    cfg = _make_settings(tmp_path / "exhausted")
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw_exhausted.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        created = tc.post(
            "/api/analyses",
            json={"ticker_or_query": "NVDA", "currency": "EUR", "run_python_forensics": True},
        ).json()
        aid = created["id"]

        frames = _parse_sse_frames(tc.get(f"/api/analyses/{aid}/stream").text)
        assert frames[-1]["event"] == "completed"
        fallback_events = [
            f["payload"]
            for f in frames
            if "concurrency limit" in f["payload"]["message"].lower()
            and ("falling back" in f["payload"]["message"].lower() or "fallback" in f["payload"]["message"].lower())
        ]
        assert len(fallback_events) == 1
        assert fallback_events[0]["data"]["execution_mode"] == "local_fallback"
        assert fallback_events[0]["data"]["verification_mode"] == "sandbox_concurrency_limited"

        # create_quant_sandbox retried 3 times (4 total POST /v1/sandboxes attempts)
        sbx_posts = [c for c in gw_exhausted.calls if c["method"] == "POST" and c["path"] == "/v1/sandboxes"]
        assert len(sbx_posts) == 4
        assert gw_exhausted.created_sandboxes == []

        detail = tc.get(f"/api/analyses/{aid}").json()
        assert detail["status"] == "completed"
        payload = detail["payload"]
        assert payload["kpis"]["revenue_usd"] == 130497000000.0
        assert payload["kpis"]["operating_margin_pct"] == pytest.approx(62.42, abs=0.02)
        assert payload["kpis"]["altman_z_double_prime"] == pytest.approx(11.94, abs=0.02)
        assert "<svg" in payload["svg_chart"]

        audit = payload["audit_log"]
        assert audit["execution_mode"] == "local_fallback"
        assert audit["verification_mode"] == "sandbox_concurrency_limited"
        assert audit["verified_in_sandbox"] is False
        assert audit["sandbox_deleted"] is True

        card_html = build_tear_sheet_card_html(detail)
        assert "LOCAL PYTHON FALLBACK" in card_html

    # Case 2: transient 429 clears on retry -> runs inside isolated sandbox normally
    gw_transient = MockB3IQGateway(sandbox_429_count=2)
    cfg2 = _make_settings(tmp_path / "transient")
    client2 = B3IQClient(cfg2, transport=httpx.MockTransport(gw_transient.handler))
    app2 = create_app(cfg2, b3iq_client=client2)

    with TestClient(app2) as tc2:
        created2 = tc2.post(
            "/api/analyses",
            json={"ticker_or_query": "NVDA", "currency": "USD", "run_python_forensics": True},
        ).json()
        aid2 = created2["id"]
        frames2 = _parse_sse_frames(tc2.get(f"/api/analyses/{aid2}/stream").text)
        assert frames2[-1]["event"] == "completed"

        sbx_posts2 = [c for c in gw_transient.calls if c["method"] == "POST" and c["path"] == "/v1/sandboxes"]
        assert len(sbx_posts2) == 3
        assert len(gw_transient.created_sandboxes) == 1
        assert gw_transient.deleted_sandboxes == [gw_transient.created_sandboxes[0]["id"]]
        detail2 = tc2.get(f"/api/analyses/{aid2}").json()
        assert detail2["payload"]["audit_log"]["verified_in_sandbox"] is True
        assert detail2["payload"]["audit_log"]["execution_mode"] == "b3iq_code_interpreter"


def test_db_startup_recovery_marks_leftover_queued_and_running_as_failed(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "sec_analyst.db"
    store1 = AnalysisStore(db_path)
    store1.create_analysis(
        analysis_id="sec_queued_01",
        query="NVDA",
        forms=["10-K"],
        currency="USD",
        run_python_forensics=True,
    )
    store1.create_analysis(
        analysis_id="sec_running_02",
        query="AAPL",
        forms=["10-K"],
        currency="USD",
        run_python_forensics=True,
    )
    store1.update_status("sec_running_02", status="running", ticker="AAPL", company_name="Apple Inc.")
    store1.create_analysis(
        analysis_id="sec_completed_03",
        query="MSFT",
        forms=["10-K"],
        currency="USD",
        run_python_forensics=True,
    )
    store1.save_completed_analysis(
        "sec_completed_03",
        cik=789019,
        ticker="MSFT",
        company_name="MICROSOFT CORP",
        verdict="CLEAN",
        executive_summary="Solid.",
        kpis={"revenue_display": 245e9},
        red_flag_count=0,
        payload={},
    )
    store1.close()

    # Reopen store as a newly started server process
    store2 = AnalysisStore(db_path)
    try:
        q_row = store2.get_analysis("sec_queued_01")
        r_row = store2.get_analysis("sec_running_02")
        c_row = store2.get_analysis("sec_completed_03")
        assert q_row is not None and r_row is not None and c_row is not None

        for recovered in (q_row, r_row):
            assert recovered["status"] == "failed"
            assert recovered["error"]["detail"] == "Interrupted by server restart"
            assert recovered["completed_at"] is not None
            assert any(
                ev["event_type"] == "failed" and ev["message"] == "Interrupted by server restart"
                for ev in recovered["events"]
            )

        assert c_row["status"] == "completed"
        assert c_row["error"] is None
    finally:
        store2.close()


def test_delete_active_analysis_cancels_task_cleanly_without_fk_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started_gate = asyncio.Event()
    release_gate = asyncio.Event()

    async def slow_resolve(client: B3IQClient, query: str) -> dict[str, Any]:
        started_gate.set()
        await release_gate.wait()
        return {"cik": 1045810, "name": "NVIDIA CORP", "ticker": "NVDA", "recent_filings": []}

    monkeypatch.setattr("app.pipeline.resolve_company_profile", slow_resolve)

    async def _run() -> None:
        gw = MockB3IQGateway()
        cfg = _make_settings(tmp_path)
        client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
        app = create_app(cfg, b3iq_client=client)

        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                create_res = await ac.post(
                    "/api/analyses",
                    json={"ticker_or_query": "NVDA", "currency": "USD"},
                )
                assert create_res.status_code == 202
                aid = create_res.json()["id"]

                await asyncio.wait_for(started_gate.wait(), timeout=2.0)
                pipeline: ForensicsPipeline = app.state.pipeline
                assert aid in pipeline._tasks

                del_res = await ac.delete(f"/api/analyses/{aid}")
                assert del_res.status_code == 200
                assert del_res.json() == {"deleted": True, "id": aid}
                assert aid not in pipeline._tasks

                # Row is gone
                get_res = await ac.get(f"/api/analyses/{aid}")
                assert get_res.status_code == 404

                # Guarded _emit() after deletion must NOT raise sqlite3.IntegrityError
                emitted = pipeline._emit(
                    aid,
                    event_type="progress",
                    stage="resolve",
                    message="late event after delete",
                )
                assert emitted is None
        await client.close()

    asyncio.run(_run())


def test_render_card_extracts_url_expires_at(tmp_path: Path) -> None:
    gw = MockB3IQGateway(render_use_url_expires_at=True)
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)

    with TestClient(app) as tc:
        created = tc.post(
            "/api/analyses",
            json={"ticker_or_query": "NVDA", "currency": "USD", "run_python_forensics": False},
        ).json()
        aid = created["id"]
        frames = _parse_sse_frames(tc.get(f"/api/analyses/{aid}/stream").text)
        assert frames[-1]["event"] == "completed"

        render_res = tc.post(f"/api/analyses/{aid}/render", json={"format": "png", "theme": "dark"})
        assert render_res.status_code == 200
        card = render_res.json()["render_card"]
        assert card["expires_at"] == "2026-12-20T12:34:56Z"


def test_pipeline_semaphore_bounds_concurrent_analyses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active = 0
    max_active = 0
    two_running = asyncio.Event()

    original_demo_lookup = __import__("app.pipeline", fromlist=["demo_lookup_company"]).demo_lookup_company

    async def tracked_run_locked(
        self: ForensicsPipeline,
        *,
        analysis_id: str,
        query: str,
        forms: list[str],
        currency: str,
        run_python_forensics: bool,
        sample: bool = False,
    ) -> None:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        if active >= 2:
            two_running.set()
        try:
            await asyncio.sleep(0.08)
            demo = original_demo_lookup(query)
            self.store.save_completed_analysis(
                analysis_id,
                cik=demo["cik"],
                ticker=demo["ticker"],
                company_name=demo["name"],
                verdict="CLEAN",
                executive_summary="ok",
                kpis={"revenue_display": 1.0},
                red_flag_count=0,
                payload={},
            )
            self._emit(analysis_id, event_type="completed", stage="persist", message="done")
        finally:
            active -= 1

    monkeypatch.setattr(ForensicsPipeline, "_run_analysis_locked", tracked_run_locked)

    async def _run() -> None:
        cfg = _make_settings(tmp_path, demo_mode=True)
        store = AnalysisStore(cfg.db_path)
        client = B3IQClient(cfg)
        pipeline = ForensicsPipeline(cfg, store, client)
        try:
            tasks = []
            for idx, ticker in enumerate(("NVDA", "AAPL", "NVDA"), start=1):
                aid = f"sec_sem_{idx}"
                store.create_analysis(
                    analysis_id=aid,
                    query=ticker,
                    forms=["10-K"],
                    currency="USD",
                    run_python_forensics=False,
                )
                tasks.append(
                    pipeline.start_analysis(
                        analysis_id=aid,
                        query=ticker,
                        forms=["10-K"],
                        currency="USD",
                        run_python_forensics=False,
                    )
                )
            await asyncio.gather(*tasks)
            assert max_active == 2
            assert all(store.get_analysis(f"sec_sem_{i}")["status"] == "completed" for i in (1, 2, 3))
        finally:
            await client.close()
            store.close()

    asyncio.run(_run())





class FilingSnapshotDate(date):
    @classmethod
    def today(cls) -> date:
        return date(2025, 3, 1)


class PartialEDGARGateway(MockB3IQGateway):
    """Recent evidence, unavailable windows and true zeroes in one analysis."""

    def _handle_action(self, body: dict[str, Any]) -> httpx.Response:
        params = body.get("input") or {}
        query = params.get("query") or ""
        recent = params.get("end_date") == FilingSnapshotDate.today().isoformat()
        if "export controls" in query and not recent:
            return httpx.Response(403, json={"error": {"code": "forbidden", "message": "query unavailable"}})
        if "goodwill impairment" in query and recent:
            return httpx.Response(200, json={"output": {"total": 10, "total_is_lower_bound": True}})
        if "material weakness" in query and not recent:
            return httpx.Response(200, json={"output": {"total": 0, "hits": []}})
        if "share repurchase" in query:
            return httpx.Response(200, json={"output": {"total": 0, "hits": []}})
        return super()._handle_action(body)


def test_edgar_missing_baseline_never_creates_a_risk_flag_or_zero_in_exports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.edgar.date", FilingSnapshotDate)
    gw = PartialEDGARGateway()
    cfg = _make_settings(tmp_path)
    client = B3IQClient(cfg, transport=httpx.MockTransport(gw.handler))
    app = create_app(cfg, b3iq_client=client)
    with TestClient(app) as tc:
        result = tc.post("/api/analyses", json={"ticker_or_query": "NVDA", "run_python_forensics": False})
        path = f"/api/analyses/{result.json()['id']}"
        stream = tc.get(path + "/stream").text
        assert "2 of 4 comparable topics" in stream
        detail = tc.get(path).json()
        assert detail["status"] == "completed"
        payload = detail["payload"]
        new, missing, bounded, zero = payload["risk_shifts"]
        assert new["prior_12m_hits"] == 0 and new["direction"] == "new"
        assert missing["recent_12m_hits"] == 6 and missing["prior_12m_hits"] is None
        assert missing["direction"] == "unknown" and missing["prior_search"]["status"] == "unavailable"
        assert missing["recent_search"]["index_url"].startswith("https://www.sec.gov/")
        assert missing["prior_search"]["end_date"] < missing["recent_search"]["start_date"]
        assert bounded["recent_12m_hits"] is None and bounded["direction"] == "unknown"
        assert bounded["recent_search"]["minimum"] == 10
        assert zero["recent_12m_hits"] == zero["prior_12m_hits"] == 0
        assert zero["direction"] == "unchanged"
        assert "Partial EDGAR coverage" in payload["memo"]["executive_summary"]
        assert payload["memo"]["model"] == "metrics-only"
        assert all(call["path"] != "/v1/infer/chat/completions" for call in gw.calls)
        assert all(flag.get("source") != "llm_filing_review" for flag in payload["red_flags"])
        assert "Partial EDGAR coverage" in build_tear_sheet_card_html(detail)
        markdown = tc.get(path + "/export.md").text
        assert "Supply Chain, Tariffs & Export Controls | 6 | Unknown | Incomplete" in markdown
        assert "Capital Allocation & Dilution | 0 | 0 | Same" in markdown
        assert "≥10" in markdown and " | None | " not in markdown
        assert "Export control disclosures escalated" not in markdown


@pytest.mark.parametrize("output", [
    None,
    {"hits": []},
    {"total": True},
    {"total": -1},
    {"total": "invalid"},
    {"total": 0, "hits": [{"form": "10-K"}]},
    {"total": 0, "error": "provider failed"},
])
def test_edgar_invalid_or_absent_counts_are_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: Any
) -> None:
    from app import edgar

    monkeypatch.setattr(edgar, "RISK_PROBES", [("Controls", "controls")])

    async def run() -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"output": output}))
        client = B3IQClient(_make_settings(tmp_path), transport=transport)
        try:
            _, shifts = await edgar.fetch_filings_and_risk_shifts(client, 1045810, ["10-K"], [])
            assert shifts[0]["recent_12m_hits"] is None
            assert shifts[0]["prior_12m_hits"] is None
            assert shifts[0]["direction"] == "unknown"
        finally:
            await client.close()

    asyncio.run(run())
