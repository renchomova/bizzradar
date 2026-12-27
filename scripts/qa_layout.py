"""Lokálne layout QA: zarovnanie filtrov + responzivita (desktop, tablet, mobil)."""
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8765/?v=50"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

def check(page, label):
    page.wait_for_timeout(500)
    sw = page.evaluate("document.documentElement.scrollWidth")
    iw = page.evaluate("window.innerWidth")
    print(label, "scrollWidth", sw, "innerWidth", iw, "OVERFLOW!" if sw > iw + 1 else "ok")
    boxes = page.evaluate("""(() => {
      const out = [];
      document.querySelectorAll('.controls .control').forEach(c => {
        const l = c.getBoundingClientRect();
        const f = c.querySelector('input,select');
        const fb = f ? f.getBoundingClientRect() : null;
        out.push({label: c.textContent.trim().split('\\n')[0].slice(0,12), x: Math.round(l.x), y: Math.round(l.y), w: Math.round(l.width), h: Math.round(l.height), fy: fb ? Math.round(fb.y) : null, fh: fb ? Math.round(fb.height) : null});
      });
      return out;
    })()""")
    for b in boxes:
        print("   ", b)

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, h, name in ((1280, 1000, "desktop"), (1024, 900, "tablet"), (768, 1000, "tablet2"), (390, 844, "mobile")):
        page = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1, is_mobile=(w < 500))
        errs = []
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(URL, wait_until="networkidle")
        page.wait_for_timeout(600)
        page.evaluate("document.documentElement.style.scrollBehavior='auto'")
        check(page, name)
        page.evaluate("document.getElementById('deals-section').scrollIntoView({block:'start'}); window.scrollBy(0,-40)")
        page.wait_for_timeout(300)
        page.screenshot(path=f"{OUT}/L-{name}-filters.png")
        if w < 500:
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(250)
            page.screenshot(path=f"{OUT}/L-mobile-top.png")
            page.evaluate("document.getElementById('watchlist-section').scrollIntoView({block:'start'}); window.scrollBy(0,-60)")
            page.wait_for_timeout(300)
            page.screenshot(path=f"{OUT}/L-mobile-watch.png")
            page.locator(".watch-row [data-watch-detail]").first.click()
            page.wait_for_timeout(500)
            page.screenshot(path=f"{OUT}/L-mobile-modal.png")
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)
            page.locator(".deal-card [data-detail]").first.click()
            page.wait_for_timeout(500)
            page.screenshot(path=f"{OUT}/L-mobile-dealmodal.png")
        print("   console errors:", errs)
        page.close()
    b.close()
