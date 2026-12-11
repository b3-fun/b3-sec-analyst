from __future__ import annotations

import inspect
import json
import math
from datetime import date
from html import escape as html_escape
from typing import Any

JSON_START_MARKER = "<<<FORENSICS_JSON_START>>>"
JSON_END_MARKER = "<<<FORENSICS_JSON_END>>>"

CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
}

DURATION_METRICS = (
    "revenue",
    "gross_profit",
    "cost_of_revenue",
    "operating_income",
    "net_income",
    "operating_cash_flow",
    "capex",
    "sbc",
)

INSTANT_METRICS = (
    "cash",
    "assets",
    "liabilities",
    "long_term_debt",
    "current_assets",
    "current_liabilities",
    "retained_earnings",
    "equity",
    "shares_diluted",
)


def parse_iso_date(raw: str | None) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def safe_pct(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round((numerator / denominator) * 100.0, 2)


def safe_yoy(current: float | None, prior: float | None) -> float | None:
    if current is None or prior is None or prior == 0:
        return None
    return round(((current - prior) / abs(prior)) * 100.0, 2)


def compute_altman_z_double_prime(
    *,
    working_capital: float | None,
    retained_earnings: float | None,
    ebit: float | None,
    book_equity: float | None,
    total_assets: float | None,
    total_liabilities: float | None,
) -> tuple[float | None, str]:
    """Altman Z''-score for non-manufacturing / general public corporates."""
    if (
        working_capital is None
        or retained_earnings is None
        or ebit is None
        or book_equity is None
        or total_assets is None
        or total_liabilities is None
        or total_assets <= 0
        or total_liabilities <= 0
    ):
        return None, "not_applicable"

    x1 = working_capital / total_assets
    x2 = retained_earnings / total_assets
    x3 = ebit / total_assets
    x4 = book_equity / total_liabilities
    score = round(6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4, 2)
    if score > 2.6:
        zone = "safe_zone"
    elif score >= 1.1:
        zone = "grey_zone"
    else:
        zone = "distress_zone"
    return score, zone


def format_compact_money(value: float | None, currency: str = "USD") -> str:
    if value is None:
        return "N/A"
    sym = CURRENCY_SYMBOLS.get(currency, "$")
    sign = "-" if value < 0 else ""
    av = abs(value)
    if av >= 1e12:
        return f"{sign}{sym}{av / 1e12:.2f}T"
    if av >= 1e9:
        return f"{sign}{sym}{av / 1e9:.2f}B"
    if av >= 1e6:
        return f"{sign}{sym}{av / 1e6:.1f}M"
    if av >= 1e3:
        return f"{sign}{sym}{av / 1e3:.1f}K"
    return f"{sign}{sym}{av:,.0f}"


def _nice_axis_step(min_max: float, ticks: int = 4) -> float:
    """Compute a clean 'nice number' step (1, 2, 2.5, 5, 10 × 10^n) so ticks * step >= min_max."""
    if min_max <= 0 or ticks <= 0:
        return 1.0
    raw_step = min_max / ticks
    exp = math.floor(math.log10(raw_step))
    base = 10.0**exp
    scaled = raw_step / base
    for mult in (1.0, 2.0, 2.5, 5.0, 10.0):
        if scaled <= mult + 1e-9:
            return mult * base
    return 10.0 * base


def format_axis_money(value: float, currency: str = "USD") -> str:
    """Format rounded Y-axis currency ticks cleanly without trailing decimals (e.g. $0, $200B, $2.5B)."""
    sym = CURRENCY_SYMBOLS.get(currency, "$")
    if abs(value) < 1e-9:
        return f"{sym}0"
    sign = "-" if value < 0 else ""
    av = abs(value)
    for threshold, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if av >= threshold - 1e-6:
            scaled = av / threshold
            if abs(scaled - round(scaled)) < 1e-6:
                return f"{sign}{sym}{round(scaled):d}{suffix}"
            txt = f"{scaled:.2f}".rstrip("0").rstrip(".")
            return f"{sign}{sym}{txt}{suffix}"
    return f"{sign}{sym}{av:,.0f}"


def normalize_duration_facts(
    facts: list[dict[str, Any]],
    metric_name: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Split XBRL duration facts into deduplicated annual and quarterly series plus restatements."""
    annual_by_end: dict[str, list[dict[str, Any]]] = {}
    quarterly_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for item in facts:
        if not isinstance(item, dict):
            continue
        val = item.get("value")
        if val is None or isinstance(val, bool):
            continue
        try:
            num_val = float(val)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(num_val):
            continue

        start_d = parse_iso_date(item.get("start"))
        end_d = parse_iso_date(item.get("end"))
        if end_d is None:
            continue

        form = str(item.get("form") or "").upper()
        fp = str(item.get("fiscal_period") or "").upper()
        filed = str(item.get("filed") or "")
        entry = {
            "start": start_d.isoformat() if start_d else None,
            "end": end_d.isoformat(),
            "value": num_val,
            "fiscal_year": item.get("fiscal_year"),
            "fiscal_period": fp or None,
            "form": form or None,
            "filed": filed,
            "frame": item.get("frame"),
            "accession_number": item.get("accession_number"),
        }

        if start_d is not None:
            days = (end_d - start_d).days
            if 300 <= days <= 400 or (fp == "FY" and days >= 270 and form.startswith("10-K")):
                annual_by_end.setdefault(end_d.isoformat(), []).append(entry)
            elif 60 <= days <= 115:
                quarterly_by_key.setdefault((start_d.isoformat(), end_d.isoformat()), []).append(entry)
        elif fp == "FY" or form.startswith("10-K"):
            annual_by_end.setdefault(end_d.isoformat(), []).append(entry)

    restatements: list[dict[str, Any]] = []
    annual: list[dict[str, Any]] = []
    for end_key, group in annual_by_end.items():
        ordered = sorted(group, key=lambda x: (x["filed"], 1 if (x["form"] or "").endswith("/A") else 0))
        latest = ordered[-1]
        earliest = ordered[0]
        if len(ordered) > 1 and earliest["value"] != 0:
            delta = latest["value"] - earliest["value"]
            pct = abs(delta / earliest["value"]) * 100.0
            if pct >= 0.5 and abs(delta) >= 1_000_000:
                restatements.append(
                    {
                        "metric": metric_name,
                        "period_end": end_key,
                        "original_value": earliest["value"],
                        "revised_value": latest["value"],
                        "delta": round(delta, 2),
                        "delta_pct": round((delta / abs(earliest["value"])) * 100.0, 2),
                        "original_filed": earliest["filed"],
                        "revised_filed": latest["filed"],
                        "original_accession": earliest.get("accession_number"),
                        "revised_accession": latest.get("accession_number"),
                    }
                )
        annual.append(latest)

    quarterly: list[dict[str, Any]] = []
    for _, group in quarterly_by_key.items():
        ordered = sorted(group, key=lambda x: (x["filed"], 1 if (x["form"] or "").endswith("/A") else 0))
        quarterly.append(ordered[-1])

    annual.sort(key=lambda x: x["end"])
    quarterly.sort(key=lambda x: x["end"])
    return annual[-8:], quarterly[-12:], restatements


def normalize_instant_facts(facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate XBRL balance-sheet instant facts by period end, keeping latest filing."""
    by_end: dict[str, list[dict[str, Any]]] = {}
    for item in facts:
        if not isinstance(item, dict):
            continue
        val = item.get("value")
        if val is None or isinstance(val, bool):
            continue
        try:
            num_val = float(val)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(num_val):
            continue
        end_d = parse_iso_date(item.get("end"))
        if end_d is None:
            continue
        by_end.setdefault(end_d.isoformat(), []).append(
            {
                "end": end_d.isoformat(),
                "value": num_val,
                "fiscal_year": item.get("fiscal_year"),
                "fiscal_period": item.get("fiscal_period"),
                "form": item.get("form"),
                "filed": str(item.get("filed") or ""),
                "frame": item.get("frame"),
                "accession_number": item.get("accession_number"),
            }
        )
    deduped = [
        sorted(group, key=lambda x: (x["filed"], 1 if str(x.get("form") or "").endswith("/A") else 0))[-1]
        for group in by_end.values()
    ]
    deduped.sort(key=lambda x: x["end"])
    return deduped[-10:]


def _match_instant_for_end(series: list[dict[str, Any]], target_end: str) -> float | None:
    if not series:
        return None
    target_d = parse_iso_date(target_end)
    if target_d is None:
        return None
    best: tuple[int, float] | None = None
    for row in series:
        row_d = parse_iso_date(row.get("end"))
        if row_d is None:
            continue
        diff = abs((row_d - target_d).days)
        if diff <= 45 and (best is None or diff < best[0]):
            best = (diff, float(row["value"]))
    return best[1] if best is not None else None


def _match_duration_for_end(series: list[dict[str, Any]], target_end: str) -> float | None:
    if not series:
        return None
    target_d = parse_iso_date(target_end)
    if target_d is None:
        return None
    best: tuple[int, float] | None = None
    for row in series:
        row_d = parse_iso_date(row.get("end"))
        if row_d is None:
            continue
        diff = abs((row_d - target_d).days)
        if diff <= 20 and (best is None or diff < best[0]):
            best = (diff, float(row["value"]))
    return best[1] if best is not None else None


def build_financial_svg_chart(
    periods: list[dict[str, Any]],
    *,
    ticker: str,
    currency: str,
) -> str:
    """Render a collision-free multi-period Revenue + Operating/Net Margin inline SVG chart."""
    w, h = 760, 264
    pad_t, pad_b = 30, 42
    sans_font = "Manrope App, -apple-system, BlinkMacSystemFont, ui-sans-serif, system-ui, sans-serif"
    mono_font = "Geist Mono, ui-monospace, SFMono-Regular, Menlo, monospace"

    display_periods = [p for p in periods if p.get("revenue_display") is not None][-6:]
    if not display_periods:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="No multi-period XBRL revenue chart data available" class="forensics-chart">'
            f'<rect width="{w}" height="{h}" rx="8" fill="#fafafa"/>'
            f'<text x="{w // 2}" y="{h // 2}" fill="#71717a" font-family="{sans_font}" '
            f'font-size="13" text-anchor="middle">Insufficient multi-period XBRL revenue facts for chart</text>'
            f"</svg>"
        )

    ticks = 4
    revs = [float(p["revenue_display"]) for p in display_periods]
    # Cap maximum revenue bar height at <= 62% of plot height so margin lines & dots clear bars cleanly,
    # and snap the left Y-axis ceiling to clean 'nice number' step intervals (1, 2, 2.5, 5, 10 × 10^n).
    rev_step = _nice_axis_step(max(max(revs), 1.0) / 0.62, ticks)
    max_rev = rev_step * ticks

    margin_vals: list[float] = []
    for p in display_periods:
        if p.get("operating_margin_pct") is not None:
            margin_vals.append(float(p["operating_margin_pct"]))
        if p.get("net_margin_pct") is not None:
            margin_vals.append(float(p["net_margin_pct"]))
    raw_min_m = min(margin_vals + [0.0])
    raw_max_m = max(margin_vals + [20.0])
    min_m = 0.0
    max_m = 60.0
    for cand in (5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 50.0, 100.0):
        cand_min = math.floor(raw_min_m / cand) * cand
        cand_max = cand_min + ticks * cand
        if cand_max >= raw_max_m + 4.0:
            min_m = cand_min
            max_m = cand_max
            break
    else:
        m_step = _nice_axis_step(max(raw_max_m - raw_min_m + 8.0, 20.0), ticks)
        min_m = math.floor(raw_min_m / m_step) * m_step
        max_m = min_m + ticks * m_step
    if max_m <= min_m:
        max_m = min_m + 20.0

    # Reserve dedicated, non-overlapping right-side columns:
    #   [plot area] --8px--> [right Y-axis ticks] --14px--> [swatch + end-labels]
    pad_l = 58
    tick_col_w = 34 if (min_m < 0 or max_m >= 100) else 26
    pad_r = 8 + tick_col_w + 14 + 56
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    plot_r = w - pad_r
    end_label_dot_x = plot_r + 8 + tick_col_w + 14
    end_label_text_x = end_label_dot_x + 7
    baseline_y = pad_t + plot_h

    def y_rev(v: float) -> float:
        return baseline_y - (max(0.0, v) / max_rev) * plot_h

    def y_margin(m: float) -> float:
        return baseline_y - ((m - min_m) / (max_m - min_m)) * plot_h

    n = len(display_periods)
    slot_w = plot_w / max(n, 1)
    bar_w = min(68.0, slot_w * 0.54)

    # Pre-compute bar geometry and margin series so label collision avoidance has complete visibility
    bars: list[dict[str, Any]] = []
    op_points: list[tuple[float, float, float]] = []
    net_points: list[tuple[float, float, float]] = []

    for idx, p in enumerate(display_periods):
        cx = pad_l + slot_w * (idx + 0.5)
        rev = float(p["revenue_display"])
        by = y_rev(rev)
        bh = max(2.0, baseline_y - by)
        bars.append(
            {
                "idx": idx,
                "cx": cx,
                "rev": rev,
                "by": by,
                "bh": bh,
                "is_latest": idx == n - 1,
                "label": str(p.get("label") or p.get("period_end", "")[:4]),
                "yoy": p.get("yoy_revenue_growth_pct"),
            }
        )
        if p.get("operating_margin_pct") is not None:
            om = float(p["operating_margin_pct"])
            op_points.append((cx, y_margin(om), om))
        if p.get("net_margin_pct") is not None:
            nm = float(p["net_margin_pct"])
            net_points.append((cx, y_margin(nm), nm))

    # De-conflict right-side series end-labels (placed cleanly to the right of the unobstructed % ticks)
    op_end_y: float | None = op_points[-1][1] if op_points else None
    net_end_y: float | None = net_points[-1][1] if net_points else None
    if op_end_y is not None and net_end_y is not None:
        if abs(op_end_y - net_end_y) < 16.0:
            mid_y = (op_end_y + net_end_y) / 2.0
            if op_end_y <= net_end_y:
                op_end_y = max(pad_t + 8.0, mid_y - 8.0)
                net_end_y = min(baseline_y - 4.0, mid_y + 8.0)
            else:
                net_end_y = max(pad_t + 8.0, mid_y - 8.0)
                op_end_y = min(baseline_y - 4.0, mid_y + 8.0)

    def _series_ys_at_x(pts: list[tuple[float, float, float]], xq: float) -> list[float]:
        out: list[float] = []
        for px, py, _ in pts:
            if abs(px - xq) <= 1.0:
                out.append(py)
        for i in range(len(pts) - 1):
            x1, y1, _ = pts[i]
            x2, y2, _ = pts[i + 1]
            if x1 <= xq <= x2 and x2 > x1:
                t = (xq - x1) / (x2 - x1)
                out.append(y1 + t * (y2 - y1))
        return out

    def _margin_ys_across_bar(cx: float) -> list[float]:
        half = max(bar_w * 0.45, 22.0)
        xs = (cx - half, cx, cx + half)
        ys: list[float] = []
        for xq in xs:
            ys.extend(_series_ys_at_x(op_points, xq))
            ys.extend(_series_ys_at_x(net_points, xq))
        return ys

    def _clearance(y_base: float, obstacle_ys: list[float]) -> float:
        if not obstacle_ys:
            return 999.0
        y_mid = y_base - 4.0
        return min(abs(y_mid - oy) for oy in obstacle_ys)

    # Choose uniform label placement when all bars clear margin lines cleanly; else fall back per-bar
    bar_obstacles = [_margin_ys_across_bar(b["cx"]) for b in bars]
    all_above_clear = all(
        (b["by"] - 7.0 >= pad_t + 11.0) and _clearance(b["by"] - 7.0, bar_obstacles[i]) >= 18.0
        for i, b in enumerate(bars)
    )
    all_inside_bot_clear = bar_w >= 50.0 and all(
        (
            (b["bh"] >= 26.0 and _clearance(baseline_y - 9.0, bar_obstacles[i]) >= 18.0)
            or (b["bh"] < 26.0 and _clearance(b["by"] - 7.0, bar_obstacles[i]) >= 14.0)
        )
        for i, b in enumerate(bars)
    )

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{html_escape(ticker)} revenue and margin trajectory in {html_escape(currency)}" '
        f'class="forensics-chart">',
        f'<rect width="{w}" height="{h}" rx="8" fill="#fafafa"/>',
        # Compact top legend (no duplicate chart title — card OvPanelHead carries the title)
        f'<rect x="{pad_l}" y="11" width="9" height="9" rx="2" fill="#52525b"/>'
        f'<text x="{pad_l + 14}" y="19" fill="#71717a" font-family="{sans_font}" font-size="11" font-weight="500">'
        f"Revenue ({html_escape(currency)})</text>"
        f'<rect x="{pad_l + 116}" y="11" width="9" height="9" rx="2" fill="#306aff"/>'
        f'<text x="{pad_l + 130}" y="19" fill="#71717a" font-family="{sans_font}" font-size="11" font-weight="500">Latest FY</text>'
        f'<line x1="{plot_r - 178}" y1="15.5" x2="{plot_r - 162}" y2="15.5" stroke="#16a34a" stroke-width="2.2" stroke-linecap="round"/>'
        f'<text x="{plot_r - 156}" y="19" fill="#71717a" font-family="{sans_font}" font-size="11" font-weight="500">Op margin</text>'
        f'<line x1="{plot_r - 82}" y1="15.5" x2="{plot_r - 66}" y2="15.5" stroke="#d97706" stroke-width="2" stroke-dasharray="4 2.5" stroke-linecap="round"/>'
        f'<text x="{plot_r - 60}" y="19" fill="#71717a" font-family="{sans_font}" font-size="11" font-weight="500">Net margin</text>',
    ]

    # Horizontal gridlines + nice-number left revenue axis + completely unobstructed right % axis ticks
    for i in range(ticks + 1):
        frac = i / ticks
        gy = baseline_y - frac * plot_h
        rv = i * rev_step
        mv = min_m + frac * (max_m - min_m)
        stroke_col = "#d4d4d8" if i == 0 else "#e4e4e7"
        lines.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{plot_r}" y2="{gy:.1f}" '
            f'stroke="{stroke_col}" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{pad_l - 8}" y="{gy + 3.5:.1f}" fill="#71717a" '
            f'font-family="{mono_font}" font-size="10" text-anchor="end">'
            f"{html_escape(format_axis_money(rv, currency))}</text>"
        )
        lines.append(
            f'<text x="{plot_r + 8}" y="{gy + 3.5:.1f}" fill="#71717a" '
            f'font-family="{mono_font}" font-size="10" text-anchor="start">'
            f"{mv:.0f}%</text>"
        )

    # Zero line for margins if min_m < 0
    if min_m < 0 < max_m:
        zy = y_margin(0.0)
        lines.append(
            f'<line x1="{pad_l}" y1="{zy:.1f}" x2="{plot_r}" y2="{zy:.1f}" '
            f'stroke="#a1a1aa" stroke-width="1" stroke-dasharray="3 3"/>'
        )

    # Draw revenue bars + X-axis years & YoY growth
    label_specs: list[tuple[float, float, str, str, bool]] = []
    for i, b in enumerate(bars):
        cx = b["cx"]
        by = b["by"]
        bh = b["bh"]
        rev = b["rev"]
        is_latest = b["is_latest"]
        bar_fill = "#306aff" if is_latest else "#52525b"
        bar_stroke = "#0c3eff" if is_latest else "#3f3f46"
        rev_text = format_compact_money(rev, currency)

        lines.append(
            f'<rect x="{cx - bar_w / 2:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
            f'rx="4" fill="{bar_fill}" stroke="{bar_stroke}" stroke-width="1">'
            f"<title>{html_escape(b['label'])}: {html_escape(rev_text)}</title></rect>"
        )

        # Pick collision-free revenue label coordinates
        obs = bar_obstacles[i]
        can_inside_top = bh >= 30.0 and bar_w >= 50.0
        can_inside_bot = bh >= 26.0 and bar_w >= 50.0
        if all_above_clear:
            ly, lfill, lhalo = max(pad_t + 11.0, by - 7.0), "#3f3f46", True
        elif all_inside_bot_clear and can_inside_bot:
            ly, lfill, lhalo = baseline_y - 9.0, "#ffffff", False
        else:
            candidates: list[tuple[float, str, bool, float]] = []
            y_abv = max(pad_t + 11.0, by - 7.0)
            c_abv = _clearance(y_abv, obs)
            if c_abv >= 18.0:
                ly, lfill, lhalo = y_abv, "#3f3f46", True
            elif can_inside_top and _clearance(by + 16.0, obs) >= 18.0:
                ly, lfill, lhalo = by + 16.0, "#ffffff", False
            elif can_inside_bot and _clearance(baseline_y - 9.0, obs) >= 18.0:
                ly, lfill, lhalo = baseline_y - 9.0, "#ffffff", False
            else:
                candidates.append((y_abv, "#3f3f46", True, c_abv))
                if can_inside_top:
                    candidates.append((by + 16.0, "#ffffff", False, _clearance(by + 16.0, obs)))
                if can_inside_bot:
                    candidates.append((baseline_y - 9.0, "#ffffff", False, _clearance(baseline_y - 9.0, obs)))
                best = max(candidates, key=lambda item: item[3])
                ly, lfill, lhalo = best[0], best[1], best[2]

        label_specs.append((cx, ly, rev_text, lfill, lhalo))

        lines.append(
            f'<text x="{cx:.1f}" y="{baseline_y + 16:.1f}" fill="#3f3f46" '
            f'font-family="{sans_font}" font-size="11" font-weight="600" text-anchor="middle">'
            f"{html_escape(b['label'])}</text>"
        )
        if b["yoy"] is not None:
            g = float(b["yoy"])
            g_col = "#006f31" if g >= 0 else "#bd1530"
            g_txt = f"+{g:.1f}%" if g >= 0 else f"{g:.1f}%"
            lines.append(
                f'<text x="{cx:.1f}" y="{baseline_y + 30:.1f}" fill="{g_col}" '
                f'font-family="{mono_font}" font-size="9.8" font-weight="600" text-anchor="middle">{g_txt}</text>'
            )

    # Render revenue labels before polylines so lines/dots always stay cleanly readable if ever adjacent
    for lx, ly, ltxt, lfill, lhalo in label_specs:
        halo_attr = ' stroke="#fafafa" stroke-width="3" paint-order="stroke"' if lhalo else ""
        lines.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" fill="{lfill}"{halo_attr} '
            f'font-family="{sans_font}" font-size="10.2" font-weight="600" text-anchor="middle">'
            f"{html_escape(ltxt)}</text>"
        )

    # Operating Margin polyline + points + right-side callout cleanly to the right of the % axis ticks
    if len(op_points) >= 2:
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in op_points)
        lines.append(
            f'<polyline fill="none" stroke="#16a34a" stroke-width="2.2" stroke-linejoin="round" '
            f'stroke-linecap="round" points="{pts}"/>'
        )
    for idx, (x, y, val) in enumerate(op_points):
        lines.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.8" fill="#ffffff" stroke="#16a34a" stroke-width="2">'
            f"<title>Operating margin: {val:.1f}%</title></circle>"
        )
        if idx == len(op_points) - 1 and op_end_y is not None:
            lines.append(
                f'<line x1="{x + 5:.1f}" y1="{y:.1f}" x2="{plot_r:.1f}" y2="{y:.1f}" '
                f'stroke="#16a34a" stroke-width="1" stroke-dasharray="2 2" opacity="0.5"/>'
            )
            lines.append(
                f'<circle cx="{end_label_dot_x:.1f}" cy="{op_end_y:.1f}" r="2.7" fill="#16a34a"/>'
            )
            lines.append(
                f'<text x="{end_label_text_x:.1f}" y="{op_end_y + 3.5:.1f}" fill="#006f31" '
                f'font-family="{mono_font}" font-size="10.5" font-weight="600" text-anchor="start">{val:.1f}%</text>'
            )

    # Net Margin polyline + points + right-side callout cleanly to the right of the % axis ticks
    if len(net_points) >= 2:
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in net_points)
        lines.append(
            f'<polyline fill="none" stroke="#d97706" stroke-width="2.0" stroke-dasharray="5 3" '
            f'stroke-linejoin="round" stroke-linecap="round" points="{pts}"/>'
        )
    for idx, (x, y, val) in enumerate(net_points):
        lines.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="#ffffff" stroke="#d97706" stroke-width="2">'
            f"<title>Net margin: {val:.1f}%</title></circle>"
        )
        if idx == len(net_points) - 1 and net_end_y is not None:
            lines.append(
                f'<line x1="{x + 5:.1f}" y1="{y:.1f}" x2="{plot_r:.1f}" y2="{y:.1f}" '
                f'stroke="#d97706" stroke-width="1" stroke-dasharray="2 2" opacity="0.5"/>'
            )
            lines.append(
                f'<circle cx="{end_label_dot_x:.1f}" cy="{net_end_y:.1f}" r="2.7" fill="#d97706"/>'
            )
            lines.append(
                f'<text x="{end_label_text_x:.1f}" y="{net_end_y + 3.5:.1f}" fill="#805400" '
                f'font-family="{mono_font}" font-size="10.5" font-weight="600" text-anchor="start">{val:.1f}%</text>'
            )

    lines.append("</svg>")
    return "\n".join(lines)


def run_forensics_computation(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """Deterministic Python financial forensics computation executed inside sandbox or locally."""
    ticker = str(raw_payload.get("ticker") or "UNKNOWN")
    currency = str(raw_payload.get("currency") or "USD").upper()
    fx_rate = float(raw_payload.get("fx_rate") or 1.0)
    fx_date = raw_payload.get("fx_date")
    concepts: dict[str, dict[str, Any]] = raw_payload.get("concepts") or {}

    annual_series: dict[str, list[dict[str, Any]]] = {}
    quarterly_series: dict[str, list[dict[str, Any]]] = {}
    instant_series: dict[str, list[dict[str, Any]]] = {}
    restatements: list[dict[str, Any]] = []
    tags_used: dict[str, str] = {}

    for metric in DURATION_METRICS:
        entry = concepts.get(metric) or {}
        if entry.get("tag"):
            tags_used[metric] = f"{entry.get('taxonomy', 'us-gaap')}:{entry['tag']}"
        ann, qtr, rev = normalize_duration_facts(entry.get("facts") or [], metric)
        annual_series[metric] = ann
        quarterly_series[metric] = qtr
        restatements.extend(rev)

    for metric in INSTANT_METRICS:
        entry = concepts.get(metric) or {}
        if entry.get("tag"):
            tags_used[metric] = f"{entry.get('taxonomy', 'us-gaap')}:{entry['tag']}"
        instant_series[metric] = normalize_instant_facts(entry.get("facts") or [])

    # Build aligned annual periods anchored on revenue (falling back to operating_income / net_income / assets)
    anchor_series = (
        annual_series.get("revenue")
        or annual_series.get("operating_income")
        or annual_series.get("net_income")
        or []
    )
    periods: list[dict[str, Any]] = []
    for row in anchor_series:
        end_str = row["end"]
        fy = row.get("fiscal_year") or int(end_str[:4])
        rev_usd = _match_duration_for_end(annual_series["revenue"], end_str)
        gp_usd = _match_duration_for_end(annual_series["gross_profit"], end_str)
        cor_usd = _match_duration_for_end(annual_series["cost_of_revenue"], end_str)
        if gp_usd is None and rev_usd is not None and cor_usd is not None:
            gp_usd = rev_usd - cor_usd
        op_usd = _match_duration_for_end(annual_series["operating_income"], end_str)
        ni_usd = _match_duration_for_end(annual_series["net_income"], end_str)
        ocf_usd = _match_duration_for_end(annual_series["operating_cash_flow"], end_str)
        capex_usd = _match_duration_for_end(annual_series["capex"], end_str)
        fcf_usd = (ocf_usd - abs(capex_usd)) if (ocf_usd is not None and capex_usd is not None) else ocf_usd
        sbc_usd = _match_duration_for_end(annual_series["sbc"], end_str)

        cash_usd = _match_instant_for_end(instant_series["cash"], end_str)
        assets_usd = _match_instant_for_end(instant_series["assets"], end_str)
        liab_usd = _match_instant_for_end(instant_series["liabilities"], end_str)
        debt_usd = _match_instant_for_end(instant_series["long_term_debt"], end_str)
        curr_assets_usd = _match_instant_for_end(instant_series["current_assets"], end_str)
        curr_liab_usd = _match_instant_for_end(instant_series["current_liabilities"], end_str)
        re_usd = _match_instant_for_end(instant_series["retained_earnings"], end_str)
        eq_usd = _match_instant_for_end(instant_series["equity"], end_str)
        shares = _match_instant_for_end(instant_series["shares_diluted"], end_str)

        def conv(v: float | None) -> float | None:
            return round(v * fx_rate, 2) if v is not None else None

        periods.append(
            {
                "label": f"FY{end_str[:4]}",
                "fiscal_year": fy,
                "period_end": end_str,
                "form": row.get("form") or "10-K",
                "filed": row.get("filed"),
                "accession_number": row.get("accession_number"),
                "revenue_usd": rev_usd,
                "revenue_display": conv(rev_usd),
                "gross_profit_usd": gp_usd,
                "gross_profit_display": conv(gp_usd),
                "operating_income_usd": op_usd,
                "operating_income_display": conv(op_usd),
                "net_income_usd": ni_usd,
                "net_income_display": conv(ni_usd),
                "operating_cash_flow_usd": ocf_usd,
                "operating_cash_flow_display": conv(ocf_usd),
                "capex_usd": abs(capex_usd) if capex_usd is not None else None,
                "fcf_usd": fcf_usd,
                "fcf_display": conv(fcf_usd),
                "sbc_usd": sbc_usd,
                "sbc_display": conv(sbc_usd),
                "cash_usd": cash_usd,
                "cash_display": conv(cash_usd),
                "assets_usd": assets_usd,
                "assets_display": conv(assets_usd),
                "liabilities_usd": liab_usd,
                "debt_usd": debt_usd,
                "debt_display": conv(debt_usd),
                "current_assets_usd": curr_assets_usd,
                "current_liabilities_usd": curr_liab_usd,
                "retained_earnings_usd": re_usd,
                "equity_usd": eq_usd,
                "shares_diluted": shares,
                "gross_margin_pct": safe_pct(gp_usd, rev_usd),
                "operating_margin_pct": safe_pct(op_usd, rev_usd),
                "net_margin_pct": safe_pct(ni_usd, rev_usd),
                "fcf_margin_pct": safe_pct(fcf_usd, rev_usd),
                "fcf_conversion_pct": safe_pct(fcf_usd, ni_usd) if (ni_usd is not None and ni_usd > 0) else None,
                "sbc_pct_revenue": safe_pct(sbc_usd, rev_usd),
                "cash_to_assets_pct": safe_pct(cash_usd, assets_usd),
                "debt_to_assets_pct": safe_pct(debt_usd, assets_usd),
                "current_ratio": round(curr_assets_usd / curr_liab_usd, 2)
                if (curr_assets_usd is not None and curr_liab_usd and curr_liab_usd > 0)
                else None,
            }
        )

    # YoY deltas across periods
    for idx, period in enumerate(periods):
        if idx == 0:
            period["yoy_revenue_growth_pct"] = None
            period["yoy_op_margin_bps"] = None
            period["yoy_net_margin_bps"] = None
            period["yoy_share_dilution_pct"] = None
            continue
        prev = periods[idx - 1]
        period["yoy_revenue_growth_pct"] = safe_yoy(period["revenue_usd"], prev["revenue_usd"])
        if period["operating_margin_pct"] is not None and prev["operating_margin_pct"] is not None:
            period["yoy_op_margin_bps"] = round((period["operating_margin_pct"] - prev["operating_margin_pct"]) * 100.0, 1)
        else:
            period["yoy_op_margin_bps"] = None
        if period["net_margin_pct"] is not None and prev["net_margin_pct"] is not None:
            period["yoy_net_margin_bps"] = round((period["net_margin_pct"] - prev["net_margin_pct"]) * 100.0, 1)
        else:
            period["yoy_net_margin_bps"] = None
        period["yoy_share_dilution_pct"] = safe_yoy(period["shares_diluted"], prev["shares_diluted"])

    # Compute TTM snapshot if we have >=4 recent distinct quarters newer than latest FY
    ttm_basis = periods[-1]["label"] if periods else "N/A"
    latest_qtrs = quarterly_series.get("revenue") or []
    latest_fy_end = periods[-1]["period_end"] if periods else ""
    ttm_revenue_usd: float | None = None
    if len(latest_qtrs) >= 4 and latest_qtrs[-1]["end"] > latest_fy_end:
        ttm_revenue_usd = sum(float(q["value"]) for q in latest_qtrs[-4:])
        ttm_basis = f"TTM ({latest_qtrs[-1]['end']})"

    latest = periods[-1] if periods else {}
    latest_cash_usd = (
        instant_series["cash"][-1]["value"]
        if instant_series["cash"]
        else latest.get("cash_usd")
    )
    latest_assets_usd = (
        instant_series["assets"][-1]["value"]
        if instant_series["assets"]
        else latest.get("assets_usd")
    )
    latest_liab_usd = (
        instant_series["liabilities"][-1]["value"]
        if instant_series["liabilities"]
        else latest.get("liabilities_usd")
    )
    latest_curr_assets_usd = (
        instant_series["current_assets"][-1]["value"]
        if instant_series["current_assets"]
        else latest.get("current_assets_usd")
    )
    latest_curr_liab_usd = (
        instant_series["current_liabilities"][-1]["value"]
        if instant_series["current_liabilities"]
        else latest.get("current_liabilities_usd")
    )
    latest_re_usd = (
        instant_series["retained_earnings"][-1]["value"]
        if instant_series["retained_earnings"]
        else latest.get("retained_earnings_usd")
    )
    latest_eq_usd = (
        instant_series["equity"][-1]["value"]
        if instant_series["equity"]
        else latest.get("equity_usd")
    )

    working_capital = (
        (latest_curr_assets_usd - latest_curr_liab_usd)
        if (latest_curr_assets_usd is not None and latest_curr_liab_usd is not None)
        else None
    )
    altman_z, altman_zone = compute_altman_z_double_prime(
        working_capital=working_capital,
        retained_earnings=latest_re_usd,
        ebit=latest.get("operating_income_usd"),
        book_equity=latest_eq_usd,
        total_assets=latest_assets_usd,
        total_liabilities=latest_liab_usd,
    )

    # Rule of 40 = YoY Revenue Growth % + FCF Margin % (fallback Operating Margin %)
    rev_growth = latest.get("yoy_revenue_growth_pct")
    profit_component = (
        latest.get("fcf_margin_pct")
        if latest.get("fcf_margin_pct") is not None
        else latest.get("operating_margin_pct")
    )
    rule_of_40_basis = "FCF Margin" if latest.get("fcf_margin_pct") is not None else "Operating Margin"
    rule_of_40 = (
        round(float(rev_growth) + float(profit_component), 2)
        if (rev_growth is not None and profit_component is not None)
        else None
    )

    headline_rev_usd = ttm_revenue_usd if ttm_revenue_usd is not None else latest.get("revenue_usd")
    kpis: dict[str, Any] = {
        "currency": currency,
        "fx_rate": fx_rate,
        "fx_date": fx_date,
        "period_basis": ttm_basis,
        "latest_fy_label": latest.get("label") or "N/A",
        "latest_period_end": latest.get("period_end"),
        "revenue_usd": headline_rev_usd,
        "revenue_display": round(headline_rev_usd * fx_rate, 2) if headline_rev_usd is not None else None,
        "yoy_revenue_growth_pct": rev_growth,
        "gross_margin_pct": latest.get("gross_margin_pct"),
        "operating_margin_pct": latest.get("operating_margin_pct"),
        "yoy_op_margin_bps": latest.get("yoy_op_margin_bps"),
        "net_margin_pct": latest.get("net_margin_pct"),
        "fcf_usd": latest.get("fcf_usd"),
        "fcf_display": latest.get("fcf_display"),
        "fcf_margin_pct": latest.get("fcf_margin_pct"),
        "fcf_conversion_pct": latest.get("fcf_conversion_pct"),
        "sbc_pct_revenue": latest.get("sbc_pct_revenue"),
        "yoy_share_dilution_pct": latest.get("yoy_share_dilution_pct"),
        "cash_usd": latest_cash_usd,
        "cash_display": round(latest_cash_usd * fx_rate, 2) if latest_cash_usd is not None else None,
        "assets_usd": latest_assets_usd,
        "cash_to_assets_pct": safe_pct(latest_cash_usd, latest_assets_usd),
        "debt_to_assets_pct": latest.get("debt_to_assets_pct"),
        "current_ratio": round(latest_curr_assets_usd / latest_curr_liab_usd, 2)
        if (latest_curr_assets_usd is not None and latest_curr_liab_usd and latest_curr_liab_usd > 0)
        else None,
        "rule_of_40": rule_of_40,
        "rule_of_40_basis": rule_of_40_basis,
        "altman_z_double_prime": altman_z,
        "altman_zone": altman_zone,
    }

    # Programmatic Forensic Red Flags (100% deterministic from XBRL)
    flags: list[dict[str, Any]] = []
    if restatements:
        max_pct = max(abs(r["delta_pct"]) for r in restatements)
        sev = "high" if max_pct >= 5.0 else "medium"
        sample = restatements[0]
        flags.append(
            {
                "severity": sev,
                "category": "Restatement / Revision",
                "title": f"{len(restatements)} XBRL comparative figure revision(s) detected",
                "evidence": (
                    f"{sample['metric']} for period ending {sample['period_end']} revised from "
                    f"{format_compact_money(sample['original_value'], 'USD')} (filed {sample['original_filed']}) "
                    f"to {format_compact_money(sample['revised_value'], 'USD')} (filed {sample['revised_filed']}, "
                    f"{sample['delta_pct']:+.2f}%)."
                ),
                "metric_ref": tags_used.get(sample["metric"], sample["metric"]),
                "source": "python_xbrl",
            }
        )

    fcf_conv = kpis.get("fcf_conversion_pct")
    if fcf_conv is not None and fcf_conv < 65.0:
        flags.append(
            {
                "severity": "high" if fcf_conv < 40.0 else "medium",
                "category": "Earnings Quality",
                "title": f"Low FCF-to-Net-Income conversion ({fcf_conv:.1f}%)",
                "evidence": (
                    f"Free Cash Flow ({format_compact_money(kpis['fcf_display'], currency)}) represents "
                    f"{fcf_conv:.1f}% of GAAP Net Income, indicating elevated accruals, working-capital drag, or capex intensity."
                ),
                "metric_ref": "FCF / NetIncomeLoss",
                "source": "python_xbrl",
            }
        )

    sbc_pct = kpis.get("sbc_pct_revenue")
    if sbc_pct is not None and sbc_pct >= 8.0:
        flags.append(
            {
                "severity": "high" if sbc_pct >= 15.0 else "medium",
                "category": "Dilution & SBC",
                "title": f"Elevated Stock-Based Compensation ({sbc_pct:.1f}% of revenue)",
                "evidence": (
                    f"Share-based compensation consumed {sbc_pct:.1f}% of {latest.get('label', 'latest')} revenue "
                    f"({format_compact_money(latest.get('sbc_display'), currency)})."
                ),
                "metric_ref": tags_used.get("sbc", "us-gaap:ShareBasedCompensation"),
                "source": "python_xbrl",
            }
        )

    op_bps = kpis.get("yoy_op_margin_bps")
    if op_bps is not None and op_bps <= -200.0:
        flags.append(
            {
                "severity": "high" if op_bps <= -500.0 else "medium",
                "category": "Margin Trajectory",
                "title": f"Operating margin compressed {abs(op_bps):.0f} bps YoY",
                "evidence": (
                    f"Operating margin moved to {kpis['operating_margin_pct']:.2f}% "
                    f"({op_bps:+.0f} bps vs prior fiscal year)."
                ),
                "metric_ref": tags_used.get("operating_income", "us-gaap:OperatingIncomeLoss"),
                "source": "python_xbrl",
            }
        )

    if rev_growth is not None and rev_growth < 0.0:
        flags.append(
            {
                "severity": "medium",
                "category": "Top-Line Growth",
                "title": f"Revenue contracted {rev_growth:.1f}% YoY",
                "evidence": f"Annual revenue declined {abs(rev_growth):.1f}% compared to the prior fiscal period.",
                "metric_ref": tags_used.get("revenue", "us-gaap:Revenues"),
                "source": "python_xbrl",
            }
        )

    dilution = kpis.get("yoy_share_dilution_pct")
    if dilution is not None and dilution >= 3.0:
        flags.append(
            {
                "severity": "medium",
                "category": "Dilution & SBC",
                "title": f"Diluted share count expanded +{dilution:.1f}% YoY",
                "evidence": f"Outstanding diluted share count grew {dilution:.2f}% year over year.",
                "metric_ref": tags_used.get("shares_diluted", "dei:EntityCommonStockSharesOutstanding"),
                "source": "python_xbrl",
            }
        )

    if altman_z is not None and altman_zone in {"distress_zone", "grey_zone"}:
        flags.append(
            {
                "severity": "high" if altman_zone == "distress_zone" else "medium",
                "category": "Balance Sheet Solvency",
                "title": f"Altman Z''-Score in {altman_zone.replace('_', ' ')} ({altman_z:.2f})",
                "evidence": (
                    f"Computed Altman Z''-Score is {altman_z:.2f} (Safe > 2.60, Grey 1.10-2.60, Distress < 1.10)."
                ),
                "metric_ref": "Altman Z''",
                "source": "python_xbrl",
            }
        )

    curr_ratio = kpis.get("current_ratio")
    if curr_ratio is not None and curr_ratio < 1.0:
        flags.append(
            {
                "severity": "high",
                "category": "Liquidity",
                "title": f"Current ratio below 1.0x ({curr_ratio:.2f}x)",
                "evidence": "Current liabilities exceed current assets on the most recent balance sheet.",
                "metric_ref": "AssetsCurrent / LiabilitiesCurrent",
                "source": "python_xbrl",
            }
        )

    if not flags and periods:
        flags.append(
            {
                "severity": "info",
                "category": "Earnings Quality",
                "title": "No quantitative accounting red flags triggered",
                "evidence": (
                    f"Cash conversion, margin trajectory, solvency, and XBRL consistency checks cleared "
                    f"across {len(periods)} annual periods."
                ),
                "metric_ref": "XBRL Multi-Period Audit",
                "source": "python_xbrl",
            }
        )

    svg_chart = build_financial_svg_chart(periods, ticker=ticker, currency=currency)

    return {
        "ticker": ticker,
        "currency": currency,
        "fx_rate": fx_rate,
        "fx_date": fx_date,
        "tags_used": tags_used,
        "kpis": kpis,
        "periods": periods,
        "quarterly_revenue": quarterly_series.get("revenue", [])[-8:],
        "restatements": restatements,
        "programmatic_flags": flags,
        "svg_chart": svg_chart,
    }


def build_sandbox_verification_script() -> str:
    """Return a self-contained Python 3 script executed inside B3IQ's isolated code-interpreter sandbox."""
    # Embed the pure-stdlib helper functions directly from this module so sandbox and local math cannot drift.
    helper_funcs = [
        parse_iso_date,
        safe_pct,
        safe_yoy,
        compute_altman_z_double_prime,
        format_compact_money,
        _nice_axis_step,
        format_axis_money,
        normalize_duration_facts,
        normalize_instant_facts,
        _match_instant_for_end,
        _match_duration_for_end,
        build_financial_svg_chart,
        run_forensics_computation,
    ]
    sources = "\n\n".join(inspect.getsource(fn) for fn in helper_funcs)
    return f'''from __future__ import annotations

import json
import math
from datetime import date
from html import escape as html_escape
from typing import Any

CURRENCY_SYMBOLS = {json.dumps(CURRENCY_SYMBOLS)}
DURATION_METRICS = {json.dumps(list(DURATION_METRICS))}
INSTANT_METRICS = {json.dumps(list(INSTANT_METRICS))}

{sources}

def main() -> None:
    with open("/tmp/xbrl_input.json", "r", encoding="utf-8") as fh:
        raw_payload = json.load(fh)

    result = run_forensics_computation(raw_payload)
    kpis = result["kpis"]
    print(f"[b3-sec-analyst sandbox] Verified {{result['ticker']}} ({{len(result['periods'])}} annual periods, currency={{result['currency']}}, fx_rate={{result['fx_rate']}})")
    print(f"  Revenue ({{kpis['period_basis']}}): {{format_compact_money(kpis['revenue_display'], result['currency'])}} | YoY: {{kpis['yoy_revenue_growth_pct']}}%")
    print(f"  Margins: Gross={{kpis['gross_margin_pct']}}% | Op={{kpis['operating_margin_pct']}}% | Net={{kpis['net_margin_pct']}}% | FCF={{kpis['fcf_margin_pct']}}%")
    print(f"  Quality: FCF Conv={{kpis['fcf_conversion_pct']}}% | SBC={{kpis['sbc_pct_revenue']}}% | Rule-of-40={{kpis['rule_of_40']}} | Altman Z''={{kpis['altman_z_double_prime']}} ({{kpis['altman_zone']}})")
    print(f"  Flags: {{len(result['programmatic_flags'])}} | Restatements: {{len(result['restatements'])}}")
    print("{JSON_START_MARKER}")
    print(json.dumps(result))
    print("{JSON_END_MARKER}")

if __name__ == "__main__":
    main()
'''


def parse_sandbox_json_stdout(stdout: str) -> dict[str, Any] | None:
    if JSON_START_MARKER not in stdout or JSON_END_MARKER not in stdout:
        return None
    segment = stdout.split(JSON_START_MARKER, 1)[1].split(JSON_END_MARKER, 1)[0].strip()
    if not segment:
        return None
    parsed = json.loads(segment)
    return parsed if isinstance(parsed, dict) else None


def evaluate_financial_math(req: dict[str, Any]) -> dict[str, Any]:
    """Deterministic evaluator for B3IQ eval suite `financial-math` (`POST /api/eval`)."""
    task = str(req.get("task") or "").strip().lower()

    if task == "yoy_growth":
        current = float(req["current"])
        prior = float(req["prior"])
        val = safe_yoy(current, prior)
        assert val is not None
        if val >= 15.0:
            label = "accelerating"
        elif val >= 0.0:
            label = "growing"
        else:
            label = "contracting"
        return {
            "task": task,
            "value": val,
            "label": label,
            "formula": "((current - prior) / abs(prior)) * 100",
            "details": {"current": current, "prior": prior},
        }

    if task == "margin_pct":
        num = float(req["numerator"])
        den = float(req["denominator"])
        prior_m = req.get("prior_margin_pct")
        val = safe_pct(num, den)
        assert val is not None
        if prior_m is not None:
            delta_bps = round((val - float(prior_m)) * 100.0, 1)
            if delta_bps >= 50.0:
                label = "expanding"
            elif delta_bps <= -50.0:
                label = "compressing"
            else:
                label = "stable"
        else:
            delta_bps = None
            label = "positive" if val >= 0 else "negative"
        return {
            "task": task,
            "value": val,
            "label": label,
            "formula": "(numerator / denominator) * 100",
            "details": {"delta_bps": delta_bps},
        }

    if task == "fcf_conversion":
        ocf = float(req["operating_cash_flow"])
        capex = abs(float(req["capex"]))
        ni = float(req["net_income"])
        fcf = ocf - capex
        val = safe_pct(fcf, ni)
        assert val is not None
        label = "healthy_conversion" if val >= 65.0 else "accrual_divergence"
        return {
            "task": task,
            "value": val,
            "label": label,
            "formula": "((operating_cash_flow - abs(capex)) / net_income) * 100",
            "details": {"fcf": fcf},
        }

    if task == "rule_of_40":
        growth = float(req["revenue_growth_pct"])
        fcf_m = float(req["fcf_margin_pct"])
        val = round(growth + fcf_m, 2)
        if val >= 50.0:
            label = "elite"
        elif val >= 40.0:
            label = "passing"
        else:
            label = "below_threshold"
        return {
            "task": task,
            "value": val,
            "label": label,
            "formula": "revenue_growth_pct + fcf_margin_pct",
            "details": {},
        }

    if task == "sbc_burden":
        sbc = float(req["sbc_expense"])
        rev = float(req["revenue"])
        val = safe_pct(sbc, rev)
        assert val is not None
        if val >= 10.0:
            label = "elevated_dilution"
        elif val >= 5.0:
            label = "moderate_dilution"
        else:
            label = "disciplined"
        return {
            "task": task,
            "value": val,
            "label": label,
            "formula": "(sbc_expense / revenue) * 100",
            "details": {},
        }

    if task == "altman_z_double_prime":
        score, zone = compute_altman_z_double_prime(
            working_capital=float(req["working_capital"]),
            retained_earnings=float(req["retained_earnings"]),
            ebit=float(req["ebit"]),
            book_equity=float(req["book_equity"]),
            total_assets=float(req["total_assets"]),
            total_liabilities=float(req["total_liabilities"]),
        )
        assert score is not None
        return {
            "task": task,
            "value": score,
            "label": zone,
            "formula": "6.56*(WC/TA) + 3.26*(RE/TA) + 6.72*(EBIT/TA) + 1.05*(BookEquity/TotalLiabilities)",
            "details": {},
        }

    if task == "fx_convert":
        amount_usd = float(req["amount_usd"])
        rate = float(req["fx_rate"])
        target = str(req.get("target_currency") or "USD").upper()
        val = round(amount_usd * rate, 2)
        return {
            "task": task,
            "value": val,
            "label": target,
            "formula": "amount_usd * fx_rate",
            "details": {"amount_usd": amount_usd, "fx_rate": rate},
        }

    raise ValueError(f"Unsupported eval task: {task}")
