#!/usr/bin/env python3
"""BizzRadar – business flight deal radar.

Stiahne Google Flights Deals (SerpApi) pre sledované letiská, skontroluje
watchlist trás, zapíše históriu cien, vygeneruje web/data.js a pošle email
digest s novými zaujímavými ponukami.

Použitie:
    python scraper.py                 # auto: deals denne, watchlist v sledované dni
    python scraper.py --mode deals    # len deals radar
    python scraper.py --mode watch    # len watchlist
    python scraper.py --mode both     # oboje bez ohľadu na deň
    python scraper.py --no-email      # bez odoslania emailu (napr. ručný test)
"""
from __future__ import annotations

import argparse
import base64
import calendar
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any
from urllib.parse import quote_plus

import requests
import yaml

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"
CONFIG_PATH = ROOT / "config" / "settings.yml"
WATCHLIST_PATH = ROOT / "config" / "watchlist.json"
SERPAPI_URL = "https://serpapi.com/search.json"

CABIN_TO_CLASS = {"economy": 1, "premium_economy": 2, "business": 3, "first": 4}
CABIN_LABEL = {
    "economy": "Economy",
    "premium_economy": "Premium economy",
    "business": "Business",
    "first": "First",
}
# SerpApi stops: 1 = nonstop only, 2 = <=1 stop, 3 = <=2 stops
STOPS_PARAM = {0: 1, 1: 2, 2: 3}


class SerpApiError(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Pomocné funkcie
# --------------------------------------------------------------------------- #
def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path: Path, default: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    # Watchlist je v samostatnom JSON, aby sa dala pridávať z webu cez GitHub issue.
    wl = load_json(WATCHLIST_PATH, None)
    if isinstance(wl, list):
        cfg["watchlist"] = wl
    else:
        cfg.setdefault("watchlist", [])
    return cfg


def _int(value: Any) -> int | None:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _parse_day(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def nights_between(out_date: Any, ret_date: Any) -> int | None:
    a, b = _parse_day(out_date), _parse_day(ret_date)
    if not a or not b:
        return None
    return (b - a).days


def route_key(origin: str, destination: str, cabin: str) -> str:
    return f"{origin}>{destination}|{cabin}"


def add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    return date(y, m, 1)


def nth_weekday(year: int, month: int, weekday: int, n: int = 2) -> date:
    """n-tý výskyt weekdayu (0=Po) v danom mesiaci, napr. 2. streda."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (n - 1))


def _pb_varint(value: int) -> bytes:
    out = bytearray()
    while True:
        b = value & 0x7F
        value >>= 7
        if value:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _pb_bytes_field(field: int, payload: bytes) -> bytes:
    return _pb_varint((field << 3) | 2) + _pb_varint(len(payload)) + payload


def _pb_varint_field(field: int, value: int) -> bytes:
    return b"" if value == 0 else _pb_varint((field << 3) | 0) + _pb_varint(value)


def google_flights_tfs(origin: str, destination: str, out_date: str,
                        ret_date: str | None = None, travel_class: int = 3,
                        adults: int = 1) -> str:
    """Zostaví Google Flights `tfs` parameter (protobuf) – rovnaký ako fast-flights.

    Bez tfs by odkaz otvoril economy; týmto sa otvorí presná kabína (business) a dátumy.
    """
    legs = [(str(out_date)[:10], origin.upper(), destination.upper())]
    if ret_date:
        legs.append((str(ret_date)[:10], destination.upper(), origin.upper()))
    data = b""
    for day, frm, to in legs:
        fd = (_pb_bytes_field(2, day.encode())
              + _pb_bytes_field(13, _pb_bytes_field(2, frm.encode()))
              + _pb_bytes_field(14, _pb_bytes_field(2, to.encode())))
        data += _pb_bytes_field(3, fd)
    info = (data + _pb_bytes_field(8, bytes([1]) * max(1, int(adults)))
            + _pb_varint_field(9, int(travel_class))
            + _pb_varint_field(19, 1 if ret_date else 2))
    return base64.b64encode(info).decode("ascii")


def google_flights_link(origin: str, destination: str, out_date: str = "",
                        ret_date: str = "", cabin: str = "business") -> str:
    """Odkaz na Google Flights pre presnú kabínu a dátumy (tfs), inak obecný fallback."""
    if out_date:
        tfs = google_flights_tfs(origin, destination, out_date, ret_date or None,
                                 CABIN_TO_CLASS.get(cabin, 3))
        return f"https://www.google.com/travel/flights/search?tfs={tfs}&hl=en&curr=EUR"
    q = f"Flights from {origin} to {destination}"
    return "https://www.google.com/travel/flights?q=" + quote_plus(q) + "&curr=EUR&hl=en"


# --------------------------------------------------------------------------- #
# SerpApi
# --------------------------------------------------------------------------- #
def _usage(state: dict, today: date) -> dict:
    """Mesačné počítadlo requestov – resetuje sa 1. dňa kalendárneho mesiaca (UTC).

    `daily` (počty po dňoch) ostáva kvôli 30-dňovému kĺzavému stropu v `serpapi_search`.
    """
    usage = state.setdefault("usage", {})
    month = today.strftime("%Y-%m")
    if usage.get("month") != month:
        usage["month"] = month
        usage["requests"] = 0
    return usage


def serpapi_search(params: dict, state: dict, cfg: dict, today: date | None = None) -> dict:
    today = today or date.today()
    api_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    if not api_key:
        raise SerpApiError("SERPAPI_API_KEY nie je nastavený")
    usage = _usage(state, today)
    limit = int(cfg.get("budget", {}).get("monthly_requests", 230))
    if int(usage.get("requests", 0)) >= limit:
        raise BudgetExceeded(f"mesačný rozpočet {limit} vyhľadávaní vyčerpaný")
    # poistka nezávislá od toho, kedy presne SerpApi obnovuje kvótu: kĺzavý strop za 30 dní
    rolling_limit = int(cfg.get("budget", {}).get("rolling_30d_requests", limit))
    daily = usage.get("daily") or {}
    cutoff = (today - timedelta(days=29)).isoformat()
    today_s = today.isoformat()
    rolling = sum(int(v or 0) for k, v in daily.items() if cutoff <= k <= today_s)
    if rolling >= rolling_limit:
        raise BudgetExceeded(f"30-dňový kĺzavý limit {rolling_limit} vyhľadávaní vyčerpaný")
    query = dict(params)
    query["api_key"] = api_key
    resp = requests.get(SERPAPI_URL, params=query, timeout=45)
    try:
        data = resp.json()
    except ValueError:
        raise SerpApiError(f"HTTP {resp.status_code}: nečitateľná odpoveď")
    if resp.status_code != 200 or data.get("error"):
        raise SerpApiError(f"HTTP {resp.status_code}: {data.get('error', str(data)[:200])}")
    usage["requests"] = int(usage.get("requests", 0)) + 1
    daily = usage.setdefault("daily", {})
    daily[today_s] = int(daily.get(today_s, 0)) + 1
    prune_before = (today - timedelta(days=35)).isoformat()
    for old_key in [k for k in daily if k < prune_before]:
        daily.pop(old_key, None)
    return data


# --------------------------------------------------------------------------- #
# Skóre a normalizácia
# --------------------------------------------------------------------------- #
def score_deal(deal: dict, hist_median: float | None = None) -> int:
    """Skóre 0–100: zľava 55 %, kvalita letu 20 %, cena vs. vlastná história 25 %."""
    discount = max(0.0, min(float(deal.get("discount") or 0), 70.0))
    disc_score = discount / 70.0 * 100.0

    stops = int(deal.get("stops") or 0)
    stops_part = 70.0 if stops == 0 else (45.0 if stops == 1 else 20.0)
    minutes = int(deal.get("flight_minutes") or 0)
    if 0 < minutes <= 600:
        dur_part = 30.0
    elif minutes <= 840:
        dur_part = 20.0
    elif minutes:
        dur_part = 10.0
    else:
        dur_part = 15.0
    quality = stops_part + dur_part

    price = float(deal.get("price") or 0)
    if hist_median and hist_median > 0 and price > 0:
        hist_score = max(0.0, min(100.0, 50.0 + (hist_median - price) / hist_median * 250.0))
    else:
        hist_score = 50.0

    return int(round(0.55 * disc_score + 0.20 * quality + 0.25 * hist_score))


def verdict_for(item: dict, hist_median: float | None = None,
                typical_low: int | None = None, price_level: str | None = None) -> dict:
    """Verdikt „kúpiť teraz / sledovať / počkať“ podľa bežnej ceny, Google pásma a histórie."""
    price = float(item.get("price") or 0)
    avg = float(item.get("avg_price") or 0)
    level = str(price_level or item.get("level") or "").strip().lower()
    reasons = []
    buy = False
    wait_votes = 0
    votes = 0
    if avg > 0 and price > 0:
        votes += 1
        ratio = price / avg
        if ratio <= 0.6:
            buy = True
            reasons.append(f"{int(round((1 - ratio) * 100))} % pod bežnou cenou")
        elif ratio >= 0.9:
            wait_votes += 1
        else:
            reasons.append(f"{int(round((1 - ratio) * 100))} % pod bežnou cenou")
    if typical_low and price and price <= typical_low:
        buy = True
        reasons.append("pod spodnou hranicou bežného rozpätia")
    if level and price > 0:
        votes += 1
        if level == "low":
            reasons.append("Google: nízka cena")
            if typical_low and price <= typical_low * 1.05:
                buy = True
        elif level == "high":
            wait_votes += 1
    if hist_median and hist_median > 0 and price > 0:
        votes += 1
        diff = (hist_median - price) / hist_median
        if diff >= 0.10:
            buy = True
            reasons.append(f"{int(round(diff * 100))} % pod vlastným mediánom")
        elif diff <= -0.05:
            wait_votes += 1
    if buy:
        return {"code": "buy", "label": "kúpiť teraz",
                "reason": " · ".join(reasons[:2]) or "cena je pod obvyklou úrovňou"}
    if votes and wait_votes == votes:
        return {"code": "wait", "label": "počkať",
                "reason": "cena je nad obvyklou úrovňou – možno ešte klesne"}
    return {"code": "watch", "label": "sledovať",
            "reason": " · ".join(reasons[:2]) or "primeraná cena"}


def extract_price_insights(insights: dict | None) -> dict:
    """Vytiahne z Google `price_insights` typické rozpätie, hladinu a ~60-dňovú históriu ceny."""
    if not isinstance(insights, dict):
        return {}
    out: dict = {}
    typical = insights.get("typical_price_range") or []
    low = _int(typical[0]) if len(typical) > 0 else None
    high = _int(typical[1]) if len(typical) > 1 else None
    if low:
        out["typical_low"] = low
    if high:
        out["typical_high"] = high
    lowest = _int(insights.get("lowest_price"))
    if lowest:
        out["google_lowest"] = lowest
    level = str(insights.get("price_level") or "").strip().lower()
    if level:
        out["price_level"] = level
    pts = []
    for p in insights.get("price_history") or []:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            ts, val = _int(p[0]), _int(p[1])
            if ts and val:
                pts.append([ts, val])
    if pts:
        out["price_history"] = pts[-60:]
    return out


def is_error_fare(item: dict) -> bool:
    """Heuristika na podozrivo nízku cenu: ≤ 55 % typického minima alebo zľava ≥ 65 %."""
    price = _int(item.get("price")) or 0
    if not price:
        return False
    low = _int(item.get("typical_low"))
    if low and price <= low * 0.55:
        return True
    disc = _int(item.get("discount"))
    return bool(disc and disc >= 65)


def normalize_deal(raw: dict, cabin: str, found_at: str) -> dict | None:
    """Prevedie jednu položku z google_flights_deals na interný tvar."""
    origin = str(raw.get("departure_airport_code") or "").upper()
    destination = str(raw.get("arrival_airport_code") or "").upper()
    price = _int(raw.get("price"))
    if not origin or not destination or not price:
        return None

    out_date = str(raw.get("outbound_date") or raw.get("start_date") or "")[:10]
    ret_date = str(raw.get("return_date") or raw.get("end_date") or "")[:10]
    avg_price = _int(raw.get("average_price"))
    discount = _int(raw.get("discount_percentage"))
    if discount is None and avg_price and avg_price > 0:
        discount = int(round((1 - price / avg_price) * 100))
    if out_date and ret_date:
        nights = nights_between(out_date, ret_date)
    else:
        nights = _int(raw.get("nights"))

    return {
        "id": f"deal:{origin}:{destination}:{out_date}:{ret_date}:{cabin}",
        "kind": "deal",
        "cabin": cabin,
        "origin": origin,
        "destination": destination,
        "city": raw.get("name") or destination,
        "country": raw.get("country") or "",
        "price": price,
        "avg_price": avg_price,
        "discount": max(0, min(int(discount or 0), 100)),
        "airline": raw.get("airline") or "",
        "stops": int(raw.get("stops") or 0),
        "flight_minutes": _int(raw.get("flight_duration")) or 0,
        "out_date": out_date,
        "ret_date": ret_date,
        "nights": nights,
        "link": raw.get("flight_link")
        or google_flights_link(origin, destination, out_date, ret_date, cabin),
        "image": raw.get("thumbnail") or "",
        "description": raw.get("description") or "",
        "found_at": found_at,
    }


def history_median(history: dict, key: str, lookback: int = 45) -> float | None:
    entry = history.get(key) or {}
    points = entry.get("points") or []
    prices = [float(p[1]) for p in points[-lookback:] if len(p) > 1]
    if len(prices) < 3:
        return None
    return float(median(prices))


def record_history(history: dict, origin: str, destination: str, cabin: str,
                   price: int, label: str = "", today: date | None = None) -> None:
    today = today or date.today()
    key = route_key(origin, destination, cabin)
    entry = history.setdefault(key, {
        "origin": origin,
        "destination": destination,
        "cabin": cabin,
        "label": label or destination,
        "points": [],
    })
    if label:
        entry["label"] = label
    day = today.isoformat()
    points = entry.setdefault("points", [])
    if points and points[-1][0] == day:
        points[-1][1] = min(int(points[-1][1]), int(price))
    else:
        points.append([day, int(price)])
    entry["points"] = points[-180:]


def deal_is_valid(deal: dict, today: date, cfg: dict | None = None) -> bool:
    """Platná letenka: odlet musí byť aspoň o min_lead_days po dnešku (nie dnes ani v minulosti)."""
    out_dt = _parse_day(deal.get("out_date"))
    if out_dt is None:
        return False
    lead = int((cfg or {}).get("deals", {}).get("min_lead_days", 1) or 0)
    if out_dt < today + timedelta(days=lead):
        return False
    ret_dt = _parse_day(deal.get("ret_date"))
    if ret_dt is not None and ret_dt <= out_dt:
        return False
    return True


def filter_deals(raw_deals: list, cfg: dict, history: dict, discovered: dict,
                 found_at: str, debug: dict | None = None,
                 today: date | None = None, cabins: list | None = None) -> list:
    """Prefiltruje a ohodnotí deals; vráti najlepšie ponuky (max keep_per_origin na letisko)."""
    if today is None:
        today = _parse_day(str(found_at or "")[:10]) or date.today()
    def bump(reason: str) -> None:
        if debug is not None:
            debug[reason] = debug.get(reason, 0) + 1

    dcfg = cfg.get("deals", {})
    origins = {str(o).upper() for o in dcfg.get("origins", [])}
    excluded = {str(o).upper() for o in dcfg.get("exclude_destinations", [])}
    trip_min, trip_max = 0, 999
    if dcfg.get("trip_length"):
        parts = [int(x) for x in str(dcfg["trip_length"]).split(",")]
        trip_min, trip_max = parts[0], parts[-1]
    min_discount = float(dcfg.get("min_discount", 0))
    max_price = int(dcfg.get("max_price", 10 ** 9))
    max_stops = int(dcfg.get("max_stops", 9))
    min_minutes = int(dcfg.get("min_flight_minutes", 0))
    min_score = int(dcfg.get("min_score", 0))
    prefer = {str(a).strip().lower() for a in dcfg.get("prefer_airlines", []) if str(a).strip()}
    first_cfg = dcfg.get("first_class") or {}
    cabins_use = [cabins] if isinstance(cabins, str) else (cabins or dcfg.get("cabins", ["business"]))

    best: dict = {}
    for cabin in cabins_use:
        if cabin == "first":
            max_price_c = int(first_cfg.get("max_price", 3300))
            min_discount_c = float(first_cfg.get("min_discount", min_discount))
            min_score_c = int(first_cfg.get("min_score", min_score))
            max_stops_c = int(first_cfg.get("max_stops", max_stops))
            min_minutes_c = int(first_cfg.get("min_flight_minutes", min_minutes))
        else:
            max_price_c, min_discount_c, min_score_c = max_price, min_discount, min_score
            max_stops_c, min_minutes_c = max_stops, min_minutes
        for raw in raw_deals:
            deal = normalize_deal(raw, cabin, found_at)
            if not deal:
                bump("invalid")
                continue
            if deal["origin"] not in origins:
                bump("origin_not_allowed")
                continue
            if deal["destination"] in excluded:
                bump("excluded_destination")
                continue
            if deal["destination"] == deal["origin"]:
                bump("same_origin_destination")
                continue
            if deal["stops"] > max_stops_c:
                bump("too_many_stops")
                continue
            if deal["flight_minutes"] and deal["flight_minutes"] < min_minutes_c:
                bump("too_short")
                continue
            if deal["price"] > max_price_c:
                bump("too_expensive")
                continue
            if not deal_is_valid(deal, today, cfg):
                bump("departs_too_soon")
                continue
            if deal["discount"] < min_discount_c:
                bump("low_discount")
                continue
            if deal["nights"] is not None and not (trip_min <= deal["nights"] <= trip_max):
                bump("nights_out_of_range")
                continue
            key = route_key(deal["origin"], deal["destination"], cabin)
            deal["score"] = score_deal(deal, history_median(history, key))
            deal["verdict"] = verdict_for(deal, history_median(history, key))
            deal["preferred"] = is_preferred(deal.get("airline"), prefer)
            if deal["preferred"]:
                deal["score"] = min(100, deal["score"] + 8)
            if deal["score"] < min_score_c:
                bump("low_score")
                continue
            pair = (deal["origin"], deal["destination"], cabin)
            prev = best.get(pair)
            if prev is None or (deal["score"], -deal["price"]) > (prev["score"], -prev["price"]):
                best[pair] = deal

    ordered = sorted(best.values(), key=lambda d: (-d["score"], d["price"]))
    keep_per_origin = int(dcfg.get("keep_per_origin", 10))
    per_origin: dict = {}
    result = []
    for deal in ordered:
        bucket = per_origin.setdefault(deal["origin"], 0)
        if bucket >= keep_per_origin:
            continue
        per_origin[deal["origin"]] = bucket + 1
        result.append(deal)
    return result


# --------------------------------------------------------------------------- #
# Deals radar
# --------------------------------------------------------------------------- #
def probe_deals(cfg: dict, state: dict, today: date) -> None:
    """Dočasná diagnostika: overí, ako SerpApi vracia deals pre business."""
    variants = [
        ("A business VIE single, defaults", {"departure_id": "VIE", "travel_class": 3}),
        ("B business VIE single, range+trip", {
            "departure_id": "VIE", "travel_class": 3,
            "outbound_date": f"{today.isoformat()},{(today + timedelta(days=180)).isoformat()}",
            "trip_length": "5,16", "stops": 2, "max_price": 4000,
        }),
        ("C business VIE single, gl=us", {
            "departure_id": "VIE", "travel_class": 3, "gl": "us",
            "outbound_date": f"{today.isoformat()},{(today + timedelta(days=180)).isoformat()}",
            "trip_length": "5,16", "stops": 2, "max_price": 4000,
        }),
        ("D economy VIE single, range+trip", {
            "departure_id": "VIE", "travel_class": 1,
            "outbound_date": f"{today.isoformat()},{(today + timedelta(days=180)).isoformat()}",
            "trip_length": "5,16", "stops": 2, "max_price": 4000,
        }),
    ]
    for name, extra in variants:
        params = {"engine": "google_flights_deals", "currency": "EUR", "hl": "en",
                  "gl": "sk", "type": 1}
        params.update(extra)
        try:
            data = serpapi_search(params, state, cfg, today)
        except SerpApiError as exc:
            print("PROBE", name, "ERROR", exc)
            continue
        deals = data.get("deals") or []
        prices = [d.get("price") for d in deals if isinstance(d.get("price"), (int, float))]
        print(f"PROBE {name}: count={len(deals)} min={min(prices) if prices else None} "
              f"max={max(prices) if prices else None} "
              f"with_avg={sum(1 for d in deals if d.get('average_price') is not None)}")
        print("  search_parameters:", json.dumps(data.get("search_parameters"), ensure_ascii=False))
        if deals:
            print("  first:", json.dumps(deals[0], ensure_ascii=False)[:700])
            long_haul = [d for d in deals if (d.get("flight_duration") or 0) >= 300]
            print("  long-haul (>=300min):", len(long_haul))
            for d in long_haul[:3]:
                print("    lh:", d.get("departure_airport_code"), "→", d.get("arrival_airport_code"),
                      d.get("name"), d.get("price"), "avg", d.get("average_price"),
                      "dur", d.get("flight_duration"), "stops", d.get("stops"))


def fetch_deals(cfg: dict, state: dict, history: dict, today: date,
                origins: list | None = None, cabin: str | None = None) -> list:
    dcfg = cfg.get("deals", {})
    if not dcfg.get("enabled", True):
        return []
    if origins is None:
        origins = dcfg.get("origins", [])
    cabins = [cabin] if cabin else dcfg.get("cabins", ["business"])
    found_at = iso_now()
    all_deals: list = []
    raw_total = 0
    for cabin in cabins:
        # Poznámka: comma-separated viac letísk v departure_id vracia pre deals
        # nekvalitné výsledky (chýba average_price/discount, len krátke lety),
        # preto voláme deals pre každé letisko samostatne.
        for origin in origins:
            params = {
                "engine": "google_flights_deals",
                "departure_id": str(origin).upper(),
                "travel_class": CABIN_TO_CLASS.get(cabin, 3),
                "currency": cfg.get("currency", "EUR"),
                "hl": cfg.get("hl", "en"),
                "gl": cfg.get("gl", "sk"),
                "type": 1,
                "outbound_date": f"{today.isoformat()},{(today + timedelta(days=int(dcfg.get('window_days', 180)))).isoformat()}",
                "trip_length": str(dcfg.get("trip_length", "5,16")),
                "stops": STOPS_PARAM.get(int(dcfg.get("max_stops", 1)), 2),
                "max_price": int(dcfg.get("max_price", 4000)),
            }
            data = serpapi_search(params, state, cfg, today)
            got = data.get("deals") or []
            raw_total += len(got)
            all_deals.extend(got)
            prices = [d.get("price") for d in got if isinstance(d.get("price"), (int, float))]
            print(f"deals raw [{cabin}] z {params['departure_id']}: {len(got)} položiek"
                  f" (min {min(prices) if prices else '-'}, max {max(prices) if prices else '-'})")
            for raw in got[:5]:
                print("   raw:", raw.get("departure_airport_code"), "→", raw.get("arrival_airport_code"),
                      raw.get("name"), "|", raw.get("price"), "/", raw.get("average_price"),
                      "| −", raw.get("discount_percentage"), "% | stops", raw.get("stops"),
                      "| min", raw.get("flight_duration"))
    debug: dict = {}
    result = filter_deals(all_deals, cfg, history, {}, found_at, debug=debug, today=today, cabins=cabins)
    state["last_debug"] = {"deals_raw": raw_total, "deal_filter": debug}
    print("deals filter:", json.dumps(debug, ensure_ascii=False))
    return result


# --------------------------------------------------------------------------- #
# Watchlist
# --------------------------------------------------------------------------- #
WATCH_VARIANT_KINDS = ("business_ow", "economy_return", "premium_return")


def watch_variant_for_day(cfg: dict, today: date) -> str | None:
    """Ak je dnes deň variantu ceny (business one-way / economy return / premium return), vráti jeho typ."""
    wv = cfg.get("watch_variants") or {}
    if not wv.get("enabled", False):
        return None
    days = wv.get("days") or {}
    val = days.get(today.weekday())
    if val is None:
        val = days.get(str(today.weekday()))
    val = str(val or "").strip()
    return val if val in WATCH_VARIANT_KINDS else None


def sample_dates(route: dict, today: date) -> list:
    """Vráti zoznam (odlet, návrat) pre sledovanú trasu.

    Aby cheapest-dates mriežka postupne pokryla viac dátumov a trvaní:
    - každý druhý týždeň sa mesiac posunie o +1 (iné dátumy),
    - dĺžka pobytu sa strieda medzi stredom, max a min z trip_nights.
    """
    nights = route.get("trip_nights") or [10, 14]
    lo, hi = int(nights[0]), int(nights[-1])
    mid = int(round((lo + hi) / 2))
    variants = [mid, hi, lo]
    week = today.isocalendar()[1]
    weekday = int(route.get("weekday", 2))
    picks = []
    for i, offset in enumerate(route.get("months_ahead", [2, 4])):
        months_shift = (week // 2 + i) % 2
        target = add_months(today, int(offset) + months_shift)
        dep = nth_weekday(target.year, target.month, weekday, 2)
        if dep <= today + timedelta(days=14):
            continue
        n = variants[(week + i) % 3]
        picks.append((dep.isoformat(), (dep + timedelta(days=n)).isoformat()))
    return picks


def _option_price(data: dict) -> tuple:
    """Vráti (najnižšia cena, najlepšia ponuka) z odpovede google_flights."""
    options = list(data.get("best_flights") or []) + list(data.get("other_flights") or [])
    priced = [o for o in options if _int(o.get("price"))]
    if not priced:
        return None, None
    best = min(priced, key=lambda o: _int(o.get("price")) or 10 ** 9)
    return _int(best.get("price")), best


def pick_option(data: dict, target_price: int | None = None) -> tuple:
    """Vyberie ponuku z google_flights: najbližšiu cene dealu, inak najlacnejšiu."""
    options = list(data.get("best_flights") or []) + list(data.get("other_flights") or [])
    priced = [o for o in options if _int(o.get("price"))]
    if not priced:
        return None, None
    chosen = None
    if target_price:
        tolerance = max(25, int(target_price * 0.1))
        close = [o for o in priced if abs((_int(o.get("price")) or 0) - target_price) <= tolerance]
        if close:
            chosen = min(close, key=lambda o: abs((_int(o.get("price")) or 0) - target_price))
    if chosen is None:
        chosen = min(priced, key=lambda o: _int(o.get("price")) or 10 ** 9)
    return _int(chosen.get("price")), chosen


def airlines_of(flights_or_segments: list | None) -> list:
    """Unikátne aerolinky itinerára v poradí výskytu (napr. ['Austrian', 'EgyptAir'])."""
    out = []
    for f in flights_or_segments or []:
        name = str((f or {}).get("airline") or "").strip()
        if name and name not in out:
            out.append(name)
    return out


def join_airlines(names: list | None) -> str:
    """Zobrazí mix aeroliniek ako 'Austrian + EgyptAir', aby nebolo jasné len z prvej."""
    names = [n for n in (names or []) if n]
    if not names:
        return ""
    if len(names) <= 3:
        return " + ".join(names)
    return " + ".join(names[:3]) + f" +{len(names) - 3}"


def _clean_extensions(values) -> list:
    out = []
    for v in values or []:
        s = str(v or "").strip()
        if s and s not in out:
            out.append(s)
    return out


def bag_states(extensions) -> dict:
    """Odvodí stavy batožiny z textových `extensions` Google Flights.

    Nikdy nič nedopĺňa odhadom: ak text o batožine nehovorí, stav je „unknown“.
    """
    low = " | ".join(_clean_extensions(extensions)).lower()

    def _detect(include_patterns, fee_patterns):
        state, count = "unknown", None
        if any(re.search(p, low) for p in fee_patterns or []):
            state = "fee"
        for p in include_patterns or []:
            m = re.search(p, low)
            if not m:
                continue
            if "for a fee" in m.group(0):
                state = "fee"
            else:
                state = "included"
                if m.groups() and m.group(1) and m.group(1).isdigit():
                    count = int(m.group(1))
            break
        return {"state": state, "count": count}

    checked = _detect(
        [r"(?:includes?|with|plus)\s+(\d+)?\s*(?:free\s+)?checked\s+bag(?:gage)?s?",
         r"(\d+)\s+(?:free\s+)?checked\s+bag(?:gage)?s?\s+(?:included|free)",
         r"checked\s+bag(?:gage)?\s+included"],
        [r"checked\s+bag(?:gage)?s?\s+(?:is|are)?\s*(?:available\s+)?for\s+a\s+fee"])
    carry = _detect(
        [r"(?:includes?|with|plus)\s+(\d+)?\s*(?:free\s+)?carry[-\s]?on\s+bag",
         r"carry[-\s]?on\s+bag\s+included",
         r"cabin\s+bag\s+included"],
        [r"carry[-\s]?on\s+bag\s+(?:is\s+)?for\s+a\s+fee",
         r"cabin\s+bag\s+(?:is\s+)?for\s+a\s+fee"])
    personal = _detect(
        [r"personal\s+item\s+included"],
        [r"personal\s+item\s+(?:is\s+)?for\s+a\s+fee"])
    return {
        "personal": personal,
        "carry_on": carry,
        "checked": checked,
        "self_transfer": "separate ticket" in low,
        "fare_conditions_vary": "depend on the return flight" in low,
    }


def _public_bags(states: dict) -> dict:
    return {k: {"state": states[k]["state"], "count": states[k].get("count")}
            for k in ("personal", "carry_on", "checked")}


def parse_baggage_policy(lines) -> dict:
    """Z textov Google „1 free carry-on“, „2 free checked bags“, „1st checked bag: 99-187“ → stavy."""
    low = " | ".join(str(x) for x in (lines or [])).lower()
    carry = {"state": "unknown", "count": None}
    checked = {"state": "unknown", "count": None}
    fee_text = ""
    m = re.search(r"(\d+)\s+free\s+carry[-\s]?on", low)
    if m:
        carry = {"state": "included", "count": int(m.group(1))}
    elif re.search(r"no\s+free\s+carry[-\s]?on|carry[-\s]?on\s+(?:bag\s+)?(?:is\s+)?for\s+a\s+fee", low):
        carry = {"state": "fee", "count": None}
    m = re.search(r"(\d+)\s+free\s+checked\s+bag", low)
    if m:
        checked = {"state": "included", "count": int(m.group(1))}
    elif re.search(r"(?:1st|first)\s+checked\s+bag\s+free", low):
        checked = {"state": "included", "count": 1}
    elif re.search(r"\d+(?:st|nd|rd|th)?\s+checked\s+bag(?:gage)?s?\s+free", low):
        checked = {"state": "included", "count": None}
    elif re.search(r"no\s+free\s+checked\s+bag|checked\s+bag\w*\s+(?:is\s+)?(?:available\s+)?for\s+a\s+fee", low):
        checked = {"state": "fee", "count": None}
    m = re.search(r"(\d+(?:st|nd|rd|th)?)\s+checked\s+bag:\s*([0-9a-z€$£.,\s\-–]+)", low)
    if m and checked["state"] == "unknown":
        checked = {"state": "fee", "count": None}
        fee_text = m.group(2).strip()
    if checked["state"] == "fee" and fee_text:
        checked["fee_text"] = fee_text
    return {"personal": {"state": "unknown", "count": None}, "carry_on": carry,
            "checked": checked, "checked_fee_text": fee_text}


def parse_baggage_summary(bp: dict | None) -> dict:
    if not isinstance(bp, dict) or not bp:
        return {}
    out = {}
    for key in ("together", "departing", "returning"):
        if bp.get(key):
            out[key] = parse_baggage_policy(bp[key])
    return out


def cabin_key(value: str | None) -> str:
    c = str(value or "").lower()
    if "business" in c:
        return "business"
    if "premium" in c:
        return "premium_economy"
    if "first" in c:
        return "first"
    if "economy" in c or "coach" in c:
        return "economy"
    return ""


def classify_cabin_mix(segments: list) -> dict:
    """Klasifikuje mix kabín v itinerári (Economy prípoj + Business, First + Business a pod.).

    segments: zoznam dictov s travel_class, duration (min) a voliteľne _dir ('out'/'ret').
    """
    items = []
    for s in segments or []:
        key = cabin_key(s.get("travel_class"))
        if not key:
            continue
        items.append({"key": key, "dur": _int(s.get("duration")) or 0, "dir": s.get("_dir") or ""})
    if not items:
        return {}
    total = sum(x["dur"] for x in items)
    mins = {k: sum(x["dur"] for x in items if x["key"] == k)
            for k in ("business", "economy", "premium_economy", "first")}
    lower = [x for x in items if x["key"] in ("economy", "premium_economy")]
    longest = max(items, key=lambda x: x["dur"])["key"]
    eco_segs = [x for x in items if x["key"] == "economy"]
    eco_short = bool(eco_segs) and all(
        x["dur"] <= 180 or (total and x["dur"] / total <= 0.25) for x in eco_segs)
    has_first = mins["first"] > 0
    has_other = (mins["business"] + mins["economy"] + mins["premium_economy"]) > 0
    typ = "pure_business"
    if has_first and not has_other:
        typ = "pure_first"
    elif has_first:
        typ = "first_mix"
    elif lower:
        if (longest == "business" and mins["economy"] > 0 and eco_short
                and mins["economy"] >= mins["premium_economy"]):
            typ = "eco_feeder_business"
        elif longest == "business" and mins["premium_economy"] > 0:
            typ = "premium_mix"
        elif longest == "economy":
            typ = "long_eco_mix"
        else:
            typ = "mixed_other"
    elif mins["business"] == 0 and mins["first"] > 0 and longest == "first":
        typ = "pure_first"
    dir_items = lower + ([x for x in items if x["key"] == "first"] if has_first and has_other else [])
    return {
        "type": typ,
        "business_minutes": mins["business"],
        "economy_minutes": mins["economy"],
        "premium_minutes": mins["premium_economy"],
        "first_minutes": mins["first"],
        "total_minutes": total,
        "lower_classes": sorted({x["key"] for x in lower}),
        "outbound_mixed": any(x["dir"] == "out" for x in dir_items),
        "return_mixed": any(x["dir"] == "ret" for x in dir_items),
    }


def cabin_mix_from_detail(detail: dict | None) -> dict:
    d = detail or {}
    segs = []
    for s in d.get("segments") or []:
        segs.append(dict(s, _dir="out"))
    for s in d.get("return_segments") or []:
        segs.append(dict(s, _dir="ret"))
    return classify_cabin_mix(segs)


def record_cabin_mix_prices(state: dict, scope: str, data: dict, today: date) -> None:
    """Zmeria ceny mixed vs pure business v jednej odpovedi Google Flights (0 extra requestov)."""
    stats = state.setdefault("cabin_mix_stats", {})
    if scope not in stats and len(stats) >= 200:
        return
    month = today.strftime("%Y-%m")
    bucket = stats.setdefault(scope, {}).setdefault(month, {})
    options = list(data.get("best_flights") or []) + list(data.get("other_flights") or [])
    for o in options:
        price = _int(o.get("price"))
        if not price:
            continue
        segs = [{"travel_class": f.get("travel_class"), "duration": f.get("duration")}
                for f in (o.get("flights") or [])]
        mix = classify_cabin_mix(segs)
        if not mix.get("type"):
            continue
        b = bucket.get(mix["type"]) or {"n": 0, "sum": 0, "min": price}
        b["n"] += 1
        b["sum"] += price
        b["min"] = min(b.get("min") or price, price)
        bucket[mix["type"]] = b
    # drž len posledných 6 mesiacov na scope
    if len(bucket) > 6:
        for m in sorted(bucket)[:-6]:
            bucket.pop(m, None)


def _apply_booking_options(detail: dict, bo: dict) -> None:
    """Uloží booking_options (predajcovia, ceny, batožina, tarifné podmienky) do detailu."""
    bps = bo.get("baggage_prices") or {}
    options = []
    for b in (bo.get("booking_options") or [])[:10]:
        together = b.get("together") or {}
        departing = b.get("departing") or {}
        primary = together or departing
        if not primary:
            continue
        options.append({
            "seller": primary.get("book_with") or "",
            "airline": bool(primary.get("airline")),
            "price": _int(primary.get("price")),
            "title": primary.get("option_title") or "",
            "extensions": _clean_extensions(primary.get("extensions")),
            "baggage_prices": [str(x) for x in (primary.get("baggage_prices") or []) if str(x).strip()],
            "separate_tickets": bool(b.get("separate_tickets")),
        })
    if options:
        detail["fare_options"] = options
    if isinstance(bps, dict) and bps:
        detail["baggage_prices"] = {k: [str(x) for x in (v or []) if str(x).strip()]
                                    for k, v in bps.items() if v}
        detail["baggage"] = parse_baggage_summary(detail["baggage_prices"])
    if any(o.get("separate_tickets") for o in options):
        detail.setdefault("flags", {})["self_transfer"] = True
    titles = [o["title"] for o in options if o.get("title")]
    if titles and not detail.get("fare_brand"):
        detail["fare_brand"] = titles[0]


_BOOKING_CACHE_FIELDS = ("return_segments", "return_layovers", "return_duration",
                         "baggage_prices", "baggage", "fare_options", "fare_brand")


def _booking_cache_key(base_params: dict, option: dict) -> str:
    segs = option.get("flights") or []
    fl = ",".join(str(f.get("flight_number") or "") for f in segs)
    return "|".join([
        str(base_params.get("departure_id") or ""),
        str(base_params.get("arrival_id") or ""),
        str(base_params.get("outbound_date") or ""),
        str(base_params.get("return_date") or ""),
        str(base_params.get("travel_class") or ""),
        fl,
        str(_int(option.get("price")) or ""),
    ])


def _age_days(iso_ts: str | None) -> int:
    try:
        ts = datetime.strptime(iso_ts or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - ts).days
    except Exception:
        return 10 ** 6


def _prune_booking_cache(cache: dict, ttl_days: int, max_entries: int = 200) -> None:
    keep_days = max(ttl_days * 3, 90)
    for key in [k for k, v in cache.items() if _age_days(v.get("fetched_at")) > keep_days]:
        cache.pop(key, None)
    if len(cache) > max_entries:
        ordered = sorted(cache, key=lambda x: cache[x].get("fetched_at") or "")
        for key in ordered[: len(cache) - max_entries]:
            cache.pop(key, None)


def attach_booking_details(option: dict, base_params: dict, cfg: dict, state: dict,
                           today: date, detail: dict) -> int:
    """Doplní spiatočnú cestu + booking options (batožina, tarify) pre selected let.

    Google Flights ich vracia až na ďalších krokoch:
      departure_token → spiatočné lety (round-trip) → booking_token → booking_options.
    Výsledok sa cacheuje podľa itinerára (rovnaké lety/dátumy/cena) na `booking_cache_days`,
    takže opakovaná kontrola toho istého letu = 0 requestov.
    Vráti počet spotrebovaných SerpApi requestov (0–2); chyby zhltne (detail zostane bez nich).
    """
    cache = state.setdefault("booking_cache", {})
    ttl_days = max(1, int(cfg.get("booking_cache_days", 30) or 30))
    key = _booking_cache_key(base_params, option)
    cached = cache.get(key)
    if cached and _age_days(cached.get("fetched_at")) <= ttl_days:
        for field in _BOOKING_CACHE_FIELDS:
            if cached.get(field) is not None:
                detail[field] = cached[field]
        if cached.get("self_transfer"):
            detail.setdefault("flags", {})["self_transfer"] = True
        return 0
    used = 0
    return_option = None
    token = option.get("booking_token")
    dep_token = option.get("departure_token")
    if not token and dep_token:
        p2 = dict(base_params)
        p2["departure_token"] = dep_token
        data2 = None
        try:
            data2 = serpapi_search(p2, state, cfg, today)
            used += 1
        except (BudgetExceeded, SerpApiError) as exc:
            print(f"! booking step2: {exc}", file=sys.stderr)
        if data2:
            opts2 = list(data2.get("best_flights") or []) + list(data2.get("other_flights") or [])
            if opts2:
                with_token = [o for o in opts2 if o.get("booking_token")]
                return_option = min(with_token or opts2, key=lambda o: _int(o.get("price")) or 10 ** 9)
                if return_option.get("booking_token"):
                    token = return_option["booking_token"]
                elif with_token:
                    token = with_token[0]["booking_token"]
    if return_option:
        rd = parse_option_detail(return_option)
        if rd.get("segments"):
            detail["return_segments"] = rd["segments"]
            detail["return_layovers"] = rd.get("layovers") or []
            detail["return_duration"] = rd.get("total_duration") or None
            if not detail.get("aircraft"):
                detail["aircraft"] = rd.get("aircraft") or []
    if not token:
        return used
    p3 = dict(base_params)
    p3["booking_token"] = token
    bo = None
    try:
        bo = serpapi_search(p3, state, cfg, today)
        used += 1
    except (BudgetExceeded, SerpApiError) as exc:
        print(f"! booking options: {exc}", file=sys.stderr)
    if bo:
        _apply_booking_options(detail, bo)
    if any(detail.get(f) for f in _BOOKING_CACHE_FIELDS):
        entry = {"fetched_at": iso_now(),
                 "self_transfer": bool((detail.get("flags") or {}).get("self_transfer"))}
        for field in _BOOKING_CACHE_FIELDS:
            if detail.get(field) is not None:
                entry[field] = detail[field]
        cache[key] = entry
        _prune_booking_cache(cache, ttl_days)
    return used


def parse_option_detail(option: dict | None) -> dict:
    """Prepíše ponuku google_flights na detail letu pre modal na webe (úseky, lietadlá, prestupy)."""
    if not option:
        return {}
    option_ext = _clean_extensions(option.get("extensions"))
    segments = []
    for f in option.get("flights") or []:
        dep = f.get("departure_airport") or {}
        arr = f.get("arrival_airport") or {}
        segments.append({
            "airline": f.get("airline") or "",
            "flight_number": f.get("flight_number") or "",
            "airplane": f.get("airplane") or "",
            "from": dep.get("id") or "",
            "from_name": dep.get("name") or "",
            "to": arr.get("id") or "",
            "to_name": arr.get("name") or "",
            "departure": dep.get("time") or "",
            "arrival": arr.get("time") or "",
            "duration": _int(f.get("duration")) or 0,
            "travel_class": f.get("travel_class") or "",
            "extensions": _clean_extensions(f.get("extensions")),
        })
    layovers = []
    for l in option.get("layovers") or []:
        layovers.append({
            "id": l.get("id") or "",
            "name": l.get("name") or "",
            "duration": _int(l.get("duration")) or 0,
            "overnight": bool(l.get("overnight")),
            "separate_ticket": bool(l.get("separate_ticket") or l.get("self_transfer")),
        })
    aircraft = []
    for seg in segments:
        ap = seg["airplane"].strip()
        if ap and ap not in aircraft:
            aircraft.append(ap)
    carbon = option.get("carbon_emissions") or {}
    this_flight = _int(carbon.get("this_flight"))
    airlines = airlines_of(segments)
    all_ext = _clean_extensions(option_ext + [e for s in segments for e in s.get("extensions") or []])
    for seg in segments:
        seg["bags"] = _public_bags(bag_states(option_ext + list(seg.get("extensions") or [])))
    st = bag_states(all_ext)
    flags = {
        "self_transfer": bool(st["self_transfer"] or any(l.get("separate_ticket") for l in layovers)),
        "fare_conditions_vary": bool(st["fare_conditions_vary"]),
    }
    return {
        "segments": segments,
        "layovers": layovers,
        "airlines": airlines,
        "airline_label": join_airlines(airlines),
        "total_duration": _int(option.get("total_duration")) or 0,
        "price": _int(option.get("price")),
        "carbon_kg": int(round(this_flight / 1000)) if this_flight else None,
        "aircraft": aircraft,
        "aircraft_summary": " · ".join(aircraft),
        "extensions": all_ext,
        "flags": flags,
    }


def is_preferred(name_or_names, prefer) -> bool:
    """Je aerolinka (alebo niektorá z aeroliniek itinerára) v zozname preferovaných?

    Zhovievavé na varianty názvu: 'Etihad' sedí na 'Etihad Airways', 'ANA' na 'ANA'…
    """
    names = name_or_names if isinstance(name_or_names, (list, tuple, set)) else [name_or_names]
    plist = [str(p).strip().lower() for p in (prefer or []) if str(p).strip()]
    for raw in names:
        n = str(raw or "").strip().lower()
        if not n:
            continue
        for p in plist:
            if n == p or p.startswith(n + " ") or n.startswith(p + " "):
                return True
    return False


def _apply_itinerary_airlines(item: dict, names: list) -> None:
    """Ak sú v itinerári viaceré aerolinky, label sa zobrazí ako 'Austrian + EgyptAir'."""
    names = [n for n in (names or []) if n]
    if not names:
        return
    item["airlines"] = names
    item["airline_main"] = names[0]
    if len(names) > 1 or not item.get("airline"):
        item["airline"] = join_airlines(names)
        item["mixed_airlines"] = len(names) > 1


def _apply_price_insights(item: dict, insights: dict | None) -> None:
    """Dopíše price insights (typické rozpätie, hladina, história) a error-fare príznak."""
    ins = insights or {}
    for key in ("typical_low", "typical_high", "google_lowest", "price_level", "price_history"):
        if ins.get(key):
            item[key] = ins[key]
    if ins.get("typical_low") and ins.get("typical_high") and not item.get("avg_price"):
        item["avg_price"] = int(round((ins["typical_low"] + ins["typical_high"]) / 2))
    item["error_fare"] = is_error_fare(item)


def _detail_has_booking(detail: dict | None) -> bool:
    d = detail or {}
    return bool(d.get("fare_options") or d.get("baggage_prices") or d.get("baggage"))


def enrich_reserve_requests(cfg: dict, state: dict, today: date) -> int:
    """Koľko requestov ešte treba tento mesiac rezervovať na enrich (detaily/batožina)."""
    enrich_max = int(cfg.get("budget", {}).get("enrich_monthly", 0) or 0)
    if enrich_max <= 0:
        return 0
    eu = state.get("enrich_usage") or {}
    used = int(eu.get("requests", 0)) if eu.get("month") == today.strftime("%Y-%m") else 0
    return max(0, enrich_max - used)


def enrich_deals(deals: list, cfg: dict, state: dict, today: date,
                 slots: int | None = None) -> int:
    """Doplní k dealom detail letu (úseky, typ lietadla) + Booking options (batožina/tarify).

    Cache drží state['enrichment'] podľa id dealu; staršie detaily bez batožiny/taríf
    skúsi doplniť znova najviac raz za 14 dní.
    """
    dcfg = cfg.get("deals", {})
    if slots is None:
        slots = int(dcfg.get("enrich_per_run", 2))
    cache = state.setdefault("enrichment", {})
    # mesačný strop na detaily (aby enrich nezožral rozpočet na deals/watchlist)
    eusage = state.setdefault("enrich_usage", {})
    month = today.strftime("%Y-%m")
    if eusage.get("month") != month:
        eusage.clear()
        eusage["month"] = month
        eusage["requests"] = 0
    enrich_max = int(cfg.get("budget", {}).get("enrich_monthly", 45))
    done = 0
    # priorita: ponuky bez aerolinky (doplní sa z itinerára), potom podľa skóre
    ordered = sorted(enumerate(deals), key=lambda pair: (
        0 if not pair[1].get("airline") else 1, -int(pair[1].get("score") or 0)))
    for _, deal in ordered:
        cached = cache.get(deal["id"])
        if cached and cached.get("detail"):
            detail = cached["detail"]
            detail["airlines"] = detail.get("airlines") or airlines_of(detail.get("segments"))
            detail["airline_label"] = join_airlines(detail["airlines"])
            deal["detail"] = detail
            deal["aircraft_summary"] = detail.get("aircraft_summary", "")
            _apply_itinerary_airlines(deal, detail["airlines"])
            _apply_price_insights(deal, detail.get("price_insights"))
            detail["cabin_mix"] = detail.get("cabin_mix") or cabin_mix_from_detail(detail)
            deal["cabin_mix"] = detail["cabin_mix"]
            # staršie detaily bez Booking options (batožina/tarify) skús doplniť znova (max 1×/14 dní)
            if _detail_has_booking(detail):
                continue
            attempted = detail.get("booking_attempted_at")
            if attempted and _age_days(attempted) < 14:
                continue
        if done >= slots:
            continue
        if int(eusage.get("requests", 0)) >= enrich_max:
            print("! enrich: mesačný strop detailov vyčerpaný", file=sys.stderr)
            break
        params = {
            "engine": "google_flights",
            "departure_id": deal["origin"],
            "arrival_id": deal["destination"],
            "outbound_date": deal["out_date"],
            "return_date": deal["ret_date"],
            "type": 1,
            "travel_class": CABIN_TO_CLASS.get(deal.get("cabin", "business"), 3),
            "currency": cfg.get("currency", "EUR"),
            "hl": cfg.get("hl", "en"),
            "gl": cfg.get("gl", "sk"),
            "stops": STOPS_PARAM.get(int(dcfg.get("max_stops", 1)), 2),
        }
        try:
            data = serpapi_search(params, state, cfg, today)
        except BudgetExceeded as exc:
            print(f"! enrich: {exc}", file=sys.stderr)
            break
        except SerpApiError as exc:
            print(f"! enrich {deal['origin']}→{deal['destination']}: {exc}", file=sys.stderr)
            continue
        _, option = pick_option(data, int(deal["price"]))
        detail = parse_option_detail(option)
        if not detail:
            continue
        detail["fetched_at"] = iso_now()
        ins = extract_price_insights(data.get("price_insights"))
        if ins:
            detail["price_insights"] = ins
        extra = attach_booking_details(option, params, cfg, state, today, detail)
        detail["booking_attempted_at"] = iso_now()
        detail["cabin_mix"] = cabin_mix_from_detail(detail)
        deal["cabin_mix"] = detail["cabin_mix"]
        record_cabin_mix_prices(state, f"{deal['origin']}-{deal['destination']}", data, today)
        cache[deal["id"]] = {"detail": detail}
        deal["detail"] = detail
        deal["aircraft_summary"] = detail.get("aircraft_summary", "")
        _apply_itinerary_airlines(deal, detail.get("airlines") or [])
        _apply_price_insights(deal, ins)
        eusage["requests"] = int(eusage.get("requests", 0)) + 1 + extra
        done += 1
        print(f"enrich {deal['origin']}→{deal['destination']}: "
              f"{detail.get('aircraft_summary') or 'typ lietadla neznámy'}")
    return done


def probe_booking_options(cfg: dict, state: dict, today: date) -> None:
    """Manuálna sonda: overí, čo Google Flights vracia v booking options (batožina, tarifa).

    Použitie: python scraper.py --mode probe_baggage  (2 SerpApi requesty)
    """
    params = {
        "engine": "google_flights",
        "departure_id": "VIE",
        "arrival_id": "BKK",
        "outbound_date": (today + timedelta(days=45)).isoformat(),
        "return_date": (today + timedelta(days=57)).isoformat(),
        "type": 1,
        "travel_class": 3,
        "currency": cfg.get("currency", "EUR"),
        "hl": cfg.get("hl", "en"),
        "gl": cfg.get("gl", "sk"),
    }
    data = serpapi_search(params, state, cfg, today)
    opts = list(data.get("best_flights") or []) + list(data.get("other_flights") or [])
    print("PROBE flights:", len(opts), "| top-level keys:", sorted(data.keys()))
    if not opts:
        return
    opt = opts[0]
    print("PROBE option keys:", sorted(opt.keys()))
    print("PROBE option:", json.dumps({"price": opt.get("price"), "extensions": opt.get("extensions"),
                                       "has_booking_token": bool(opt.get("booking_token"))}, ensure_ascii=False))
    token = opt.get("booking_token")
    dep_token = opt.get("departure_token")
    if not token and dep_token:
        print("PROBE: round-trip → skúšam departure_token krok")
        step2_params = dict(params)
        step2_params["departure_token"] = dep_token
        data2 = serpapi_search(step2_params, state, cfg, today)
        opts2 = list(data2.get("best_flights") or []) + list(data2.get("other_flights") or [])
        print("PROBE step2 keys:", sorted(data2.keys()), "| options:", len(opts2))
        if opts2:
            o2 = opts2[0]
            print("PROBE step2 option keys:", sorted(o2.keys()))
            print("PROBE step2 option:", json.dumps({"price": o2.get("price"), "flights": len(o2.get("flights") or []),
                                                     "extensions": o2.get("extensions"),
                                                     "has_booking_token": bool(o2.get("booking_token"))}, ensure_ascii=False))
            for o2 in opts2:
                if o2.get("booking_token"):
                    opt = o2
                    token = o2["booking_token"]
                    break
    if not token:
        for o in opts:
            if o.get("booking_token"):
                opt = o
                token = o["booking_token"]
                print("PROBE: token found on another option, price", o.get("price"))
                break
    if not token:
        print("PROBE: žiadny booking_token v odpovedi")
        return
    bo_params = dict(params)
    bo_params["booking_token"] = token
    bo = serpapi_search(bo_params, state, cfg, today)
    print("PROBE booking keys:", sorted(bo.keys()))
    print("PROBE baggage_prices:", json.dumps(bo.get("baggage_prices"), ensure_ascii=False))
    bos = bo.get("booking_options") or []
    print("PROBE booking_options count:", len(bos))
    for b in bos[:4]:
        t = b.get("together") or {}
        print("PROBE opt:", json.dumps({
            "separate_tickets": b.get("separate_tickets"), "book_with": t.get("book_with"),
            "price": t.get("price"), "option_title": t.get("option_title"),
            "extensions": t.get("extensions"), "baggage_prices": t.get("baggage_prices"),
        }, ensure_ascii=False))


def prune_enrichment(state: dict, deals: list) -> None:
    cache = state.get("enrichment") or {}
    keep = {d["id"] for d in deals}
    now = now_utc()
    pruned = {}
    for key, entry in cache.items():
        if key not in keep:
            continue
        at = _safe_dt((entry.get("detail") or {}).get("fetched_at"))
        if at and now - at > timedelta(days=45):
            continue
        pruned[key] = entry
    state["enrichment"] = pruned


def days_in_month(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def watch_day_ok(today: date, cfg: dict) -> bool:
    """Je dnes watchlist deň? (watchlist_days + voliteľná periodicita každých N týždňov)."""
    if today.weekday() not in [int(d) for d in cfg.get("watchlist_days", [0])]:
        return False
    every = max(1, int(cfg.get("watch_every_n_weeks", 1) or 1))
    if every > 1:
        parity = int(cfg.get("watch_week_parity", 0) or 0)
        if today.isocalendar()[1] % every != parity:
            return False
    return True


def watch_reserve_requests(cfg: dict, today: date) -> int:
    """Odhad, koľko requestov ešte tento mesiac zhltne watchlist."""
    routes = cfg.get("watchlist") or []
    days = cfg.get("watchlist_days", [0])
    if not routes:
        return 0
    samples_cfg = int(cfg.get("watch_samples_per_run", 0) or 0)
    if samples_cfg > 0:
        per_watch_run = len(routes) * samples_cfg
    elif len(days) > 1:
        # viac watch dní v týždni = vzorky sa delia medzi ne (1 vzorka na trasu a deň)
        per_watch_run = len(routes)
    else:
        per_watch_run = sum(max(1, len(r.get("months_ahead", [2, 4]))) for r in routes)
    # plný itinerár (spiatočná cesta + booking options) = viac requestov na vzorku
    per_watch_run *= max(1, int(cfg.get("watch_requests_per_itinerary", 1) or 1))
    total = 0
    d = today
    end = date(today.year, today.month, days_in_month(today))
    while d <= end:
        if watch_day_ok(d, cfg):
            total += per_watch_run
        d += timedelta(days=1)
    return total


def deal_cabin_for_run(cfg: dict, today: date, now: datetime | None = None) -> str:
    """Ktorú kabínu deals radar kontroluje v tomto behu: First každý n-tý beh, inak Business."""
    dcfg = cfg.get("deals", {})
    fc = dcfg.get("first_class") or {}
    if not fc.get("enabled", False):
        return "business"
    every = max(1, int(fc.get("every_n_runs", 3) or 3))
    runs_per_day = max(1, int(dcfg.get("runs_per_day", 3)))
    now = now or now_utc()
    run_idx = (0 if now.hour < 12 else 1) if runs_per_day >= 2 else 0
    idx = today.toordinal() * runs_per_day + run_idx
    return "first" if idx % every == 0 else "business"


def deal_monthly_budget(cfg: dict, today: date) -> int:
    """Koľko deals requestov sa zmestí do mesiaca po odpočítaní watchlistu a enrichu."""
    cap = int(cfg.get("budget", {}).get("monthly_requests", 245))
    month_start = today.replace(day=1)
    watch = watch_reserve_requests(cfg, month_start)
    enrich = int(cfg.get("budget", {}).get("enrich_monthly", 0) or 0)
    return max(0, cap - watch - enrich)


def first_class_days_in_month(cfg: dict, today: date) -> set:
    """Dni v mesiaci, kedy sa popri dennom business behu spraví extra First class call."""
    fc = cfg.get("deals", {}).get("first_class") or {}
    if not fc.get("enabled", False):
        return set()
    days = days_in_month(today)
    budget = deal_monthly_budget(cfg, today)
    extra = max(0, budget - days)  # business 1× každý deň musí ostať
    n = min(days, int(fc.get("max_calls_per_month", 4) or 0), extra)
    if n <= 0:
        return set()
    return {max(1, min(days, int(round((i + 0.5) * days / n)))) for i in range(n)}


def enrich_slot_today(cfg: dict, today: date) -> bool:
    """Rozloží enrich (8 detailov × 3 req = 24/mes) rovnomerne do ~8 dní v mesiaci."""
    dcfg = cfg.get("deals", {})
    slots = int(dcfg.get("enrich_calls_per_month", 0) or 0)
    if slots <= 0:
        em = int(cfg.get("budget", {}).get("enrich_monthly", 0) or 0)
        slots = em // 3 if em >= 3 else 0
    if slots <= 0:
        return False
    days = days_in_month(today)
    n = min(slots, days)
    chosen = {max(1, min(days, int(round((i + 0.5) * days / n)))) for i in range(n)}
    return today.day in chosen


def plan_deal_run(cfg: dict, state: dict, today: date,
                  now: datetime | None = None) -> tuple[str | None, list[str]]:
    """Denný režim (šetrí requesty a drží čerstvé dáta každý deň):

    - každý deň 1× business deals (rotácia VIE → BUD → PRG),
    - pár dní v mesiaci (max_calls_per_month, napr. 4) extra First class call na 2. behu,
    - celkový počet deals requestov = deal_monthly_budget (35 = 31 business + 4 first).
    """
    dcfg = cfg.get("deals", {})
    if not dcfg.get("enabled", True):
        return None, []
    origins = [str(o).upper() for o in dcfg.get("origins", [])]
    if not origins:
        return None, []
    cap = int(cfg.get("budget", {}).get("monthly_requests", 245))
    used = int(_usage(state, today).get("requests", 0))
    reserve_watch = watch_reserve_requests(cfg, today)
    if state.get("watch_last_run_date") == today.isoformat():
        per_day = len(cfg.get("watchlist") or []) * max(1, int(cfg.get("watch_samples_per_run", 0) or 1))
        reserve_watch = max(0, reserve_watch - per_day)
    reserve = reserve_watch + enrich_reserve_requests(cfg, state, today)
    avail = cap - used - reserve
    if avail <= 0:
        return None, []
    now = now or now_utc()
    runs_per_day = max(1, int(dcfg.get("runs_per_day", 2)))
    run_idx = (0 if now.hour < 12 else 1) if runs_per_day >= 2 else 0
    fc = dcfg.get("first_class") or {}
    first_days = first_class_days_in_month(cfg, today)
    cabin = "business"
    if run_idx == 1:
        if fc.get("enabled", False) and today.day in first_days:
            cabin = "first"
        else:
            return None, []
    elif runs_per_day == 1 and fc.get("enabled", False) and today.day in first_days:
        cabin = "first"
    if cabin == "first":
        cur = int(state.get("first_class_cursor") or 0)
        origin = origins[cur % len(origins)]
        state["first_class_cursor"] = cur + 1
        return cabin, [origin]
    slot = (today.toordinal() - 1) % len(origins)
    return cabin, [origins[slot]]


def plan_deal_origins(cfg: dict, state: dict, today: date,
                      now: datetime | None = None) -> list:
    """Rozdelí mesačný rozpočet medzi behy; pri tesnom rozpočte rotuje letiská podľa slotu."""
    dcfg = cfg.get("deals", {})
    origins = [str(o).upper() for o in dcfg.get("origins", [])]
    if not origins:
        return []
    cap = int(cfg.get("budget", {}).get("monthly_requests", 230))
    usage = _usage(state, today)
    used = int(usage.get("requests", 0))
    runs_per_day = max(1, int(dcfg.get("runs_per_day", 3)))
    days_left = days_in_month(today) - today.day + 1
    runs_left = max(1, days_left * runs_per_day)
    reserve = watch_reserve_requests(cfg, today) + enrich_reserve_requests(cfg, state, today)
    avail = cap - used - reserve
    per_run = avail / runs_left
    k = int(per_run)
    if k <= 0 and avail > 0:
        k = 1
    k = max(0, min(len(origins), k))
    max_per_run = int(dcfg.get("max_origins_per_run", 0) or 0)
    if max_per_run > 0:
        k = min(k, max_per_run)
    if k == 0:
        return []
    if k >= len(origins):
        return origins
    if runs_per_day == 1:
        # 1 beh denne → letiská sa rotujú po dňoch (VIE → BUD → PRG → …)
        slot = today.toordinal() % len(origins)
    elif runs_per_day == 2:
        # 2 behy denne (06:30 + 18:30 UTC) → 2 requesty denne, rotácia pokračuje cez všetky letiská
        now = now or now_utc()
        run_idx = 0 if now.hour < 12 else 1
        slot = (today.toordinal() * 2 + run_idx) % len(origins)
    else:
        now = now or now_utc()
        # 3 behy denne: 06:30 → slot 0 (VIE), 12:30 → slot 1 (BUD), 18:30 → slot 2 (PRG)
        slot = max(0, (now.hour // 6) - 1) % len(origins)
    picked = [origins[(slot + i) % len(origins)] for i in range(k)]
    state["deal_cursor"] = (slot + k) % len(origins)
    return picked


def fetch_watchlist(cfg: dict, state: dict, history: dict, today: date,
                    only_route: str | None = None, price_only: bool = False) -> list:
    """Skontroluje watchlist; vráti zoznam 'watch' kandidátov (aj neúspešných kvôli UI)."""
    watch_state = state.setdefault("watch", {})
    watch_dates = state.setdefault("watch_dates", {})
    watch_variants = state.setdefault("watch_variants", {})
    variant_kind = watch_variant_for_day(cfg, today)
    hits = []
    for route in cfg.get("watchlist", []):
        if only_route:
            wanted = {x.strip() for x in only_route.split(",") if x.strip()}
            if route.get("id") not in wanted:
                continue
        origin_cfg = str(route.get("origin") or "ANY").upper()
        any_origin = origin_cfg in ("ANY", "*", "ALL", "AKOKOLVEK", "AKÝKOĽVEK", "")
        pool = [str(o).upper() for o in cfg.get("watchlist_origins", ["VIE", "BUD", "PRG", "KSC"])]
        departures = pool if any_origin else [origin_cfg]
        origin = departures[0]  # pri ANY sa prepíše na skutočné letisko z vybraného letu
        destination = str(route["destination"]).upper()
        cabin = route.get("cabin", "business")
        best = None  # (price, option, dep, ret, insights)
        alt_offers = {}  # label aeroliniek -> najlacnejšia ponuka z tejto kontroly
        prefer = {str(a).strip().lower() for a in cfg.get("deals", {}).get("prefer_airlines", [])}
        checked_any = False

        def collect_alt_offers(data, dep, ret):
            for opt in list(data.get("best_flights") or []) + list(data.get("other_flights") or []):
                p = _int(opt.get("price"))
                fl = opt.get("flights") or []
                if not p or not fl:
                    continue
                names = airlines_of(fl)
                label = join_airlines(names)
                if not label:
                    continue
                cur = alt_offers.get(label)
                if cur is None or p < cur["price"]:
                    alt_offers[label] = {
                        "airline": label,
                        "price": p,
                        "stops": max(0, len(fl) - 1),
                        "mixed": len(names) > 1,
                        "preferred": is_preferred(names, prefer),
                        "out_date": dep,
                        "ret_date": ret,
                        "option": opt,
                        "insights": data.get("price_insights") or {},
                    }

        picks = sample_dates(route, today)
        watch_days = [int(d) for d in cfg.get("watchlist_days", [0])]
        samples_cfg = int(cfg.get("watch_samples_per_run", 0) or 0)
        if samples_cfg > 0 and len(picks) > samples_cfg:
            picks = picks[:samples_cfg]
        elif today.weekday() in watch_days and len(watch_days) > 1 and len(picks) > 1:
            # viac watch dní v týždni: každý beh 1 vzorka, spolu rovnaké 2 vzorky/trasa/týždeň
            picks = [picks[watch_days.index(today.weekday()) % len(picks)]]

        def make_params(dep: str, ret: str) -> dict:
            return {
                "engine": "google_flights",
                "departure_id": ",".join(departures),
                "arrival_id": destination,
                "outbound_date": dep,
                "return_date": ret,
                "type": 1,
                "travel_class": CABIN_TO_CLASS.get(cabin, 3),
                "currency": cfg.get("currency", "EUR"),
                "hl": cfg.get("hl", "en"),
                "gl": cfg.get("gl", "sk"),
                "stops": STOPS_PARAM.get(int(cfg.get("deals", {}).get("max_stops", 1)), 2),
            }

        def make_oneway_params(frm: str, to: str, day: str, travel_class: int) -> dict:
            return {
                "engine": "google_flights",
                "departure_id": frm,
                "arrival_id": to,
                "outbound_date": day,
                "type": 2,
                "travel_class": travel_class,
                "currency": cfg.get("currency", "EUR"),
                "hl": cfg.get("hl", "en"),
                "gl": cfg.get("gl", "sk"),
                "stops": STOPS_PARAM.get(int(cfg.get("deals", {}).get("max_stops", 1)), 2),
            }

        # Variantový deň (1 request/trasa/deň, bez roundtrip business kontroly):
        # utorok/... podľa configu → business one-way tam, economy return, premium return.
        # Roundtrip business cena sa kontroluje v ostatné dni; varianty sa skladajú pre rovnaký pár dátumov.
        if variant_kind and picks and (watch_state.get(route.get("id")) or {}).get("price") is not None:
            dep, ret = picks[0]
            pool_str = ",".join(departures)
            if variant_kind == "business_ow":
                vparams = make_oneway_params(pool_str, destination, dep, CABIN_TO_CLASS["business"])
                return_cabin = "business"
            else:
                vcls = CABIN_TO_CLASS["premium_economy" if variant_kind == "premium_return" else "economy"]
                vparams = make_oneway_params(destination, pool_str, ret, vcls)
                return_cabin = "premium_economy" if variant_kind == "premium_return" else "economy"
            try:
                vdata = serpapi_search(vparams, state, cfg, today)
            except BudgetExceeded:
                print("! watchlist varianty: vyčerpaný mesačný rozpočet, preskakujem zvyšok", file=sys.stderr)
                break
            vprice, voption = _option_price(vdata)
            if vprice is not None:
                vfl = (voption or {}).get("flights") or []
                vnames = airlines_of(vfl)
                vat = iso_now()
                if variant_kind == "business_ow":
                    actual_from = ((vfl[0].get("departure_airport") or {}).get("id") if vfl else "") or (departures[0] if departures else "")
                    vlink = google_flights_link(actual_from, destination, dep, "", "business")
                else:
                    actual_to = ((vfl[-1].get("arrival_airport") or {}).get("id") if vfl else "") or (departures[0] if departures else "")
                    vlink = google_flights_link(destination, actual_to, ret, "", return_cabin)
                vpair = f"{dep}|{ret}"
                vrow = {
                    "price": vprice,
                    "airline": join_airlines(vnames),
                    "stops": max(0, len(vfl) - 1),
                    "out_date": dep,
                    "ret_date": ret,
                    "pair": vpair,
                    "at": vat,
                    "link": vlink,
                }
                rvars = watch_variants.setdefault(route.get("id"), {})
                rvars[variant_kind] = vrow
                # kombinácie: business tam (one-way) + economy/premium späť (one-way), iba pre rovnaký pár dátumov
                outbound = rvars.get("business_ow")
                for ret_key, combo_key in (("economy_return", "business_economy"),
                                           ("premium_return", "business_premium")):
                    back = rvars.get(ret_key)
                    if outbound and back and outbound.get("pair") == vpair and back.get("pair") == vpair:
                        rvars[combo_key] = {
                            "price": int(outbound["price"]) + int(back["price"]),
                            "out_date": dep,
                            "ret_date": ret,
                            "pair": vpair,
                            "at": vat,
                            "parts": {"outbound": outbound["price"], "return": back["price"]},
                            "links": {"outbound": outbound.get("link") or "", "return": back.get("link") or ""},
                        }
                print(f"watch {origin}→{destination} variant {variant_kind}: "
                      f"{join_airlines(vnames) or '?'} {vprice} €")
            continue

        for dep, ret in picks:
            params = make_params(dep, ret)
            try:
                data = serpapi_search(params, state, cfg, today)
            except BudgetExceeded:
                print("! watchlist: vyčerpaný mesačný rozpočet, preskakujem zvyšok", file=sys.stderr)
                break
            checked_any = True
            price, option = _option_price(data)
            if price is None:
                continue
            # cenová mriežka: každý skontrolovaný dátum si pamätáme (cheapest dates)
            dates_map = watch_dates.setdefault(route.get("id"), {})
            dates_map[dep] = {"out_date": dep, "ret_date": ret, "price": price, "at": iso_now()}
            collect_alt_offers(data, dep, ret)
            if best is None or price < best[0]:
                best = (price, option, dep, ret, data.get("price_insights") or {})

        # orež mriežku na 12 najnovších dátumov a zahoď už odletané dátumy
        if route.get("id") in watch_dates:
            ordered = sorted(watch_dates[route.get("id")].values(),
                             key=lambda x: x.get("at") or "", reverse=True)
            ordered = [x for x in ordered
                       if (_parse_day(x.get("out_date")) or today) >= today + timedelta(days=1)][:12]
            watch_dates[route.get("id")] = {x["out_date"]: x for x in ordered}

        threshold = int(route.get("max_price", 10 ** 9))
        checked_at = iso_now()
        if best:
            cheapest_price, cheapest_option, _, _, _ = best
            price, option, dep, ret, insights = best
            cheapest_airline = join_airlines(airlines_of((cheapest_option or {}).get("flights") or []))
            picked_preferred = False
            # Hlavná ponuka: najlacnejšia JEDNO-aerolinková preferovaná, ak nie je drahšia
            # ako watch_prefer_max_premium % nad absolútne najlacnejšou (inak zostáva najlacnejšia).
            pref_single = [a for a in alt_offers.values() if a["preferred"] and not a["mixed"]]
            if pref_single and cheapest_price:
                cand = min(pref_single, key=lambda x: x["price"])
                limit = cheapest_price * (1 + float(cfg.get("watch_prefer_max_premium", 15)) / 100.0)
                if cand["price"] <= limit and (cand["airline"] != cheapest_airline or cand["price"] != cheapest_price):
                    price, option, dep, ret = cand["price"], cand["option"], cand["out_date"], cand["ret_date"]
                    insights = cand.get("insights") or {}
                    picked_preferred = True
            flights = (option or {}).get("flights") or []
            if any_origin:
                first_id = ((flights[0].get("departure_airport") or {}).get("id") if flights else "") or ""
                origin = str(first_id).upper() if first_id else departures[0]
            stops = max(0, len(flights) - 1)
            airline_names = airlines_of(flights)
            airline = join_airlines(airline_names)
            airline_main = airline_names[0] if airline_names else ""
            minutes = _int((option or {}).get("total_duration")) or 0
            detail = parse_option_detail(option)
            detail["fetched_at"] = checked_at
            if price_only:
                # Denná kontrola sumy: žiadne booking options (0 extra requestov).
                # Batožinu a tarify necháme z poslednej plnej kontroly, označíme ich ako staršie.
                prev_detail = ((watch_state.get(route.get("id")) or {}).get("detail") or {})
                for field in _BOOKING_CACHE_FIELDS:
                    if detail.get(field) is None and prev_detail.get(field) is not None:
                        detail[field] = prev_detail[field]
                if (prev_detail.get("flags") or {}).get("self_transfer"):
                    detail.setdefault("flags", {})["self_transfer"] = True
                if any(detail.get(f) for f in _BOOKING_CACHE_FIELDS):
                    detail["booking_stale"] = True
                    detail["booking_fetched_at"] = (prev_detail.get("booking_fetched_at")
                                                    or prev_detail.get("fetched_at") or "")
            else:
                attach_booking_details(option, make_params(dep, ret), cfg, state, today, detail)
            detail["cabin_mix"] = cabin_mix_from_detail(detail)
            record_cabin_mix_prices(state, f"watch-{route.get('id')}", data, today)
            typical = insights.get("typical_price_range") or [None, None]
            low = _int(typical[0]) if typical else None
            high = _int(typical[1]) if len(typical) > 1 else None
            avg = int(round((low + high) / 2)) if low and high else None
            ins = extract_price_insights(insights)
            price_history = ins.get("price_history") or []
            level = str(insights.get("price_level") or "").strip().lower()
            error_fare = is_error_fare({"price": price, "typical_low": low})
            hist = history_median(history, route_key(origin, destination, cabin))
            alt_list = [{k: v for k, v in a.items() if k not in ("option", "insights")}
                        for a in sorted(alt_offers.values(), key=lambda x: (x["price"], not x["preferred"]))[:8]]
            row = {
                "id": route.get("id"),
                "label": route.get("label", destination),
                "origin": origin,
                "any_origin": any_origin,
                "origins_pool": ",".join(departures) if any_origin else "",
                "destination": destination,
                "cabin": cabin,
                "max_price": threshold,
                "price": price,
                "out_date": dep,
                "ret_date": ret,
                "nights": nights_between(dep, ret),
                "airline": airline,
                "airlines": airline_names,
                "airline_main": airline_main,
                "mixed_airlines": len(airline_names) > 1,
                "airline_options": alt_list,
                "picked_preferred": picked_preferred,
                "cheapest_price": cheapest_price,
                "cheapest_airline": cheapest_airline,
                "stops": stops,
                "flight_minutes": minutes,
                "aircraft_summary": detail.get("aircraft_summary", ""),
                "cabin_mix": detail.get("cabin_mix") or {},
                "detail": detail,
                "typical_low": low,
                "typical_high": high,
                "avg_price": avg,
                "level": level,
                "price_level": level,
                "google_lowest": ins.get("google_lowest"),
                "price_history": price_history,
                "error_fare": error_fare,
                "checked_at": checked_at,
                "link": google_flights_link(origin, destination, dep, ret, cabin),
                "hit": price <= threshold,
                "verdict": verdict_for({"price": price, "avg_price": avg}, hist, low, level),
            }
            watch_state[route.get("id")] = {k: v for k, v in row.items() if k not in ("id", "label", "cabin", "max_price")}
            pick_note = (f" [★ preferovaná; najlacnejšie {cheapest_airline} {cheapest_price} €]"
                         if picked_preferred else "")
            print(f"watch {origin}→{destination}: {airline} {price} €{pick_note} · ďalšie: "
                  + (", ".join(f"{a['airline']} {a['price']} €" for a in alt_list if a["airline"] != airline)[:220]
                     or "–"))
            record_history(history, origin, destination, cabin, price, route.get("label", destination), today)
            if price <= threshold:
                discount = int(round((1 - price / avg) * 100)) if avg and avg > 0 else 0
                hit = {
                    "id": f"watch:{route.get('id')}:{dep}:{ret}",
                    "kind": "watch",
                    "cabin": cabin,
                    "origin": origin,
                    "destination": destination,
                    "city": route.get("label", destination),
                    "country": "",
                    "price": price,
                    "avg_price": avg,
                    "discount": max(0, discount),
                    "airline": airline,
                    "airlines": airline_names,
                    "airline_main": airline_main,
                    "mixed_airlines": len(airline_names) > 1,
                    "picked_preferred": picked_preferred,
                    "cheapest_price": cheapest_price,
                    "cheapest_airline": cheapest_airline,
                    "stops": stops,
                    "flight_minutes": minutes,
                    "aircraft_summary": detail.get("aircraft_summary", ""),
                    "detail": detail,
                    "out_date": dep,
                    "ret_date": ret,
                    "nights": nights_between(dep, ret),
                    "link": row["link"],
                    "image": "",
                    "description": "",
                    "found_at": checked_at,
                }
                hit["score"] = score_deal(hit, hist)
                hit["verdict"] = verdict_for(hit, hist, low, level)
                hits.append(hit)
        elif checked_any:
            # beh prebehol, ale nič sa nenašlo – zapíšeme aspoň čas kontroly
            prev = watch_state.get(route.get("id")) or {}
            prev["checked_at"] = checked_at
            watch_state[route.get("id")] = prev
    return hits


# --------------------------------------------------------------------------- #
# Alerty a dedupe
# --------------------------------------------------------------------------- #
def alert_fingerprint(item: dict) -> str:
    bucket = int(item["price"] // 50) * 50
    return f"{item.get('kind','deal')}:{item['origin']}>{item['destination']}|{item.get('out_date','')}|{item.get('cabin','business')}|{bucket}"


def should_alert(item: dict, state: dict, now: datetime | None = None) -> bool:
    now = now or now_utc()
    alerted = state.setdefault("alerted", {})
    fp = alert_fingerprint(item)
    if fp in alerted:
        return False
    route = f"{item['origin']}>{item['destination']}|{item.get('cabin', 'business')}"
    for record in alerted.values():
        if record.get("route") != route:
            continue
        try:
            at = datetime.strptime(record.get("at", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if now - at < timedelta(days=7) and item["price"] > float(record.get("price", 0)) * 0.85:
            return False
    return True


def mark_alerted(items: list, state: dict, now: datetime | None = None) -> None:
    now = now or now_utc()
    alerted = state.setdefault("alerted", {})
    for item in items:
        alerted[alert_fingerprint(item)] = {
            "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "price": item["price"],
            "route": f"{item['origin']}>{item['destination']}|{item.get('cabin', 'business')}",
        }
    cutoff = now - timedelta(days=120)
    state["alerted"] = {
        k: v for k, v in alerted.items()
        if _safe_dt(v.get("at")) and _safe_dt(v.get("at")) >= cutoff
    }


def _safe_dt(value: Any) -> datetime | None:
    try:
        return datetime.strptime(str(value), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


# --------------------------------------------------------------------------- #
# Zostavenie payloadu pre web + email
# --------------------------------------------------------------------------- #
def watch_rows(cfg: dict, state: dict, today: date | None = None) -> list:
    rows = []
    dates_all = state.get("watch_dates") or {}
    for route in cfg.get("watchlist", []):
        rid = route.get("id")
        saved = (state.get("watch") or {}).get(rid) or {}
        route_origin = str(route.get("origin") or "ANY").upper()
        any_origin = route_origin in ("ANY", "*", "ALL", "AKOKOLVEK", "AKÝKOĽVEK", "")
        origin_use = (str(saved.get("origin")).upper()
                      if any_origin and saved.get("origin") else route_origin)
        pool = [str(o).upper() for o in cfg.get("watchlist_origins", ["VIE", "BUD", "PRG", "KSC"])]
        dates_map = dates_all.get(rid) or {}
        dates_list = sorted(dates_map.values(), key=lambda x: (x.get("price") or 10 ** 9))
        if today is not None:
            dates_list = [x for x in dates_list
                          if (_parse_day(x.get("out_date")) or today) >= today + timedelta(days=1)]
        dates_list = dates_list[:8]
        all_variants = (state.get("watch_variants") or {}).get(rid) or {}
        cur_pair = f"{saved.get('out_date') or ''}|{saved.get('ret_date') or ''}"
        variants = {
            k: v for k, v in all_variants.items()
            if k in ("business_ow", "business_economy", "business_premium")
            and isinstance(v, dict) and v.get("price") and v.get("pair") == cur_pair
        }
        row = {
            "id": rid,
            "label": route.get("label", route.get("destination")),
            "origin": origin_use,
            "any_origin": any_origin,
            "origins_pool": ",".join(pool) if any_origin else "",
            "destination": str(route["destination"]).upper(),
            "cabin": route.get("cabin", "business"),
            "max_price": int(route.get("max_price", 10 ** 9)),
            "price": saved.get("price"),
            "out_date": saved.get("out_date"),
            "ret_date": saved.get("ret_date"),
            "nights": saved.get("nights"),
            "airline": saved.get("airline") or "",
            "airlines": saved.get("airlines") or [],
            "airline_main": saved.get("airline_main") or saved.get("airline") or "",
            "mixed_airlines": bool(saved.get("mixed_airlines")) or len(saved.get("airlines") or []) > 1,
            "airline_options": saved.get("airline_options") or [],
            "picked_preferred": bool(saved.get("picked_preferred")),
            "cheapest_price": saved.get("cheapest_price"),
            "cheapest_airline": saved.get("cheapest_airline") or "",
            "stops": saved.get("stops"),
            "aircraft_summary": saved.get("aircraft_summary") or "",
            "detail": saved.get("detail") or {},
            "cabin_mix": saved.get("cabin_mix") or cabin_mix_from_detail(saved.get("detail")),
            "typical_low": saved.get("typical_low"),
            "typical_high": saved.get("typical_high"),
            "avg_price": saved.get("avg_price"),
            "level": saved.get("level") or saved.get("price_level") or "",
            "google_lowest": saved.get("google_lowest"),
            "price_history": saved.get("price_history") or [],
            "error_fare": bool(saved.get("error_fare")),
            "checked_at": saved.get("checked_at"),
            "link": (
                google_flights_link(origin_use, str(route["destination"]).upper(),
                                    saved.get("out_date") or "", saved.get("ret_date") or "",
                                    route.get("cabin", "business"))
                if saved.get("out_date")
                else (saved.get("link") or google_flights_link(
                    origin_use, str(route["destination"]).upper(), "",
                    "", route.get("cabin", "business")))
            ),
            "hit": bool(saved.get("price") and int(saved["price"]) <= int(route.get("max_price", 10 ** 9))),
            "verdict": saved.get("verdict") or {},
            "dates": dates_list,
            "variants": variants,
        }
        rows.append(row)
    return rows


def carry_over_fields(deals: list, prev_payload: dict) -> None:
    previous = {}
    for item in (prev_payload or {}).get("deals", []):
        if isinstance(item, dict) and item.get("id"):
            previous[item["id"]] = item
    for deal in deals:
        old = previous.get(deal["id"])
        if old:
            deal["first_seen"] = old.get("first_seen") or old.get("found_at") or deal["found_at"]
            deal["prev_price"] = old.get("price")
        else:
            deal["first_seen"] = deal["found_at"]
            deal["prev_price"] = None


def merge_deal_buckets(cfg: dict, buckets: dict, today: date | None = None) -> list:
    """Spojí posledné snapshoty deals po letiskách (a kabínach) – rotácia behov zachová všetko."""
    out = []
    allowed = {str(o).upper() for o in cfg.get("deals", {}).get("origins", [])}
    seen: set = set()
    for key, bucket in (buckets or {}).items():
        if not isinstance(bucket, dict):
            continue
        origin = str(bucket.get("origin") or str(key).split("|")[0].split(":")[0]).upper()
        if allowed and origin not in allowed:
            continue
        for deal in bucket.get("deals") or []:
            if today is not None and not deal_is_valid(deal, today, cfg):
                continue
            did = deal.get("id")
            if did and did in seen:
                continue
            if did:
                seen.add(did)
            out.append(dict(deal))
    out.sort(key=lambda d: (-d.get("score", 0), d.get("price", 0)))
    return out


def build_payload(deals: list, watch: list, history: dict, state: dict,
                  cfg: dict, usage: dict) -> dict:
    discounts = [d["discount"] for d in deals if d.get("discount")]
    prices = [d["price"] for d in deals if d.get("price")]
    return {
        "updated_at": iso_now(),
        "currency": cfg.get("currency", "EUR"),
        "demo": False,
        "cabin": "business",
        "deals": deals,
        "watch": watch,
        "history": history,
        "settings": {
            "watchlist_days": cfg.get("watchlist_days", [0]),
            "origins": cfg.get("deals", {}).get("origins", []),
            "watchlist_origins": cfg.get("watchlist_origins", ["VIE", "BUD", "PRG", "KSC"]),
            "runs_per_day": cfg.get("deals", {}).get("runs_per_day", 3),
            "monthly_requests": cfg.get("budget", {}).get("monthly_requests", 220),
            "site_url": cfg.get("notifications", {}).get("site_url", ""),
            "prefer_airlines": cfg.get("deals", {}).get("prefer_airlines", []),
        },
        "stats": {
            "deals": len(deals),
            "watch": len(watch),
            "watch_hits": sum(1 for w in watch if w.get("hit")),
            "best_discount": max(discounts) if discounts else 0,
            "cheapest": min(prices) if prices else None,
            "origins": sorted({d["origin"] for d in deals}) if deals else [],
        },
        "usage": usage,
    }


def write_outputs(payload: dict) -> None:
    save_json(DATA_DIR / "deals.json", payload)
    save_json(DATA_DIR / "history.json", payload.get("history", {}))
    js = "window.LETENKY_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n"
    (WEB_DIR / "data.js").write_text(js, encoding="utf-8")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="BizzRadar – business deal radar")
    parser.add_argument("--mode", choices=["auto", "deals", "watch", "both", "probe", "probe_baggage"], default="auto")
    parser.add_argument("--no-email", action="store_true", help="neposlať email digest")
    parser.add_argument("--route", help="skontrolovať len jednu watchlist trasu (id)")
    parser.add_argument("--test-email", action="store_true",
                        help="poslať skúšobný digest (top 3 ponuky) a skončiť")
    args = parser.parse_args(argv)

    cfg = load_config()

    if args.test_email:
        import mailer
        payload = load_json(DATA_DIR / "deals.json", {})
        items = list(payload.get("deals") or [])[:3]
        if not items:
            items = [{
                "kind": "deal", "city": "Bangkok", "country": "Thailand", "origin": "VIE",
                "destination": "BKK", "price": 1290, "avg_price": 2150, "discount": 40,
                "airline": "Turkish Airlines", "stops": 1, "nights": 11,
                "out_date": "2027-03-10", "ret_date": "2027-03-21",
                "link": "https://www.google.com/travel/flights?q=Flights+from+VIE+to+BKK",
                "score": 78, "cabin": "business",
            }]
        result = mailer.send_digest(items, payload, cfg)
        print("test email:", json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 1

    today = date.today()
    state = load_json(DATA_DIR / "state.json", {})
    history = load_json(DATA_DIR / "history.json", {})
    prev_payload = load_json(DATA_DIR / "deals.json", {})
    usage = _usage(state, today)

    if prev_payload.get("demo") is True:
        # prvý live beh po ukážkových dátach – zahodíme demo históriu cien
        history = {}

    if args.mode == "probe":
        probe_deals(cfg, state, today)
        save_json(DATA_DIR / "state.json", state)
        return 0

    if args.mode == "probe_baggage":
        probe_booking_options(cfg, state, today)
        save_json(DATA_DIR / "state.json", state)
        return 0

    do_deals = args.mode in ("auto", "deals", "both") and cfg.get("deals", {}).get("enabled", True)
    do_watch = args.mode in ("watch", "both") or (
        # v auto režime len prvý beh dňa (06:30 UTC) v sledované dni
        args.mode == "auto"
        and watch_day_ok(today, cfg)
        and now_utc().hour < 12
    )
    if args.route:
        do_watch, do_deals = True, False

    if (do_deals or do_watch) and not os.environ.get("SERPAPI_API_KEY", "").strip():
        print("::warning::SERPAPI_API_KEY nie je nastavený – scrape preskočený. "
              "Pridaj ho ako GitHub secret (Settings → Secrets and variables → Actions).")
        return 0

    prev_deals = [dict(d) for d in (prev_payload.get("deals") or []) if isinstance(d, dict)]
    fresh_deals: list = []
    deals = [] if do_deals else prev_deals
    watch_hits = []
    if do_deals:
        origins_plan = []
        deal_cabin = None
        if cfg.get("deals", {}).get("daily_fresh", False):
            deal_cabin, origins_plan = plan_deal_run(cfg, state, today)
        else:
            origins_plan = plan_deal_origins(cfg, state, today)
            if origins_plan:
                deal_cabin = deal_cabin_for_run(cfg, today)
        all_origins = [str(o).upper() for o in cfg.get("deals", {}).get("origins", [])]
        if not origins_plan:
            print("deals: rozpočet na tento mesiac je vyčerpaný – preskakujem")
            deals = prev_deals
        elif len(origins_plan) < len(all_origins):
            print(f"deals: rozpočet je tesný → tento beh letiská: {','.join(origins_plan)}")
        try:
            if origins_plan:
                fresh_deals = fetch_deals(cfg, state, history, today, origins=origins_plan, cabin=deal_cabin)
                print(f"deals: {len(fresh_deals)} ponúk z {','.join(origins_plan)} [{deal_cabin}] "
                      f"(requesty celkovo: {usage.get('requests')})")
                # verdikt s Google price insights (hladina ceny) + vlastnou históriou
                for d in fresh_deals:
                    key = route_key(d["origin"], d["destination"], d.get("cabin", "business"))
                    d["verdict"] = verdict_for(d, history_median(history, key),
                                               d.get("typical_low"), d.get("price_level"))
                    d["error_fare"] = is_error_fare(d)
                # snapshot po letiskách a kabínach: rotácia behov tak nezmaze ostatné snapshoty
                buckets = state.setdefault("deals_by_origin", {})
                fetched_at = iso_now()
                for origin in origins_plan:
                    buckets.pop(origin, None)  # legacy kľúč bez kabíny (starý formát)
                    buckets[f"{origin}|{deal_cabin}"] = {
                        "origin": origin, "cabin": deal_cabin, "fetched_at": fetched_at,
                        "deals": [d for d in fresh_deals if d["origin"] == origin]}
                deals = merge_deal_buckets(cfg, buckets, today)
            else:
                deals = prev_deals
            prune_enrichment(state, deals)
        except BudgetExceeded as exc:
            print(f"! deals: {exc}", file=sys.stderr)
            deals = prev_deals
        except SerpApiError as exc:
            print(f"CHYBA deals: {exc}", file=sys.stderr)
            deals = prev_deals
            if "SERPAPI_API_KEY" in str(exc):
                return 1

    if do_watch:
        try:
            watch_hits = fetch_watchlist(
                cfg, state, history, today, only_route=args.route,
                price_only=bool(cfg.get("watch_price_only", False)) and args.mode == "auto" and not args.route,
            )
            state["watch_last_run_date"] = today.isoformat()
            print(f"watchlist: {len(watch_hits)} hitov (requesty celkovo: {usage.get('requests')})")
        except BudgetExceeded as exc:
            print(f"! watchlist: {exc}", file=sys.stderr)
        except SerpApiError as exc:
            print(f"CHYBA watchlist: {exc}", file=sys.stderr)

    # história z deals (najlepšia cena trasy za dnešok) – len z čerstvo stiahnutých
    for deal in fresh_deals:
        record_history(history, deal["origin"], deal["destination"], deal["cabin"],
                       deal["price"], deal["city"], today)
    # orež históriu na 180 bodov
    for entry in history.values():
        entry["points"] = (entry.get("points") or [])[-180:]

    # kandidáti na alert: nové deals + watchlist hity
    candidates = [dict(d) for d in fresh_deals] + watch_hits
    alerts = [c for c in candidates if should_alert(c, state)]
    alerts.sort(key=lambda x: (-x.get("score", 0), x["price"]))
    max_items = int(cfg.get("notifications", {}).get("max_items", 8))
    alerts_to_send = alerts[:max_items]

    # enrich (detaily/batožina) len v enrich slot dňoch – 1× za deň, rozložené cez mesiac
    if deals and enrich_slot_today(cfg, today) and state.get("enrich_last_date") != today.isoformat():
        try:
            enriched = enrich_deals(deals, cfg, state, today)
            state["enrich_last_date"] = today.isoformat()
            if enriched:
                print(f"enrich: {enriched} nových detailov (requesty celkovo: {usage.get('requests')})")
        except BudgetExceeded as exc:
            print(f"! enrich: {exc}", file=sys.stderr)

    # vyčisti staré letenky (odlet dnes/v minulosti) z bucketov aj z payloadu
    for bucket in (state.get("deals_by_origin") or {}).values():
        if isinstance(bucket, dict):
            bucket["deals"] = [d for d in (bucket.get("deals") or [])
                               if isinstance(d, dict) and deal_is_valid(d, today, cfg)]
    deals = [d for d in deals if deal_is_valid(d, today, cfg)]

    carry_over_fields(deals, prev_payload)
    for d in deals:
        d["error_fare"] = is_error_fare(d)
    payload = build_payload(deals, watch_rows(cfg, state, today), history, state, cfg, usage)
    # alerty neukladáme do payloadu (sú to len novinky tohto behu)

    state["last_run_at"] = iso_now()
    state["last_modes"] = {"deals": do_deals, "watch": do_watch}

    sent_ok = False
    if alerts_to_send and not args.no_email:
        try:
            import mailer  # lokálny modul
            result = mailer.send_digest(alerts_to_send, payload, cfg)
            sent_ok = bool(result.get("ok"))
            print(f"email: {result.get('reason') or result.get('id') or 'odoslané'}")
            # voliteľný Telegram push (ak sú nastavené TELEGRAM_BOT_TOKEN a TELEGRAM_CHAT_ID)
            try:
                tg = mailer.send_telegram(alerts_to_send, cfg)
                if tg.get("ok") or tg.get("reason") != "telegram_not_configured":
                    print(f"telegram: {tg.get('reason') or tg.get('ok')}")
            except Exception as exc:
                print(f"! telegram zlyhal: {exc}", file=sys.stderr)
        except Exception as exc:  # email nesmie zhodiť zvyšok behu
            print(f"! email zlyhal: {exc}", file=sys.stderr)
    elif args.no_email:
        sent_ok = True
    elif not alerts_to_send:
        print("email: žiadne nové ponuky – ticho")

    if sent_ok and alerts_to_send:
        # označíme všetky kandidáty (nielen top max_items) – zvyšok je na dashboarde,
        # nech ďalší beh neposiela druhý digest tých istých ponúk
        mark_alerted(alerts, state)
        state["last_digest_at"] = iso_now()
        payload["last_digest_at"] = state["last_digest_at"]
    elif state.get("last_digest_at"):
        payload["last_digest_at"] = state["last_digest_at"]

    save_json(DATA_DIR / "state.json", state)
    save_json(DATA_DIR / "history.json", history)
    write_outputs(payload)
    print(f"hotovo: {len(deals)} deals, {sum(1 for w in payload['watch'] if w['hit'])} watch hitov, "
          f"{len(alerts_to_send)} alertov k odoslaniu")
    return 0


if __name__ == "__main__":
    sys.exit(main())
