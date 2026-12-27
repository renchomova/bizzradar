# Letenky – business deal radar ✈

Osobný nástroj na sledovanie **business triedy** z letísk **VIE, BUD, PRG** (watchlist aj z KSC).

- **Deals radar 3× denne** (07:30, 13:30, 19:30 SK): Google Flights Deals pre VIE, BUD, PRG. Pri tesnom rozpočte sa letiská striedajú v slotoch (ráno VIE, na obed BUD, večer PRG), pri väčšom rozpočte bežia všetky každý beh. Snapshoty sa držia po letiskách, takže rotácia nezmaze ponuky ostatných letísk.
- **Verdikt „kúpiť teraz / sledovať / počkať“** – podľa zľavy vs. bežná cena (Google), spodnej hranice bežného rozpätia a vlastného mediánu trasy. Je na karte, v modále aj v emaili.
- **Typ lietadla + detail letu**: itinerár – lietadlo na každom úseku, časy, prestupy, trvanie, CO₂. V modále „Detaily letu“ je celá cesta v business triede (vrátane upozornenia, ak je časť letu v nižšej kabíne).
- **Flexibilné dátumy a trvanie**: deals hľadajú v okne 180 dní s pobytom 5–16 nocí; watchlist každý týždeň posúva mesiac aj dĺžku pobytu (min–max) a ukladá ceny do **cenovej mriežky** (najlacnejšie nájdené dátumy).
- **Watchlist trás**: 1× týždenne (pondelok ráno) skontroluje trasy a porovná cenu s prahom. Mesto sa dá pridať priamo z webu (formulár → GitHub issue → bot ho zapíše).
- **Filtre na webe**: letisko, verdikt, aerolinka, aliancia (Star Alliance / SkyTeam / Oneworld / bez aliancie), prestupy, max cena, hľadanie, radenie.
- **Web**: statická PWA na GitHub Pages – karty dealov, detaily letu, sparkline vývoja ceny, cenová mriežka, watchlist, využitie SerpApi v pätičke.
- **Email digest / Telegram push**: keď sa nájde nová ponuka nad prahom, príde jeden email (Resend alebo Gmail SMTP); voliteľne aj Telegram správa. Bez noviniek = ticho.

Web: <https://renchomova.github.io/letenky/>

## Ako to beží

```
GitHub Actions (cron 06:30, 12:30, 18:30 UTC)
  └─ scraper.py
       ├─ plánovač rozpočtu            → koľko letísk sa zmestí do mesačného limitu (inak sloty VIE/BUD/PRG)
       ├─ SerpApi google_flights_deals  → deals radar (1 request = 1 letisko × 1 kabína)
       ├─ enrich_deals (google_flights) → detail letu k novým dealom (typ lietadla, úseky) – cache v state, strop 40/mes
       ├─ SerpApi google_flights        → watchlist (pondelok ráno) + cenová mriežka dátumov
       ├─ skóre + verdikt + história    → data/deals.json, data/history.json, data/state.json
       ├─ web/data.js                   → statický snapshot pre PWA
       └─ mailer.py                     → Resend / Gmail SMTP digest + voliteľný Telegram push
  └─ commit dát → deploy GitHub Pages (web/)

GitHub Actions (issue opened/edited, title začína "[watchlist]")
  └─ scripts/watchlist_from_issue.py  → overí mesto/IATA, pridá do config/watchlist.json,
                                         okomentuje a zatvorí issue (len owner repa)
```

## Náklady a limity (dôležité)

- **SerpApi Free = 250 vyhľadávaní / mesiac.** `budget.monthly_requests: 220` je **tvrdý strop** – `serpapi_search()` odmietne poslať ďalší request, takže free limit sa nedá prekročiť (30 requestov zostáva ako bezpečná rezerva).
- Naplánovaných je ~216 requestov / mesiac:
  - deals radar: ~136 / mes (plánovač dá 1–2 letiská na beh podľa zvyšku rozpočtu; každé letisko ~1,5× denne),
  - watchlist: 5 trás × 2 vzorky × 4–5 pondelkov ≈ 40–50 / mes,
  - detaily letov: max `budget.enrich_monthly: 40` / mes.
- Plánovač počíta zvyšok rozpočtu každý beh: `(strop − minuté − rezerva na watchlist) / zostávajúce behy`. Keď rozpočet tesní, prepne na sloty (06:30 VIE → 12:30 BUD → 18:30 PRG); keď je minutý, deals preskočí a web drží posledné dáta.
- **Plná prevádzka** (všetky 3 letiská každý beh + viac detailov) ≈ 430 / mes → **SerpApi Starter $25 / 1 000**: nastav `budget.monthly_requests: 950` a `budget.enrich_monthly: 120`. Plánovač potom pustí všetky letiská každý beh.
- Prečo nie „všetko v jednom requeste“: Google Flights Deals API vracia len **jednu kabínu pre jedno letisko** na request (all-cabins naraz neexistuje). Preto business × 3 letiská = 3 requesty denne. Economy by pridal ďalšie 3/deň – preto je zatiaľ vypnutá.
- Cache: SerpApi sám cachuje identické vyhľadávania 1 h (cachované = zadarmo); my navyše držíme cache detailov letov (`state.enrichment`), históriu a cenovú mriežku – opakované volania sa nerobia.
- Alternatívy: FlightPowers ~$10 / 2 500 (RapidAPI), Apify Google Flights scraper ~$0.003/search. Poznámka 2026: Amadeus Self-Service skončil (7/2026), Kiwi Tequila len na pozvanie, Skyscanner len komerčná zmluva.

## GitHub Secrets

V repozitári: **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Povinné | Popis |
|---|---|---|
| `SERPAPI_API_KEY` | áno | kľúč z <https://serpapi.com> (Dashboard → API Key) |
| `RESEND_API_KEY` | áno* | kľúč z <https://resend.com> (free 100 mailov/deň); odosiela na adresu z `config/settings.yml` |
| `EMAIL_TO` | nie | prepíše cieľový email (default `renchomova@gmail.com`) |
| `EMAIL_FROM` | nie | default `Letenky <onboarding@resend.dev>` – testovací sender doručí len na email účtu |
| `GMAIL_USER` + `GMAIL_APP_PASSWORD` | alternatíva* | Gmail SMTP (app password, vyžaduje 2FA) namiesto Resendu |
| `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` | nie | Telegram push pri nových ponukách (bot cez @BotFather, chat id cez @userinfobot) |

\* stačí jeden z párov `RESEND_API_KEY` alebo `GMAIL_*`. Bez email secrets sa web aj dáta aktualizujú ďalej, len emaily sa neposielajú.

## Pridanie mesta na watchlist (z webu)

1. Na stránke v sekcii **Watchlist trás** klikni **+ Pridať mesto**.
2. Vyber odlet (VIE/BUD/PRG/KSC), začni písať mesto alebo IATA kód (funguje aj po slovensky: „Bali“, „Tokio“, „Dubaj“, „Maledivy“), vyber letisko, cenu a počet nocí.
3. **Pridať na watchlist ↗** otvorí GitHub issue s vyplneným telom (`origin`, `destination`, `label`, `max_price`, `trip_nights`). Klikni **Submit new issue**.
4. Workflow `watchlist.yml` do minúty trasu zapíše do `config/watchlist.json`, okomentuje issue a zatvorí ho. Cena sa ukáže po najbližšom behu (watchlist kontroluje v pondelok ráno).

Ručne sa dá watchlist upraviť v `config/watchlist.json`. Issue spracuje workflow len od vlastníka repa.

## Manuálne spustenie

```bash
cd ~/Projects/letenky
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export SERPAPI_API_KEY="..."         # lokálne
python scraper.py --no-email          # auto režim (deals 3×/deň, watchlist v pondelok ráno)
python scraper.py --mode deals        # len deals radar + detaily
python scraper.py --mode watch --route vie-bkk
python scraper.py --test-email        # skúšobný digest na overenie emailu
python -m unittest discover -s tests  # 46 testov

python -m http.server 8765 -d web    # lokálny náhľad → http://127.0.0.1:8765/
```

## Nastavenia

`config/settings.yml`:
- `deals.origins`, `cabins` (`business`; pridaj `economy`), `runs_per_day`, `enrich_per_run`, `trip_length`, `max_stops`, `min_discount`, `max_price`, `min_score`, `keep_per_origin`.
- `watchlist_days` – dni, kedy watchlist beží (default `[0]` = pondelok, len prvý beh dňa). `watchlist_origins` – letiská v formulári na pridanie trasy.
- `budget.monthly_requests` – tvrdý strop requestov (free 220, Starter 950), `budget.enrich_monthly` – strop na detaily letov (40 / 120).
- `notifications.email`, `site_url`, `max_items`.

`config/watchlist.json` – trasy s `id`, `label`, `origin`, `destination`, `cabin`, `max_price`, `trip_nights`, `months_ahead`, `weekday` (0=Po…2=St). Každý týždeň sa vzorkujú 2 dátumy (2. zvolený deň v mesiaci, mesiac sa strieda +0/+1, dĺžka pobytu sa strieda min/stred/max).

### Skóre 0–100 a verdikt

Skóre: `0,55 × zľava (max 70 %) + 0,20 × kvalita letu + 0,25 × cena vs. medián vlastnej histórie`.

Verdikt (`verdict_for`):
- **kúpiť teraz** – cena ≤ 60 % bežnej ceny, alebo ≤ spodná hranica Google typical range, alebo ≥ 10 % pod vlastným mediánom trasy;
- **počkať** – cena je nad obvyklou úrovňou (≥ 90 % bežnej ceny alebo nad vlastným mediánom);
- **sledovať** – ostatné prípady.

Deal ide do prehľadu ak má `skóre ≥ 55`, `zľava ≥ 25 %`, `cena ≤ 4 000 €`, `max 1 prestup` a `let ≥ 5 h`. Watchlist hit = cena ≤ `max_price` trasy.

### Dedupe emailov

- Fingerprint = `typ:odkiaľ>kam|odlet|cabina|cena zaokrúhlená na 50 €` – rovnaká ponuka sa nepošle dvakrát (120 dní).
- 7-dňový cooldown na trasu; výnimkou je pokles ceny aspoň o 15 %.
- Stav je v `data/state.json` (`alerted`, `watch`, `watch_dates`, `usage`, `enrich_usage`, `enrichment`, `deals_by_origin`).

## Štruktúra

```
config/settings.yml        nastavenia radaru
config/watchlist.json      sledované trasy (edituje aj issue workflow)
scraper.py                 plánovač, deals radar, enrich, watchlist, cenová mriežka, verdikt, skóre, história
mailer.py                  email digest (Resend / Gmail SMTP) + Telegram push
data/deals.json            aktuálny snapshot (deals s detailmi + watch + história + štatistiky)
data/history.json          história cien trás
data/state.json            usage, alerted, watch, watch_dates, enrichment, deals_by_origin
web/                       statická PWA (index.html, style.css, app.js, data.js, ikony, sw.js,
                           airports.json, airport_aliases.json – autocomplete letísk)
scripts/                   watchlist_from_issue.py, build_airports.py, demo_data.py,
                           make_icons.py, screenshot.py (vývojové)
tests/                     46 unit testov (unittest, bez siete)
.github/workflows/refresh.yml    cron scrape → commit → deploy Pages
.github/workflows/watchlist.yml  issue "[watchlist]" → zápis trasy → komentár + close
publish.sh                 prvé vytvorenie GitHub repa + zapnutie Pages
```

## Obmedzenia a záložný provider

- Ceny sú live snapshoty z Google Flights v čase behu – nie sú rezervácia ani garancia dostupnosti.
- Pri rotácii letísk môžu byť deals jedného letiska až ~1 deň staré (web ukazuje vždy posledný snapshot daného letiska).
- Typ lietadla je z itinerára Google Flights; pri zmene letového poriadku sa môže zmeniť. Detail sa dopĺňa k novým dealom (max `enrich_per_run` na beh) a je v cache.
- Business trieda má rôzne podmienky (batožina, zmeny, refundácia) – over pred kúpou.
- Priamy Google Flights scraping je v EÚ blokovaný consent/captcha stránkou, preto SerpApi.
- **Záložný provider** (FlightPowers / Apify): všetky volania idú cez jednu funkciu `serpapi_search()` v `scraper.py` a dáta sa ukladajú v našom formáte, takže výmena je otázkou nového adaptéra (mapovanie ich JSON na `deals` / `best_flights`). Nezapojené – bez účtu a kľúča sa nedá otestovať naživo; ak SerpApi zdražie, stačí free token a dopíšeme adaptér.
- Watchlist prahy sú prvý odhad – po 2–4 týždňoch dát sa dajú doladiť podľa histórie a cenovej mriežky.
