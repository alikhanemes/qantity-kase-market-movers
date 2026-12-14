from __future__ import annotations
import csv, json, os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from cache_source import ROOT, fetch

BASE = 'https://kase.kz/tv-charts/securities/history'
DATA = ROOT / 'data'
WINDOW = DATA / 'sessions.csv'
UNIVERSE = ROOT / 'universe.csv'
OUT = DATA / 'history_normalized.csv'
VALIDATION = DATA / 'history_probe_volume_validation.json'
SUMMARY = DATA / 'history_collection_summary.json'
FIELDS = ['ticker', 'date', 'close', 'turnover_kzt', 'deals', 'session_state', 'source_url']
MAIN_START = date(2026, 10, 28)
MAIN_END_EXCLUSIVE = date(2026, 11, 26)
GLOBAL_EXTRA_START = date(2026, 10, 27)
GLOBAL_EXTRA_END = date(2026, 10, 28)
HOLIDAY_URL = 'https://kase.kz/en/information/news/show/1580912'


def history_url(ticker: str, start: date, end_exclusive: date) -> str:
    start_ts = int(datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc).timestamp())
    end_ts = int(datetime.combine(end_exclusive, datetime.min.time(), tzinfo=timezone.utc).timestamp())
    return f"{BASE}?{urlencode({'symbol': ticker, 'resolution': 'D', 'from': start_ts, 'to': end_ts})}"


def fetch_history(ticker: str, start: date, end_exclusive: date):
    url = history_url(ticker, start, end_exclusive)
    body, meta = fetch(url)
    if meta.get('status') != 200:
        return url, 'unavailable', {}, meta.get('status')
    try:
        payload = json.loads(body)
    except Exception:
        return url, 'unavailable', {}, 'invalid_json'
    status = payload.get('s')
    if status not in {'ok', 'no_data'}:
        return url, 'unavailable', {}, status
    bars = {}
    ts, closes, volumes = payload.get('t') or [], payload.get('c') or [], payload.get('v') or []
    for i, epoch in enumerate(ts):
        day = datetime.fromtimestamp(int(epoch), timezone.utc).date().isoformat()
        bars[day] = {
            'close': closes[i] if i < len(closes) else '',
            'turnover': volumes[i] if i < len(volumes) else '',
        }
    return url, status, bars, None


def calendars(session_rows):
    if session_rows and 'market' in session_rows[0]:
        local = sorted({r['date'] for r in session_rows if 'local' in r['market'].lower()})
        global_ = sorted({r['date'] for r in session_rows if r['market']=='KASE Global'})
        return local, global_
    # Previous run format: local baseline Oct 28 and 20 local sessions through Nov 25.
    local = sorted({r['date'] for r in session_rows})
    # KASE Global had no USD trading on Nov 11; shift its baseline to Oct 27.
    global_ = ['2026-10-27'] + [d for d in local if d != '2026-10-28' and d != '2026-11-11']
    return local, global_


def main() -> None:
    with WINDOW.open(encoding='utf-8-sig', newline='') as f:
        session_rows = list(csv.DictReader(f))
    local_dates, global_dates = calendars(session_rows)
    calendars_by_market = {'KASE local': local_dates, 'KASE Global': global_dates, 'KASE Global (KZT)': local_dates}
    with UNIVERSE.open(encoding='utf-8-sig', newline='') as f:
        universe = [r for r in csv.DictReader(f) if r['scope'] in {'stock', 'ETF'}]
    by_ticker = {r['ticker']: r for r in universe}
    jobs = [(r['ticker'], r['market'], history_url(r['ticker'], MAIN_START, MAIN_END_EXCLUSIVE)) for r in universe]
    main_results, failures = {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch_history, ticker, MAIN_START, MAIN_END_EXCLUSIVE): (ticker, market) for ticker, market, _ in jobs}
        for future in as_completed(futures):
            ticker, market = futures[future]
            try:
                url, status, bars, error = future.result()
                main_results[ticker] = {'url': url, 'status': status, 'bars': bars}
                if error:
                    failures.append({'ticker': ticker, 'market': market, 'status': error, 'url': url})
            except Exception as e:
                failures.append({'ticker': ticker, 'market': market, 'status': type(e).__name__})
                main_results[ticker] = {'url': history_url(ticker, MAIN_START, MAIN_END_EXCLUSIVE), 'status': 'unavailable', 'bars': {}}
    extra_results = {}
    globals_ = [r for r in universe if r['market'] == 'KASE Global' and r['currency']=='USD']
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch_history, r['ticker'], GLOBAL_EXTRA_START, GLOBAL_EXTRA_END): r['ticker'] for r in globals_}
        for future in as_completed(futures):
            ticker = futures[future]
            try:
                url, status, bars, error = future.result()
                extra_results[ticker] = {'url': url, 'status': status, 'bars': bars}
                if error:
                    failures.append({'ticker': ticker, 'market': 'KASE Global', 'status': error, 'url': url})
            except Exception as e:
                failures.append({'ticker': ticker, 'market': 'KASE Global', 'status': type(e).__name__})
                extra_results[ticker] = {'url': history_url(ticker, GLOBAL_EXTRA_START, GLOBAL_EXTRA_END), 'status': 'unavailable', 'bars': {}}

    if failures and os.environ.get('KASE_OFFLINE')=='1':
        raise RuntimeError('Offline reproduction has missing/failed cached chart sources: '+json.dumps(failures))
    rows = []
    query_states = Counter()
    for ticker, item in by_ticker.items():
        market = item['market']
        group='KASE Global (KZT)' if market=='KASE Global' and item['currency']=='KZT' else market
        dates = calendars_by_market[group]
        main = main_results[ticker]
        extra = extra_results.get(ticker) if market == 'KASE Global' else None
        query_states[(market, main['status'])] += 1
        if extra:
            query_states[(market, 'extra_' + extra['status'])] += 1
        for day in dates:
            result = extra if day == '2026-10-27' and extra else main
            bar = result['bars'].get(day)
            if bar is None:
                # no_data or a missing date does not prove there was no trade.
                state, close, turnover = 'unavailable', '', ''
            else:
                close, turnover = bar['close'], bar['turnover']
                if isinstance(turnover, (int, float)) and turnover == 0:
                    state = 'verified_no_trade'
                elif isinstance(turnover, (int, float)) and turnover > 0:
                    state = 'traded'
                else:
                    state = 'unknown_volume'
            rows.append({'ticker': ticker, 'date': day, 'close': close, 'turnover_kzt': turnover,
                         'deals': '', 'session_state': state, 'source_url': result['url']})
    rows.sort(key=lambda r: (r['ticker'], r['date']))
    with OUT.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    latest_path = DATA / 'latest_daily_results.json'
    latest = json.loads(latest_path.read_text(encoding='utf-8')) if latest_path.exists() else []
    latest_by_code = {r.get('code'): r for r in latest}
    history = {(r['ticker'], r['date']): r for r in rows}
    comparisons = []
    for ticker in ['HSBK', 'CCBNp', 'NVDA_KZ']:
        snapshot = latest_by_code.get(ticker)
        if not snapshot:
            continue
        day = str(snapshot.get('change_date', ''))[:10]
        bar = history.get((ticker, day), {})
        comparisons.append({
            'ticker': ticker, 'date': day, 'snapshot_board': snapshot.get('board'),
            'snapshot_close': snapshot.get('last_deal_price'), 'archive_close': bar.get('close'),
            'snapshot_volkzt': snapshot.get('volkzt'), 'archive_turnover_kzt': bar.get('turnover_kzt'),
            'snapshot_share_volume': snapshot.get('vol'), 'snapshot_deals': snapshot.get('dealcnt'),
            'archive_deals': None,
            'match_close': bool(bar.get('close') != '' and float(bar['close']) == float(snapshot['last_deal_price'])),
            'match_turnover_kzt': bool(bar.get('turnover_kzt') != '' and float(bar['turnover_kzt']) == float(snapshot['volkzt'])),
        })
    VALIDATION.write_text(json.dumps({
        'history_endpoint': BASE, 'snapshot_endpoint': 'https://kase.kz/api/trade-results/shares',
        'comparisons': comparisons,
    }, ensure_ascii=False, indent=2), encoding='utf-8')

    per_market = {}
    for market in calendars_by_market:
        def group_of(r):return 'KASE Global (KZT)' if r['market']=='KASE Global' and r['currency']=='KZT' else r['market']
        items = [r for r in rows if group_of(by_ticker[r['ticker']]) == market]
        per_market[market] = {
            'instruments': sum(1 for r in universe if group_of(r) == market),
            'session_dates': calendars_by_market[market],
            'row_count': len(items),
            'state_counts': dict(Counter(r['session_state'] for r in items)),
        }
    summary = {
        'history_endpoint': BASE,
        'market_holiday_source': HOLIDAY_URL,
        'global_holiday': {'date': '2026-11-11', 'market': 'KASE Global USD', 'effect': 'excluded from completed Global USD sessions; AIR_KZ and GALP_KZ trade in KZT and use the local calendar'},
        'global_baseline': '2026-10-27', 'global_window': ['2026-10-28', '2026-11-25'],
        'local_baseline': '2026-10-28', 'local_window': ['2026-10-29', '2026-11-25'],
        'markets': per_market,
        'query_states': {f'{m}|{s}': n for (m, s), n in query_states.items()},
        'failures': failures,
        'deals_available': False,
        'volume_kzt_validation': str(VALIDATION),
        'output': str(OUT),
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'summary': str(SUMMARY), 'rows': len(rows), 'markets': per_market,
                      'query_states': summary['query_states'], 'failures': failures,
                      'deals_available': False}, ensure_ascii=False))

if __name__ == '__main__':
    main()
