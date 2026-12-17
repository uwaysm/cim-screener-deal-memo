# CIM Screener and Deal Memo Drafter

Screen fictional Australian broker CIMs and teasers against search criteria and draft a cited investment memo offline.

## Run with Python 3.11+

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
streamlit run app/streamlit_app.py
```

```bash
cim-screener extract --cim samples/cim_fire_protection.pdf
cim-screener screen --cim samples/cim_fire_protection.pdf --criteria criteria/search_fund_criteria.yaml --out exports/memo_fire_protection
cim-screener batch --dir samples --criteria criteria/search_fund_criteria.yaml --out exports/batch.xlsx
```

Use text-based PDFs or labelled Markdown/text. Verify the draft against the source pages. See [sample data](samples/README.md) for the screening assumptions.
