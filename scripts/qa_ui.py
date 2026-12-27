"""QA nových prvkov UI: detaily letu (modal), pridať mesto (autocomplete), karty s lietadlom."""
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8765/index.html"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(500)

    # 1) cards with two buttons
    page.evaluate("window.scrollTo(0, 640)")
    page.wait_for_timeout(300)
    page.screenshot(path=f"{OUT}/qa-deals.png")

    # 2) open detail modal of first card
    page.click("[data-detail]")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/qa-modal.png")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)

    # 3) add-to-watchlist panel + autocomplete
    page.evaluate("document.getElementById('watchlist-section').scrollIntoView()")
    page.wait_for_timeout(300)
    page.click("#toggle-add")
    page.wait_for_timeout(300)
    page.fill("#add-destination", "bali")
    page.wait_for_timeout(900)
    page.screenshot(path=f"{OUT}/qa-add.png")
    # pick first suggestion
    page.click(".combo-item")
    page.wait_for_timeout(300)
    print("resolved:", page.inner_text("#add-resolve"))
    print("dest value:", page.input_value("#add-destination"))

    # 4) verify issue URL built correctly (intercept window.open)
    opened = page.evaluate("""() => {
      let captured = null;
      const orig = window.open;
      window.open = (u) => { captured = u; return null; };
      document.getElementById('add-panel').dispatchEvent(new Event('submit', {cancelable: true, bubbles: true}));
      window.open = orig;
      return captured;
    }""")
    print("issue url:", opened)

    # 5) mobile
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    m.goto(URL, wait_until="networkidle")
    m.wait_for_timeout(500)
    m.click("[data-detail]")
    m.wait_for_timeout(400)
    m.screenshot(path=f"{OUT}/qa-modal-mobile.png")

    print("console errors:", errors)
    b.close()
