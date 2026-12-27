"""QA po P0/P1 opravách: a11y modál, kontrast, tap targety, hľadanie, mobilné filtre, reset."""
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8767/?v=130"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    # desktop
    page = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(700)

    info = page.evaluate("""(() => {
      const probe = document.createElement('span'); probe.style.color='var(--faint)'; document.body.appendChild(probe);
      return {faint: getComputedStyle(probe).color}; })()""")
    print("faint:", info)

    # search diacritics / aliases
    for q in ("izmir", "turecko", "katar", "vieden"):
        page.fill("#search", q); page.wait_for_timeout(250)
        print(f"search {q!r} ->", page.locator(".deal-card").count(), "cards")
    page.fill("#search", "") ; page.wait_for_timeout(200)

    # urgent badge + fallback airline
    print("urgent badges:", page.locator(".deal-meta .urgent").count(),
          "| sample:", page.locator(".deal-meta .urgent").first.inner_text() if page.locator(".deal-meta .urgent").count() else "-")
    print("no-airline fallbacks:", page.locator(".deal-meta .no-airline").count())

    # empty state reset
    page.fill("#search", "zzzznic"); page.wait_for_timeout(300)
    print("empty visible:", page.locator("#empty-deals").is_visible(), "| reset btn:", page.locator("#reset-filters").is_visible())
    page.click("#reset-filters"); page.wait_for_timeout(300)
    print("after reset cards:", page.locator(".deal-card").count(), "| search value:", repr(page.input_value("#search")))

    # modal focus trap
    page.locator("[data-detail]").first.click(); page.wait_for_timeout(400)
    seq = []
    for _ in range(8):
        page.keyboard.press("Tab")
        seq.append(page.evaluate("document.activeElement && (document.activeElement.className || document.activeElement.tagName)"))
    print("tab seq:", seq)
    print("focus inside modal:", page.evaluate("document.querySelector('.modal-card').contains(document.activeElement)"))
    print("aria:", page.evaluate("(() => { const c=document.querySelector('.modal-card'); return [c.getAttribute('role'), c.getAttribute('aria-modal'), c.getAttribute('aria-labelledby'), !!document.getElementById(c.getAttribute('aria-labelledby'))]; })()"))
    page.keyboard.press("Escape")

    # desktop filters count (chips clicked)
    page.locator('#continent-chips [data-continent="as"]').click(); page.wait_for_timeout(250)
    print("filters-panel collapsed desktop:", page.locator("#filters-panel").get_attribute("class"))
    page.locator('#continent-chips [data-continent="any"]').click(); page.wait_for_timeout(200)

    # mobile
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    m.goto(URL, wait_until="networkidle"); m.wait_for_timeout(700)
    print("MOBILE panel collapsed on load:", "collapsed" in (m.locator("#filters-panel").get_attribute("class") or ""),
          "| toggle visible:", m.locator("#filters-toggle").is_visible())
    print("mobile chip h:", round(m.locator(".chip").first.bounding_box()["height"], 1))
    m.locator("#filters-toggle").click(); m.wait_for_timeout(300)
    print("after toggle open:", "collapsed" not in (m.locator("#filters-panel").get_attribute("class") or ""))
    m.select_option("#verdict", "buy"); m.wait_for_timeout(300)
    print("filters count badge:", m.locator("#filters-count").inner_text(), "| visible:", m.locator("#filters-count").is_visible())
    m.select_option("#verdict", "any"); m.wait_for_timeout(200)
    m.evaluate("document.documentElement.style.scrollBehavior='auto'; document.getElementById('watchlist-section').scrollIntoView({block:'start'}); window.scrollBy(0,-60)")
    m.wait_for_timeout(400)
    box = m.locator(".watch-row [data-watch-detail]").first.bounding_box()
    rm = m.locator(".watch-row [data-remove]").first.bounding_box()
    print("mobile watch link h:", round(box["height"], 1), "| remove h:", round(rm["height"], 1))
    m.screenshot(path=f"{OUT}/qa2-mobile-watch.png")
    m.evaluate("document.getElementById('deals-section').scrollIntoView({block:'start'}); window.scrollBy(0,-50)")
    m.wait_for_timeout(300)
    m.screenshot(path=f"{OUT}/qa2-mobile-filters-closed.png")
    m.locator("#filters-toggle").click(); m.wait_for_timeout(300)
    m.screenshot(path=f"{OUT}/qa2-mobile-filters-open.png")

    # add form alias search
    m.locator("#toggle-add").click(); m.wait_for_timeout(200)
    m.fill("#add-destination", "pariz"); m.wait_for_timeout(700)
    opts = m.locator("#add-suggestions .combo-item").all_inner_texts()
    print("add search 'pariz':", [o.replace(chr(10), ' ')[:40] for o in opts[:3]])
    m.fill("#add-destination", "vieden"); m.wait_for_timeout(500)
    print("add search 'vieden':", [o.replace(chr(10), ' ')[:40] for o in m.locator("#add-suggestions .combo-item").all_inner_texts()[:3]])

    print("console errors:", errs)
    b.close()
