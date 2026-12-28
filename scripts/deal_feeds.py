#!/usr/bin/env python3
"""Deal-feed radar – RSS zdroje s akciami (TravelFree, Fly4free business).

Hľadá akcie s odletom z VIE/BUD/PRG/BTS (alebo SK/AT/HU/CZ) a upozorní emailom
na nové položky. Nemíňa žiadne SerpApi requesty; stav drží v data/state.json
(„feeds_seen“), takže každú akciu pošle len raz.

Použitie:
    python3 scripts/deal_feeds.py             # stiahne, uloží stav, pošle email
    python3 scripts/deal_feeds.py --dry-run   # len vypíše, čo by poslal
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "data" / "state.json"
MAX_SEEN = 400
MAX_ITEMS_EMAIL = 6

FEEDS = [
    {"name": "TravelFree", "url": "https://www.travelfree.info/feed/", "business_only": False},
    {"name": "Fly4free PL (business)", "url": "https://www.fly4free.pl/tag/business-class/feed/",
     "business_only": True},
]

HDR = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

DEP_RE = re.compile(
    r"\b(vie|bud|prg|bts|vieden|viedne|viedni|vienna|wien|wiednia|wiedniu|wieden|budapest|budapesti|"
    r"budapeszt|budapesztu|praha|prahy|prague|pragi|bratislava|bratislavy|slovensko|slovenska|slovakia|"
    r"rakusko|rakuska|austria|austrii|madarsko|madarska|hungary|cesko|ceska|czech)\b")
BIZ_RE = re.compile(
    r"(business|biznis|biznes|klasa biznes|obchodna trieda|obchodnej triede|business trieda|business triedy|"
    r"biznis trieda|business class)")


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _clean(text: str) -> str:
    s = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_rss(xml_text: str) -> list[dict]:
    """Jednoduchý parser RSS <item> (title, link, description, pubDate, category)."""
    items = []
    for block in re.findall(r"<item[^>]*>(.*?)</item>", xml_text, re.S):
        def tag(name: str) -> str:
            m = re.search(rf"<{name}[^>]*>(.*?)</{name}>", block, re.S)
            if not m:
                return ""
            return _clean(re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(1)))
        title = tag("title")
        link = tag("link")
        if not title or not link:
            continue
        cats = re.findall(r"<category[^>]*>(.*?)</category>", block, re.S)
        cats = [html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", c)).strip() for c in cats]
        items.append({"title": title, "link": link, "description": tag("description"),
                      "pubDate": tag("pubDate"), "categories": cats})
    return items


def match_item(feed: dict, item: dict) -> bool:
    """Relevantné = odlet z nášho okruhu (VIE/BUD/PRG/BTS/SK/AT/HU/CZ) a business akcia."""
    text = _norm(" ".join([item.get("title", ""), item.get("description", ""),
                           " ".join(item.get("categories") or [])]))
    if not DEP_RE.search(text):
        return False
    if BIZ_RE.search(text):
        return True
    return bool(feed.get("business_only"))


def item_id(item: dict) -> str:
    return hashlib.sha1((item.get("link") or item.get("title") or "").encode("utf-8")).hexdigest()[:16]


def fetch_feed(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers=HDR)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def build_email(matches: list[dict]) -> tuple[str, str, str]:
    subject = f"✈️ BizzRadar – deal feed: {len(matches)} nových akcií"
    rows = []
    for m in matches[:MAX_ITEMS_EMAIL]:
        title = html.escape(m["title"])
        link = html.escape(m["link"])
        src = html.escape(m.get("source", ""))
        rows.append(f'<li style="margin:0 0 10px;"><a href="{link}" style="color:#0f766e;font-weight:700;">{title}</a>'
                    f'<br><span style="color:#64748b;font-size:12px;">{src}</span></li>')
    html_body = (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:600px;">'
        '<h2 style="margin:0 0 4px;">✈ BizzRadar · deal feed</h2>'
        '<p style="color:#475569;margin:0 0 14px;">Nové akcie s odletom z VIE/BUD/PRG/BTS (business):</p>'
        f'<ul style="padding-left:18px;margin:0;">{"".join(rows)}</ul>'
        '<p style="color:#94a3b8;font-size:12px;margin-top:16px;">Zdroj: TravelFree / Fly4free (RSS). '
        'Ceny a dostupnosť over priamo v odkaze.</p></div>'
    )
    text_body = "BizzRadar – deal feed\n\n" + "\n".join(
        f"- {m['title']}\n  {m['link']} ({m.get('source', '')})" for m in matches[:MAX_ITEMS_EMAIL]
    )
    return subject, html_body, text_body


def send_email(matches: list[dict]) -> dict:
    import mailer  # lokálny modul v koreni repa
    to = os.environ.get("EMAIL_TO", "").strip()
    if not to:
        return {"ok": False, "reason": "email_not_configured: chýba EMAIL_TO"}
    sender = os.environ.get("EMAIL_FROM", "").strip() or "BizzRadar <onboarding@resend.dev>"
    subject, html_body, text_body = build_email(matches)
    key = os.environ.get("RESEND_API_KEY", "").strip()
    if key:
        try:
            return mailer._send_resend(subject, html_body, text_body, to, sender, key)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": f"resend_error: {exc}"}
    gmail_user = os.environ.get("GMAIL_USER", "").strip()
    gmail_pass = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if gmail_user and gmail_pass:
        try:
            return mailer._send_gmail(subject, html_body, text_body, to,
                                      os.environ.get("EMAIL_FROM", "").strip() or gmail_user,
                                      gmail_user, gmail_pass)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": f"gmail_error: {exc}"}
    return {"ok": False, "reason": "email_not_configured"}


def run(dry_run: bool = False) -> int:
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {}
    seen = [str(x) for x in (state.get("feeds_seen") or [])]
    seen_set = set(seen)
    matches = []
    for feed in FEEDS:
        try:
            items = parse_rss(fetch_feed(feed["url"]))
        except Exception as exc:  # noqa: BLE001 – feed nesmie zhodiť beh
            print(f"! feed {feed['name']}: {exc}", file=sys.stderr)
            continue
        for item in items:
            if item_id(item) in seen_set:
                continue
            if not match_item(feed, item):
                continue
            if any(m["link"] == item["link"] for m in matches):
                continue
            item["source"] = feed["name"]
            matches.append(item)
    if not matches:
        print("feeds: žiadne nové relevantné akcie")
        return 0
    print(f"feeds: {len(matches)} nových relevantných akcií")
    for m in matches[:MAX_ITEMS_EMAIL]:
        print(f"  - [{m['source']}] {m['title'][:100]} | {m['link']}")
    if dry_run:
        return 0
    result = send_email(matches)
    if result.get("ok"):
        print(f"feeds email: {result.get('id') or result.get('reason') or 'odoslané'}")
    elif str(result.get("reason", "")).startswith("email_not_configured"):
        print(f"feeds email: {result.get('reason')}")
    else:
        # email zlyhal → neoznačíme ako videné, skúsime nabudúce
        print(f"! feeds email: {result.get('reason')}", file=sys.stderr)
        return 1
    new_seen = (seen + [item_id(m) for m in matches])[-MAX_SEEN:]
    state["feeds_seen"] = new_seen
    state["feeds_checked_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="BizzRadar – RSS deal feed radar")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    return run(dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
