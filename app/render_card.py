from __future__ import annotations

from html import escape
from typing import Any

from app.quant_math import format_compact_money


def _fmt_pct(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return "N/A"
    return f"{value:+.1f}%" if signed else f"{value:.1f}%"


def build_tear_sheet_card_html(analysis: dict[str, Any], *, theme: str = "dark") -> str:
    """Build a self-contained 1200x675 HTML tear-sheet card with zero external assets for B3IQ Render."""
    payload = analysis.get("payload") or {}
    company = payload.get("company") or {}
    kpis = payload.get("kpis") or {}
    memo = payload.get("memo") or {}
    flags = payload.get("red_flags") or []
    audit = payload.get("audit_log") or {}
    svg_chart = str(payload.get("svg_chart") or "")

    ticker = str(company.get("ticker") or analysis.get("ticker") or "N/A")
    name = str(company.get("name") or analysis.get("company_name") or ticker)
    cik = company.get("cik") or analysis.get("cik") or ""
    sic_desc = str(company.get("sic_description") or "SEC Reporting Issuer")
    cur = str(kpis.get("currency") or analysis.get("currency") or "USD")
    verdict = str(memo.get("verdict") or analysis.get("verdict") or "WATCH")
    summary = str(memo.get("executive_summary") or analysis.get("executive_summary") or "")[:260]

    is_light = theme == "light"
    bg = "#f4f6fb" if is_light else "#0b0f1e"
    surface = "#ffffff" if is_light else "#11172f"
    border = "#d5dce9" if is_light else "#222d52"
    text_primary = "#11172f" if is_light else "#eceef5"
    text_muted = "#59627e" if is_light else "#9496a8"

    verdict_colors = {
        "CLEAN": ("#30b878", "rgba(48, 184, 120, 0.14)"),
        "WATCH": ("#d89b38", "rgba(216, 155, 56, 0.16)"),
        "ELEVATED_RISK": ("#e25563", "rgba(226, 85, 99, 0.16)"),
    }
    v_fg, v_bg = verdict_colors.get(verdict, ("#7b9aff", "rgba(36, 80, 255, 0.16)"))

    kpi_cards = [
        ("REVENUE", format_compact_money(kpis.get("revenue_display"), cur), str(kpis.get("period_basis") or "")),
        ("YOY GROWTH", _fmt_pct(kpis.get("yoy_revenue_growth_pct"), signed=True), "Annual YoY"),
        ("OP MARGIN", _fmt_pct(kpis.get("operating_margin_pct")), f"Net {_fmt_pct(kpis.get('net_margin_pct'))}"),
        ("FCF CONVERSION", _fmt_pct(kpis.get("fcf_conversion_pct")), f"Rule-of-40 {kpis.get('rule_of_40') or 'N/A'}"),
        ("CASH POSITION", format_compact_money(kpis.get("cash_display"), cur), f"Altman Z'' {kpis.get('altman_z_double_prime') or 'N/A'}"),
    ]

    kpi_html = "".join(
        f"""
        <div style="background:{surface};border:1px solid {border};border-radius:8px;padding:12px 14px;">
          <div style="font:600 10px/1.2 ui-monospace,Menlo,monospace;letter-spacing:0.08em;color:{text_muted};">{escape(label)}</div>
          <div style="font:700 22px/1.25 ui-monospace,Menlo,monospace;color:{text_primary};margin-top:6px;">{escape(val)}</div>
          <div style="font:500 11px/1.2 ui-monospace,Menlo,monospace;color:{text_muted};margin-top:4px;">{escape(sub)}</div>
        </div>
        """
        for label, val, sub in kpi_cards
    )

    flag_items = ""
    for fl in flags[:3]:
        sev = str(fl.get("severity") or "info").upper()
        sev_col = {"HIGH": "#e25563", "MEDIUM": "#d89b38", "LOW": "#7b9aff"}.get(sev, "#30b878")
        flag_items += f"""
        <li style="margin:0 0 10px 0;padding:10px 12px;background:{bg};border:1px solid {border};border-left:3px solid {sev_col};border-radius:6px;list-style:none;">
          <div style="font:700 11px/1.2 ui-monospace,Menlo,monospace;color:{sev_col};letter-spacing:0.06em;">{escape(sev)} · {escape(str(fl.get('category') or ''))}</div>
          <div style="font:600 13px/1.35 ui-sans-serif,system-ui,sans-serif;color:{text_primary};margin-top:3px;">{escape(str(fl.get('title') or ''))}</div>
        </li>
        """

    verified_badge = (
        f"PYTHON SANDBOX VERIFIED · {audit.get('sandbox_id', 'code-interpreter')}"
        if audit.get("verified_in_sandbox")
        else (
            "LOCAL PYTHON FALLBACK · SANDBOX CONCURRENCY LIMIT"
            if audit.get("execution_mode") == "local_fallback"
            or audit.get("verification_mode") == "sandbox_concurrency_limited"
            else f"DETERMINISTIC PYTHON · {audit.get('execution_mode', 'verified')}"
        )
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    width: 1200px;
    height: 675px;
    background: {bg};
    color: {text_primary};
    font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    padding: 28px 34px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  svg.forensics-chart {{ width: 100%; height: 100%; display: block; }}
</style>
</head>
<body>
  <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid {border};padding-bottom:16px;">
    <div>
      <div style="display:flex;align-items:center;gap:10px;">
        <span style="display:inline-block;background:#2450ff;color:#fff;font:700 13px/1 ui-monospace,Menlo,monospace;padding:5px 9px;border-radius:4px;">{escape(ticker)}</span>
        <span style="font:700 24px/1.15 ui-sans-serif,system-ui,sans-serif;letter-spacing:-0.02em;">{escape(name)}</span>
      </div>
      <div style="font:500 12px/1.4 ui-monospace,Menlo,monospace;color:{text_muted};margin-top:6px;">
        CIK {escape(str(cik))} · {escape(sic_desc)} · Currency {escape(cur)}
      </div>
    </div>
    <div style="text-align:right;">
      <div style="display:inline-block;background:{v_bg};color:{v_fg};border:1px solid {v_fg};font:700 12px/1 ui-monospace,Menlo,monospace;padding:6px 12px;border-radius:999px;letter-spacing:0.08em;">
        FORENSIC VERDICT: {escape(verdict.replace('_', ' '))}
      </div>
      <div style="font:500 11px/1.4 ui-monospace,Menlo,monospace;color:{text_muted};margin-top:7px;">
        SEC Analyst · {"Offline sample" if payload.get("demo_mode") else "SEC EDGAR XBRL"}
      </div>
    </div>
  </div>

  <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:16px 0;">
    {kpi_html}
  </div>

  <div style="display:grid;grid-template-columns:1.55fr 1fr;gap:18px;flex:1;min-height:0;">
    <div style="background:{surface};border:1px solid {border};border-radius:10px;padding:12px;display:flex;align-items:center;justify-content:center;">
      {svg_chart}
    </div>
    <div style="background:{surface};border:1px solid {border};border-radius:10px;padding:14px 16px;display:flex;flex-direction:column;justify-content:space-between;">
      <div>
        <div style="font:700 11px/1.2 ui-monospace,Menlo,monospace;letter-spacing:0.08em;color:{text_muted};margin-bottom:8px;">EXECUTIVE BRIEF</div>
        <p style="margin:0 0 12px 0;font:400 13px/1.45 ui-sans-serif,system-ui,sans-serif;color:{text_primary};">{escape(summary)}</p>
        <div style="font:700 11px/1.2 ui-monospace,Menlo,monospace;letter-spacing:0.08em;color:{text_muted};margin-bottom:8px;">KEY FORENSIC SIGNALS</div>
        <ul style="margin:0;padding:0;">{flag_items}</ul>
      </div>
    </div>
  </div>

  <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid {border};padding-top:10px;margin-top:14px;font:500 11px/1 ui-monospace,Menlo,monospace;color:{text_muted};">
    <span>{escape(verified_badge)}</span>
    <span>{"Illustrative figures and disclosures" if payload.get("demo_mode") else "B3IQ · SEC Analyst"}</span>
  </div>
</body>
</html>
"""
