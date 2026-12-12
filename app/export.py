from __future__ import annotations

from typing import Any

from app.quant_math import format_compact_money


def _pct(val: float | None, *, signed: bool = False) -> str:
    if val is None:
        return "N/A"
    return f"{val:+.2f}%" if signed else f"{val:.2f}%"


def _search_count(shift: dict[str, Any], period: str) -> str:
    search = shift.get(f"{period}_search") or {}
    if search.get("status") == "lower_bound":
        return f"≥{search['minimum']}"
    count = shift.get(f"{period}_12m_hits")
    return str(count) if count is not None else "Unknown"


def render_markdown_export(analysis: dict[str, Any]) -> str:
    """Export an institutional SEC forensics tear sheet as clean GitHub-flavored Markdown."""
    payload = analysis.get("payload") or {}
    company = payload.get("company") or {}
    kpis = payload.get("kpis") or {}
    periods = payload.get("periods") or []
    flags = payload.get("red_flags") or []
    risk_shifts = payload.get("risk_shifts") or []
    filings = payload.get("filings") or []
    memo = payload.get("memo") or {}
    fx = payload.get("fx") or {}
    audit = payload.get("audit_log") or {}

    ticker = company.get("ticker") or analysis.get("ticker") or "UNKNOWN"
    name = company.get("name") or analysis.get("company_name") or ticker
    cik = company.get("cik") or analysis.get("cik") or "N/A"
    cur = kpis.get("currency") or analysis.get("currency") or "USD"
    verdict = memo.get("verdict") or analysis.get("verdict") or "N/A"

    lines: list[str] = [
        f"# SEC Forensics Tear Sheet: {name} ({ticker})",
        "",
        *(["> Offline sample. Figures and disclosures are illustrative.", ""] if payload.get("demo_mode") else []),
        f"- **CIK:** `{cik}`",
        f"- **Industry (SIC):** {company.get('sic') or 'N/A'} — {company.get('sic_description') or 'N/A'}",
        f"- **Filer Category:** {company.get('category') or 'N/A'} | **Fiscal Year End:** `{company.get('fiscal_year_end') or 'N/A'}`",
        f"- **Forensic Verdict:** `{verdict}`",
        f"- **Reporting Currency:** `{cur}`"
        + (
            f" (ECB reference rate `1 USD = {fx.get('rate'):.4f} {cur}` as of `{fx.get('date')}`)"
            if cur != "USD" and fx.get("rate")
            else " (Native SEC EDGAR USD)"
        ),
        f"- **Analysis ID:** `{analysis.get('id')}` | **Completed:** `{analysis.get('completed_at') or analysis.get('updated_at')}`",
        "",
        "## Verified Headline KPIs",
        "",
        "| Metric | Value | Basis / Detail |",
        "| --- | ---: | --- |",
        f"| Revenue | {format_compact_money(kpis.get('revenue_display'), cur)} | {kpis.get('period_basis') or 'Latest FY'} |",
        f"| YoY Revenue Growth | {_pct(kpis.get('yoy_revenue_growth_pct'), signed=True)} | Annual XBRL |",
        f"| Gross Margin | {_pct(kpis.get('gross_margin_pct'))} | Latest FY |",
        f"| Operating Margin | {_pct(kpis.get('operating_margin_pct'))} | YoY Delta: {kpis.get('yoy_op_margin_bps') if kpis.get('yoy_op_margin_bps') is not None else 'N/A'} bps |",
        f"| Net Margin | {_pct(kpis.get('net_margin_pct'))} | Latest FY |",
        f"| Free Cash Flow | {format_compact_money(kpis.get('fcf_display'), cur)} | FCF Margin: {_pct(kpis.get('fcf_margin_pct'))} |",
        f"| FCF Conversion | {_pct(kpis.get('fcf_conversion_pct'))} | FCF / Net Income |",
        f"| SBC % of Revenue | {_pct(kpis.get('sbc_pct_revenue'))} | YoY Share Dilution: {_pct(kpis.get('yoy_share_dilution_pct'), signed=True)} |",
        f"| Cash & Equivalents | {format_compact_money(kpis.get('cash_display'), cur)} | Cash / Assets: {_pct(kpis.get('cash_to_assets_pct'))} |",
        f"| Rule-of-40 | {kpis.get('rule_of_40') if kpis.get('rule_of_40') is not None else 'N/A'} | Rev Growth + {kpis.get('rule_of_40_basis') or 'Margin'} |",
        f"| Altman Z''-Score | {kpis.get('altman_z_double_prime') if kpis.get('altman_z_double_prime') is not None else 'N/A'} | {kpis.get('altman_zone') or 'not_applicable'} |",
        "",
    ]

    if periods:
        lines.extend(
            [
                f"## Multi-Period XBRL Financial Table ({cur})",
                "",
                "| Period | Period End | Revenue | YoY % | Gross % | Op % | Net % | FCF | SBC % | Cash |",
                "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for p in periods:
            lines.append(
                f"| {p.get('label')} | {p.get('period_end')} | "
                f"{format_compact_money(p.get('revenue_display'), cur)} | "
                f"{_pct(p.get('yoy_revenue_growth_pct'), signed=True)} | "
                f"{_pct(p.get('gross_margin_pct'))} | "
                f"{_pct(p.get('operating_margin_pct'))} | "
                f"{_pct(p.get('net_margin_pct'))} | "
                f"{format_compact_money(p.get('fcf_display'), cur)} | "
                f"{_pct(p.get('sbc_pct_revenue'))} | "
                f"{format_compact_money(p.get('cash_display'), cur)} |"
            )
        lines.append("")

    if flags:
        lines.extend(["## Red-Flag & Earnings Quality Checklist", ""])
        for fl in flags:
            sev = str(fl.get("severity") or "info").upper()
            lines.append(
                f"- **[{sev}] {fl.get('category', 'Forensics')} — {fl.get('title', '')}**: "
                f"{fl.get('evidence', '')} (`{fl.get('metric_ref', '')}`)"
            )
        lines.append("")

    if risk_shifts:
        lines.extend(
            [
                "## EDGAR full-text matches",
                "",
                "Only exact totals from both periods are compared. Zero means no matches for this search.",
                "",
                "| Topic | Recent 12m | Prior 12m | Change | Sample filing |",
                "| --- | ---: | ---: | --- | --- |",
            ]
        )
        changes = {"new": "Recent only", "escalated": "More", "reduced": "Fewer", "unchanged": "Same"}
        for shift in risk_shifts:
            recent = _search_count(shift, "recent")
            prior = _search_count(shift, "prior")
            change = changes.get(shift.get("direction"), "Incomplete") if recent.isdigit() and prior.isdigit() else "Incomplete"
            sample = shift.get("filing_ref") or "—"
            if shift.get("index_url"):
                sample = f"[{sample}]({shift['index_url']})"
            lines.append(f"| {shift.get('topic')} | {recent} | {prior} | {change} | {sample} |")
        lines.append("")
        for shift in risk_shifts:
            if shift.get("query"):
                lines.append(f"- **{shift['topic']}** `{shift['query']}`")
            for period in ("recent", "prior"):
                search = shift.get(f"{period}_search")
                if not search:
                    continue
                status = {"exact": "Exact total", "lower_bound": "Minimum only"}.get(search["status"], "Unknown")
                lines.append(f"  - {period.title()} · {search['start_date']} to {search['end_date']} · {status}")
        lines.append("")

    if memo.get("markdown"):
        lines.extend(["## Institutional Forensics Memo", "", str(memo["markdown"]), ""])

    if filings:
        lines.extend(
            [
                "## Primary SEC EDGAR Filings",
                "",
                "| Form | Filing Date | Period Ending | Accession Number | Index |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for f in filings[:10]:
            url = f.get("index_url")
            link = f"[EDGAR Index]({url})" if url else "N/A"
            lines.append(
                f"| {f.get('form')} | {f.get('filing_date')} | {f.get('period_ending') or '-'} | "
                f"`{f.get('accession_number') or '-'}` | {link} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Python Verification Audit",
            "",
            f"- **Execution Mode:** `{audit.get('execution_mode', 'unknown')}`",
            f"- **Isolated Sandbox ID:** `{audit.get('sandbox_id') or 'none'}` (`egress: {audit.get('egress_policy', 'n/a')}`)",
            f"- **Sandbox Cleaned Up:** `{audit.get('sandbox_deleted', False)}`",
            "",
            "```text",
            str(audit.get("stdout") or "(no stdout recorded)"),
            "```",
            "",
        ]
    )

    return "\n".join(lines)
