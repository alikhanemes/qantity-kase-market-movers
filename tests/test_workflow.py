"""Run the real persistent job DAG with synthetic opinions and all 24 names."""
import csv
import json
import os
import shutil
import tomllib
import unittest
from collections import Counter
from datetime import date
from pathlib import Path
from unittest.mock import patch

from test_data import scratch_directory
from qantity.common import cutoff_for, digest, read_json, write_json
from qantity.runner import prepare
from qantity.workflow import GUARDS, Workflow, fixture_result

PROJECT = Path(__file__).resolve().parents[1]


def copy_inputs(target):
    """Small input-only copy; no original cache, code, or vendor directories."""
    original = PROJECT / "All encompassing run #01"
    paths = [Path("watchlist_24.csv"), Path("selection_policy.json")]
    with (original / "watchlist_24.csv").open(encoding="utf-8-sig", newline="") as handle:
        paths += [Path(row["profile"]) for row in csv.DictReader(handle)]
    changes = PROJECT / "config" / "watchlist.json"
    paths += [Path("tickers") / row["ticker"] / "profile.md" for row in read_json(changes)["added"]]
    for relative in paths:
        dest = target / "All encompassing run #01" / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original / relative, dest)
    (target / "config").mkdir()
    shutil.copyfile(PROJECT / "config" / "rules.json", target / "config" / "rules.json")
    shutil.copyfile(changes, target / "config" / changes.name)
    (target / "portfolio").mkdir()
    portfolio = target / "portfolio" / "current portfolio status.md"
    portfolio.write_text("# Current portfolio status\n\n| Ticker / venue | Quantity held | Purchase date | Purchase price per share | Currency |\n|---|---:|---|---:|---|\n| KSPI / KASE | 7 | 2026-11-20 | 39991.23 | KZT |\n\n- Available KZT: 98765.43\n- Available USD: 123.45\n", encoding="utf-8")
    # Date test inputs before cutoff; canary balances must never enter outsider packet.
    before = cutoff_for(date(2026, 11, 26)).timestamp() - 3600
    os.utime(portfolio, (before, before))


class WorkflowTests(unittest.TestCase):
    def test_blocked_results_neither_advance_nor_surface_as_completed_reviews(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            prepare(root, run, day, fixture=True)
            flow = Workflow(run)
            blocked = next(iter(flow.state["jobs"]))
            for job_id in flow.state["jobs"]:
                result = fixture_result(flow, job_id)
                if job_id == blocked:
                    result.update(status="blocked", facts=[], gaps=["Restricted tool inherited"])
                flow.ingest(job_id, result)
            self.assertEqual(flow.state["jobs"][blocked]["status"], "blocked")
            self.assertNotIn(blocked, flow.results("worker"))
            self.assertEqual(flow.advance(), [])
            self.assertFalse(flow.complete("worker"))
            self.assertTrue(all(job["phase"] == "worker" for job in flow.state["jobs"].values()))
            flow.state["jobs"][blocked]["status"] = "complete"
            flow.save()
            self.assertEqual(Workflow(run).state["jobs"][blocked]["status"], "blocked")

    def test_proposals_reject_future_undated_and_wrong_currency_evidence(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            prepare(root, run, day, fixture=True)
            flow = Workflow(run)
            flow.add("audit_council", "broker_guard", "council", {})
            valid = {"ticker": "HSBK", "venue": "KASE", "currency": "KZT", "side": "BUY",
                     "source_refs": [{"source_url": "https://kase.kz/example", "time": "2026-11-26T07:00:00+05:00"}]}
            result = fixture_result(flow, "audit_council")
            result["proposals"] = [valid]
            flow.validate("audit_council", result)
            cases = [dict(valid, source_refs=[{"source_url": "https://kase.kz/example", "time": "2026-11-26T09:00:00+05:00"}]),
                     dict(valid, source_refs=[{"source_url": "https://kase.kz/example"}]),
                     dict(valid, source_refs=["https://kase.kz/example"]),
                     dict(valid, currency="USD")]
            for invalid in cases:
                with self.subTest(proposal=invalid), self.assertRaises(ValueError):
                    flow.validate("audit_council", dict(result, proposals=[invalid]))

    def test_council_disagreement_on_numeric_exit_and_cancellation_excludes_order(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            prepare(root, run, day, fixture=True)
            flow = Workflow(run)
            proposal = {"ticker": "HSBK", "venue": "KASE", "currency": "KZT", "side": "BUY", "quantity": 1,
                        "limit_price": 100, "trigger": "breakout", "invalidation": "below stop",
                        "holding_period": "one day", "stop_price": 90, "when": "cancel at 10:00", "order_type": "LIMIT"}
            for field, alternative in (("stop_price", 80), ("when", "cancel at 16:00"), ("order_type", "MARKET")):
                with self.subTest(field=field):
                    council = {role + "_council": {"proposals": [dict(proposal)], "disagreements": []} for role in GUARDS}
                    council["strategist_guard_council"]["proposals"][0][field] = alternative
                    with patch.object(flow, "results", side_effect=lambda phase: council if phase == "council" else {}):
                        agreed, _, disagreements = flow.council_result()
                    self.assertEqual(agreed, [])
                    self.assertTrue(disagreements)
            # Different independent explanations/sources do not change execution agreement.
            council = {role + "_council": {"proposals": [dict(proposal, reason=role, source_refs=[role])], "disagreements": []} for role in GUARDS}
            with patch.object(flow, "results", side_effect=lambda phase: council if phase == "council" else {}):
                agreed, _, _ = flow.council_result()
            self.assertEqual(len(agreed), 1)

    def test_resume_after_prepare_saved_state_before_worker_initialization(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            with patch("qantity.runner.Workflow.initialize_workers", side_effect=OSError("simulated interruption")):
                with self.assertRaises(OSError):
                    prepare(root, run, day, fixture=True)
            interrupted = read_json(run / "state.json")
            self.assertEqual(interrupted["status"], "running")
            self.assertEqual(interrupted["jobs"], {})
            prepare(root, run, day, fixture=True)
            recovered = Workflow(run)
            self.assertTrue(recovered.advance())
            self.assertEqual(len(recovered.state["jobs"]), 24)
            self.assertEqual(recovered.state["search_reserved"], 24)

    def test_resume_recovers_valid_result_saved_before_state_commit(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            prepare(root, run, day, fixture=True)
            flow = Workflow(run)
            job = flow.ready()[0]["job_id"]
            result = fixture_result(flow, job)
            budget = flow.state["search_reserved"]
            with patch.object(flow, "save", side_effect=OSError("simulated interruption")):
                with self.assertRaises(OSError):
                    flow.ingest(job, result)
            saved = (run / "results" / (job + ".json")).read_bytes()
            self.assertEqual(read_json(run / "state.json")["jobs"][job]["status"], "pending")
            recovered = Workflow(run)
            ready = recovered.advance()
            self.assertEqual(recovered.state["jobs"][job]["status"], "complete")
            self.assertNotIn(job, [j["job_id"] for j in ready])
            self.assertEqual(recovered.state["search_reserved"], budget)
            self.assertEqual((run / "results" / (job + ".json")).read_bytes(), saved)

    def test_report_failure_does_not_mark_run_complete(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            prepare(root, run, day, fixture=True)
            flow = Workflow(run)
            for _ in range(50):
                ready = flow.advance()
                if flow.state["status"] == "ready_to_assemble":
                    break
                for job in ready:
                    flow.ingest(job["job_id"], fixture_result(flow, job["job_id"]))
            self.assertEqual(flow.state["status"], "ready_to_assemble")
            from qantity.report import assemble
            with patch("qantity.report.append_hypotheses", side_effect=OSError("simulated log write failure")):
                with self.assertRaises(OSError):
                    assemble(run)
            failed = read_json(run / "state.json")
            self.assertNotEqual(failed["status"], "complete")
            self.assertIsNone(failed["completion_time"])
            self.assertTrue(assemble(run).exists())
            self.assertEqual(read_json(run / "state.json")["status"], "complete")

    def test_outsider_definition_disables_private_tool_surfaces(self):
        definition = tomllib.loads((PROJECT / "config" / "agents" / "qantity_outsider.toml").read_text(encoding="utf-8"))
        self.assertEqual(definition["model"], "gpt-6.1-sol")
        self.assertEqual(definition["model_reasoning_effort"], "medium")
        for feature in ("shell_tool", "apps", "plugins", "memories", "request_permissions_tool"):
            self.assertIs(definition["features"][feature], False)
        self.assertIs(definition["skills"]["bundled"]["enabled"], False)
        self.assertIs(definition["skills"]["include_instructions"], False)
        self.assertIn("Use only the compact packet", definition["developer_instructions"])
        self.assertIn("Local filesystem, shell, apps, plugins and memories are disabled", definition["developer_instructions"])

    def test_24_jobs_batches_corrections_independence_resume_and_preservation(self):
        with scratch_directory() as root:
            copy_inputs(root)
            before = {str(p.relative_to(root)): digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()}
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            state = prepare(root, run, day, fixture=True, cap=3)
            self.assertEqual(len(state["jobs"]), 24)
            self.assertEqual({j["phase"] for j in state["jobs"].values()}, {"worker"})
            flow = Workflow(run)
            first_wave = flow.advance()
            self.assertEqual(len(first_wave), 3)
            first_id = first_wave[0]["job_id"]
            flow.ingest(first_id, fixture_result(flow, first_id))
            saved_card = (run / "results" / (first_id + ".json")).read_bytes()
            reserved = flow.state["search_reserved"]
            resumed = prepare(root, run, day, fixture=True, cap=6)
            self.assertEqual(resumed["search_reserved"], reserved)
            self.assertEqual(resumed["jobs"][first_id]["status"], "complete")
            flow = Workflow(run)
            self.assertNotIn(first_id, [job["job_id"] for job in flow.advance()])
            self.assertEqual((run / "results" / (first_id + ".json")).read_bytes(), saved_card)
            for _ in range(50):
                ready = flow.advance()
                if flow.state["status"] == "ready_to_assemble":
                    break
                self.assertTrue(ready, "DAG stalled before council completion")
                self.assertLessEqual(len(ready), 3)
                for job in ready:
                    flow.ingest(job["job_id"], fixture_result(flow, job["job_id"]))
            self.assertEqual(flow.state["status"], "ready_to_assemble")
            counts = Counter(job["phase"] for job in flow.state["jobs"].values())
            self.assertEqual(counts["worker"], 24)
            self.assertEqual(counts["checker"], 3)
            self.assertEqual(counts["first_pass"], 3)
            self.assertEqual(counts["outsider"], 1)
            self.assertEqual(counts["verify"], 1)
            self.assertEqual(counts["challenge"], 1)
            self.assertEqual(counts["reassess"], 1)
            self.assertEqual(counts["council"], 3)
            checker_packets = [read_json(run / "packets" / f"checker_{n}.json") for n in (1, 2, 3)]
            self.assertEqual([len(p["tickers"]) for p in checker_packets], [8, 8, 8])
            coverage = [t for packet in checker_packets for t in packet["tickers"]]
            self.assertEqual(len(set(coverage)), 24)
            self.assertEqual(set(coverage), {w["ticker"] for w in flow.watch})
            flag = read_json(run / "corrections" / "flags.json")[0]
            self.assertTrue(flag["material"])
            self.assertIn("currency", flag["reason"])
            verification = next(iter(flow.results("verify").values()))
            self.assertEqual(verification["resolution"], "corrected")
            self.assertEqual(next(iter(flow.results("challenge").values()))["verdict"], "accepted")
            self.assertEqual(set(flow.results("reassess")), {"price_guard_reassess"})
            planted_card = flow.results("worker")["worker_" + flow.watch[0]["ticker"]]
            self.assertEqual(planted_card["facts"][0]["claim"], "Fixture currency is USD")
            self.assertEqual((run / "results" / (first_id + ".json")).read_bytes(), saved_card)
            # Each initial guard packet carries the same portfolio and no peers' opinions.
            guards = [read_json(run / "packets" / (role + "_first.json")) for role in GUARDS]
            self.assertEqual(len({digest(packet["portfolio"]) for packet in guards}), 1)
            for packet in guards:
                self.assertNotIn("opening_reviews", packet)
                self.assertNotIn("outsider", packet)
            self.assertNotIn("research", guards[2])
            self.assertEqual(guards[0]["research"], [])
            self.assertEqual(guards[1]["research"], [])
            for role in ("broker_guard", "strategist_guard"):
                result = flow.results("first_pass")[role + "_first"]
                self.assertTrue(all(p["position"] == "abstain" for p in result["positions"]))
                self.assertEqual(result["proposals"], [])
            outsider = read_json(run / "packets" / "outsider_first.json")
            self.assertEqual(set(outsider["watchlist"][0]), {"ticker", "issuer", "market", "currency"})
            self.assertEqual([w["ticker"] for w in outsider["watchlist"]], sorted(w["ticker"] for w in flow.watch))
            self.assertEqual(list(outsider["features"]), sorted(outsider["features"]))
            self.assertEqual(list(outsider["market"]), sorted(outsider["market"]))
            forbidden_keys = {"portfolio", "holdings", "purchase_price", "purchase_price_per_share", "cash", "balances", "open_orders", "rank", "score", "profile", "opening_reviews", "proposals"}
            def inspect(value):
                if isinstance(value, dict):
                    self.assertFalse(set(value).intersection(forbidden_keys))
                    for child in value.values():
                        inspect(child)
                elif isinstance(value, list):
                    for child in value:
                        inspect(child)
            inspect(outsider)
            text = json.dumps(outsider)
            for canary in ("98765.43", "123.45", "39991.23"):
                self.assertNotIn(canary, text)
            self.assertIn("No portfolio", outsider["independence"])
            self.assertIn("local files", outsider["independence"])
            self.assertIn("plugins", outsider["independence"])
            from qantity.report import assemble
            brief = assemble(run).read_text(encoding="utf-8")
            self.assertIn("No opening orders", brief)
            self.assertIn("FIXTURE", brief)
            self.assertEqual(read_json(run / "council.json")["orders"], [])
            hypotheses_before = (run / "hypotheses.jsonl").read_bytes()
            assemble(run)
            self.assertEqual((run / "hypotheses.jsonl").read_bytes(), hypotheses_before)
            for relative, expected in before.items():
                self.assertEqual(digest((root / relative).read_bytes()), expected, relative)

    def test_closed_day_never_launches_workers_or_collectors(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 28)  # Saturday in the synthetic calendar.
            run = root / "runs" / str(day)
            with patch("qantity.runner.collect_market", side_effect=AssertionError("Collector must not run")), patch("qantity.runner.import_sources", side_effect=AssertionError("Importer must not run")), patch("qantity.runner.Workflow.initialize_workers", side_effect=AssertionError("Workers must not launch")):
                state = prepare(root, run, day, fixture=True)
            self.assertEqual(state["status"], "closed")
            self.assertEqual(state["jobs"], {})
            self.assertFalse(run.exists())
            self.assertIn("no agents launched", state["calendar"]["reason"])

    def test_unknown_official_calendar_fails_closed(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            state = prepare(root, run, day, fixture=False, network=False)
            self.assertEqual(state["status"], "unknown")
            self.assertEqual(state["jobs"], {})
            self.assertFalse(run.exists())

    def test_instrument_closure_preserves_local_trading(self):
        with scratch_directory() as root:
            copy_inputs(root)
            day = date(2026, 11, 26)
            run = root / "runs" / str(day)
            notice = root / "notice.json"
            write_json(notice, {"closures": [{"start": "2026-11-26", "end": "2026-11-26", "market": "KASE Global", "currency": "USD", "reason": "Fixture USD holiday"}]})
            state = prepare(root, run, day, fixture=True, notice_file=notice)
            self.assertEqual(state["status"], "running")
            statuses = state["calendar"]["instrument_status"]
            self.assertEqual(statuses["HSBK"]["status"], "open")
            self.assertEqual(statuses["GOOG_KZ"]["status"], "closed")
            self.assertEqual(len(state["jobs"]), 24)


if __name__ == "__main__":
    unittest.main()
