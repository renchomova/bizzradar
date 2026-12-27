"""Screenshoty lokálneho webu pre dizajn QA."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/index.html"
OUT = Path(__file__).resolve().parent

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 900})
    page.goto(URL, wait_until="networkidle")
    page.wait_for_timeout(800)
    page.screenshot(path=f"{OUT}/shot-top.png")
    page.evaluate("window.scrollTo(0, 700)")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/shot-deals.png")
    page.evaluate("document.getElementById('watchlist-section').scrollIntoView()")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/shot-watch.png")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(400)
    page.screenshot(path=f"{OUT}/shot-bottom.png")
    # mobile
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    m.goto(URL, wait_until="networkidle")
    m.wait_for_timeout(800)
    m.screenshot(path=f"{OUT}/shot-mobile.png")
    print("ok")
    b.close()
