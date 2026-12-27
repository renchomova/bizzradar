#!/usr/bin/env python3
"""Vygeneruje PWA ikony (PNG) z icon.svg pomocou Playwright + Chrome."""
from pathlib import Path
from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parent.parent / "web"
SVG = WEB / "icon.svg"
SIZES = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180}
HTML = (
    '<html><body style="margin:0;background:transparent">'
    + '<img src="icon.svg" style="width:100vw;height:100vh;display:block">'
    + "</body></html>"
)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    for name, size in SIZES.items():
        (WEB / "_icon.html").write_text(HTML, encoding="utf-8")
        page = browser.new_page(viewport={"width": size, "height": size}, device_scale_factor=1)
        page.goto((WEB / "_icon.html").as_uri(), wait_until="load")
        page.wait_for_timeout(250)
        page.screenshot(path=str(WEB / name), omit_background=True)
        page.close()
        print("ok", name, size)
    browser.close()
    (WEB / "_icon.html").unlink(missing_ok=True)
