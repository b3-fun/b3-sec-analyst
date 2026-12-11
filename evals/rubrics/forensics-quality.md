# SEC Forensics Quality Rubric

An institutional SEC forensics tear sheet produced by `b3-sec-analyst` passes review when:

1. **Deterministic Arithmetic Grounding**: Every dollar figure, percentage, YoY delta, margin, FCF conversion ratio, Rule-of-40 score, and Altman Z''-score in the narrative matches the Python-computed XBRL verification table to within 0.02 percentage points. Zero LLM-invented math.
2. **Primary Source Provenance**: Claims reference specific SEC EDGAR XBRL tags (for example `us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax`, `us-gaap:OperatingIncomeLoss`), fiscal period end dates, form types (`10-K`, `10-Q`, `8-K`), and accession numbers.
3. **Earnings Quality & Risk Signal Coverage**: Material divergences between GAAP Net Income and Operating/Free Cash Flow, stock-based compensation burden above 8% of revenue, margin compression greater than 200 bps YoY, balance sheet leverage shifts, and XBRL restatement revisions are explicitly flagged with severity and metric references.
4. **Honest Missing-Data Handling**: When an issuer omits a GAAP concept (for example financial institutions without current-asset splits for Altman Z''-score, or pre-revenue issuers), the output reports `N/A` and explains why instead of estimating or substituting values.
5. **FX Transparency**: Non-USD reporting displays the exact ECB reference date and conversion rate from `io.b3os/frankfurter/latest-rates` alongside the original USD XBRL unit.
