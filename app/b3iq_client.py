from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, TypeVar

import b3iq
from b3iq import AsyncB3IQ

from app.config import Settings

DEFAULT_ACTION_MAJOR = "1"
DEFAULT_MAX_RETRIES = 3

T = TypeVar("T")


class B3IQError(Exception):
    """A failed B3IQ call, or a result the analyst cannot use, in the shape the API and the UI report."""

    def __init__(
        self,
        *,
        status: int,
        code: str,
        detail: str,
        endpoint: str,
        pack_error: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"{code} ({status}) on {endpoint}: {detail}")
        self.status = status
        self.code = code
        self.detail = detail
        self.endpoint = endpoint
        self.pack_error = pack_error

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": self.status,
            "code": self.code,
            "detail": self.detail,
            "endpoint": self.endpoint,
        }
        if self.pack_error:
            payload["pack_error"] = self.pack_error
        return payload


@dataclass
class ActionCallResult:
    ref: str
    resolved_ref: str
    output: Any
    duration_ms: float
    upstream_status: int | None = None
    endpoint: str = "/v1/actions/call"


@dataclass
class ChatResult:
    content: str
    model: str
    duration_ms: float
    usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class CodeRunResult:
    stdout: str
    stderr: str
    results: list[dict[str, Any]]
    error: dict[str, Any] | None
    duration_ms: float


def normalize_action_ref(ref: str) -> str:
    cleaned = ref.strip()
    if "@" in cleaned:
        return cleaned
    return f"{cleaned}@{DEFAULT_ACTION_MAJOR}"


class B3IQClient:
    """What the analyst needs from B3IQ, called through the `b3iq` SDK."""

    def __init__(self, settings: Settings, *, sdk: AsyncB3IQ | None = None) -> None:
        self.settings = settings
        # With no options the SDK finds its own way: inside the deployed service it calls the API with no key
        # (the service's `uses:` grant in b3iq.yaml decides what it may call), and on a developer's machine it
        # uses B3IQ_API_KEY.
        self._b3iq = sdk or AsyncB3IQ(timeout=settings.request_timeout_s, max_retries=DEFAULT_MAX_RETRIES)

    async def close(self) -> None:
        await self._b3iq.aclose()

    async def _call(self, endpoint: str, request: Awaitable[T]) -> T:
        """Await one SDK call, reporting a failure as the app's own `B3IQError`."""
        try:
            return await request
        except b3iq.B3IQTimeoutError as exc:
            raise B3IQError(status=504, code="upstream_timeout", detail=exc.detail, endpoint=endpoint) from exc
        except b3iq.B3IQConnectionError as exc:
            raise B3IQError(status=502, code="upstream_unreachable", detail=exc.detail, endpoint=endpoint) from exc
        except b3iq.B3IQError as exc:
            problem = exc.problem if isinstance(exc.problem, dict) else {}
            nested = problem.get("error") if isinstance(problem.get("error"), dict) else {}
            pack_error = problem.get("pack_error") or nested.get("pack_error")
            raise B3IQError(
                status=exc.status or 502,
                code=exc.code,
                detail=exc.detail,
                endpoint=endpoint,
                pack_error=pack_error if isinstance(pack_error, dict) else None,
            ) from exc

    async def call_action(
        self,
        ref: str,
        input_payload: dict[str, Any] | None = None,
        *,
        timeout_s: float = 40.0,
    ) -> ActionCallResult:
        """Call an action of a B3IQ pack, such as `io.b3os/sec-edgar/company-facts`."""
        started = time.perf_counter()
        versioned_ref = normalize_action_ref(ref)
        data = await self._call(
            "/v1/actions/call",
            self._b3iq.actions.call({"ref": versioned_ref, "input": input_payload or {}}, timeout=timeout_s),
        )
        upstream_status = data.get("upstream_status")
        return ActionCallResult(
            ref=ref,
            resolved_ref=str(data.get("ref") or versioned_ref),
            output=data.get("output"),
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
            upstream_status=upstream_status if isinstance(upstream_status, int) else None,
        )

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.15,
        max_tokens: int = 2400,
        timeout_s: float = 110.0,
    ) -> ChatResult:
        started = time.perf_counter()
        chosen_model = model or self.settings.b3iq_model
        data = await self._call(
            "/v1/infer/chat/completions",
            self._b3iq.infer.create_chat_completion(
                {
                    "model": chosen_model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=timeout_s,
            ),
        )
        choices = data.get("choices") or []
        content = (choices[0].get("message") or {}).get("content") if choices else ""
        return ChatResult(
            content=str(content or "").strip(),
            model=str(data.get("model") or chosen_model),
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
            usage=dict(data.get("usage") or {}),
        )

    async def vision_search(
        self,
        query: str,
        *,
        limit: int = 5,
        freshness: str | None = "year",
        timeout_s: float = 35.0,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query, "limit": max(1, min(15, limit))}
        if freshness in {"day", "week", "month", "year"}:
            payload["freshness"] = freshness
        return dict(
            await self._call("/v1/vision/search", self._b3iq.vision.search(payload, timeout=timeout_s))
        )

    async def vision_scrape(
        self,
        url: str,
        *,
        only_main_content: bool = True,
        timeout_s: float = 45.0,
    ) -> dict[str, Any]:
        page = await self._call(
            "/v1/vision/scrape",
            self._b3iq.vision.scrape(
                {"url": url, "formats": ["markdown"], "only_main_content": only_main_content},
                timeout=timeout_s,
            ),
        )
        return dict(page)

    async def create_quant_sandbox(
        self,
        *,
        vcpu: int = 1,
        memory_mib: int = 1024,
        metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Spawn an isolated code-interpreter hands sandbox: egress deny, no grant, no secrets."""
        tags: dict[str, str] = {
            "b3os.item": "sandbox/quant",
            "b3os.app": "sec-analyst",
        }
        if self.settings.sandbox_id:
            tags["head"] = self.settings.sandbox_id
        if metadata:
            tags.update(metadata)
        sandbox = await self._call(
            "/v1/sandboxes",
            self._b3iq.sandboxes.create_sandbox(
                {
                    "template": "code-interpreter",
                    "vcpu": vcpu,
                    "memory_mib": memory_mib,
                    "timeout_s": self.settings.sandbox_timeout_s,
                    "on_idle": "stop",
                    "egress": {"mode": "deny"},
                    "metadata": tags,
                },
                timeout=60.0,
            ),
        )
        return dict(sandbox)

    async def write_sandbox_file(self, sandbox_id: str, path: str, content: str | bytes) -> None:
        await self._call(
            f"/v1/sandboxes/{sandbox_id}/files",
            self._b3iq.sandboxes.write_file(sandbox_id, content, path=path, mkdir=True, timeout=35.0),
        )

    async def run_sandbox_code(
        self,
        sandbox_id: str,
        code: str,
        *,
        language: str = "python",
        timeout_ms: int = 30_000,
    ) -> CodeRunResult:
        started = time.perf_counter()
        clamped_ms = max(1000, min(60_000, timeout_ms))
        data = await self._call(
            f"/v1/sandboxes/{sandbox_id}/run_code",
            self._b3iq.sandboxes.run_code(
                sandbox_id,
                {"code": code, "language": language, "timeout_ms": clamped_ms},
                timeout=(clamped_ms / 1000.0) + 15.0,
            ),
        )
        error = data.get("error")
        return CodeRunResult(
            stdout=str(data.get("stdout") or ""),
            stderr=str(data.get("stderr") or ""),
            results=list(data.get("results") or []),
            error=dict(error) if isinstance(error, dict) else None,
            duration_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )

    async def delete_sandbox(self, sandbox_id: str) -> None:
        await self._call(
            f"/v1/sandboxes/{sandbox_id}",
            self._b3iq.sandboxes.delete_sandbox(sandbox_id, timeout=15.0),
        )

    async def render_screenshot(
        self,
        html_doc: str,
        *,
        width: int = 1200,
        height: int = 675,
        dpr: int = 2,
        fmt: str = "png",
        theme: str = "dark",
        style: dict[str, Any] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "html": html_doc,
            "viewport": {"width": width, "height": height},
            "dpr": dpr,
            "format": fmt,
            "theme": theme,
            "style": style if style is not None else {"background": "auto", "frame": "browser"},
        }
        if metadata:
            payload["metadata"] = metadata
        shot = await self._call(
            "/v1/render/screenshots",
            self._b3iq.render.create_screenshot(payload, timeout=60.0),
        )
        return dict(shot)
