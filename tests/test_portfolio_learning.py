"""Risk and evaluation invariants, using synthetic data only."""
import json
import os
import shutil
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from qantity.learning import append_evaluations, append_hypotheses, evaluate_hypothesis
from qantity.portfolio import read_portfolio, size_council


ASTANA = timezone(timedelta(hours=5))
CUTOFF = datetime(2026, 11, 26, 8, tzinfo=ASTANA)
WORKSPACE = Path(__file__).resolve().parents[1]


class temporary_directory:
    """Workspace-scoped test folder with default inherited Windows ACLs."""
    def __init__(self):
        self.path = WORKSPACE / (".qantity-test-" + uuid.uuid4().hex)
        self.path.mkdir()
        self.name = str(self.path)

    def __enter__(self):
        return self.name

    def __exit__(self, *unused):
        self.cleanup()

    def cleanup(self):
        target = self.path.resolve()
        assert target.is_relative_to(WORKSPACE) and target != WORKSPACE
        if target.exists():
            shutil.rmtree(target)


TEMPLATE = """# Current portfolio status

| Ticker / venue | Quantity held | Purchase date | Purchase price per share | Currency |
|---|---:|---|---:|---|
{rows}
- Available KZT: 150,000.00
- Available USD: 270.59
"""


def snapshot(cash=1000, quantity=10):
    return {"status": "current", "cutoff": CUTOFF.isoformat(), "holdings_complete": True, "open_orders_complete": True,
            "holdings": [{"ticker": "AAA", "venue": "KASE", "quantity": quantity}],
            "cash": {"KZT": cash, "USD": 50}, "fills": [], "open_orders": []}


def proposal(ticker="AAA", **changes):
    result = {"ticker": ticker, "venue": "KASE", "currency": "KZT", "side": "BUY",
              "quantity": 8, "limit_price": 100, "lot_size": 1, "fee_rate": 0.01,
              "minimum_fee": 1, "estimated_slippage_bps": 10, "reason": "Synthetic test",
              "trigger": "Above 100", "invalidation": "Below 95", "holding_period": "1 session",
              "live_conditions": ["Confirm displayed depth"], "guard": "price_action",
              "source_refs": ["fixture-only"], "max_spread_bps": 30,
              "max_participation": 0.01, "agreed": True}
    result.update(changes)
    return result


def features(*tickers):
    return {ticker: {"avg_turnover_20": 1_000_000, "currency": "KZT", "venue": "KASE"} for ticker in tickers}


def setup(**changes):
    result = proposal()
    result.update(trigger_price=100, stop_price=95, target_price=110, holding_sessions=1,
                  limit_price=101, quantity=2, fee_rate=0.001, minimum_fee=1,
                  estimated_slippage_bps=0, session_date="2026-11-26")
    result.update(changes)
    return result


def bar(**changes):
    result = {"date": "2026-11-26", "open": 100, "high": 108, "low": 98, "close": 105,
              "ticker": "AAA", "venue": "KASE", "currency": "KZT", "trade_count": 100}
    result.update(changes)
    return result


class PortfolioReadTests(unittest.TestCase):
    def setUp(self):
        self.temp = temporary_directory()
        self.root = Path(self.temp.name)
        (self.root / "portfolio").mkdir()
        self.path = self.root / "portfolio" / "current portfolio status.md"

    def tearDown(self):
        self.temp.cleanup()

    def write(self, rows="", age=1, sidecar=None):
        self.path.write_text(TEMPLATE.format(rows=rows), encoding="utf-8")
        saved = (CUTOFF - timedelta(hours=age)).timestamp()
        os.utime(self.path, (saved, saved))
        if sidecar is not None:
            path = self.path.parent / "asof.json"
            path.write_text(json.dumps(sidecar), encoding="utf-8")
            os.utime(path, (saved, saved))

    def test_missing_and_empty_are_not_zero_holdings(self):
        self.assertEqual(read_portfolio(self.root, CUTOFF)["status"], "missing")
        self.write()
        before = self.path.read_bytes()
        result = read_portfolio(self.root, CUTOFF)
        self.assertEqual(result["status"], "holdings_unknown")
        self.assertEqual(result["cash"]["USD"], 270.59)
        self.assertFalse(result["holdings_complete"])
        self.assertFalse(result["open_orders_complete"])
        self.assertEqual(before, self.path.read_bytes())

    def test_empty_table_cannot_be_declared_complete(self):
        self.write(sidecar={"as_of": (CUTOFF - timedelta(hours=1)).isoformat(),
                            "holdings_complete": True, "open_orders_complete": True, "open_orders": []})
        result = read_portfolio(self.root, CUTOFF)
        self.assertEqual(result["status"], "holdings_unknown")
        self.assertFalse(result["holdings_complete"])

    def test_lots_fills_and_orders_are_distinct(self):
        rows = "| AAA / KASE | 2 | 2026-11-20 | 90 | KZT |\n| AAA / KASE | 3 | 2026-11-25 | 95 | KZT |"
        self.write(rows, sidecar={"as_of": (CUTOFF - timedelta(hours=1)).isoformat(),
                                 "holdings_complete": True, "open_orders_complete": True,
                                 "fills_complete": True, "fills": [{"id": "F1"}], "open_orders": []})
        result = read_portfolio(self.root, CUTOFF)
        self.assertEqual(result["status"], "current")
        self.assertEqual(len(result["holdings"]), 2)
        self.assertEqual(result["fills"], [{"id": "F1"}])
        self.assertEqual(result["open_orders"], [])

    def test_future_save_and_stale_asof_block(self):
        self.write(age=-1)
        self.assertEqual(read_portfolio(self.root, CUTOFF)["status"], "historical_unavailable")
        self.write(age=48)
        self.assertEqual(read_portfolio(self.root, CUTOFF)["status"], "stale")

    def test_sidecar_saved_after_cutoff_is_unavailable(self):
        self.write()
        path = self.path.parent / "asof.json"
        path.write_text(json.dumps({"as_of": CUTOFF.isoformat()}), encoding="utf-8")
        future = (CUTOFF + timedelta(minutes=1)).timestamp()
        os.utime(path, (future, future))
        self.assertEqual(read_portfolio(self.root, CUTOFF)["status"], "historical_unavailable")

    def test_complete_orders_requires_explicit_list(self):
        self.write("| AAA / KASE | 1 | 2026-11-20 | 90 | KZT |", sidecar={
            "as_of": (CUTOFF - timedelta(hours=1)).isoformat(),
            "holdings_complete": True, "open_orders_complete": True})
        self.assertEqual(read_portfolio(self.root, CUTOFF)["status"], "invalid")


class SizingTests(unittest.TestCase):
    def test_cash_cannot_be_spent_twice_and_fees_are_reserved(self):
        result = size_council([proposal(), proposal("BBB")], snapshot(), {}, set(), features("AAA", "BBB"))
        self.assertEqual([item["quantity"] for item in result["orders"]], [8, 1])
        self.assertEqual(result["reservations"]["new_order_cash"]["KZT"], 909)
        self.assertEqual(result["reservations"]["remaining_cash"]["KZT"], 91)

    def test_two_sales_cannot_sell_same_shares_twice(self):
        result = size_council([proposal(side="SELL"), proposal(side="SELL")], snapshot(quantity=10), {}, set(), features("AAA"))
        self.assertEqual(sum(item["quantity"] for item in result["orders"]), 10)
        self.assertEqual(result["reservations"]["remaining_shares"]["AAA / KASE"], 0)

    def test_sales_and_fx_do_not_create_opening_buying_power(self):
        result = size_council([proposal(side="SELL"), proposal("BBB", quantity=1)], snapshot(cash=10), {}, set(), features("AAA", "BBB"))
        self.assertEqual(len(result["orders"]), 1)
        self.assertEqual(result["orders"][0]["side"], "SELL")
        self.assertEqual(result["reservations"]["remaining_cash"]["KZT"], 2)
        self.assertEqual(result["reservations"]["remaining_cash"]["USD"], 50)

    def test_existing_orders_reserve_cash_and_shares(self):
        portfolio = snapshot()
        portfolio["open_orders"] = [proposal(quantity=5), proposal(side="SELL", quantity=4)]
        result = size_council([proposal(side="SELL"), proposal("BBB")], portfolio, {}, set(), features("AAA", "BBB"))
        self.assertEqual(result["orders"][0]["quantity"], 6)
        self.assertEqual(result["orders"][1]["quantity"], 4)
        self.assertEqual(result["reservations"]["existing_order_cash"]["KZT"], 509)

    def test_unknown_open_orders_and_unknown_fees_prevent_plan(self):
        portfolio = snapshot()
        portfolio["open_orders_complete"] = False
        self.assertFalse(size_council([proposal()], portfolio, {}, set(), features("AAA"))["orders"])
        self.assertFalse(size_council([proposal(fee_rate=None)], snapshot(), {}, set(), features("AAA"))["orders"])

    def test_unknown_liquidity_lot_and_spread_threshold_exclude(self):
        for change in ({"lot_size": None}, {"max_spread_bps": None}, {"agreed": False}):
            self.assertFalse(size_council([proposal(**change)], snapshot(), {}, set(), features("AAA"))["orders"])
        self.assertFalse(size_council([proposal()], snapshot(), {}, set(), {})["orders"])

    def test_three_order_cap_closures_and_lot_rounding(self):
        names = ["AAA", "BBB", "CCC", "DDD"]
        result = size_council([proposal(name, quantity=2) for name in names], snapshot(cash=10000), {}, set(), features(*names))
        self.assertEqual(len(result["orders"]), 3)
        self.assertFalse(size_council([proposal()], snapshot(), {}, {"AAA"}, features("AAA"))["orders"])
        result = size_council([proposal(quantity=10, lot_size=5)], snapshot(cash=700), {}, set(), features("AAA"))
        self.assertEqual(result["orders"][0]["quantity"], 5)

    def test_minimum_fee_can_make_whole_lot_unaffordable(self):
        result = size_council([proposal(quantity=1, minimum_fee=20)], snapshot(cash=110), {}, set(), features("AAA"))
        self.assertFalse(result["orders"])

    def test_home_market_liquidity_cannot_size_local_order(self):
        data = features("AAA")
        data["AAA"]["venue"] = "NASDAQ"
        self.assertFalse(size_council([proposal()], snapshot(), {}, set(), data)["orders"])

    def test_currency_mismatch_needs_timestamped_fx(self):
        data = features("AAA")
        data["AAA"].update(currency="USD", turnover_currency="KZT")
        order = proposal(currency="USD", quantity=8, limit_price=5)
        self.assertFalse(size_council([order], snapshot(), {}, set(), data)["orders"])
        data["AAA"]["turnover_fx"] = {"from_currency": "KZT", "to_currency": "USD", "rate": 0.002,
                                        "timestamp": (CUTOFF - timedelta(hours=1)).isoformat(), "source": "fixture-FX"}
        result = size_council([order], snapshot(), {}, set(), data)
        self.assertEqual(result["orders"][0]["quantity"], 4)
        data["AAA"]["turnover_fx"]["timestamp"] = (CUTOFF + timedelta(minutes=1)).isoformat()
        self.assertFalse(size_council([order], snapshot(), {}, set(), data)["orders"])

    def test_stale_history_and_price_cap_exclude(self):
        data = features("AAA")
        data["AAA"]["stale"] = True
        self.assertFalse(size_council([proposal()], snapshot(), {}, set(), data)["orders"])
        self.assertFalse(size_council([proposal()], snapshot(), {"price_caps": {"KZT": 99}}, set(), features("AAA"))["orders"])


class LearningTests(unittest.TestCase):
    def test_hypotheses_and_evaluations_are_append_only_and_resumable(self):
        with temporary_directory() as root:
            first = append_hypotheses(root, [setup()], CUTOFF, CUTOFF)
            original = (Path(root) / "hypotheses.jsonl").read_bytes()
            second = append_hypotheses(root, [setup()], CUTOFF, CUTOFF + timedelta(hours=1))
            self.assertEqual(first[0]["id"], second[0]["id"])
            self.assertEqual(original, (Path(root) / "hypotheses.jsonl").read_bytes())
            evaluation = evaluate_hypothesis(first[0], [bar()])
            append_evaluations(root, [evaluation], CUTOFF)
            append_evaluations(root, [evaluation], CUTOFF + timedelta(days=1))
            self.assertEqual(len((Path(root) / "evaluations.jsonl").read_text().splitlines()), 1)
            self.assertEqual(original, (Path(root) / "hypotheses.jsonl").read_bytes())

    def test_daily_stop_and_target_is_indeterminate(self):
        result = evaluate_hypothesis(setup(), [bar(low=94, high=112)])
        self.assertEqual(result["status"], "indeterminate")
        self.assertIsNone(result["net_pnl"])
        self.assertFalse(result["fill"]["confirmed"])

    def test_same_bar_entry_exit_sequence_is_not_invented(self):
        result = evaluate_hypothesis(setup(), [bar(open=98, low=94, high=108)])
        self.assertEqual(result["status"], "indeterminate")

    def test_modeled_net_costs_and_baselines(self):
        result = evaluate_hypothesis(setup(), [bar()])
        self.assertEqual(result["status"], "paper_closed")
        self.assertEqual(result["fill"]["kind"], "simulated")
        self.assertEqual(result["net_pnl"], 8)
        self.assertEqual(result["fees"], 2)
        self.assertEqual(result["no_trade_benchmark"]["net_pnl"], 0)
        self.assertEqual(result["price_only_baseline"]["net_pnl"], 8)

    def test_slippage_reduces_result_and_old_bars_are_excluded(self):
        result = evaluate_hypothesis(setup(estimated_slippage_bps=10), [bar(date="2026-11-25", high=120), bar()])
        self.assertLess(result["net_pnl"], 8)
        self.assertEqual(result["fill"]["time"], "2026-11-26")

    def test_missing_history_and_zero_trades_do_not_invent_execution(self):
        self.assertEqual(evaluate_hypothesis(setup(), [])["status"], "insufficient_data")
        result = evaluate_hypothesis(setup(), [bar(trade_count=0)])
        self.assertEqual(result["status"], "not_triggered")
        self.assertFalse(result["fill"]["confirmed"])
        self.assertEqual(result["price_only_baseline"]["status"], "unfilled_zero_trade_session")

    def test_entry_expires_after_one_session(self):
        bars = [bar(open=98, high=99, low=97, close=98), bar(date="2026-11-27")]
        self.assertEqual(evaluate_hypothesis(setup(), bars)["status"], "not_triggered")

    def test_real_fills_are_separate_and_require_explicit_confirmation(self):
        hypothesis = {"id": "H1", "cutoff": CUTOFF.isoformat(), "setup": setup()}
        fills = [{"hypothesis_id": "H1", "ticker": "AAA", "venue": "KASE", "currency": "KZT",
                  "side": side, "quantity": 2, "price": price, "fee": 1,
                  "timestamp": f"2026-11-26T{hour}:00:00+05:00", "confirmed": True}
                 for side, price, hour in [("BUY", 100, "11"), ("SELL", 104, "15")]]
        result = evaluate_hypothesis(hypothesis, [bar()], fills)
        self.assertEqual(result["status"], "real_closed")
        self.assertEqual(result["net_pnl"], 6)
        self.assertEqual(result["paper_result"]["net_pnl"], 8)
        self.assertEqual(result["fill"]["kind"], "real")
        for fill in fills:
            fill["confirmed"] = False
        self.assertEqual(evaluate_hypothesis(hypothesis, [bar()], fills)["fill"]["kind"], "simulated")

    def test_late_records_are_labeled(self):
        with temporary_directory() as root:
            records = append_hypotheses(root, [setup()], CUTOFF, CUTOFF + timedelta(hours=3))
            self.assertTrue(records[0]["late"])
            result = evaluate_hypothesis(records[0], [bar()])
            self.assertEqual(result["eligibility"], "retrospective_only")

    def test_pre_open_record_can_use_earlier_data_cutoff(self):
        with temporary_directory() as root:
            records = append_hypotheses(root, [setup(market_open="2026-11-26T11:20:00+05:00")], CUTOFF, CUTOFF + timedelta(minutes=20))
            self.assertTrue(records[0]["recorded_after_cutoff"])
            self.assertFalse(records[0]["late"])

    def test_no_trade_is_logged_and_sales_need_position_reference(self):
        with temporary_directory() as root:
            records = append_hypotheses(root, [], CUTOFF, CUTOFF)
            self.assertEqual(evaluate_hypothesis(records[0], [])["status"], "no_trade")
        self.assertEqual(evaluate_hypothesis(setup(side="SELL"), [bar()])["status"], "insufficient_position_reference")

    def test_sale_compares_same_holding_and_fifo_actual_cost_basis(self):
        lots = [{"quantity": 1, "purchase_price": 80, "purchase_date": "2026-11-20", "currency": "KZT"},
                {"quantity": 2, "purchase_price": 90, "purchase_date": "2026-11-25", "currency": "KZT"}]
        idea = setup(side="SELL", reference_price=100, limit_price=99, purchase_lots=lots)
        result = evaluate_hypothesis(idea, [bar()])
        self.assertEqual(result["status"], "paper_sale_evaluated")
        self.assertEqual(result["fill"]["kind"], "simulated")
        self.assertFalse(result["fill"]["confirmed"])
        self.assertEqual(result["remaining_held_quantity"], 0)
        self.assertEqual(result["net_sale_proceeds"], 199)
        self.assertEqual(result["no_trade_benchmark"]["terminal_hold_value"], 210)
        self.assertEqual(result["net_pnl"], -11)
        self.assertEqual(result["sale_pnl_from_reference"], -1)
        self.assertEqual(result["realized_pnl_from_purchase_lots"], 29)
        self.assertEqual(result["price_only_baseline"]["net_pnl"], -11)

    def test_sale_can_use_entered_lots_as_reference_and_never_short(self):
        lots = [{"quantity": 2, "purchase_price": 80, "purchase_date": "2026-11-20", "currency": "KZT"}]
        idea = setup(side="SELL", limit_price=99, purchase_lots=lots)
        result = evaluate_hypothesis(idea, [bar()])
        self.assertEqual(result["reference_price"], 80)
        self.assertIn("purchase-lot cost", result["reference_kind"])
        idea["quantity"] = 3
        result = evaluate_hypothesis(idea, [bar()])
        self.assertEqual(result["status"], "incomplete_rules_or_data")
        self.assertIn("no short", result["reason"])

    def test_sale_ambiguous_recovery_is_indeterminate(self):
        idea = setup(side="SELL", reference_price=105, trigger_direction="below", trigger_price=100, limit_price=103)
        result = evaluate_hypothesis(idea, [bar(open=105, high=108, low=94, close=95)])
        self.assertEqual(result["status"], "indeterminate")
        self.assertIsNone(result["net_pnl"])
        self.assertFalse(result["fill"]["confirmed"])

    def test_sale_without_cost_basis_labels_realized_pnl_unknown(self):
        result = evaluate_hypothesis(setup(side="SELL", reference_price=100, limit_price=99), [bar()])
        self.assertEqual(result["status"], "paper_sale_evaluated")
        self.assertIsNone(result["realized_pnl_from_purchase_lots"])
        self.assertIn("cost_basis_gap", result)

    def test_sale_real_partial_fill_keeps_remaining_shares_and_paper_separate(self):
        idea = setup(side="SELL", reference_price=100, limit_price=99,
                     purchase_lots=[{"quantity": 2, "purchase_price": 80, "currency": "KZT"}])
        hypothesis = {"id": "SELL-H1", "cutoff": CUTOFF.isoformat(), "setup": idea}
        fills = [{"hypothesis_id": "SELL-H1", "ticker": "AAA", "venue": "KASE", "currency": "KZT",
                  "side": "SELL", "quantity": 1, "price": 104, "fee": 1,
                  "timestamp": "2026-11-26T11:30:00+05:00", "confirmed": True}]
        result = evaluate_hypothesis(hypothesis, [bar()], fills)
        self.assertEqual(result["status"], "real_sale_evaluated")
        self.assertEqual(result["fill"]["kind"], "real")
        self.assertEqual(result["remaining_held_quantity"], 1)
        self.assertEqual(result["net_pnl"], -2)
        self.assertEqual(result["realized_pnl_from_purchase_lots"], 23)
        self.assertEqual(result["paper_result"]["net_pnl"], -11)

    def test_sale_waits_for_complete_comparison_horizon(self):
        idea = setup(side="SELL", reference_price=100, limit_price=99, holding_sessions=2)
        result = evaluate_hypothesis(idea, [bar()])
        self.assertEqual(result["status"], "paper_sale_pending_horizon")
        self.assertIsNone(result["net_pnl"])
        self.assertEqual(result["net_sale_proceeds"], 199)


if __name__ == "__main__":
    unittest.main()
