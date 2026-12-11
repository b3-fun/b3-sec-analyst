# SEC Financial Forensics Analyst

**Autonomous 10-K, 10-Q, and 8-K forensics desk on B3IQ.** Enter any US ticker or CIK (`NVDA`, `AAPL`, `MSFT`, `PLTR`) to pull primary SEC EDGAR XBRL filings, verify every financial ratio and SVG chart inside an isolated `code-interpreter` microVM (`egress: deny`), convert currencies via ECB FX, and persist tear sheets to SQLite.

<p>
  <a href="https://b3iq.org/deploy?repo=https://github.com/b3-fun/b3-sec-analyst">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/deploy-on-b3iq-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/deploy-on-b3iq-light.svg">
      <img alt="Deploy on B3IQ" src="./assets/deploy-on-b3iq-dark.svg" height="38">
    </picture>
  </a>&nbsp;
  <a href="https://sec-analyst.b3iq.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/try-live-demo-dark.svg">
      <source media="(prefers-color-scheme: light)" srcset="./assets/try-live-demo-light.svg">
      <img alt="Try Live Demo" src="./assets/try-live-demo-dark.svg" height="38">
    </picture>
  </a>
</p>

> **Try it live:** [sec-analyst.b3iq.app](https://sec-analyst.b3iq.app) · **Browse all templates:** [b3iq.org/platform/templates](https://b3iq.org/platform/templates)

![SEC Financial Forensics Analyst live on B3IQ — NVIDIA CORP tear sheet](./assets/preview.png)

### Live Walkthrough (Captured with B3IQ Render)

![SEC Analyst animated demo on sec-analyst.b3iq.app](./assets/demo.gif)

---

### Architecture

![SEC Analyst B3IQ Architecture](./assets/architecture.svg)

| B3IQ Primitive | Role in SEC Analyst | Keys Needed |
| :--- | :--- | :--- |
| **`io.b3os/sec-edgar`** | Resolves tickers/CIKs, pulls recent 10-K/10-Q/8-K filings and XBRL company facts | None |
| **`io.b3os/frankfurter`** | Live ECB reference FX rates for multi-currency tear sheets (`USD`, `EUR`, `GBP`, `JPY`) | None |
| **Warm `code-interpreter`** | Isolated Python microVM (`1024 MiB`, `egress: deny`) verifies growth, FCF, Altman Z'', SBC & SVG charts | None |
| **Platform Inference** | `b3os/default` synthesizes risk-factor diffs and executive forensic commentary | None |
| **Render + SQLite Volume** | Studio PNG tear-sheet export + `2 GiB` persistent `/data` SQLite history | None |

---

### Quickstart

```bash
# Deploy directly from GitHub on B3IQ (zero secrets required)
npx b3iq deploy https://github.com/b3-fun/b3-sec-analyst

# Or run locally with tests
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/pytest -q
DEMO_MODE=1 .venv/bin/uvicorn app.main:app --port 8000
```

<details>
<summary><strong>API, Forensic Checks & Evals</strong></summary>

- **Checks:** YoY revenue growth, operating & net margin, FCF conversion, stock-based comp dilution, Rule-of-40, Altman Z'' distress score, XBRL restatement checks, and filing redline diffs.
- **Endpoints:** `GET /healthz`, `POST /api/analyses`, `GET /api/analyses/:id/stream` (SSE), `POST /api/eval`.
- **CI Evals:** `b3iq.yaml` runs `evals/cases.jsonl` verifying financial math accuracy to `±0.02`.

</details>

Apache-2.0 · Built with [B3IQ](https://b3iq.org)
