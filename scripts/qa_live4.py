"""QA: kontinentový filter + viditeľné mazanie z watchlistu."""
from playwright.sync_api import sync_playwright

URL = "https://renchomova.github.io/bizzradar/?v=30"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 1000})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(800)

    chips = page.locator("#continent-chips .chip")
    print("continent chips:", [c.inner_text().replace("\n", " ") for c in chips.all()])
    total = page.locator(".deal-card").count()
    print("all deals:", total)
    for cont in ("eu", "as", "af", "na", "sa", "oc"):
        loc = page.locator('#continent-chips [data-continent="%s"]' % cont)
        if loc.count():
            loc.click()
            page.wait_for_timeout(250)
            print(" ", cont, "→", page.locator(".deal-card").count(), "cards")
    page.locator('#continent-chips [data-continent="any"]').click()
    page.wait_for_timeout(250)
    print("back to all:", page.locator(".deal-card").count())

    # watchlist: viditeľnosť mazania + URL issue
    page.evaluate("document.documentElement.style.scrollBehavior='auto'; document.getElementById('watchlist-section').scrollIntoView({block:'start'}); window.scrollBy(0,-70)")
    page.wait_for_timeout(400)
    rm = page.locator(".watch-row [data-remove]").first
    print("remove button text:", repr(rm.inner_text()), "| visible:", rm.is_visible(), "| box:", rm.bounding_box())
    page.screenshot(path=f"{OUT}/v5-watch-desktop.png")

    with page.expect_popup() as pop:
        rm.click()
    popup = pop.value
    print("popup url:", popup.url[:150])

    page.locator(".watch-row [data-watch-detail]").first.click()
    page.wait_for_timeout(400)
    print("modal remove btn:", page.locator(".modal .btn-danger").count(), "|", page.locator(".modal .btn-danger").inner_text())
    page.screenshot(path=f"{OUT}/v5-watch-modal.png")
    print("console errors:", errors)
    b.close()

    # mobil
    m = p.chromium.launch(channel="chrome", headless=True)
    pg = m.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    pg.goto(URL, wait_until="networkidle")
    pg.wait_for_timeout(900)
    pg.screenshot(path=f"{OUT}/v5-mobile-top.png")
    pg.evaluate("document.documentElement.style.scrollBehavior='auto'; document.getElementById('watchlist-section').scrollIntoView({block:'start'}); window.scrollBy(0,-60)")
    pg.wait_for_timeout(500)
    pg.screenshot(path=f"{OUT}/v5-mobile-watch.png")
    print("mobile remove visible:", pg.locator(".watch-row [data-remove]").first.is_visible(),
          "| box:", pg.locator(".watch-row [data-remove]").first.bounding_box())
    m.close()
