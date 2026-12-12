# SEC Analyst

**Did NVIDIA’s margins rise with revenue?** Choose **Open NVDA sample** and switch the chart from operating margin to net margin. Check the fiscal years in the XBRL ledger, then open the linked filing to inspect the original figures.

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
  <img src="./assets/preview.png" alt="Offline NVIDIA tear sheet with annual revenue, operating margin and a four-year ledger" width="1040" />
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

The service reads SEC EDGAR filings and XBRL facts through B3IQ. It uses Frankfurter for currency conversion and can run the financial calculations in an isolated Python sandbox. Inspect **Trace** and the calculation details before relying on a result. Live runs consume credits. The default public deployment shares saved tear sheets and allows visitors to delete them.

## API

- Submit `{"ticker_or_query":"NVDA","sample":true}` to `POST /api/analyses` for the example. Omit `sample` for regular analysis.
- Follow `GET /api/analyses/{id}/stream`, then read `GET /api/analyses/{id}` or download `GET /api/analyses/{id}/export.md`.
- [Evaluation cases](./evals/cases.jsonl) exercise the ratio calculations through `POST /api/eval`.

---

Apache-2.0 · Built on [B3IQ](https://b3iq.org) · [Browse all templates](https://b3iq.org/platform/templates)
