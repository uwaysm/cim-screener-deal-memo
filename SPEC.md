# SPEC.md: CIM Screener and Deal Memo Drafter

## Purpose
Helps an analyst screen an inbound deal quickly. It reads a confidential information memorandum (CIM) or teaser, pulls out the key financials and business facts with page references, checks them against the searcher's criteria, flags risks, and drafts a one-page investment memo for human review. Generation is offline and rule-based or template-based: no LLM API.

Portfolio project by Uways Minty, aimed at search fund (ETA), private equity and boutique M&A analyst and intern roles.

## Stack
- Python 3.11+
- pdfplumber for PDF text and table extraction
- pandas
- Jinja2 for memo templates
- PyYAML for criteria
- openpyxl for Excel export
- Streamlit for the UI
- reportlab or fpdf2 (or matplotlib PdfPages) to generate the fictional sample PDFs, if needed
- Optional: Markdown and DOCX memo output
- pytest

## Repository layout
```
Pyproject.toml
.gitignore
README.md
LICENSE
AGENTS.md
SPEC.md
.github/workflows/tests.yml
Samples/
  cim_fire_protection.pdf      # fictional CIM
  cim_dental_group.pdf         # fictional CIM
  teaser_logistics.md          # fictional markdown teaser
  README.md                    # states samples are fictional
Scripts/generate_samples.py    # regenerates the sample PDFs offline
Criteria/search_fund_criteria.yaml
Src/cim_screener/
  __init__.py
  ingest.py        # PDF and markdown loading, page text
  extract.py       # metrics, business facts, with page references
  criteria.py      # criteria loading and checks
  redflags.py      # red flag rules
  memo.py          # memo drafting from templates
  export.py        # Excel / markdown / PDF memo output
  cli.py
Templates/memo.md.j2
App/streamlit_app.py
Tests/
```

## Common engineering requirements
- `pyproject.toml`: package `cim_screener`, Python >= 3.11, dependencies, `dev` extra with pytest, console script `cim-screener`.
- `src/cim_screener/`: package modules with type hints.
- `app/streamlit_app.py`: Streamlit UI.
- `.github/workflows/tests.yml`: on push and pull_request, Python 3.11 and 3.12 matrix, `pip install -e ".[dev]"`, `pytest`.
- `tests/`: pytest, fast, offline.
- `.gitignore` already ignores `.venv/`, caches, `exports/`.
- Minimal `README.md` already exists; keep it minimal.

## Sample data (fictional, AUD)
Generate 2–3 fictional CIMs/teasers for Australian SMEs, e.g. "Swan Coastal Fire Protection" (Perth fire services), a dental group and a logistics teaser. Each contains: business overview, products/services, location, ownership and reason for sale, employees, customers and concentration, financial summary table for 3 years (revenue, gross profit, EBITDA, adjusted EBITDA, net profit), add-backs, asking price or price guidance, and risks. Include deliberate issues in at least one sample (e.g. customer concentration above 25%, declining revenue, large add-backs, owner-dependent operations) so red flags trigger. Commit the generated PDFs and the generator script. Mark every page "Sample – fictional".

All sample data must be clearly fictional and labelled as sample data.

## Functional requirements
1. **Ingest.** Read PDF (pdfplumber) and Markdown/text. Keep page numbers for citations.
2. **Extraction.** Extract revenue, gross profit, EBITDA, adjusted EBITDA, margins, growth, asking price, implied multiple, employees, location, industry, year founded, ownership, reason for sale, customer concentration, recurring revenue share. Handle formats like "A$4.2m", "$4,200,000", "4.2 million", "(1.2)" negatives. Record the source page and the text snippet for each extracted value, plus a confidence level. Missing values stay missing.
3. **Criteria check.** Load YAML criteria (e.g. EBITDA A$1–5m, revenue growth >= 0, EBITDA margin >= 15%, asking multiple <= 5.5x, customer concentration <= 25%, location). Each check returns pass / fail / unknown with a reason.
4. **Red flags.** Rule-based flags: customer concentration, declining revenue or margins, adjusted vs reported EBITDA gap above a threshold, owner dependence, litigation mentions, key-person risk, missing financials.
5. **Memo drafting.** Jinja2 template producing a one-page memo: headline, business snapshot, financial summary table, valuation (asking price and implied multiple), criteria scorecard, red flags, key questions for management, and a draft recommendation (Proceed to NDA / Review further / Pass) based on transparent rules. Include a "Draft for human review" note and page references.
6. **Outputs.** Memo as Markdown, and optionally HTML/PDF/DOCX; extracted data and checks as Excel.

## Interfaces

### CLI (`cim-screener`)
```bash
Cim-screener extract --cim samples/cim_fire_protection.pdf
Cim-screener screen --cim samples/cim_fire_protection.pdf --criteria criteria/search_fund_criteria.yaml --out exports/memo_fire_protection
Cim-screener batch --dir samples --criteria criteria/search_fund_criteria.yaml --out exports/batch.xlsx
```
Print the extracted metrics with page references, the criteria scorecard, red flags and the memo path.

### Streamlit UI (`app/streamlit_app.py`)
- Upload a CIM (PDF or Markdown) or pick a bundled sample.
- Show extracted metrics table with page references and confidence.
- Criteria scorecard (pass/fail/unknown) and red flags.
- Draft memo preview, editable text area for the analyst's notes.
- Download memo (Markdown/PDF) and Excel extract.
- Works offline.

### Excel export
Sheets: Extracted metrics (with page and snippet), Criteria checks, Red flags, Financial summary. Formatted headers, AUD and percentage formats, frozen header.

## Tests (pytest)
- Sample PDF generation and text extraction.
- Number parsing for different currency formats.
- Extraction accuracy against expected values for each sample, including page references.
- Criteria pass/fail/unknown logic.
- Red flag rules trigger on the sample with deliberate issues and not on a clean sample.
- Memo renders all sections and the recommendation follows the rules.
- Excel export sheets.
- CLI smoke tests.
- Optional: Streamlit AppTest.

Tests must be fast and need no network.

## Acceptance criteria
- `pip install -e ".[dev]"` works and `pytest -q` passes.
- The CLI and Streamlit UI run offline on the sample data.
- - Screening each bundled sample produces extracted metrics, a scorecard, red flags and a one-page memo.
- No LLM or network dependency.
- CI workflow passes on GitHub Actions.
- No secrets, emails, phone numbers or 0X Technologies figures anywhere.
