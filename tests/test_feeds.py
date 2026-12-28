import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("deal_feeds", ROOT / "scripts" / "deal_feeds.py")
deal_feeds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deal_feeds)

RSS_SAMPLE = """<?xml version="1.0"?><rss><channel>
<item><title><![CDATA[Klasa biznes: Bali z Budapesztu od 4990 PLN]]></title>
<link>https://example.com/bali-budapest</link>
<description><![CDATA[<p>Loty w klasie biznes z Budapesztu.</p>]]></description></item>
<item><title><![CDATA[Flights from Krakow to Colombo from €580]]></title>
<link>https://example.com/krakow-colombo</link><description>economy</description></item>
</channel></rss>"""


class FeedParseTests(unittest.TestCase):
    def test_parse_rss(self):
        items = deal_feeds.parse_rss(RSS_SAMPLE)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["link"], "https://example.com/bali-budapest")
        self.assertIn("Budapesztu", items[0]["title"])

    def test_match_business_from_budapest(self):
        feed = {"name": "TravelFree", "business_only": False}
        items = deal_feeds.parse_rss(RSS_SAMPLE)
        self.assertTrue(deal_feeds.match_item(feed, items[0]))
        self.assertFalse(deal_feeds.match_item(feed, items[1]))

    def test_match_other_departure_rejected_even_business(self):
        feed = {"name": "Fly4free PL (business)", "business_only": True}
        item = {"title": "Klasa biznes: Toronto z Warszawy za 2999 PLN", "description": "", "categories": []}
        self.assertFalse(deal_feeds.match_item(feed, item))

    def test_match_vienna_inflection(self):
        feed = {"name": "TravelFree", "business_only": False}
        item = {"title": "Business trieda: Tokio z Viedne od 1490 €", "description": "", "categories": []}
        self.assertTrue(deal_feeds.match_item(feed, item))

    def test_run_dedupes_and_saves_state(self):
        tmp = Path(tempfile.mkdtemp()) / "state.json"
        tmp.write_text(json.dumps({"usage": {"month": "2026-12"}}))
        sent = []

        def fake_send(matches):
            sent.append(matches)
            return {"ok": True, "id": "test"}

        with mock.patch.object(deal_feeds, "STATE_PATH", tmp), \
                mock.patch.object(deal_feeds, "fetch_feed", return_value=RSS_SAMPLE), \
                mock.patch.object(deal_feeds, "send_email", side_effect=fake_send):
            self.assertEqual(deal_feeds.run(), 0)
            self.assertEqual(deal_feeds.run(), 0)  # druhý beh už nič nové
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(sent[0]), 1)
        state = json.loads(tmp.read_text())
        self.assertEqual(len(state["feeds_seen"]), 1)
        self.assertIn("usage", state)


if __name__ == "__main__":
    unittest.main()
