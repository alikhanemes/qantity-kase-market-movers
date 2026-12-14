"""Append-only, timestamped hypotheses and conservative paper evaluation.

The original claim is never edited when its outcome becomes known. Daily bars
can support a price-touch simulation, never confirmation that an order filled.
No intrabar ordering is invented when entry, stop and target paths are unclear.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path


def _aware(value):
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamps require an explicit UTC offset")
    return parsed


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _records(path):
    if not path.exists():
        return []
    # A partial line is an error rather than permission to erase prior records.
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _append(path, records):
    if not records:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(_json(record) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def append_hypotheses(run_dir, setups, cutoff, now) -> list[dict]:
    """Persist originals once, with stable IDs so a resumed run is idempotent.

    ``market_open`` can be an offset-bearing timestamp in each setup. Record
    both cutoff and open lateness separately: an 08:05 hypothesis using an
    08:00 data cutoff can still be prospective when published before the open.
    An empty setup list records the explicit no-trade decision.
    """
    cutoff, now = _aware(cutoff), _aware(now)
    path = Path(run_dir) / "hypotheses.jsonl"
    existing = {record["fingerprint"]: record for record in _records(path)}
    output, new = [], []
    for setup in setups or [{"kind": "no_trade", "reason": "No setup cleared the stated conditions."}]:
        # JSON round-trip freezes the supplied data and rejects nonfinite values.
        setup = json.loads(_json(setup))
        fingerprint = hashlib.sha256(_json({"cutoff": cutoff.isoformat(), "setup": setup}).encode()).hexdigest()
        if fingerprint in existing:
            output.append(existing[fingerprint])
            continue
        market_open = _aware(setup["market_open"]) if setup.get("market_open") else None
        late_at_open = now >= market_open if market_open else None
        record = {"id": f"H-{cutoff:%Y%m%d}-{fingerprint[:16]}", "fingerprint": fingerprint,
                  "recorded_at": now.isoformat(), "cutoff": cutoff.isoformat(),
                  "recorded_after_cutoff": now > cutoff, "recorded_after_open": late_at_open,
                  "late": late_at_open if market_open else now > cutoff,
                  "timeliness_basis": "market_open" if market_open else "cutoff (opening time not supplied)",
                  "setup": setup, "result_kind": "prospective_paper_hypothesis"}
        if record["late"]:
            record["result_kind"] = "late_hypothesis"
        new.append(record)
        existing[fingerprint] = record
        output.append(record)
    _append(path, new)
    return output


def append_evaluations(run_dir, evaluations, now=None) -> list[dict]:
    """Append independent evaluation versions; never overwrite hypotheses.

    Re-running an identical evaluation is idempotent. A later result with new
    bars or real fills gets a new evaluation ID, preserving the prior state.
    """
    now = _aware(now or datetime.now(timezone.utc))
    path = Path(run_dir) / "evaluations.jsonl"
    existing = {record["fingerprint"]: record for record in _records(path)}
    output, new = [], []
    for evaluation in evaluations:
        fingerprint = hashlib.sha256(_json(evaluation).encode()).hexdigest()
        if fingerprint in existing:
            output.append(existing[fingerprint])
            continue
        record = {"evaluation_id": "E-" + fingerprint[:20], "fingerprint": fingerprint,
                  "evaluated_at": now.isoformat(), "hypothesis_id": evaluation.get("hypothesis_id"),
                  "evaluation": evaluation}
        new.append(record)
        existing[fingerprint] = record
        output.append(record)
    _append(path, new)
    return output


def _number(value, *, positive=False):
    if value is None or isinstance(value, bool):
        raise ValueError("Missing numeric rule")
    number = float(value)
    if not math.isfinite(number) or number < 0 or (positive and number <= 0):
        raise ValueError("Expected a finite positive number" if positive else "Expected a finite nonnegative number")
    return number


def _fee(notional, rate, minimum):
    return math.ceil(max(notional * rate, minimum) * 100 - 1e-10) / 100


def _net(entry, exit_price, quantity, rate, minimum):
    fees = _fee(entry * quantity, rate, minimum) + _fee(exit_price * quantity, rate, minimum)
    gross = (exit_price - entry) * quantity
    return {"gross_pnl": round(gross, 8), "fees": round(fees, 8),
            "net_pnl": round(gross - fees, 8)}


def _prepare_bars(setup, record, bars):
    output = []
    start = str(setup.get("session_date") or record.get("cutoff", ""))[:10]
    seen = set()
    for original in bars:
        if original.get("complete") is False:
            continue
        if original.get("ticker") and original["ticker"] != setup.get("ticker"):
            continue
        if original.get("venue") and str(original["venue"]).upper() not in {"KASE", "KASE GLOBAL"}:
            continue
        if original.get("currency") and original["currency"] != setup.get("currency"):
            continue
        stamp = str(original.get("timestamp") or original.get("date") or original.get("session_date") or original.get("session") or "")
        if not stamp or (start and stamp[:10] < start):
            continue
        if stamp in seen:
            raise ValueError("Duplicate bar timestamp requires upstream deduplication")
        seen.add(stamp)
        values = {key: _number(original.get(key), positive=True) for key in ("open", "high", "low", "close")}
        if values["low"] > min(values["open"], values["close"]) or values["high"] < max(values["open"], values["close"]) or values["low"] > values["high"]:
            raise ValueError("Inconsistent OHLC values")
        output.append(dict(original, **values, time=stamp))
    return sorted(output, key=lambda bar: bar["time"])


def _baseline(bars, quantity, rate, minimum, slippage, currency):
    if not bars:
        return {"status": "insufficient_data", "rule": "Buy first eligible session open, sell final eligible session close, same quantity and costs."}
    if any(bar.get("trade_count") == 0 or bar.get("volume") == 0 for bar in (bars[0], bars[-1])):
        return {"status": "unfilled_zero_trade_session", "net_pnl": None,
                "rule": "Buy first eligible session open, sell final eligible session close, same quantity and costs.",
                "reason": "A confirmed zero-trade entry or exit session cannot support a simulated baseline fill."}
    entry = bars[0]["open"] * (1 + slippage / 10000)
    exit_price = bars[-1]["close"] * (1 - slippage / 10000)
    net = _net(entry, exit_price, quantity, rate, minimum)
    return {"status": "simulated", "rule": "Buy first eligible session open, sell final eligible session close, same quantity and costs.",
            "entry_time": bars[0]["time"], "exit_time": bars[-1]["time"], "entry_price": entry,
            "exit_price": exit_price, "quantity": quantity, **net, "currency": currency,
            "fill_caveat": "A price-only comparison; displayed depth, spread and execution are not known from OHLC bars."}


def _simulate(setup, bars, quantity, rate, minimum, slippage):
    result = {"status": "not_triggered", "result_kind": "paper", "trigger_occurred": False,
              "fill": {"kind": "none", "confirmed": False}, "exit": None,
              "net_pnl": None, "fees": None,
              "assumptions": ["Price-touch fills are simulations; OHLC bars cannot prove execution, spread or displayed liquidity."]}
    trigger_info = setup.get("trigger") if isinstance(setup.get("trigger"), dict) else {}
    trigger = _number(setup.get("trigger_price", trigger_info.get("price")), positive=True)
    direction = str(setup.get("trigger_direction", trigger_info.get("direction", trigger_info.get("kind", "above")))).lower()
    if direction not in {"above", "below"}:
        raise ValueError("trigger_direction must be above or below")
    limit = _number(setup.get("limit_price"), positive=True)
    stop = _number(setup.get("stop_price", setup.get("invalidation_price")), positive=True)
    target = _number(setup["target_price"], positive=True) if setup.get("target_price") is not None else None
    hold_sessions = setup.get("holding_sessions", 1)
    if isinstance(hold_sessions, bool) or int(hold_sessions) != float(hold_sessions) or int(hold_sessions) < 1:
        raise ValueError("holding_sessions must be a positive integer")
    hold_sessions = int(hold_sessions)
    entry, entry_index, entry_at_open = None, None, False
    trigger_active = False
    entry_sessions = []
    entry_valid_sessions = int(setup.get("entry_valid_sessions", 1))
    if entry_valid_sessions < 1:
        raise ValueError("entry_valid_sessions must be positive")
    for index, bar in enumerate(bars):
        if bar["time"][:10] not in entry_sessions:
            entry_sessions.append(bar["time"][:10])
        if len(entry_sessions) > entry_valid_sessions:
            break
        if bar.get("trade_count") == 0 or bar.get("volume") == 0:
            continue
        trigger_at_open = bar["open"] >= trigger if direction == "above" else bar["open"] <= trigger
        touched = bar["high"] >= trigger if direction == "above" else bar["low"] <= trigger
        if not trigger_active and not touched:
            continue
        was_active = trigger_active
        trigger_active = True
        result["trigger_occurred"] = True
        result.setdefault("trigger_time", bar["time"])
        if bar["low"] > limit:
            result["status"] = "triggered_unfilled"
            continue
        entry_at_open = (was_active or trigger_at_open) and bar["open"] <= limit
        if entry_at_open:
            raw_entry = bar["open"]
        elif was_active or trigger_at_open:
            raw_entry = limit
        elif direction == "above" and limit < trigger:
            result.update(status="indeterminate", reason="Daily bar cannot establish a retreat to the buy limit after the upside trigger.")
            return result
        else:
            raw_entry = min(trigger, limit)
        entry = min(limit, raw_entry * (1 + slippage / 10000))
        if stop >= entry or (target is not None and target <= entry):
            raise ValueError("A long setup requires stop below entry and target above entry")
        entry_index = index
        result["fill"] = {"kind": "simulated", "confirmed": False, "price": entry,
                          "quantity": quantity, "time": bar["time"], "at_open": entry_at_open}
        result["status"] = "paper_open"
        break
    if entry is None:
        return result
    sessions_seen = []
    eligible = bars[entry_index:]
    for index, bar in enumerate(eligible):
        session = bar["time"][:10]
        if session not in sessions_seen:
            sessions_seen.append(session)
        stop_touched = bar["low"] <= stop
        target_touched = target is not None and bar["high"] >= target
        if stop_touched and target_touched:
            result.update(status="indeterminate", reason="Both stop and target occur in one bar; their intrabar order is unknown.")
            return result
        if index == 0 and not entry_at_open and (stop_touched or target_touched):
            result.update(status="indeterminate", reason="Entry and exit level occur in the same bar; the bar cannot establish which occurred first.")
            return result
        exit_price, why = None, None
        if stop_touched:
            raw_exit = min(stop, bar["open"]) if index > 0 else stop
            exit_price, why = raw_exit * (1 - slippage / 10000), "stop"
        elif target_touched:
            # A modeled target limit receives its limit, never a worse fill.
            exit_price, why = target, "target"
        elif len(sessions_seen) >= hold_sessions:
            # Time exit only on the last bar of the session supplied. The caller
            # must mark incomplete bars false; no close is inferred mid-session.
            next_session = eligible[index + 1]["time"][:10] if index + 1 < len(eligible) else None
            if next_session != session:
                exit_price, why = bar["close"] * (1 - slippage / 10000), "holding_period_close"
        if exit_price is not None:
            net = _net(entry, exit_price, quantity, rate, minimum)
            result.update(status="paper_closed", **net, currency=setup.get("currency"))
            result["exit"] = {"kind": "simulated", "confirmed": False, "price": exit_price,
                              "quantity": quantity, "time": bar["time"], "reason": why}
            result["slippage_model_bps"] = slippage
            return result
    result["mark_to_market"] = round((bars[-1]["close"] - entry) * quantity, 8)
    return result


def _matching_fills(record, setup, fills):
    """Only explicitly confirmed, attributable user fills count as real."""
    matching = []
    seen = {}
    for fill in fills:
        if fill.get("confirmed") is not True:
            continue
        if record.get("id") and fill.get("hypothesis_id") != record["id"]:
            continue
        if fill.get("ticker") != setup.get("ticker") or fill.get("currency") != setup.get("currency"):
            continue
        if str(fill.get("venue", "")).upper() not in {"KASE", "KASE GLOBAL"}:
            continue
        when = _aware(fill["timestamp"])
        if record.get("cutoff") and when < _aware(record["cutoff"]):
            continue
        identity = str(fill.get("fill_id") or fill.get("id") or _json(fill))
        if identity in seen:
            if seen[identity] != _json(fill):
                raise ValueError("Conflicting versions of the same actual fill require reconciliation")
            continue
        seen[identity] = _json(fill)
        matching.append(dict(fill, quantity=_number(fill["quantity"], positive=True), price=_number(fill["price"], positive=True)))
    return sorted(matching, key=lambda fill: fill["timestamp"])


def _real_fills(record, setup, fills, rate, minimum):
    matching = _matching_fills(record, setup, fills)
    if not matching:
        return None
    buys = [fill for fill in matching if str(fill.get("side", "")).upper() == "BUY"]
    sells = [fill for fill in matching if str(fill.get("side", "")).upper() == "SELL"]
    inventory = 0
    for fill in matching:
        inventory += fill["quantity"] if str(fill.get("side", "")).upper() == "BUY" else -fill["quantity"]
        if inventory < 0:
            return {"status": "real_fills_need_reconciliation", "fills": matching,
                    "reason": "A sale precedes its attributed purchase; no short position is inferred."}
    bought = sum(fill["quantity"] for fill in buys)
    sold = sum(fill["quantity"] for fill in sells)
    if bought <= 0 or sold > bought:
        return {"status": "real_fills_need_reconciliation", "fills": matching,
                "reason": "Attributed sale quantities exceed attributed purchases, or no opening purchase was supplied."}
    buy_notional = sum(fill["quantity"] * fill["price"] for fill in buys)
    sell_notional = sum(fill["quantity"] * fill["price"] for fill in sells)
    costs_modeled = any(fill.get("fee") is None for fill in matching)
    fees = sum(_number(fill["fee"]) if fill.get("fee") is not None else _fee(fill["quantity"] * fill["price"], rate, minimum) for fill in matching)
    return {"status": "real_closed" if bought == sold else "real_open", "result_kind": "real",
            "fill": {"kind": "real", "confirmed": True, "quantity": bought, "price": buy_notional / bought},
            "exit": {"kind": "real", "confirmed": True, "quantity": sold, "price": sell_notional / sold} if sold else None,
            "net_pnl": round(sell_notional - buy_notional - fees, 8) if bought == sold else None,
            "fees": round(fees, 8), "costs_modeled": costs_modeled, "currency": setup.get("currency"), "fills": matching}


def _purchase_basis(setup, quantity):
    """Allocate actual entered purchase lots FIFO without modifying the lots."""
    lots = setup.get("purchase_lots")
    if not lots:
        return None
    remaining = quantity
    allocated = []
    for lot in sorted(lots, key=lambda item: str(item.get("purchase_date", ""))):
        if lot.get("currency") != setup.get("currency"):
            raise ValueError("Purchase-lot currency must match the sale currency")
        if lot.get("ticker") and lot["ticker"] != setup.get("ticker"):
            raise ValueError("A purchase lot belongs to a different ticker")
        lot_quantity = _number(lot.get("quantity"), positive=True)
        purchase_price = _number(lot.get("purchase_price"), positive=True)
        used = min(remaining, lot_quantity)
        if used:
            fee = _number(lot.get("purchase_fee", 0)) * used / lot_quantity
            allocated.append({"quantity": used, "purchase_price": purchase_price,
                              "purchase_date": lot.get("purchase_date"), "purchase_fee": fee})
            remaining -= used
        if not remaining:
            break
    if remaining > 0:
        raise ValueError("Proposed sale exceeds supplied purchase-lot holdings; no short is modeled")
    return {"method": "FIFO", "lots": allocated,
            "purchase_notional": sum(lot["quantity"] * lot["purchase_price"] for lot in allocated),
            "purchase_fees": sum(lot["purchase_fee"] for lot in allocated),
            "purchase_fee_status": "supplied where entered; omitted historical fees excluded"}


def _sale_result(setup, sale, terminal, quantity, reference, rate, minimum, basis, *, kind):
    sold_quantity = sale["quantity"]
    fees = sale.get("fees")
    if fees is None:
        fees = _fee(sale["price"] * sold_quantity, rate, minimum)
    proceeds = sold_quantity * sale["price"] - fees
    hold_value = quantity * terminal if terminal is not None else None
    relative = proceeds - sold_quantity * terminal if terminal is not None else None
    result = {"status": f"{kind}_sale_evaluated" if terminal is not None else f"{kind}_sale_pending_horizon",
              "result_kind": kind, "fill": dict(sale, kind="real" if kind == "real" else "simulated", confirmed=kind == "real"),
              "exit": {"reason": "sale_of_held_position", "quantity": sold_quantity, "price": sale["price"], "kind": kind},
              "net_pnl": round(relative, 8) if relative is not None else None,
              "pnl_basis": "Incremental result versus retaining the same initially held shares through the horizon.",
              "sale_pnl_from_reference": round(proceeds - sold_quantity * reference, 8),
              "fees": fees, "net_sale_proceeds": round(proceeds, 8),
              "initial_held_quantity": quantity, "remaining_held_quantity": quantity - sold_quantity,
              "reference_price": reference, "terminal_price": terminal, "currency": setup.get("currency"),
              "no_trade_benchmark": {"net_pnl": 0, "terminal_hold_value": hold_value,
                  "marked_hold_pnl": quantity * (terminal - reference) if terminal is not None else None,
                  "rule": "Retain the same initial holding through the same horizon, with no sale fee; compare incremental wealth to this hold value."},
              "realized_pnl_from_purchase_lots": None, "purchase_basis": basis}
    if basis is not None:
        result["realized_pnl_from_purchase_lots"] = round(proceeds - basis["purchase_notional"] - basis["purchase_fees"], 8)
    else:
        result["cost_basis_gap"] = "Actual purchase lots were not supplied; realized purchase-to-sale P&L is unknown."
    return result


def _evaluate_sale(record, setup, history, fills, quantity, rate, minimum, slippage):
    """Liquidate held shares and compare terminal wealth with leaving them held."""
    basis = _purchase_basis(setup, quantity)
    held = _number(setup.get("held_quantity", quantity), positive=True)
    if quantity > held:
        raise ValueError("Sale exceeds declared held quantity; no short is modeled")
    reference = setup.get("reference_price", setup.get("entry_price"))
    if reference is None and basis is not None:
        reference = basis["purchase_notional"] / quantity
        reference_kind = "entered purchase-lot cost, not a premarket quote"
    elif reference is not None:
        reference_kind = "supplied starting KASE reference mark"
    else:
        return {"status": "insufficient_position_reference", "result_kind": "paper", "net_pnl": None,
                "fill": {"kind": "none", "confirmed": False},
                "reason": "A sale requires a supplied starting reference_price/entry_price or actual purchase_lots; no holding or cost basis is invented."}
    reference = _number(reference, positive=True)
    horizon = int(setup.get("holding_sessions", 1))
    if horizon < 1:
        raise ValueError("holding_sessions must be positive")
    sessions = sorted({bar["time"][:10] for bar in history})
    horizon_sessions = set(sessions[:horizon])
    horizon_bars = [bar for bar in history if bar["time"][:10] in horizon_sessions]
    terminal = horizon_bars[-1]["close"] if len(sessions) >= horizon else None
    result = {"status": "not_triggered" if history else "insufficient_data", "result_kind": "paper",
              "trigger_occurred": False if history else None, "fill": {"kind": "none", "confirmed": False},
              "exit": None, "net_pnl": 0 if terminal is not None else None,
              "pnl_basis": "Incremental result versus leaving the same shares held.",
              "reference_price": reference, "reference_kind": reference_kind,
              "initial_held_quantity": quantity, "remaining_held_quantity": quantity,
              "purchase_basis": basis, "terminal_price": terminal,
              "no_trade_benchmark": {"net_pnl": 0, "terminal_hold_value": quantity * terminal if terminal is not None else None,
                  "marked_hold_pnl": quantity * (terminal - reference) if terminal is not None else None,
                  "rule": "Retain the same initial holding over the same horizon."},
              "assumptions": ["The sale liquidates an initial holding; it never opens a short position.",
                  "A touched sell limit is only a paper fill assumption; daily bars cannot confirm execution or displayed depth."]}
    if horizon_bars and terminal is not None and horizon_bars[0].get("trade_count") != 0 and horizon_bars[0].get("volume") != 0:
        baseline_price = horizon_bars[0]["open"] * (1 - slippage / 10000)
        baseline_fee = _fee(quantity * baseline_price, rate, minimum)
        result["price_only_baseline"] = {"status": "simulated", "rule": "Sell the initially held quantity at the first eligible open with modeled costs; compare with retaining it through the same terminal close.",
            "quantity": quantity, "entry_time": horizon_bars[0]["time"], "exit_time": horizon_bars[-1]["time"],
            "sale_price": baseline_price, "terminal_price": terminal,
            "net_pnl": round(quantity * (baseline_price - terminal) - baseline_fee, 8), "fees": baseline_fee,
            "currency": setup.get("currency")}
    else:
        result["price_only_baseline"] = {"status": "insufficient_data", "rule": "Sell initial holding at first eligible open; compare with holding through the stated horizon."}
    trigger_info = setup.get("trigger") if isinstance(setup.get("trigger"), dict) else {}
    trigger = _number(setup.get("trigger_price", trigger_info.get("price")), positive=True)
    direction = str(setup.get("trigger_direction", trigger_info.get("direction", trigger_info.get("kind", "above")))).lower()
    if direction not in {"above", "below"}:
        raise ValueError("trigger_direction must be above or below")
    limit = _number(setup.get("limit_price"), positive=True)
    entry_valid_sessions = int(setup.get("entry_valid_sessions", 1))
    if entry_valid_sessions < 1:
        raise ValueError("entry_valid_sessions must be positive")
    entry_sessions = set(sessions[:entry_valid_sessions])
    active = False
    for bar in horizon_bars:
        if bar["time"][:10] not in entry_sessions:
            break
        if bar.get("trade_count") == 0 or bar.get("volume") == 0:
            continue
        at_open = bar["open"] >= trigger if direction == "above" else bar["open"] <= trigger
        touched = bar["high"] >= trigger if direction == "above" else bar["low"] <= trigger
        if not active and not touched:
            continue
        was_active = active
        active = True
        result["trigger_occurred"] = True
        result.setdefault("trigger_time", bar["time"])
        if bar["high"] < limit:
            result["status"] = "triggered_unfilled"
            continue
        if (was_active or at_open) and bar["open"] >= limit:
            raw = bar["open"]
        elif was_active or at_open:
            raw = limit
        elif direction == "below" and limit > trigger:
            result.update(status="indeterminate", net_pnl=None,
                          reason="The daily bar cannot establish recovery to the sell limit after the downside trigger.")
            break
        else:
            raw = max(trigger, limit)
        price = max(limit, raw * (1 - slippage / 10000))
        result.update(_sale_result(setup, {"price": price, "quantity": quantity, "time": bar["time"]},
                                   terminal, quantity, reference, rate, minimum, basis, kind="paper"))
        break
    paper = dict(result)
    result["paper_result"] = paper
    actual = [fill for fill in _matching_fills(record, setup, fills) if str(fill.get("side", "")).upper() == "SELL"]
    if actual:
        sold = sum(fill["quantity"] for fill in actual)
        if sold > quantity:
            result.update(status="real_fills_need_reconciliation", net_pnl=None,
                          real_execution={"status": "real_fills_need_reconciliation", "fills": actual,
                              "reason": "Confirmed sales exceed the initial quantity assigned to this hypothesis."})
        else:
            actual_price = sum(fill["quantity"] * fill["price"] for fill in actual) / sold
            actual_fees = sum(_number(fill["fee"]) if fill.get("fee") is not None else _fee(fill["quantity"] * fill["price"], rate, minimum) for fill in actual)
            sold_basis = _purchase_basis(setup, sold)
            execution = _sale_result(setup, {"price": actual_price, "quantity": sold, "time": actual[-1]["timestamp"], "fees": actual_fees},
                                     terminal, quantity, reference, rate, minimum, sold_basis, kind="real")
            execution.update(fills=actual, costs_modeled=any(fill.get("fee") is None for fill in actual))
            result.update({key: value for key, value in execution.items() if key != "fills"})
            result["real_execution"] = execution
    return result


def evaluate_hypothesis(hypothesis, bars, fills=None) -> dict:
    """Evaluate long entries or held-share sales using completed KASE OHLC bars.

    Numeric setup fields: trigger_price, trigger_direction (above/below),
    limit_price, stop_price (or invalidation_price), optional target_price,
    holding_sessions, quantity, fee_rate, minimum_fee, estimated_slippage_bps.
    The baseline buys the first eligible open and exits the final eligible close
    over the same observed horizon. Neither baseline nor setup implies a fill.
    """
    record = hypothesis if "setup" in hypothesis else {"setup": hypothesis}
    setup = record["setup"]
    result = {"hypothesis_id": record.get("id"), "ticker": setup.get("ticker"),
              "no_trade_benchmark": {"net_pnl": 0, "rule": "Do nothing; no position, fees or interest modeled."},
              "late_hypothesis": record.get("late", False), "real_execution": None}
    if setup.get("kind") == "no_trade":
        return dict(result, status="no_trade", result_kind="paper", net_pnl=0, fill={"kind": "none", "confirmed": False})
    try:
        quantity = _number(setup.get("quantity"), positive=True)
        if int(quantity) != quantity:
            raise ValueError("Quantity must be an integer")
        rate = _number(setup.get("fee_rate"))
        minimum = _number(setup.get("minimum_fee"))
        slippage = _number(setup.get("estimated_slippage_bps"))
        if rate > 1 or slippage >= 10000:
            raise ValueError("Costs are outside the supported fraction/basis-point range")
        history = _prepare_bars(setup, record, bars)
        side = str(setup.get("side", "BUY")).upper()
        if side == "SELL":
            sale = _evaluate_sale(record, setup, history, fills or [], quantity, rate, minimum, slippage)
            result.update(sale)
            result["eligibility"] = "retrospective_only" if record.get("late") else "prospective_if_inputs_were_available_at_cutoff"
            return result
        if side != "BUY":
            raise ValueError("Only long buys or liquidation of held shares can be evaluated")
        # Limit the unconditional baseline to the setup's stated evaluation
        # horizon, rather than allowing future unrelated bars to improve it.
        sessions = sorted({bar["time"][:10] for bar in history})
        horizon = int(setup.get("holding_sessions", 1))
        baseline_sessions = set(sessions[:max(1, horizon)])
        baseline_bars = [bar for bar in history if bar["time"][:10] in baseline_sessions]
        result["price_only_baseline"] = _baseline(baseline_bars, quantity, rate, minimum, slippage, setup.get("currency"))
        if not history:
            result.update(status="insufficient_data", result_kind="paper", trigger_occurred=None,
                          fill={"kind": "none", "confirmed": False}, net_pnl=None,
                          reason="No completed post-hypothesis local KASE bars are available.")
        else:
            paper = _simulate(setup, history, quantity, rate, minimum, slippage)
            result.update(paper)
            result["paper_result"] = paper
        actual = _real_fills(record, setup, fills or [], rate, minimum)
        if actual:
            result["real_execution"] = actual
            result.update({key: value for key, value in actual.items() if key not in {"fills"}})
        if record.get("late"):
            result["eligibility"] = "retrospective_only"
        else:
            result["eligibility"] = "prospective_if_inputs_were_available_at_cutoff"
        return result
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return dict(result, status="incomplete_rules_or_data", reason=str(exc), net_pnl=None,
                    fill={"kind": "none", "confirmed": False})
