from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "b3-sec-analyst"
APP_VERSION = "1.0.0"

PLACEHOLDER_API_KEYS = frozenset({
    "in-sandbox",
    "your-b3iq-api-key-here",
    "your-api-key-here",
    "your_api_key",
    "your-api-key",
    "replace-me",
    "replace_me",
    "changeme",
    "change-me",
    "placeholder",
    "none",
    "null",
    "dummy",
    "xxx",
    "todo",
})


def is_placeholder_api_key(raw: str | None) -> bool:
    cleaned = (raw or "").strip().lower()
    if not cleaned:
        return True
    if cleaned in PLACEHOLDER_API_KEYS:
        return True
    if cleaned.startswith("your-") or cleaned.startswith("replace-"):
        return True
    if cleaned.startswith("<") and cleaned.endswith(">"):
        return True
    return False


def _resolve_api_key() -> str:
    for env_name in ("B3IQ_API_KEY", "B3OS_API_KEY"):
        candidate = os.getenv(env_name, "").strip()
        if candidate and not is_placeholder_api_key(candidate):
            return candidate
    return ""


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_version: str
    b3iq_api_url: str
    b3iq_api_key: str
    b3iq_model: str
    data_dir: Path
    demo_mode: bool
    sandbox_id: str | None
    request_timeout_s: float
    sandbox_timeout_s: int
    retry_base_delay_s: float = 0.5

    @property
    def db_path(self) -> Path:
        return self.data_dir / "sec_analyst.db"

    @property
    def has_explicit_api_key(self) -> bool:
        return not is_placeholder_api_key(self.b3iq_api_key)

    @classmethod
    def from_env(cls) -> Settings:
        raw_data_dir = os.getenv("DATA_DIR", "./data").strip() or "./data"
        raw_api_url = (
            os.getenv("B3IQ_API_URL")
            or os.getenv("B3OS_API_URL")
            or "http://127.0.0.1:7700"
        )
        return cls(
            app_name=APP_NAME,
            app_version=APP_VERSION,
            b3iq_api_url=raw_api_url.strip().rstrip("/"),
            b3iq_api_key=_resolve_api_key(),
            b3iq_model=os.getenv("B3IQ_MODEL", "b3os/default").strip() or "b3os/default",
            data_dir=Path(raw_data_dir),
            demo_mode=_parse_bool(os.getenv("DEMO_MODE"), default=False),
            sandbox_id=(
                os.getenv("B3IQ_SANDBOX_ID")
                or os.getenv("B3OS_SANDBOX_ID")
                or None
            ),
            request_timeout_s=float(os.getenv("B3IQ_TIMEOUT_S", "65")),
            sandbox_timeout_s=int(os.getenv("QUANT_SANDBOX_TIMEOUT_S", "180")),
            retry_base_delay_s=float(os.getenv("B3IQ_RETRY_BASE_DELAY_S", "0.5")),
        )
