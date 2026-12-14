from datetime import date
from pathlib import Path
import shutil
import unittest
from uuid import uuid4

from qantity.movers import scan
from qantity.movers_feed import DAILY_URL, TABS, build_snapshot, compare
from qantity.movers_research import admit_evidence, validate_answer


def sample(day, session, rows, *, open_=True):
    retrieved = f"{day}T08:03:00+05:00"
    return {
        "calendar": {"source_url": "https://kase.kz/api/calendar", "retrieved_at": retrieved,
                     "rows": [{"date0": session, "is_work": True}, {"date0": day, "is_work": open_}]},
        "notices": {"checked_at": retrieved, "exchange_closed": False,
                    "sources": [{"url": "https://kase.kz/en/members/trading-and-clearing-regulation",
                                 "scope": "Fixture normal schedule"}]},
        "tables": {
            key: {"tab": TABS[key][0], "basis": TABS[key][1], "date": session, "source_url": DAILY_URL,
                  "retrieved_at": retrieved, "row_count": len(data), "rows": data}
            for key, data in rows.items()
        },
    }


class MoversTests(unittest.TestCase):
    def setUp(self):
        self.prior = date(2026, 12, 9)
        self.today = date(2026, 12, 10)
        self.close = "2026-12-09"

    def test_two_percent_inclusive_before_rounding_and_exact_modes_only(self):
        previous_feed = sample(str(self.prior), "2026-12-08", {
            "shares": [[ticker, "EQBR", "100,00", "100", "9", "1,6"]
                       for ticker in ("EQUAL", "BELOW", "STALE", "BOARD")],
            "funds": [["FUND", "TQBR", "1 000", "1 000", "12", "4"]],
        })
        current_feed = sample(str(self.today), self.close, {
            "shares": [["EQUAL", "EQBR", "102,00", "100,20", "3", "0,1"],
                       ["BELOW", "EQBR", "101,999", "100", "9", "1,2"],
                       ["STALE", "EQBR", "111,0", "–", "0", "0"],
                       ["BOARD", "TQBR", "200", "200", "9", "2"]],
            "funds": [["FUND", "TQBR", "1 025", "1 023", "12", "4"]],
        })
        previous = build_snapshot(previous_feed, self.prior)
        current = build_snapshot(current_feed, self.today)
        result = compare(previous, current)
        self.assertEqual([row["ticker"] for row in result["gainers"]], ["FUND", "EQUAL"])
        self.assertTrue(result["gainers"][1]["thin_prints"])
        self.assertEqual(result["coverage"]["shares"]["compared"], 2)
        self.assertEqual(result["coverage"]["shares"]["without_baseline"], 1)
        self.assertEqual(compare(None, current)["gainers"], [])
        self.assertEqual(compare(current, current)["gainers"], [])

    def test_missing_date_stale_table_and_truncated_capture_are_gaps(self):
        capture = sample(str(self.today), self.close, {
            "shares": [["EQ", "EQBR", "100", "100", "1", "0,1"]],
            "corporate_bonds": [["B1", "TQOD", "100", "100", "1", "0,1"]],
        })
        capture["tables"]["shares"]["date"] = "2026-12-08"
        capture["tables"]["corporate_bonds"]["row_count"] = 2
        snapshot = build_snapshot(capture, self.today)
        for market in ("shares", "corporate_bonds", "global"):
            self.assertEqual(snapshot["markets"][market]["status"], "gap")
        self.assertIn("transfer lost rows", snapshot["markets"]["corporate_bonds"]["reason"])

    def test_no_deals_and_financing_context_are_distinct(self):
        capture = sample(str(self.today), self.close, {"futures": [], "repo": [["Auto", "1d", "17"]]})
        capture["tables"]["futures"]["no_deals"] = True
        capture["tables"]["repo"]["headers"] = [["Type", "Term", "Rate"]]
        snapshot = build_snapshot(capture, self.today)
        self.assertEqual(snapshot["markets"]["futures"]["status"], "no_deals")
        self.assertEqual(snapshot["markets"]["repo"]["status"], "context")
        self.assertEqual(compare(None, snapshot)["gainers"], [])

    def test_closed_or_unverified_preflight_creates_no_daily_files(self):
        root = Path(".qantity-test-" + uuid4().hex)
        self.addCleanup(lambda: shutil.rmtree(root) if root.exists() else None)
        folder = root / "runs" / str(self.today) / "movers"
        result = scan(root, folder, self.today, sample(str(self.today), self.close, {}, open_=False))
        self.assertEqual(result["status"], "closed")
        with self.assertRaises(KeyError):
            scan(root, folder, self.today, {})
        self.assertFalse(root.exists())

    def test_resume_preserves_frozen_snapshot_and_previous_run(self):
        root = Path(".qantity-test-" + uuid4().hex)
        self.addCleanup(lambda: shutil.rmtree(root) if root.exists() else None)
        old_folder = root / "runs" / str(self.prior) / "movers"
        new_folder = root / "runs" / str(self.today) / "movers"
        shares = lambda price: {"shares": [["X", "EQBR", price, price, "6", "1,2"]]}
        old_result = scan(root, old_folder, self.prior, sample(str(self.prior), "2026-12-08", shares("100")))
        self.assertIsNone(old_result["baseline_session"])
        result = scan(root, new_folder, self.today, sample(str(self.today), self.close, shares("110")))
        self.assertEqual(result["baseline_run"], str(self.prior))
        self.assertEqual(result["gainers"][0]["change_pct"], "10")
        self.assertEqual(scan(root, new_folder, self.today, {}), result)

    def test_rejects_late_or_unrelated_documented_catalyst(self):
        key = "shares/X@EQBR"
        mover = {"key": key, "baseline_session": "2026-12-08", "session": self.close, "market": "shares"}
        receipt = {"id": "S1", "url": "https://kase.kz/example", "kind": "exchange", "keys": [key],
                   "title": "Public release", "fact": "The exchange published an announcement.",
                   "upstream": "Exchange example", "published_at": "2026-12-09T19:00:00+05:00",
                   "retrieved_at": "2026-12-10T08:07:00+05:00"}
        answer = {"confidence": "documented", "finding": "Strong claim", "counterevidence": "Other explanation",
                  "source_ids": ["S1"], "tool_calls": [], "searches": []}
        raw = {"sources": [receipt], "searches": []}
        with self.assertRaisesRegex(ValueError, "timed primary source"):
            validate_answer(answer, "review", [key], admit_evidence(raw, [mover], self.today)["sources"])
        receipt["published_at"] = "2026-12-09T12:00:00+05:00"
        accepted = admit_evidence(raw, [mover], self.today)["sources"]
        self.assertEqual(validate_answer(answer, "review", [key], accepted)["confidence"], "documented")
        answer["source_ids"] = ["S2"]
        with self.assertRaises(ValueError):
            validate_answer(answer, "review", [key], accepted)
