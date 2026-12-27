#!/usr/bin/env python3
"""Stiahne OurAirports (public domain) a vygeneruje web/airports.json pre autocomplete."""
import csv
import io
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AIRPORTS_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
COUNTRIES_URL = "https://davidmegginson.github.io/ourairports-data/countries.csv"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "letenky-airports/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", errors="replace")


def main():
    countries = {}
    for row in csv.DictReader(io.StringIO(fetch(COUNTRIES_URL))):
        countries[row["code"]] = row["name"]
    out = []
    for row in csv.DictReader(io.StringIO(fetch(AIRPORTS_URL))):
        iata = (row.get("iata_code") or "").strip().upper()
        if not iata or len(iata) != 3:
            continue
        if (row.get("scheduled_service") or "") != "yes":
            continue
        if (row.get("type") or "") not in ("large_airport", "medium_airport"):
            continue
        out.append({
            "iata": iata,
            "name": row.get("name") or "",
            "city": row.get("municipality") or "",
            "country": countries.get(row.get("iso_country") or "", ""),
        })
    out.sort(key=lambda a: (a["country"], a["city"], a["iata"]))
    path = ROOT / "web" / "airports.json"
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"airports: {len(out)} → {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
