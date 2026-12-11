from __future__ import annotations

import asyncio
import email.utils
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from app.config import Settings

DEFAULT_ACTION_MAJOR = "1"
RETRYABLE_STATUS_CODES = frozenset({429, 503})
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_BASE_DELAY_S = 0.5
MAX_RETRY_AFTER_S = 5.0
NON_ROUTE_404_CODES = frozenset({
    "action_not_found",
    "pack_not_found",
    "resource_not_found",
    "not_found",
})


class B3IQError(Exception):
    """Structured error raised when a B3IQ gateway call fails."""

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


def _extract_error(response: httpx.Response) -> tuple[str, str, dict[str, Any] | None]:
    try:
        payload = response.json()
    except ValueError:
        text = response.text.strip()
        return f"http_{response.status_code}", (text[:350] or response.reason_phrase), None

    if isinstance(payload, dict):
        pack_err = payload.get("pack_error") if isinstance(payload.get("pack_error"), dict) else None
        err = payload.get("error")
        if isinstance(err, dict):
            code = str(err.get("code") or err.get("type") or f"http_{response.status_code}")
            detail = str(err.get("message") or err.get("detail") or response.reason_phrase)
            if pack_err is None and isinstance(err.get("pack_error"), dict):
                pack_err = err["pack_error"]
            return code, detail, pack_err
        code = str(payload.get("code") or f"http_{response.status_code}")
        detail = str(
            payload.get("detail")
            or payload.get("message")
            or (err if isinstance(err, str) else "")
            or response.reason_phrase
        )
        return code, detail, pack_err
    return f"http_{response.status_code}", str(payload)[:350], None


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    cleaned = header_value.strip()
    if not cleaned:
        return None
    try:
        seconds = float(cleaned)
        return max(0.0, seconds)
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(cleaned)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    delta = (dt - datetime.now(timezone.utc)).total_seconds()
    return max(0.0, delta)


class B3IQClient:
    """Async HTTP client for B3IQ in-sandbox (127.0.0.1:7700) and API-key gateways."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_base_delay_s: float | None = None,
        max_retry_after_s: float = MAX_RETRY_AFTER_S,
    ) -> None:
        self.settings = settings
        self.base_url = settings.b3iq_api_url.rstrip("/")
        self.max_retries = max(0, int(max_retries))
        self.retry_base_delay_s = (
            float(retry_base_delay_s)
            if retry_base_delay_s is not None
            else float(getattr(settings, "retry_base_delay_s", DEFAULT_RETRY_BASE_DELAY_S))
        )
        self.max_retry_after_s = max(0.0, float(max_retry_after_s))
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            transport=transport,
            timeout=httpx.Timeout(settings.request_timeout_s, connect=10.0),
            limits=httpx.Limits(max_connections=24, max_keepalive_connections=12),
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _headers(
        self,
        *,
        content_type: str | None = "application/json",
        for_infer: bool = False,
    ) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if content_type:
            headers["Content-Type"] = content_type
        if self.settings.has_explicit_api_key:
            headers["Authorization"] = f"Bearer {self.settings.b3iq_api_key.strip()}"
        elif for_infer:
            headers["Authorization"] = "Bearer in-sandbox"
        return headers

    def _compute_retry_delay(self, response: httpx.Response, attempt: int) -> float:
        retry_after = _parse_retry_after(response.headers.get("retry-after"))
        if retry_after is not None:
            return max(0.0, min(retry_after, self.max_retry_after_s))
        if self.retry_base_delay_s <= 0:
            return 0.0
        return min(self.retry_base_delay_s * (2**attempt), self.max_retry_after_s)

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        raw_body: bytes | None = None,
        content_type: str | None = "application/json",
        for_infer: bool = False,
        timeout_s: float | None = None,
        max_retries: int | None = None,
    ) -> Any:
        headers = self._headers(content_type=content_type, for_infer=for_infer)
        effective_timeout = timeout_s or self.settings.request_timeout_s
        retries = self.max_retries if max_retries is None else max(0, int(max_retries))

        for attempt in range(retries + 1):
            try:
                response = await self._client.request(
                    method,
                    path,
                    json=json_body if raw_body is None else None,
                    content=raw_body,
                    headers=headers,
                    timeout=effective_timeout,
                )
            except httpx.TimeoutException as exc:
                raise B3IQError(
                    status=504,
                    code="upstream_timeout",
                    detail=f"B3IQ request timed out after {effective_timeout:.0f}s",
                    endpoint=path,
                ) from exc
            except httpx.HTTPError as exc:
                raise B3IQError(
                    status=502,
                    code="upstream_unreachable",
                    detail=f"Could not reach B3IQ gateway at {self.base_url}: {exc}",
                    endpoint=path,
                ) from exc

            if response.status_code in RETRYABLE_STATUS_CODES and attempt < retries:
                delay_s = self._compute_retry_delay(response, attempt)
                await asyncio.sleep(delay_s)
                continue

            if response.status_code >= 400:
                code, detail, pack_err = _extract_error(response)
                raise B3IQError(
                    status=response.status_code,
                    code=code,
                    detail=detail,
                    endpoint=path,
                    pack_error=pack_err,
                )

            if response.status_code == 204 or not response.content:
                return {}
            try:
                return response.json()
            except ValueError:
                return {"raw": response.text}

        # Unreachable because the final attempt either returns or raises.
        return {}

    async def call_action(
        self,
        ref: str,
        input_payload: dict[str, Any] | None = None,
        *,
        timeout_s: float = 40.0,
    ) -> ActionCallResult:
        """Invoke a B3IQ Action Pack via POST /v1/actions/call (falling back to /v1/actions/invoke on route-404)."""
        started = time.perf_counter()
        versioned_ref = normalize_action_ref(ref)
        endpoint = "/v1/actions/call"
        try:
            data = await self._request_json(
                "POST",
                endpoint,
                json_body={"ref": versioned_ref, "input": input_payload or {}},
                timeout_s=timeout_s,
            )
        except B3IQError as exc:
            if exc.status == 404 and exc.code not in NON_ROUTE_404_CODES and not exc.pack_error:
                endpoint = "/v1/actions/invoke"
                data = await self._request_json(
                    "POST",
                    endpoint,
                    json_body={"ref": ref, "input": input_payload or {}},
                    timeout_s=timeout_s,
                )
            else:
                raise

        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if isinstance(data, dict) and "output" in data:
            output = data["output"]
            resolved_ref = str(data.get("ref") or versioned_ref)
            upstream_status = data.get("upstream_status")
        else:
            output = data
            resolved_ref = versioned_ref
            upstream_status = None

        return ActionCallResult(
            ref=ref,
            resolved_ref=resolved_ref,
            output=output,
            duration_ms=duration_ms,
            upstream_status=upstream_status if isinstance(upstream_status, int) else None,
            endpoint=endpoint,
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
        data = await self._request_json(
            "POST",
            "/v1/infer/chat/completions",
            json_body={
                "model": chosen_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            },
            for_infer=True,
            timeout_s=timeout_s,
        )
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        content = ""
        usage: dict[str, Any] = {}
        returned_model = chosen_model
        if isinstance(data, dict):
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg = choices[0].get("message") or {}
                content = str(msg.get("content") or choices[0].get("text") or "")
            if isinstance(data.get("usage"), dict):
                usage = data["usage"]
            if data.get("model"):
                returned_model = str(data["model"])
        return ChatResult(
            content=content.strip(),
            model=returned_model,
            duration_ms=duration_ms,
            usage=usage,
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
        data = await self._request_json(
            "POST",
            "/v1/vision/search",
            json_body=payload,
            timeout_s=timeout_s,
        )
        return data if isinstance(data, dict) else {"results": []}

    async def vision_scrape(
        self,
        url: str,
        *,
        only_main_content: bool = True,
        timeout_s: float = 45.0,
    ) -> dict[str, Any]:
        data = await self._request_json(
            "POST",
            "/v1/vision/scrape",
            json_body={
                "url": url,
                "formats": ["markdown"],
                "only_main_content": only_main_content,
            },
            timeout_s=timeout_s,
        )
        return data if isinstance(data, dict) else {}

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
        payload = {
            "template": "code-interpreter",
            "vcpu": vcpu,
            "memory_mib": memory_mib,
            "timeout_s": self.settings.sandbox_timeout_s,
            "on_idle": "stop",
            "egress": {"mode": "deny"},
            "metadata": tags,
        }
        data = await self._request_json(
            "POST",
            "/v1/sandboxes",
            json_body=payload,
            timeout_s=60.0,
        )
        return data if isinstance(data, dict) else {}

    async def write_sandbox_file(self, sandbox_id: str, path: str, content: str | bytes) -> None:
        qs = urlencode({"path": path, "mkdir": "1"})
        raw = content.encode("utf-8") if isinstance(content, str) else content
        await self._request_json(
            "PUT",
            f"/v1/sandboxes/{quote(sandbox_id, safe='')}/files?{qs}",
            raw_body=raw,
            content_type="application/octet-stream",
            timeout_s=35.0,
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
        data = await self._request_json(
            "POST",
            f"/v1/sandboxes/{quote(sandbox_id, safe='')}/run_code",
            json_body={
                "code": code,
                "language": language,
                "timeout_ms": clamped_ms,
            },
            timeout_s=(clamped_ms / 1000.0) + 15.0,
        )
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if not isinstance(data, dict):
            data = {}
        return CodeRunResult(
            stdout=str(data.get("stdout") or ""),
            stderr=str(data.get("stderr") or ""),
            results=data.get("results") if isinstance(data.get("results"), list) else [],
            error=data.get("error") if isinstance(data.get("error"), dict) else None,
            duration_ms=duration_ms,
        )

    async def delete_sandbox(self, sandbox_id: str) -> None:
        await self._request_json(
            "DELETE",
            f"/v1/sandboxes/{quote(sandbox_id, safe='')}",
            timeout_s=15.0,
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
        data = await self._request_json(
            "POST",
            "/v1/render/screenshots",
            json_body=payload,
            timeout_s=60.0,
        )
        return data if isinstance(data, dict) else {}
