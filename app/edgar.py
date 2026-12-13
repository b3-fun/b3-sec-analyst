from __future__ import annotations

import asyncio
import re
from datetime import date, timedelta
from typing import Any

from app.b3iq_client import B3IQClient, B3IQError

# Ordered XBRL candidate tags per canonical financial metric (primary tag first, fallbacks only on 404/empty).
CONCEPT_CANDIDATES: dict[str, list[tuple[str, str, str]]] = {
    "revenue": [
        ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax", "USD"),
        ("us-gaap", "Revenues", "USD"),
        ("us-gaap", "SalesRevenueNet", "USD"),
    ],
    "gross_profit": [
        ("us-gaap", "GrossProfit", "USD"),
    ],
    "cost_of_revenue": [
        ("us-gaap", "CostOfGoodsAndServicesSold", "USD"),
        ("us-gaap", "CostOfRevenue", "USD"),
    ],
    "operating_income": [
        ("us-gaap", "OperatingIncomeLoss", "USD"),
    ],
    "net_income": [
        ("us-gaap", "NetIncomeLoss", "USD"),
    ],
    "operating_cash_flow": [
        ("us-gaap", "NetCashProvidedByUsedInOperatingActivities", "USD"),
        ("us-gaap", "OperatingCashFlow", "USD"),
    ],
    "capex": [
        ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment", "USD"),
    ],
    "sbc": [
        ("us-gaap", "ShareBasedCompensation", "USD"),
        ("us-gaap", "AllocatedShareBasedCompensationExpense", "USD"),
    ],
    "cash": [
        ("us-gaap", "CashAndCashEquivalentsAtCarryingValue", "USD"),
        ("us-gaap", "CashCashEquivalentsAndShortTermInvestments", "USD"),
    ],
    "assets": [
        ("us-gaap", "Assets", "USD"),
    ],
    "liabilities": [
        ("us-gaap", "Liabilities", "USD"),
    ],
    "long_term_debt": [
        ("us-gaap", "LongTermDebt", "USD"),
        ("us-gaap", "LongTermDebtNoncurrent", "USD"),
    ],
    "current_assets": [
        ("us-gaap", "AssetsCurrent", "USD"),
    ],
    "current_liabilities": [
        ("us-gaap", "LiabilitiesCurrent", "USD"),
    ],
    "retained_earnings": [
        ("us-gaap", "RetainedEarningsAccumulatedDeficit", "USD"),
    ],
    "equity": [
        ("us-gaap", "StockholdersEquity", "USD"),
    ],
    "shares_diluted": [
        ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding", "shares"),
        ("dei", "EntityCommonStockSharesOutstanding", "shares"),
    ],
}

# Forensic disclosure & footnote shift probes run against EDGAR full-text search
RISK_PROBES: list[tuple[str, str]] = [
    ("Internal Controls & Restatements", '"material weakness" OR "restatement" OR "going concern"'),
    ("Supply Chain, Tariffs & Export Controls", '"supply chain" OR "export controls" OR "tariffs"'),
    ("Impairment, Litigation & Contingencies", '"goodwill impairment" OR "contingent liabilities" OR "regulatory investigation"'),
    ("Capital Allocation & Dilution", '"share-based compensation" OR "share repurchase" OR "convertible senior notes"'),
]


def normalize_company_query(query: str) -> str:
    """Accept common ticker and CIK notation without rewriting ordinary company names."""
    query = query.strip()
    cik = re.fullmatch(r"(?:CIK\s*:?\s*)?([0-9]{1,10})", query, re.I)
    if cik:
        return str(int(cik[1]))
    ticker = re.fullmatch(r"(?:\$|(?:NASDAQ|NYSE|AMEX)\s*:\s*)([A-Z][A-Z0-9.-]{0,12})", query, re.I)
    return ticker[1].upper() if ticker else query


def _pick_best_company_match(query: str, companies: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not companies:
        return None
    q_upper = query.strip().upper()
    # 1. Exact ticker match
    for comp in companies:
        raw_tickers = str(comp.get("tickers") or "")
        tickers = [t.strip().upper() for t in raw_tickers.split(",") if t.strip()]
        if q_upper in tickers:
            return comp
    # 2. Exact CIK match
    if q_upper.isdigit():
        q_cik = int(q_upper)
        for comp in companies:
            if int(comp.get("cik") or 0) == q_cik:
                return comp
    # A partial name can match several unrelated issuers. Never pick one by result order.
    def name(value: str) -> str:
        value = re.sub(r"\s+\([^()]+\)$", "", value.strip().upper())
        return re.sub(r"[^A-Z0-9]", "", value)

    exact = [c for c in companies if name(str(c.get("name") or "")) == name(query)]
    if len(exact) == 1:
        return exact[0]
    # "Apple" should still find "Apple Inc. (AAPL)" ahead of unrelated name matches.
    suffixes = ("INC", "CORP", "CORPORATION", "INCORPORATED", "LTD", "LIMITED", "PLC")
    legal_names = {name(query) + suffix for suffix in suffixes}
    matches = [c for c in companies if name(str(c.get("name") or "")) in legal_names]
    if not exact and len(matches) == 1:
        return matches[0]
    return companies[0] if len(companies) == 1 else None


async def search_companies_live(client: B3IQClient, query: str) -> dict[str, Any]:
    res = await client.call_action(
        "io.b3os/sec-edgar/search-companies",
        {"query": query},
    )
    out = res.output if isinstance(res.output, dict) else {}
    raw_list = out.get("companies") if isinstance(out.get("companies"), list) else []
    companies = [
        {
            "cik": int(c["cik"]),
            "name": str(c.get("name") or ""),
            "tickers": c.get("tickers"),
        }
        for c in raw_list
        if isinstance(c, dict) and c.get("cik") is not None
    ]
    return {
        "total": int(out.get("total") or len(companies)),
        "companies": companies,
        "duration_ms": res.duration_ms,
    }


async def resolve_company_profile(client: B3IQClient, query: str) -> dict[str, Any]:
    """Resolve ticker/name/CIK -> SEC company profile and recent filings."""
    stripped = normalize_company_query(query)
    if stripped.isdigit():
        cik = int(stripped)
        matched_hint: dict[str, Any] = {"cik": cik, "name": f"CIK {cik}", "tickers": None}
    else:
        search = await search_companies_live(client, stripped)
        matched_hint = _pick_best_company_match(stripped, search["companies"]) or {}
        if search["companies"] and not matched_hint:
            raise B3IQError(
                status=422, code="company_ambiguous",
                detail="Several SEC filers match. Choose a company from the suggestions or enter its ticker or CIK.",
                endpoint="/v1/actions/call",
            )
        if not matched_hint.get("cik"):
            raise B3IQError(
                status=404,
                code="company_not_found",
                detail=f"No SEC EDGAR filer matched '{query}'. Try a US ticker like NVDA, AAPL, MSFT, or PLTR.",
                endpoint="/v1/actions/call",
            )
        cik = int(matched_hint["cik"])

    profile_res = await client.call_action(
        "io.b3os/sec-edgar/get-company",
        {"cik": cik, "limit": 25},
    )
    profile = profile_res.output if isinstance(profile_res.output, dict) else {}
    if not profile or (profile.get("cik") is not None and str(profile["cik"]).lstrip("0") != str(cik)):
        raise B3IQError(
            status=502, code="company_mismatch",
            detail="SEC EDGAR did not return a matching company profile. Check the CIK and retry.",
            endpoint="/v1/actions/call",
        )
    tickers = profile.get("tickers") if isinstance(profile.get("tickers"), list) else []
    primary_ticker = (
        str(tickers[0]).upper()
        if tickers
        else (
            str(matched_hint.get("tickers") or "").split(",")[0].strip().upper()
            or f"CIK{cik}"
        )
    )
    return {
        "cik": int(profile.get("cik") or cik),
        "name": str(profile.get("name") or matched_hint.get("name") or primary_ticker),
        "ticker": primary_ticker,
        "tickers": tickers or [primary_ticker],
        "exchanges": [e for e in (profile.get("exchanges") or []) if e],
        "sic": profile.get("sic"),
        "sic_description": profile.get("sic_description"),
        "category": profile.get("category"),
        "fiscal_year_end": profile.get("fiscal_year_end"),
        "state_of_incorporation": profile.get("state_of_incorporation"),
        "business_address": profile.get("business_address"),
        "former_names": profile.get("former_names") or [],
        "recent_filings": profile.get("recent_filings") or [],
        "duration_ms": profile_res.duration_ms,
    }


async def fetch_xbrl_concepts(
    client: B3IQClient,
    cik: int,
    *,
    limit: int = 48,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Fetch canonical XBRL concept series while staying polite under SEC's 10 req/s policy."""
    sem = asyncio.Semaphore(3)
    concepts: dict[str, dict[str, Any]] = {}
    call_log: list[dict[str, Any]] = []

    async def _fetch_one(metric: str, candidates: list[tuple[str, str, str]]) -> None:
        async with sem:
            for taxonomy, tag, unit in candidates:
                try:
                    res = await client.call_action(
                        "io.b3os/sec-edgar/get-concept",
                        {
                            "cik": cik,
                            "taxonomy": taxonomy,
                            "tag": tag,
                            "unit": unit,
                            "limit": limit,
                        },
                    )
                    out = res.output if isinstance(res.output, dict) else {}
                    facts = out.get("facts") if isinstance(out.get("facts"), list) else []
                    call_log.append(
                        {
                            "metric": metric,
                            "tag": f"{taxonomy}:{tag}",
                            "unit": unit,
                            "fact_count": len(facts),
                            "duration_ms": res.duration_ms,
                            "status": "ok" if facts else "empty",
                        }
                    )
                    if facts:
                        concepts[metric] = {
                            "taxonomy": taxonomy,
                            "tag": tag,
                            "label": out.get("label") or tag,
                            "unit": out.get("unit") or unit,
                            "facts": facts,
                        }
                        return
                except B3IQError as exc:
                    is_not_found = (
                        exc.status == 404
                        or exc.code == "not_found"
                        or (exc.pack_error and exc.pack_error.get("code") == "not_found")
                    )
                    call_log.append(
                        {
                            "metric": metric,
                            "tag": f"{taxonomy}:{tag}",
                            "unit": unit,
                            "fact_count": 0,
                            "status": "not_found" if is_not_found else f"error:{exc.code}",
                        }
                    )
                    if not is_not_found:
                        # Non-404 errors (rate limit, upstream down) stop fallback probing for this metric
                        return
                await asyncio.sleep(0.05)

    await asyncio.gather(*[_fetch_one(m, cands) for m, cands in CONCEPT_CANDIDATES.items()])
    return concepts, call_log


async def fetch_fx_rates(client: B3IQClient, target_currency: str) -> dict[str, Any]:
    """Fetch ECB FX rates via io.b3os/frankfurter/latest-rates."""
    target = target_currency.upper()
    if target == "USD":
        return {
            "base": "USD",
            "target": "USD",
            "rate": 1.0,
            "date": date.today().isoformat(),
            "rates": {"USD": 1.0},
            "source": "native_usd",
        }

    res = await client.call_action(
        "io.b3os/frankfurter/latest-rates",
        {"base": "USD", "symbols": ["EUR", "GBP", "JPY"]},
    )
    out = res.output if isinstance(res.output, dict) else {}
    rates = out.get("rates") if isinstance(out.get("rates"), dict) else {}
    rate_val = rates.get(target)
    if rate_val is None:
        raise B3IQError(
            status=502,
            code="fx_rate_missing",
            detail=f"Frankfurter ECB response did not contain a rate for {target}.",
            endpoint="/v1/actions/call",
        )
    return {
        "base": str(out.get("base") or "USD"),
        "target": target,
        "rate": float(rate_val),
        "date": str(out.get("date") or date.today().isoformat()),
        "rates": rates,
        "duration_ms": res.duration_ms,
        "source": "io.b3os/frankfurter/latest-rates",
    }


async def fetch_filings_and_risk_shifts(
    client: B3IQClient,
    cik: int,
    forms: list[str],
    recent_filings: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pull company filings via search-filings and compare recent vs prior 12m risk-topic disclosures."""
    today = date.today()
    # Search endpoints include both dates. Keep the periods equal and disjoint.
    one_year_ago = today - timedelta(days=364)
    two_years_ago = one_year_ago - timedelta(days=365)

    filings: list[dict[str, Any]] = []
    seen_acc: set[str] = set()

    # 1. Filtered filings from search-filings (without query = company's filings of selected forms, newest first)
    try:
        res = await client.call_action(
            "io.b3os/sec-edgar/search-filings",
            {
                "forms": forms,
                "ciks": [cik],
                "start_date": two_years_ago.isoformat(),
                "end_date": today.isoformat(),
            },
        )
        out = res.output if isinstance(res.output, dict) else {}
        for hit in (out.get("hits") or [])[:15]:
            if not isinstance(hit, dict):
                continue
            acc = str(hit.get("accession_number") or "")
            if acc and acc in seen_acc:
                continue
            if acc:
                seen_acc.add(acc)
            filings.append(
                {
                    "accession_number": acc,
                    "form": str(hit.get("form") or ""),
                    "filing_date": str(hit.get("file_date") or ""),
                    "period_ending": hit.get("period_ending"),
                    "description": hit.get("file_description") or hit.get("file_type") or hit.get("form"),
                    "index_url": hit.get("index_url"),
                }
            )
    except B3IQError:
        pass

    # Merge matching recent filings from get-company if search-filings returned sparse results
    wanted_forms = {f.upper() for f in forms}
    for rf in recent_filings:
        form = str(rf.get("form") or "").upper()
        acc = str(rf.get("accession_number") or "")
        if form not in wanted_forms or (acc and acc in seen_acc):
            continue
        if acc:
            seen_acc.add(acc)
        filings.append(
            {
                "accession_number": acc,
                "form": form,
                "filing_date": str(rf.get("filing_date") or ""),
                "period_ending": rf.get("report_date"),
                "description": rf.get("description") or rf.get("primary_document") or form,
                "index_url": rf.get("index_url"),
            }
        )

    filings.sort(key=lambda x: x.get("filing_date") or "", reverse=True)
    filings = filings[:15]

    # 2. Compare risk-factor / footnote mentions in recent 12m vs prior 12m via EDGAR full-text search
    sem = asyncio.Semaphore(2)
    async def _search(query: str, start: date, end: date) -> dict[str, Any]:
        window: dict[str, Any] = {
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "status": "unavailable", "count": None,
        }
        try:
            response = await client.call_action(
                "io.b3os/sec-edgar/search-filings",
                {
                    "query": query, "forms": forms, "ciks": [cik],
                    "start_date": window["start_date"], "end_date": window["end_date"],
                },
            )
        except B3IQError:
            return window
        output = response.output
        if response.upstream_status is not None and not 200 <= response.upstream_status < 300:
            return window
        if not isinstance(output, dict) or output.get("error"):
            return window

        # Hits are a page of samples. Only an explicit, exact total can establish zero.
        total = output.get("total")
        if isinstance(total, str) and total.isascii() and total.isdigit() and len(total) <= 16:
            total = int(total)
        hits = output.get("hits", [])
        if type(total) is not int or total < 0 or not isinstance(hits, list) or len(hits) > total:
            return window
        if output.get("total_is_lower_bound") is True:
            return {**window, "status": "lower_bound", "minimum": total}
        if output.get("total_is_lower_bound", False) is not False:
            return window

        window.update(status="exact", count=total)
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            filed = str(hit.get("file_date") or "")
            if filed and not window["start_date"] <= filed <= window["end_date"]:
                continue
            url = hit.get("index_url")
            if not isinstance(url, str) or not url.startswith(("https://www.sec.gov/", "https://sec.gov/")):
                continue
            window["filing_ref"] = " · ".join(str(v) for v in (hit.get("form"), filed) if v)
            window["index_url"] = url
            break
        return window

    async def _probe_topic(topic: str, query: str) -> dict[str, Any]:
        async with sem:
            recent = await _search(query, one_year_ago, today)
            await asyncio.sleep(0.05)
            prior = await _search(query, two_years_ago, one_year_ago - timedelta(days=1))

        current, previous = recent["count"], prior["count"]
        if current is None or previous is None:
            direction = "unknown"
        elif current > 0 and previous == 0:
            direction = "new"
        elif current > previous:
            direction = "escalated"
        elif current < previous:
            direction = "reduced"
        else:
            direction = "unchanged"

        return {
            "topic": topic,
            "query": query,
            "recent_12m_hits": current,
            "prior_12m_hits": previous,
            "recent_search": recent,
            "prior_search": prior,
            "direction": direction,
            "filing_ref": recent.get("filing_ref"),
            "index_url": recent.get("index_url"),
        }

    shifts = await asyncio.gather(*(_probe_topic(t, q) for t, q in RISK_PROBES))
    return filings, shifts
