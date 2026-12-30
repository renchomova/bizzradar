"""Odosielanie email digestu pre BizzRadar.

Podporuje Resend (RESEND_API_KEY) alebo Gmail SMTP (GMAIL_USER + GMAIL_APP_PASSWORD).
Bez kľúčov vráti {"ok": False, "reason": "email_not_configured"} a beh pokračuje.
"""
from __future__ import annotations

import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

import requests

RESEND_URL = "https://api.resend.com/emails"


def _fmt_price(value: Any, currency: str = "EUR") -> str:
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        return "—"
    return f"{n:,}".replace(",", "\u202f") + f" {currency}"


def _fmt_date(value: Any) -> str:
    if not value:
        return ""
    parts = str(value)[:10].split("-")
    if len(parts) != 3:
        return str(value)
    return f"{int(parts[2])}. {int(parts[1])}. {parts[0]}"


def _row(item: dict, currency: str) -> str:
    stops = int(item.get("stops") or 0)
    stops_txt = "priamy let" if stops == 0 else ("1 prestup" if stops == 1 else f"{stops} prestupy")
    nights = item.get("nights")
    nights_txt = f"{nights} nocí" if nights else ""
    meta_parts = [item.get("airline") or "", item.get("aircraft_summary") or "", stops_txt, nights_txt]
    mix = item.get("cabin_mix") or (item.get("detail") or {}).get("cabin_mix") or {}
    mix_type = mix.get("type") if isinstance(mix, dict) else ""
    mix_txt = {"eco_feeder_business": "Economy prípoj + Business",
               "premium_mix": "Mix s Premium Economy",
               "first_mix": "First + Business",
               "long_eco_mix": "Hlavný let Economy",
               "mixed_other": "Mixed cabin"}.get(mix_type or "")
    if mix_txt:
        meta_parts.append(("✨ " if mix_type == "first_mix" else "⚠ ") + mix_txt)
    if item.get("cabin") == "first" and not mix_txt:
        meta_parts.append("👑 First trieda")
    if item.get("picked_preferred") and item.get("cheapest_airline"):
        meta_parts.append("najlacnejšie celkovo: " + str(item.get("cheapest_airline")) + " "
                          + _fmt_price(item.get("cheapest_price"), currency))
    meta = " · ".join(x for x in meta_parts if x)
    dates = f"{_fmt_date(item.get('out_date'))} – {_fmt_date(item.get('ret_date'))}"
    avg = item.get("avg_price")
    avg_html = (
        f'<span style="color:#7b8aa5;text-decoration:line-through;font-size:13px;">{_fmt_price(avg, currency)}</span>'
        if avg else ""
    )
    disc = int(item.get("discount") or 0)
    badge = (
        f'<span style="display:inline-block;background:#0f3d33;color:#5eead4;border-radius:999px;'
        f'padding:2px 9px;font-size:12px;font-weight:700;">−{disc}&nbsp;%</span>'
        if disc >= 10 else ""
    )
    score = int(item.get("score") or 0)
    verdict = item.get("verdict") or {}
    vmap = {"buy": ("#0f6b4f", "#d1fae5", "kúpiť teraz"),
            "wait": ("#8a5a00", "#fef3c7", "počkať"),
            "watch": ("#334155", "#e2e8f0", "sledovať")}
    vcolors = vmap.get(verdict.get("code") or "", None)
    verdict_badge = ""
    if vcolors:
        verdict_badge = (f'<span style="display:inline-block;background:{vcolors[1]};color:{vcolors[0]};'
                         f'border-radius:999px;padding:2px 9px;font-size:12px;font-weight:800;">'
                         f'{html.escape(verdict.get("label") or vcolors[2])}</span>')
    kind = "watchlist" if item.get("kind") == "watch" else "deal"
    kind_label = "Sledovaná trasa" if kind == "watch" else "Deal radar"
    link = html.escape(item.get("link") or "#", quote=True)
    return f"""
    <tr><td style="padding:12px 0;border-bottom:1px solid #e6eaf2;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td style="vertical-align:top;">
            <div style="font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#6b7a94;font-weight:700;">{kind_label} · skóre {score} {verdict_badge}</div>
            <div style="font-size:18px;font-weight:800;color:#101828;margin-top:2px;">{html.escape(item.get('city') or item.get('destination') or '')}
              <span style="font-weight:500;color:#5b6b85;font-size:13px;">{html.escape(item.get('country') or '')}</span></div>
            <div style="font-size:13px;color:#5b6b85;margin-top:3px;">{html.escape(meta)}</div>
            <div style="font-size:13px;color:#5b6b85;">{html.escape(dates)} · {html.escape(str(item.get('origin') or ''))} → {html.escape(str(item.get('destination') or ''))}</div>
          </td>
          <td style="vertical-align:top;text-align:right;white-space:nowrap;padding-left:12px;">
            <div style="font-size:22px;font-weight:800;color:#0b6b57;">{_fmt_price(item.get('price'), currency)}</div>
            <div style="margin-top:2px;">{avg_html} {badge}</div>
            <div style="margin-top:8px;"><a href="{link}" style="display:inline-block;background:#0f766e;color:#ffffff;text-decoration:none;font-weight:700;font-size:13px;padding:8px 12px;border-radius:8px;">Otvoriť &rarr;</a></div>
          </td>
        </tr>
      </table>
    </td></tr>"""


def build_digest(items: list, payload: dict, cfg: dict) -> tuple:
    currency = cfg.get("currency", "EUR")
    site_url = (cfg.get("notifications") or {}).get("site_url") or "https://renchomova.github.io/bizzradar/"
    n = len(items)
    cheapest = min((int(i.get("price") or 0) for i in items), default=0)
    noun = "nová ponuka" if n == 1 else ("nové ponuky" if 2 <= n <= 4 else "nových ponúk")
    subject = f"✈️ BizzRadar: {n} {noun} – od {_fmt_price(cheapest, currency)}"

    rows = "".join(_row(i, currency) for i in items)
    updated = _fmt_date(payload.get("updated_at"))
    body = f"""
<!doctype html>
<html lang="sk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#eef2f8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef2f8;padding:24px 12px;">
    <tr><td align="center">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;background:#ffffff;border-radius:16px;overflow:hidden;">
        <tr><td style="background:#0a1020;padding:22px 26px;">
          <div style="color:#5eead4;font-size:13px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;">✈ BizzRadar · business trieda na radare</div>
          <div style="color:#ffffff;font-size:22px;font-weight:800;margin-top:4px;">Business deals, ktoré stoja za to</div>
          <div style="color:#93a4c3;font-size:13px;margin-top:4px;">{n} {noun} · stav k {updated}</div>
        </td></tr>
        <tr><td style="padding:8px 26px 4px 26px;">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>
        </td></tr>
        <tr><td style="padding:16px 26px 24px 26px;">
          <a href="{html.escape(site_url, quote=True)}" style="display:inline-block;background:#0a1020;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;padding:11px 16px;border-radius:10px;">Zobraziť celý dashboard &rarr;</a>
          <div style="color:#8492ab;font-size:12px;line-height:1.5;margin-top:14px;">
            Ceny sú orientačné snapshoty z Google Flights, nie rezervácia. Pred kúpou skontroluj podmienky business triedy
            (batožina, zmeny, prestupy). Email chodí len vtedy, keď sa nájde niečo nové nad prahom.
          </div>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""

    lines = [f"✈ BizzRadar – {n} {noun} (od {_fmt_price(cheapest, currency)})", ""]
    for i in items:
        lines.append(
            f"{i.get('city') or i.get('destination')} ({i.get('country') or ''}) – "
            f"{_fmt_price(i.get('price'), currency)}"
            + (f" (bežne {_fmt_price(i.get('avg_price'), currency)}, −{i.get('discount')} %)" if i.get("avg_price") else "")
        )
        lines.append(
            f"  {i.get('origin')} → {i.get('destination')}, {_fmt_date(i.get('out_date'))} – {_fmt_date(i.get('ret_date'))}, "
            f"{i.get('airline') or ''}, "
            + (f"{i.get('aircraft_summary')}, " if i.get("aircraft_summary") else "")
            + f"{'priamy let' if int(i.get('stops') or 0) == 0 else str(i.get('stops')) + ' prestup(y)'}"
        )
        lines.append(f"  {i.get('link')}")
        lines.append("")
    lines.append(f"Dashboard: {site_url}")
    return subject, body, "\n".join(lines)


def _send_resend(subject: str, html_body: str, text_body: str, to: str, sender: str,
                 api_key: str) -> dict:
    resp = requests.post(
        RESEND_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"from": sender, "to": [to], "subject": subject, "html": html_body, "text": text_body},
        timeout=30,
    )
    if resp.status_code >= 300:
        return {"ok": False, "reason": f"resend_http_{resp.status_code}: {resp.text[:200]}"}
    data = resp.json() if resp.content else {}
    return {"ok": True, "id": data.get("id", ""), "reason": "resend"}


def _send_gmail(subject: str, html_body: str, text_body: str, to: str, sender: str,
                user: str, password: str) -> dict:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender or user
    msg["To"] = to
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
        smtp.login(user, password)
        smtp.sendmail(user, [to], msg.as_string())
    return {"ok": True, "reason": "gmail_smtp"}


def send_telegram(items: list, cfg: dict) -> dict:
    """Voliteľný push: pošle krátky súhrn nových ponúk cez Telegram bota."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return {"ok": False, "reason": "telegram_not_configured"}
    currency = cfg.get("currency", "EUR")
    site_url = (cfg.get("notifications") or {}).get("site_url") or ""
    lines = ["✈️ BizzRadar – nové ponuky:"]
    for item in items[:6]:
        verdict = (item.get("verdict") or {}).get("label") or ""
        lines.append(
            f"• {item.get('origin')} → {item.get('destination')} · {_fmt_price(item.get('price'), currency)}"
            + (f" (−{item.get('discount')} %)" if item.get("discount") else "")
            + (f" · {verdict}" if verdict else "")
            + f"\n  {item.get('city') or ''}"
        )
    if site_url:
        lines.append(site_url)
    text = "\n".join(lines)[:4000]
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            timeout=20,
        )
        if resp.status_code >= 300:
            return {"ok": False, "reason": f"telegram_http_{resp.status_code}: {resp.text[:160]}"}
        return {"ok": True, "reason": "telegram"}
    except Exception as exc:
        return {"ok": False, "reason": f"telegram_error: {exc}"}


def send_digest(items: list, payload: dict, cfg: dict) -> dict:
    notifications = cfg.get("notifications") or {}
    to = os.environ.get("EMAIL_TO", "").strip() or notifications.get("email", "")
    if not to:
        return {"ok": False, "reason": "email_not_configured: chýba EMAIL_TO"}
    sender = os.environ.get("EMAIL_FROM", "").strip() or "BizzRadar <onboarding@resend.dev>"
    subject, html_body, text_body = build_digest(items, payload, cfg)

    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    if resend_key:
        try:
            return _send_resend(subject, html_body, text_body, to, sender, resend_key)
        except Exception as exc:
            return {"ok": False, "reason": f"resend_error: {exc}"}

    gmail_user = os.environ.get("GMAIL_USER", "").strip()
    gmail_pass = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if gmail_user and gmail_pass:
        try:
            return _send_gmail(subject, html_body, text_body, to,
                               os.environ.get("EMAIL_FROM", "").strip() or gmail_user,
                               gmail_user, gmail_pass)
        except Exception as exc:
            return {"ok": False, "reason": f"gmail_error: {exc}"}

    return {"ok": False, "reason": "email_not_configured"}
