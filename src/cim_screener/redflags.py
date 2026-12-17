"""Evidence-based prompts for diligence, independent of the buyer's mandate."""

import re
from dataclasses import dataclass

from .extract import Deal, display


@dataclass(frozen=True)
class Flag:
    risk: str
    evidence: str
    page: int | None


def detect(deal: Deal) -> list[Flag]:
    flags = []
    for key, limit, risk in (
        ("customer_concentration", 0.25, "Customer concentration above 25%"),
        ("adjustment_gap", 0.20, "Add-backs above 20% of EBITDA"),
    ):
        value = deal.number(key)
        if value is not None and value > limit:
            flags.append(Flag(risk, display(key, value), deal.facts[key].page))

    rows = list(deal.history.values())
    if len(rows) >= 2:
        for key, risk in (
            ("revenue", "Declining revenue"),
            ("ebitda_margin", "Declining EBITDA margin"),
        ):
            old, new = rows[-2].get(key), rows[-1].get(key)
            if old and new and new.value < old.value:
                flags.append(
                    Flag(
                        risk,
                        f"{display(key, old.value)} to {display(key, new.value)}",
                        new.page,
                    )
                )
    missing = [key for key in ("revenue", "ebitda") if key not in deal.facts]
    if missing:
        flags.append(Flag("Missing financials", ", ".join(missing), None))

    for risk, pattern in (
        (
            "Owner dependence",
            r"(?:owner|founder)[ -]dependen|depends on (?:the )?(?:owner|founder)",
        ),
        ("Key-person risk", r"key[ -]person|sole (?:licence holder|operator|director)"),
        ("Litigation mention", r"\blitigation\b|lawsuit|legal dispute"),
    ):
        for page in deal.pages:
            match = next(
                (
                    line
                    for line in page.text.splitlines()
                    if re.search(pattern, line, re.IGNORECASE)
                ),
                None,
            )
            if match:
                flags.append(Flag(risk, match.strip(), page.number))
                break
    return flags
