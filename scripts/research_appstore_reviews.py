#!/usr/bin/env python3
"""Collect App Store customer reviews from apps.apple.com 'see-all=reviews' pages, multi-storefront.

Context (2026-12-28): the public iTunes RSS customer-reviews JSON endpoint returns an empty
feed, so reviews are parsed from the serialized-server-data JSON server-rendered into the
public app page. No login, no CAPTCHA, no ToS breach: plain public HTML, one request per
storefront/page, throttled.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

APPS = {
    "Going": 6443738607,
    "Jacks Flight Club": 1298581144,
    "Skyscanner": 415458524,
    "Kayak": 305204535,
    "Hopper": 904052407,
    "Momondo": 436736538,
    "Kiwi.com": 657843853,
    "seats.aero": 6449265212,
    "Seat Alerts (ExpertFlyer)": 533533342,
}
STOREFRONTS = ["us", "gb", "ca", "au", "ie", "nz", "sg", "in"]

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
OUT = Path("/Users/renatachomova/Projects/bizzradar/data/research/appstore_reviews.json")


def fetch(url: str) -> str:
    p = subprocess.run(["curl", "-sL", "--max-time", "30", "-A", UA, url],
                       capture_output=True, text=True)
    return p.stdout


def parse(html: str):
    m = re.search(r'<script type="application/json" id="serialized-server-data">(.*?)</script>', html, re.S)
    if not m:
        return []
    try:
        d = json.loads(m.group(1))
        page = d["data"][0]["data"]
    except Exception:
        return []
    shelf = page.get("shelfMapping", {}).get("allProductReviews")
    if not shelf:
        return []
    out = []
    for it in shelf.get("items", []):
        rv = it.get("review") or {}
        if not rv.get("id"):
            continue
        out.append({
            "id": rv.get("id"),
            "title": rv.get("title"),
            "rating": rv.get("rating"),
            "date": rv.get("date"),
            "author": rv.get("reviewerName"),
            "text": rv.get("contents"),
            "developer_response": (rv.get("response") or {}).get("contents"),
            "developer_response_date": (rv.get("response") or {}).get("date"),
        })
    return out


def main():
    all_reviews = {}
    for name, app_id in APPS.items():
        collected = {}
        storefront_hits = []
        for cc in STOREFRONTS:
            url = f"https://apps.apple.com/{cc}/app/id{app_id}?see-all=reviews"
            html = fetch(url)
            reviews = parse(html)
            if reviews:
                storefront_hits.append((cc, len(reviews)))
            new = 0
            for r in reviews:
                if r["id"] in collected:
                    continue
                r["storefront"] = cc
                r["source_url"] = url
                collected[r["id"]] = r
                new += 1
            print(f"{name} [{cc}]: {len(reviews)} parsed, {new} new", file=sys.stderr)
            time.sleep(0.4)
        rs = list(collected.values())
        print(f"== {name}: {len(rs)} unique; storefronts {storefront_hits}", file=sys.stderr)
        all_reviews[name] = {
            "app_id": app_id,
            "app_store_url": f"https://apps.apple.com/us/app/id{app_id}",
            "reviews": rs,
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(all_reviews, ensure_ascii=False, indent=1))
    print("saved", OUT, sum(len(v["reviews"]) for v in all_reviews.values()))


if __name__ == "__main__":
    main()
