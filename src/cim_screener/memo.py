"""Build the scorecard and render the analyst's draft."""

from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .criteria import Check, Rules, evaluate
from .extract import FINANCIALS, Deal, display, extract, label
from .ingest import read_pages
from .redflags import Flag, detect


@dataclass
class Screen:
    deal: Deal
    checks: list[Check]
    flags: list[Flag]

    @property
    def recommendation(self) -> str:
        if sum(check.status == "Fail" for check in self.checks) >= 2:
            return "Pass"
        if (
            self.flags
            or not self.checks
            or any(check.status != "Pass" for check in self.checks)
        ):
            return "Review further"
        return "Proceed to NDA"


def screen(name: str, data: bytes, rules: Rules) -> Screen:
    deal = extract(read_pages(name, data))
    return Screen(deal, evaluate(deal, rules), detect(deal))


def render(result: Screen, notes: str = "") -> str:
    """Render a compact Markdown memo, with page references for each section."""
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )

    def cite(key: str) -> str:
        fact = result.deal.facts.get(key)
        return f"{display(key, fact.value)} (p.{fact.page})" if fact else "Unknown"

    return env.get_template("memo.md.j2").render(
        result=result,
        deal=result.deal,
        cite=cite,
        display=display,
        label=label,
        fields=(*FINANCIALS, "ebitda_margin"),
        notes=notes.strip(),
    )
