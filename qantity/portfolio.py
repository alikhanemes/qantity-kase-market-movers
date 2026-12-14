"""Read-only portfolio snapshots and deterministic, cash-constrained paper plans.

This module has no broker connection and never changes the manually maintained
portfolio. A council decides which ideas it agrees on; this code only rejects or
reduces those proposals against stated constraints. Unknown is never zero.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path


def _aware(value):
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("A timestamp must include its UTC offset")
    return parsed


def _decimal(value, *, positive=False):
    if value is None or isinstance(value, bool):
        raise ValueError("Missing numeric value")
    try:
        number = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Invalid numeric value") from None
    if not number.is_finite() or number < 0 or (positive and number <= 0):
        raise ValueError("A finite nonnegative number is required")
    return number


def _integer(value, *, positive=True):
    number = _decimal(value, positive=positive)
    if number != number.to_integral_value():
        raise ValueError("Quantity and lot size must be whole numbers")
    return int(number)


def _key(item):
    return (str(item.get("ticker", "")).strip(), str(item.get("venue", "")).strip().upper())


def read_portfolio(root, cutoff: datetime, max_age_hours=36) -> dict:
    """Read the latest saved manual file without writing to it.

    ``portfolio/asof.json`` is optional but opening plans require its dated,
    explicit ``holdings_complete`` and ``open_orders_complete`` declarations.
    ``fills_complete`` independently describes the fills list. A blank holdings
    table always means *not entered*, even if a sidecar says otherwise. Files
    saved after a historical cutoff are not used to recreate that morning.
    """
    cutoff = _aware(cutoff)
    path = Path(root) / "portfolio" / "current portfolio status.md"
    result = {"source": str(path), "cutoff": cutoff.isoformat(), "asof": None, "source_mtime": None,
              "status": "missing", "holdings": [], "cash": {}, "fills": [],
              "open_orders": [], "holdings_complete": False,
              "open_orders_complete": False, "fills_complete": False,
              "fills_status": "unknown", "open_orders_status": "unknown", "gaps": []}
    if not path.is_file():
        result["gaps"].append("Manual portfolio file is absent; holdings, balances and orders are unknown.")
        return result
    mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    result.update(source_mtime=mtime.isoformat(), asof=mtime.isoformat())
    if mtime > cutoff:
        result.update(status="historical_unavailable")
        result["gaps"].append("The saved portfolio is newer than the 08:00 data cutoff; no earlier snapshot is available.")
        return result
    problems = []
    text = path.read_text(encoding="utf-8-sig")
    in_holdings = False
    for line_number, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and cells[0].lower() == "ticker / venue":
                in_holdings = True
                continue
            if all(re.fullmatch(r"[:\-\s]*", cell) for cell in cells):
                continue
            if not in_holdings:
                continue
            if len(cells) != 5:
                problems.append(f"Malformed holdings row at line {line_number}.")
                continue
            try:
                ticker, sep, venue = cells[0].partition("/")
                if not sep or not ticker.strip() or not venue.strip():
                    raise ValueError("Ticker / venue must name both fields")
                quantity = _integer(cells[1])
                purchase_date = date.fromisoformat(cells[2]).isoformat()
                price = _decimal(cells[3], positive=True)
                currency = cells[4].upper()
                if not re.fullmatch(r"[A-Z]{3}", currency):
                    raise ValueError("Currency must be an explicit three-letter code")
                result["holdings"].append({"ticker": ticker.strip(), "venue": venue.strip(),
                                           "quantity": quantity, "purchase_date": purchase_date,
                                           "purchase_price": float(price), "currency": currency})
            except ValueError as exc:
                problems.append(f"Holdings row {line_number}: {exc}.")
        elif line.strip():
            in_holdings = False
        match = re.match(r"\s*-\s*Available\s+([A-Za-z]{3})\s*:\s*(.+?)\s*$", line)
        if match:
            try:
                currency = match.group(1).upper()
                if currency in result["cash"]:
                    raise ValueError("Duplicate currency balance")
                result["cash"][currency] = float(_decimal(match.group(2)))
            except ValueError as exc:
                problems.append(f"Cash line {line_number}: {exc}.")
    metadata = {}
    sidecar = path.parent / "asof.json"
    if sidecar.is_file():
        sidecar_mtime = datetime.fromtimestamp(sidecar.stat().st_mtime, timezone.utc)
        if sidecar_mtime > cutoff:
            result["status"] = "historical_unavailable"
            result["gaps"].append("Portfolio declarations were saved after the cutoff; current contents cannot establish historical availability.")
            return result
        try:
            metadata = json.loads(sidecar.read_text(encoding="utf-8-sig"))
            if not isinstance(metadata, dict):
                raise ValueError("Expected a JSON object")
            asof = _aware(metadata["as_of"])
            if asof > cutoff:
                result["status"] = "historical_unavailable"
                result["gaps"].append("Portfolio as_of timestamp is later than the cutoff.")
                return result
            result["asof"] = asof.isoformat()
            for field in ("fills", "open_orders"):
                entries = metadata.get(field, [])
                if not isinstance(entries, list) or any(not isinstance(x, dict) for x in entries):
                    raise ValueError(f"{field} must be a list of objects")
                if metadata.get(f"{field}_complete") is True and field not in metadata:
                    raise ValueError(f"{field}_complete requires an explicit {field} list, including [] when none")
                result[field] = entries
                result[f"{field}_complete"] = metadata.get(f"{field}_complete") is True
                result[f"{field}_status"] = "declared_complete" if result[f"{field}_complete"] else "unknown"
            result["holdings_complete"] = bool(result["holdings"]) and metadata.get("holdings_complete") is True
        except (ValueError, KeyError, TypeError) as exc:
            problems.append(f"Invalid portfolio asof.json: {exc}.")
    result["age_hours"] = round((cutoff - _aware(result["asof"])).total_seconds() / 3600, 4)
    result["gaps"].extend(problems)
    if not result["holdings"]:
        result["gaps"].append("Holdings have not been entered; an empty table does not mean no positions.")
    elif not result["holdings_complete"]:
        result["gaps"].append("The holdings list has not been declared complete in dated portfolio/asof.json.")
    if not result["cash"]:
        result["gaps"].append("Available cash has not been entered.")
    if not result["open_orders_complete"]:
        result["gaps"].append("Open orders are unknown; an omitted or undeclared empty list is not confirmation of no orders.")
    if not result["fills_complete"]:
        result["gaps"].append("Actual fills are unknown or incomplete; paper outcomes must remain separate.")
    if problems:
        result["status"] = "invalid"
    elif result["age_hours"] > max_age_hours:
        result["status"] = "stale"
        result["gaps"].append(f"Portfolio snapshot exceeds the {max_age_hours}-hour freshness limit.")
    elif not result["holdings"]:
        result["status"] = "holdings_unknown"
    elif not result["holdings_complete"] or not result["open_orders_complete"] or not result["cash"]:
        result["status"] = "incomplete"
    else:
        result["status"] = "current"
    return result


def _fee(notional, rate, minimum):
    return max(notional * rate, minimum).quantize(Decimal("0.01"), rounding=ROUND_CEILING)


def _costs(item):
    rate = _decimal(item.get("fee_rate"))
    minimum = _decimal(item.get("minimum_fee"))
    if rate > 1:
        raise ValueError("fee_rate must be a decimal fraction, not a percentage")
    return rate, minimum


def _liquidity(feature):
    for name in ("avg_turnover_20", "turnover_mean_20", "turnover_20_mean", "average_turnover", "average_daily_turnover", "median_turnover_kzt_20"):
        if feature.get(name) is not None:
            return _decimal(feature[name], positive=True)
    raise ValueError("Local KASE turnover history is unavailable")


def size_council(proposals: list[dict], portfolio: dict, rules: dict,
                 blocked_tickers: set, features: dict) -> dict:
    """Size a council's agreed proposals in its supplied order, without a vote.

    Reserve cash and shares for existing orders first. Sell proceeds and planned
    FX conversions never fund other opening orders. Quotes cannot establish a
    future spread: every accepted order remains conditional on its live check.
    ``fee_rate`` is a decimal fraction; turnover is in settlement currency.
    """
    result = {"orders": [], "rejected": [], "reservations": {},
              "status": "no_opening_orders", "advisory_only": True,
              "notes": ["No order is transmitted. Proposed FX conversions require one business day and cannot fund today's opening list.",
                        "Input order is council priority; the mechanical assembler has no vote."]}

    def reject(item, reason):
        result["rejected"].append({"ticker": item.get("ticker"), "guard": item.get("guard"), "reason": reason})

    if portfolio.get("status") != "current" or not portfolio.get("holdings_complete") or not portfolio.get("open_orders_complete"):
        reason = "Portfolio is absent, stale, incomplete or after cutoff; complete holdings and open-order declarations are required."
        for item in proposals:
            reject(item, reason)
        result["notes"].append(reason)
        return result
    try:
        cash = {currency: _decimal(value) for currency, value in portfolio.get("cash", {}).items()}
        shares = {}
        for lot in portfolio.get("holdings", []):
            key = _key(lot)
            shares[key] = shares.get(key, 0) + _integer(lot["quantity"])
        initial_cash, initial_shares = dict(cash), dict(shares)
        reserve_fraction = _decimal(rules.get('cash_reserve_fraction', 0))
        if reserve_fraction > 1:
            raise ValueError('cash_reserve_fraction cannot exceed one')
        minimum_cash_reserve = {currency: (value * reserve_fraction).quantize(Decimal('0.01'), rounding=ROUND_CEILING)
                                for currency, value in initial_cash.items()}
        existing_cash = {currency: Decimal(0) for currency in cash}
        existing_shares = {}
        for order in portfolio.get("open_orders", []):
            if str(order.get("status", "open")).lower() in {"cancelled", "canceled", "filled", "expired", "rejected"}:
                continue
            key = _key(order)
            quantity = _integer(order.get("remaining_quantity", order.get("quantity")))
            price = _decimal(order.get("limit_price"), positive=True)
            rate, minimum = _costs(order)
            currency = order.get("currency")
            if currency not in cash:
                raise ValueError("An existing order has unknown settlement cash")
            fee = _fee(quantity * price, rate, minimum)
            side = str(order.get("side", "")).upper()
            if side == "BUY":
                reserve = quantity * price + fee
            elif side == "SELL":
                if shares.get(key, 0) < quantity:
                    raise ValueError("Existing sell orders exceed entered holdings")
                shares[key] -= quantity
                existing_shares[key] = existing_shares.get(key, 0) + quantity
                reserve = fee
            else:
                raise ValueError("An existing open order has an unknown side")
            if reserve > cash[currency]:
                raise ValueError("Existing orders exceed entered cash after estimated fees")
            cash[currency] -= reserve
            existing_cash[currency] += reserve
    except (ValueError, KeyError, TypeError) as exc:
        for item in proposals:
            reject(item, f"Cannot establish existing order reservations: {exc}")
        result["notes"].append(f"Cannot establish existing order reservations: {exc}")
        return result
    new_cash = {currency: Decimal(0) for currency in cash}
    new_shares = {}
    sides = {}
    maximum_orders = max(0, min(3, int(rules.get("max_orders", 3))))
    for item in proposals:
        try:
            key = _key(item)
            ticker, venue = key
            if len(result["orders"]) >= maximum_orders:
                raise ValueError("Maximum opening order count reached")
            if not ticker or venue not in {"KASE", "KASE GLOBAL"}:
                raise ValueError("Exact local ticker and KASE venue are required")
            if ticker in blocked_tickers:
                raise ValueError("Instrument closure or unresolved material evidence blocks this ticker")
            if item.get("agreed") is not True:
                raise ValueError("Material council disagreement is unresolved; proposal excluded")
            side = str(item.get("side", "")).upper()
            if side not in {"BUY", "SELL"}:
                raise ValueError("Only a buy or sale of held shares is allowed")
            if key in sides and sides[key] != side:
                raise ValueError("Opposing opening orders for one listing are excluded")
            if str(item.get("order_type", "LIMIT")).upper() != "LIMIT":
                raise ValueError("Only limit orders are allowed")
            quantity = _integer(item.get("quantity"))
            lot_size = _integer(item.get("lot_size"))
            if quantity % lot_size:
                raise ValueError("Requested quantity is not a whole trading lot")
            price = _decimal(item.get("limit_price"), positive=True)
            currency = item.get("currency")
            cap = rules.get("price_caps", {}).get(currency)
            if cap is not None and price > _decimal(cap, positive=True):
                raise ValueError("Limit price exceeds the preserved research price cap for this currency")
            rate, minimum = _costs(item)
            slippage = _decimal(item.get("estimated_slippage_bps"))
            if slippage >= 10000:
                raise ValueError("Slippage basis points must be below 10000")
            spread = _decimal(item.get("max_spread_bps"), positive=True)
            participation = _decimal(item.get("max_participation"), positive=True)
            if participation > 1:
                raise ValueError("max_participation must be a fraction no greater than one")
            if rules.get("max_participation") is not None:
                participation = min(participation, _decimal(rules["max_participation"], positive=True))
            if rules.get("max_spread_bps") is not None:
                spread = min(spread, _decimal(rules["max_spread_bps"], positive=True))
            if not item.get("trigger") or not item.get("invalidation") or not item.get("holding_period") or not item.get("source_refs"):
                raise ValueError("Trigger, invalidation, holding period and source references are required")
            feature = features.get(ticker, {})
            if feature.get("stale") is True:
                raise ValueError("Local KASE history is stale")
            if feature.get("venue") and str(feature["venue"]).upper() not in {"KASE", "KASE GLOBAL"}:
                raise ValueError("Home-market liquidity cannot size a KASE order")
            if feature.get("currency") and feature["currency"] != item.get("currency"):
                raise ValueError("Turnover currency differs from the order settlement currency")
            if feature.get("status") in {"missing", "unavailable", "data_missing", "closed"}:
                raise ValueError("Verified local KASE price history is unavailable")
            turnover = _liquidity(feature)
            turnover_currency = feature.get("turnover_currency", feature.get("currency"))
            if turnover_currency and turnover_currency != currency:
                conversion = feature.get("turnover_fx", {})
                if (conversion.get("from_currency") != turnover_currency or
                        conversion.get("to_currency") != currency or not conversion.get("source")):
                    raise ValueError("Turnover is in a different currency and lacks an explicit sourced FX conversion")
                fx_time = _aware(conversion.get("timestamp"))
                reference_time = _aware(portfolio.get("cutoff") or feature.get("cutoff"))
                age = (reference_time - fx_time).total_seconds() / 3600
                if age < 0 or age > float(rules.get("fx_max_age_hours", 36)):
                    raise ValueError("Turnover FX rate is after cutoff or stale")
                turnover *= _decimal(conversion.get("rate"), positive=True)
            if turnover < _decimal(rules.get("minimum_turnover", 0)):
                raise ValueError("Historical turnover is below the configured liquidity floor")
            liquidity_quantity = int((turnover * participation / (price * lot_size)).to_integral_value(rounding=ROUND_FLOOR)) * lot_size
            quantity = min(quantity, liquidity_quantity)
            if currency not in cash:
                raise ValueError("Available cash in the settlement currency is unknown")
            fraction = _decimal(rules.get("max_order_cash_fraction", 1), positive=True)
            if fraction > 1:
                raise ValueError("max_order_cash_fraction cannot exceed one")
            budget = min(max(Decimal(0), cash[currency] - minimum_cash_reserve[currency]), initial_cash[currency] * fraction)
            if side == "BUY":
                affordable = int((budget / (price * lot_size * (1 + rate))).to_integral_value(rounding=ROUND_FLOOR)) * lot_size
                minimum_fee_affordable = max(0, int(((budget - minimum) / (price * lot_size)).to_integral_value(rounding=ROUND_FLOOR))) * lot_size
                affordable = min(affordable, minimum_fee_affordable)
                quantity = min(quantity, affordable)
            else:
                quantity = min(quantity, (shares.get(key, 0) // lot_size) * lot_size)
                if minimum > budget:
                    quantity = 0
                elif rate > 0:
                    quantity = min(quantity, int((budget / (price * rate * lot_size)).to_integral_value(rounding=ROUND_FLOOR)) * lot_size)
            while quantity > 0:
                notional = quantity * price
                fee = _fee(notional, rate, minimum)
                reserve = (notional if side == "BUY" else Decimal(0)) + fee
                if reserve <= budget:
                    break
                quantity -= lot_size
            if quantity <= 0:
                raise ValueError("No whole lot fits available cash, held shares, fees and liquidity limits")
            conditions = item.get("live_conditions", [])
            if isinstance(conditions, str):
                conditions = [conditions]
            conditions = list(conditions)
            conditions.extend([f"At the open verify spread <= {spread} bps and sufficient displayed quantity for {quantity} shares.",
                               "Recheck the trigger, listing status and executable price; premarket prices are reference levels."])
            cash[currency] -= reserve
            new_cash[currency] += reserve
            if side == "SELL":
                shares[key] -= quantity
                new_shares[key] = new_shares.get(key, 0) + quantity
            sides[key] = side
            accepted = dict(item)
            accepted.update(side=side, venue=item.get("venue"), quantity=quantity, lot_size=lot_size,
                            order_type="LIMIT", limit_price=float(price), estimated_fee=float(fee),
                            estimated_slippage=float(notional * slippage / 10000),
                            cash_reserved=float(reserve), conditional=True, live_conditions=conditions,
                            max_spread_bps=float(spread), max_participation=float(participation))
            if quantity != int(item["quantity"]):
                accepted["sizing_note"] = f"Reduced from {item['quantity']} to {quantity} to respect aggregate constraints."
            result["orders"].append(accepted)
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            reject(item, str(exc))
    def labelled(mapping):
        return {" / ".join(key): value for key, value in mapping.items()}
    result["reservations"] = {"initial_cash": {k: float(v) for k, v in initial_cash.items()},
                              "minimum_cash_reserve": {k: float(v) for k,v in minimum_cash_reserve.items()},
                              "existing_order_cash": {k: float(v) for k, v in existing_cash.items()},
                              "new_order_cash": {k: float(v) for k, v in new_cash.items()},
                              "remaining_cash": {k: float(v) for k, v in cash.items()},
                              "initial_shares": labelled(initial_shares),
                              "existing_order_shares": labelled(existing_shares),
                              "new_order_shares": labelled(new_shares),
                              "remaining_shares": labelled(shares)}
    if result["orders"]:
        result["status"] = "conditional_paper_plan"
    return result
