import unittest
from unittest.mock import patch

from analysis import amount, build
from evaluate import COMPANIES, fixture, record
from ingest import FeedError, collect, valid
from server import State


class FeedTests(unittest.TestCase):
    def test_validation(self):
        row = record(1, "news")
        for key in ("id", "headline", "body", "published_at"):
            self.assertFalse(valid(dict(row, **{key: " "})))
            self.assertFalse(valid({k: v for k, v in row.items() if k != key}))
        self.assertFalse(valid(dict(row, published_at="2026-02-31")))

    @patch("ingest.fetch")
    def test_paging_versions_withdrawal_and_replay(self, fetch):
        first = record(1, "Peak Labs sales rose.")
        second = dict(first, version=2, body="Peak Labs sales fell.")
        withdrawn = dict(first, version=3, status="withdrawn")
        fetch.side_effect = [
            {"companies": COMPANIES},
            dict(articles=[second, first, first], next_cursor="x&y"),
            dict(articles=[second, dict(first, id="bad", body="")], next_cursor=None),
            {"companies": COMPANIES}, dict(articles=[withdrawn], next_cursor=None),
            {"companies": COMPANIES}, dict(articles=[first], next_cursor=None)]
        state = State()
        self.assertEqual(state.ingest("x"), dict(stored=1, rejected=["bad"]))
        self.assertEqual(fetch.call_args.args[1], "/v1/news?cursor=x%26y")
        self.assertEqual(state.articles["PEAK"][0]["sentiment"], "negative")
        state.ingest("x")
        state.ingest("x")
        self.assertEqual(state.events["PEAK"], [])
        self.assertEqual(state.articles["PEAK"], [])

    @patch("ingest.fetch")
    def test_cycle_preserves_snapshot(self, fetch):
        state = fixture()
        page = dict(articles=[record(17, "New")], next_cursor="z")
        fetch.side_effect = [{"companies": COMPANIES}, page, page]
        with self.assertRaises(FeedError):
            state.ingest("x")
        self.assertNotIn("17", state.records)

    def test_external_url_blocked(self):
        with self.assertRaises(ValueError):
            collect("http://example.invalid", {})


class NewsTests(unittest.TestCase):
    def setUp(self):
        self.state = fixture()

    def test_contract_totals(self):
        event = self.state.events["DRFT"][-1]
        self.assertEqual((event["event_type"], event["value"]), ("order_win", 16))
        self.assertEqual(amount("Two orders worth 1.1 crore and 2.2 crore."), 3.3)
        self.assertEqual(amount("3 contracts worth 1,200 cr, 80 crore and 20 crore."), 1300)

    def test_unrelated_figures_are_not_added(self):
        for text, expected in [
            ("Order value revised from 7 crore to 9 crore.", 9),
            ("Profit 7 crore and sales 9 crore.", 7),
            ("Two orders worth 7 crore and 9 units.", 7),
            ("Three orders worth 7 crore and 9 crore were mentioned.", 7),
            ("Two contracts worth 7 crore and 9 crore in revenue.", 7),
        ]:
            with self.subTest(text=text):
                self.assertEqual(amount(text), expected)

    def test_refresh_discards_obsolete_choices(self):
        self.assertEqual(self.state.chat("a", "Luma")["intent"], "clarify")
        self.state.chat("b", "Drift news")
        remaining = [c for c in COMPANIES if c["ticker"] == "DRFT"]
        with patch("server.collect", return_value=(remaining, {}, [])):
            self.state.ingest("local")
        self.assertEqual(self.state.chat("a", "Power")["intent"], "out_of_scope")
        self.assertEqual(self.state.chat("b", "Good or bad?")["tickers"], ["DRFT"])

    def test_failed_refresh_preserves_clarification(self):
        self.state.chat("a", "Luma")
        with patch("server.collect", side_effect=FeedError("unavailable")):
            with self.assertRaises(FeedError):
                self.state.ingest("local")
        self.assertEqual(self.state.chat("a", "Power")["tickers"], ["LP"])

    def test_replayed_original_after_correction(self):
        rows = self.state.records
        rows["16"] = record(16, rows["1"]["body"])
        events, _ = build(self.state.directory, rows, {})
        recalls = [e for e in events["DRFT"] if e["event_type"] == "recall"]
        self.assertEqual(recalls, [dict(event_type="recall", date="2026-02-01",
                                       article_ids=["1", "2", "3", "16"], status="confirmed", value=950)])
        self.assertIn("950 vans", self.state.chat("a", "Drift")["reply"])

    def test_denial(self):
        event = self.state.events["LP"][0]
        self.assertEqual(event["status"], "denied")
        self.assertEqual(event["article_ids"], ["4", "5"])

    def test_exact_quotes_and_injection(self):
        self.assertEqual(self.state.articles["PEAK"][1]["quote"], "Peak Labs sales rose & profit fell.")
        self.assertEqual(self.state.articles["LP"][-1]["quote"], "Luma Power faces a probe.")
        self.assertNotIn("12", self.state.chat("u", "Peak")["article_ids"])

    def test_split_story(self):
        self.assertEqual(self.state.events["LV"][-1]["event_type"], "other")
        self.assertEqual(self.state.articles["LV"][-1]["sentiment"], "negative")
        self.assertEqual(self.state.articles["PEAK"][-1]["sentiment"], "positive")

    def test_confirmation_is_scoped(self):
        chat = self.state.chat
        self.assertTrue(chat("a", "delete Peak")["needs_confirmation"])
        chat("b", "yes")
        self.assertTrue(self.state.events["PEAK"])
        chat("a", "no")
        chat("a", "yes")
        self.assertTrue(self.state.events["PEAK"])
        chat("a", "delete Peak")
        chat("a", "yes")
        self.assertFalse(self.state.events["PEAK"])
        self.assertFalse(self.state.articles["PEAK"])
        self.assertIn("11", chat("a", "LV")["article_ids"])
        with patch("server.collect", return_value=(COMPANIES, self.state.records, [])):
            self.state.ingest("x")
        self.assertFalse(self.state.events["PEAK"])

    def test_ambiguous_name_then_short_answer(self):
        chat = self.state.chat
        self.assertEqual(chat("a", "Luma")["intent"], "clarify")
        self.assertEqual(chat("a", "Power")["tickers"], ["LP"])

    def test_bulk_and_uncertain_deletion(self):
        chat = self.state.chat
        chat("a", "Peak")
        for request in ["delete everything", "delete all articles", "delete Peakk"]:
            self.assertFalse(chat("a", request)["needs_confirmation"])
            chat("a", "yes")
            self.assertTrue(self.state.events["PEAK"])

    def test_reset_and_followup(self):
        chat = self.state.chat
        chat("a", "Drift")
        self.assertEqual(chat("b", "sentiment")["intent"], "clarify")
        self.assertEqual(chat("a", "sentiment")["tickers"], ["DRFT"])
        self.state.reset()
        self.assertEqual(chat("a", "sentiment")["intent"], "clarify")
        self.assertFalse(self.state.records)


if __name__ == "__main__":
    unittest.main()
