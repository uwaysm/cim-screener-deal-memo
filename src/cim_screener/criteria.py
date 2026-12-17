"""Evaluate inclusive search boundaries and allowed locations."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .extract import MONEY, PERCENT, Deal, display, label

Rules = dict[str, dict]


@dataclass(frozen=True)
class Check:
    criterion: str
    status: str
    reason: str
    page: int | None


def load_criteria(path: Path) -> Rules:
    """Reject empty, misspelt or inconsistent rules before screening."""
    try:
        rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError("Invalid criteria YAML") from exc
    if not rules or not isinstance(rules, dict):
        raise ValueError("Expected a mapping of criteria")
    for key, rule in rules.items():
        if not rule or not isinstance(rule, dict):
            raise ValueError(f"Missing limits for {key}")
        if key == "location":
            allowed = rule.get("allowed")
            if (
                set(rule) != {"allowed"}
                or not isinstance(allowed, list)
                or not allowed
                or not all(isinstance(s, str) and s.strip() for s in allowed)
            ):
                raise ValueError("Expected a list of allowed locations")
        elif (
            key
            not in MONEY | PERCENT | {"asking_multiple", "employees", "year_founded"}
            or set(rule) - {"min", "max"}
            or any(type(n) not in (int, float) for n in rule.values())
            or rule.get("min", -float("inf")) > rule.get("max", float("inf"))
        ):
            raise ValueError(f"Invalid criterion or limits for {key}")
    return rules


def evaluate(deal: Deal, rules: Rules) -> list[Check]:
    checks = []
    for key, rule in rules.items():
        fact = deal.facts.get(key)
        if not fact:
            checks.append(
                Check(label(key), "Unknown", "Insufficient source data", None)
            )
            continue
        value = fact.value
        if key == "location":
            passed = any(
                re.search(rf"\b{re.escape(place)}\b", str(value), re.IGNORECASE)
                for place in rule["allowed"]
            )
            target = "in " + ", ".join(rule["allowed"])
        else:
            passed = (
                rule.get("min", -float("inf")) <= value <= rule.get("max", float("inf"))
            )
            target = " and ".join(
                f"{bound} {display(key, limit)}" for bound, limit in rule.items()
            )
        checks.append(
            Check(
                label(key),
                "Pass" if passed else "Fail",
                f"{display(key, value)} versus {target}",
                fact.page,
            )
        )
    return checks
