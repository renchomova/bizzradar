# Letenky – business deal radar ✈

Osobný nástroj na sledovanie **business triedy** (a neskôr aj economy) z letísk **VIE, BUD, PRG, KSC**.

- **Deals radar 3× denne** (07:30, 13:30, 19:30 SK): Google Flights Deals pre letiská VIE, BUD, PRG (KSC má len krátke lety do 5 h, takže v deals nemá zmysel), skóre (zľava vs. bežná cena, kvalita letu, vývoj ceny).
- **Typ lietadla + detail letu**: ku každej ponuke sa doplní itinerár – lietadlo na každom úseku, časy, prestupy, trvanie, CO₂. V modále „Detaily letu“ vidíš celú cestu v business triede.
- **Watchlist trás**: 2× týždeň (Po/Št ráno) skontroluje trasy a porovná cenu s prahom. Mesto sa dá pridať priamo z webu (formulár → GitHub issue → bot ho zapíše).
- **Web**: statická PWA na GitHub Pages – karty dealov, filtre, detaily letu, sparkline vývoja ceny, watchlist.
- **Email digest**: keď sa nájde nová ponuka nad prahom, príde jeden email (Resend alebo Gmail SMTP). Bez noviniek = žiadny email.

Web: <https://renchomova.github.io/letenky/>

## Ako to beží

```
GitHub Actions (cron 06:30, 12:30, 18:30 UTC)
  └─ scraper.py
       ├─ plánovač rozpočtu            → koľko letísk sa zmestí do mesačného limitu (inak rotácia)
       ├─ SerpApi google_flights_deals  → deals radar (VIE,BUD,PRG)
       ├─ enrich_deals (google_flights) → detail letu k novým dealom (typ lietadla, úseky) – cache v state
       ├─ SerpApi google_flights        → watchlist (Po/Št, len prvý beh dňa)
       ├─ skóre + história cien         → data/deals.json, data/history.json, data/state.json
       ├─ web/data.js                   → statický snapshot pre PWA
       └─ mailer.py                     → Resend / Gmail SMTP digest (len nové ponuky)
  └─ commit dát → deploy GitHub Pages (web/)

GitHub Actions (issue opened/edited, title začína "[watchlist]")
  └─ scripts/watchlist_from_issue.py  → overí mesto/IATA, pridá do config/watchlist.json,
                                         okomentuje a zatvorí issue (len owner repa)
```

## Náklady a limity (dôležité)

- **SerpApi Free = 250 vyhľadávaní / mesiac.** Čo sa zmestí na free (strop `monthly_requests: 230`):
  - deals radar 3 behy/deň × 1 letisko (rotácia VIE → BUD → PRG, každé letisko raz denne) ≈ 90 / mes,
  - watchlist 2× týždeň (Po/Št) × trasy ≈ 70–80 / mes,
  - detaily letov max `budget.enrich_monthly: 45` / mes.
- **Plná prevádzka** (každý beh všetky 3 letiská + detaily 2/beh) vyjde na **~450–500 vyhľadávaní / mes** → treba **SerpApi Starter $25 / 1 000**: v `config/settings.yml` nastav `budget.monthly_requests: 950` a `budget.enrich_monthly: 120`. Plánovač potom pustí všetky letiská každý beh.
- Alternatívy: FlightPowers ~$10 / 2 500 (RapidAPI), Apify scraper ~$0.003/search. Poznámka 2026: Amadeus Self-Service skončil (7/2026), Kiwi Tequila len na pozvanie, Skyscanner len komerčná zmluva – preto SerpApi.

## GitHub Secrets

V repozitári: **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Povinné | Popis |
|---|---|---|
| `SERPAPI_API_KEY` | áno | kľúč z <https://serpapi.com> (Dashboard → API Key) |
| `RESEND_API_KEY` | áno* | kľúč z <https://resend.com> (free 100 mailov/deň); odosiela na adresu z `config/settings.yml` |
| `EMAIL_TO` | nie | prepíše cieľový email (default `renchomova@gmail.com`) |
| `EMAIL_FROM` | nie | default `Letenky <onboarding@resend.dev>` – testovací sender doručí len na email účtu |
| `GMAIL_USER` + `GMAIL_APP_PASSWORD` | alternatíva* | Gmail SMTP (app password, vyžaduje 2FA) namiesto Resendu |

\* stačí jeden z párov `RESEND_API_KEY` alebo `GMAIL_*`. Bez email secrets sa web aj dáta aktualizujú ďalej, len emaily sa neposielajú.

## Pridanie mesta na watchlist (z webu)

1. Na stránke v sekcii **Watchlist trás** klikni **+ Pridať mesto**.
2. Vyber odlet (VIE/BUD/PRG/KSC), začni písať mesto alebo IATA kód (funguje aj po slovensky: „Bali“, „Tokio“, „Dubaj“, „Maledivy“), vyber letisko, cenu a počet nocí.
3. **Pridať na watchlist ↗** otvorí GitHub issue s vyplneným telom (`origin`, `destination`, `label`, `max_price`, `trip_nights`). Klikni **Submit new issue**.
4. Workflow `watchlist.yml` do minúty trasu zapíše do `config/watchlist.json`, okomentuje issue a zatvorí ho. Cena sa ukáže po najbližšom behu (watchlist kontroluje Po/Št ráno).

Ručne sa dá watchlist upraviť v `config/watchlist.json`. Issue spracuje workflow len od vlastníka repa (iné účty na verejnom repe nemôžu trasu pridať).

## Manuálne spustenie

```bash
cd ~/Projects/letenky
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export SERPAPI_API_KEY="..."         # lokálne
python scraper.py --no-email          # auto režim (deals 3×/deň, watchlist Po/Št ráno)
python scraper.py --mode deals        # len deals radar + detaily
python scraper.py --mode watch --route vie-bkk
python scraper.py --test-email        # skúšobný digest na overenie emailu
python -m unittest discover -s tests  # 37 testov

python -m http.server 8765 -d web    # lokálny náhľad → http://127.0.0.1:8765/
```

## Nastavenia

`config/settings.yml`:
- `deals.origins`, `cabins` (`business`; pridaj `economy`), `runs_per_day`, `enrich_per_run`, `trip_length`, `max_stops`, `min_discount`, `max_price`, `min_score`, `keep_per_origin`.
- `watchlist_days` – dni, kedy watchlist beží (len prvý beh dňa). `watchlist_origins` – letiská v formulári na pridanie trasy.
- `budget.monthly_requests` – strop requestov (free 230, Starter 950), `budget.enrich_monthly` – strop na detaily letov.
- `notifications.email`, `site_url`, `max_items`.

`config/watchlist.json` – trasy s `id`, `label`, `origin`, `destination`, `cabin`, `max_price`, `trip_nights`, `months_ahead`, `weekday` (0=Po…2=St). Vzorkuje sa 2. zvolený deň v mesiaci (round trip, stred dĺžky pobytu).

### Skóre 0–100

`0,55 × zľava (max 70 %) + 0,20 × kvalita letu (priamy let + krátke trvanie) + 0,25 × cena vs. medián vlastnej histórie`

Deal ide do prehľadu ak má `skóre ≥ 55`, `zľava ≥ 25 %`, `cena ≤ 4 000 €`, `max 1 prestup` a `let ≥ 5 h`. Watchlist hit = cena ≤ `max_price` trasy.

### Dedupe emailov

- Fingerprint = `typ:odkiaľ>kam|odlet|cabina|cena zaokrúhlená na 50 €` – rovnaká ponuka sa nepošle dvakrát (120 dní).
- 7-dňový cooldown na trasu; výnimkou je pokles ceny aspoň o 15 %.
- Stav je v `data/state.json` (`alerted`, `watch`, `usage`, `enrichment`, `deal_cursor`).

## Štruktúra

```
config/settings.yml        nastavenia radaru
config/watchlist.json      sledované trasy (edituje aj issue workflow)
scraper.py                 plánovač, deals radar, enrich detailov, watchlist, skóre, história, výstupy
mailer.py                  email digest (Resend / Gmail SMTP)
data/deals.json            aktuálny snapshot (deals s detailmi + watch + história + štatistiky)
data/history.json          história cien trás
data/state.json            usage, alerted fingerprints, watch stav, enrichment cache
web/                       statická PWA (index.html, style.css, app.js, data.js, ikony, sw.js,
                           airports.json, airport_aliases.json – autocomplete letísk)
scripts/                   watchlist_from_issue.py, build_airports.py, demo_data.py,
                           make_icons.py, screenshot.py (vývojové)
tests/                     37 unit testov (unittest, bez siete)
.github/workflows/refresh.yml    cron scrape → commit → deploy Pages
.github/workflows/watchlist.yml  issue "[watchlist]" → zápis trasy → komentár + close
publish.sh                 prvé vytvorenie GitHub repa + zapnutie Pages
```

## Obmedzenia

- Ceny sú live snapshoty z Google Flights v čase behu – nie sú rezervácia ani garancia dostupnosti.
- Typ lietadla je z itinerára Google Flights; pri zmene letového poriadku sa môže zmeniť. Detail sa dopĺňa k novým dealom (max `enrich_per_run` na beh) a je v cache.
- Business trieda má rôzne podmienky (batožina, zmeny, refundácia) – over pred kúpou.
- Priamy Google Flights scraping je v EÚ blokovaný consent/captcha stránkou, preto SerpApi.
- Watchlist prahy sú prvý odhad – po 2–4 týždňoch dát sa dajú doladiť podľa histórie.
