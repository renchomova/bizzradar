"""Audit BizzRadar webu: výkon, prístupnosť, UX detaily."""
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8767/?v=120"
OUT = "/Users/renatachomova/Projects/bizzradar/scripts"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    reqs = []
    page.on("response", lambda r: reqs.append((r.request.resource_type, r.url.split("/")[-1][:40], r.status)))
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(800)

    perf = page.evaluate("""(() => {
      const n = performance.getEntriesByType('navigation')[0];
      const res = performance.getEntriesByType('resource');
      const byType = {};
      res.forEach(r => { byType[r.initiatorType] = (byType[r.initiatorType]||0) + (r.transferSize||0); });
      return { domContentLoaded: Math.round(n.domContentLoadedEventEnd), load: Math.round(n.loadEventEnd),
               transferKB: Math.round(res.reduce((s,r)=>s+(r.transferSize||0),0)/1024), byType,
               requests: res.length, jsHeapMB: performance.memory ? Math.round(performance.memory.usedJSHeapSize/1048576) : null };
    })()""")
    print("PERF:", perf)
    print("requests:", len(reqs), "| img total:", sum(1 for t,_,_ in reqs if t=="image"))

    # a11y / DOM checks
    checks = page.evaluate("""(() => {
      const out = {};
      out.modalAttrs = (() => { const m = document.getElementById('modal'); return {role: m.getAttribute('role'), ariaModal: m.getAttribute('aria-modal'), ariaLabelledby: m.getAttribute('aria-labelledby')}; })();
      out.imgAltMissing = document.querySelectorAll('img:not([alt])').length;
      out.imgTotal = document.querySelectorAll('img').length;
      out.imgLazy = document.querySelectorAll('img[loading="lazy"]').length;
      out.h1 = document.querySelectorAll('h1').length;
      out.h2 = document.querySelectorAll('h2').length;
      out.h3 = document.querySelectorAll('h3').length;
      out.btnNoLabel = [...document.querySelectorAll('button')].filter(b => !b.innerText.trim() && !b.getAttribute('aria-label')).length;
      out.chipH = Math.round(document.querySelector('.chip').getBoundingClientRect().height);
      const link = document.querySelector('.watch-link'); out.watchLinkH = link ? Math.round(link.getBoundingClientRect().height) : null;
      const rm = document.querySelector('.watch-remove'); out.removeH = rm ? Math.round(rm.getBoundingClientRect().height) : null;
      out.lang = document.documentElement.lang;
      out.titleLen = document.title.length;
      out.hasViewport = !!document.querySelector('meta[name=viewport]');
      // contrast helper
      function lum(c){ const m=c.match(/\\d+(\\.\\d+)?/g).map(Number); const a=m.slice(0,3).map(v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)}); return 0.2126*a[0]+0.7152*a[1]+0.0722*a[2]; }
      const bg = getComputedStyle(document.body).backgroundColor;
      const probe = document.createElement('span'); probe.style.color='var(--faint)'; document.body.appendChild(probe);
      const faint = getComputedStyle(probe).color; probe.style.color='var(--muted)'; const muted = getComputedStyle(probe).color; probe.remove();
      function ratio(fg,bg){ const l1=lum(fg), l2=lum(bg); return ((Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05)).toFixed(2); }
      out.bg = bg; out.faint = faint; out.muted = muted;
      out.contrastFaint = ratio(faint, bg); out.contrastMuted = ratio(muted, bg);
      // card heights variance
      const hs = [...document.querySelectorAll('.deal-card')].slice(0,20).map(c=>Math.round(c.getBoundingClientRect().height));
      out.cardHeights = {min: Math.min(...hs), max: Math.max(...hs)};
      // modal scroll & backdrop
      out.modalBackdropDataClose = !!document.querySelector('.modal-backdrop[data-close]');
      out.modalCardOverflow = getComputedStyle(document.querySelector('.modal-card')).overflowY;
      out.modalCardMaxH = getComputedStyle(document.querySelector('.modal-card')).maxHeight;
      out.emptyText = document.getElementById('empty-deals')?.innerText;
      return out;
    })()""")
    for k, v in checks.items():
        print(f"{k}: {v}")

    # search accent test
    page.fill("#search", "izmir"); page.wait_for_timeout(300)
    print("search 'izmir' -> cards:", page.locator(".deal-card").count(), "| has İzmir in all text:", "İzmir" in page.inner_text("#deals-grid"))
    page.fill("#search", ""); page.wait_for_timeout(300)

    # modal focus trap test + Escape + backdrop click
    page.locator("[data-detail]").first.click(); page.wait_for_timeout(400)
    focus_inside = page.evaluate("document.activeElement && document.activeElement.className")
    seq = []
    for _ in range(4):
        page.keyboard.press("Tab")
        seq.append(page.evaluate("document.activeElement ? (document.activeElement.className || document.activeElement.tagName) : 'none'"))
    print("focus start:", focus_inside, "| tab seq:", seq)
    modal_visible_after = page.evaluate("!document.getElementById('modal').hidden")
    print("modal still open after tabs:", modal_visible_after)

    # mobile screenshots
    m = ctx.new_page()
    m.set_viewport_size({"width": 390, "height": 844})
    m.goto(URL, wait_until="networkidle"); m.wait_for_timeout(700)
    m.evaluate("document.documentElement.style.scrollBehavior='auto'")
    m.evaluate("document.getElementById('deals-section').scrollIntoView({block:'start'}); window.scrollBy(0,-40)")
    m.wait_for_timeout(300)
    m.screenshot(path=f"{OUT}/audit-mobile-deals.png")
    m.locator("[data-detail]").first.click(); m.wait_for_timeout(500)
    card = m.evaluate("(() => { const c=document.querySelector('.modal-card'); return {scrollH: c.scrollHeight, clientH: c.clientHeight, canScroll: c.scrollHeight > c.clientHeight}; })()")
    print("mobile modal card:", card)
    m.screenshot(path=f"{OUT}/audit-mobile-modal.png")
    m.keyboard.press("Escape")
    m.evaluate("document.getElementById('watchlist-section').scrollIntoView({block:'start'}); window.scrollBy(0,-50)")
    m.wait_for_timeout(300)
    m.screenshot(path=f"{OUT}/audit-mobile-watch.png")
    print("console errors:", errs)
    b.close()
