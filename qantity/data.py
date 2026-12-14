"""KASE-only price observations and conservative, reproducible chart features.

The original research tree is an input, never a cache destination. A missing
archive bar (including API ``no_data``) is not proof of a zero-trade session.
The KASE chart API's ``v`` field is KZT turnover, NOT share volume.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ASTANA = timezone(timedelta(hours=5))
HISTORY_URL = "https://kase.kz/tv-charts/securities/history"
PRICE_CONVENTION = "Unadjusted KASE last transaction in listing currency; no dividends or FX adjustment"
MAX_BYTES = 12_000_000


def _read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def timestamp(value, assumed_tz=None):
    """Return aware ISO/RFC3339 timestamp, never silently infer local host time."""
    if not value:
        return None
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None:
        return result.replace(tzinfo=assumed_tz) if assumed_tz else None
    return result


def research_root(root: Path) -> Path:
    config = _read_json(root / "config" / "rules.json", {})
    configured = config.get("research_root", "All encompassing run #01")
    candidate = root / configured
    if (candidate / "watchlist_24.csv").exists():
        return candidate
    if (root / "watchlist_24.csv").exists():
        return root
    raise FileNotFoundError("Existing watchlist_24.csv was not found; original watchlist is required")


def load_watchlist(root: Path, day: date | None = None) -> list[dict]:
    root = Path(root)
    base = research_root(root)
    with (base / "watchlist_24.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 24:
        raise ValueError(f"Expected 24 listings in the research archive, found {len(rows)}")
    changes = _read_json(root / "config/watchlist.json", {})
    if changes and (day is None or day >= date.fromisoformat(changes["effective_from"])):
        retired = set(changes["retired"])
        rows = [row for row in rows if row["ticker"] not in retired] + changes["added"]
    seen = set()
    for row in rows:
        ticker = row.get("ticker", "").strip()
        if not ticker or ticker in seen:
            raise ValueError("Watchlist contains a missing or duplicate exact ticker")
        seen.add(ticker)
        row["ticker"] = ticker
        row["venue"] = "KASE"
        row.setdefault("profile", f"tickers/{ticker}/profile.md")
        profile = (base / row["profile"]).resolve()
        if not profile.is_relative_to(base.resolve()):
            raise ValueError("Ticker profile must remain within original research directory")
        row["profile_path"] = str(profile)
        row["profile_text"] = profile.read_text(encoding="utf-8-sig") if profile.exists() else ""
        row["profile_status"] = "saved_research_context" if profile.exists() else "missing"
    return rows


def fetch_cached(url: str, cache_dir: Path, *, timeout: int = 15):
    """Cache successes within this run; retries preserve already verified output."""
    key = hashlib.sha256(url.encode()).hexdigest()[:24]
    meta_path, body_path = cache_dir / (key + ".json"), cache_dir / (key + ".body")
    old = _read_json(meta_path, {})
    if old.get("status") == 200 and body_path.exists():
        body = body_path.read_bytes()
        if hashlib.sha256(body).hexdigest() == old.get("sha256"):
            return body, old
    request = Request(url, headers={"User-Agent": "QAntity/0.1 (public research; cached)"})
    with urlopen(request, timeout=timeout) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Source exceeds 12 MB import limit")
        meta = {"url": url, "final_url": response.url, "status": response.status,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "content_type": response.headers.get("Content-Type", ""),
                "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
    cache_dir.mkdir(parents=True, exist_ok=True)
    body_path.write_bytes(body)
    _write_json(meta_path, meta)
    return body, meta


def history_url(ticker: str, start: date, end_exclusive: date) -> str:
    def epoch(day):
        return int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp())
    return HISTORY_URL + "?" + urlencode({"symbol": ticker, "resolution": "D",
                                           "from": epoch(start), "to": epoch(end_exclusive)})


def normalize_history(payload: dict, *, source_url: str, retrieved_at: str | None,
                      expected_sessions: list[str], cutoff: datetime) -> list[dict]:
    """Normalize only completed calendar sessions; preserve explicit zero turnover."""
    found = {}
    if payload.get("s") == "ok":
        for index, epoch in enumerate(payload.get("t") or []):
            session = datetime.fromtimestamp(int(epoch), timezone.utc).date().isoformat()
            if session not in expected_sessions or session >= cutoff.astimezone(ASTANA).date().isoformat():
                continue
            def val(name):
                values = payload.get(name) or []
                return number(values[index]) if index < len(values) else None
            turnover = val("v")
            state = "traded" if turnover is not None and turnover > 0 else (
                "verified_no_trade" if turnover == 0 else "unavailable")
            found[session] = {"date": session, "close": val("c") if state == "traded" else None,
                              "open": val("o") if state == "traded" else None,
                              "high": val("h") if state == "traded" else None,
                              "low": val("l") if state == "traded" else None,
                              "turnover_kzt": turnover, "volume_shares": None, "trade_count": None,
                              "state": state, "source_url": source_url, "retrieved_at": retrieved_at,
                              "price_convention": PRICE_CONVENTION}
    return [found.get(session, {"date": session, "state": "unavailable", "close": None,
            "open": None, "high": None, "low": None, "turnover_kzt": None,
            "volume_shares": None, "trade_count": None, "source_url": source_url,
            "retrieved_at": retrieved_at, "price_convention": PRICE_CONVENTION})
            for session in expected_sessions if session < cutoff.astimezone(ASTANA).date().isoformat()]


def _source_meta(base: Path, url: str) -> dict:
    key = hashlib.sha256(url.encode()).hexdigest()[:24]
    return _read_json(base / "cache" / (key + ".json"), {})


def collect_market(root: Path, run_dir: Path, day: date, cutoff: datetime,
                   calendar: dict, allow_network: bool, *, save=True) -> dict:
    root, run_dir = Path(root), Path(run_dir)
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must be timezone-aware")
    base = research_root(root)
    watchlist = _read_json(run_dir / "inputs/watchlist.json") or load_watchlist(root, day)
    sessions = sorted(set(d for d in calendar.get("sessions", []) if d < day.isoformat()))
    if not sessions:
        raise ValueError("Verified historical exchange sessions are required")
    # Enough dates for 20-return and 20-observation baselines, while bounded.
    sessions = sessions[-61:]
    closed_global = set(calendar.get("global_usd_closed", []))
    saved = {}
    panel = base / "data" / "session_panel.csv"
    if panel.exists():
        with panel.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                saved[(row["ticker"], row["date"])] = row
    snapshots = _read_json(base / "data" / "latest_daily_results.json", [])
    network_gaps = []
    if allow_network:
        for group in ("shares", "kase-global"):
            url = f"https://kase.kz/api/trade-results/{group}"
            try:
                body, meta = fetch_cached(url, run_dir / "raw" / "market")
                payload = json.loads(body)
                if not isinstance(payload, list):
                    raise ValueError("Unrecognized KASE daily-results schema")
                for item in payload:
                    item.update(source_url=url, retrieved_at=meta["retrieved_at"])
                snapshots = [s for s in snapshots if s.get("source_url") != url] + payload
            except Exception as exc:
                network_gaps.append(f"{group}: {type(exc).__name__}: {exc}")
    snap_by = {s.get("code"): s for s in snapshots}

    def collect(item):
        ticker = item["ticker"]
        expected = calendar.get("sessions_by_ticker", {}).get(ticker)
        if expected is None:
            expected = [s for s in sessions if not (item.get("market") == "KASE Global"
                        and item.get("currency") == "USD" and s in closed_global)]
        expected = sorted(set(s for s in expected if s < day.isoformat()))
        bars, gaps = [], list(network_gaps)
        for session in expected:
            old = saved.get((ticker, session), {})
            url = old.get("source_url")
            meta = _source_meta(base, url) if url else {}
            state = old.get("session_state", "unavailable")
            bars.append({"date": session, "close": number(old.get("close")) if state == "traded" else None,
                         "open": None, "high": None, "low": None,
                         "turnover_kzt": number(old.get("turnover_kzt")),
                         "volume_shares": None, "trade_count": number(old.get("deals")),
                         "state": state, "source_url": url, "retrieved_at": meta.get("retrieved_at"),
                         "price_convention": PRICE_CONVENTION, "origin": "preserved_research_cache"})
        if allow_network and expected:
            url = history_url(ticker, date.fromisoformat(expected[0]), day)
            try:
                body, meta = fetch_cached(url, run_dir / "raw" / "market")
                payload = json.loads(body)
                if payload.get("s") not in ("ok", "no_data"):
                    raise ValueError("Unrecognized KASE history status")
                live = normalize_history(payload, source_url=url, retrieved_at=meta["retrieved_at"],
                                         expected_sessions=expected, cutoff=cutoff)
                # A new API gap cannot erase an earlier verified observation.
                bars = [fresh if fresh["state"] != "unavailable" else old
                        for fresh, old in zip(live, bars)]
            except Exception as exc:
                gaps.append(f"History unavailable: {type(exc).__name__}: {exc}")
        quote = None
        snap = snap_by.get(ticker, {})
        snap_time = timestamp(snap.get("change_date"), ASTANA)
        trade_time = timestamp(snap.get("last_deal_date"), ASTANA)
        src = snap.get("source_url")
        retrieved = snap.get("retrieved_at") or (_source_meta(base, src).get("retrieved_at") if src else None)
        if snap_time and snap_time <= cutoff:
            bid, ask = number(snap.get("current_bid")), number(snap.get("current_offer"))
            if bid is not None or ask is not None:
                quote = {"bid": bid, "ask": ask, "timestamp": snap_time.isoformat(),
                         "currency": item.get("currency"), "source_url": src, "retrieved_at": retrieved,
                         "status": "historical_reference", "executable": False,
                         "crossed_or_noncontemporaneous": bid is not None and ask is not None and bid >= ask,
                         "note": "KASE summary orders may be non-simultaneous; check live spread and depth"}
            sday = snap_time.astimezone(ASTANA).date().isoformat()
            count = number(snap.get("dealcnt"))
            if sday in expected and sday < day.isoformat():
                target = next(b for b in bars if b["date"] == sday)
                if count is not None and count > 0 and trade_time and trade_time.date().isoformat() == sday:
                    target.update(close=number(snap.get("last_deal_price")), open=number(snap.get("openprice")),
                                  high=number(snap.get("max_price")), low=number(snap.get("min_price")),
                                  turnover_kzt=number(snap.get("volkzt")), volume_shares=number(snap.get("vol")),
                                  trade_count=count, state="traded", source_url=src, retrieved_at=retrieved,
                                  origin="kase_daily_results")
                elif count == 0 and number(snap.get("vol")) == 0:
                    target.update(close=None, open=None, high=None, low=None, turnover_kzt=0,
                                  volume_shares=0, trade_count=0, state="verified_no_trade",
                                  source_url=src, retrieved_at=retrieved, origin="kase_daily_results")
        elif snap_time and snap_time > cutoff:
            gaps.append("Daily summary/quote updated after cutoff; excluded")
        for bar in bars:
            if bar["state"] == "unavailable":
                gaps.append(f"Unavailable session: {bar['date']} (not a confirmed zero-trade session)")
        if not any(b.get("volume_shares") is not None for b in bars):
            gaps.append("Share volume unavailable; chart v is KZT turnover")
        if not any(b.get("trade_count") is not None for b in bars):
            gaps.append("Trade counts unavailable")
        observed = [b["date"] for b in bars if b.get("state") == "traded" and b.get("close")]
        latest = max(observed) if observed else None
        stale = not latest or not expected or latest != expected[-1]
        if stale:
            gaps.append(f"Latest trade {latest or 'unavailable'} differs from latest completed session {expected[-1] if expected else 'unknown'}")
        return ticker, {"ticker": ticker, "venue": "KASE", "currency": item.get("currency"),
                        "market": item.get("market"), "bars": bars, "quote": quote,
                        "home_market_prices": [], "expected_sessions": expected, "stale": stale,
                        "latest_completed_session": expected[-1] if expected else None,
                        "gaps": list(dict.fromkeys(gaps)), "cutoff": cutoff.isoformat()}

    with ThreadPoolExecutor(max_workers=4 if allow_network else 1) as executor:
        output = dict(executor.map(collect, watchlist))
    if save:
        _write_json(run_dir / "market.json", output)
    return output


def compute_features(bars: list[dict], expected_sessions: list[str]) -> dict:
    """All returns use exact exchange sessions; missing or zero-trade prices break a window.

    Returns/volatility are percentages. Volatility is sample standard deviation
    of adjacent daily simple returns (not annualized), minimum 10 observations.
    Relative share volume and turnover ratio each need 20 complete prior values.
    """
    expected = sorted(set(expected_sessions))
    by_date = {}
    duplicates = []
    for bar in bars:
        if bar["date"] in by_date and bar != by_date[bar["date"]]:
            duplicates.append(bar["date"])
        by_date[bar["date"]] = bar
    for session in duplicates:
        by_date.pop(session, None)  # Conflicting observations need review.
    window = expected[-21:]
    panel = [by_date.get(d, {"date": d, "state": "unavailable"}) for d in window]
    def valid(bar):
        return bar.get("state") == "traded" and (number(bar.get("close")) or 0) > 0
    returns = [100 * (number(b["close"]) / number(a["close"]) - 1)
               for a, b in zip(panel, panel[1:]) if valid(a) and valid(b)]
    result = {"return_1_pct": None, "return_5_pct": None, "return_20_pct": None,
              "realized_volatility_daily_pct": statistics.stdev(returns) if len(returns) >= 10 else None,
              "return_observations": len(returns), "volatility_min_observations": 10,
              "expected_sessions": len(window), "price_convention": PRICE_CONVENTION,
              "last_price": None, "last_price_date": None,
              "latest_completed_session": expected[-1] if expected else None,
              "gaps": [f"Conflicting duplicate session: {d}" for d in sorted(set(duplicates))]}
    for length in (1, 5, 20):
        part = panel[-(length + 1):]
        if len(part) == length + 1 and all(valid(b) for b in part):
            result[f"return_{length}_pct"] = 100 * (number(part[-1]["close"]) / number(part[0]["close"]) - 1)
    latest = next((b for b in reversed(panel) if valid(b)), None)
    if latest:
        result.update(last_price=number(latest["close"]), last_price_date=latest["date"])
    result["last_date"] = result["last_price_date"]
    result["stale"] = not latest or latest["date"] != result["latest_completed_session"]
    recent = panel[-20:]
    for field, name in (("turnover_kzt", "turnover_kzt"), ("trade_count", "trade_count"), ("volume_shares", "volume_shares")):
        values = [number(b.get(field)) for b in recent
                  if b.get("state") in ("traded", "verified_no_trade") and number(b.get(field)) is not None]
        result[f"{name}_observations"] = len(values)
        result[f"median_{name}_20"] = statistics.median(values) if len(values) == 20 else None
        result[f"observed_mean_{name}"] = statistics.mean(values) if values else None
        result[f"latest_{name}"] = number(panel[-1].get(field)) if panel else None
    for field, name in (("volume_shares", "relative_share_volume_20"), ("turnover_kzt", "turnover_ratio_20")):
        prior = panel[-21:-1]
        values = [number(b.get(field)) for b in prior if b.get("state") in ("traded", "verified_no_trade")]
        current = number(panel[-1].get(field)) if panel else None
        result[name] = (current / statistics.mean(values) if len(values) == 20
                        and all(v is not None for v in values) and sum(values) > 0
                        and current is not None and panel[-1].get("state") in ("traded", "verified_no_trade") else None)
    result["verified_no_trade_sessions"] = sum(b.get("state") == "verified_no_trade" for b in recent)
    result["unavailable_sessions"] = sum(b.get("state") not in ("traded", "verified_no_trade") for b in recent)
    if result["unavailable_sessions"]:
        result["gaps"].append("Missing sessions break price-return windows; no forward fill")
    if result["relative_share_volume_20"] is None:
        result["gaps"].append("Insufficient share-volume observations for relative volume")
    if result["realized_volatility_daily_pct"] is None:
        result["gaps"].append("Fewer than 10 adjacent daily returns; volatility unavailable")
    return result
