<p align="center">
  <img src="./assets/hero-banner.png" alt="SEC Financial Analyst on B3IQ" width="880" />
</p>

<p align="center">
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-sec-analyst">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;&nbsp;
  <a href="https://sec-analyst.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://sec-analyst.b3iq.app"><b>Live App</b></a> &middot;
  <a href="#live-walkthrough">Demo</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#b3iq-vs-diy-stack">B3IQ vs. DIY</a> &middot;
  <a href="#quickstart">Quickstart</a> &middot;
  <a href="https://b3iq.org/platform/templates">All Templates</a>
</p>

Enter any US ticker or CIK (`NVDA`, `AAPL`, `MSFT`, `PLTR`) to pull primary SEC EDGAR 10-K, 10-Q, and 8-K XBRL facts without API keys. An isolated Python microVM (`egress: deny`) verifies margins, free cash flow, Altman Z'', and currency conversions before exporting a PNG tear sheet.

<p align="center">
  <img src="./assets/preview.png" alt="SEC Financial Analyst live on B3IQ — NVIDIA CORP tear sheet" width="880" />
</p>

## Live Walkthrough

<p align="center">
  <img src="./assets/demo.gif" alt="SEC Financial Analyst animated walkthrough on sec-analyst.b3iq.app" width="880" />
</p>

<p align="center"><em>Pulling live SEC EDGAR XBRL facts and running sandboxed ratio verification on sec-analyst.b3iq.app.</em></p>

## Architecture

<p align="center">
  <img src="./assets/architecture.png" alt="SEC Financial Analyst B3IQ architecture" width="880" />
</p>

<p align="center"><em>Primary EDGAR filings and ECB FX flow straight into an isolated Python quant VM and 2 GiB SQLite tear-sheet archive.</em></p>

## B3IQ vs. DIY Stack

<p align="center">
  <img src="./assets/stack-comparison.png" alt="B3IQ vs. DIY Stack — SEC Financial Analyst" width="880" />
</p>

<p align="center"><em>Right-sized 512 MiB B3IQ service with Qwen 3.5 9B FP8 token parity (Dec 2026 list prices; solo hobby free tiers differ). Methodology and raw JSON in <a href="https://github.com/b3-fun/b3-platform-benchmarks">b3-fun/b3-platform-benchmarks</a>.</em></p>

<details>
<summary><strong>View full 3-tier cost breakdown (Solo / Team / Scale)</strong></summary>

<br/>

| Stack | Vendors | External Keys | Solo (100/mo) | Team (1,000/mo · 4 devs) | Scale (10,000/mo · 5 devs) |
| :--- | :---: | :---: | ---: | ---: | ---: |
| **B3IQ Platform** (`512 MiB` · `b3iq.yaml`) | **1** | **0** | `$6.34` | **`$12.46`** | `$73.67` |
| **Vercel + Turso + Browserless + OpenRouter** | 4 | 3 | `$0.19` | `$135.86` | `$287.60` |
| **Railway + E2B + Browserless + OpenRouter** | 4 | 3 | `$5.19` | `$197.08` | `$330.82` |

</details>

## Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-sec-analyst

# Local tests & offline demo
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/pytest -q
DEMO_MODE=1 .venv/bin/uvicorn app.main:app --port 8000
```

<details>
<summary><strong>Forensic checks, API & CI evals</strong></summary>

<br/>

- **Verified metrics:** YoY revenue growth, operating and net margin, FCF conversion, stock-based comp dilution, Rule-of-40, Altman Z'' score, restatement flags, and risk-factor diffs.
- **Keyless packs:** `io.b3os/sec-edgar` and `io.b3os/frankfurter` (`USD`, `EUR`, `GBP`, `JPY`).
- **Endpoints:** `GET /healthz`, `POST /api/analyses`, `GET /api/analyses/:id/stream` (SSE), `POST /api/eval`.
- **CI evals:** `b3iq.yaml` runs `evals/cases.jsonl` checking financial ratio math to `±0.02`.

</details>

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
