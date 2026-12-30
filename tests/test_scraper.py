"""Unit testy pre BizzRadar (stdlib unittest, bez siete)."""
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import scraper  # noqa: E402
import mailer  # noqa: E402


RAW_DEALS = [
    {
        "destination_id": "/m/0k02q",
        "name": "São Vicente",
        "country": "Cape Verde",
        "price": 468,
        "average_price": 2022,
        "discount_percentage": 77,
        "outbound_date": "2027-09-21",
        "return_date": "2027-09-27",
        "departure_airport_code": "VIE",
        "arrival_airport_code": "VXE",
        "flight_duration": 350,
        "stops": 0,
        "airline": "Cabo Verde Airlines",
        "flight_link": "https://example.com/deal-1",
    },
    {
        "name": "Bangkok",
        "country": "Thailand",
        "price": 1290,
        "average_price": 2150,
        "discount_percentage": 40,
        "start_date": "2027-03-10",
        "end_date": "2027-03-21",
        "departure_airport_code": "BUD",
        "arrival_airport_code": "BKK",
        "flight_duration": 720,
        "stops": 1,
        "airline": "Turkish Airlines",
    },
    {
        "name": "Mníchov",
        "country": "Nemecko",
        "price": 200,
        "average_price": 400,
        "discount_percentage": 50,
        "outbound_date": "2027-02-10",
        "return_date": "2027-02-17",
        "departure_airport_code": "VIE",
        "arrival_airport_code": "MUC",
        "flight_duration": 90,
        "stops": 0,
    },
    {
        "name": "Miami",
        "country": "USA",
        "price": 5000,
        "average_price": 6000,
        "discount_percentage": 17,
        "outbound_date": "2027-02-10",
        "return_date": "2027-02-20",
        "departure_airport_code": "VIE",
        "arrival_airport_code": "MIA",
        "flight_duration": 600,
        "stops": 0,
    },
]


def test_cfg():
    cfg = scraper.load_config()
    # produkčný minimalistický režim má enrich vypnutý (rozpočet na denný watch); testy enrichu ho potrebujú
    cfg["budget"]["enrich_monthly"] = 45
    cfg["deals"]["enrich_per_run"] = 2
    return cfg


class NormalizeTests(unittest.TestCase):
    def test_live_shape(self):
        deal = scraper.normalize_deal(RAW_DEALS[0], "business", "2026-12-27T06:30:00Z")
        self.assertEqual(deal["origin"], "VIE")
        self.assertEqual(deal["destination"], "VXE")
        self.assertEqual(deal["price"], 468)
        self.assertEqual(deal["discount"], 77)
        self.assertEqual(deal["nights"], 6)
        self.assertEqual(deal["cabin"], "business")
        self.assertEqual(deal["link"], "https://example.com/deal-1")

    def test_docs_shape_with_start_end_dates(self):
        deal = scraper.normalize_deal(RAW_DEALS[1], "business", "2026-12-27T06:30:00Z")
        self.assertEqual(deal["out_date"], "2027-03-10")
        self.assertEqual(deal["ret_date"], "2027-03-21")
        self.assertEqual(deal["nights"], 11)
        self.assertIn("google.com/travel/flights/search?tfs=", deal["link"])

    def test_missing_price_returns_none(self):
        self.assertIsNone(scraper.normalize_deal({"departure_airport_code": "VIE"}, "business", "x"))


class ScoringTests(unittest.TestCase):
    def test_direct_with_big_discount_beats_weak_stops(self):
        good = {"price": 1000, "discount": 45, "stops": 0, "flight_minutes": 600}
        weak = {"price": 1400, "discount": 15, "stops": 2, "flight_minutes": 1500}
        self.assertGreater(scraper.score_deal(good), scraper.score_deal(weak))

    def test_history_bonus(self):
        deal = {"price": 1000, "discount": 30, "stops": 0, "flight_minutes": 600}
        self.assertGreater(scraper.score_deal(deal, 1500), scraper.score_deal(deal, None))
        self.assertLess(scraper.score_deal(deal, 800), scraper.score_deal(deal, None))

    def test_score_range(self):
        self.assertTrue(0 <= scraper.score_deal({"price": 100, "discount": 99, "stops": 0,
                                                  "flight_minutes": 60}, 500) <= 100)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = test_cfg()
        self.history = {}

    def test_filters_short_haul_and_expensive(self):
        deals = scraper.filter_deals(RAW_DEALS, self.cfg, self.history, {}, "2026-12-27T06:30:00Z")
        destinations = {d["destination"] for d in deals}
        self.assertIn("VXE", destinations)
        self.assertIn("BKK", destinations)
        self.assertNotIn("MUC", destinations)   # krátky let < 300 min
        self.assertNotIn("MIA", destinations)   # cena > 4000 aj zľava < 25 %

    def test_keeps_best_per_origin_destination(self):
        duplicate = dict(RAW_DEALS[0], price=520, discount_percentage=74)
        deals = scraper.filter_deals(RAW_DEALS + [duplicate], self.cfg, self.history, {}, "x")
        vxe = [d for d in deals if d["destination"] == "VXE"]
        self.assertEqual(len(vxe), 1)
        self.assertEqual(vxe[0]["price"], 468)

    def test_respects_origin_list(self):
        cfg = test_cfg()
        cfg["deals"]["origins"] = ["VIE"]
        deals = scraper.filter_deals(RAW_DEALS, cfg, self.history, {}, "x")
        self.assertTrue(all(d["origin"] == "VIE" for d in deals))


class HistoryTests(unittest.TestCase):
    def test_record_and_median(self):
        hist = {}
        for i, price in enumerate([1500, 1600, 1400]):
            scraper.record_history(hist, "VIE", "BKK", "business", price, "Bangkok",
                                   date(2026, 12, 20 + i))
        key = scraper.route_key("VIE", "BKK", "business")
        self.assertEqual(scraper.history_median(hist, key), 1500)
        self.assertEqual(len(hist[key]["points"]), 3)

    def test_same_day_keeps_minimum(self):
        hist = {}
        scraper.record_history(hist, "VIE", "BKK", "business", 1500, "Bangkok", date(2026, 12, 27))
        scraper.record_history(hist, "VIE", "BKK", "business", 1350, "Bangkok", date(2026, 12, 27))
        key = scraper.route_key("VIE", "BKK", "business")
        self.assertEqual(hist[key]["points"], [["2026-12-27", 1350]])

    def test_median_needs_three_points(self):
        hist = {}
        scraper.record_history(hist, "VIE", "BKK", "business", 1500, "Bangkok", date(2026, 12, 27))
        key = scraper.route_key("VIE", "BKK", "business")
        self.assertIsNone(scraper.history_median(hist, key))


class WatchDatesTests(unittest.TestCase):
    def test_sample_dates_properties(self):
        route = {"months_ahead": [2, 4], "weekday": 2, "trip_nights": [10, 14]}
        picks = scraper.sample_dates(route, date(2026, 12, 27))
        self.assertEqual(len(picks), 2)
        for dep, ret in picks:
            d = date.fromisoformat(dep)
            self.assertEqual(d.weekday(), 2)  # streda
            self.assertGreater(d, date(2027, 1, 10))
            nights = (date.fromisoformat(ret) - d).days
            self.assertGreaterEqual(nights, 10)
            self.assertLessEqual(nights, 14)

    def test_sample_dates_rotate_across_weeks(self):
        route = {"months_ahead": [2, 4], "weekday": 2, "trip_nights": [10, 14]}
        seen = set()
        for day in (4, 11, 18, 25):
            picks = scraper.sample_dates(route, date(2027, 1, day))
            seen.update(p[0] for p in picks)
        self.assertGreaterEqual(len(seen), 3)  # v priebehu 4 týždňov aspoň 3 rôzne dátumy

    def test_skips_too_soon(self):
        route = {"months_ahead": [0], "weekday": 2, "trip_nights": [7, 7]}
        self.assertEqual(scraper.sample_dates(route, date(2026, 12, 27)), [])

    def test_google_flights_link_business_tfs(self):
        link = scraper.google_flights_link("VIE", "BKK", "2027-03-10", "2027-03-22")
        self.assertIn("/travel/flights/search?tfs=", link)
        self.assertIn("curr=EUR", link)

    def test_tfs_matches_fast_flights_vector(self):
        # referenčné vektory z fast-flights (business, 1 adult)
        self.assertEqual(
            scraper.google_flights_tfs("VIE", "BKK", "2027-03-10", "2027-03-20"),
            "GhoSCjIwMjctMDMtMTBqBRIDVklFcgUSA0JLSxoaEgoyMDI3LTAzLTIwagUSA0JLS3IFEgNWSUVCAQFIA5gBAQ==")
        self.assertEqual(
            scraper.google_flights_tfs("BUD", "DPS", "2027-09-14"),
            "GhoSCjIwMjctMDktMTRqBRIDQlVEcgUSA0RQU0IBAUgDmAEC")

    def test_tfs_contains_business_and_dates(self):
        import base64
        raw = base64.b64decode(scraper.google_flights_tfs("VIE", "JFK", "2027-05-12", "2027-05-18"))
        self.assertIn(b"2027-05-12", raw)
        self.assertIn(b"2027-05-18", raw)
        self.assertIn(b"\x48\x03", raw)          # seat = business
        self.assertIn(b"\x42\x01\x01", raw)      # 1 adult
        self.assertTrue(raw.endswith(b"\x98\x01\x01"))  # round trip

    def test_link_without_dates_falls_back_to_q(self):
        link = scraper.google_flights_link("VIE", "SIN")
        self.assertIn("google.com/travel/flights?q=", link)


class AlertTests(unittest.TestCase):
    def item(self, price=1290, out="2027-03-10"):
        return {"kind": "deal", "origin": "VIE", "destination": "BKK", "cabin": "business",
                "price": price, "out_date": out, "ret_date": "2027-03-22"}

    def test_duplicate_is_suppressed(self):
        state = {}
        now = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
        self.assertTrue(scraper.should_alert(self.item(), state, now))
        scraper.mark_alerted([self.item()], state, now)
        self.assertFalse(scraper.should_alert(self.item(), state, now))

    def test_cooldown_blocks_small_drop(self):
        state = {}
        now = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
        scraper.mark_alerted([self.item(1300)], state, now)
        self.assertFalse(scraper.should_alert(self.item(1250), state, now))  # -3,8 %

    def test_big_drop_passes_cooldown(self):
        state = {}
        now = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
        scraper.mark_alerted([self.item(1300)], state, now)
        self.assertTrue(scraper.should_alert(self.item(1050), state, now))  # -19 %

    def test_after_cooldown_passes_new_offer(self):
        state = {}
        start = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
        scraper.mark_alerted([self.item()], state, start)
        later = datetime(2027, 1, 5, 6, 30, tzinfo=timezone.utc)
        self.assertTrue(scraper.should_alert(self.item(out="2027-04-14"), state, later))

    def test_new_offer_within_cooldown_is_suppressed(self):
        state = {}
        start = datetime(2026, 12, 27, 6, 30, tzinfo=timezone.utc)
        scraper.mark_alerted([self.item()], state, start)
        soon = datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc)
        self.assertFalse(scraper.should_alert(self.item(out="2027-04-14"), state, soon))


class OptionPriceTests(unittest.TestCase):
    def test_picks_cheapest_across_best_and_other(self):
        data = {
            "best_flights": [{"price": 1500, "total_duration": 700, "flights": [{"airline": "A"}]}],
            "other_flights": [{"price": 1200, "total_duration": 900, "flights": [{"airline": "B"}]}],
        }
        price, option = scraper._option_price(data)
        self.assertEqual(price, 1200)
        self.assertEqual(option["total_duration"], 900)

    def test_no_results(self):
        self.assertEqual(scraper._option_price({"best_flights": [], "other_flights": []}), (None, None))


class DigestTests(unittest.TestCase):
    def test_build_digest(self):
        cfg = test_cfg()
        item = {
            "kind": "deal", "city": "Bangkok", "country": "Thailand", "origin": "VIE",
            "destination": "BKK", "price": 1290, "avg_price": 2150, "discount": 40,
            "airline": "Turkish Airlines", "stops": 1, "nights": 11,
            "out_date": "2027-03-10", "ret_date": "2027-03-21",
            "link": "https://example.com/deal", "score": 78, "cabin": "business",
        }
        payload = {"updated_at": "2026-12-27T06:30:00Z"}
        subject, html_body, text_body = mailer.build_digest([item], payload, cfg)
        self.assertIn("1 nová ponuka", subject)
        self.assertIn("Bangkok", html_body)
        self.assertIn("1\u202f290", html_body)
        self.assertIn("−40", html_body)
        self.assertIn("https://example.com/deal", text_body)

    def test_not_configured_returns_false(self):
        import os
        for key in ("RESEND_API_KEY", "GMAIL_USER", "GMAIL_APP_PASSWORD", "EMAIL_TO"):
            os.environ.pop(key, None)
        cfg = test_cfg()
        cfg["notifications"]["email"] = ""
        result = mailer.send_digest([], {"updated_at": ""}, cfg)
        self.assertFalse(result["ok"])


DETAIL_DATA = {
    "best_flights": [
        {
            "price": 1290,
            "total_duration": 900,
            "flights": [
                {"airline": "Turkish Airlines", "flight_number": "TK 1881", "airplane": "Airbus A321neo",
                 "departure_airport": {"id": "VIE", "name": "Vienna International Airport", "time": "2027-03-10 10:20"},
                 "arrival_airport": {"id": "IST", "name": "Istanbul Airport", "time": "2027-03-10 14:45"},
                 "duration": 145, "travel_class": "Business"},
                {"airline": "Turkish Airlines", "flight_number": "TK 64", "airplane": "Boeing 777-300ER",
                 "departure_airport": {"id": "IST", "name": "Istanbul Airport", "time": "2027-03-10 17:00"},
                 "arrival_airport": {"id": "BKK", "name": "Suvarnabhumi Airport", "time": "2027-03-11 08:30"},
                 "duration": 600, "travel_class": "Business"},
            ],
            "layovers": [{"id": "IST", "name": "Istanbul Airport", "duration": 135, "overnight": False}],
            "carbon_emissions": {"this_flight": 950000},
        }
    ],
    "other_flights": [
        {"price": 1500, "total_duration": 1200,
         "flights": [{"airline": "Other Air", "flight_number": "OA 1", "airplane": "Airbus A330",
                      "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 09:00"},
                      "arrival_airport": {"id": "BKK", "name": "Bangkok", "time": "2027-03-10 23:00"},
                      "duration": 800, "travel_class": "Business"}]},
    ],
}


class DetailTests(unittest.TestCase):
    def test_parse_option_detail(self):
        detail = scraper.parse_option_detail(DETAIL_DATA["best_flights"][0])
        self.assertEqual(detail["airlines"], ["Turkish Airlines"])
        self.assertEqual(detail["airline_label"], "Turkish Airlines")
        self.assertEqual(len(detail["segments"]), 2)
        self.assertEqual(detail["segments"][0]["airplane"], "Airbus A321neo")
        self.assertEqual(detail["segments"][1]["from"], "IST")
        self.assertEqual(detail["aircraft_summary"], "Airbus A321neo · Boeing 777-300ER")
        self.assertEqual(detail["layovers"][0]["id"], "IST")
        self.assertEqual(detail["layovers"][0]["duration"], 135)
        self.assertEqual(detail["carbon_kg"], 950)
        self.assertEqual(detail["total_duration"], 900)

    def test_pick_option_prefers_price_close_to_deal(self):
        price, option = scraper.pick_option(DETAIL_DATA, 1300)
        self.assertEqual(price, 1290)
        price, option = scraper.pick_option(DETAIL_DATA, 1450)
        self.assertEqual(price, 1500)

    def test_enrich_deals_caches_detail(self):
        from unittest import mock
        cfg = test_cfg()
        state = {}
        deals = [{"id": "deal:VIE:BKK:2027-03-10:2027-03-21:business", "origin": "VIE",
                  "destination": "BKK", "out_date": "2027-03-10", "ret_date": "2027-03-21",
                  "cabin": "business", "price": 1290}]
        with mock.patch.object(scraper, "serpapi_search", return_value=DETAIL_DATA) as m:
            done = scraper.enrich_deals(deals, cfg, state, date(2026, 12, 27), slots=1)
            self.assertEqual(done, 1)
            self.assertEqual(deals[0]["aircraft_summary"], "Airbus A321neo · Boeing 777-300ER")
            self.assertIn("segments", deals[0]["detail"])
            self.assertEqual(m.call_count, 1)
            # druhý beh = cache, žiadny nový request
            deals2 = [dict(deals[0])]
            deals2[0].pop("detail", None)
            deals2[0].pop("aircraft_summary", None)
            done2 = scraper.enrich_deals(deals2, cfg, state, date(2026, 12, 28), slots=1)
            self.assertEqual(done2, 0)
            self.assertEqual(m.call_count, 1)
            self.assertEqual(deals2[0]["aircraft_summary"], "Airbus A321neo · Boeing 777-300ER")

    def test_enrich_labels_mixed_airlines(self):
        from unittest import mock
        cfg = test_cfg()
        state = {}
        mixed = {"best_flights": [{"price": 1592, "total_duration": 900, "flights": [
            {"airline": "Austrian", "flight_number": "OS 71", "airplane": "Airbus A320neo",
             "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-02-10 10:20"},
             "arrival_airport": {"id": "CAI", "name": "Cairo", "time": "2027-02-10 14:45"},
             "duration": 200, "travel_class": "Business"},
            {"airline": "EgyptAir", "flight_number": "MS 910", "airplane": "Boeing 737MAX 8 Passenger",
             "departure_airport": {"id": "CAI", "name": "Cairo", "time": "2027-02-10 17:00"},
             "arrival_airport": {"id": "DXB", "name": "Dubai", "time": "2027-02-10 21:30"},
             "duration": 210, "travel_class": "Business"},
        ]}], "other_flights": []}
        deals = [{"id": "deal:VIE:DXB:2027-02-10:2027-02-18:business", "origin": "VIE",
                  "destination": "DXB", "out_date": "2027-02-10", "ret_date": "2027-02-18",
                  "cabin": "business", "price": 1592, "airline": "Austrian"}]
        with mock.patch.object(scraper, "serpapi_search", return_value=mixed):
            scraper.enrich_deals(deals, cfg, state, date(2026, 12, 27), slots=1)
        self.assertEqual(deals[0]["airline"], "Austrian + EgyptAir")
        self.assertTrue(deals[0]["mixed_airlines"])
        self.assertEqual(deals[0]["airlines"], ["Austrian", "EgyptAir"])
        self.assertEqual(deals[0]["airline_main"], "Austrian")

    def test_enrich_respects_monthly_cap(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["budget"]["enrich_monthly"] = 0
        state = {}
        deals = [{"id": "deal:VIE:BKK:2027-03-10:2027-03-21:business", "origin": "VIE",
                  "destination": "BKK", "out_date": "2027-03-10", "ret_date": "2027-03-21",
                  "cabin": "business", "price": 1290}]
        with mock.patch.object(scraper, "serpapi_search") as m:
            done = scraper.enrich_deals(deals, cfg, state, date(2026, 12, 27), slots=1)
            self.assertEqual(done, 0)
            m.assert_not_called()

    def test_prune_enrichment_keeps_only_current_deals(self):
        state = {"enrichment": {"a": {"detail": {"fetched_at": "2026-12-27T06:00:00Z"}},
                                "b": {"detail": {"fetched_at": "2026-12-27T06:00:00Z"}}}}
        scraper.prune_enrichment(state, [{"id": "a"}])
        self.assertEqual(list(state["enrichment"].keys()), ["a"])


class PlannerTests(unittest.TestCase):
    def test_free_budget_rotates_by_slot(self):
        cfg = test_cfg()
        cfg["budget"]["monthly_requests"] = 150  # tesný rozpočet → 1 letisko na beh
        cfg["deals"]["runs_per_day"] = 3
        cfg["deals"].pop("max_origins_per_run", None)
        cfg["watchlist_days"] = []  # izolovane testujeme len slotovú rotáciu deals
        today = date(2027, 1, 4)
        state = {}
        got = {}
        for hour in (6, 12, 18):
            now = datetime(2027, 1, 4, hour, 30, tzinfo=timezone.utc)
            got[hour] = scraper.plan_deal_origins(cfg, state, today, now=now)
        self.assertEqual(got[6], ["VIE"])
        self.assertEqual(got[12], ["BUD"])
        self.assertEqual(got[18], ["PRG"])

    def test_single_daily_run_rotates_by_day_and_caps(self):
        cfg = test_cfg()
        cfg["deals"]["runs_per_day"] = 1
        state = {}
        picks = [scraper.plan_deal_origins(cfg, state, date(2027, 1, 1 + i))[0]
                 for i in range(3)]
        self.assertEqual(len(picks), 3)
        self.assertEqual(sorted(picks), ["BUD", "PRG", "VIE"])
        # aj s veľkým rozpočtom je strop 1 letisko na beh
        cfg2 = test_cfg()
        cfg2["budget"]["monthly_requests"] = 950
        self.assertEqual(len(scraper.plan_deal_origins(cfg2, {}, date(2027, 1, 1))), 1)

    def test_two_daily_runs_rotate_across_origins(self):
        cfg = test_cfg()  # runs_per_day: 2, max_origins_per_run: 1
        state = {}
        picks = []
        for day in (1, 2, 3):
            for hour in (6, 18):
                now = datetime(2027, 1, day, hour, 30, tzinfo=timezone.utc)
                p = scraper.plan_deal_origins(cfg, state, date(2027, 1, day), now=now)
                self.assertEqual(len(p), 1)
                picks.append(p[0])
        self.assertEqual(sorted(set(picks[:3])), ["BUD", "PRG", "VIE"])
        self.assertEqual(sorted(picks), ["BUD", "BUD", "PRG", "PRG", "VIE", "VIE"])

    def test_watch_day_ok_every_two_weeks(self):
        cfg = test_cfg()  # produkčne: watch každý deň (watch_every_n_weeks: 1)
        self.assertTrue(scraper.watch_day_ok(date(2027, 1, 4), cfg))
        self.assertTrue(scraper.watch_day_ok(date(2027, 1, 5), cfg))
        self.assertTrue(scraper.watch_day_ok(date(2027, 1, 11), cfg))
        cfg2 = test_cfg()
        cfg2.update({"watchlist_days": [0], "watch_every_n_weeks": 2, "watch_week_parity": 1})
        self.assertTrue(scraper.watch_day_ok(date(2027, 1, 4), cfg2))    # ISO week 1
        self.assertFalse(scraper.watch_day_ok(date(2027, 1, 11), cfg2))  # ISO week 2
        self.assertTrue(scraper.watch_day_ok(date(2027, 1, 18), cfg2))   # ISO week 3
        self.assertFalse(scraper.watch_day_ok(date(2027, 1, 5), cfg2))   # utorok

    def test_budget_never_exceeds_cap(self):
        cfg = test_cfg()
        state = {"usage": {"month": "2027-01", "requests": 220}}
        plan = scraper.plan_deal_origins(cfg, state, date(2027, 1, 10),
                                         now=datetime(2027, 1, 10, 6, 30, tzinfo=timezone.utc))
        self.assertEqual(plan, [])

    def test_large_budget_returns_all_origins(self):
        cfg = test_cfg()
        cfg["budget"]["monthly_requests"] = 950
        cfg["deals"]["runs_per_day"] = 3
        cfg["deals"].pop("max_origins_per_run", None)
        state = {}
        picked = scraper.plan_deal_origins(cfg, state, date(2027, 1, 1))
        self.assertEqual(picked, [str(o).upper() for o in cfg["deals"]["origins"]])
        self.assertNotIn("deal_cursor", state)

    def test_watch_reserve_counts_remaining_watch_days(self):
        cfg = test_cfg()
        reserve_start = scraper.watch_reserve_requests(cfg, date(2027, 1, 1))
        reserve_end = scraper.watch_reserve_requests(cfg, date(2027, 1, 29))
        self.assertEqual(reserve_start, 186)  # 6 trás × 1 req × 31 dní (denná kontrola ceny)
        self.assertGreater(reserve_start, reserve_end)
        self.assertEqual(reserve_end, 18)     # 29.–31. 1. = 3 dni × 6 trás


class WatchIssueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys as _sys
        _sys.path.insert(0, str(ROOT / "scripts"))
        import watchlist_from_issue as wfi
        cls.wfi = wfi
        cls.airports = wfi.load_airports()
        cls.aliases = wfi.load_aliases()

    def test_parse_body(self):
        parsed = self.wfi.parse_body("**origin:** VIE\n- destination: DPS\nlabel: Bali\n"
                                     "max_price: 1600\ntrip_nights: 10,14\nneznáme: x")
        self.assertEqual(parsed["origin"], "VIE")
        self.assertEqual(parsed["destination"], "DPS")
        self.assertEqual(parsed["max_price"], "1600")
        self.assertNotIn("neznáme", parsed)

    def test_lookup_alias_and_code(self):
        a, _ = self.wfi.lookup_airport("bali", self.airports, self.aliases)
        self.assertEqual(a["iata"], "DPS")
        self.assertEqual(a["_label"], "Bali")
        a, _ = self.wfi.lookup_airport("tokio", self.airports, self.aliases)
        self.assertEqual(a["iata"], "HND")
        a, candidates = self.wfi.lookup_airport("DPS", self.airports, self.aliases)
        self.assertEqual(a["iata"], "DPS")
        self.assertEqual(len(candidates), 1)

    def test_lookup_ambiguous_city(self):
        a, candidates = self.wfi.lookup_airport("rome", self.airports, self.aliases)
        self.assertIsNone(a)
        self.assertGreater(len(candidates), 1)

    def test_add_route_ok(self):
        cfg = test_cfg()
        routes = []
        route, comment = self.wfi.add_route(
            {"origin": "VIE", "destination": "bali", "max_price": "1500", "trip_nights": "10,14"},
            cfg, routes, self.airports, self.aliases)
        self.assertIsNotNone(route)
        self.assertEqual(route["destination"], "DPS")
        self.assertEqual(route["label"], "Bali")
        self.assertEqual(route["max_price"], 1500)
        self.assertEqual(route["trip_nights"], [10, 14])
        self.assertIn("Pridané", comment)

    def test_add_route_duplicate_and_bad_origin(self):
        cfg = test_cfg()
        routes = [{"id": "vie-dps", "origin": "VIE", "destination": "DPS", "max_price": 1700}]
        route, comment = self.wfi.add_route(
            {"origin": "VIE", "destination": "DPS", "max_price": "1500"},
            cfg, routes, self.airports, self.aliases)
        self.assertIsNone(route)
        self.assertIn("už je na watchliste", comment)
        route, comment = self.wfi.add_route(
            {"origin": "XXX", "destination": "DPS"},
            cfg, routes, self.airports, self.aliases)
        self.assertIsNone(route)
        self.assertIn("Neznáme letisko odletu", comment)

    def test_remove_route(self):
        routes = [{"id": "vie-sin", "origin": "VIE", "destination": "SIN", "label": "Singapur", "max_price": 2000},
                  {"id": "vie-bkk", "origin": "VIE", "destination": "BKK", "label": "Bangkok", "max_price": 2000}]
        removed, comment = self.wfi.remove_route(
            {"remove": "VIE", "destination": "singapur"}, routes, self.airports, self.aliases)
        self.assertIsNotNone(removed)
        self.assertEqual(removed["id"], "vie-sin")
        self.assertEqual(len(routes), 1)
        self.assertIn("Odstránené", comment)

    def test_remove_route_not_found(self):
        routes = [{"id": "vie-bkk", "origin": "VIE", "destination": "BKK"}]
        removed, comment = self.wfi.remove_route(
            {"remove": "VIE", "destination": "DPS"}, routes, self.airports, self.aliases)
        self.assertIsNone(removed)
        self.assertIn("nenašiel", comment)

    def test_remove_route_missing_fields(self):
        removed, comment = self.wfi.remove_route(
            {"remove": "VIE"}, [], self.airports, self.aliases)
        self.assertIsNone(removed)
        self.assertIn("Chýba", comment)

    def test_add_route_any_origin(self):
        cfg = test_cfg()
        routes = []
        route, comment = self.wfi.add_route(
            {"origin": "ANY", "destination": "maledivy", "max_price": "2000"},
            cfg, routes, self.airports, self.aliases)
        self.assertIsNotNone(route)
        self.assertEqual(route["origin"], "ANY")
        self.assertEqual(route["destination"], "MLE")
        self.assertEqual(route["id"], "any-mle")
        self.assertIn("odkiaľkoľvek", comment)

    def test_remove_route_by_id_and_any(self):
        routes = [{"id": "any-dps", "origin": "ANY", "destination": "DPS", "label": "Bali"}]
        removed, _ = self.wfi.remove_route({"id": "any-dps"}, routes, self.airports, self.aliases)
        self.assertIsNotNone(removed)
        self.assertEqual(routes, [])
        routes = [{"id": "any-dps", "origin": "ANY", "destination": "DPS", "label": "Bali"}]
        removed, comment = self.wfi.remove_route(
            {"remove": "ANY", "destination": "bali"}, routes, self.airports, self.aliases)
        self.assertIsNotNone(removed)
        self.assertEqual(routes, [])

    def test_main_adds_and_removes_via_issue(self):
        import json
        import os
        import tempfile
        from pathlib import Path as _Path
        from unittest import mock
        cfg = test_cfg()
        with tempfile.TemporaryDirectory() as td:
            wl = _Path(td) / "watchlist.json"
            wl.write_text(json.dumps([]))
            env_add = {"ISSUE_TITLE": "[watchlist] kdekoľvek → Bali",
                       "ISSUE_BODY": "origin: ANY\ndestination: bali\nmax_price: 2000"}
            with mock.patch.object(self.wfi, "WATCHLIST_PATH", wl), \
                    mock.patch.object(self.wfi.scraper, "load_config", return_value=cfg), \
                    mock.patch.dict(os.environ, env_add):
                self.wfi.main()
            routes = json.loads(wl.read_text())
            self.assertEqual(len(routes), 1)
            self.assertEqual(routes[0]["origin"], "ANY")
            self.assertEqual(routes[0]["destination"], "DPS")
            env_rm = {"ISSUE_TITLE": "[watchlist-remove] ANY → DPS",
                      "ISSUE_BODY": "action: remove\nid: any-dps\ndestination: DPS"}
            with mock.patch.object(self.wfi, "WATCHLIST_PATH", wl), \
                    mock.patch.object(self.wfi.scraper, "load_config", return_value=cfg), \
                    mock.patch.dict(os.environ, env_rm):
                self.wfi.main()
            self.assertEqual(json.loads(wl.read_text()), [])


class PreferredAirlineTests(unittest.TestCase):
    def test_is_preferred_fuzzy(self):
        prefer = test_cfg()["deals"]["prefer_airlines"]
        self.assertTrue(scraper.is_preferred("Etihad", prefer))
        self.assertTrue(scraper.is_preferred(["Austrian", "EgyptAir"], prefer))
        self.assertFalse(scraper.is_preferred("Air China", prefer))
        self.assertFalse(scraper.is_preferred("", prefer))

    def test_preferred_airline_gets_bonus(self):
        cfg = test_cfg()
        raw = [
            {"name": "Bangkok", "country": "Thailand", "price": 1500, "average_price": 2000,
             "discount_percentage": 25, "outbound_date": "2027-03-10", "return_date": "2027-03-21",
             "departure_airport_code": "VIE", "arrival_airport_code": "BKK",
             "flight_duration": 700, "stops": 1, "airline": "Qatar Airways"},
            {"name": "Tokio", "country": "Japan", "price": 1500, "average_price": 2000,
             "discount_percentage": 25, "outbound_date": "2027-03-11", "return_date": "2027-03-22",
             "departure_airport_code": "VIE", "arrival_airport_code": "HND",
             "flight_duration": 700, "stops": 1, "airline": "Some Air"},
        ]
        deals = scraper.filter_deals(raw, cfg, {}, {}, "x")
        by_dest = {d["destination"]: d for d in deals}
        self.assertTrue(by_dest["BKK"]["preferred"])
        self.assertFalse(by_dest["HND"]["preferred"])
        self.assertEqual(by_dest["BKK"]["score"], min(100, by_dest["HND"]["score"] + 8))


class VerdictTests(unittest.TestCase):
    def test_buy_on_big_discount(self):
        v = scraper.verdict_for({"price": 1000, "avg_price": 2500})
        self.assertEqual(v["code"], "buy")
        self.assertIn("pod bežnou cenou", v["reason"])

    def test_wait_when_price_above_usual(self):
        v = scraper.verdict_for({"price": 950, "avg_price": 1000}, hist_median=900)
        self.assertEqual(v["code"], "wait")

    def test_watch_for_moderate_discount(self):
        v = scraper.verdict_for({"price": 1500, "avg_price": 2000})
        self.assertEqual(v["code"], "watch")

    def test_buy_below_typical_low(self):
        v = scraper.verdict_for({"price": 1600, "avg_price": 1800}, hist_median=1600, typical_low=1700)
        self.assertEqual(v["code"], "buy")


class MergeTests(unittest.TestCase):
    def test_merge_buckets_by_origin_and_score(self):
        cfg = test_cfg()
        buckets = {
            "VIE": {"deals": [{"id": "a", "origin": "VIE", "score": 60, "price": 900}]},
            "BUD": {"deals": [{"id": "b", "origin": "BUD", "score": 80, "price": 1100}]},
            "PRG": {"deals": []},
        }
        merged = scraper.merge_deal_buckets(cfg, buckets)
        self.assertEqual([d["id"] for d in merged], ["b", "a"])


WATCH_RESPONSE = {
    "best_flights": DETAIL_DATA["best_flights"],
    "other_flights": DETAIL_DATA["other_flights"],
    "price_insights": {"lowest_price": 1290, "price_level": "low",
                       "typical_price_range": [1800, 2400]},
}


class WatchDatesStateTests(unittest.TestCase):
    def test_price_only_watch_costs_one_request_and_keeps_booking(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "vie-bkk", "label": "Bangkok", "origin": "VIE",
                             "destination": "BKK", "cabin": "business", "max_price": 1450,
                             "trip_nights": [10, 14], "months_ahead": [2, 4], "weekday": 2}]
        resp = {"best_flights": [dict(DETAIL_DATA["best_flights"][0], departure_token="dep1")],
                "other_flights": [], "price_insights": {}}
        state = {"watch": {"vie-bkk": {"detail": {
            "segments": [], "baggage_prices": {"together": ["1 free carry-on"]},
            "baggage": {"together": {"personal": {"state": "unknown"},
                                     "carry_on": {"state": "included", "count": 1},
                                     "checked": {"state": "unknown"}}},
            "fare_options": [{"seller": "Turkish Airlines", "airline": True, "price": 1290}],
            "fare_brand": "Business Fly", "fetched_at": "2026-12-28T06:30:00Z"}}}}
        with mock.patch.object(scraper, "serpapi_search", return_value=resp) as m:
            scraper.fetch_watchlist(cfg, state, {}, date(2026, 12, 28), price_only=True)
            self.assertEqual(m.call_count, 1)  # žiadne departure_token/booking_token requesty
        row = state["watch"]["vie-bkk"]
        self.assertEqual(row["price"], 1290)
        self.assertTrue(row["detail"].get("booking_stale"))
        self.assertEqual(row["detail"]["fare_brand"], "Business Fly")
        self.assertEqual(row["detail"]["fare_options"][0]["seller"], "Turkish Airlines")
        self.assertIn("baggage", row["detail"])

    def test_fetch_watchlist_records_dates_and_verdict(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watch_samples_per_run"] = 0
        cfg["watchlist_days"] = [0]
        cfg["watchlist"] = [{"id": "vie-bkk", "label": "Bangkok", "origin": "VIE",
                             "destination": "BKK", "cabin": "business", "max_price": 1450,
                             "trip_nights": [10, 14], "months_ahead": [2, 4], "weekday": 2}]
        state, history = {}, {}
        with mock.patch.object(scraper, "serpapi_search", return_value=WATCH_RESPONSE):
            hits = scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        self.assertEqual(len(state["watch_dates"]["vie-bkk"]), 2)
        rows = scraper.watch_rows(cfg, state)
        self.assertEqual(len(rows[0]["dates"]), 2)
        prices = [d["price"] for d in rows[0]["dates"]]
        self.assertEqual(prices, sorted(prices))
        self.assertEqual(rows[0]["verdict"]["code"], "buy")  # 1290 ≤ typical_low 1800
        self.assertEqual(len(hits), 1)                        # 1290 ≤ prah 1450
        self.assertEqual(hits[0]["verdict"]["code"], "buy")
        self.assertIn("segments", rows[0]["detail"])
        self.assertIn("/travel/flights/search?tfs=", rows[0]["link"])  # business + dátumy, nie economy q=


class FirstClassTests(unittest.TestCase):
    def _raw(self, price=3100, avg=8000, disc=61, out="2027-03-10", ret="2027-03-20"):
        return {"departure_airport_code": "VIE", "arrival_airport_code": "DXB", "price": price,
                "average_price": avg, "discount_percentage": disc, "name": "Dubaj", "country": "UAE",
                "airline": "Qatar Airways", "stops": 1, "flight_duration": 600,
                "outbound_date": out, "return_date": ret}

    def test_first_class_classification(self):
        pure = scraper.classify_cabin_mix([
            {"travel_class": "First Class", "duration": 600},
            {"travel_class": "First Class", "duration": 120},
        ])
        self.assertEqual(pure["type"], "pure_first")
        mix = scraper.cabin_mix_from_detail({"segments": [
            {"travel_class": "First Class", "duration": 240},
            {"travel_class": "Business Class", "duration": 600},
        ]})
        self.assertEqual(mix["type"], "first_mix")
        self.assertTrue(mix["outbound_mixed"])
        self.assertEqual(mix["first_minutes"], 240)
        # First v návrate
        d = {"segments": [{"travel_class": "Business", "duration": 600}],
             "return_segments": [{"travel_class": "First", "duration": 400}]}
        m = scraper.cabin_mix_from_detail(d)
        self.assertEqual(m["type"], "first_mix")
        self.assertTrue(m["return_mixed"])
        self.assertFalse(m["outbound_mixed"])

    def test_first_deal_filters_price_and_discount(self):
        cfg = test_cfg()
        cfg["deals"]["first_class"] = {"enabled": True, "max_price": 3300, "min_discount": 20}
        ok = scraper.filter_deals([self._raw(price=3100, avg=8000, disc=61)], cfg, {}, {},
                                  "2026-12-30T06:30:00Z", today=date(2026, 12, 30), cabins=["first"])
        self.assertEqual(len(ok), 1)
        self.assertEqual(ok[0]["cabin"], "first")
        self.assertEqual(ok[0]["price"], 3100)
        # 3500 € > strop 3300 pre first
        too_expensive = scraper.filter_deals([self._raw(price=3500, avg=8000, disc=56)], cfg, {}, {},
                                             "2026-12-30T06:30:00Z", today=date(2026, 12, 30), cabins=["first"])
        self.assertEqual(too_expensive, [])
        # malá zľava (<20 %) pre first
        low_disc = scraper.filter_deals([self._raw(price=3100, avg=3500, disc=11)], cfg, {}, {},
                                        "2026-12-30T06:30:00Z", today=date(2026, 12, 30), cabins=["first"])
        self.assertEqual(low_disc, [])

    def test_deal_cabin_rotation(self):
        cfg = test_cfg()
        cfg["deals"]["runs_per_day"] = 2
        cfg["deals"]["first_class"] = {"enabled": True, "every_n_runs": 3}
        from datetime import datetime, timezone
        seq = []
        for day in (1, 2, 3):
            for hour in (6, 18):
                seq.append(scraper.deal_cabin_for_run(cfg, date(2027, 1, day),
                                                      datetime(2027, 1, day, hour, 30, tzinfo=timezone.utc)))
        self.assertEqual(seq.count("first"), 2)   # 1/3 behov (6 behov → 2 first)
        self.assertEqual(seq.count("business"), 4)

    def test_fetch_deals_first_uses_travel_class_4(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["deals"]["first_class"] = {"enabled": True, "max_price": 3300, "min_discount": 20}
        state = {}
        with mock.patch.object(scraper, "serpapi_search", return_value={"deals": [self._raw()]}) as m:
            deals = scraper.fetch_deals(cfg, state, {}, date(2026, 12, 30), origins=["VIE"], cabin="first")
        params = m.call_args[0][0]
        self.assertEqual(params["travel_class"], 4)
        self.assertEqual(params["engine"], "google_flights_deals")
        self.assertEqual(m.call_count, 1)
        self.assertEqual(len(deals), 1)
        self.assertEqual(deals[0]["cabin"], "first")

    def test_merge_buckets_preserves_business_and_first(self):
        cfg = test_cfg()
        buckets = {
            "VIE|business": {"origin": "VIE", "cabin": "business", "deals": [
                {"out_date": "2027-03-10", "ret_date": "2027-03-20", "score": 60, "price": 1500, "cabin": "business"}]},
            "VIE|first": {"origin": "VIE", "cabin": "first", "deals": [
                {"out_date": "2027-03-10", "ret_date": "2027-03-20", "score": 70, "price": 3100, "cabin": "first"}]},
        }
        merged = scraper.merge_deal_buckets(cfg, buckets, date(2026, 12, 30))
        self.assertEqual({d["cabin"] for d in merged}, {"business", "first"})
        self.assertEqual(len(merged), 2)


class DailyFreshPlanTests(unittest.TestCase):
    def test_month_budget_and_days(self):
        cfg = test_cfg()
        cfg["budget"]["monthly_requests"] = 245
        cfg["budget"]["enrich_monthly"] = 24
        cfg["deals"]["first_class"]["enabled"] = True
        self.assertEqual(scraper.deal_monthly_budget(cfg, date(2027, 1, 1)), 35)
        self.assertEqual(scraper.first_class_days_in_month(cfg, date(2027, 1, 1)), {4, 12, 19, 27})
        enrich_days = [d for d in range(1, 32) if scraper.enrich_slot_today(cfg, date(2027, 1, d))]
        self.assertEqual(enrich_days, [2, 6, 10, 14, 17, 21, 25, 29])

    def test_daily_business_every_day_plus_first_and_stays_in_cap(self):
        from datetime import timedelta
        cfg = test_cfg()
        cfg["budget"]["monthly_requests"] = 245
        cfg["budget"]["enrich_monthly"] = 24
        cfg["deals"]["first_class"]["enabled"] = True
        state = {}
        business = first = 0
        business_days = set()
        today = date(2027, 1, 1)
        while today <= date(2027, 1, 31):
            morning = datetime(today.year, today.month, today.day, 6, 30, tzinfo=timezone.utc)
            cab, origins = scraper.plan_deal_run(cfg, state, today, morning)
            if cab:
                self.assertEqual(len(origins), 1)
                scraper._usage(state, today)["requests"] += 1
                if cab == "business":
                    business += 1
                    business_days.add(today.day)
                else:
                    first += 1
            # watch 6 requestov
            scraper._usage(state, today)["requests"] += 6
            state["watch_last_run_date"] = today.isoformat()
            if scraper.enrich_slot_today(cfg, today):
                eu = state.setdefault("enrich_usage", {})
                if eu.get("month") != "2027-01":
                    eu.clear(); eu["month"] = "2027-01"; eu["requests"] = 0
                eu["requests"] = eu.get("requests", 0) + 3
                scraper._usage(state, today)["requests"] += 3
            evening = datetime(today.year, today.month, today.day, 18, 30, tzinfo=timezone.utc)
            cab, origins = scraper.plan_deal_run(cfg, state, today, evening)
            if cab:
                scraper._usage(state, today)["requests"] += 1
                if cab == "business":
                    business += 1; business_days.add(today.day)
                else:
                    first += 1
            today += timedelta(days=1)
        self.assertEqual(len(business_days), 31)   # business deals čerstvé každý deň
        self.assertEqual(business, 31)
        self.assertEqual(first, 4)
        self.assertEqual(state["usage"]["requests"], 245)

    def test_first_disabled_means_business_only_daily(self):
        from datetime import timedelta
        cfg = test_cfg()
        cfg["budget"]["monthly_requests"] = 245
        cfg["budget"]["enrich_monthly"] = 24
        cfg["deals"]["first_class"]["enabled"] = False
        state = {}
        self.assertEqual(scraper.first_class_days_in_month(cfg, date(2027, 1, 1)), set())
        cab, origins = scraper.plan_deal_run(cfg, state, date(2027, 1, 4),
                                             datetime(2027, 1, 4, 18, 30, tzinfo=timezone.utc))
        self.assertIsNone(cab)
        self.assertEqual(origins, [])
        # produkčný stav: business 1× každý deň, žiadne First calls
        business = 0
        today = date(2027, 1, 1)
        while today <= date(2027, 1, 31):
            for hour in (6, 18):
                cab, _ = scraper.plan_deal_run(cfg, state, today, datetime(2027, 1, today.day, hour, 30, tzinfo=timezone.utc))
                if cab == "business":
                    business += 1
                    scraper._usage(state, today)["requests"] += 1
                self.assertNotEqual(cab, "first")
            scraper._usage(state, today)["requests"] += 6
            state["watch_last_run_date"] = today.isoformat()
            today += timedelta(days=1)
        self.assertEqual(business, 31)


class DealValidityTests(unittest.TestCase):
    def _raw(self, out="2026-12-30", ret="2027-01-05"):
        return {"departure_airport_code": "VIE", "arrival_airport_code": "VXE", "price": 468,
                "average_price": 2000, "discount_percentage": 77, "name": "VXE", "country": "",
                "airline": "Austrian Airlines", "stops": 0, "flight_duration": 400,
                "outbound_date": out, "return_date": ret}

    def test_departure_today_or_past_is_invalid(self):
        cfg = test_cfg()
        self.assertFalse(scraper.deal_is_valid({"out_date": "2026-12-30", "ret_date": "2027-01-05"}, date(2026, 12, 30), cfg))
        self.assertFalse(scraper.deal_is_valid({"out_date": "2026-12-29", "ret_date": "2027-01-05"}, date(2026, 12, 30), cfg))
        self.assertTrue(scraper.deal_is_valid({"out_date": "2026-12-31", "ret_date": "2027-01-05"}, date(2026, 12, 30), cfg))
        self.assertFalse(scraper.deal_is_valid({"out_date": "2027-01-05", "ret_date": "2027-01-05"}, date(2026, 12, 30), cfg))

    def test_filter_deals_drops_today_departure(self):
        cfg = test_cfg()
        debug = {}
        res = scraper.filter_deals([self._raw()], cfg, {}, {}, "2026-12-30T06:30:00Z",
                                   debug=debug, today=date(2026, 12, 30))
        self.assertEqual(res, [])
        self.assertEqual(debug.get("departs_too_soon"), 1)
        res2 = scraper.filter_deals([self._raw("2027-02-10", "2027-02-20")], cfg, {}, {},
                                    "2026-12-30T06:30:00Z", today=date(2026, 12, 30))
        self.assertEqual(len(res2), 1)

    def test_merge_deal_buckets_prunes_expired(self):
        cfg = test_cfg()
        buckets = {"VIE": {"deals": [
            {"out_date": "2026-12-29", "ret_date": "2027-01-05", "score": 80, "price": 1000},
            {"out_date": "2027-02-10", "ret_date": "2027-02-20", "score": 70, "price": 1200},
        ]}}
        merged = scraper.merge_deal_buckets(cfg, buckets, date(2026, 12, 30))
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["out_date"], "2027-02-10")

    def test_watch_rows_filters_past_dates(self):
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "vie-bkk", "label": "Bangkok", "origin": "VIE", "destination": "BKK",
                             "cabin": "business", "max_price": 2000}]
        state = {"watch": {"vie-bkk": {"price": 2000, "out_date": "2027-02-10", "ret_date": "2027-02-20",
                                       "detail": {}, "checked_at": "2026-12-30T06:30:00Z"}},
                 "watch_dates": {"vie-bkk": {
                     "2026-12-29": {"out_date": "2026-12-29", "ret_date": "2027-01-08", "price": 1500, "at": "2026-12-29T06:30:00Z"},
                     "2027-02-10": {"out_date": "2027-02-10", "ret_date": "2027-02-20", "price": 2000, "at": "2026-12-30T06:30:00Z"},
                 }}}
        rows = scraper.watch_rows(cfg, state, date(2026, 12, 30))
        self.assertEqual([d["out_date"] for d in rows[0]["dates"]], ["2027-02-10"])


class WatchVariantTests(unittest.TestCase):
    @staticmethod
    def _resp(price, frm, to, cls="Business"):
        return {"best_flights": [{
            "price": price, "total_duration": 300,
            "flights": [{
                "airline": "Turkish Airlines", "flight_number": "TK 1", "airplane": "Airbus A321neo",
                "departure_airport": {"id": frm, "name": frm, "time": "2027-03-10 10:20"},
                "arrival_airport": {"id": to, "name": to, "time": "2027-03-10 14:45"},
                "duration": 300, "travel_class": cls,
            }],
        }], "other_flights": [], "price_insights": {}}

    def _cfg_route(self):
        cfg = test_cfg()
        cfg["watch_variants"] = {"enabled": True, "days": {2: "business_ow", 4: "economy_return", 6: "premium_return"}}
        cfg["watch_samples_per_run"] = 1
        route = {"id": "vie-bkk", "label": "Bangkok", "origin": "VIE", "destination": "BKK",
                 "cabin": "business", "max_price": 1450, "trip_nights": [10, 14],
                 "months_ahead": [2], "weekday": 2}
        cfg["watchlist"] = [route]
        return cfg, route

    def test_variant_day_schedule(self):
        cfg, _ = self._cfg_route()
        self.assertIsNone(scraper.watch_variant_for_day(cfg, date(2027, 1, 4)))   # pondelok = roundtrip
        self.assertEqual(scraper.watch_variant_for_day(cfg, date(2027, 1, 6)), "business_ow")
        self.assertEqual(scraper.watch_variant_for_day(cfg, date(2027, 1, 8)), "economy_return")
        self.assertEqual(scraper.watch_variant_for_day(cfg, date(2027, 1, 10)), "premium_return")

    def test_week_of_variants_builds_combos_without_extra_requests(self):
        from unittest import mock
        cfg, route = self._cfg_route()
        dep, ret = scraper.sample_dates(route, date(2027, 1, 6))[0]
        state = {"watch": {"vie-bkk": {"price": 1990, "out_date": dep, "ret_date": ret,
                                       "detail": {}, "checked_at": "2027-01-06T06:30:00Z"}}}
        # streda – business one-way tam
        with mock.patch.object(scraper, "serpapi_search", return_value=self._resp(1200, "VIE", "BKK")) as m:
            scraper.fetch_watchlist(cfg, state, {}, date(2027, 1, 6), price_only=True)
        params = m.call_args[0][0]
        self.assertEqual(params["type"], 2)
        self.assertEqual(params["travel_class"], 3)
        self.assertEqual(params["departure_id"], "VIE")
        self.assertEqual(params["arrival_id"], "BKK")
        self.assertEqual(params["outbound_date"], dep)
        self.assertNotIn("return_date", params)
        self.assertEqual(m.call_count, 1)
        self.assertEqual(state["watch"]["vie-bkk"]["price"], 1990)  # hlavná cena sa nezmenila
        self.assertEqual(state["watch_variants"]["vie-bkk"]["business_ow"]["price"], 1200)
        self.assertNotIn("business_economy", state["watch_variants"]["vie-bkk"])

        # piatok – economy one-way späť → combo business + economy
        with mock.patch.object(scraper, "serpapi_search", return_value=self._resp(350, "BKK", "VIE", "Economy")) as m:
            scraper.fetch_watchlist(cfg, state, {}, date(2027, 1, 8), price_only=True)
        params = m.call_args[0][0]
        self.assertEqual(params["type"], 2)
        self.assertEqual(params["travel_class"], 1)
        self.assertEqual(params["departure_id"], "BKK")
        self.assertEqual(params["arrival_id"], "VIE")
        self.assertEqual(params["outbound_date"], ret)
        self.assertEqual(m.call_count, 1)
        v = state["watch_variants"]["vie-bkk"]
        self.assertEqual(v["business_economy"]["price"], 1550)
        self.assertEqual(v["business_economy"]["parts"], {"outbound": 1200, "return": 350})
        self.assertNotIn("business_premium", v)

        # nedeľa – premium economy one-way späť → combo business + premium
        with mock.patch.object(scraper, "serpapi_search", return_value=self._resp(480, "BKK", "VIE", "Premium economy")) as m:
            scraper.fetch_watchlist(cfg, state, {}, date(2027, 1, 10), price_only=True)
        params = m.call_args[0][0]
        self.assertEqual(params["travel_class"], 2)
        v = state["watch_variants"]["vie-bkk"]
        self.assertEqual(v["business_premium"]["price"], 1680)
        self.assertEqual(v["business_premium"]["links"]["outbound"], v["business_ow"]["link"])

        rows = scraper.watch_rows(cfg, state)
        variants = rows[0]["variants"]
        self.assertEqual(set(variants), {"business_ow", "business_economy", "business_premium"})
        self.assertEqual(variants["business_economy"]["price"], 1550)
        self.assertEqual(rows[0]["price"], 1990)

    def test_variants_hidden_when_dates_change_until_refreshed(self):
        cfg, route = self._cfg_route()
        dep, ret = scraper.sample_dates(route, date(2027, 1, 6))[0]
        state = {"watch": {"vie-bkk": {"price": 1990, "out_date": dep, "ret_date": ret, "detail": {}}}}
        from unittest import mock
        with mock.patch.object(scraper, "serpapi_search", return_value=self._resp(1200, "VIE", "BKK")):
            scraper.fetch_watchlist(cfg, state, {}, date(2027, 1, 6), price_only=True)
        self.assertIn("business_ow", scraper.watch_rows(cfg, state)[0]["variants"])
        # nový týždeň = nový pár dátumov → staré varianty sa nezobrazia
        state["watch"]["vie-bkk"]["out_date"] = "2027-05-12"
        state["watch"]["vie-bkk"]["ret_date"] = "2027-05-22"
        self.assertEqual(scraper.watch_rows(cfg, state)[0]["variants"], {})


class MixedAirlineWatchTests(unittest.TestCase):
    def test_watchlist_labels_mixed_airlines(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "any-dxb", "label": "Dubaj", "origin": "ANY", "destination": "DXB",
                             "cabin": "business", "max_price": 2000, "trip_nights": [4, 8],
                             "months_ahead": [2], "weekday": 2}]
        resp = {
            "best_flights": [{"price": 1592, "total_duration": 900, "flights": [
                {"airline": "Austrian", "flight_number": "OS 71", "airplane": "Airbus A320neo",
                 "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:20"},
                 "arrival_airport": {"id": "CAI", "name": "Cairo", "time": "2027-03-10 14:45"},
                 "duration": 200, "travel_class": "Business"},
                {"airline": "EgyptAir", "flight_number": "MS 910", "airplane": "Boeing 737MAX 8 Passenger",
                 "departure_airport": {"id": "CAI", "name": "Cairo", "time": "2027-03-10 17:00"},
                 "arrival_airport": {"id": "DXB", "name": "Dubai", "time": "2027-03-10 21:30"},
                 "duration": 210, "travel_class": "Business"}]}],
            "other_flights": [],
            "price_insights": {"typical_price_range": [1800, 2400], "price_level": "low"},
        }
        state, history = {}, {}
        with mock.patch.object(scraper, "serpapi_search", return_value=resp):
            hits = scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        self.assertEqual(hits[0]["airline"], "Austrian + EgyptAir")
        self.assertTrue(hits[0]["mixed_airlines"])
        self.assertEqual(hits[0]["airlines"], ["Austrian", "EgyptAir"])
        rows = scraper.watch_rows(cfg, state)
        self.assertEqual(rows[0]["airline"], "Austrian + EgyptAir")
        self.assertTrue(rows[0]["mixed_airlines"])
        self.assertEqual(rows[0]["airlines"], ["Austrian", "EgyptAir"])

    def test_watch_collects_airline_options(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["deals"]["prefer_airlines"] = ["Turkish Airlines"]
        cfg["watchlist"] = [{"id": "any-bkk", "label": "Bangkok", "origin": "ANY", "destination": "BKK",
                             "cabin": "business", "max_price": 2000, "trip_nights": [10, 14],
                             "months_ahead": [2], "weekday": 2}]
        state, history = {}, {}
        with mock.patch.object(scraper, "serpapi_search", return_value=WATCH_RESPONSE):
            scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        rows = scraper.watch_rows(cfg, state)
        opts = {o["airline"]: o for o in rows[0]["airline_options"]}
        self.assertEqual(opts["Turkish Airlines"]["price"], 1290)
        self.assertTrue(opts["Turkish Airlines"]["preferred"])
        self.assertEqual(opts["Other Air"]["price"], 1500)
        self.assertEqual(opts["Other Air"]["stops"], 0)
        self.assertFalse(opts["Other Air"]["preferred"])

    def test_prefers_single_preferred_airline_within_premium(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "any-dxb", "label": "Dubaj", "origin": "ANY", "destination": "DXB",
                             "cabin": "business", "max_price": 2000, "trip_nights": [4, 8],
                             "months_ahead": [2], "weekday": 2}]
        mixed_opt = {"price": 1592, "total_duration": 900, "flights": [
            {"airline": "Austrian", "flight_number": "OS 71", "airplane": "Airbus A320neo",
             "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:20"},
             "arrival_airport": {"id": "CAI", "name": "Cairo", "time": "2027-03-10 14:45"},
             "duration": 200, "travel_class": "Business"},
            {"airline": "EgyptAir", "flight_number": "MS 910", "airplane": "Boeing 737MAX 8 Passenger",
             "departure_airport": {"id": "CAI", "name": "Cairo", "time": "2027-03-10 17:00"},
             "arrival_airport": {"id": "DXB", "name": "Dubai", "time": "2027-03-10 21:30"},
             "duration": 210, "travel_class": "Business"}]}
        turkish_opt = {"price": 1598, "total_duration": 700, "flights": [
            {"airline": "Turkish Airlines", "flight_number": "TK 1", "airplane": "Airbus A321neo",
             "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:00"},
             "arrival_airport": {"id": "IST", "name": "Istanbul", "time": "2027-03-10 13:00"},
             "duration": 140, "travel_class": "Business"},
            {"airline": "Turkish Airlines", "flight_number": "TK 2", "airplane": "Boeing 777-300ER",
             "departure_airport": {"id": "IST", "name": "Istanbul", "time": "2027-03-10 15:00"},
             "arrival_airport": {"id": "DXB", "name": "Dubai", "time": "2027-03-10 20:00"},
             "duration": 260, "travel_class": "Business"}]}
        resp = {"best_flights": [mixed_opt], "other_flights": [turkish_opt],
                "price_insights": {"typical_price_range": [1800, 2400], "price_level": "low"}}
        state, history = {}, {}
        with mock.patch.object(scraper, "serpapi_search", return_value=resp):
            hits = scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        self.assertEqual(hits[0]["airline"], "Turkish Airlines")
        self.assertEqual(hits[0]["price"], 1598)
        self.assertTrue(hits[0]["picked_preferred"])
        self.assertEqual(hits[0]["cheapest_airline"], "Austrian + EgyptAir")
        self.assertEqual(hits[0]["cheapest_price"], 1592)
        rows = scraper.watch_rows(cfg, state)
        self.assertTrue(rows[0]["picked_preferred"])
        self.assertEqual(rows[0]["cheapest_price"], 1592)

    def test_over_premium_keeps_cheapest(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "any-jfk", "label": "New York", "origin": "ANY", "destination": "JFK",
                             "cabin": "business", "max_price": 2000, "trip_nights": [4, 8],
                             "months_ahead": [2], "weekday": 2}]
        cheap_opt = {"price": 2000, "total_duration": 900, "flights": [
            {"airline": "Air Serbia", "flight_number": "JU 500", "airplane": "Airbus A330",
             "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:00"},
             "arrival_airport": {"id": "JFK", "name": "New York", "time": "2027-03-10 20:00"},
             "duration": 600, "travel_class": "Business"}]}
        pref_opt = {"price": 2500, "total_duration": 900, "flights": [
            {"airline": "Turkish Airlines", "flight_number": "TK 3", "airplane": "Boeing 777-300ER",
             "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:00"},
             "arrival_airport": {"id": "JFK", "name": "New York", "time": "2027-03-10 20:00"},
             "duration": 600, "travel_class": "Business"}]}
        resp = {"best_flights": [cheap_opt], "other_flights": [pref_opt],
                "price_insights": {"typical_price_range": [2500, 3200], "price_level": "high"}}
        state, history = {}, {}
        with mock.patch.object(scraper, "serpapi_search", return_value=resp):
            hits = scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        self.assertEqual(hits[0]["airline"], "Air Serbia")
        self.assertFalse(hits[0]["picked_preferred"])
        self.assertEqual(hits[0]["cheapest_price"], 2000)

    def test_join_airlines(self):
        self.assertEqual(scraper.join_airlines([]), "")
        self.assertEqual(scraper.join_airlines(["Lufthansa"]), "Lufthansa")
        self.assertEqual(scraper.join_airlines(["Austrian", "EgyptAir"]), "Austrian + EgyptAir")
        self.assertEqual(scraper.join_airlines(["A", "B", "C", "D"]), "A + B + C +1")


class WatchAnyOriginTests(unittest.TestCase):
    def test_any_origin_uses_all_airports_and_resolves_actual(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "any-dps", "label": "Bali", "origin": "ANY",
                             "destination": "DPS", "cabin": "business", "max_price": 2000,
                             "trip_nights": [10, 14], "months_ahead": [2], "weekday": 2}]
        state, history = {}, {}
        calls = []

        def fake(params, state, cfg, today):
            calls.append(params["departure_id"])
            return WATCH_RESPONSE

        with mock.patch.object(scraper, "serpapi_search", side_effect=fake):
            hits = scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        self.assertEqual(calls[0], ",".join(cfg["watchlist_origins"]))
        self.assertEqual(hits[0]["origin"], "VIE")  # z prvej nohy letu (DETAIL_DATA začína VIE)
        rows = scraper.watch_rows(cfg, state)
        self.assertTrue(rows[0]["any_origin"])
        self.assertEqual(rows[0]["origin"], "VIE")
        self.assertIn("VIE", rows[0]["origins_pool"])
        self.assertIn("/travel/flights/search?tfs=", rows[0]["link"])


class TelegramTests(unittest.TestCase):
    def test_not_configured(self):
        import os
        for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
            os.environ.pop(key, None)
        result = mailer.send_telegram([], test_cfg())
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "telegram_not_configured")


class WatchSplitDaysTests(unittest.TestCase):
    def test_two_watch_days_split_samples(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist_days"] = [0, 3]
        cfg["watch_samples_per_run"] = 0
        cfg["watchlist"] = [{"id": "any-bkk", "label": "Bangkok", "origin": "ANY", "destination": "BKK",
                             "cabin": "business", "max_price": 2000, "trip_nights": [10, 14],
                             "months_ahead": [2, 4], "weekday": 2}]
        state, history = {}, {}
        calls = []

        def fake(params, state, cfg, today):
            calls.append(params["outbound_date"])
            return WATCH_RESPONSE

        with mock.patch.object(scraper, "serpapi_search", side_effect=fake):
            scraper.fetch_watchlist(cfg, state, history, date(2027, 1, 4))  # pondelok
            scraper.fetch_watchlist(cfg, state, history, date(2027, 1, 7))  # štvrtok
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0], calls[1])
        self.assertEqual(len(state["watch_dates"]["any-bkk"]), 2)


class EnrichOrderTests(unittest.TestCase):
    def test_enrich_prefers_deal_without_airline(self):
        from unittest import mock
        cfg = test_cfg()
        state = {}
        deals = [
            {"id": "a", "origin": "VIE", "destination": "AAA", "out_date": "2027-03-10",
             "ret_date": "2027-03-21", "cabin": "business", "price": 1000, "score": 10,
             "airline": "Air X"},
            {"id": "b", "origin": "VIE", "destination": "BBB", "out_date": "2027-03-10",
             "ret_date": "2027-03-21", "cabin": "business", "price": 1000, "score": 99,
             "airline": ""},
        ]
        with mock.patch.object(scraper, "serpapi_search", return_value=DETAIL_DATA):
            scraper.enrich_deals(deals, cfg, state, date(2026, 12, 27), slots=1)
        self.assertTrue(deals[1].get("detail"))
        self.assertFalse(deals[0].get("detail"))
        self.assertEqual(deals[1]["airline"], "Turkish Airlines")


class PriceInsightsTests(unittest.TestCase):
    def test_enrich_stores_price_insights_and_error_fare(self):
        from unittest import mock
        import copy
        cfg = test_cfg()
        state = {}
        data = copy.deepcopy(DETAIL_DATA)
        data["price_insights"] = {
            "lowest_price": 1290, "price_level": "low",
            "typical_price_range": [2400, 3600],
            "price_history": [[1700000000, 2400], [1700086400, 2200]],
        }
        deal = {"id": "a", "origin": "VIE", "destination": "BKK", "out_date": "2027-03-10",
                "ret_date": "2027-03-21", "cabin": "business", "price": 1290, "score": 70,
                "airline": "Turkish Airlines"}
        with mock.patch.object(scraper, "serpapi_search", return_value=data):
            scraper.enrich_deals([deal], cfg, state, date(2026, 12, 27), slots=1)
        self.assertEqual(deal["typical_low"], 2400)
        self.assertEqual(deal["typical_high"], 3600)
        self.assertEqual(deal["price_level"], "low")
        self.assertTrue(deal["error_fare"])                # 1290 ≤ 55 % z 2400
        self.assertEqual(len(deal["price_history"]), 2)
        self.assertIn("price_insights", deal["detail"])

    def test_verdict_uses_google_low_level(self):
        v = scraper.verdict_for({"price": 1250, "avg_price": 1300}, None, 1200, "low")
        self.assertEqual(v["code"], "buy")
        self.assertIn("Google", v["reason"])

    def test_watch_row_keeps_history_and_error_fare(self):
        from unittest import mock
        cfg = test_cfg()
        cfg["watchlist"] = [{"id": "vie-bkk", "label": "Bangkok", "origin": "VIE",
                             "destination": "BKK", "cabin": "business", "max_price": 1450,
                             "trip_nights": [10, 14], "months_ahead": [2, 4], "weekday": 2}]
        payload = dict(WATCH_RESPONSE)
        payload["price_insights"] = {
            "lowest_price": 1290, "price_level": "low",
            "typical_price_range": [2500, 3200],
            "price_history": [[1700000000, 2600], [1700086400, 2500]],
        }
        state, history = {}, {}
        with mock.patch.object(scraper, "serpapi_search", return_value=payload):
            scraper.fetch_watchlist(cfg, state, history, date(2026, 12, 27))
        row = scraper.watch_rows(cfg, state)[0]
        self.assertEqual(len(row["price_history"]), 2)
        self.assertTrue(row["error_fare"])
        self.assertEqual(row["level"], "low")


class BaggageParsingTests(unittest.TestCase):
    def _option(self, option_ext=None, seg_ext=None, layovers=None):
        return {
            "price": 1200, "total_duration": 900,
            "extensions": option_ext or [],
            "flights": [{
                "airline": "Turkish Airlines", "flight_number": "TK 1770", "airplane": "Airbus A321neo",
                "departure_airport": {"id": "PRG", "name": "Prague", "time": "2027-03-10 14:55"},
                "arrival_airport": {"id": "IST", "name": "Istanbul", "time": "2027-03-10 18:20"},
                "duration": 145, "travel_class": "Business Class",
                "extensions": seg_ext or [],
            }],
            "layovers": layovers or [],
        }

    def test_checked_baggage_for_fee(self):
        st = scraper.bag_states(["Checked baggage for a fee", "Wi-Fi for a fee"])
        self.assertEqual(st["checked"], {"state": "fee", "count": None})
        self.assertEqual(st["personal"]["state"], "unknown")
        self.assertEqual(st["carry_on"]["state"], "unknown")
        self.assertFalse(st["self_transfer"])
        self.assertFalse(st["fare_conditions_vary"])

    def test_checked_bag_included_with_count(self):
        st = scraper.bag_states(["Includes 1 checked bag", "Carry-on bag included"])
        self.assertEqual(st["checked"], {"state": "included", "count": 1})
        self.assertEqual(st["carry_on"]["state"], "included")

    def test_separate_tickets_and_return_fare_note(self):
        st = scraper.bag_states(["Separate tickets booked together",
                                 "Bag and fare conditions depend on the return flight"])
        self.assertTrue(st["self_transfer"])
        self.assertTrue(st["fare_conditions_vary"])

    def test_parse_option_detail_extensions_and_flags(self):
        option = self._option(option_ext=["Checked baggage for a fee", "Separate tickets booked together"],
                              seg_ext=["Average legroom (31 in)"])
        detail = scraper.parse_option_detail(option)
        seg = detail["segments"][0]
        self.assertEqual(seg["bags"]["checked"]["state"], "fee")
        self.assertEqual(seg["bags"]["personal"]["state"], "unknown")
        self.assertIn("Checked baggage for a fee", detail["extensions"])
        self.assertIn("Average legroom (31 in)", detail["extensions"])
        self.assertEqual(seg["extensions"], ["Average legroom (31 in)"])
        self.assertTrue(detail["flags"]["self_transfer"])
        self.assertFalse(detail["flags"]["fare_conditions_vary"])

    def test_self_transfer_from_layover_flag(self):
        option = self._option(layovers=[{"id": "IST", "name": "Istanbul", "duration": 120,
                                         "overnight": False, "separate_ticket": True}])
        detail = scraper.parse_option_detail(option)
        self.assertTrue(detail["flags"]["self_transfer"])
        self.assertTrue(detail["layovers"][0]["separate_ticket"])

    def test_no_extensions_means_unknown(self):
        detail = scraper.parse_option_detail(self._option())
        seg = detail["segments"][0]
        self.assertEqual(seg["bags"]["checked"]["state"], "unknown")
        self.assertEqual(detail["extensions"], [])
        self.assertFalse(detail["flags"]["self_transfer"])


class BookingOptionsTests(unittest.TestCase):
    def _base(self):
        return {"engine": "google_flights", "departure_id": "VIE", "arrival_id": "BKK",
                "outbound_date": "2027-03-10", "return_date": "2027-03-21", "type": 1,
                "travel_class": 3}

    def _step2(self):
        return {"best_flights": [{
            "price": 2727, "booking_token": "bt1", "total_duration": 700,
            "flights": [{"airline": "Qatar Airways", "flight_number": "QR 1", "airplane": "Boeing 777-300ER",
                         "departure_airport": {"id": "BKK", "name": "Bangkok", "time": "2027-03-21 12:00"},
                         "arrival_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-21 19:00"},
                         "duration": 700, "travel_class": "Business Class"}],
            "layovers": [],
        }]}

    def _booking(self):
        return {
            "baggage_prices": {"together": ["1 free carry-on"]},
            "booking_options": [
                {"together": {"book_with": "Qatar Airways", "airline": True, "price": 2727,
                              "baggage_prices": ["1 free carry-on", "2 free checked bags"]}},
                {"together": {"book_with": "Mytrip", "airline": False, "price": 2692,
                              "baggage_prices": ["1 free carry-on"]}},
            ],
        }

    def test_parse_baggage_policy_strings(self):
        st = scraper.parse_baggage_policy(["1 free carry-on", "2 free checked bags"])
        self.assertEqual(st["carry_on"], {"state": "included", "count": 1})
        self.assertEqual(st["checked"], {"state": "included", "count": 2})
        self.assertEqual(st["personal"]["state"], "unknown")
        st2 = scraper.parse_baggage_policy(["1 free carry-on", "1st checked bag: 99-187"])
        self.assertEqual(st2["checked"]["state"], "fee")
        self.assertEqual(st2["checked"]["count"], None)
        self.assertEqual(st2["checked"]["fee_text"], "99-187")
        st3 = scraper.parse_baggage_policy([])
        self.assertEqual(st3["checked"]["state"], "unknown")
        st4 = scraper.parse_baggage_policy(["1 free carry-on", "1st checked bag free"])
        self.assertEqual(st4["checked"], {"state": "included", "count": 1})

    def test_attach_booking_details_follows_tokens(self):
        from unittest import mock
        cfg = test_cfg()
        state = {}
        option = {"price": 2727, "departure_token": "dep1",
                  "flights": [{"airline": "Qatar Airways", "airplane": "Boeing 777-300ER",
                               "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:00"},
                               "arrival_airport": {"id": "BKK", "name": "Bangkok", "time": "2027-03-11 08:00"},
                               "duration": 900, "travel_class": "Business Class"}]}
        detail = scraper.parse_option_detail(option)
        with mock.patch.object(scraper, "serpapi_search", side_effect=[self._step2(), self._booking()]) as m:
            used = scraper.attach_booking_details(option, self._base(), cfg, state, date(2026, 12, 28), detail)
        self.assertEqual(used, 2)
        self.assertEqual(m.call_count, 2)
        self.assertEqual(len(detail["return_segments"]), 1)
        self.assertEqual(detail["return_segments"][0]["from"], "BKK")
        self.assertEqual(detail["fare_options"][0]["seller"], "Qatar Airways")
        self.assertTrue(detail["fare_options"][0]["airline"])
        self.assertEqual(detail["fare_options"][1]["seller"], "Mytrip")
        self.assertEqual(detail["baggage"]["together"]["carry_on"], {"state": "included", "count": 1})
        self.assertEqual(detail["baggage"]["together"]["checked"]["state"], "unknown")
        self.assertFalse(detail["flags"]["self_transfer"])

    def test_booking_options_separate_tickets_sets_flag(self):
        detail = {}
        bo = {"baggage_prices": {}, "booking_options": [
            {"separate_tickets": True, "together": {"book_with": "OTA", "price": 900, "baggage_prices": []}}
        ]}
        scraper._apply_booking_options(detail, bo)
        self.assertTrue(detail["flags"]["self_transfer"])
        self.assertTrue(detail["fare_options"][0]["separate_tickets"])

    def test_watch_reserve_counts_full_itinerary(self):
        cfg = test_cfg()
        # 6 trás × 1 vzorka × 1 request (denná kontrola ceny) × 31 dní v januári 2027 = 186
        reserve = scraper.watch_reserve_requests(cfg, date(2027, 1, 1))
        self.assertEqual(reserve, 186)

    def test_booking_cache_hit_costs_zero_requests(self):
        from unittest import mock
        cfg = test_cfg()
        state = {}
        option = {"price": 2727, "departure_token": "dep1",
                  "flights": [{"airline": "Qatar Airways", "flight_number": "QR 1", "airplane": "Boeing 777-300ER",
                               "departure_airport": {"id": "VIE", "name": "Vienna", "time": "2027-03-10 10:00"},
                               "arrival_airport": {"id": "BKK", "name": "Bangkok", "time": "2027-03-11 08:00"},
                               "duration": 900, "travel_class": "Business Class"}]}
        base = self._base()
        d1 = scraper.parse_option_detail(option)
        with mock.patch.object(scraper, "serpapi_search", side_effect=[self._step2(), self._booking()]) as m:
            used1 = scraper.attach_booking_details(option, base, cfg, state, date(2026, 12, 28), d1)
        self.assertEqual(used1, 2)
        self.assertEqual(m.call_count, 2)
        d2 = scraper.parse_option_detail(option)
        with mock.patch.object(scraper, "serpapi_search") as m2:
            used2 = scraper.attach_booking_details(option, base, cfg, state, date(2026, 12, 29), d2)
            m2.assert_not_called()
        self.assertEqual(used2, 0)
        self.assertEqual(d2["fare_options"][0]["seller"], "Qatar Airways")
        self.assertEqual(d2["return_segments"][0]["from"], "BKK")
        self.assertEqual(d2["baggage"]["together"]["carry_on"]["state"], "included")


class CabinMixTests(unittest.TestCase):
    def test_pure_business(self):
        m = scraper.classify_cabin_mix([
            {"travel_class": "Business Class", "duration": 300},
            {"travel_class": "Business Class", "duration": 120},
        ])
        self.assertEqual(m["type"], "pure_business")
        self.assertFalse(m["outbound_mixed"])
        self.assertFalse(m["return_mixed"])

    def test_eco_feeder_long_business(self):
        m = scraper.classify_cabin_mix([
            {"travel_class": "Business Class", "duration": 645},
            {"travel_class": "Economy Class", "duration": 130},
        ])
        self.assertEqual(m["type"], "eco_feeder_business")
        self.assertEqual(m["business_minutes"], 645)
        self.assertEqual(m["economy_minutes"], 130)
        self.assertEqual(m["lower_classes"], ["economy"])

    def test_short_biz_plus_short_eco_still_feeder(self):
        m = scraper.classify_cabin_mix([
            {"travel_class": "Business Class", "duration": 145},
            {"travel_class": "Economy", "duration": 110},
        ])
        self.assertEqual(m["type"], "eco_feeder_business")

    def test_premium_mix(self):
        m = scraper.classify_cabin_mix([
            {"travel_class": "Business", "duration": 200},
            {"travel_class": "Premium Economy", "duration": 180},
        ])
        self.assertEqual(m["type"], "premium_mix")
        self.assertEqual(m["lower_classes"], ["premium_economy"])

    def test_long_economy_reverse(self):
        m = scraper.classify_cabin_mix([
            {"travel_class": "Business", "duration": 120},
            {"travel_class": "Economy", "duration": 600},
        ])
        self.assertEqual(m["type"], "long_eco_mix")

    def test_return_mixed_detected(self):
        d = {"segments": [{"travel_class": "Business", "duration": 600}],
             "return_segments": [{"travel_class": "Business", "duration": 300},
                                 {"travel_class": "Economy", "duration": 90}]}
        m = scraper.cabin_mix_from_detail(d)
        self.assertEqual(m["type"], "eco_feeder_business")
        self.assertTrue(m["return_mixed"])
        self.assertFalse(m["outbound_mixed"])

    def test_record_prices_zero_extra_calls(self):
        state = {}
        data = {"best_flights": [
            {"price": 1753, "flights": [{"travel_class": "Business", "duration": 645}, {"travel_class": "Economy", "duration": 130}]},
            {"price": 2400, "flights": [{"travel_class": "Business", "duration": 700}, {"travel_class": "Business", "duration": 100}]},
        ], "other_flights": [
            {"price": 2100, "flights": [{"travel_class": "Business", "duration": 700}, {"travel_class": "Economy", "duration": 140}]},
        ]}
        scraper.record_cabin_mix_prices(state, "BUD-CKG", data, date(2026, 12, 29))
        b = state["cabin_mix_stats"]["BUD-CKG"]["2026-12"]
        self.assertEqual(b["eco_feeder_business"], {"n": 2, "sum": 3853, "min": 1753})
        self.assertEqual(b["pure_business"], {"n": 1, "sum": 2400, "min": 2400})


class EnrichRefreshTests(unittest.TestCase):
    def test_enrich_refreshes_old_detail_without_booking_once(self):
        from unittest import mock
        cfg = test_cfg()
        deal = {"id": "deal:VIE:BKK:2027-03-10:2027-03-21:business", "origin": "VIE",
                "destination": "BKK", "out_date": "2027-03-10", "ret_date": "2027-03-21",
                "cabin": "business", "price": 1290, "airline": "Turkish Airlines", "score": 80}
        old_detail = scraper.parse_option_detail(DETAIL_DATA["best_flights"][0])
        state = {"enrichment": {deal["id"]: {"detail": old_detail}}}
        with mock.patch.object(scraper, "serpapi_search", return_value=DETAIL_DATA) as m:
            done = scraper.enrich_deals([deal], cfg, state, date(2026, 12, 30), slots=1)
        self.assertEqual(done, 1)
        self.assertGreaterEqual(m.call_count, 1)
        self.assertIn("booking_attempted_at", deal["detail"])
        # druhé volanie do 14 dní už neobnovuje (detail bez booking options)
        with mock.patch.object(scraper, "serpapi_search", return_value=DETAIL_DATA) as m2:
            done2 = scraper.enrich_deals([deal], cfg, state, date(2026, 12, 31), slots=1)
            m2.assert_not_called()
        self.assertEqual(done2, 0)

    def test_enrich_reserve_reduces_deals_budget(self):
        cfg = test_cfg()
        cfg["budget"]["monthly_requests"] = 130
        cfg["budget"]["enrich_monthly"] = 60
        cfg["watchlist_days"] = []
        cfg["deals"]["runs_per_day"] = 1
        cfg["deals"].pop("max_origins_per_run", None)
        state = {}
        picked = scraper.plan_deal_origins(cfg, state, date(2027, 1, 1))
        self.assertEqual(len(picked), 2)  # bez rezervy na enrich by boli 3 (130/31 = 4,2 → 3)
        self.assertEqual(scraper.enrich_reserve_requests(cfg, {"enrich_usage": {"month": "2027-01", "requests": 18}}, date(2027, 1, 1)), 42)


class RollingBudgetTests(unittest.TestCase):
    def test_month_reset_keeps_daily_counts(self):
        state = {"usage": {"month": "2026-12", "requests": 161, "daily": {"2026-12-30": 10}}}
        usage = scraper._usage(state, date(2027, 1, 1))
        self.assertEqual(usage["month"], "2027-01")
        self.assertEqual(usage["requests"], 0)
        self.assertEqual(usage["daily"]["2026-12-30"], 10)

    def test_rolling_30d_blocks_after_month_boundary(self):
        from datetime import timedelta
        from unittest import mock
        cfg = test_cfg()
        cfg["budget"]["rolling_30d_requests"] = 220
        today = date(2027, 1, 2)
        daily = {(today - timedelta(days=i)).isoformat(): 15 for i in range(15)}  # 225 za 30 dní
        state = {"usage": {"month": "2027-01", "requests": 0, "daily": daily}}
        resp = mock.Mock(status_code=200)
        resp.json.return_value = {"ok": True}
        import os
        with mock.patch.object(scraper.requests, "get", return_value=resp) as g, \
                mock.patch.dict(os.environ, {"SERPAPI_API_KEY": "***"}):
            with self.assertRaises(scraper.BudgetExceeded):
                scraper.serpapi_search({"engine": "google_flights"}, state, cfg, today)
            g.assert_not_called()

    def test_success_counts_month_and_daily(self):
        import os
        from unittest import mock
        cfg = test_cfg()
        today = date(2027, 1, 2)
        state = {"usage": {"month": "2027-01", "requests": 5}}
        resp = mock.Mock(status_code=200)
        resp.json.return_value = {"ok": True}
        with mock.patch.object(scraper.requests, "get", return_value=resp), \
                mock.patch.dict(os.environ, {"SERPAPI_API_KEY": "***"}):
            scraper.serpapi_search({"engine": "google_flights"}, state, cfg, today)
        self.assertEqual(state["usage"]["requests"], 6)
        self.assertEqual(state["usage"]["daily"]["2027-01-02"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
