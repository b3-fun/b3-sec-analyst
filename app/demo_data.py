from __future__ import annotations

from typing import Any

# Explicit offline DEMO_MODE=1 dataset ONLY used when DEMO_MODE=1 is explicitly enabled.
# Production runs with DEMO_MODE=0 NEVER silently substitute demo data.

DEMO_COMPANIES: dict[str, dict[str, Any]] = {
    "NVDA": {
        "cik": 1045810,
        "name": "NVIDIA CORP",
        "ticker": "NVDA",
        "tickers": ["NVDA"],
        "exchanges": ["Nasdaq"],
        "sic": "3674",
        "sic_description": "Semiconductors & Related Devices",
        "category": "Large accelerated filer",
        "fiscal_year_end": "0126",
        "state_of_incorporation": "DE",
        "business_address": "2788 SAN TOMAS EXPRESSWAY, SANTA CLARA, CA 95051",
        "former_names": [],
        "concepts": {
            "revenue": {
                "taxonomy": "us-gaap",
                "tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 26914000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18", "accession_number": "0001045810-22-000036"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 26974000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24", "accession_number": "0001045810-23-000017"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 60922000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21", "accession_number": "0001045810-24-000029"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 130497000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26", "accession_number": "0001045810-25-000023"},
                ],
            },
            "gross_profit": {
                "taxonomy": "us-gaap",
                "tag": "GrossProfit",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 17475000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 15356000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 44301000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 97858000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "operating_income": {
                "taxonomy": "us-gaap",
                "tag": "OperatingIncomeLoss",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 10041000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 4224000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 32972000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 81453000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "net_income": {
                "taxonomy": "us-gaap",
                "tag": "NetIncomeLoss",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 9752000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 4368000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 29760000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 72880000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "operating_cash_flow": {
                "taxonomy": "us-gaap",
                "tag": "NetCashProvidedByUsedInOperatingActivities",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 9108000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 5641000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 28090000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 64089000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "capex": {
                "taxonomy": "us-gaap",
                "tag": "PaymentsToAcquirePropertyPlantAndEquipment",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 976000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 1833000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 1069000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 3236000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "sbc": {
                "taxonomy": "us-gaap",
                "tag": "ShareBasedCompensation",
                "unit": "USD",
                "facts": [
                    {"start": "2021-02-01", "end": "2022-01-30", "value": 2004000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-03-18"},
                    {"start": "2022-01-31", "end": "2023-01-29", "value": 2709000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-02-24"},
                    {"start": "2023-01-30", "end": "2024-01-28", "value": 3549000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-02-21"},
                    {"start": "2024-01-29", "end": "2025-01-26", "value": 4737000000, "fiscal_year": 2025, "fiscal_period": "FY", "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "cash": {
                "taxonomy": "us-gaap",
                "tag": "CashAndCashEquivalentsAtCarryingValue",
                "unit": "USD",
                "facts": [
                    {"end": "2022-01-30", "value": 1990000000, "form": "10-K", "filed": "2022-03-18"},
                    {"end": "2023-01-29", "value": 3389000000, "form": "10-K", "filed": "2023-02-24"},
                    {"end": "2024-01-28", "value": 7280000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 8589000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "assets": {
                "taxonomy": "us-gaap",
                "tag": "Assets",
                "unit": "USD",
                "facts": [
                    {"end": "2022-01-30", "value": 44187000000, "form": "10-K", "filed": "2022-03-18"},
                    {"end": "2023-01-29", "value": 41182000000, "form": "10-K", "filed": "2023-02-24"},
                    {"end": "2024-01-28", "value": 65728000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 111601000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "liabilities": {
                "taxonomy": "us-gaap",
                "tag": "Liabilities",
                "unit": "USD",
                "facts": [
                    {"end": "2024-01-28", "value": 22750000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 32274000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "long_term_debt": {
                "taxonomy": "us-gaap",
                "tag": "LongTermDebt",
                "unit": "USD",
                "facts": [
                    {"end": "2024-01-28", "value": 8459000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 8463000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "current_assets": {
                "taxonomy": "us-gaap",
                "tag": "AssetsCurrent",
                "unit": "USD",
                "facts": [
                    {"end": "2025-01-26", "value": 80126000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "current_liabilities": {
                "taxonomy": "us-gaap",
                "tag": "LiabilitiesCurrent",
                "unit": "USD",
                "facts": [
                    {"end": "2025-01-26", "value": 18047000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "retained_earnings": {
                "taxonomy": "us-gaap",
                "tag": "RetainedEarningsAccumulatedDeficit",
                "unit": "USD",
                "facts": [
                    {"end": "2025-01-26", "value": 68038000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "equity": {
                "taxonomy": "us-gaap",
                "tag": "StockholdersEquity",
                "unit": "USD",
                "facts": [
                    {"end": "2025-01-26", "value": 79327000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
            "shares_diluted": {
                "taxonomy": "us-gaap",
                "tag": "WeightedAverageNumberOfDilutedSharesOutstanding",
                "unit": "shares",
                "facts": [
                    {"end": "2024-01-28", "value": 24940000000, "form": "10-K", "filed": "2024-02-21"},
                    {"end": "2025-01-26", "value": 24804000000, "form": "10-K", "filed": "2025-02-26"},
                ],
            },
        },
        "filings": [
            {
                "accession_number": "0001045810-25-000023",
                "form": "10-K",
                "filing_date": "2025-02-26",
                "period_ending": "2025-01-26",
                "description": "Annual report for fiscal year ended January 26, 2025",
                "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-25-000023-index.htm",
            },
            {
                "accession_number": "0001045810-24-000316",
                "form": "10-Q",
                "filing_date": "2024-11-20",
                "period_ending": "2024-10-27",
                "description": "Quarterly report for Q3 FY2025",
                "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-24-000316-index.htm",
            },
        ],
        "risk_shifts": [
            {
                "topic": "Supply Chain, Tariffs & Export Controls",
                "query": '"supply chain" OR "export controls" OR "tariffs"',
                "recent_12m_hits": 14,
                "prior_12m_hits": 8,
                "direction": "escalated",
                "filing_ref": "10-K (2025-02-26)",
                "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-25-000023-index.htm",
            },
            {
                "topic": "Capital Allocation & Dilution",
                "query": '"share-based compensation" OR "share repurchase"',
                "recent_12m_hits": 9,
                "prior_12m_hits": 9,
                "direction": "unchanged",
                "filing_ref": "10-K (2025-02-26)",
                "index_url": "https://www.sec.gov/Archives/edgar/data/1045810/0001045810-25-000023-index.htm",
            },
            {
                "topic": "Internal Controls & Restatements",
                "query": '"material weakness" OR "restatement" OR "going concern"',
                "recent_12m_hits": 0,
                "prior_12m_hits": 0,
                "direction": "unchanged",
                "filing_ref": None,
                "index_url": None,
            },
        ],
    },
    "AAPL": {
        "cik": 320193,
        "name": "Apple Inc.",
        "ticker": "AAPL",
        "tickers": ["AAPL"],
        "exchanges": ["Nasdaq"],
        "sic": "3571",
        "sic_description": "Electronic Computers",
        "category": "Large accelerated filer",
        "fiscal_year_end": "0928",
        "state_of_incorporation": "CA",
        "business_address": "ONE APPLE PARK WAY, CUPERTINO, CA 95014",
        "former_names": ["APPLE COMPUTER INC"],
        "concepts": {
            "revenue": {
                "taxonomy": "us-gaap",
                "tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
                "unit": "USD",
                "facts": [
                    {"start": "2021-09-26", "end": "2022-09-24", "value": 394328000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-10-28"},
                    {"start": "2022-09-25", "end": "2023-09-30", "value": 383285000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-11-03"},
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 391035000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01", "accession_number": "0000320193-24-000123"},
                ],
            },
            "gross_profit": {
                "taxonomy": "us-gaap",
                "tag": "GrossProfit",
                "unit": "USD",
                "facts": [
                    {"start": "2021-09-26", "end": "2022-09-24", "value": 170782000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-10-28"},
                    {"start": "2022-09-25", "end": "2023-09-30", "value": 169148000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-11-03"},
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 180683000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "operating_income": {
                "taxonomy": "us-gaap",
                "tag": "OperatingIncomeLoss",
                "unit": "USD",
                "facts": [
                    {"start": "2021-09-26", "end": "2022-09-24", "value": 119437000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-10-28"},
                    {"start": "2022-09-25", "end": "2023-09-30", "value": 114301000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-11-03"},
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 123216000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "net_income": {
                "taxonomy": "us-gaap",
                "tag": "NetIncomeLoss",
                "unit": "USD",
                "facts": [
                    {"start": "2021-09-26", "end": "2022-09-24", "value": 99803000000, "fiscal_year": 2022, "fiscal_period": "FY", "form": "10-K", "filed": "2022-10-28"},
                    {"start": "2022-09-25", "end": "2023-09-30", "value": 96995000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-11-03"},
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 93736000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "operating_cash_flow": {
                "taxonomy": "us-gaap",
                "tag": "NetCashProvidedByUsedInOperatingActivities",
                "unit": "USD",
                "facts": [
                    {"start": "2022-09-25", "end": "2023-09-30", "value": 110543000000, "fiscal_year": 2023, "fiscal_period": "FY", "form": "10-K", "filed": "2023-11-03"},
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 118254000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "capex": {
                "taxonomy": "us-gaap",
                "tag": "PaymentsToAcquirePropertyPlantAndEquipment",
                "unit": "USD",
                "facts": [
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 9447000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "sbc": {
                "taxonomy": "us-gaap",
                "tag": "ShareBasedCompensation",
                "unit": "USD",
                "facts": [
                    {"start": "2023-10-01", "end": "2024-09-28", "value": 11688000000, "fiscal_year": 2024, "fiscal_period": "FY", "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "cash": {
                "taxonomy": "us-gaap",
                "tag": "CashAndCashEquivalentsAtCarryingValue",
                "unit": "USD",
                "facts": [
                    {"end": "2023-09-30", "value": 29965000000, "form": "10-K", "filed": "2023-11-03"},
                    {"end": "2024-09-28", "value": 29943000000, "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "assets": {
                "taxonomy": "us-gaap",
                "tag": "Assets",
                "unit": "USD",
                "facts": [
                    {"end": "2023-09-30", "value": 352583000000, "form": "10-K", "filed": "2023-11-03"},
                    {"end": "2024-09-28", "value": 364980000000, "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "liabilities": {
                "taxonomy": "us-gaap",
                "tag": "Liabilities",
                "unit": "USD",
                "facts": [
                    {"end": "2024-09-28", "value": 308030000000, "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "long_term_debt": {
                "taxonomy": "us-gaap",
                "tag": "LongTermDebt",
                "unit": "USD",
                "facts": [
                    {"end": "2024-09-28", "value": 85750000000, "form": "10-K", "filed": "2024-11-01"},
                ],
            },
            "current_assets": {
                "taxonomy": "us-gaap",
                "tag": "AssetsCurrent",
                "unit": "USD",
                "facts": [{"end": "2024-09-28", "value": 152987000000, "form": "10-K", "filed": "2024-11-01"}],
            },
            "current_liabilities": {
                "taxonomy": "us-gaap",
                "tag": "LiabilitiesCurrent",
                "unit": "USD",
                "facts": [{"end": "2024-09-28", "value": 176392000000, "form": "10-K", "filed": "2024-11-01"}],
            },
            "retained_earnings": {
                "taxonomy": "us-gaap",
                "tag": "RetainedEarningsAccumulatedDeficit",
                "unit": "USD",
                "facts": [{"end": "2024-09-28", "value": -19154000000, "form": "10-K", "filed": "2024-11-01"}],
            },
            "equity": {
                "taxonomy": "us-gaap",
                "tag": "StockholdersEquity",
                "unit": "USD",
                "facts": [{"end": "2024-09-28", "value": 56950000000, "form": "10-K", "filed": "2024-11-01"}],
            },
            "shares_diluted": {
                "taxonomy": "us-gaap",
                "tag": "WeightedAverageNumberOfDilutedSharesOutstanding",
                "unit": "shares",
                "facts": [
                    {"end": "2023-09-30", "value": 15812547000, "form": "10-K", "filed": "2023-11-03"},
                    {"end": "2024-09-28", "value": 15408095000, "form": "10-K", "filed": "2024-11-01"},
                ],
            },
        },
        "filings": [
            {
                "accession_number": "0000320193-24-000123",
                "form": "10-K",
                "filing_date": "2024-11-01",
                "period_ending": "2024-09-28",
                "description": "Annual report for fiscal year ended September 28, 2024",
                "index_url": "https://www.sec.gov/Archives/edgar/data/320193/0000320193-24-000123-index.htm",
            },
        ],
        "risk_shifts": [
            {
                "topic": "Impairment, Litigation & Contingencies",
                "query": '"goodwill impairment" OR "contingent liabilities" OR "regulatory investigation"',
                "recent_12m_hits": 11,
                "prior_12m_hits": 7,
                "direction": "escalated",
                "filing_ref": "10-K (2024-11-01)",
                "index_url": "https://www.sec.gov/Archives/edgar/data/320193/0000320193-24-000123-index.htm",
            },
        ],
    },
}

DEMO_FX_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.9185,
    "GBP": 0.7862,
    "JPY": 151.40,
}


def demo_search_companies(query: str) -> dict[str, Any]:
    q = query.strip().lower()
    hits = []
    for entry in DEMO_COMPANIES.values():
        if q in entry["ticker"].lower() or q in entry["name"].lower() or q == str(entry["cik"]):
            hits.append(
                {
                    "cik": entry["cik"],
                    "name": f"{entry['name']} ({entry['ticker']})",
                    "tickers": entry["ticker"],
                }
            )
    if not hits:
        for entry in DEMO_COMPANIES.values():
            hits.append(
                {
                    "cik": entry["cik"],
                    "name": f"{entry['name']} ({entry['ticker']})",
                    "tickers": entry["ticker"],
                }
            )
    return {"total": len(hits), "companies": hits}


def demo_lookup_company(query: str) -> dict[str, Any]:
    q = query.strip().upper()
    if q in DEMO_COMPANIES:
        return DEMO_COMPANIES[q]
    for entry in DEMO_COMPANIES.values():
        if q in entry["name"].upper() or q == str(entry["cik"]):
            return entry
    return DEMO_COMPANIES["NVDA"]
