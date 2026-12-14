"""Official calendar preflight. Never infer an open exchange from a weekday."""
from __future__ import annotations
import json
from datetime import timedelta
from urllib.request import Request, urlopen
from .common import cutoff_for, now, read_json, write_json, stamp, parse_time

CALENDAR_URL = "https://kase.kz/api/calendar"
EQUITY_CALENDAR = "https://kase.kz/en/members/trading-and-clearing-regulation"

def fetch_calendar(run_dir, *, day=None):
    target = run_dir / "inputs/calendar_raw.json"
    if target.exists():
        return read_json(target)
    value = retrieve_calendar()
    if day is None or any(row["date0"] == day.isoformat() and row["is_work"] for row in value["rows"]):
        write_json(target, value, immutable=True)
    return value


def retrieve_calendar():
    req = Request(CALENDAR_URL, headers={"User-Agent": "QAntity/0.1 personal research"})
    with urlopen(req, timeout=25) as response:
        rows = json.load(response)
    if not isinstance(rows, list) or not all("date0" in r and type(r.get("is_work")) is bool for r in rows):
        raise ValueError("Official calendar schema changed")
    return {"rows": rows, "retrieved_at": stamp(), "source_url": CALENDAR_URL, "equity_calendar_url": EQUITY_CALENDAR}


def scheduled_calendar(run, day):
    """Record the first workflow command and only create a run on a verified session."""
    started = now()
    cutoff = cutoff_for(day)
    report = {"scheduled_for": cutoff.isoformat(), "started_at": started.isoformat(timespec="milliseconds"),
              "start_delay_seconds": round((started - cutoff).total_seconds(), 3), "source_url": CALENDAR_URL}
    if started.date() != day or started < cutoff:
        return dict(report, status="unknown", reason="The scheduled 08:00 Astana window has not been reached today.")
    calendar_path = run / "inputs/calendar_raw.json"
    receipt_path = run / "inputs/scheduled_start.json"
    saved = read_json(receipt_path)
    if saved:
        return saved
    try:
        calendar = read_json(calendar_path)
        if calendar is None:
            try:
                calendar = retrieve_calendar()
            except OSError as exc:
                # A recent official calendar can establish the scheduled session.
                # The parent must still check current original scope notices.
                previous = run.parent / (day - timedelta(days=1)).isoformat()
                calendar = read_json(previous / "inputs/calendar_raw.json", {})
                if (calendar.get("source_url") != CALENDAR_URL or not calendar.get("retrieved_at")
                        or not timedelta(0) <= started - parse_time(calendar["retrieved_at"]) <= timedelta(days=1)):
                    raise
                report["calendar_refresh_gap"] = str(exc)
        row = next((r for r in calendar["rows"] if r["date0"] == day.isoformat()), None)
    except (OSError, ValueError, KeyError) as exc:
        return dict(report, status="unknown", reason=f"Official KASE calendar unavailable ({exc}).")
    report["calendar_retrieved_at"] = calendar["retrieved_at"]
    if row is None:
        return dict(report, status="unknown", reason="Date absent from the official KASE calendar.")
    if not row["is_work"]:
        return dict(report, status="closed", reason="Official KASE calendar marks a non-trading day.")
    report.update(status="open", reason="Official KASE calendar marks a trading day.")
    write_json(calendar_path, calendar, immutable=True)
    write_json(receipt_path, report, immutable=True)
    return report

def preflight(run_dir, day, cutoff, watchlist, receipt=None, network=False, fixture=False,
              *, history_only=False):
    try:
        if fixture:
            from datetime import date
            start = day - timedelta(days=65)
            rows = [{"date0": (start + timedelta(days=i)).isoformat(), "is_work": (start + timedelta(days=i)).weekday() < 5, "is_holiday_usd": False} for i in range(66)]
            raw = {"rows": rows, "source_url": "fixture://official-calendar", "retrieved_at": stamp()}
        else:
            raw = fetch_calendar(run_dir, day=day) if network else read_json(run_dir / "inputs/calendar_raw.json")
        if not raw:
            raise ValueError("Official calendar unavailable; run calendar-fetch --network")
        by_day = {r["date0"]: r for r in raw["rows"]}
        row = by_day.get(day.isoformat())
        if row is None:
            raise ValueError("Requested day absent from official calendar")
        result = {"day": day.isoformat(), "cutoff": cutoff.isoformat(), "source_url": raw["source_url"], "retrieved_at": raw["retrieved_at"], "sessions": sorted(d for d,r in by_day.items() if r["is_work"] and d < day.isoformat())[-65:], "global_usd_closed": sorted(d for d,r in by_day.items() if r.get("is_holiday_usd")), "closures": [], "instrument_status": {}, "fixture": fixture}
        if not row["is_work"]:
            return dict(result, status="closed", reason="Official KASE calendar: non-trading day; no agents launched")
        unverified = set()
        if not fixture and not history_only:
            if not receipt or parse_time(receipt["as_of"]) != cutoff or not receipt.get("sources"):
                raise ValueError("Current exchange-notice review missing for this 08:00 cutoff")
            if receipt.get("status") == "reviewed_observation_only" or receipt.get("instrument_scope_status") == "unknown":
                raise ValueError("Cash-market scope remains unverified in the exchange-notice review")
            for source in receipt["sources"]:
                if not source["url"].startswith("https://kase.kz/") or parse_time(source["published_at"]) > cutoff:
                    raise ValueError("Notice must be an original KASE source published by cutoff")
            unresolved = receipt.get("unverified_tickers", [])
            if not isinstance(unresolved, list) or any(not isinstance(ticker, str) for ticker in unresolved):
                raise ValueError("Unverified cash-market scope must list exact watchlist tickers")
            unverified = set(unresolved)
            if unverified.difference(item["ticker"] for item in watchlist):
                raise ValueError("Unverified cash-market scope includes a ticker outside the watchlist")
            if receipt.get("instrument_scope_status") == "partial" and not unverified:
                raise ValueError("A partial cash-market review must list unverified tickers")
        if receipt and not history_only:
            result["closures"] = receipt.get("closures", [])
            result["notice_review"] = receipt
        for item in watchlist:
            reasons = []
            if item["market"] == "KASE Global" and item["currency"] == "USD" and row.get("is_holiday_usd"):
                reasons.append("Official calendar USD holiday; verify notice scope")
            for closure in result["closures"]:
                if closure["start"] <= day.isoformat() <= closure["end"] and (not closure.get("tickers") or item["ticker"] in closure["tickers"]) and (not closure.get("market") or item["market"] == closure["market"]) and (not closure.get("currency") or item["currency"] == closure["currency"]):
                    reasons.append(closure["reason"])
            status = "unverified" if history_only else "open"
            if reasons:
                status = "restricted" if history_only else "closed"
            elif item["ticker"] in unverified:
                status = "unverified"
                reasons.append("Cash trading scope remains unverified in the original notices")
            result["instrument_status"][item["ticker"]] = {"status": status, "reasons": reasons}
        # Instrument-specific historical suspensions are removed from the price lookback too.
        result["sessions_by_ticker"] = {}
        for item in watchlist:
            dates = result["sessions"]
            if item["market"] == "KASE Global" and item["currency"] == "USD":
                dates = [d for d in dates if d not in result["global_usd_closed"]]
            dates = [d for d in dates if not any(c["start"] <= d <= c["end"] and (not c.get("tickers") or item["ticker"] in c["tickers"]) and (not c.get("market") or c["market"] == item["market"]) and (not c.get("currency") or c["currency"] == item["currency"]) for c in result["closures"])]
            result["sessions_by_ticker"][item["ticker"]] = dates[-21:]
        reason = "Official equity calendar and cutoff-scoped notices checked"
        if history_only:
            reason = "Official KASE calendar shows an exchange working day. Use the original notices to confirm today’s cash trading scope."
        elif unverified:
            reason += ". Some listings have unverified cash trading scope"
        return dict(result, status="open", reason=reason)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        return {"day": day.isoformat(), "status": "unknown", "reason": str(exc), "sessions": [], "instrument_status": {}, "fixture": fixture}
