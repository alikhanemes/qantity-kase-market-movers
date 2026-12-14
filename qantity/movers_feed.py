"""Validate public KASE session tables and screen comparable local trade prices."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import urlsplit

from .calendar import CALENDAR_URL, EQUITY_CALENDAR
from .common import TZ, parse_time

DAILY_URL = "https://kase.kz/en/information/trading-results/daily"
TABS = {
    "shares": ("Stocks", "last_trade"),
    "receipts": ("GDR/ADR", "last_trade"),
    "global": ("KASE Global", "last_trade"),
    "funds": ("Securities of Investment Funds", "last_trade"),
    "corporate_bonds": ("Bonds", "clean_last_trade"),
    "government_bonds": ("Government securities", "clean_last_trade"),
    "ifo": ("IFO securities", "clean_last_trade"),
    "spot": ("Spot", "spot_last_trade"),
    "futures": ("Derivatives", "contract_last_trade"),
    "repo": ("Repo", "financing_context"),
    "swap": ("Swap", "financing_context"),
}
CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\Z")
THRESHOLD = Decimal("2")


def official(url, path=None):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc == "kase.kz"
            and (path is None or parsed.path == path))


def local_date(value):
    return parse_time(value).astimezone(TZ).date()


def calendar_session(receipt, day):
    url = receipt["source_url"]
    if url != CALENDAR_URL and not official(url, urlsplit(EQUITY_CALENDAR).path):
        raise ValueError("The calendar receipt must come from the original KASE calendar")
    if local_date(receipt["retrieved_at"]) != day:
        raise ValueError("The calendar receipt must be checked on the requested Astana date")
    rows = {}
    for row in receipt["rows"]:
        row_day, open_ = date.fromisoformat(row["date0"]), row["is_work"]
        if type(open_) is not bool or row_day in rows:
            raise ValueError("Duplicate calendar date or invalid open/closed marker")
        rows[row_day] = open_
    if day not in rows:
        raise ValueError("Run date absent from KASE calendar")
    if not rows[day]:
        return None
    previous = day - timedelta(days=1)
    while previous in rows:
        if rows[previous]:
            return previous
        previous -= timedelta(days=1)
    raise ValueError("Prior working session could not be determined from contiguous calendar dates")


def notice_gaps(receipt, day):
    if local_date(receipt["checked_at"]) != day or type(receipt["exchange_closed"]) is not bool:
        raise ValueError("A current original KASE notice review is required")
    items = receipt["sources"]
    if not items or any(not official(item["url"]) or not item["scope"].strip() for item in items):
        raise ValueError("The notice review must identify the original KASE notices and their scope")
    unknown = receipt.get("unverified_markets", {})
    if not isinstance(unknown, dict) or set(unknown) - TABS.keys():
        raise ValueError("List unverified results using their market keys")
    return unknown


def number(value):
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError("KASE values must retain their displayed precision as strings")
    value = "".join(value.strip().split()).replace(",", ".").replace("−", "-")
    if value in ("", "-", "–", "—"):
        return None
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", value):
        raise ValueError(f"Invalid KASE number {value!r}")
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid KASE number {value!r}") from exc


def traded_row(row, basis):
    if len(row) != 6:
        raise ValueError("Unexpected market row schema")
    ticker, mode, last, vwap, deals, volume = row
    if not CODE.fullmatch(ticker) or not CODE.fullmatch(mode):
        raise ValueError("Invalid ticker or trading mode")
    count = number(deals)
    if count is None or count < 0 or count != count.to_integral_value():
        raise ValueError("Missing deal count or noninteger deal count")
    last_price, avg_price, volume_value = (number(v) for v in (last, vwap, volume))
    if volume_value is not None and volume_value < 0:
        raise ValueError("Negative turnover")
    missing = None
    if count == 0:
        missing = "no trades"
    elif last_price is None or last_price <= 0:
        missing = "positive last trade price unavailable"
    return {
        "ticker": ticker,
        "mode": mode,
        "last": str(last_price) if missing is None else None,
        "vwap": str(avg_price) if avg_price is not None and avg_price > 0 else None,
        "deals": int(count),
        "turnover_mln_kzt": (str(volume_value) if volume_value is not None
                             and basis != "spot_last_trade" else None),
        "missing": missing,
    }


def market_table(key, table, day, session):
    name, basis = TABS[key]
    if table.get("error"):
        raise ValueError(table["error"])
    if table["source_url"] != DAILY_URL or table["tab"] != name or table["basis"] != basis:
        raise ValueError("Wrong exchange table or price convention")
    if date.fromisoformat(table["date"]) != session or local_date(table["retrieved_at"]) != day:
        raise ValueError(f"Received {table['date']} results, expected the completed {session} session")
    rows = table["rows"]
    if type(table["row_count"]) is not int or table["row_count"] != len(rows):
        raise ValueError("Market table transfer lost rows")
    base = {"date": str(session), "basis": basis, "source_url": DAILY_URL,
            "retrieved_at": table["retrieved_at"], "published_rows": len(rows)}
    if table.get("no_deals") is True:
        if rows:
            raise ValueError("A no-deals table contained instrument rows")
        return dict(base, status="no_deals", rows={})
    if not rows:
        raise ValueError("Empty table without KASE's explicit no-deals message")
    if basis == "financing_context":
        return dict(base, status="context", headers=table["headers"], rows=rows)
    instruments = {}
    for row in rows:
        item = traded_row(row, basis)
        identity = f"{item['ticker']}@{item['mode']}"
        if identity in instruments:
            raise ValueError(f"Duplicate ticker and trading mode {identity}")
        instruments[identity] = item
    return dict(base, status="screened", rows=instruments)


def build_snapshot(capture, day):
    calendar = capture["calendar"]
    session = calendar_session(calendar, day)
    if session is None:
        return {"status": "closed", "reason": "KASE's official calendar marks the exchange closed"}
    notices = capture["notices"]
    unverified = notice_gaps(notices, day)
    if notices["exchange_closed"]:
        return {"status": "closed", "reason": "An original KASE notice closes the exchange"}
    markets = {}
    for key in TABS:
        try:
            if key in unverified:
                raise ValueError(unverified[key])
            markets[key] = market_table(key, capture["tables"][key], day, session)
        except (KeyError, ValueError, TypeError, AttributeError, IndexError) as exc:
            markets[key] = {"status": "gap", "reason": str(exc)}
    return {"status": "verified", "run_date": str(day), "session": str(session), "markets": markets,
            "calendar": calendar, "notices": notices}


def compare(previous, current):
    gainers, coverage = [], {}
    same_session = previous is not None and previous["session"] >= current["session"]
    for key, new in current["markets"].items():
        old = previous["markets"].get(key, {}) if previous is not None else {}
        totals = {"status": new["status"], "published_rows": new.get("published_rows", 0),
                  "traded": 0, "compared": 0, "qualified": 0}
        coverage[key] = totals
        if new["status"] != "screened":
            if "reason" in new:
                totals["reason"] = new["reason"]
            continue
        traded = {key: row for key, row in new["rows"].items() if row["last"] is not None}
        totals["traded"] = len(traded)
        totals["without_comparable_price"] = len(new["rows"]) - len(traded)
        if same_session or old.get("status") != "screened" or old["basis"] != new["basis"]:
            totals["without_baseline"] = len(traded)
            continue
        for identity, latest in traded.items():
            prior = old["rows"].get(identity, {})
            if prior.get("last") is None:
                continue
            totals["compared"] += 1
            start, end = Decimal(prior["last"]), Decimal(latest["last"])
            if end * 100 < start * (100 + THRESHOLD):
                continue
            move = (end - start) * 100 / start
            totals["qualified"] += 1
            thin = latest["deals"] <= 3 or (latest["turnover_mln_kzt"] is not None
                                           and Decimal(latest["turnover_mln_kzt"]) < 1)
            gainers.append(dict(latest, key=f"{key}/{identity}", market=key, basis=new["basis"],
                                baseline_price=str(start), baseline_session=previous["session"],
                                session=current["session"], change_pct=str(move), thin_prints=thin,
                                source_url=new["source_url"], baseline_source_url=old["source_url"]))
        totals["without_baseline"] = len(traded) - totals["compared"]
    gainers.sort(key=lambda row: (-Decimal(row["change_pct"]), row["key"]))
    return {"threshold_pct": str(THRESHOLD), "session": current["session"],
            "baseline_run": previous["run_date"] if previous is not None else None,
            "baseline_session": previous["session"] if previous is not None else None,
            "coverage": coverage, "gainers": gainers}
