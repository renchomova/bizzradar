"""Unit testy pre Letenky (stdlib unittest, bez siete)."""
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
    return scraper.load_config()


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
        self.assertIn("google.com/travel/flights?q=", deal["link"])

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
    def test_sample_dates_second_wednesday(self):
        route = {"months_ahead": [2, 4], "weekday": 2, "trip_nights": [10, 14]}
        picks = scraper.sample_dates(route, date(2026, 12, 27))
        self.assertEqual(picks[0], ("2027-02-10", "2027-02-22"))
        self.assertEqual(picks[1], ("2027-04-14", "2027-04-26"))

    def test_skips_too_soon(self):
        route = {"months_ahead": [0], "weekday": 2, "trip_nights": [7, 7]}
        self.assertEqual(scraper.sample_dates(route, date(2026, 12, 27)), [])

    def test_google_flights_link(self):
        link = scraper.google_flights_link("VIE", "BKK", "2027-03-10", "2027-03-22")
        self.assertIn("google.com/travel/flights?q=", link)
        self.assertIn("curr=EUR", link)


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
