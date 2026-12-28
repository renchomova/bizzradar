# BizzRadar: 10 funkcií, skóre a 30/60/90 plán

**Metodika (odhad).** Skóre = 0,35×growth + 0,30×WTP + 0,20×hodnota + 0,15×(6−náročnosť), náročnosť 1 = najľahšie. Váhy: dosah a platenie sú dôležitejšie než pohodlie vývoja; skóre 1–5 sú moje odhady, nie dáta.

| Por. | Funkcia | Hodnota | Growth | WTP | Nároč. | Skóre |
|---|---|---|---|---|---|---|
| 1 | Cenový kalendár trasy (date grid) | 5 | 5 | 3 | 2 | **4,25** |
| 2 | Vlastné cenové alerty + PWA push | 5 | 3 | 5 | 4 | **3,85** |
| 3 | Verejné SEO stránky trás + RSS | 4 | 5 | 2 | 2 | **3,75** |
| 4 | Award / míle radar | 4 | 3 | 5 | 4 | **3,65** |
| 5 | Platený týždenný newsletter | 3 | 3 | 4 | 1 | **3,60** |
| 6 | AI asistent nad dátami | 4 | 3 | 3 | 3 | **3,20** |
| 7 | Komunitné zdieľanie dealov | 3 | 4 | 2 | 3 | **3,05** |
| 8 | Batožina + fare conditions | 4 | 2 | 3 | 2 | **3,00** |
| 9 | Účty + synchronizácia | 3 | 2 | 3 | 4 | **2,50** |
| 10 | Affiliate deep links | 2 | 1 | 1 | 1 | **1,80** |

**Vysvetlenie a hlavné riziko** (vysvetlenia a riziká sú odhady; overené fakty sú v sekcii Dátová dostupnosť)

1. **Cenový kalendár** – ceny na ~200 dní dopredu a najlacnejšie dni pre business; jeden request = celý kalendár. Riziko: orientačná „od“ cena pre jednu dĺžku pobytu; výpadok endpointu treba kryť fallbackom na dnešnú mriežku.
2. **Vlastné alerty + push** – prah a viac trás na používateľa, email dnes / PWA push neskôr; najpriamejší dôvod platiť. Riziko: 250 requestov/mes neunesie vlastné trasy – alerty len na centrálne sledované trasy; na iPhone push až po „Pridať na plochu“.
3. **SEO stránky trás + RSS** – predrenderované stránky „business letenky VIE→BKK“ s cenou, kalendárom a históriou; 0 nových API nákladov. Riziko: tenký obsah a dôveryhodnosť cien; GitHub Pages ToS zakazuje komerčný web.
4. **Award / míle radar** – míle sú pre business publikum silná téma, ochota platiť vysoká (seats.aero Pro $12,99/mes, 28. 12. 2026). Riziko: seats.aero API je pre Pro len non-commercial, komerčne treba písomnú dohodu.
5. **Platený newsletter** – týždenný výber 3–5 dealov za €4–6 je najlacnejší test ochoty platiť. Riziko: pravidelnosť a publikum; obsah je kopírovateľný.
6. **AI asistent** – otázky v prirodzenom jazyku nad už stiahnutými dátami („kam v júli pod 1 500 €“) znížia bariéru. Riziko: náklady na LLM, halucinácie; bez plateného SerpApi nehľadá ľubovoľnú trasu.
7. **Komunitné dealy** – UGC a hlasovanie prinášajú obsah a dôvod vracať sa. Riziko: moderácia, spam, zodpovednosť za cudzí obsah, prázdna komunita.
8. **Batožina + podmienky** – chýbajúca informácia „čo je v cene“ je pri business podstatná. Riziko: SerpApi dáva `extensions` (legroom, Wi-Fi), batožinu treba doloviť z OTA – nespoľahlivé (odhad).
9. **Účty + sync** – predpoklad plateného tieru a viacerých zariadení. Riziko: samostatne nulová hodnota, GDPR a ďalšia infra.
10. **Affiliate deep links** – monetizuje návštevnosť bez platenia od používateľa; nízke skóre je zámerné (WTP = 1). Riziko: Kiwi API až od 50 000 MAU (Travelpayouts, 28. 12. 2026), výnos až po návštevnosti.

**Top 3 a prvý krok.** Poradie: kalendár, alerty, SEO stránky. Prvý krok = **cenový kalendár**: je najmenej náročný z trojice (1 request na trasu), stavia na existujúcej cenovej mriežke a je to akvizičná páka – z kalendára vzniknú SEO stránky a z najlacnejších dní prahy pre alerty. Alerty sú druhý krok, lebo bez používateľov a histórie cien niet komu posielať.

**Dátová dostupnosť (overené 28. 12. 2026)**

**1) Kalendár – najdôkladnejšie overené**
- SerpApi má engine `google_flights_calendar`: `GET /search?engine=google_flights_calendar&departure_id=VIE&arrival_id=BKK&travel_class=3&round_trip_days=10&date_range_start=…&date_range_end=…`. Vracia `prices[]` (outbound_date, return_date, price, low_price); rozsah max. 200 dní; business = `travel_class=3`; `round_trip_days` = jedna dĺžka pobytu na request. Zdroj: <https://serpapi.com/google-flights-calendar-api> (28. 12. 2026).
- Cena: 1 search = 1 request; Free 250/mes, Starter $25/1 000; identická cache (1 h) sa nepočíta. Zdroj: <https://serpapi.com/pricing> (28. 12. 2026). Rozpočet podľa README: simulácia 208/220 (28. 12. 2026) → 10 trás × 1 request sa zmestí (218/220); viac trás alebo dĺžok = Starter.
- Alternatíva: SearchApi calendar – až 200 round-trip kombinácií na request vrátane business (<https://www.searchapi.io/docs/google-flights-calendar-api>, 28. 12. 2026); podľa porovnania scavio.dev (2026) 100 requestov zdarma, potom $40/10 000.
- Fallback bez nového nákladu: `price_insights.price_history` (60 dní) a dnešná mriežka. Live call som nespravil – v prostredí nie je `SERPAPI_API_KEY`; overené z oficiálnej dokumentácie a dvoch nezávislých zdrojov.

**2) Alerty**
- Web Push: iOS/iPadOS 16.4+ len pre web appku pridanú na plochu, povolenie z user gesture; Safari nepodporuje tichý push. Zdroj: <https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/> (16. 2. 2023), <https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers> (28. 12. 2026).
- Úložisko odberov: Cloudflare Workers Free 100 000 req/deň + 5 cron triggerov; KV 100 000 čítaní a 1 000 zápisov denne, 1 GB úložiska. Zdroj: <https://developers.cloudflare.com/workers/platform/limits/>, <https://developers.cloudflare.com/kv/platform/limits/> (28. 12. 2026).
- Email: Resend Free 3 000 mailov/mes, 100/deň. Zdroj: <https://resend.com/pricing> (28. 12. 2026).
- Dáta: tie isté SerpApi výsledky; vlastné trasy používateľov sa do 250/mes nezmestia → alerty len na centrálne sledované trasy (odhad nákladu z kvóty).

**3) SEO stránky**
- Dáta sú už v `data/deals.json` a `history.json`, nový zdroj netreba. Deep link na Google Flights overený: `…/travel/flights?q=Flights%20to%20BKK%20from%20VIE%20on%202027-02-10%20through%202027-02-17&curr=EUR&hl=sk` → HTTP 200, titul „Viedeň – Bangkok | Letenky Google“ (28. 12. 2026).
- GitHub Pages: 1 GB, 100 GB/mes soft, 10 buildov/h soft (custom Actions výnimka); ToS však zakazuje „online business… commercial transactions… SaaS“ → pred plateným tierom presun na Cloudflare Pages (Free: 500 buildov/mes, 20 000 súborov). Zdroj: <https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits>, <https://developers.cloudflare.com/pages/platform/limits/> (28. 12. 2026).
- robots.txt sa číta len z koreňa hosta; project site `renchomova.github.io/bizzradar` si vlastný robots.txt nevie dať → vlastná doména + sitemap v Search Console. Zdroj: docs.github.com (28. 12. 2026).

**Plán 30/60/90 (1 človek + AI; odhady)**

*Dni 1–30 – kalendár.* `scripts/price_calendar.py` → `google_flights_calendar`, 8–10 trás (VIE/BUD/PRG × top destinácie), `travel_class=3`, `round_trip_days=10`, 200 dní, EUR/sk; výstup `data/calendar.json`, refresh 1×/mes, tvrdý strop v settings. UI: mesačný heatmap, „najlacnejšie dni“, klik → detail/deep link, označiť „orientačná cena“. Vlastná doména, Cloudflare Pages, sitemap, Search Console, kanonické URL.

*Dni 31–60 – distribúcia + email alerty.* 20–30 predrenderovaných stránok trás (kalendár + verdikt + história) a verejný RSS/„top dealy“, share tlačidlá. Email alerty bez účtu: formulár (prah) → Worker + KV, odoslanie cez Resend pri existujúcom watch behu (0 extra SerpApi), unsubscribe. Metriky: organické kliky, odbery, CTR na Google Flights; go/no-go na 90. deň.

*Dni 61–90 – push + platený tier.* PWA push (VAPID, service worker, subscribe po inštalácii; iOS inštrukcia „Pridať na plochu“) a prahy na trasu. Pro za 5–7 €/mes (Stripe Payment Links): viac trás/kalendárov, push, prioritné vlastné trasy (fronta); Free = top trasy. Až potom zvážiť award (seats.aero) – najprv právna odpoveď na komerčné použitie.

**Odhady cieľov:** 60 dní: 300+ organických klikov/mes, 50+ email odberov; 90 dní: 10+ platiacich (≈ pokryje SerpApi Starter $25/mes). Sú to ciele, nie garancia.
