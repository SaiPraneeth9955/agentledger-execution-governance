from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent
screens = root / "screens"
screens.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for concept in "abc":
        for width, height in [(1440, 900), (390, 844)]:
            page = browser.new_page(viewport=dict(width=width, height=height))
            page.goto((root / f"{concept}.html").as_uri())
            assert page.evaluate("document.body.scrollWidth") <= width
            page.screenshot(path=screens / f"{concept}-{width}.png", full_page=True)
            if width == 1440:
                page.locator("summary").click()
                page.screenshot(path=screens / f"{concept}-review.png", full_page=True)
            page.close()
    page = browser.new_page(viewport=dict(width=1440, height=920))
    page.goto((root / "comparison.html").as_uri())
    page.screenshot(path=screens / "comparison.png", full_page=True)
    browser.close()
