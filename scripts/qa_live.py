"""QA živého webu: detaily letu s reálnymi dátami (deal + watchlist), autocomplete."""
from playwright.sync_api import sync_playwright

URL = "https://renchomova.github.io/bizzradar/?v=5"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 960})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(700)

    page.evaluate("window.scrollTo(0, 640)")
    page.wait_for_timeout(300)
    page.screenshot(path=f"{OUT}/live-deals.png")

    # deal detail modal (first card = enriched Doha)
    page.click("[data-detail]")
    page.wait_for_timeout(500)
    page.screenshot(path=f"{OUT}/live-modal-deal.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)

    # watchlist section
    page.evaluate("document.getElementById('watchlist-section').scrollIntoView()")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/live-watch.png")

    # watch detail modal
    page.click("[data-watch-detail]")
    page.wait_for_timeout(500)
    page.screenshot(path=f"{OUT}/live-modal-watch.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)

    # add panel with autocomplete
    page.click("#toggle-add")
    page.wait_for_timeout(300)
    print("default origin:", page.input_value("#add-origin"))
    page.fill("#add-destination", "tokio")
    page.wait_for_timeout(900)
    page.screenshot(path=f"{OUT}/live-add.png")

    print("console errors:", errors)
    b.close()
