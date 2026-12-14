import json
import unittest
from datetime import date, timedelta
from unittest.mock import patch

from qantity.calendar import CALENDAR_URL, preflight, scheduled_calendar
from qantity.common import cutoff_for, read_json, write_json
from qantity.morning import build_morning, collect_disclosures
from qantity.research import import_sources
from qantity.runner import main
from test_data import scratch_directory
from test_workflow import copy_inputs


class MorningTests(unittest.TestCase):
    day = date(2026, 11, 26)
    cutoff = cutoff_for(day)

    def saved_calendar(self, run, work):
        dates = [self.day - timedelta(days=n) for n in range(42, 0, -1)]
        dates = [day.isoformat() for day in dates if day.weekday() < 5]
        rows = [{"date0": day, "is_work": True} for day in dates]
        rows.append({"date0": str(self.day), "is_work": work, "is_holiday_usd": True})
        write_json(run / "inputs" / "calendar_raw.json",
                   {"rows": rows, "source_url": CALENDAR_URL, "retrieved_at": self.cutoff.isoformat()})
        return dates[-21:]

    def test_working_day_publishes_all_watchlist_rows_without_notice_or_agent_outputs(self):
        with scratch_directory() as root:
            copy_inputs(root)
            run = root / "runs" / str(self.day)
            dates = self.saved_calendar(run, True)
            market = {"KSPI": {"bars": [
                {"date": day, "state": "traded", "close": 100 + i, "turnover_kzt": 5000,
                 "source_url": "https://kase.kz/en/investors/shares/KSPI"}
                for i, day in enumerate(dates)
            ]}}
            with patch("qantity.morning.now", return_value=self.cutoff + timedelta(hours=2)), \
                    patch("qantity.morning.collect_market", return_value=market):
                report = build_morning(root, run, self.day, network=False)
            result = read_json(run / "monitoring" / "snapshot.json")
            self.assertEqual(len(result["watchlist"]), 24)
            self.assertEqual(result["calendar"]["instrument_status"]["KSPI"]["status"], "unverified")
            self.assertEqual(result["calendar"]["instrument_status"]["GOOG_KZ"]["status"], "restricted")
            brief = report.read_text(encoding="utf-8")
            self.assertIn("120.00 KZT", brief)
            self.assertIn("No opening orders", brief)
            self.assertGreater(result["started_at"], result["cutoff"])
            self.assertFalse((run / "packets").exists())

    def test_scheduled_preflight_preserves_the_observed_start_and_skips_closed_or_unknown(self):
        for row, status in ((True, 'open'), (False, 'closed'), (None, 'unknown')):
            with self.subTest(status=status), scratch_directory() as root:
                run = root / 'runs' / str(self.day)
                calendar = {'rows': [] if row is None else [{'date0': str(self.day), 'is_work': row}],
                            'source_url': CALENDAR_URL, 'retrieved_at': self.cutoff.isoformat()}
                with patch('qantity.calendar.now', return_value=self.cutoff + timedelta(seconds=7)), \
                        patch('qantity.calendar.retrieve_calendar', return_value=calendar):
                    result = scheduled_calendar(run, self.day)
                self.assertEqual(result['status'], status)
                self.assertEqual(result['start_delay_seconds'], 7)
                self.assertEqual(run.exists(), status == 'open')
                if status == 'open':
                    with patch('qantity.calendar.now', return_value=self.cutoff + timedelta(minutes=4)), \
                            patch('qantity.calendar.retrieve_calendar', side_effect=AssertionError):
                        self.assertEqual(scheduled_calendar(run, self.day), result)

    def test_scheduled_calendar_reuses_only_recent_official_receipt_if_refresh_fails(self):
        with scratch_directory() as root:
            run = root / 'runs' / str(self.day)
            previous = run.parent / str(self.day - timedelta(days=1))
            calendar = {'rows': [{'date0': str(self.day), 'is_work': True}], 'source_url': CALENDAR_URL}
            with patch('qantity.calendar.now', return_value=self.cutoff), \
                    patch('qantity.calendar.retrieve_calendar', side_effect=OSError('Unavailable')):
                calendar['retrieved_at'] = (self.cutoff - timedelta(days=2)).isoformat()
                write_json(previous / 'inputs/calendar_raw.json', calendar)
                self.assertEqual(scheduled_calendar(run, self.day)['status'], 'unknown')
                self.assertFalse(run.exists())
                calendar['retrieved_at'] = (self.cutoff - timedelta(hours=23)).isoformat()
                write_json(previous / 'inputs/calendar_raw.json', calendar)
                self.assertEqual(scheduled_calendar(run, self.day)['calendar_refresh_gap'], 'Unavailable')
                self.assertEqual(read_json(run / 'inputs/calendar_raw.json'), calendar)

    def test_closed_and_unknown_calendar_skip_market_and_portfolio(self):
        for closed in (True, False):
            with self.subTest(closed=closed), scratch_directory() as root:
                copy_inputs(root)
                run = root / "runs" / str(self.day)
                calendar = {"rows": [{"date0": str(self.day), "is_work": False}] if closed else [],
                            "source_url": CALENDAR_URL, "retrieved_at": self.cutoff.isoformat()}
                with patch("qantity.morning.now", return_value=self.cutoff), \
                        patch("qantity.calendar.retrieve_calendar", return_value=calendar), \
                        patch("qantity.morning.collect_market") as market, \
                        patch("qantity.morning.read_portfolio") as portfolio:
                    report = build_morning(root, run, self.day, network=True)
                market.assert_not_called()
                portfolio.assert_not_called()
                self.assertIn("Research skipped", report)
                self.assertFalse(run.exists())

    def test_calendar_cli_skips_closed_days_without_creating_run(self):
        with scratch_directory() as root:
            day = str(self.day)
            calendar = {"rows": [{"date0": day, "is_work": False}],
                        "source_url": CALENDAR_URL, "retrieved_at": self.cutoff.isoformat()}
            for command in ("calendar-fetch", "morning", "prepare", "import-research"):
                with self.subTest(command=command), \
                        patch("qantity.calendar.retrieve_calendar", return_value=calendar), \
                        patch("builtins.print") as output:
                    main([command, "--date", day, "--root", str(root), "--network"])
                    self.assertEqual(json.loads(output.call_args.args[0])["status"], "closed")
                    self.assertFalse((root / "runs" / day).exists())

    def test_report_only_receipt_cannot_verify_cash_scope(self):
        with scratch_directory() as run:
            self.saved_calendar(run, True)
            receipt = {"as_of": self.cutoff.isoformat(), "instrument_scope_status": "unknown",
                       "sources": [{"url": "https://kase.kz/example", "published_at": self.cutoff.isoformat()}]}
            self.assertEqual(preflight(run, self.day, self.cutoff, [], receipt)["status"], "unknown")

    def test_partial_notice_review_marks_the_unverified_ticker(self):
        with scratch_directory() as run:
            self.saved_calendar(run, True)
            watch = [{"ticker": ticker, "market": "KASE local", "currency": "KZT"}
                     for ticker in ("KSPI", "HSBK")]
            receipt = {"as_of": self.cutoff.isoformat(), "instrument_scope_status": "partial",
                       "unverified_tickers": ["KSPI"],
                       "sources": [{"url": "https://kase.kz/example", "published_at": self.cutoff.isoformat()}]}
            calendar = preflight(run, self.day, self.cutoff, watch, receipt)
            self.assertEqual(calendar["instrument_status"]["HSBK"]["status"], "open")
            self.assertEqual(calendar["instrument_status"]["KSPI"]["status"], "unverified")

    def test_disclosures_keep_only_exact_tickers_published_by_cutoff(self):
        rows = [
            {"id": 11, "language": "en", "create_datetime": "2026-11-26T07:59:00",
             "subject": "Listing announcement", "body": "<p>CCBNp</p>"},
            {"id": 12, "language": "en", "create_datetime": "2026-11-26T08:01:00",
             "subject": "After cutoff CCBNp"},
            {"id": 13, "language": "en", "create_datetime": "2026-11-26T07:00:00",
             "subject": "Different code CCBNp1"},
            {"id": 14, "language": "en", "create_datetime": "2026-11-26T07:00:00",
             "subject": "Wrong case CCBNP"},
            {"id": 15, "language": "en", "subject": "Undated CCBNp"},
            {"id": 16, "language": "en", "create_datetime": "2026-11-26", "subject": "Date only CCBNp"},
        ]
        with scratch_directory() as run, patch("qantity.morning.fetch_cached", return_value=(
                json.dumps({"results": rows, "count": len(rows)}).encode(),
                {"retrieved_at": self.cutoff.isoformat()})):
            news, coverage = collect_disclosures(run, self.cutoff, ["CCBN", "CCBNp"], network=True)
        self.assertFalse(coverage["gaps"])
        self.assertEqual([item["tickers"] for item in news], [["CCBNp"]])
        self.assertEqual(news[0]["published_at"], "2026-11-26T07:59:00+05:00")

    def test_reviewers_receive_public_headline_context_without_the_private_snapshot(self):
        with scratch_directory() as root:
            run = root / "runs" / str(self.day)
            headline = {"title": "Published release", "tickers": ["KSPI"],
                        "source_url": "https://kase.kz/en/information/news/show/12",
                        "published_at": self.cutoff.isoformat(), "private_note": "never copied"}
            write_json(run / "monitoring" / "snapshot.json", {
                "cutoff": self.cutoff.isoformat(), "calendar": {"status": "open"},
                "disclosure_coverage": {"retrieved_at": self.cutoff.isoformat()},
                "disclosures": [headline], "portfolio": {"private_note": "never copied"},
            })
            public = import_sources(root, run, self.cutoff)["public"]
        self.assertEqual(len(public), 1)
        self.assertEqual(public[0]["tickers"], ["KSPI"])
        self.assertFalse(public[0]["actionable"])
        self.assertNotIn("never copied", json.dumps(public))


if __name__ == "__main__":
    unittest.main()
