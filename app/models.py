from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

SUPPORTED_CURRENCIES = ("USD", "EUR", "GBP", "JPY")
ALLOWED_FORMS = ("10-K", "10-Q", "8-K", "DEF 14A", "20-F", "S-1")


class AnalysisCreateRequest(BaseModel):
    sample: bool = False
    ticker_or_query: str = Field(..., min_length=1, max_length=100, description="US public company ticker, name, or CIK")
    forms: list[str] = Field(default_factory=lambda: ["10-K", "10-Q", "8-K"])
    currency: Literal["USD", "EUR", "GBP", "JPY"] = "USD"
    run_python_forensics: bool = True

    @field_validator("ticker_or_query")
    @classmethod
    def clean_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("ticker_or_query must not be empty")
        return cleaned

    @field_validator("forms")
    @classmethod
    def clean_forms(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for item in value:
            f = item.strip().upper()
            if f and f not in normalized:
                normalized.append(f)
        return normalized or ["10-K", "10-Q", "8-K"]


class RenderCardRequest(BaseModel):
    format: Literal["png", "webp", "jpeg"] = "png"
    theme: Literal["dark", "light"] = "dark"


class CompanySearchHit(BaseModel):
    cik: int
    name: str
    tickers: str | None = None


class CompanySearchResponse(BaseModel):
    query: str
    total: int
    companies: list[CompanySearchHit]
    demo_mode: bool = False


class EvalRequest(BaseModel):
    task: str
    current: float | None = None
    prior: float | None = None
    numerator: float | None = None
    denominator: float | None = None
    prior_margin_pct: float | None = None
    operating_cash_flow: float | None = None
    capex: float | None = None
    net_income: float | None = None
    revenue_growth_pct: float | None = None
    fcf_margin_pct: float | None = None
    sbc_expense: float | None = None
    revenue: float | None = None
    working_capital: float | None = None
    retained_earnings: float | None = None
    ebit: float | None = None
    book_equity: float | None = None
    total_assets: float | None = None
    total_liabilities: float | None = None
    amount_usd: float | None = None
    fx_rate: float | None = None
    target_currency: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class EvalResponse(BaseModel):
    task: str
    value: float
    label: str
    formula: str
    details: dict[str, Any] = Field(default_factory=dict)
