"""Publish the daily watchlist evidence before any model reviews."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from urllib.parse import urlencode

from .calendar import CALENDAR_URL, preflight
from .common import cutoff_for, now, read_json, stamp, write_json, write_text
from .data import ASTANA, collect_market, compute_features, fetch_cached, load_watchlist, timestamp
from .portfolio import read_portfolio
from .research import html_text
from .report import cell

KASE_NEWS = "https://kase.kz/api/news"


def collect_disclosures(run, cutoff, tickers, network):
    """Match exact KASE tickers in the exchange's English news feed."""
    start = cutoff - timedelta(days=7)
    url = KASE_NEWS + "?" + urlencode(dict(
        per_page=500, page=1, language="en", start_date=start.date(), end_date=cutoff.date(),
        mode="normal", place="everywhere",
    ))
    coverage = {"source_url": url, "retrieved_at": None, "gaps": []}
    if not network:
        coverage["gaps"].append("The KASE disclosure feed was not refreshed in offline mode.")
        return [], coverage

    try:
        body, meta = fetch_cached(url, run / "raw" / "morning")
        coverage["retrieved_at"] = meta["retrieved_at"]
        payload = json.loads(body)
        rows, count = payload["results"], payload["count"]
        if not isinstance(rows, list) or type(count) is not int or count < len(rows):
            raise ValueError("Unrecognized KASE disclosure feed schema")
        if len(rows) < count:
            coverage["gaps"].append(f"KASE disclosure feed was incomplete ({len(rows)} of {count} records).")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        coverage["gaps"].append(f"KASE disclosure feed unavailable ({exc}).")
        return [], coverage

    exact_ticker = re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(map(re.escape, tickers)) + r")(?![A-Za-z0-9_])")
    matched = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row.get("language") != "en":
            continue
        # KASE's feed displays naive publication times in exchange local time.
        pub_value = row.get("create_datetime")
        published = timestamp(pub_value, ASTANA) if isinstance(pub_value, str) and len(pub_value) >= 16 else None
        if published is None or not start <= published <= cutoff:
            continue
        title = " ".join(html_text(str(row.get("subject") or "")).split())
        body_text = html_text(str(row.get("body") or ""))
        names = sorted(set(exact_ticker.findall(title + " " + body_text)))
        if names and title:
            matched[row["id"]] = {"title": title, "tickers": names, "published_at": published.astimezone(ASTANA).isoformat(),
                                  "body": body_text[:2000],
                                  "source_url": f"https://kase.kz/en/information/news/show/{row['id']}"}
    return sorted(matched.values(), key=lambda item: item["published_at"], reverse=True), coverage


def watch_rows(watch, market, calendar):
    rows = []
    for item in watch:
        ticker = item["ticker"]
        data = market.get(ticker, {})
        bars = data.get("bars", [])
        features = compute_features(bars, calendar["sessions_by_ticker"][ticker])
        latest = next((bar for bar in bars if bar["date"] == features["last_date"]), {})
        eligible_price = (latest.get("source_url") or "").startswith("https://kase.kz/")
        rows.append({
            "ticker": ticker, "market": item["market"], "currency": item["currency"],
            "cash_scope": calendar["instrument_status"][ticker]["status"],
            "price_status": ("missing" if not eligible_price else "stale" if features["stale"] else "current"),
            "latest_session": features["latest_completed_session"],
            "reference": latest if eligible_price else {},
            "return_1_pct": features["return_1_pct"] if eligible_price else None,
            "return_5_pct": features["return_5_pct"] if eligible_price else None,
            "median_turnover_kzt_20": features["median_turnover_kzt_20"],
        })
    return rows


def number(value, suffix=""):
    return "—" if value is None else f"{value:,.2f}{suffix}"


def portfolio_lines(portfolio, rows):
    lines = ["", "## Portfolio checks", "", f"Saved portfolio status is **{portfolio['status'].replace('_', ' ')}**.", ""]
    lines.extend(f"- {gap}" for gap in portfolio["gaps"])
    if portfolio["status"] not in {"current", "incomplete", "holdings_unknown"}:
        return lines
    cash = ", ".join(number(amount, f" {ccy}") for ccy, amount in sorted(portfolio["cash"].items()))
    if cash:
        lines += [f"- Saved cash balances are {cash}. Existing commitments and fees still affect buying power."]
    by_name = {(row["ticker"], row["currency"]): row for row in rows}
    for lot in portfolio["holdings"]:
        ticker, ccy = lot["ticker"], lot["currency"]
        row = by_name.get((ticker, ccy), {}) if lot["venue"].upper() == "KASE" else {}
        note = "Verify the listing and current market data for this holding."
        if row.get("price_status") == "current":
            price = row["reference"]["close"]
            change = 100 * (price / lot["purchase_price"] - 1)
            note = (f"KASE reference {number(price, f' {ccy}')} on {row['reference']['date']} "
                    f"({change:+.2f}% versus the saved purchase price, before costs).")
        lines.append(f"- {cell(ticker)} · {lot['quantity']} recorded shares from {lot['purchase_date']}. {note}")
    return lines


def render_brief(snapshot):
    calendar = snapshot["calendar"]
    sections = [f"# QAntity morning brief — {snapshot['day']}", "",
                "**No opening orders.**", "",
                f"Information cutoff {snapshot['cutoff']}. Started {snapshot['started_at']}. Published {snapshot['published_at']}.",
                f"{calendar['reason'].rstrip('.')}. [Official KASE calendar]({CALENDAR_URL})"]
    if snapshot["mode"] == "offline":
        sections += ["Replay from saved local evidence."]
    if calendar.get("retrieved_at"):
        sections += [f"Calendar retrieved at {calendar['retrieved_at']}."]
    if calendar["status"] != "open":
        return "\n".join(sections + ["", "Research skipped for this run.", ""])

    rows, news, coverage = snapshot["watchlist"], snapshot["disclosures"], snapshot["disclosure_coverage"]
    fresh = sum(row["price_status"] == "current" for row in rows)
    sections += ["", f"Latest completed local listing prices available for **{fresh} of {len(rows)}** names.", "",
                 "## Where to look first", ""]
    for market in ("KASE local", "KASE Global"):
        moves = [row for row in rows if row["market"] == market and row["price_status"] == "current"
                 and row["cash_scope"] != "restricted" and row["return_1_pct"]
                 and (row["median_turnover_kzt_20"] or 0) > 0]
        move = max(moves, key=lambda row: abs(row["return_1_pct"]), default=None)
        if move:
            ref = move["reference"]
            sections.append(f"- **{move['ticker']}** moved {move['return_1_pct']:+.2f}% in the last completed {market} session. "
                            f"Check whether the move holds near {number(ref['close'], ' ' + move['currency'])} "
                            f"once a current bid/ask is available. [KASE reference]({ref['source_url']})")
    if news:
        item = news[0]
        sections += [f"- Latest exact-ticker mention for {', '.join(item['tickers'])} at {item['published_at']}. "
                     f"{cell(item['title'][:160])}. Check the scope for cash shares. [KASE announcement]({item['source_url']})"]
    sections += ["- Before acting on a setup, check today’s cash trading status, live spread and depth, and estimated costs."]
    sections.extend(portfolio_lines(snapshot["portfolio"], rows))
    sections += ["", f"## All {len(rows)} listings", "",
                 "| Ticker | Completed session price | 1 session | 5 sessions | 20-session median KZT turnover | KASE mentions |",
                 "|---|---|---:|---:|---:|---:|"]
    for row in rows:
        ref = row["reference"]
        price = (f"[{number(ref['close'], ' ' + row['currency'])}]({ref['source_url']}) ({ref['date']})"
                 if ref else "Unavailable")
        if row["price_status"] == "stale":
            price += " · stale"
        mentions = sum(row["ticker"] in item["tickers"] for item in news)
        sections += [f"| {row['ticker']} | {price} | {number(row['return_1_pct'], '%')} | "
                     f"{number(row['return_5_pct'], '%')} | {number(row['median_turnover_kzt_20'])} | "
                     f"{mentions if coverage['retrieved_at'] and not coverage['gaps'] else f'{mentions} found*'} |"]
    sections += ["", "Disclosure counts cover exact ticker mentions in the last seven days of KASE's English feed. "
                 "Check original issuer releases for developments outside that feed."]
    sections.extend(f"- {gap}" for gap in coverage["gaps"])
    if coverage["gaps"]:
        sections += ["\n* Disclosure coverage is incomplete or unavailable."]
    if snapshot.get("market_gap"):
        sections += ["", f"Market data gap. {snapshot['market_gap']}"]
    return "\n".join(sections + ["", "[Market and portfolio snapshot](monitoring/snapshot.json)", ""])


def build_morning(root, run, day, network):
    started_at = now()
    cutoff = cutoff_for(day)
    state = read_json(run / "state.json", {})
    if state.get("fixture"):
        raise ValueError("This date contains a fixture run. Use another date for live monitoring.")
    watch = read_json(run / "inputs/watchlist.json") or load_watchlist(root, day)
    calendar = (preflight(run, day, cutoff, watch, network=network, history_only=True) if started_at >= cutoff
                else {"status": "unknown", "reason": "The 08:00 Astana cutoff has not been reached"})
    scheduled_start = read_json(run / "inputs/scheduled_start.json", {})
    snapshot = {"day": str(day), "cutoff": cutoff.isoformat(),
                "started_at": scheduled_start.get("started_at") or started_at.isoformat(timespec="seconds"),
                "mode": "network" if network else "offline", "calendar": calendar}
    if calendar["status"] == "open":
        try:
            saved = (read_json(run / "inputs" / "market.json")
                     if not network and state.get("cutoff") == cutoff.isoformat() else None)
            market = saved or collect_market(root, run, day, cutoff, calendar, network, save=False)
        except (OSError, ValueError, KeyError) as exc:
            snapshot["market_gap"] = str(exc)
            market = {}
        rules = read_json(root / "config" / "rules.json")
        disclosures, coverage = collect_disclosures(run, cutoff, [item["ticker"] for item in watch], network)
        try:
            portfolio = read_portfolio(root, cutoff, rules["portfolio_max_age_hours"])
        except (OSError, UnicodeError) as exc:
            portfolio = {"status": "unavailable", "gaps": [str(exc)]}
        snapshot.update(watchlist=watch_rows(watch, market, calendar), disclosures=disclosures,
                        disclosure_coverage=coverage, portfolio=portfolio)
    snapshot["published_at"] = stamp()
    if calendar["status"] != "open":
        return render_brief(snapshot)
    write_json(run / "monitoring" / "snapshot.json", snapshot)
    path = run / "morning_brief.md"
    write_text(path, render_brief(snapshot))
    return path
