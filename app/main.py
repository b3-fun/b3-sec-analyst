from __future__ import annotations

import re
import signal
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse

from app.b3iq_client import B3IQClient, B3IQError
from app.config import APP_NAME, APP_VERSION, Settings
from app.db import AnalysisStore
from app.demo_data import demo_lookup_company, demo_search_companies
from app.edgar import normalize_company_query, search_companies_live
from app.export import render_markdown_export
from app.models import AnalysisCreateRequest, EvalRequest, RenderCardRequest
from app.pipeline import ForensicsPipeline
from app.quant_math import build_financial_svg_chart, evaluate_financial_math
from app.render_card import build_tear_sheet_card_html

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
NO_CACHE_HEADERS = {"Cache-Control": "private, no-cache"}


def create_app(
    settings: Settings | None = None,
    *,
    b3iq_client: B3IQClient | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = AnalysisStore(cfg.db_path)
        client = b3iq_client or B3IQClient(cfg)
        pipeline = ForensicsPipeline(cfg, store, client)

        app.state.settings = cfg
        app.state.store = store
        app.state.client = client
        app.state.pipeline = pipeline

        # Ensure SIGTERM triggers clean shutdown (uvicorn also handles SIGTERM, this keeps state tidy)
        prev_handler = signal.getsignal(signal.SIGTERM)

        def _handle_sigterm(signum: int, frame: Any) -> None:
            if callable(prev_handler):
                prev_handler(signum, frame)

        try:
            signal.signal(signal.SIGTERM, _handle_sigterm)
        except ValueError:
            # Running in a non-main thread (e.g., pytest TestClient)
            pass

        try:
            yield
        finally:
            await pipeline.cancel_all()
            if b3iq_client is None:
                await client.close()
            store.close()

    app = FastAPI(
        title="B3 SEC Forensics Analyst",
        version=APP_VERSION,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def add_cache_control(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "private, no-cache"
        return response

    @app.get("/healthz")
    async def healthz(request: Request) -> JSONResponse:
        store: AnalysisStore = request.app.state.store
        cfg_state: Settings = request.app.state.settings
        db_ok = store.health_check()
        status_code = 200 if db_ok else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "ok": db_ok,
                "app": APP_NAME,
                "version": APP_VERSION,
                "db": "ok" if db_ok else "error",
                "demo_mode": cfg_state.demo_mode,
            },
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/api/companies/search")
    async def search_companies(
        request: Request,
        q: str = Query(..., min_length=1, max_length=100),
    ) -> JSONResponse:
        cfg_state: Settings = request.app.state.settings
        client: B3IQClient = request.app.state.client
        cleaned = normalize_company_query(q)
        if not cleaned:
            raise HTTPException(status_code=400, detail="Query parameter 'q' must not be empty.")

        if cfg_state.demo_mode:
            result = demo_search_companies(cleaned)
            return JSONResponse(
                content={
                    "query": cleaned,
                    "total": result["total"],
                    "companies": result["companies"],
                    "demo_mode": True,
                },
                headers=NO_CACHE_HEADERS,
            )

        try:
            result = await search_companies_live(client, cleaned)
        except B3IQError as exc:
            return JSONResponse(
                status_code=exc.status if 400 <= exc.status < 600 else 502,
                content={"error": exc.to_dict()},
                headers=NO_CACHE_HEADERS,
            )

        return JSONResponse(
            content={
                "query": cleaned,
                "total": result["total"],
                "companies": result["companies"],
                "demo_mode": False,
            },
            headers=NO_CACHE_HEADERS,
        )

    @app.post("/api/analyses", status_code=202)
    async def create_analysis(request: Request, body: AnalysisCreateRequest) -> JSONResponse:
        store: AnalysisStore = request.app.state.store
        pipeline: ForensicsPipeline = request.app.state.pipeline

        sample = body.sample or request.app.state.settings.demo_mode
        query = normalize_company_query(body.ticker_or_query)
        if sample and not demo_lookup_company(query):
            raise HTTPException(status_code=422, detail="Samples are available for NVDA and AAPL.")
        prefix = "sec_sample_" if sample else "sec_"
        analysis_id = prefix + uuid.uuid4().hex[:12]
        record = store.create_analysis(
            analysis_id=analysis_id,
            query=query,
            forms=body.forms,
            currency=body.currency,
            run_python_forensics=body.run_python_forensics,
        )
        pipeline.start_analysis(
            analysis_id=analysis_id,
            sample=sample,
            query=query,
            forms=body.forms,
            currency=body.currency,
            run_python_forensics=body.run_python_forensics,
        )
        return JSONResponse(
            status_code=202,
            content={
                **record,
                "stream_url": f"./api/analyses/{analysis_id}/stream",
            },
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/api/analyses")
    async def list_analyses(
        request: Request,
        limit: int = Query(50, ge=1, le=200),
    ) -> JSONResponse:
        store: AnalysisStore = request.app.state.store
        items = store.list_analyses(limit=limit)
        return JSONResponse(content={"analyses": items, "count": len(items)}, headers=NO_CACHE_HEADERS)

    def _refresh_svg_chart(item: dict[str, Any]) -> None:
        payload = item.get("payload")
        if (
            item.get("status") == "completed"
            and isinstance(payload, dict)
            and isinstance(payload.get("periods"), list)
            and payload["periods"]
        ):
            ticker = str(item.get("ticker") or payload.get("ticker") or "")
            currency = str(item.get("currency") or payload.get("currency") or "USD")
            payload["svg_chart"] = build_financial_svg_chart(
                payload["periods"],
                ticker=ticker,
                currency=currency,
            )

    @app.get("/api/analyses/{analysis_id}")
    async def get_analysis(request: Request, analysis_id: str) -> JSONResponse:
        store: AnalysisStore = request.app.state.store
        item = store.get_analysis(analysis_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
        _refresh_svg_chart(item)
        return JSONResponse(content=item, headers=NO_CACHE_HEADERS)

    @app.get("/api/analyses/{analysis_id}/stream")
    async def stream_analysis(request: Request, analysis_id: str) -> StreamingResponse:
        store: AnalysisStore = request.app.state.store
        pipeline: ForensicsPipeline = request.app.state.pipeline
        if store.get_analysis(analysis_id) is None:
            raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")

        return StreamingResponse(
            pipeline.stream_events(analysis_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "private, no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/analyses/{analysis_id}/export.md")
    async def export_analysis_markdown(request: Request, analysis_id: str) -> PlainTextResponse:
        store: AnalysisStore = request.app.state.store
        item = store.get_analysis(analysis_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
        if item["status"] != "completed":
            raise HTTPException(status_code=409, detail="Analysis has not completed yet.")

        md = render_markdown_export(item)
        safe_ticker = re.sub(r"[^A-Za-z0-9_-]", "", str(item.get("ticker") or analysis_id)) or "tear-sheet"
        return PlainTextResponse(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Cache-Control": "private, no-cache",
                "Content-Disposition": f'attachment; filename="{safe_ticker}-sec-forensics.md"',
            },
        )

    @app.post("/api/analyses/{analysis_id}/render")
    async def render_analysis_card(
        request: Request,
        analysis_id: str,
        body: RenderCardRequest | None = None,
    ) -> JSONResponse:
        store: AnalysisStore = request.app.state.store
        client: B3IQClient = request.app.state.client
        cfg_state: Settings = request.app.state.settings
        req_opts = body or RenderCardRequest()

        item = store.get_analysis(analysis_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
        if item["status"] != "completed":
            raise HTTPException(status_code=409, detail="Complete the analysis before rendering a tear-sheet card.")

        _refresh_svg_chart(item)
        card_html = build_tear_sheet_card_html(item, theme=req_opts.theme)

        if cfg_state.demo_mode or (item.get("payload") or {}).get("demo_mode"):
            card_record = {
                "screenshot_id": f"demo_shot_{analysis_id}",
                "format": req_opts.format,
                "theme": req_opts.theme,
                "url": None,
                "html_preview": card_html,
                "demo_mode": True,
            }
            store.save_render_card(analysis_id, card_record)
            return JSONResponse(content={"render_card": card_record}, headers=NO_CACHE_HEADERS)

        try:
            shot = await client.render_screenshot(
                card_html,
                width=1200,
                height=675,
                dpr=2,
                fmt=req_opts.format,
                theme=req_opts.theme,
                metadata={
                    "analysis_id": analysis_id,
                    "ticker": str(item.get("ticker") or ""),
                },
            )
        except B3IQError as exc:
            return JSONResponse(
                status_code=exc.status if 400 <= exc.status < 600 else 502,
                content={"error": exc.to_dict()},
                headers=NO_CACHE_HEADERS,
            )

        result_obj = shot.get("result") if isinstance(shot.get("result"), dict) else {}
        artifacts = (
            shot.get("artifacts")
            if isinstance(shot.get("artifacts"), list)
            else (result_obj.get("artifacts") if isinstance(result_obj.get("artifacts"), list) else [])
        )
        primary = artifacts[0] if artifacts and isinstance(artifacts[0], dict) else {}
        card_record = {
            "screenshot_id": shot.get("id") or shot.get("screenshot_id"),
            "format": req_opts.format,
            "theme": req_opts.theme,
            "url": primary.get("url") or shot.get("url"),
            "expires_at": (
                primary.get("url_expires_at")
                or primary.get("expires_at")
                or shot.get("url_expires_at")
                or shot.get("expires_at")
            ),
            "width": primary.get("width", 1200),
            "height": primary.get("height", 675),
            "bytes": primary.get("bytes"),
            "artifacts": artifacts,
            "timing": shot.get("timing") or {},
            "demo_mode": False,
        }
        store.save_render_card(analysis_id, card_record)
        return JSONResponse(content={"render_card": card_record}, headers=NO_CACHE_HEADERS)

    @app.delete("/api/analyses/{analysis_id}")
    async def delete_analysis(request: Request, analysis_id: str) -> JSONResponse:
        store: AnalysisStore = request.app.state.store
        pipeline: ForensicsPipeline = request.app.state.pipeline
        await pipeline.cancel_analysis(analysis_id)
        deleted = store.delete_analysis(analysis_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
        return JSONResponse(content={"deleted": True, "id": analysis_id}, headers=NO_CACHE_HEADERS)

    @app.post("/api/eval")
    async def eval_endpoint(body: EvalRequest) -> JSONResponse:
        try:
            result = evaluate_financial_math(body.model_dump())
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid eval input: {exc}") from exc
        return JSONResponse(content=result, headers=NO_CACHE_HEADERS)

    @app.get("/favicon.ico")
    async def serve_favicon() -> Response:
        return Response(status_code=204, headers=NO_CACHE_HEADERS)

    @app.get("/")
    async def serve_index() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "index.html",
            media_type="text/html; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/b3iq-ui.css")
    async def serve_ui_kit() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-ui.css",
            media_type="text/css; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/b3iq-controls.css")
    async def b3iq_controls_css() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-controls.css",
            media_type="text/css; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/manrope.woff2")
    async def serve_manrope_font() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "manrope.woff2",
            media_type="font/woff2",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/geist-mono.woff2")
    async def serve_geist_mono_font() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "geist-mono.woff2",
            media_type="font/woff2",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/styles.css")
    async def serve_css() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "styles.css",
            media_type="text/css; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/b3iq-activity.js")
    async def b3iq_activity_js() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-activity.js",
            media_type="application/javascript; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/b3iq-controls.js")
    async def b3iq_controls_js() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-controls.js",
            media_type="application/javascript; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    @app.get("/app.js")
    async def serve_js() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "app.js",
            media_type="application/javascript; charset=utf-8",
            headers=NO_CACHE_HEADERS,
        )

    return app


app = create_app()
