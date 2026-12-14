import json
import csv
import shutil
import unittest
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from qantity.data import ASTANA, collect_market, compute_features, normalize_history
from qantity.research import import_sources, parse_rss


@contextmanager
def scratch_directory():
    # Python 3.13 Windows mkdtemp creates an ACL incompatible with this sandbox.
    # Normal project-directory creation inherits the workspace ACL correctly.
    parent = Path(__file__).resolve().parent
    target = parent / ("qantity_test_" + uuid.uuid4().hex)
    target.mkdir()
    try:
        yield target
    finally:
        if target.resolve().parent != parent:
            raise ValueError("Refusing cleanup outside the test directory")
        shutil.rmtree(target)


class FeaturesTests(unittest.TestCase):
    def setUp(self):
        self.days = [(date(2026, 10, 1) + timedelta(days=i)).isoformat() for i in range(21)]
        self.bars = [{"date": d, "state": "traded", "close": 100 + i,
                      "turnover_kzt": 1000 + 10 * i, "volume_shares": 10 + i, "trade_count": 2 + i}
                     for i, d in enumerate(self.days)]

    def test_reproducible_returns_and_distinct_volume(self):
        result = compute_features(self.bars, self.days)
        self.assertAlmostEqual(result["return_20_pct"], 20)
        self.assertAlmostEqual(result["return_5_pct"], (120 / 115 - 1) * 100)
        self.assertAlmostEqual(result["relative_share_volume_20"], 30 / 19.5)
        self.assertAlmostEqual(result["turnover_ratio_20"], 1200 / 1095)
        self.assertNotEqual(result["relative_share_volume_20"], result["turnover_ratio_20"])
        self.assertEqual(result["return_observations"], 20)

    def test_missing_session_breaks_returns_without_implied_zero(self):
        result = compute_features(self.bars[:17] + self.bars[18:], self.days)
        self.assertIsNone(result["return_5_pct"])
        self.assertIsNone(result["return_20_pct"])
        self.assertEqual(result["return_observations"], 18)
        self.assertEqual(result["unavailable_sessions"], 1)
        self.assertEqual(result["verified_no_trade_sessions"], 0)
        self.assertIsNone(result["relative_share_volume_20"])
        self.assertIsNone(result["median_turnover_kzt_20"])

    def test_zero_trade_session_cannot_invent_fresh_price(self):
        self.bars[-1].update(state="verified_no_trade", close=120, turnover_kzt=0, volume_shares=0, trade_count=0)
        result = compute_features(self.bars, self.days)
        self.assertIsNone(result["return_1_pct"])
        self.assertEqual(result["last_price"], 119)
        self.assertTrue(result["stale"])
        self.assertEqual(result["latest_volume_shares"], 0)

    def test_conflicting_duplicate_is_gap(self):
        duplicate = dict(self.bars[-1], close=999)
        result = compute_features(self.bars + [duplicate], self.days)
        self.assertIsNone(result["return_1_pct"])
        self.assertTrue(any("Conflicting" in gap for gap in result["gaps"]))

    def test_history_cutoff_and_turnover_semantics(self):
        cutoff = datetime(2026, 11, 26, 8, tzinfo=ASTANA)
        days = ["2026-11-24", "2026-11-25", "2026-11-26"]
        epochs = [int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()) for d in days]
        bars = normalize_history({"s": "ok", "t": epochs, "c": [100, 101, 999], "v": [0, 2000, 9000]},
                                 source_url="https://kase.kz/example", retrieved_at=cutoff.isoformat(),
                                 expected_sessions=days, cutoff=cutoff)
        self.assertEqual([b["date"] for b in bars], days[:2])
        self.assertEqual(bars[0]["state"], "verified_no_trade")
        self.assertIsNone(bars[0]["close"])
        self.assertEqual(bars[1]["turnover_kzt"], 2000)
        self.assertIsNone(bars[1]["volume_shares"])
        absent = normalize_history({"s": "no_data"}, source_url="test", retrieved_at=None,
                                   expected_sessions=days, cutoff=cutoff)
        self.assertTrue(all(b["state"] == "unavailable" for b in absent))


class ResearchTests(unittest.TestCase):
    def test_rss_items_keep_own_times(self):
        rss = b'<rss><channel><pubDate>Thu, 26 Nov 2026 07:00:00 +0500</pubDate><item><guid>a</guid><pubDate>Wed, 25 Nov 2026 12:00:00 +0500</pubDate><description>one</description></item><item><guid>b</guid><description>two</description></item></channel></rss>'
        entries = parse_rss(rss, {"id": "test", "publication_time": "2026-11-26T07:00:00+05:00"})
        self.assertIn("25 Nov", entries[0]["publication_time"])
        self.assertIsNone(entries[1]["publication_time"])

    def test_authorization_dates_dedup_and_missing_research(self):
        with scratch_directory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "one.md").write_text("Original source-backed thesis", encoding="utf-8")
            (root / "copy.md").write_text("Original   source-backed thesis", encoding="utf-8")
            (root / "future.md").write_text("Future thesis", encoding="utf-8")
            (root / "undated.md").write_text("Undated thesis", encoding="utf-8")
            (root / "stale.md").write_text("Old research thesis", encoding="utf-8")
            default = {"publisher": "Example", "kind": "local", "enabled": True, "authorized": True,
                       "remit": "broker", "publication_time": "2026-11-25T15:00:00+05:00",
                       "tickers": ["HSBK"], "original_horizon": "3 months"}
            sources = [dict(default, id="one", path="one.md"),
                       dict(default, id="copy", path="copy.md", tickers=["KSPI"]),
                       dict(default, id="future", path="future.md", publication_time="2026-11-26T09:00:00+05:00"),
                       dict(default, id="undated", path="undated.md", publication_time=None),
                       dict(default, id="stale", path="stale.md", publication_time="2026-10-01T08:00:00+05:00"),
                       dict(default, id="missing", path="DOES_NOT_EXIST"),
                       dict(default, id="disabled", path="DOES_NOT_EXIST", enabled=False),
                       dict(default, id="unauthorized", path="DOES_NOT_EXIST", authorized=False)]
            (root / "config" / "sources.json").write_text(json.dumps({"sources": sources}), encoding="utf-8")
            result = import_sources(root, root / "run", datetime(2026, 11, 26, 8, tzinfo=ASTANA))
            self.assertEqual(len(result["broker"]), 3)
            current = result["broker"][0]
            self.assertEqual(len(current["aliases"]), 2)
            self.assertEqual(current["affected_tickers"], ["HSBK", "KSPI"])
            self.assertEqual(current["original_horizon"], "3 months")
            self.assertTrue(current["actionable"])
            self.assertFalse(result["broker"][1]["actionable"])
            self.assertEqual(result["broker"][2]["status"], "stale_context_only")
            self.assertFalse(result["broker"][2]["actionable"])
            self.assertTrue(any("future item excluded" in g for g in result["gaps"]))
            self.assertTrue(any("authorization gate" in g for g in result["gaps"]))
            self.assertTrue(any("missing: FileNotFoundError" in g for g in result["gaps"]))
            self.assertFalse(any("disabled:" in g for g in result["gaps"]))
            self.assertTrue(any("strategist: no current authorized research" in g for g in result["gaps"]))


class CollectionTests(unittest.TestCase):
    def test_summary_quote_cutoff_and_instrument_calendar(self):
        with scratch_directory() as root:
            original = root / "All encompassing run #01"
            (original / "data").mkdir(parents=True)
            tickers = ["TEST" + str(n) for n in range(24)]
            with (original / "watchlist_24.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["ticker", "currency", "market"])
                writer.writeheader()
                writer.writerows({"ticker": t, "currency": "KZT", "market": "KASE local"} for t in tickers)
            with (original / "data" / "session_panel.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["ticker", "date", "session_state", "close", "turnover_kzt", "deals", "source_url"])
                writer.writeheader()
                writer.writerows({"ticker": t, "date": d, "session_state": "traded", "close": 100,
                                  "turnover_kzt": 1000, "deals": "", "source_url": "https://kase.kz/test"}
                                 for t in tickers for d in ("2026-11-24", "2026-11-25"))
            snapshot = {"code": tickers[0], "change_date": "2026-11-26T09:00:00",
                        "last_deal_date": "2026-11-25T17:00:00", "current_bid": 999, "current_offer": 1000,
                        "last_deal_price": 999, "dealcnt": 5, "vol": 50, "volkzt": 5000}
            earlier = dict(snapshot, code=tickers[1], change_date="2026-11-25T17:31:00", current_bid=99, current_offer=101)
            (original / "data" / "latest_daily_results.json").write_text(json.dumps([snapshot, earlier]), encoding="utf-8")
            calendar = {"sessions": ["2026-11-24", "2026-11-25"], "global_usd_closed": [],
                        "sessions_by_ticker": {tickers[2]: ["2026-11-24"]}}
            output = collect_market(root, root / "run", date(2026, 11, 26), datetime(2026, 11, 26, 8, tzinfo=ASTANA), calendar, False)
            self.assertEqual(len(output), 24)
            self.assertIsNone(output[tickers[0]]["quote"])
            self.assertEqual(output[tickers[0]]["bars"][-1]["close"], 100)
            self.assertIn("+05:00", output[tickers[1]]["quote"]["timestamp"])
            self.assertFalse(output[tickers[1]]["quote"]["executable"])
            self.assertEqual([b["date"] for b in output[tickers[2]]["bars"]], ["2026-11-24"])


if __name__ == "__main__":
    unittest.main()
