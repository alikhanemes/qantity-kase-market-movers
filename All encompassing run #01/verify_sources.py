"""Source spot checks, monthly liquidity-list reconciliation and data invariants."""
import json, re, csv
from pathlib import Path
from run_screen import ROOT,OUT,BASE,bodies,write_csv,write_json

def main():
    registry={r['ticker']:r for r in csv.DictReader((ROOT/'universe.csv').open(encoding='utf-8-sig'))}
    raw={r['code']:r for r in json.loads((OUT/'registry_raw.json').read_text(encoding='utf-8'))}
    latest={r['code']:r for r in json.loads((OUT/'latest_daily_results.json').read_text(encoding='utf-8'))}
    history={(r['ticker'],r['date']):r for r in csv.DictReader((OUT/'history_normalized.csv').open(encoding='utf-8-sig'))}
    checks=[]
    for code in ('HSBK','CCBNp','NVDA_KZ'):
        url=BASE+'/en/investors/shares/'+code
        detail=bodies(url,'/api/instruments/securities/'+code)[0]
        characteristics=bodies(url,'/api/instruments/shares/'+code+'/characteristics')[0]
        c={v['label']:v['value'] for v in characteristics.values()}
        h=history[(code,'2026-11-25')];s=latest[code];r=registry[code]
        row=dict(ticker=code,source_url=url,expected_type=r['instrument_type'],detail_type=c.get('Share type'),
            registry_isin=r['isin'],detail_isin=c.get('ISIN'),registry_currency=r['currency'],detail_currency=detail['currency_type'],
            registry_listing_id=r['listing_id'],detail_listing_id=detail['id'],registry_board=r['board'],detail_board=detail['board_en'],
            registry_trade_status=r['trade_status_source'],detail_trade_status=detail['ticker']['trade_status_en'],
            last_deal_timestamp=s['last_deal_date'],snapshot_last_price=s['last_deal_price'],detail_last_price=detail['price'],archive_last_price=float(h['close']),
            snapshot_turnover_kzt=s['volkzt'],archive_turnover_kzt=float(h['turnover_kzt']),snapshot_deals=s['dealcnt'],
            snapshot_trading_mode=s['board'],historical_bid=s['current_bid'],historical_ask=s['current_offer'],quote_timestamp=s['change_date'])
        assert row['registry_isin']==row['detail_isin']
        assert row['registry_currency']==row['detail_currency']
        assert int(row['registry_listing_id'])==row['detail_listing_id']
        assert row['registry_board']==row['detail_board']
        assert row['registry_trade_status']==row['detail_trade_status']
        assert row['snapshot_last_price']==row['archive_last_price']==row['detail_last_price']
        assert abs(row['snapshot_turnover_kzt']-row['archive_turnover_kzt'])<.01
        row['result']='PASS';checks.append(row)
    write_csv(OUT/'spot_checks.csv',checks)
    # Parse the cached current monthly list by explicit class headings and exact tickers.
    text=(ROOT/'cache/2c9427d197227d2e9b309194.txt').read_text(encoding='utf-8')
    sections={}
    for i,name in enumerate(('first','second','third'),1):
        marker=f'The list of the {name} class liquidity shares'
        start=text.index(marker)
        nxt=min([text.index(f'The list of the {n} class liquidity shares') for n in ('first','second','third') if text.index(f'The list of the {n} class liquidity shares')>start] or [len(text)])
        sections[i]=text[start:nxt]
    rec=[]
    for code,r in registry.items():
        pat=re.escape(r['isin'])+r'\s+KASE\b' if code=='KASE' else r'(?<![A-Za-z0-9_])'+re.escape(code)+r'(?![A-Za-z0-9_])'
        classes=[k for k,t in sections.items() if re.search(pat,t)]
        cls=classes[0] if len(classes)==1 else ''
        directory_class=r.get('liquidity_class_directory',r['liquidity_class'])
        rec.append(dict(ticker=code,registry_class=directory_class,november_pdf_class=cls,effective_class=r['liquidity_class'],comparison='match' if str(cls)==directory_class else 'not in month-start list' if not classes else 'class discrepancy',listing_date=r['listing_date'],source_url=BASE+'/files/normative_base/liquid_2026_nov_eng.pdf'))
    write_csv(OUT/'liquidity_reconciliation.csv',rec)
    # Compare all archive last bars with the independently cached daily results.
    comparison=[]
    for code,s in latest.items():
        h=history.get((code,'2026-11-25'))
        if not h or not h['close'] or not h['turnover_kzt']:continue
        comparison.append(dict(ticker=code,close_match=abs(float(h['close'])-s['last_deal_price'])<1e-6,turnover_match=abs(float(h['turnover_kzt'])-s['volkzt'])<.02,archive_close=h['close'],daily_close=s['last_deal_price'],archive_kzt=h['turnover_kzt'],daily_kzt=s['volkzt']))
    write_csv(OUT/'archive_daily_crosscheck.csv',comparison)
    write_json(OUT/'source_verification.json',dict(spot_checks_passed=3,liquidity_counts={v:sum(x['comparison']==v for x in rec) for v in {x['comparison'] for x in rec}},archive_daily_comparisons=len(comparison),archive_daily_discrepancies=[r for r in comparison if not(r['close_match'] and r['turnover_match'])]))
    print(json.dumps(json.loads((OUT/'source_verification.json').read_text(encoding='utf-8')),ensure_ascii=False))

if __name__=='__main__':main()
