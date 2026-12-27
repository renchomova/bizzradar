#!/usr/bin/env python3
"""Spracuje GitHub issue s titulkom '[watchlist] ...' a pridá trasu do config/watchlist.json.

Komentár pre issue sa vypíše na stdout (workflow ho pošle cez `gh issue comment`).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import scraper  # noqa: E402

WATCHLIST_PATH = ROOT / "config" / "watchlist.json"
AIRPORTS_PATH = ROOT / "web" / "airports.json"
ALIASES_PATH = ROOT / "web" / "airport_aliases.json"


def load_airports() -> list:
    try:
        return json.loads(AIRPORTS_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def load_aliases() -> dict:
    try:
        return json.loads(ALIASES_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def parse_body(body: str) -> dict:
    """Prečíta riadky 'kľúč: hodnota' z tela issue (ignoruje markdown a neznáme kľúče)."""
    out: dict = {}
    for line in (body or "").splitlines():
        line = line.strip()
        line = re.sub(r"^[\s\-*•]+", "", line).strip().strip("*").strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip().strip("*").strip()
        if key in ("origin", "destination", "label", "max_price", "trip_nights",
                   "months_ahead", "weekday", "action", "remove", "id") and value:
            out[key] = value
    return out


def _haystack(a: dict) -> str:
    return " ".join([a.get("city", ""), a.get("name", ""), a.get("country", ""),
                     a.get("iata", "")]).lower()


def lookup_airport(query: str, airports: list, aliases: dict | None = None) -> tuple:
    """Vráti (najlepší match alebo None, zoznam kandidátov).

    Poradie: slovenský alias (bali → DPS), presný IATA kód, potom hľadanie slov v meste/názve/krajine.
    """
    q = (query or "").strip()
    if not q:
        return None, []
    aliases = aliases or {}
    key = q.lower()
    if key in aliases:
        code = aliases[key].upper()
        for a in airports:
            if a["iata"] == code:
                hit = dict(a)
                hit["_label"] = q[:1].upper() + q[1:]
                return hit, [hit]
    code = q.upper()
    if re.fullmatch(r"[A-Z]{3}", code):
        for a in airports:
            if a["iata"] == code:
                return a, [a]
        return None, []
    tokens = [t for t in re.split(r"[\s,]+", q.lower()) if t]
    for t in tokens:
        if t in aliases:
            for a in airports:
                if a["iata"] == aliases[t].upper():
                    hit = dict(a)
                    hit["_label"] = t[:1].upper() + t[1:]
                    return hit, [hit]
    hits = [a for a in airports if all(t in _haystack(a) for t in tokens)]
    if not hits:
        # skús podľa začiatočných písmen mesta
        hits = [a for a in airports if any(t in (a.get("city") or "").lower() for t in tokens)]
    # zoraď: mesto začína hľadaným výrazom → skôr
    def rank(a: dict) -> tuple:
        city = (a.get("city") or "").lower()
        return (0 if city.startswith(q.lower()) else 1, len(city), a["iata"])
    hits.sort(key=rank)
    return (hits[0] if len(hits) == 1 else None), hits


def slugify_id(origin: str, destination: str, existing: list) -> str:
    base = f"{origin.lower()}-{destination.lower()}"
    candidate = base
    n = 2
    used = {str(r.get("id")) for r in existing}
    while candidate in used:
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def add_route(parsed: dict, cfg: dict, routes: list, airports: list,
              aliases: dict | None = None) -> tuple:
    """Vráti (nová_trasa | None, text_komentára)."""
    origin_raw = (parsed.get("origin") or "").upper().strip()
    allowed = [str(o).upper() for o in cfg.get("deals", {}).get("origins", [])]
    pool = [str(o).upper() for o in cfg.get("watchlist_origins", [])] or allowed
    if origin_raw in ("", "ANY", "*", "ALL", "AKOKOLVEK", "AKÝKOĽVEK"):
        origin = "ANY"
    elif origin_raw in pool or origin_raw in allowed:
        origin = origin_raw
    else:
        return None, (f"❌ Neznáme letisko odletu **{origin_raw}**. Povolené sú: {', '.join(pool)} "
                      f"alebo `ANY` (odkiaľkoľvek).")
    dest_query = parsed.get("destination") or ""
    if not dest_query:
        return None, "❌ Chýba `destination` (mesto alebo IATA kód letiska)."
    airport, candidates = lookup_airport(dest_query, airports, aliases)
    if airport is None:
        if candidates:
            lines = [f"- **{a['iata']}** – {a.get('city') or a.get('name')}, {a.get('country')}"]
            return None, ("❓ Našiel som viac možností pre **" + dest_query + "**. Napíš prosím "
                          "destination ako trojpísmenový kód letiska:\n" + "\n".join(lines[:8]))
        return None, f"❌ Letisko pre **{dest_query}** som nenašiel. Skús trojpísmenový IATA kód (napr. DPS)."
    destination = airport["iata"]
    for existing in routes:
        if (str(existing.get("origin", "")).upper() == origin
                and str(existing.get("destination", "")).upper() == destination):
            return None, (f"ℹ️ Trasa **{origin} → {destination}** už je na watchliste "
                          f"(cieľ ≤ {int(existing.get('max_price', 0))} €).")
    try:
        max_price = int(round(float(parsed.get("max_price") or 1500)))
    except ValueError:
        max_price = 1500
    nights = [10, 14]
    if parsed.get("trip_nights"):
        parts = [int(x) for x in re.findall(r"\d+", parsed["trip_nights"])[:2]]
        if len(parts) == 2 and parts[0] <= parts[1]:
            nights = parts
        elif len(parts) == 1:
            nights = [parts[0], parts[0]]
    months = [2, 4]
    if parsed.get("months_ahead"):
        parts = [int(x) for x in re.findall(r"\d+", parsed["months_ahead"])[:2]]
        if parts:
            months = parts
    weekday = 2
    if parsed.get("weekday") and re.findall(r"\d+", parsed["weekday"]):
        weekday = max(0, min(6, int(re.findall(r"\d+", parsed["weekday"])[0])))
    label = parsed.get("label") or airport.get("_label") or (
        (airport.get("city") or airport.get("name") or destination).split(",")[0])
    route = {
        "id": slugify_id("any" if origin == "ANY" else origin, destination, routes),
        "label": label,
        "origin": origin,
        "destination": destination,
        "cabin": "business",
        "max_price": max_price,
        "trip_nights": nights,
        "months_ahead": months,
        "weekday": weekday,
    }
    origin_txt = f"odkiaľkoľvek ({'/'.join(pool)})" if origin == "ANY" else origin
    return route, (f"✅ Pridané na watchlist: **{origin_txt} → {destination}** "
                   f"({label}, {airport.get('country')}) s cieľom **≤ {max_price} €**, "
                   f"pobyt {nights[0]}–{nights[1]} nocí. Cena sa ukáže po najbližšej kontrole "
                   f"(watchlist beží v pondelok ráno).")


def remove_route(parsed: dict, routes: list, airports: list,
                 aliases: dict | None = None) -> tuple:
    """Odstráni trasu z watchlistu. Vráti (odstránená_trasa | None, komentár).

    Poradie: podľa `id` (presné), potom podľa odlet+destinácia, a pri `remove: ANY`
    (alebo bez odletu) podľa samotnej destinácie – nech sa dá zmazať mesto aj bez letiska.
    """
    rid = str(parsed.get("id") or "").strip()
    if rid:
        for i, route in enumerate(routes):
            if str(route.get("id")) == rid:
                removed = routes.pop(i)
                return removed, (f"🗑️ Odstránené z watchlistu: **{removed.get('origin', 'ANY')} → "
                                 f"{removed.get('destination', '')}** ({removed.get('label', '')}).")
    origin = (parsed.get("remove") or parsed.get("origin") or "").upper().strip()
    dest_query = parsed.get("destination") or ""
    if not dest_query:
        return None, "❌ Chýba `destination` (kam)."
    airport, _ = lookup_airport(dest_query, airports, aliases)
    destination = airport["iata"] if airport else (dest_query.upper() if re.fullmatch(r"[A-Za-z]{3}", dest_query) else "")
    if not destination:
        return None, f"❌ Letisko pre **{dest_query}** som nenašiel – použi trojpísmenový IATA kód."
    want_any = origin in ("", "ANY", "*", "ALL", "AKOKOLVEK", "AKÝKOĽVEK")
    for i, route in enumerate(routes):
        same_dest = str(route.get("destination", "")).upper() == destination
        same_origin = str(route.get("origin", "")).upper() == origin
        if same_dest and (want_any or same_origin):
            removed = routes.pop(i)
            return removed, (f"🗑️ Odstránené z watchlistu: **{removed.get('origin', 'ANY')} → "
                             f"{removed.get('destination', '')}** ({removed.get('label', '')}).")
    return None, (f"ℹ️ Trasu **{origin or 'ANY'} → {destination}** som na watchliste nenašiel "
                  f"– možno už bola odstránená.")


def main() -> int:
    title = os.environ.get("ISSUE_TITLE", "")
    body = os.environ.get("ISSUE_BODY", "")
    parsed = parse_body(body)
    cfg = scraper.load_config()
    routes = scraper.load_json(WATCHLIST_PATH, [])
    airports = load_airports()
    aliases = load_aliases()

    remove_mode = title.startswith("[watchlist-remove") or parsed.get("action") == "remove"
    if remove_mode:
        removed, comment = remove_route(parsed, routes, airports, aliases)
        new_route = None
    else:
        new_route, comment = add_route(parsed, cfg, routes, airports, aliases)
        removed = None
        if new_route:
            routes.append(new_route)

    if new_route or removed:
        scraper.save_json(WATCHLIST_PATH, routes)
        print(comment)
        payload = removed if remove_mode else new_route
        print(f"[watchlist] {'odstránené' if remove_mode else 'pridané'}: "
              f"{json.dumps(payload, ensure_ascii=False)}", file=sys.stderr)
    else:
        print(comment)
        print(f"[watchlist] nevykonané: {comment}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
