"""QA živého webu: ANY watchlist, mazanie, seat layouty, nový link."""
import base64
from playwright.sync_api import sync_playwright

URL = "https://renchomova.github.io/bizzradar/?v=12"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(800)

    print("watch rows:", page.locator(".watch-row").count(),
          "| any badges:", page.locator(".watch-row .watch-any").count(),
          "| remove buttons:", page.locator(".watch-row [data-remove]").count())

    page.evaluate("document.getElementById('watch-list').scrollIntoView({block:'center'})")
    page.wait_for_timeout(300)
    page.screenshot(path=f"{OUT}/v3-watch.png")

    page.click(".watch-row [data-watch-detail]")
    page.wait_for_timeout(500)
    link = page.get_attribute(".modal a.watch-link, .modal a[href*='google.com/travel/flights']", "href")
    print("modal link has tfs:", bool(link and "tfs=" in link))
    if link and "tfs=" in link:
        tfs = link.split("tfs=")[1].split("&")[0]
        raw = base64.b64decode(tfs)
        print("tfs seat=business:", b"\x48\x03" in raw, "| trip round:", raw.endswith(b"\x98\x01\x01"))
    print("seatmaps in modal:", page.locator(".modal .seatmap").count(),
          "| layout labels:", page.locator(".modal .seg-layout").count(),
          "| seat links:", page.locator(".modal .seg-seatlink").count())
    print("layout text sample:", page.locator(".modal .seg-layout").first.inner_text() if page.locator(".modal .seg-layout").count() else "-")
    page.screenshot(path=f"{OUT}/v3-watch-modal.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)

    # detail deal modalu (prvý deal s detailom)
    page.evaluate("document.getElementById('deals-grid').scrollIntoView({block:'start'})")
    page.wait_for_timeout(300)
    cards = page.locator("[data-detail]")
    print("deal detail buttons:", cards.count())
    if cards.count():
        cards.first.click()
        page.wait_for_timeout(500)
        print("deal modal seatmaps:", page.locator(".modal .seatmap").count())
        page.screenshot(path=f"{OUT}/v3-deal-modal.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

    # add panel
    page.click("#toggle-add")
    page.wait_for_timeout(300)
    first_opt = page.locator("#add-origin option").first
    print("add origin default:", first_opt.get_attribute("value"), "|", first_opt.inner_text())
    page.screenshot(path=f"{OUT}/v3-add.png")

    print("console errors:", errors)
    b.close()
