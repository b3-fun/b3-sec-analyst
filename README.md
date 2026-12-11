# b3-sec-analyst

<a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-sec-analyst">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg" />
    <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="36" />
  </picture>
</a>

![sec-analyst B3IQ Architecture](./assets/architecture.svg)

An SEC 10-K, 10-Q, and 8-K financial forensics desk built for B3IQ. Enter any US public ticker, company name, or CIK (`NVDA`, `AAPL`, `MSFT`, `PLTR`, `320193`) and the agent pulls primary XBRL facts from EDGAR, converts currencies using ECB reference rates, runs all ratio math inside an isolated `code-interpreter` sandbox (`egress: deny`), checks risk-factor disclosure shifts, and saves a complete tear sheet to SQLite.

No third-party paid API keys. No Vault connections to configure before deploy.

## Deploy in one command

```bash
npx b3iq deploy https://github.com/b3-fun/b3-sec-analyst
```

Or click **Deploy on B3IQ** above. B3IQ builds the `analyst` FastAPI service from `requirements.txt`, mounts a 2 GiB persistent volume at `/data` for SQLite WAL storage, attaches the `quant` `code-interpreter` sandbox (`1 vCPU`, `1024 MiB`), grants access to `io.b3os/sec-edgar`, `io.b3os/frankfurter`, Browsers, Render, and `b3os/default`, and locks the runtime service to `egress: deny` with a `$25` spend cap on port `8000`.

## What runs on B3IQ

| Capability | B3IQ primitive | External keys |
| --- | --- | --- |
| Company lookup, profiles, 10-K/10-Q/8-K search, XBRL facts | `io.b3os/sec-edgar` | None |
| ECB USD to EUR, GBP, and JPY FX normalization | `io.b3os/frankfurter` | None |
| Latest investor relations & earnings release scraping | B3IQ Browsers (`/v1/vision/search`, `/v1/vision/scrape`) | None |
| Verified financial math, restatement checks & SVG chart | `sandbox/quant` (`code-interpreter`, `egress: deny`) | None |
| Evidence-grounded institutional forensics memo | `model/b3os/default` (`/v1/infer/chat/completions`) | None (sandbox grant) |
| Shareable 2x PNG tear-sheet card | B3IQ Render (`/v1/render/screenshots`) | None |
| Persistent tear sheets & SSE trace replay | Volume `filings` at `/data/sec_analyst.db` (SQLite WAL) | None |

## Why the math runs in a sandbox

Language models drop digits and mix up 3-month vs 9-month 10-Q durations. `b3-sec-analyst` separates extraction from arithmetic.

The `analyst` service collects raw XBRL facts for up to 17 `us-gaap` and `dei` tags (`RevenueFromContractWithCustomerExcludingAssessedTax`, `Revenues`, `GrossProfit`, `OperatingIncomeLoss`, `NetIncomeLoss`, `NetCashProvidedByUsedInOperatingActivities`, `PaymentsToAcquirePropertyPlantAndEquipment`, `ShareBasedCompensation`, balance-sheet accounts, and diluted share counts). It writes that raw JSON to `/tmp/xbrl_input.json` inside a fresh ephemeral `code-interpreter` sandbox with `egress: deny`, runs a pure-Python verification script, captures stdout and the generated multi-period SVG chart, and deletes the sandbox inside a `finally` block whether execution succeeded or failed.

The script computes:

- Annual and TTM revenue, YoY growth, gross margin, operating margin (with YoY bps delta), and net margin
- Free cash flow (`OCF - |CapEx|`), FCF margin, and FCF-to-Net-Income conversion
- Stock-based compensation as a share of revenue and YoY diluted share count change
- Rule-of-40 (`YoY Revenue Growth + FCF Margin`, falling back to operating margin when FCF is absent)
- Altman Z''-score (`6.56*WC/TA + 3.26*RE/TA + 6.72*EBIT/TA + 1.05*BookEquity/TotalLiabilities`), returning `N/A` for filers missing current-asset splits instead of guessing
- Comparative XBRL restatement checks when a later filing revises a previously reported fiscal year by at least `0.5%` and `$1M`

Only after Python locks those numbers does `b3os/default` draft the institutional memo and flag qualitative shifts from EDGAR full-text probes (trailing 12 months vs prior 12 months across internal controls, tariffs/export controls, impairments/litigation, and capital allocation).

## Local development

Inside a B3IQ sandbox, `http://127.0.0.1:7700` handles auth through the sandbox grant with no secret variables. Outside a sandbox, point `B3IQ_API_URL` and `B3IQ_API_KEY` at your B3IQ gateway:

```bash
cp .env.example .env
# Edit B3IQ_API_URL and B3IQ_API_KEY in .env
uv run --with fastapi --with "uvicorn[standard]" --with httpx --with pydantic \
  uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000`. All frontend URLs are relative (`./styles.css`, `./app.js`, `./api/...`), so the UI also works behind B3IQ `/sbx/<host>/<port>/<token>/` prefixes.

To preview the UI offline without a gateway, opt in explicitly with `DEMO_MODE=1`:

```bash
DEMO_MODE=1 uv run --with fastapi --with "uvicorn[standard]" --with httpx --with pydantic \
  uvicorn app.main:app --host 127.0.0.1 --port 8000
```

When `DEMO_MODE` is unset or `0`, the server never substitutes sample data. Upstream errors are returned verbatim as structured JSON and persisted on the failed run.

## API reference

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/healthz` | Readiness probe returning SQLite status and runtime flags |
| `GET` | `/api/companies/search?q=NVDA` | Autocomplete SEC filers via `io.b3os/sec-edgar/search-companies` |
| `POST` | `/api/analyses` | Queue an analysis (`ticker_or_query`, `forms`, `currency`, `run_python_forensics`) |
| `GET` | `/api/analyses/{id}/stream` | Live Server-Sent Events trace with SQLite replay for late subscribers |
| `GET` | `/api/analyses` | List persisted tear sheets newest-first |
| `GET` | `/api/analyses/{id}` | Full tear sheet: KPIs, XBRL ledger, flags, risk shifts, memo, SVG chart, sandbox audit log |
| `GET` | `/api/analyses/{id}/export.md` | Download the tear sheet as GitHub-flavored Markdown |
| `POST` | `/api/analyses/{id}/render` | Capture a 1200x675 2x tear-sheet card via B3IQ Render (`/v1/render/screenshots`) |
| `DELETE` | `/api/analyses/{id}` | Remove a tear sheet and its trace events from SQLite |
| `POST` | `/api/eval` | Deterministic financial-math endpoint backing `evals/cases.jsonl` |

## Tests and evals

Run the unit and HTTP integration tests against the in-process mocked B3IQ gateway:

```bash
uv run --with fastapi --with uvicorn --with httpx --with pytest pytest -v
```

`b3iq.yaml` wires the `financial-math` eval suite to `evals/cases.jsonl` (12 cases covering YoY growth, margins, FCF conversion, Rule-of-40, SBC burden, Altman Z''-score, and ECB FX conversion).

## License

Apache-2.0. See [LICENSE](LICENSE).
