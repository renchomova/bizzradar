"""QA živého webu: verdikty, nové filtre, cenová mriežka."""
from playwright.sync_api import sync_playwright

URL = "https://renchomova.github.io/bizzradar/?v=9"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 960})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(700)

    print("cards:", page.locator(".deal-card").count(), "| verdict badges:", page.locator(".deal-card .vbadge").count())
    print("airlines:", page.locator("#airline option").count(), "| alliances:", page.locator("#alliance option").count())
    print("usage:", page.inner_text("#usage-line"))

    page.select_option("#verdict", "buy")
    page.wait_for_timeout(300)
    print("after verdict=buy:", page.locator(".deal-card").count())
    page.select_option("#verdict", "any")
    page.select_option("#alliance", "Oneworld")
    page.wait_for_timeout(300)
    print("after alliance=Oneworld:", page.locator(".deal-card").count())
    page.select_option("#alliance", "any")
    page.select_option("#airline", "EgyptAir")
    page.wait_for_timeout(300)
    print("after airline=EgyptAir:", page.locator(".deal-card").count())
    page.select_option("#airline", "any")
    page.wait_for_timeout(300)

    page.evaluate("window.scrollTo(0, 640)")
    page.wait_for_timeout(300)
    page.screenshot(path=f"{OUT}/v2-deals.png")

    page.click("[data-detail]")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/v2-modal-deal.png")
    page.keyboard.press("Escape")

    page.evaluate("document.getElementById('watchlist-section').scrollIntoView()")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/v2-watch.png")
    page.click("[data-watch-detail]")
    page.wait_for_timeout(400)
    print("dates grid rows:", page.locator(".dates-block .drow").count())
    page.screenshot(path=f"{OUT}/v2-modal-watch.png")
    page.keyboard.press("Escape")

    print("console errors:", errors)
    b.close()
