"""Extract labelled facts and annual financials, preserving their evidence."""

import re
from dataclasses import dataclass

from .ingest import Page

FINANCIALS = ("revenue", "gross_profit", "ebitda", "adjusted_ebitda", "net_profit")
MONEY = {*FINANCIALS, "asking_price", "add_backs"}
PERCENT = {
    "customer_concentration",
    "recurring_revenue",
    "revenue_growth",
    "gross_margin",
    "ebitda_margin",
    "net_margin",
    "adjustment_gap",
}
LABELS = {
    "industry": "industry|sector",
    "location": "location|headquarters",
    "year_founded": "year founded|founded|established",
    "employees": "employees|staff|headcount",
    "ownership": "ownership|owners?",
    "reason_for_sale": "reason for sale|sale rationale",
    "services": "services|products(?:/services)?",
    "customers": "customers|clients",
    "customer_concentration": "largest customer|customer concentration|top customer",
    "recurring_revenue": "recurring revenue(?: share)?",
    "asking_price": "asking price|price guidance|asking|enterprise value",
    "add_backs": "add[ -]?backs",
    "risks": "risks?",
    "ebitda_margin": "ebitda margin",
    "revenue_growth": "revenue growth",
    "asking_multiple": "asking multiple|implied multiple",
}
AMOUNT = re.compile(
    r"(?P<open>\()?\s*(?P<sign>[-+−]?)\s*(?:AUD\s*\$?|A?\$)?\s*"
    r"(?P<num>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
    r"(?:\s*(?P<unit>million|thousand|m|k|%|x)(?!\w))?\s*(?P<close>\))?(?![\w,])",
    re.IGNORECASE,
)
SCALE = {"million": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3, "%": 0.01}


@dataclass(frozen=True)
class Fact:
    value: float | str
    page: int
    snippet: str
    confidence: str = "High"


@dataclass
class Deal:
    name: str
    facts: dict[str, Fact]
    history: dict[str, dict[str, Fact]]
    pages: list[Page]

    def number(self, key: str) -> float | None:
        fact = self.facts.get(key)
        return float(fact.value) if fact else None


def parse_number(text: str) -> float | None:
    """Convert AUD, accounting negatives and percentages to base units."""
    match = AMOUNT.fullmatch(text.strip())
    if not match or bool(match["open"]) != bool(match["close"]):
        return None
    value = float(match["num"].replace(",", "")) * SCALE.get(
        (match["unit"] or "").lower(), 1
    )
    return -value if match["open"] or match["sign"] in ("-", "−") else value


def label(key: str) -> str:
    return (
        key.replace("_", " ")
        .capitalize()
        .replace("ebitda", "EBITDA")
        .replace("Ebitda", "EBITDA")
    )


def display(key: str, value: str | float | None) -> str:
    if value is None:
        return "Unknown"
    if isinstance(value, str):
        return value
    if key in MONEY:
        return f"A${value:,.0f}"
    if key in PERCENT:
        return f"{value:.1%}"
    if key == "asking_multiple":
        return f"{value:.2f}x"
    return f"{value:g}"


def ratio(
    numerator: Fact | None, denominator: Fact | None, growth: bool = False
) -> Fact | None:
    """Avoid undefined ratios and retain both source references."""
    if not numerator or not denominator or float(denominator.value) <= 0:
        return None
    result = float(numerator.value) / float(denominator.value) - int(growth)
    evidence = " / ".join(f"p.{f.page} {f.snippet}" for f in (numerator, denominator))
    return Fact(round(result, 10), numerator.page, evidence, "Calculated")


def _cells(text: str) -> list[str]:
    if "|" in text:
        return [cell.strip() for cell in text.strip("| ").split("|")]
    return re.findall(
        r"(?:AUD\s+|A?\$\s*)?[\d,().+-]+(?:\s*(?:million|thousand|[mk]))?|N/A|—|–|\S+",
        text,
        re.IGNORECASE,
    )


def extract(pages: list[Page]) -> Deal:
    """Use the most recent financial year, without backfilling missing cells."""
    facts: dict[str, Fact] = {}
    history: dict[str, dict[str, Fact]] = {}
    title = ""
    for page in pages:
        years: list[str] = []
        for raw in page.text.splitlines():
            line = raw.strip(" #|\t").replace("**", "").strip()
            if not line or line.lower().startswith("sample – fictional"):
                continue
            if not title:
                title = line[:90] if ":" not in line else "Unnamed opportunity"
            headers = re.findall(r"\b(?:FY\s*)?((?:19|20)\d{2})\b", line, re.IGNORECASE)
            if len(headers) >= 2 and len(set(headers)) == len(headers):
                years = headers
                for year in years:
                    history.setdefault(year, {})
                continue
            for key, pattern in LABELS.items():
                match = re.fullmatch(
                    rf"(?:{pattern})\s*(?:[:|–-]|\s)\s*(.+)", line, re.IGNORECASE
                )
                if not match:
                    continue
                text = match[1].strip()
                if text.lower() in {"unknown", "n/a", "not disclosed", "-", "—"}:
                    break
                value: float | str = text
                if key in MONEY | PERCENT | {
                    "employees",
                    "year_founded",
                    "asking_multiple",
                }:
                    token = AMOUNT.match(text)
                    if not token or (key in PERCENT and token["unit"] != "%"):
                        break
                    amount = parse_number(token[0])
                    if amount is None:
                        break
                    value = amount
                facts[key] = Fact(value, page.number, raw.strip())
                break
            else:
                for key in FINANCIALS:
                    match = re.fullmatch(
                        rf"{key.replace('_', ' ')}\b\s*[:|]?\s*(.+)", line, re.IGNORECASE
                    )
                    if not match:
                        continue
                    cells = _cells(match[1]) if years else [match[1]]
                    if len(cells) != (len(years) or 1):
                        break
                    for year, cell in zip(years or ["Latest"], cells):
                        number = parse_number(cell)
                        if number is not None:
                            history.setdefault(year, {})[key] = Fact(
                                number, page.number, raw.strip()
                            )
                    break
    history = dict(sorted(history.items()))
    for row in history.values():
        for key, source in (
            ("gross_margin", "gross_profit"),
            ("ebitda_margin", "ebitda"),
            ("net_margin", "net_profit"),
        ):
            if metric := ratio(row.get(source), row.get("revenue")):
                row[key] = metric
    if history:
        latest = list(history.values())[-1]
        facts.update(latest)
        if len(history) >= 2:
            prior = list(history.values())[-2]
            if growth := ratio(latest.get("revenue"), prior.get("revenue"), True):
                facts["revenue_growth"] = growth
    for key, source in (
        ("asking_multiple", "asking_price"),
        ("adjustment_gap", "adjusted_ebitda"),
    ):
        if metric := ratio(
            facts.get(source), facts.get("ebitda"), key == "adjustment_gap"
        ):
            facts[key] = metric
    return Deal(title or "Unnamed opportunity", facts, history, pages)
