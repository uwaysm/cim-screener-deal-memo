from pathlib import Path

import pytest

from cim_screener.criteria import Rules, load_criteria
from cim_screener.memo import Screen, render, screen


def test_recommendations(deals: dict[str, Screen]) -> None:
    clean, risky, review = deals.values()
    assert not clean.flags and clean.recommendation == "Proceed to NDA"
    assert all(c.status == "Pass" for c in clean.checks)
    assert review.recommendation == "Review further"
    assert [c.criterion for c in review.checks if c.status == "Fail"] == ["EBITDA"]
    assert risky.recommendation == "Pass"
    assert {f.risk for f in risky.flags} == {
        "Customer concentration above 25%",
        "Add-backs above 20% of EBITDA",
        "Declining revenue",
        "Declining EBITDA margin",
        "Owner dependence",
        "Key-person risk",
        "Litigation mention",
    }
    assert all(f.page and f.evidence for f in risky.flags)


@pytest.mark.parametrize("amount", [1000000, 5000000])
def test_inclusive_limits(amount: int, rules: Rules) -> None:
    data = f"""FY2023 FY2024
Revenue 6000000 6000000
EBITDA {amount} {amount}
Adjusted EBITDA {amount} {amount * 1.2}
Asking price: {amount * 5.5}
Customer concentration: 25%
Location: Newcastle, NSW""".encode()
    result = screen("example.txt", data, rules)
    assert not result.flags
    assert all(check.status == "Pass" and check.reason for check in result.checks)


def test_unknown_and_missing_financials(rules: Rules) -> None:
    result = screen("example.txt", b"Location: Wellington, NZ\nRevenue: N/A", rules)
    assert result.recommendation == "Review further"
    assert [c.status for c in result.checks] == ["Unknown"] * 5 + ["Fail"]
    assert result.flags[0].risk == "Missing financials"


@pytest.mark.parametrize(
    "data",
    [
        "{}",
        "ebitda: {min: 2, max: 1}",
        "typo: {min: 2}",
        "location: {allowed: NSW}",
        "ebitda: [",
    ],
)
def test_invalid_rules(tmp_path: Path, data: str) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(data)
    with pytest.raises(ValueError):
        load_criteria(path)


def test_memo(deals: dict[str, Screen]) -> None:
    for result in deals.values():
        text = render(result, "Verify leases")
        for section in (
            "Business snapshot",
            "Financial summary",
            "Valuation",
            "Criteria scorecard",
            "Red flags",
            "Key questions for management",
            "Recommendation",
            "Analyst notes",
        ):
            assert f"## {section}" in text
        assert "Draft for human review" in text and result.recommendation in text
        assert "(p.1)" in text and "Verify leases" in text
