import subprocess
from io import BytesIO
from pathlib import Path

import openpyxl
import pdfplumber
from streamlit.testing.v1 import AppTest

from cim_screener.criteria import Rules
from cim_screener.export import pdf, workbook
from cim_screener.memo import Screen, screen


def test_pdf(deals: dict[str, Screen]) -> None:
    for result in deals.values():
        with pdfplumber.open(BytesIO(pdf(result, "Verify leases"))) as document:
            assert len(document.pages) == 1
            page = document.pages[0]
            text = page.extract_text()
            assert result.deal.name in text and "Verify leases" in text
            assert "Recommendation" in text and "EBITDA" in text
            assert all(
                0 < char["x0"] < page.width and char["bottom"] < page.height
                for char in page.chars
            )


def test_excel(deals: dict[str, Screen]) -> None:
    book = openpyxl.load_workbook(BytesIO(workbook(deals.values())))
    assert book.sheetnames == [
        "Extracted metrics",
        "Criteria checks",
        "Red flags",
        "Financial summary",
    ]
    assert all(sheet.freeze_panes == "B2" and sheet["A1"].font.bold for sheet in book)
    metrics, checks, flags, summary = book.worksheets
    assert (checks.max_row, flags.max_row, summary.max_row) == (19, 8, 10)
    assert summary["C4"].value == 8800000
    assert "A$" in summary["C4"].number_format and "%" in summary["H4"].number_format
    row = next(r for r in metrics.values if r[1] == "EBITDA")
    assert row[2:4] == (1760000, 2) and "1,760,000" in row[4]


def test_excel_source_is_literal(rules: Rules) -> None:
    result = screen("input.md", b"# =1+2\nOwnership: =2+2", rules)
    sheet = openpyxl.load_workbook(BytesIO(workbook([result]))).worksheets[0]
    assert sheet["A2"].data_type == sheet["C2"].data_type == "s"


def test_cli(tmp_path: Path) -> None:
    def run(*args: str) -> str:
        return subprocess.run(
            ["cim-screener", *args], check=True, capture_output=True, text=True
        ).stdout

    sample = ("--cim", "samples/cim_fire_protection.pdf")
    criteria = ("--criteria", "criteria/search_fund_criteria.yaml")
    assert "A$1,760,000 (p.2" in run("extract", *sample)
    output = run("screen", *sample, *criteria, "--out", str(tmp_path / "memo"))
    assert "Memo saved" in output and "Proceed to NDA" in output
    assert all((tmp_path / f"memo.{ext}").is_file() for ext in ("md", "pdf", "xlsx"))
    batch = tmp_path / "batch.xlsx"
    run("batch", "--dir", "samples", *criteria, "--out", str(batch))
    assert openpyxl.load_workbook(batch)["Financial summary"].max_row == 10


def test_app() -> None:
    app = AppTest.from_file(
        Path("app/streamlit_app.py").resolve(), default_timeout=15
    ).run()
    assert not app.exception and app.metric[0].value == "A$8,800,000"
    app.text_area[0].input("Confirm lease").run()
    assert "Confirm lease" in app.markdown[-1].value
    app.selectbox[0].select("Dental group").run()
    assert not app.exception and app.metric[0].value == "A$9,900,000"
    assert "Confirm lease" not in app.markdown[-1].value
    assert len(app.get("download_button")) == 3
