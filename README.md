# BizzRadar – business deal radar ✈

<img src="web/logo.svg" alt="BizzRadar – business trieda na radare" width="460">

Osobný nástroj na sledovanie **business triedy** z letísk **VIE, BUD, PRG, KSC**.

- **Deals radar 3× denne** (07:30, 13:30, 19:30 SK): Google Flights Deals pre VIE, BUD, PRG. Pri tesnom rozpočte sa letiská striedajú v slotoch (ráno VIE, na obed BUD, večer PRG); snapshoty sa držia po letiskách, takže rotácia nezmaze ponuky ostatných.
- **Watchlist podľa destinácií**: sleduješ **mesto, nie letisko** – `origin: ANY` znamená „odkiaľkoľvek z VIE/BUD/PRG/KSC“ v jednom requeste (viac letísk v `departure_id`). Riadok ukáže, z ktorého letiska vyšla najlacnejšia ponuka. Mesto pridáš aj **odstrániš** priamo z webu (formulár → GitHub issue → bot ho zapíše/zmaže).
- **Verdikt „kúpiť teraz / sledovať / počkať“** – podľa zľavy vs. bežná cena (Google), spodnej hranice bežného rozpätia a vlastného mediánu trasy. Je na karte, v modále aj v emaili.
- **Obľúbené aerolinky ★** – Qatar Airways, Emirates, Singapore Airlines, Turkish, ANA, JAL, Cathay, Etihad, Oman Air, Korean, EVA, Thai, Finnair, SWISS, Lufthansa, Austrian, AF/KLM, BA… dostanú +8 bodov k skóre, aby sa nestratili medzi diskontmi (zoznam v `deals.prefer_airlines`).
- **Detail letu + layout sedadiel**: pri každom úseku je typ lietadla, link na seat mapu (Google) a orientačný **layout business kabíny** (1-2-1 pri wide-body, 2-2 pri narrow-body) – vidno priamo v modále. Plus itinerár: časy, prestupy, trvanie, CO₂, upozornenie na nižšiu kabínu.
- **Výber podľa kvality (watchlist)**: hlavná ponuka = najlacnejšia **jedno-aerolinková preferovaná** aerolinka, ak nie je viac ako `watch_prefer_max_premium` (15 %) nad absolútne najlacnejšou. Inak zostáva najlacnejšia. Vždy sa ukáže aj „najlacnejšie celkovo: …“ (napr. Dubaj: hlavná Turkish 1 598 €, najlacnejšie Austrian + EgyptAir 1 592 €).
- **Ďalšie aerolinky pri watchlist destinácii**: z každej kontroly (aj keď vyhrá najlacnejšia) sa ukladajú všetky aerolinky z odpovede Google Flights – v riadku „aj: ★ Qatar Airways 1 716 € · ★ Turkish Airlines 1 598 € …“ a v modále sekcia *Ďalšie aerolinky z tejto kontroly (rovnaké dátumy)*. Tak vidno Emirates, Qatar, Etihad, Turkish, JAL… aj keď nie sú najlacnejšie.
- **Mix aeroliniek**: ak itinerár kombinuje viac spoločností (napr. Austrian VIE→CAI + EgyptAir CAI→DXB), všade – karta, watchlist, modál, email – sa zobrazí **„Austrian + EgyptAir“** (nie len prvá aerolinka). Filter aerolinky funguje aj pre jednotlivé zložky mixu.
- **Flexibilné dátumy a trvanie**: deals hľadajú v okne 180 dní s pobytom 5–16 nocí; watchlist (každý deň ráno kontrola ceny – 1 request/trasa; batožina a tarify z poslednej plnej kontroly, ktorú spustíš ručne cez `--mode watch`) posúva mesiac aj dĺžku pobytu a ukladá ceny do **cenovej mriežky**.
- **Google cenový kontext**: využívame `price_insights` z Google Flights (rovnaké requesty, ktoré už robíme): typické rozpätie ceny na dané dátumy, hladinu ceny (nízka/typická/vysoká) a ~60-dňovú históriu ceny (sparkline v modáli). Hladina `low` vstupuje aj do verdiktu. Deal bez typického rozpätia má v karte/meta riadku `typicky X–Y €`.
- **Možná chybná cena (error fare)**: ak je cena ≤ 55 % typického minima alebo zľava ≥ 65 %, karta/watch riadok dostane badge **🔥 možná chybná cena**.
- **Batožina, tarifa a podmienky v detaile letu** (z Google Flights *Booking options* — 2. a 3. krok po výbere letu):
  - **batožinové dlaždice** (osobná vec / príručná / podaná) v stavoch **v cene / za príplatok / neznáme**, pre celý itinerár alebo zvlášť pre „Tam“ a „Späť“; z textov Google (`1 free carry-on`, `2 free checked bags`, `1st checked bag: 99-187`); chýbajúci údaj = „neznáme“ (nikdy nedopĺňame odhadom),
  - **Ponuky a tarify**: zoznam predajcov z Booking options (priamo aerolinka vs. agentúra/OTA) s cenou, batožinou a tarifnými podmienkami (`No refunds` → bez refundácie, `Ticket changes for a fee` → zmena za poplatok…), plus názov tarify (`option_title`), ak ho Google vráti,
  - **self-transfer alert** (`separate_tickets: true` z Booking options): batožina sa neprepája, vyzdvihni a odbav znova,
  - **spiatočná cesta**: modál zobrazuje aj lety späť (druhý krok cez `departure_token`),
  - **výbava z Google** (Wi-Fi, zásuvka, lie-flat, priestor na nohy…) ako čipy.
  - Staršie detaily bez Booking options ukážu „neznáme“ s hláškou, kým sa detail obnoví (dealy postupne, watchlist každý pondelok).
- **Seat mapy podľa kabíny úseku**: orientačný layout (business podľa typu lietadla a aerolinky: Emirates/Turkish 777 2-3-2, Qatar 777 2-2-2, Condor A330neo 1-2-1, 787/A350/A380 1-2-1, A330 2-2-2, narrowbody 2-2) a odkaz **Business seat mapa ↗** sa ukazuje len pri business úseku. Pri **Premium economy** úseku je odkaz **Premium economy seat mapa ↗** a pri Economy **Economy seat mapa ↗** (bez nášho business layoutu, aby sa neplietol 2-2 business layout s premium economy); všetky vedú na SeatMaps.com **verziu lietadla s danou kabínou** (`web/seatmaps_links.json` → `business_hashes`, 328 aircraft párov; pripravené aj `premium_hashes` / `economy_hashes`). Kde SeatMaps verziu nemá (napr. európske narrowbody), odkaz ide na stránku lietadla. Presné mapy ostávajú na SeatMaps.com – my ich nekopfrujeme (ich ToS zakazuje scraping), len na ne odkazujeme.
- **Deal feed radar**: RSS zdroje (TravelFree, Fly4free business) – keď sa objaví business akcia s odletom z VIE/BUD/PRG/BTS, príde email (0 SerpApi requestov; `scripts/deal_feeds.py`).
- **Mobilný kompaktný režim (≤740 px)**: spodná fixná navigácia **Watchlist / Ponuky / Info** (predvolene Watchlist, 6 trás hneď po otvorení), kompaktný hero so štatistikami v horizontálnom páse, zbalené filtre s vodorovne posúvateľnými chipmi, nízke deal karty (bez veľkého obrázka, 2 tlačidlá vedľa seba) a stránkovanie po 12 ponukách (**Zobraziť ďalších**), kompaktné watchlist riadky (cena vpravo hore, akcie v jednom rade, alternatívy vodorovne). Výška stránky na 390×844 klesla z ~24 200 px na ~1 600 px (Watchlist) / ~3 360 px (Ponuky, 12 kariet). Desktop ostáva nezmenený.
- **SEO, zdieľanie a drobnosti (28. 12. 2026)**: canonical, `og.png` 1200×630 + Open Graph/Twitter meta, JSON-LD `WebApplication`, `sitemap.xml`, `robots.txt`, Apple PWA meta; tlačidlo **Zdieľať ponuku** v modáli a **Zdieľať aplikáciu** v pätičke (Web Share API → fallback kopírovanie + toast); trvalé tlačidlo **Zrušiť filtre (N)** pri aktívnych filtroch; autocomplete alias prefixy („bal“ → Bali/DPS); všetky tap targety na mobile ≥ 44 px. `robots.txt` na project-site čítajú crawlery len z koreňa hosta – naplno zaberie až na vlastnej doméne.
- **Kategória mix kabín (29. 12. 2026)**: `classify_cabin_mix` v `scraper.py` aj v `web/app.js` rozlišuje `pure_business`, `eco_feeder_business` (dlhý Business + krátky Economy prípoj ≤ 3 h / ≤ 25 % času), `premium_mix`, `long_eco_mix` (hlavný let Economy) a `mixed_other`; kontroluje **tam aj spiatočnú cestu**. Deal karty a watchlist majú badge + route label, v modáli je varovanie hore pri cene, filter **Kategória kabíny** (len overený čistý Business / Economy prípoj + Business / akýkoľvek mix), v emaili značka „⚠ mix“. `state.cabin_mix_stats` zbiera z každého budúceho volania Google Flights priemerné ceny mixed vs pure (0 extra requestov) na meranie, či mix naozaj znižuje cenu. Dáta 29. 12.: 3 mixed z 23 detailov (BUD→CKG 1 753 €, VIE→IVL 721 € = Economy prípoj + Business; BUD→DOH 1 101 € = Premium Economy mix).
- **Watchlist – cenové varianty (29. 12. 2026)**: popri roundtrip business cene (Business tam + späť) watchlist zobrazuje aj **Business tam + Economy späť**, **Business tam + Premium economy späť** a **len tam Business (one-way)**. Design: kompaktná 4-stĺpcová lišta pod riadkom watchlistu (aktívna je hlavná roundtrip cena, chýbajúce varianty „—“), v modáli blok „Cenové varianty“ s vysvetlením, dátumom overenia a odkazmi na Google Flights (pri kombinácii dve samostatné jednosmerné letenky „tam ↗ / späť ↗“). **0 extra requestov**: namiesto druhého requestu sa v 1 requeste/trasa/deň rotuje podľa dňa v týždni – Po/Ut/Št/So roundtrip business cena, St business one-way tam, Pia economy one-way späť, Ne premium economy one-way späť (config `watch_variants.days`). Kombinácie sa skladajú len pre rovnaký pár dátumov (business one-way + return one-way) a po zmene dátumu sa staré varianty skryjú, kým sa nedoplní nový pár. Celkový strop 245/mes zostáva: watch 186 (6 requestov/deň) + enrich 24 + deals 35.
- **Len platné letenky (30. 12. 2026)**: `deal_is_valid` (scraper) a `isDealValid` (frontend) skrývajú letenky s odletom dnes alebo v minulosti (config `deals.min_lead_days: 1` = odlet aspoň o 1 deň po dnešku) – platí pri filtrovaní fresh výsledkov, pri spájaní bucketov, pri čistení `deals_by_origin`, v payloade aj na klientovi (takže zmiznú hneď aj zo starších dát / po polnoci). Rovnako sa filtrujú už odletané dátumy v cenovej mriežke watchlistu (scraper aj frontend).
- **First class radar + mix Business/First (30. 12. 2026)**: `classify_cabin_mix` rozlišuje `pure_first` (celá letenka First) a `first_mix` (First + Business, prípadne s nižšou kabínou; kontrola tam aj späť). Deals radar od 1. 1. 2027 beží v **dennom režime** (`deals.daily_fresh: true`): **business deals 1× každý deň** (rotácia VIE→BUD→PRG, 31 requestov/mes). Dedikovaný First class call (`travel_class=4`) je **vypnutý** (`first_class.enabled: false`) – šetríme API; **First + Business** kombinácie sa zobrazia, ak ich Google vráti v business výsledkoch (klasifikátor `first_mix`). Buckety sú oddelené `origin|kabína` (business aj first sa zachovajú), staré legacy buckety sa migrujú/deduplikujú. UI: zlatý badge „👑 First trieda“ / „✨ First + Business“, filter **Kategória kabíny** rozšírený o „len First trieda“ a „First + Business“, modálny eyebrow/info blok „First trieda“ a upozornenie na mix s First, seat mapa **First seat mapa ↗** podľa kabíny úseku, email značka. Watchlist: ak business search vráti úsek vo First, kategória sa zobrazí; celý First watchlist radar sa nepridáva (rozpočet requestov).
- **Dostupnosť a mobil**: modál má focus trap a ARIA (`role="dialog"`, `aria-modal`), tap targety ≥ 44 px, kontrast textov ≥ AA; na mobile sú filtre zbalené za tlačidlom **Filtre** s počtom aktívnych filtrov, prázdny výsledok ponúka **Zrušiť filtre**. Hľadanie je bez ohľadu na diakritiku („izmir“ nájde İzmir) a pozná slovenské názvy krajín („turecko“ → Türkiye).
- **Filtre na webe**: kontinent (Európa / Ázia / Afrika / Severná Amerika / Južná Amerika / Oceánia, s počtami), letisko, verdikt, aerolinka, aliancia (Star Alliance / SkyTeam / Oneworld / bez), prestupy, max cena, hľadanie, radenie.
- **Web**: statická PWA na GitHub Pages – karty dealov (s badge „odlet o N dní“ pri odletoch do 7 dní), detaily letu, sparkline vývoja ceny, cenová mriežka, watchlist, využitie SerpApi v pätičke. Offline cache + `offline.html`, maskable ikona, badge „⚠ staré dáta“ keď je posledný beh starší ako 14 h.
- **Email digest / Telegram push**: keď sa nájde nová ponuka nad prahom, príde email (Resend alebo Gmail SMTP); voliteľne Telegram. Bez noviniek = ticho. Pri zlyhaní behu (refresh aj watchlist) príde email „⚠️ BizzRadar – beh zlyhal“ s odkazom na Actions run (ak je `RESEND_API_KEY`).

Web: <https://renchomova.github.io/bizzradar/>

## Ako to beží

```
GitHub Actions (cron 06:30, 12:30, 18:30 UTC)
  └─ scraper.py
       ├─ plánovač rozpočtu            → koľko letísk sa zmestí do mesačného limitu (inak sloty VIE/BUD/PRG)
       ├─ SerpApi google_flights_deals  → deals radar (1 request = 1 letisko × 1 kabína)
       ├─ enrich_deals (google_flights) → detail letu k novým dealom (typ lietadla, úseky) – cache v state, strop 40/mes
       ├─ SerpApi google_flights        → watchlist (pondelok + štvrtok ráno, departure_id = všetky letiská pri ANY) + cenová mriežka
       ├─ skóre + verdikt + história    → data/deals.json, data/history.json, data/state.json
       ├─ web/data.js                   → statický snapshot pre PWA
       └─ mailer.py                     → Resend / Gmail SMTP digest + voliteľný Telegram push
  └─ commit dát → deploy GitHub Pages (web/)

GitHub Actions (issue opened/edited, title začína "[watchlist" – pridať alebo "[watchlist-remove" – zmazať)
  └─ scripts/watchlist_from_issue.py  → overí mesto/IATA, pridá/odstráni trasu v config/watchlist.json,
                                         okomentuje a zatvorí issue (len owner repa)
```

## Náklady a limity (dôležité)

- **Čo ťahá SerpApi requesty (režim „denná kontrola ceny + top dealy“ ~245 / mes):** watchlist 186 / mes (každý deň 06:30 UTC: 1 request/trasa × 6 trás = 6/deň, žiadne Booking options), enrich top dealov 24 / mes (8 dealov × 3 requesty: detail + spiatočná cesta + Booking options; prioritne najvyššie skóre, staršie detaily bez batožiny sa skúsia doplniť max 1×/14 dní), deals 31 / mes v dennom režime: business 1× denne 06:30 UTC (rotácia VIE → BUD → PRG); dedikované First class calls vypnuté (0; First+Business len ako kombinácia z business výsledkov); enrich rozložený do 8 dní v mesiaci (1 detail = 3 requesty, 24/mes). Spolu 186 + 31 + 24 = 241 / 245 (9 rezerva do free 250). Každý deň tak pribudnú čerstvé watchlist aj business deals dáta. Strop 245 = 5 requestov rezerva pod free limitom 250. Booking options sú **cacheované 30 dní** podľa itinerára (`state.booking_cache`); plnú kontrolu batožiny/taríf pre všetky trasy spustíš ručne: `mode=watch` (18 requestov). **Pridanie/odstránenie destinácie cez GitHub issue = 0 requestov** (workflow len prepíše `config/watchlist.json`); spotreba príde až pri najbližšom watch behu. Web je statická PWA = 0 requestov.
- **Obnova kvóty:** SerpApi Free = 250 **úspešných** vyhľadávaní / mesiac, obnovuje sa na začiatku kalendárneho mesiaca (1. 1., nie od dátumu registrácie). Náš strop 220 sa resetuje tiež 1. dňa mesiaca (UTC) a navyše platí 30-dňový kĺzavý strop `rolling_30d_requests: 220` – limit sa nedá prekročiť, aj keby SerpApi obnovoval kvótu v iný deň. SerpApi nepočíta cached ani error odpovede; náš počítač je preto konzervatívnejší (počíta každý úspešný request).
- **SerpApi Free = 250 vyhľadávaní / mesiac.** `budget.monthly_requests: 245` je **tvrdý strop** – `serpapi_search()` odmietne poslať ďalší request, takže free limit sa nedá prekročiť (30 requestov je bezpečná rezerva).
- Aktuálne nastavenie (denná kontrola ceny + top dealy): simulácia januára **245 / 245** = watchlist 186 (31 dní × 6 trás), enrich 24 (8 top dealov s batožinou/tarifami), deals 31 (business 1× denne; First calls vypnuté), enrich rozložený do 8 dní = 241/245. Rezerva pod free limitom 250 je 5 requestov.
- Plánovač počíta zvyšok rozpočtu každý beh: `(strop − minuté − rezerva na watchlist) / zostávajúce behy`. Keď rozpočet tesní, prepne na sloty (06:30 VIE → 12:30 BUD → 18:30 PRG); keď je minutý, deals preskočí a web drží posledné dáta.
- **Plná prevádzka** (všetky 3 letiská každý beh + viac detailov) ≈ 430 / mes → **SerpApi Starter $25 / 1 000**: nastav `budget.monthly_requests: 950` a `budget.enrich_monthly: 120`. Plánovač potom pustí všetky letiská každý beh.
- Prečo nie „všetko v jednom requeste“: Deals API vracia len **jednu kabínu pre jedno letisko** (all-cabins neexistuje). Business × 3 letiská = 3 requesty denne. Economy by pridal ďalšie 3/deň → preto je zatiaľ vypnutá.
- Cache: SerpApi sám cachuje identické vyhľadávania 1 h (zadarmo); my držíme cache detailov letov, históriu a cenovú mriežku.
- Alternatívy: FlightPowers ~$10 / 2 500 (RapidAPI), Apify Google Flights scraper ~$0.003/search. Amadeus Self-Service skončil (7/2026), Kiwi Tequila len na pozvanie, Skyscanner len komerčná zmluva.

## GitHub Secrets (Settings → Secrets and variables → Actions)

| Secret | Povinné | Popis |
|---|---|---|
| `SERPAPI_API_KEY` | áno | kľúč z <https://serpapi.com> |
| `RESEND_API_KEY` | áno* | kľúč z <https://resend.com> (free 100 mailov/deň) |
| `EMAIL_TO` | nie | prepíše cieľový email (default `renchomova@gmail.com`) |
| `EMAIL_FROM` | nie | default `BizzRadar <onboarding@resend.dev>` |
| `GMAIL_USER` + `GMAIL_APP_PASSWORD` | alternatíva* | Gmail SMTP namiesto Resendu |
| `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` | nie | Telegram push pri nových ponukách |

\* stačí jeden z párov `RESEND_API_KEY` alebo `GMAIL_*`.

## Watchlist: pridať / odstrániť mesto

**Pridať:** na stránke v sekcii *Watchlist trás* → **+ Pridať mesto** → odlet nechaj na **„kdekoľvek“** (sleduje destináciu zo VIE/BUD/PRG/KSC naraz), napíš mesto („Bali“, „Tokio“, „Maledivy“…) alebo IATA kód, cenu a noci → **Pridať na watchlist ↗** → v novom GitHub issue klikni *Submit new issue*. Bot trasu do minúty zapíše a issue zatvorí.

**Odstrániť:** v riadku destinácie klikni červené tlačidlo **✕ Odstrániť** (alebo v okne *Detail letu* → **✕ Odstrániť z watchlistu**) → otvorí sa GitHub issue `[watchlist-remove] …` → *Submit new issue*. Bot destináciu zmaže, okomentuje a zatvorí issue. (Funguje aj keď je destinácia vedená ako ANY.)

Cena sa ukáže po najbližšom watch behu (pondelok alebo štvrtok ráno). Ručne sa dá watchlist upraviť v `config/watchlist.json`. Issue spracuje workflow len od vlastníka repa.

## Manuálne spustenie

```bash
cd ~/Projects/bizzradar
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export SERPAPI_API_KEY="..."
python scraper.py --no-email          # auto režim (deals 3×/deň, watchlist v pondelok a štvrtok ráno)
python scraper.py --mode deals        # len deals radar + detaily
python scraper.py --mode watch --route vie-bkk
python scraper.py --test-email        # skúšobný digest
python -m unittest discover -s tests  # 57 testov

python -m http.server 8765 -d web     # náhľad → http://127.0.0.1:8765/
```

## Nastavenia (`config/settings.yml`)

- `deals.origins`, `cabins` (`business`; pridaj `economy`), `runs_per_day: 2`, `max_origins_per_run: 1` (strop requestov na beh), `enrich_per_run: 1` (1 detail s Booking options na beh), `trip_length`, `max_stops`, `min_discount: 15`, `max_price: 4000`, `min_score: 45`, `keep_per_origin: 16`, `prefer_airlines`.
- `watchlist_days` – dni watchlistu (default `[0..6]` = každý deň, len prvý beh dňa 06:30 UTC). `watch_price_only: true` – denne len kontrola ceny (1 request/trasa, žiadne Booking options; batožina/tarify ostávajú z poslednej plnej kontroly). `watch_every_n_weeks` / `watch_week_parity` – voliteľná periodicita (teraz 1 = denne). `watch_samples_per_run: 1`, `watch_requests_per_itinerary: 1` – rezerva v plánovači. `booking_cache_days: 30` – cache Booking options podľa itinerára. `watchlist_origins` – letiská v pulle pri `ANY`: VIE, BUD, PRG, KSC.
- `budget.monthly_requests` – tvrdý strop (free 245 z 250, Starter 950), `budget.enrich_monthly` – strop requestov na detaily (teraz 24 = 8 top dealov × 3; pri Starter 120).
- `notifications.email`, `site_url`, `max_items`.

`config/watchlist.json` – trasy s `id`, `label`, `origin` (`ANY` alebo konkrétne letisko), `destination`, `cabin`, `max_price`, `trip_nights`, `months_ahead`, `weekday` (0=Po, 2=St). Týždenne sa vzorkujú 2 dátumy (2. zvolený deň v mesiaci; mesiac +0/+1, dĺžka pobytu striedavo min/stred/max) – pondelok prvý, štvrtok druhý.

### Skóre 0–100 a verdikt

Skóre: `0,55 × zľava (max 70 %) + 0,20 × kvalita letu + 0,25 × cena vs. medián histórie` (+8 pre `prefer_airlines`).

Verdikt: **kúpiť teraz** – cena ≤ 60 % bežnej ceny, alebo ≤ spodná hranica Google typical range, alebo ≥ 10 % pod vlastným mediánom trasy; **počkať** – cena ≥ 90 % bežnej ceny alebo nad vlastným mediánom; **sledovať** – ostatné.

Deal prejde ak má `zľava ≥ 15 %`, `skóre ≥ 45`, `cena ≤ 4 000 €`, `max 1 prestup`, `let ≥ 5 h`. Watchlist hit = cena ≤ `max_price` trasy (aktuálne 2 000 € pre všetky destinácie).

### Dedupe emailov

- Fingerprint = `typ:odkiaľ>kam|odlet|cabina|cena zaokrúhlená na 50 €` – rovnaká ponuka sa nepošle dvakrát (120 dní).
- 7-dňový cooldown na trasu; výnimkou je pokles ceny aspoň o 15 %.
- Stav je v `data/state.json` (`alerted`, `watch`, `watch_dates`, `usage`, `enrich_usage`, `enrichment`, `deals_by_origin`).

## Štruktúra

```
config/settings.yml        nastavenia radaru
config/watchlist.json      sledované destinácie (edituje aj issue workflow)
scraper.py                 plánovač, deals radar, enrich, watchlist, cenová mriežka, verdikt, skóre, história, tfs builder
mailer.py                  email digest (Resend / Gmail SMTP) + Telegram push
data/deals.json            aktuálny snapshot (deals s detailmi + watch + štatistiky)
data/history.json          história cien trás
data/state.json            usage, alerted, watch, watch_dates, enrichment, deals_by_origin
web/                       statická PWA (index.html, style.css, app.js, data.js, ikony, sw.js, offline.html,
                           airports.json, airport_aliases.json – autocomplete letísk + SK aliasy,
                           seatmaps_links.json / .js – mapovanie na presné seat mapy SeatMaps.com,
                           icon.svg / icon-maskable.svg / logo.svg – brand a ikonka)
scripts/                   watchlist_from_issue.py, build_airports.py, demo_data.py, make_icons.py, screenshot.py,
                           notify_failure.py (email pri zlyhaní workflow), deal_feeds.py (RSS deal radar)
tests/                     116 unit testov (unittest, bez siete)
.github/workflows/refresh.yml    cron scrape → commit → deploy Pages
.github/workflows/deploy.yml     deploy webu bez scrapera (push do web/** alebo manuálne, 0 SerpApi requestov)
.github/workflows/watchlist.yml  issue "[watchlist" → add/remove trasy → komentár + close
publish.sh                 prvé vytvorenie GitHub repa + zapnutie Pages
```

## Obmedzenia a záložný provider

- Ceny sú live snapshoty z Google Flights v čase behu – nie rezervácia ani garancia dostupnosti.
- **Google Flights odkazy** používajú `tfs` protobuf (rovnaký ako fast-flights) – otvoria presnú kabínu (business) a dátumy; bez `tfs` by Google otvoril economy.
- **Deals feed** je založený na zľavách – prémiové aerolinky (Qatar, Emirates, Singapore, ANA…) sa v ňom objavujú málo; preto ich chytajú hlavne watchlist destinácie (napr. Dauha 1 539 € Turkish, Dubaj 1 592 € Austrian).
- Pri watchliste s `ANY` je v riadku skutočný odlet (najlacnejšia ponuka) a deň kontroly sa môže meniť podľa toho, odkiaľ je daný týždeň najlacnejšie.
- Typ lietadla a layout sú z itinerára/typu lietadla – orientačné, presná seat mapa je cez odkaz (Google: aerolinka + typ + seat map); pri zmene poriadku sa môže zmeniť.
- Business trieda má rôzne podmienky (batožina, zmeny, refundácia) – over pred kúpou.
- **Záložný provider** (FlightPowers/Apify): všetky volania idú cez `serpapi_search()` a dáta sa ukladajú v našom formáte, takže výmena je otázkou adaptéra; nezapojené (chýba účet/kľúč).
