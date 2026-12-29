"""Run with Playwright and locally installed Chrome from the repository root."""
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

import junittrail


with TemporaryDirectory() as tmp, sync_playwright() as browser_api:
    report = Path(tmp) / "history.html"
    assert junittrail.main(["--demo", "--html", str(report)]) == 0
    chrome = browser_api.chromium.launch(channel="chrome")
    for width in (375, 1280):
        page = chrome.new_page(viewport={"width": width, "height": 900})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(report.as_uri())
        visible = page.locator("tbody tr:visible")
        assert visible.count() == 8
        page.locator("select").select_option("regression")
        assert visible.count() == 1 and "cart" in visible.inner_text()
        page.locator("select").select_option("")
        page.locator("input").fill("ExPort")
        assert visible.count() == 1 and "export" in visible.inner_text()
        page.locator("input").fill("")
        assert visible.count() == 8
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        print(f"Passed at {width}px")
        page.close()
    chrome.close()
