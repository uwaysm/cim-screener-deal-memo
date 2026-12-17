from pathlib import Path

import pytest

from cim_screener.criteria import Rules, load_criteria
from cim_screener.memo import Screen, screen


@pytest.fixture
def rules() -> Rules:
    return load_criteria(Path("criteria/search_fund_criteria.yaml"))


@pytest.fixture
def deals(rules: Rules) -> dict[str, Screen]:
    paths = ["cim_fire_protection.pdf", "cim_dental_group.pdf", "teaser_logistics.md"]
    return {
        Path(name).stem: screen(name, (Path("samples") / name).read_bytes(), rules)
        for name in paths
    }
