#!/usr/bin/env python3
"""Pošle krátky email, keď GitHub Actions beh BizzRadar zlyhá (ak je nastavený RESEND_API_KEY).

Používa sa v workflow kroku `if: failure()` – nikdy nezhodí job (vždy exit 0).
"""
import json
import os
import sys
import urllib.request


def main() -> int:
    key = os.environ.get("RESEND_API_KEY", "").strip()
    if not key:
        print("RESEND_API_KEY nie je nastavený – upozornenie preskakujem")
        return 0
    to = (os.environ.get("EMAIL_TO", "").strip() or "renchomova@gmail.com")
    sender = os.environ.get("EMAIL_FROM", "").strip() or "BizzRadar <onboarding@resend.dev>"
    run_url = os.environ.get("GITHUB_RUN_URL", "").strip()
    payload = {
        "from": sender,
        "to": [to],
        "subject": "⚠️ BizzRadar – beh zlyhal",
        "text": ("Niektorý krok BizzRadar behu zlyhal.\n\n"
                 f"Detail behu: {run_url or '(bez URL)'}\n"),
    }
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print("failure email:", resp.status)
    except Exception as exc:  # noqa: BLE001 – upozornenie nesmie zhodiť workflow
        print("failure email zlyhal:", exc, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
