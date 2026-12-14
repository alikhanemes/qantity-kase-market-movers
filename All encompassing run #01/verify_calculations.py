"""Independent saved-data checks and sensitivity analysis. No source retrieval."""
import csv,json,math,hashlib,copy
from collections import Counter,defaultdict
from run_screen import ROOT,OUT,CACHE,write_csv,write_json,rank_rows
from watchlist_policy import eligible_stocks,price_eligibility

def close(a,b):return math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-7)
def main():
    s=json.loads((OUT/'run_state.json').read_text(encoding='utf-8'));rows=s['screen'];by={r['ticker']:r for r in rows}
    panel=list(csv.DictReader((OUT/'session_panel.csv').open(encoding='utf-8-sig')));p=defaultdict(list)
    for r in panel:p[r['ticker']].append(r)
    assert len(panel)==168*21
    assert all(len(v)==len({x['date'] for x in v})==21 for v in p.values())
    spot=[]
    for code in ('HSBK','CCBNp','NVDA_KZ'):
        a=sorted(p[code],key=lambda r:r['date']);x=by[code]
        turns=sorted(float(r['turnover_kzt']) for r in a[1:]);median=(turns[9]+turns[10])/2
        assert close(median,x['median_daily_turnover_kzt'])
        for n in (5,20):
            expected=(float(a[-1]['close'])-float(a[-1-n]['close']))/float(a[-1-n]['close'])*100
            assert close(expected,x[f'return_{n}_sessions_pct'])
        rr=[100*(float(b['close'])-float(c['close']))/float(c['close']) for c,b in zip(a[1:-1],a[2:])]
        mean=sum(rr)/len(rr);vol=math.sqrt(sum((r-mean)**2 for r in rr)/(len(rr)-1))
        assert close(vol,x['daily_return_volatility_pct'])
        spot.append(dict(ticker=code,turnover_median=median,return_5=x['return_5_sessions_pct'],return_20=x['return_20_sessions_pct'],daily_volatility=vol,result='PASS'))
    for x in rows:
        if x['consecutive_return_observations']<19:assert x['score_volatility_penalty']==10
        if x['turnover_observations']<20:assert x['median_daily_turnover_kzt'] is None
        if x['deal_count_observations']<20:assert x['median_daily_deals'] is None
        assert x['verified_sessions']+x['unavailable_sessions']==20
        assert x['days_with_trades']+x['verified_no_trade_sessions']==x['verified_sessions']
    ev={(e['ticker'],e['news_id']):e for e in s['events']}
    for code,news,d in [('GOOG_KZ',1579574,'2026-12-09'),('XOM_KZ',1579574,'2026-11-18'),('CVX_KZ',1579574,'2026-11-20'),('PYPL_KZ',1579005,'2026-12-07'),('BAC_KZ',1578686,'2026-12-07'),('NEM_KZ',1578686,'2026-11-27')]:
        assert ev[(code,news)]['resumption_date']==d
    assert ev[('KZTO',1580529)]['event_kind']=='subsidiary_distribution'
    assert ev[('KEGC',1580087)]['record_date']=='2026-10-14'
    assert ev[('KEGC',1580087)]['payment_date']=='2026-11-09'
    assert by['AAPL_KZ']['verified_forward_events']==0
    assert '2026-11-11' not in s['sessions']['KASE Global']
    assert '2026-11-11' in s['sessions']['KASE local']
    for code in ('AIR_KZ','GALP_KZ'):
        assert by[code]['calendar_group']=='KASE Global (KZT)'
        assert by[code]['window_start']=='2026-10-29'
        assert any(r['date']=='2026-11-11' for r in p[code])
    assert all(len(d)==21 for d in s['sessions'].values())
    # Genuine missing-data stress check: removing every return from a high-volatility
    # name must never reduce its volatility-risk penalty.
    missing=copy.deepcopy(by['NVDA_KZ']);missing['consecutive_return_observations']=0;missing['daily_return_volatility_pct']=None
    assert rank_rows([missing])[0]['score_volatility_penalty']>=by['NVDA_KZ']['score_volatility_penalty']
    manifests=[]
    for meta in CACHE.glob('*.json'):
        m=json.loads(meta.read_text(encoding='utf-8'));body=meta.with_suffix('.body')
        assert body.exists()
        assert len(body.read_bytes())==m['bytes']
        if m.get('sha256'):assert hashlib.sha256(body.read_bytes()).hexdigest()==m['sha256']
        manifests.append(m)
    gaprows=[r for r in panel if r['session_state'] not in ('traded','verified_no_trade')]
    write_csv(OUT/'coverage_gaps.csv',gaprows)
    coverage=[dict(ticker=x['ticker'],scope=x['scope'],market=x['market'],verified_sessions=x['verified_sessions'],unavailable_sessions=x['unavailable_sessions'],turnover_observations=x['turnover_observations'],deal_count_observations=x['deal_count_observations'],return_observations=x['consecutive_return_observations'],status=x['trade_status']) for x in rows]
    write_csv(OUT/'coverage_summary.csv',coverage)
    # Hypothetical sensitivity only: it is never written into the actual screen.
    cutoff=eligible_stocks(rows)[23]['score'];sensitivity=[]
    for currency,cap in [('USD',300),('KZT',50000)]:
        assert price_eligibility({'currency':currency,'last_price':cap})[0]
        assert not price_eligibility({'currency':currency,'last_price':cap+.01})[0]
        for price in (None,0,-1):assert not price_eligibility({'currency':currency,'last_price':price})[0]
    for code in ('OXY_KZ','NEM_KZ'):
        x=by[code]
        # Fill the one missing session at the observed turnover median, retain
        # observed volatility and existing deal-count evidence. No asserted data.
        y=copy.deepcopy(x);y.update(days_with_trades=20,verified_sessions=20,unavailable_sessions=0,turnover_observations=20,consecutive_return_observations=19)
        z=rank_rows([y])[0]
        sensitivity.append(dict(ticker=code,current_rank=x['stock_rank'],current_score=x['score'],hypothetical_score=z['score'],cutoff=cutoff,could_cross_cutoff=z['score']>=cutoff,assumption='UNVERIFIED scenario only: missing session traded at observed median turnover; full return coverage with unchanged observed volatility; deal evidence unchanged.',resolution='Unavailable archive bar retained; six supplemental-lookups budget exhausted. Resolve from a new official session source before changing rank.'))
    write_csv(OUT/'ranking_sensitivity.csv',sensitivity)
    write_csv(OUT/'calculation_spot_checks.csv',spot)
    result=dict(passed=True,calculation_spot_checks=3,sector_calendars=True,multi_security_event_dates=True,missing_volatility_never_reduces_risk_penalty=True,cache_files_verified=len(manifests),panel_rows=len(panel),unavailable_panel_rows=len(gaprows),screen_state_counts=dict(Counter(r['session_state'] for r in panel if r['date']!=by[r['ticker']]['return_baseline'])),full_window_instruments=sum(x['verified_sessions']==20 for x in rows),full_window_stocks=sum(x['scope']=='stock' and x['verified_sessions']==20 for x in rows),full_window_etfs=sum(x['scope']=='ETF' and x['verified_sessions']==20 for x in rows))
    write_json(OUT/'calculation_verification.json',result);print(json.dumps(result))

if __name__=='__main__':main()
