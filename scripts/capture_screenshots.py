"""Capture the running sample with python scripts/capture_screenshots.py [URL]."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

IMAGES = Path(__file__).resolve().parents[1] / "docs/img"
SIZE = {"width": 1600, "height": 1000}


class DealReview:
    """Locate Streamlit controls shared by the stills and recorded tour."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.main = page.get_by_test_id("stMain")
        self.selector = page.get_by_test_id("stSidebarContent").get_by_role("combobox")
        self.dental = page.get_by_role("option").filter(has_text="Dental group")
        # Streamlit keeps inactive panels mounted, including duplicate headings.
        panels = self.main.get_by_test_id("stTabPanel")
        self.score, self.evidence, self.draft = (panels.nth(i) for i in range(3))
        self.notes = self.draft.locator("textarea")
        self.main.get_by_test_id("stMetric").filter(has_text="A$8,800,000").wait_for()
        self.wait_for_grid(self.score)

    def settle(self) -> None:
        """Allow the WebSocket rerun and canvas paint to finish."""
        self.page.locator(
            '[data-testid="stSpinner"]:visible, [data-stale="true"]:visible'
        ).first.wait_for(state="hidden")
        self.page.evaluate("document.fonts.ready")
        self.page.wait_for_timeout(450)

    def wait_for_grid(self, panel: Locator) -> None:
        panel.get_by_test_id("stDataFrame").locator("canvas").first.wait_for()
        self.settle()

    def click(self, target: Locator) -> None:
        target.click()

    def choose_sample(self) -> None:
        self.click(self.selector)
        self.click(self.dental)
        self.main.get_by_test_id("stMetric").filter(has_text="A$9,900,000").wait_for()
        self.score.get_by_text("2 of 6 criteria met", exact=False).wait_for()
        self.wait_for_grid(self.score)

    def open_tab(self, name: str) -> None:
        self.click(self.main.get_by_test_id("stTab").filter(has_text=name))
        if name == "Draft memo":
            self.notes.wait_for()
            self.draft.locator("table").wait_for()
            self.settle()
        else:
            self.wait_for_grid(self.score if name == "Screening" else self.evidence)

    def flag(self, name: str) -> Locator:
        return self.score.get_by_test_id("stExpander").get_by_text(name, exact=False)

    def align(self, target: Locator, y: int = 85) -> None:
        """Place content just below the fixed header within the main scroller."""
        self.main.evaluate(
            "(el, delta) => el.scrollBy({top:delta, behavior:'instant'})",
            target.bounding_box()["y"] - y,
        )

    def save(self, name: str) -> None:
        self.page.mouse.move(0, 0)
        self.settle()
        path = IMAGES / f"{name}.png"
        self.page.screenshot(path=path, animations="disabled")
        print(path, flush=True)


def capture(page: Page, url: str) -> None:
    """Show the score, source pages, risk evidence and financial history."""
    IMAGES.mkdir(parents=True, exist_ok=True)
    page.goto(url, wait_until="domcontentloaded")
    review = DealReview(page)
    review.choose_sample()
    review.align(review.main.get_by_text("DEAL REVIEW", exact=False).first)
    review.save("dashboard")

    review.open_tab("Source evidence")
    review.align(review.main.get_by_test_id("stMetric").first)
    review.save("detail")

    review.open_tab("Screening")
    review.click(review.flag("Declining revenue"))
    review.click(review.flag("Owner dependence"))
    review.align(review.score.get_by_test_id("stDataFrame"), 75)
    review.save("risks")

    review.open_tab("Draft memo")
    review.align(review.draft.get_by_role("heading", level=1))
    review.save("memo")


def main() -> None:
    """Capture a running Streamlit app in Chromium."""
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="Running app URL")
    parser.add_argument("--url", dest="app_url", help="Alternative to positional URL")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport=SIZE, device_scale_factor=1, color_scheme="light")
            capture(page, args.app_url or args.url or "http://localhost:8501")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
