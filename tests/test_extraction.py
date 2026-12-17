import subprocess
import sys
from pathlib import Path

import pytest

from cim_screener.extract import FINANCIALS, extract, parse_number
from cim_screener.ingest import read_pages
from cim_screener.memo import Screen


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A$4.2m", 4200000),
        ("$4,200,000", 4200000),
        ("4.2 million", 4200000),
        ("AUD 4.2 M", 4200000),
        ("(1.2)", -1.2),
        ("(A$1,200)", -1200),
        ("−3.5k", -3500),
        ("10 thousand", 10000),
        ("12.5%", 0.125),
        ("4.25x", 4.25),
        ("0", 0),
        ("n/a", None),
        ("(300", None),
        ("1,20", None),
        ("", None),
    ],
)
def test_numbers(text: str, expected: float | None) -> None:
    assert parse_number(text) == expected


def test_regenerate(tmp_path: Path) -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from scripts.generate_samples import main; from pathlib import Path; import sys; main(Path(sys.argv[1]))",
            str(tmp_path),
        ],
        check=True,
    )
    for path in Path("samples").glob("*.pdf"):
        pages = read_pages(path.name, (tmp_path / path.name).read_bytes())
        assert [p.number for p in pages] == [1, 2]
        assert all("Sample – fictional" in p.text for p in pages)
        assert "FY2025" in pages[1].text


@pytest.mark.parametrize(
    ("name", "amounts", "growth", "margin", "multiple", "share", "page"),
    [
        ("cim_fire_protection", [8800, 4400, 1760, 1840, 1100], 0.10, 0.20, 5, 0.12, 2),
        ("cim_dental_group", [9900, 4400, 1188, 1800, 530], -0.10, 0.12, 7, 0.38, 2),
        ("teaser_logistics", [4200, 1750, 840, 885, 510], 0.05, 0.20, 5, 0.19, 1),
    ],
)
def test_samples(
    deals: dict[str, Screen],
    name: str,
    amounts: list[int],
    growth: float,
    margin: float,
    multiple: float,
    share: float,
    page: int,
) -> None:
    deal = deals[name].deal
    assert list(deal.history) == ["2023", "2024", "2025"]
    assert all(set(FINANCIALS) <= set(row) for row in deal.history.values())
    for key, value in zip(FINANCIALS, amounts, strict=True):
        fact = deal.facts[key]
        assert fact.value == value * 1000 and fact.page == page
        assert fact.snippet in deal.pages[page - 1].text and fact.confidence == "High"
    assert deal.number("revenue_growth") == growth
    assert deal.number("ebitda_margin") == margin
    assert deal.number("gross_margin") == pytest.approx(amounts[1] / amounts[0])
    assert deal.number("net_margin") == pytest.approx(amounts[4] / amounts[0])
    assert deal.number("adjustment_gap") == pytest.approx(amounts[3] / amounts[2] - 1)
    assert deal.number("asking_multiple") == multiple
    assert deal.facts["asking_multiple"].confidence == "Calculated"
    assert deal.number("customer_concentration") == share


def test_business_details(deals: dict[str, Screen]) -> None:
    facts = deals["cim_fire_protection"].deal.facts
    for key, value in {
        "year_founded": 2008,
        "location": "Melbourne, VIC",
        "industry": "Fire safety services",
        "ownership": "Two equal shareholders",
        "reason_for_sale": "Shareholder retirement",
        "employees": 42,
        "recurring_revenue": 0.78,
    }.items():
        assert facts[key].value == value and facts[key].page == 1
    assert facts["add_backs"].value == 80000 and facts["asking_price"].value == 8800000


def test_missing_latest_is_not_backfilled() -> None:
    deal = extract(
        read_pages(
            "a.md",
            b"# Example\nFY2025 FY2024 FY2023\nRevenue 0 10 8\nEBITDA - 3 2\nAsking price: A$1m",
        )
    )
    assert deal.number("revenue") == 0
    assert deal.number("ebitda") is None and deal.number("asking_multiple") is None
    assert deal.number("ebitda_margin") is None
    assert deal.number("revenue_growth") == -1


def test_text_and_cross_page_calculation() -> None:
    deal = extract(
        read_pages(
            "a.txt", b"Revenue: 4.2 million\nEBITDA: $840,000\fAsking price: A$4.2m"
        )
    )
    assert deal.number("asking_multiple") == 5
    assert "p.1" in deal.facts["asking_multiple"].snippet
    assert deal.facts["asking_multiple"].page == 2


@pytest.mark.parametrize(
    ("name", "data"), [("bad.pdf", b"damaged"), ("empty.md", b" "), ("x.csv", b"abc")]
)
def test_bad_input(name: str, data: bytes) -> None:
    with pytest.raises(ValueError):
        read_pages(name, data)
