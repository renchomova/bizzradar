#!/usr/bin/env python3
"""Vygeneruje ukážkové dáta pre vývoj UI (demo=true). Prepíše sa prvým live behom."""
import json
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import scraper  # noqa: E402

random.seed(7)
today = date(2026, 12, 27)
now = "2026-12-27T09:15:00Z"

DEMO = [
    ("VIE", "BKK", "Bangkok", "Thailand", 1290, 2150, "Turkish Airlines", 1, 740,
     "2027-03-10", "2027-03-21", "https://example.com/demo-bkk"),
    ("VIE", "HND", "Tokio", "Japan", 1640, 2780, "ANA", 0, 640,
     "2027-04-14", "2027-04-26", "https://example.com/demo-hnd"),
    ("BUD", "DPS", "Denpasar", "Indonesia", 1490, 2380, "Qatar Airways", 1, 900,
     "2027-05-12", "2027-05-25", "https://example.com/demo-dps"),
    ("PRG", "SIN", "Singapur", "Singapore", 1420, 2210, "Singapore Airlines", 1, 760,
     "2027-02-10", "2027-02-22", "https://example.com/demo-sin"),
    ("VIE", "JFK", "New York", "USA", 990, 1650, "Austrian Airlines", 0, 560,
     "2027-03-03", "2027-03-10", "https://example.com/demo-jfk"),
    ("KSC", "DXB", "Dubaj", "UAE", 890, 1420, "Emirates", 1, 480,
     "2027-02-17", "2027-02-25", "https://example.com/demo-dxb"),
    ("BUD", "DOH", "Dauha", "Katar", 780, 1390, "Qatar Airways", 1, 520,
     "2027-04-07", "2027-04-16", "https://example.com/demo-doh"),
    ("VIE", "MLE", "Malé", "Maldives", 1560, 2440, "Turkish Airlines", 1, 780,
     "2027-05-19", "2027-05-29", "https://example.com/demo-mle"),
]

deals = []
for origin, dest, city, country, price, avg, airline, stops, minutes, dep, ret, link in DEMO:
    d = {
        "id": f"deal:{origin}:{dest}:{dep}:{ret}:business",
        "kind": "deal", "cabin": "business", "origin": origin, "destination": dest,
        "city": city, "country": country, "price": price, "avg_price": avg,
        "discount": int(round((1 - price / avg) * 100)),
        "airline": airline, "stops": stops, "flight_minutes": minutes,
        "out_date": dep, "ret_date": ret, "nights": (date.fromisoformat(ret) - date.fromisoformat(dep)).days,
        "link": link, "image": "", "description": "", "found_at": now,
        "first_seen": now, "prev_price": None,
    }
    d["score"] = scraper.score_deal(d, avg * 1.05)
    deals.append(d)

deals.sort(key=lambda d: (-d["score"], d["price"]))

watch_cfg = [
    ("vie-bkk", "Bangkok", "VIE", "BKK", 1450, 1290, "2027-03-10", "2027-03-21", "Turkish Airlines", 1, 1350, 1900),
    ("vie-hnd", "Tokio (Haneda)", "VIE", "HND", 1900, 1640, "2027-04-14", "2027-04-26", "ANA", 0, 1750, 2400),
    ("vie-jfk", "New York (JFK)", "VIE", "JFK", 1250, 1310, "2027-03-03", "2027-03-10", "Austrian Airlines", 0, 1100, 1550),
    ("bud-dps", "Bali (Denpasar)", "BUD", "DPS", 1700, 1490, "2027-05-12", "2027-05-25", "Qatar Airways", 1, 1450, 2050),
]

history = {}
watch = []
for rid, label, origin, dest, threshold, price, dep, ret, airline, stops, low, high in watch_cfg:
    key = scraper.route_key(origin, dest, "business")
    base = price
    pts = []
    for i in range(21, 0, -1):
        d = today - timedelta(days=i)
        val = int(base * (1 + random.uniform(0.03, 0.22)) / 10) * 10
        pts.append([d.isoformat(), val])
    pts.append([today.isoformat(), price])
    history[key] = {"origin": origin, "destination": dest, "cabin": "business", "label": label, "points": pts}
    watch.append({
        "id": rid, "label": label, "origin": origin, "destination": dest, "cabin": "business",
        "max_price": threshold, "price": price, "out_date": dep, "ret_date": ret,
        "nights": (date.fromisoformat(ret) - date.fromisoformat(dep)).days,
        "airline": airline, "stops": stops, "typical_low": low, "typical_high": high,
        "level": "low" if price < low else "typical",
        "checked_at": now,
        "link": scraper.google_flights_link(origin, dest, dep, ret, "business"),
        "hit": price <= threshold,
    })

cfg = scraper.load_config()
payload = scraper.build_payload(deals, watch, history, {}, cfg, {"month": "2026-12", "requests": 0})
payload["updated_at"] = now
payload["demo"] = True
scraper.write_outputs(payload)
print("demo dáta zapísané:", len(deals), "deals,", len(watch), "watch trás")
