"""Persist the reviewed cutoff notes and the six-lookup audit; no network calls."""
import json,hashlib
from pathlib import Path
from run_screen import ROOT,OUT,CACHE,BASE,write_csv,write_json

def main():
    p=ROOT/'review_overrides.json';v=json.loads(p.read_text(encoding='utf-8'))
    v['SBUX_KZ']['risk']='Near the cutoff: only 0.1889 points above first alternate VZ_KZ; deal-count or new-event evidence could reorder these names.'
    v['SBUX_KZ']['review']='Rank 23 on full local liquidity; T_KZ also enters after the conservative missing-volatility audit. No claimed qualitative superiority over VZ_KZ.'
    v['T_KZ'].update(evidence='All 20 local sessions through November 25 traded with KZT 24.48m median turnover; it clears VZ_KZ by only 0.1091 score points.',risk='Marginal cutoff position; historical deal-count and live-depth gaps could change rank.',next_check='Compare current KASE depth and fresh evidence with VZ_KZ and CCBNp; obtain historical daily deal counts.',review='Final rank 24. Complete local history earns inclusion when incomplete histories receive the maximum volatility-risk reserve; no price-momentum bonus is used.')
    v['VZ_KZ']['review']='First alternate: complete trading history but KZT 24.16m median turnover and no material-event bonus leave a 0.1091-point deficit to T_KZ. Period gains earn no ranking points.'
    v['CCBNp']['review']=v['CCBNp']['review'].replace('Third alternate','Second alternate')
    v['F_KZ']['review']=v['F_KZ']['review'].replace('Fourth alternate','Third alternate')
    v['RAHT']['review']=v['RAHT']['review'].replace('Fifth alternate','Fourth alternate')
    v['AMZN_KZ']['review']='Fifth alternate: complete local history but KZT 13.78m median turnover is below the marginal selected Global names; no verified material announcement or future event adds points.'
    v['OXY_KZ']['review']='Missing-data sensitivity review: 19/20 supported sessions, no full median or 5-session return. Final rubric reserves the maximum volatility penalty for incomplete return pairs, keeping OXY_KZ outside the top 24. December 14 repo resumption is correctly scoped to OXY_KZ, excluding ETF dates in the same notice.'
    v['FRHC_KZ']={'review':'Complete local history through November 25, KZT 5.33m median turnover, 7.80% five-session gain and -3.54% period return. The recent rise earns no positive points; lower local liquidity leaves it outside the shortlist.'}
    v['JNJ_KZ']={'review':'Full local history but median turnover KZT 995k and official November class 2, overriding directory class 1. The October 15 notice schedules repo resumption November 26, a Global closure day; verify the next executable session rather than assuming cash trading is available that date.'}
    capnotes=ROOT/'price_cap_review_notes.json'
    if capnotes.exists():
        for code,note in json.loads(capnotes.read_text(encoding='utf-8')).items():v.setdefault(code,{}).update(note)
    write_json(p,v)
    items=[
        ('HSBK ordinary spot check',BASE+'/en/investors/shares/HSBK','Ticker, ISIN, currency, board, current status, price and turnover agree across detail/daily/archive.'),
        ('CCBNp preferred spot check',BASE+'/en/investors/shares/CCBNp','Exact lower-case p and preferred convertible identity preserved; detail/daily/archive agree.'),
        ('NVDA_KZ Global spot check',BASE+'/en/investors/shares/NVDA_KZ','Detail/daily/archive agree; economic cause of November 23 discontinuity remains unresolved.'),
        ('Kaspi reporting-year ambiguity',BASE+'/files/emitters/KSPI/kspi_relizs_091126_en.pdf','Issuer PDF dated November 9, 2026 confirms Q3/9M 2026 despite KASE headline 2024.'),
        ('BAST meeting-year ambiguity',BASE+'/files/emitters/BAST/bast_special_shareholders_meeting_info_111226_128.pdf','Issuer notice dated October 27, 2026 confirms December 11, 2026 auditor-selection vote/meeting.'),
        ('KEGOC dividend date roles',BASE+'/en/investors/shares/KEGC','Approval October 8, record October 14, payment-start November 1; bulk announcement supplies actual payment November 9.')
    ]
    log=[]
    for i,(purpose,url,result) in enumerate(items,1):
        key=hashlib.sha256(url.encode()).hexdigest()[:24];m=json.loads((CACHE/(key+'.json')).read_text(encoding='utf-8'))
        log.append(dict(lookup=i,purpose=purpose,url=url,retrieved_at=m['retrieved_at'],http_status=m['status'],cache_file='cache/'+m['file'],result=result))
    write_csv(ROOT/'supplemental_lookups.csv',log)
    ovp=ROOT/'event_overrides.json';e=json.loads(ovp.read_text(encoding='utf-8'))
    e['1579753']={'review_note':'Publication metadata is November 5, 2026 but body states November 6, 2025 for suspension. Original year preserved as inconsistent; explicit resumption November 16, 2026 is past and receives no forward-event credit.','date_source_url':BASE+'/en/information/news/show/1579753'}
    e['1577993']={'review_note':'The explicit repo resumption date November 26 coincides with the Global USD holiday. This is a scheduled restriction date, not evidence of an executable cash-share session; verify the subsequent session.','date_source_url':BASE+'/en/information/news/show/1580912'}
    write_json(ovp,e)
    print('Saved reviewed notes and six supplemental lookup records.')

if __name__=='__main__':main()
