# CIM Screener and Deal Memo Drafter

<!-- INLINE VIDEO URL -->

[![Preview of the CIM Screener and Deal Memo Drafter dashboard](docs/media/demo-preview.gif)](docs/media/demo.mp4)

[▶ Watch the full demo with narration and captions (MP4, 1 min 18 sec)](docs/media/demo.mp4)

*See whether a business fits a buyer’s criteria, spot the risks and turn the broker’s figures into a one-page investment memo.*

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-245777)
[![MIT licence](https://img.shields.io/badge/licence-MIT-00786e)](LICENSE)
[![Tests](https://github.com/uwaysm/cim-screener-deal-memo/actions/workflows/tests.yml/badge.svg)](https://github.com/uwaysm/cim-screener-deal-memo/actions/workflows/tests.yml)

## What it does

When a broker sends over a business for sale, the first question is whether it’s worth a meeting. The broker usually shares a short summary, called a teaser, or a longer sales document, called a confidential information memorandum (CIM). This tool pulls out the business’s sales, earnings and asking price, checks them against the buyer’s criteria and flags risks such as relying on one customer for a large share of sales. It drafts a one-page investment memo with page references, questions for management and a recommendation for the analyst to review.

## Why it matters

- **Makes deals easier to compare.** The same checks show where each business meets the buyer’s requirements, where it falls short and what’s still unknown.
- **Puts the price in context.** The buyer can see how the asking price compares with annual earnings and how much the seller’s adjustments add to those earnings.
- **Gives the analyst a starting point for a call.** If one customer accounts for 38% of sales, when does that contract come up for renewal?
- **Makes the figures easy to check.** A colleague can trace a number back to the page and wording in the broker’s document.

## Screenshots

**Moonleaf Dental Group meets just two of the buyer’s six criteria, so the draft recommends passing on the deal.**

![Dashboard showing Moonleaf’s revenue, earnings, margin and asking price relative to earnings above the six checks](docs/img/dashboard.png)

**The source evidence shows where the broker says one customer accounts for 38% of revenue.**

![Extracted figures with page numbers, confidence labels and the original wording about the largest customer on page 1](docs/img/detail.png)

**The red flags show that revenue fell from A$11m to A$9.9m and the founder is the sole licence holder.**

![Expanded red flags citing the revenue decline on page 2 and the business’s reliance on its founder on page 1](docs/img/risks.png)

**The draft memo brings three years of financial results, the asking price and the buyer’s checks together on one page.**

![Moonleaf draft memo showing the business snapshot, 2023 to 2025 financial summary, valuation and start of the scorecard](docs/img/memo.png)

## Results at a glance

Figures from the bundled sample deal, **Moonleaf Dental Group, a fictional Brisbane business**. All amounts are in Australian dollars. The buyer measures earnings before interest, tax, depreciation and amortisation (EBITDA).

| | Sample deal |
| --- | ---: |
| 2025 revenue | A$9,900,000 (down 10% from 2024) |
| Reported EBITDA | A$1,188,000 |
| Adjusted EBITDA | A$1,800,000 (A$612,000 above reported earnings) |
| EBITDA as a share of revenue | 12% (buyer’s minimum 15%) |
| Asking price | A$8,316,000 |
| Asking price as a multiple of reported EBITDA | 7.0 times (buyer’s maximum 5.5 times) |
| Largest customer’s share of revenue | 38% (buyer’s maximum 25%) |
| Buyer’s criteria met | 2 of 6 (earnings and location) |
| Red flags | 7 |
| Draft recommendation | Pass (decline the deal) |

*The sample business and all its figures are fictional and for demonstration only.*

## Key features

- **Three sample deals.** Try a fire protection business, a dental group or a logistics company, or upload a text-based PDF, Markdown or plain text file.
- **Source evidence.** Check the page, original wording and confidence label for each extracted figure.
- **Buyer’s scorecard.** See the result and reason for each check, including any gaps in the source data.
- **Red flags.** Review falling sales or margins, large adjustments to earnings, reliance on a customer or key person, missing figures and mentions of legal disputes.
- **One-page memo.** Add analyst notes and follow-up questions, then download the draft as a PDF or Markdown file.
- **Formatted Excel workbook** with four sheets for a single deal or a batch of deals.
- **Works offline** with no accounts, API keys or paid services.

---

## For developers

### Quickstart

Use Python 3.11 or newer and run these commands from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
cim-screener screen --cim samples/cim_dental_group.pdf --criteria criteria/search_fund_criteria.yaml --out exports/memo_dental_group
streamlit run app/streamlit_app.py
```

### Command line

```bash
cim-screener extract --cim samples/cim_dental_group.pdf
cim-screener screen --cim samples/cim_dental_group.pdf --criteria criteria/search_fund_criteria.yaml --out exports/memo_dental_group
cim-screener batch --dir samples --criteria criteria/search_fund_criteria.yaml --out exports/batch.xlsx
```

`extract` prints the figures with page references and confidence labels. `screen` also prints the memo and appends `.md`, `.pdf` and `.xlsx` to the output name. `batch` screens supported files in one directory, skips the README and writes one combined Excel workbook.

### Inputs and sample data

Use a PDF with selectable text or a UTF-8 Markdown or plain text file. Scanned documents need optical character recognition first. Follow [the logistics teaser](samples/teaser_logistics.md) for labelled facts and a financial table with one column per year and one row per metric. Run `python scripts/generate_samples.py` to regenerate the fictional [dental group](samples/cim_dental_group.pdf) and [fire protection](samples/cim_fire_protection.pdf) PDFs offline.

[`criteria/search_fund_criteria.yaml`](criteria/search_fund_criteria.yaml) sets the dashboard’s six checks. Use inclusive `min` and `max` limits, decimals for percentages (0.15 for 15%) and an `allowed` list for locations. The CLI accepts a different file with `--criteria`.

### Screening conventions

- The latest financial year supplies the headline figures. Revenue growth and changes in EBITDA margin compare the two most recent periods.
- EBITDA margin divides reported EBITDA by revenue. The asking multiple divides the asking price by reported EBITDA.
- Missing inputs or a zero or negative denominator prevent a ratio calculation. Checks with insufficient data return **Unknown**.
- Red flags run independently of the buyer’s criteria. They include a customer contributing more than 25% of revenue and adjusted EBITDA exceeding reported EBITDA by more than 20%. Check keyword matches against the cited text.
- Two or more failed checks give **Pass** (decline the deal). Otherwise, a failed or unknown check or any red flag gives **Review further**. If all checks pass and there are no flags, the draft recommends **Proceed to NDA** (a non-disclosure agreement).

### Excel export

The four sheets are **Extracted metrics** (value, page, source snippet and confidence), **Criteria checks** (status, reason, page and recommendation), **Red flags** (risk, evidence and page) and **Financial summary** (annual figures and EBITDA margin).

### Project layout

```
src/cim_screener/             document loading, extraction, criteria, red flags, memo, exports and CLI
src/cim_screener/templates/   Jinja2 memo template
app/                          Streamlit dashboard
samples/                      fictional Australian CIMs and teaser
criteria/                     buyer’s screening rules in YAML
scripts/                      sample generator, demo recorder and screenshot capture
tests/                        pytest suite
```

### Tests and CI

```bash
pytest -q
```

44 offline tests cover sample generation, number parsing, extraction and page references, criteria, red flags, recommendations, memo and Excel exports, the CLI, the dashboard and the demo scripts. GitHub Actions runs the suite on Python 3.11 and 3.12.

### Demo video

`python scripts/record_demo.py` records the narrated walkthrough (Playwright, Piper TTS and FFmpeg) to `docs/media/demo.mp4` and `docs/media/demo-preview.gif`. `python scripts/capture_screenshots.py <app-url>` refreshes the screenshots from a running dashboard.

## Licence

[MIT licence](LICENSE) © 2026 Uways Minty · [Project on GitHub](https://github.com/uwaysm/cim-screener-deal-memo)
