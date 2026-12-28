"""QA: Google price insights + seatmaps.com odkazy + layouty."""
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8768/?v=200"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 950})
    errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(URL, wait_until="networkidle")
    pg.wait_for_timeout(700)

    print("cards:", pg.locator(".deal-card").count())
    print("errfare badges:", pg.locator(".badge.errfare").count())
    print("typical meta spans:", pg.locator(".deal-meta .typ").count())
    print("watch level pills:", pg.locator(".watch-level .lvl").count(), "| watch err tags:", pg.locator(".err-tag").count())

    # deal card with insights → open modal
    first = pg.locator(".deal-card").first
    first.locator("[data-detail]").click()
    pg.wait_for_timeout(500)
    print("modal insights block:", pg.locator(".modal .insights-block").count())
    print("modal gspark:", pg.locator(".modal .gspark").count())
    print("modal ins text:", pg.locator(".modal .insights-block").inner_text().replace("\n", " | ")[:160])
    print("seat links:", [a.get_attribute("href") for a in pg.locator(".modal .seg-seatlink").all()])
    print("seat layouts:", [x.inner_text() for x in pg.locator(".modal .seg-layout").all()])
    print("seatmap rows:", [pg.locator(".modal .seatmap .sm-row").nth(i).locator(".sm-seat").count() for i in range(pg.locator(".modal .seatmap .sm-row").count())])
    pg.screenshot(path=f"{OUT}/qa3-modal.png")
    pg.keyboard.press("Escape")

    # watch card level + open modal
    row = pg.locator(".watch-row").filter(has_text="BKK").first
    print("watch row level:", row.locator(".watch-level").inner_text().replace("\n", " ") if row.locator(".watch-level").count() else "-")
    row.locator("[data-watch-detail]").click()
    pg.wait_for_timeout(500)
    print("watch modal insights:", pg.locator(".modal .insights-block").count(), "| gspark:", pg.locator(".modal .gspark").count())
    print("watch seat links:", [a.get_attribute("href") for a in pg.locator(".modal .seg-seatlink").all()])
    pg.screenshot(path=f"{OUT}/qa3-watch-modal.png")

    print("errors:", errs)
    b.close()
