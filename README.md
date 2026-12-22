# SEC Analyst

Explore a company’s SEC filings. Compare revenue and margins across years, then trace the numbers to their original filings.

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
  <a href="https://sec-analyst.b3iq.app"><img src="./assets/preview.png" alt="NVIDIA sample sheet comparing revenue and operating margin over four fiscal years" width="1040" /></a>
</p>

## Read a tear sheet

- **Annual results** puts revenue and the selected margin on separate scales. The ledger lists values for each fiscal year.
- **Red flags** lists checks that triggered. A clean result covers only the checks and periods with usable data.
- **EDGAR full-text matches** compares two consecutive annual search windows. Open **Search evidence** to see the query and filing links. A missing or incomplete count makes the comparison unknown.

## Run locally

From the repository root with Python 3.11 or newer, run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q
DEMO_MODE=1 DATA_DIR=./data/demo .venv/bin/python -m uvicorn app.main:app --port 8000
```

Open [localhost:8000](http://localhost:8000). **Demo mode** supports NVDA and AAPL. The figures, disclosures and exchange rates are illustrative. Sample exports retain the offline label.

## Run live

Deploy your fork with [b3iq.yaml](./b3iq.yaml). Enter a ticker, company name or CIK and choose **Analyze**. The sample button always uses saved data.

The service reads SEC EDGAR filings and XBRL facts through B3IQ. It uses Frankfurter for currency conversion and can run the financial calculations in an isolated Python sandbox. Inspect **Trace** and the calculation details before relying on a result. Live runs consume credits. The app opens with a link you share: run `b3iq app link` for one. Everyone with it sees the same saved tear sheets and can delete them. To let anyone in, set `access: public` in the manifest, which needs credit on your account.

## API

- Submit `{"ticker_or_query":"NVDA","sample":true}` to `POST /api/analyses` for the example. Omit `sample` for regular analysis.
- Follow `GET /api/analyses/{id}/stream`, then read `GET /api/analyses/{id}` or download `GET /api/analyses/{id}/export.md`.
- [Evaluation cases](./evals/cases.jsonl) exercise the ratio calculations through `POST /api/eval`.

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
