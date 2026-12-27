# Letenky – business deal radar ✈

Osobný nástroj na sledovanie **business triedy** (a neskôr aj economy) z letísk **VIE, BUD, PRG, KSC**.

- **Deals radar**: 1× denne stiahne Google Flights Deals pre každé zo 4 letísk (VIE, BUD, PRG, KSC) a vyberie najlepšie ponuky podľa skóre (zľava vs. bežná cena, kvalita letu, vývoj ceny).
- **Watchlist trás**: 2× týždeň (Po/Št) skontroluje konkrétne trasy (Bangkok, Tokio, New York, Bali) a porovná cenu s prahom.
- **Web**: statická PWA na GitHub Pages – karty dealov, filtre, sparkline vývoja ceny, watchlist.
- **Email digest**: keď sa nájde nová ponuka nad prahom, príde jeden email (Resend alebo Gmail SMTP). Bez noviniek = žiadny email.

Web: <https://renchomova.github.io/letenky/>

## Ako to beží

```
GitHub Actions (cron 06:30 UTC denne)
  └─ scraper.py
       ├─ SerpApi google_flights_deals  → deals radar (VIE,BUD,PRG,KSC – 4 requesty)
       ├─ SerpApi google_flights        → watchlist (Po/Št)
       ├─ skóre + história cien         → data/deals.json, data/history.json, data/state.json
       ├─ web/data.js                   → statický snapshot pre PWA
       └─ mailer.py                     → Resend / Gmail SMTP digest (len nové ponuky)
  └─ commit dát → deploy GitHub Pages (web/)
```

## Náklady a limity

- **SerpApi Free**: 250 vyhľadávaní / mesiac. Pri tomto nastavení to vyjde ~190 / mesiac:
  - deals radar 4 requesty/deň (každé letisko zvlášť) ≈ 120 / mesiac,
  - watchlist 2 requesty/trasa × 4 trasy × ~9 behov/mesiac ≈ 70 / mesiac (počíta sa v `data/state.json` → `usage`),
  - strop je `budget.monthly_requests: 230` – pri priblížení sa limitu scraper watchlist preskočí.
- Ak by si chcela economy a viac letísk/trás, ďalší stupeň je SerpApi $25 / 1 000 vyhľadávaní (alebo FlightPowers ~$10 / 2 500).
- Poznámka 2026: Amadeus Self-Service skončil (7/2026), Kiwi Tequila je len na pozvanie, Skyscanner len komerčná zmluva – preto SerpApi.

## GitHub Secrets (povinné)

V repozitári: **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Povinné | Popis |
|---|---|---|
| `SERPAPI_API_KEY` | áno | kľúč z <https://serpapi.com> (free registrácia → Dashboard → API Key) |
| `RESEND_API_KEY` | áno* | kľúč z <https://resend.com> (free 100 mailov/deň); odosiela na adresu z `config/settings.yml` |
| `EMAIL_TO` | nie | prepíše cieľový email (default `renchomova@gmail.com`) |
| `EMAIL_FROM` | nie | default `Letenky <onboarding@resend.dev>` – Resend testovací sender doručí len na email účtu |
| `GMAIL_USER` + `GMAIL_APP_PASSWORD` | alternatíva* | Gmail SMTP (app password, vyžaduje 2FA) namiesto Resendu |

\* stačí jeden z párov `RESEND_API_KEY` alebo `GMAIL_*`. Bez email secrets sa web aj dáta aktualizujú ďalej, len emaily sa neposielajú.

## Manuálne spustenie

```bash
cd ~/Projects/letenky
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export SERPAPI_API_KEY="..."         # lokálne
python scraper.py --no-email          # auto režim (deals + watch podľa dňa)
python scraper.py --mode deals        # len deals radar
python scraper.py --mode watch --route vie-bkk
python scraper.py --test-email        # skúšobný digest na overenie emailu
python -m unittest discover -s tests  # 24 testov

python -m http.server 8765 -d web    # lokálny náhľad → http://127.0.0.1:8765/
```

## Nastavenia (`config/settings.yml`)

- `deals.origins`, `cabins` (`business`; pridaj `economy`), `trip_length`, `max_stops`, `min_discount`, `max_price`, `min_score`, `keep_per_origin`.
- `watchlist` – trasy s `max_price`, `trip_nights`, `months_ahead`, `weekday` (0=Po…2=St). Vzorkuje sa 2. zvolený deň v mesiaci (round trip, stred dĺžky pobytu).
- `watchlist_days` – dni, kedy sa watchlist kontroluje.
- `budget.monthly_requests` – strop requestov (default 230).
- `notifications.email`, `notifications.site_url`, `max_items`.

### Skóre 0–100

`0,55 × zľava (max 70 %) + 0,20 × kvalita letu (priamy let + krátke trvanie) + 0,25 × cena vs. medián vlastnej histórie`

Deal ide do prehľadu ak má `skóre ≥ 55`, `zľava ≥ 25 %`, `cena ≤ 4 000 €`, `max 1 prestup` a `let ≥ 5 h`. Watchlist hit = cena ≤ `max_price` trasy.

### Dedupe emailov

- Fingerprint = `typ:odkiaľ>kam|odlet|cabina|cena zaokrúhlená na 50 €` – rovnaká ponuka sa nepošle dvakrát (120 dní).
- 7-dňový cooldown na trasu; výnimkou je pokles ceny aspoň o 15 %.
- Stav je v `data/state.json` (`alerted`, `watch`, `usage`).

## Štruktúra

```
config/settings.yml        nastavenia + watchlist
scraper.py                 deals radar, watchlist, skóre, história, výstupy
mailer.py                  email digest (Resend / Gmail SMTP)
data/deals.json            aktuálny snapshot (deals + watch + história + štatistiky)
data/history.json          história cien trás
data/state.json            usage, alerted fingerprints, watch stav
web/                       statická PWA (index.html, style.css, app.js, data.js, ikony, sw.js)
scripts/                   demo_data.py, make_icons.py, screenshot.py, probe.py (vývojové)
tests/                     24 unit testov (unittest, bez siete)
.github/workflows/refresh.yml  cron scrape → commit → deploy Pages
publish.sh                 prvé vytvorenie GitHub repa + zapnutie Pages
```

## Obmedzenia

- Ceny sú live snapshoty z Google Flights v čase behu – nie sú rezervácia ani garancia dostupnosti.
- Business trieda má rôzne podmienky (batožina, zmeny, refundácia) – over pred kúpou.
- Priamy Google Flights scraping je v EÚ blokovaný consent/captcha stránkou, preto SerpApi.
- Watchlist prahy sú prvý odhad – po 2–4 týždňoch dát sa dajú doladiť podľa histórie.
