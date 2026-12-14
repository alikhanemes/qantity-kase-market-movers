"""One-time KASE screen. Default: reproduce the fixed run from cached public data.

Run: python run_screen.py
No model API calls. Standard library calculations; requests is only for source retrieval.
Every data table is cached once by exact URL. See README.md for scope and conventions.
"""
from __future__ import annotations
import csv, json, re, math, statistics, hashlib, html, sys, io
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from cache_source import fetch, ROOT, CACHE
from discover import state, bodies

TZ = timezone(timedelta(hours=5))
ASOF = '2026-11-26T10:30:00+05:00'
TODAY = date(2026,11,26)
NEWS_START = '2026-10-28'
HORIZON = '2026-12-17'
BASE = 'https://kase.kz'
DIRECTORIES = {
 'local': BASE+'/en/investors/instruments/shares',
 'global': BASE+'/en/investors/instruments/global',
 'funds': BASE+'/en/investors/instruments/mifs',
}
BULK = BASE+'/api/instruments/securities?is_excluded=false&sec_type=share,dept,mif'
NEWS_URLS = [
 BASE+'/api/news?per_page=1000&page=1&language=en&start_date=2026-10-27&end_date=2026-11-26&mode=normal&place=everywhere',
 BASE+'/api/news?per_page=5000&page=1&language=ru&start_date=2026-10-27&end_date=2026-11-26&mode=normal&place=everywhere',
 BASE+'/api/news?per_page=5000&page=1&language=en&start_date=2026-08-28&end_date=2026-10-26&mode=normal&place=everywhere',
]
OUT = ROOT/'data'
OUT.mkdir(exist_ok=True)

def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', str(s or '')))).strip()

def write_csv(path, rows, fields=None):
    rows=list(rows)
    if fields is None: fields=list(dict.fromkeys(k for row in rows for k in row))
    buf=io.StringIO(newline='')
    w=csv.DictWriter(buf,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    data=buf.getvalue().encode('utf-8-sig')
    # Avoid touching unchanged files, including CSVs open for user review in Excel.
    if path.exists() and path.read_bytes()==data:return
    path.write_bytes(data)

def write_json(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def getjson(url):
    b,m=fetch(url)
    if m['status']!=200: raise RuntimeError(f"Unavailable {url}: {m['status']}")
    return json.loads(b)

def instrument_url(x):
    route={'share':'shares','dept':'depts','mif':'mifs'}[x['sec_type']]
    return BASE+'/en/investors/'+route+'/'+quote(x['code'],safe='_')

def registry():
    raw=getjson(BULK)
    snapshot_modes={x['code']:x.get('board','') for x in json.loads((OUT/'latest_daily_results.json').read_text(encoding='utf-8'))} if (OUT/'latest_daily_results.json').exists() else {}
    monthly=(CACHE/'2c9427d197227d2e9b309194.txt').read_text(encoding='utf-8')
    headings=[monthly.index(f'The list of the {name} class liquidity shares') for name in ('first','second','third')]+[len(monthly)]
    monthly_sections={i+1:monthly[headings[i]:headings[i+1]] for i in range(3)}
    directory_rows={name:bodies(url,'/api/instruments/securities')[0] for name,url in DIRECTORIES.items()}
    sources=defaultdict(list)
    for name,rr in directory_rows.items():
        for x in rr: sources[x['code']].append(DIRECTORIES[name])
    # Bulk listing IDs are canonical; never case-fold tickers.
    assert len({x['id'] for x in raw})==len(raw)
    assert len({x['code'] for x in raw})==len(raw)
    assert set(sources)=={x['code'] for x in raw}, 'Directory/bulk union changed; investigate before publication'
    result=[]
    for x in raw:
        t=x['ticker'];typ=x['subcategory_name_en'];trade=t.get('trade_status_en') or 'unavailable'
        pat=re.escape(t.get('nin') or '')+r'\s+KASE\b' if x['code']=='KASE' else r'(?<![A-Za-z0-9_])'+re.escape(x['code'])+r'(?![A-Za-z0-9_])'
        classes=[k for k,s in monthly_sections.items() if re.search(pat,s)]
        official_class=classes[0] if len(classes)==1 else None
        scope='stock' if x['sec_type']=='share' else 'ETF' if typ=='ETF' else 'reconciliation_only'
        row=dict(listing_id=x['id'],ticker=x['code'],issuer=x['org_short_name_en'],issuer_id=x['org_code'],
            issuer_legal_name=x['org_name_en'],isin=(t.get('nind') or t.get('nin')) if x['sec_type']=='dept' else t.get('nin'),
            underlying_isin=t.get('nin') if x['sec_type']=='dept' else '',instrument_type=typ,sec_type=x['sec_type'],
            scope=scope,market='KASE Global' if x['fin_sec_en']=='KASE Global' else 'KASE local',
            board=x.get('board_en'),segment=x.get('fin_sec_en'),category=t.get('category_offlist_en'),trading_mode_observed=snapshot_modes.get(x['code'],''),
            currency=x.get('currency_type'),listing_status=t.get('securities_list_en'),
            trade_status='suspended' if trade=='suspended' else 'opened' if re.fullmatch(r'\d\d\.\d\d\.\d\d',trade) else trade,
            trade_status_source=trade,liquidity_class=official_class if official_class is not None else x.get('liquid_class'),
            liquidity_class_directory=x.get('liquid_class'),liquidity_class_official_month=official_class,
            liquidity_class_source=BASE+'/files/normative_base/liquid_2026_nov_eng.pdf' if official_class is not None else BULK,
            market_maker='; '.join(m.get('org_shortest_name_en') or m['org_code'] for m in x['market_makers']),
            listing_date=t.get('incl_date'),trade_opening_date=t.get('open_trade_date'),
            suspension_date_raw=t.get('susp_trddat'),resumption_date_raw=t.get('resum_trddat'),
            exclusion_date_raw=t.get('excl_date'),
            status_note='Historical raw suspension/exclusion fields may describe an earlier listing episode; current directory/status takes precedence.',
            source_url=instrument_url(x),directory_urls='; '.join(sources[x['code']]),bulk_source_url=BULK)
        result.append(row)
    result.sort(key=lambda r:(r['market'],r['issuer'].casefold(),r['ticker']))
    write_csv(ROOT/'universe.csv',result)
    write_json(OUT/'registry_raw.json',raw)
    counts={name:dict(Counter(x['subcategory_name_en'] for x in rr)) for name,rr in directory_rows.items()}
    write_json(OUT/'directory_reconciliation.json',counts)
    return result,{x['code']:x for x in raw},counts

MONTHS={m:i+1 for i,m in enumerate(['January','February','March','April','May','June','July','August','September','October','November','December'])}
DATE_RE=re.compile(r'\b('+ '|'.join(MONTHS)+r')\s+(\d{1,2})(?:,?\s+(20\d{2}))?\b',re.I)
DATE_RE_REV=re.compile(r'\b(\d{1,2})\s+('+'|'.join(MONTHS)+r')(?:,?\s+(20\d{2}))?\b',re.I)

def dates_in(text,year=2026):
    found=[]
    for reverse,pat in [(False,DATE_RE),(True,DATE_RE_REV)]:
        for m in pat.finditer(text):
            mon=m[2] if reverse else m[1];day=m[1] if reverse else m[2]
            try: d=date(int(m[3] or year),MONTHS[mon.title()],int(day)).isoformat()
            except ValueError:continue
            found.append((d,m.start(),m.end()))
    return sorted(set(found),key=lambda a:a[1])

def kind_of(title,body):
    s=title.casefold()
    if re.search(r'kase index|trading results|review of kase.*market|kase global sector|trading in.*kase global sector|на.*kase.*торг|индекс\w* kase|review of pmi',s):return 'market_summary'
    if re.search(r'liquidity class|класс.*ликвидност',s):return 'liquidity_class_notice'
    if re.search(r'market maker|маркет.мейкер',s):return 'market_maker_notice'
    if re.search(r'information on shares and shareholders|акциях и акционерах',s):return 'ownership_disclosure'
    if re.search(r'coupon|bonds|bond |облигац|купон',s) and not re.search(r'default|rating|дефолт|рейтинг',s):return 'routine_debt'
    if re.search(r'suspend|resum|приостан|возобнов',s):return 'repo_restriction' if re.search(r'\brepo\b|репо',body,re.I) else 'trading_status'
    if re.search(r'split|consolidation of.*share|консолидац.*акци|дроблен',s):return 'corporate_action'
    if re.search(r'dividend|дивиденд',s):return 'dividend'
    if re.search(r'shareholder|general meeting|собрания.*акционер|собрание.*акционер',s):return 'shareholder_meeting'
    if re.search(r'financial|results|production|operating|аудитор|финансов|результат',s):return 'financial_or_operating'
    if re.search(r'rating|рейтинг',s):return 'rating'
    if re.search(r'default|litigation|делист|дефолт|суд',s):return 'risk_event'
    if re.search(r'board|директор|правлен',s):return 'governance'
    if re.search(r'shares|share |акци',s):return 'equity_notice'
    return 'issuer_notice'

def news_records(reg,raw):
    alln=[];coverage=[]
    for url in NEWS_URLS:
        d=getjson(url);coverage.append(dict(url=url,count=d['count'],retrieved=len(d['results']),page=d['page'],per_page=d['per_page']))
        assert d['count']==len(d['results']), 'News feed pagination incomplete'
        alln+=d['results']
    # English primary. A Russian translation is paired only at the exact publication
    # second with the same rubric IDs and a shared explicit ticker/ISIN signature,
    # or a unique one-to-one timestamp/rubric pair. Preserve a duplicate audit.
    tickers={x['ticker'] for x in reg}
    token_pat=re.compile(r'(?<![A-Za-z0-9_])(?:'+'|'.join(re.escape(t) for t in sorted(tickers,key=len,reverse=True))+r')(?![A-Za-z0-9_])')
    def signature(n):return tuple(sorted({r['id'] for r in n.get('rubrics',[])}))
    ens=defaultdict(list)
    for n in alln:
        if n['language']=='en':ens[(n['create_datetime'],signature(n))].append(n)
    kept=[];duplicates=[];seen={}
    for n in sorted(alln,key=lambda x:(x['language']!='en',x['create_datetime'],x['id'])):
        title=clean(n['subject']);body=clean(n['body'])
        same=ens.get((n['create_datetime'],signature(n)),[]) if n['language']!='en' else []
        sig=set(token_pat.findall(body))|set(re.findall(r'\b[A-Z]{2}[A-Z0-9]{10}\b',body))
        matches=[e for e in same if sig and sig & (set(token_pat.findall(clean(e['body'])))|set(re.findall(r'\b[A-Z]{2}[A-Z0-9]{10}\b',clean(e['body']))))]
        duplicate=matches[0] if len(matches)==1 else same[0] if len(same)==1 else None
        canonical=re.sub(r'^/KASE.*?/\s*[-–]?','',body,flags=re.I)
        canonical=re.sub(r'\[\d{4}-\d{2}-\d{2}\]','',canonical).strip().casefold()
        key=hashlib.sha256(canonical.encode()).hexdigest()
        if duplicate or key in seen:
            duplicates.append(dict(duplicate_id=n['id'],canonical_id=duplicate['id'] if duplicate else seen[key],reason='translation: timestamp/rubric/signature' if duplicate else 'exact normalized-body reprint'))
            continue
        seen[key]=n['id']
        n=dict(n,title=title,text=body,news_url=BASE+'/en/information/news/show/'+str(n['id']) if n['language']=='en' else BASE+'/ru/information/news/show/'+str(n['id']))
        n['event_kind']=kind_of(title,body)
        kept.append(n)
    linked=[];date_mentions=[]
    alias_map={r['ticker']:{clean(raw[r['ticker']].get(k,'')) for k in ['org_name_en','org_short_name_en','org_name_ru','org_short_name_ru','org_name_kz','org_short_name_kz'] if len(clean(raw[r['ticker']].get(k,'')))>=5} for r in reg}
    for n in kept:
        if n['create_datetime']>ASOF[:19]:continue
        exact=set(token_pat.findall(n['title']+' '+n['text']))
        for r in reg:
            x=raw[r['ticker']]
            aliases=alias_map[r['ticker']]
            title_alias=next((a for a in sorted(aliases,key=len,reverse=True) if a.casefold() in n['title'].casefold()),'')
            if r['ticker'] not in exact and not title_alias:continue
            if r['ticker']=='KASE':
                # KASE is also the exchange name in virtually every announcement.
                if not (r['isin'] in n['text'] or re.search(r'(?:dividend|shareholder|financial results|ordinary shares).*\bKASE\b|\bKASE\b.*(?:dividend|own shares)',n['title'],re.I)):
                    continue
            if r['ticker'] not in exact and title_alias and re.search(r'subsidiary|Halyk Finance|BCC Invest',n['title'],re.I) and r['ticker'] in ('HSBK','CCBN','CCBNp'):
                continue
            dts=dates_in(n['title']+' '+n['text']) if n['language']=='en' else []
            upcoming=[d for d,_,_ in dts if TODAY.isoformat()<=d<=HORIZON]
            recent=n['create_datetime'][:10]>=NEWS_START
            if not recent and not upcoming:continue
            item=dict(ticker=r['ticker'],news_id=n['id'],announcement_datetime=n['create_datetime'],language=n['language'],
                event_kind=n['event_kind'],match_basis='exact_ticker' if r['ticker'] in exact else 'issuer_alias_title:'+title_alias,
                applicability='listing' if r['ticker'] in exact else 'issuer; confirm applicability to this share class',
                title=n['title'],source_url=n['news_url'],recent_30d=recent,
                scheduled_date='',record_date='',approval_date='',payment_date='',suspension_date='',resumption_date='',
                future_date_mentions='; '.join(sorted(set(upcoming))),event_excerpt=n['text'][:2200])
            # Dates are explicit role captures only; never turn a repo settlement cutoff
            # into an asserted dividend record date.
            if n['language']=='en':
                # Numbered multi-security notices carry a different resumption date
                # for each line. Match the block containing this exact listing.
                blocks=re.split(r'(?=\b\d+\)\s)',n['text'])
                ticker_pat=r'(?<![A-Za-z0-9_])'+re.escape(r['ticker'])+r'(?![A-Za-z0-9_])'
                matched_blocks=[b for b in blocks if re.search(ticker_pat,b)]
                role_text=matched_blocks[0] if len(blocks)>1 and len(matched_blocks)==1 else n['text'] if len(blocks)==1 else ''
                for role,pat in [
                    ('resumption_date',r'(?:resumed|resume)\s+(?:as of|from|on)\s+([^.;]+)'),
                    ('suspension_date',r'(?:as of|from)\s+((?:'+ '|'.join(MONTHS)+r')\s+\d{1,2},?\s+20\d{2})\s+trading'),
                    ('payment_date',r'(?:payment (?:will (?:start|begin)|start(?:s|ed)?)|paid.*?dividends)\s+(?:on|from)\s+([^.;]+)'),
                    ('record_date',r'(?:record date (?:is|was|will be|has been set (?:as|for)))\s+([^.;]+)'),
                    ('approval_date',r'(?:approved|approval)\s+on\s+([^.;]+)'),
                ]:
                    m=re.search(pat,role_text,re.I)
                    ds=dates_in(m[1]) if m else []
                    if ds:item[role]=ds[0][0]
                if n['event_kind']=='shareholder_meeting':
                    ds=dates_in(n['title']); future=[d for d,_,_ in ds if d>=n['create_datetime'][:10]]
                    if len(set(future))==1:item['scheduled_date']=future[0]
            linked.append(item)
            for d,start,end in dts:
                joined=n['title']+' '+n['text']
                date_mentions.append(dict(ticker=r['ticker'],news_id=n['id'],date=d,role='unclassified; see explicit role fields in events.csv',context=joined[max(0,start-80):end+100],source_url=n['news_url']))
    overrides=json.loads((ROOT/'event_overrides.json').read_text(encoding='utf-8')) if (ROOT/'event_overrides.json').exists() else {}
    for item in linked:item.update(overrides.get(str(item['news_id']),{}))
    linked.sort(key=lambda x:(x['announcement_datetime'],x['news_id']),reverse=True)
    write_csv(OUT/'news_dedup_audit.csv',duplicates)
    write_json(OUT/'news_coverage.json',coverage)
    write_csv(OUT/'events.csv',linked)
    write_csv(OUT/'date_mentions.csv',date_mentions)
    return linked,coverage,duplicates

def snapshots():
    local=bodies(BASE+'/en/information/trading-results/daily','/api/trade-results/shares')[0]
    glob=bodies(BASE+'/en/markets/kase-global','/api/trade-results/kase-global')[0]
    funds=getjson(BASE+'/api/trade-results/mifs')
    result={}
    for group,url,rr in [('shares',BASE+'/api/trade-results/shares',local),('global',BASE+'/api/trade-results/kase-global',glob),('funds',BASE+'/api/trade-results/mifs',funds)]:
        for x in rr:
            result[x['code']]=dict(x,source_url=url,source_group=group)
    write_json(OUT/'latest_daily_results.json',list(result.values()))
    return result

def sessions():
    cal=getjson(BASE+'/api/calendar')
    days=sorted(x['date0'] for x in cal if x['is_work'] and x['date0']<'2026-11-26')[-21:]
    assert len(days)==21
    # KASE notice 1580912 explicitly closes Global USD securities on November 11.
    # Do not infer security-sector closures merely from bank settlement holidays.
    global_days=sorted(x['date0'] for x in cal if x['is_work'] and x['date0']<'2026-11-26' and x['date0']!='2026-11-11')[-21:]
    calendars={'KASE local':days,'KASE Global':global_days,'KASE Global (KZT)':days}
    write_csv(OUT/'sessions.csv',[dict(market=market,date=d,window_role='return_baseline' if i==0 else '20_session_window',source_url=BASE+'/api/calendar' if market=='KASE local' else BASE+'/en/information/news/show/1580912') for market,ds in calendars.items() for i,d in enumerate(ds)])
    return calendars

def num(v):
    try:return float(v) if v not in (None,'') else None
    except (ValueError,TypeError):return None

def median(v):
    v=[x for x in v if x is not None];return statistics.median(v) if v else None

def fmt(v,d=2):return '—' if v is None or v=='' else f'{v:,.{d}f}' if isinstance(v,(float,int)) else str(v)

def load_history():
    """Optional normalized public history, one observation per ticker and date.
    Required columns: ticker,date,close,turnover_kzt,deals,session_state,source_url.
    session_state must be traded, verified_no_trade, unavailable, or price_only.
    No synthetic weekday history is permitted. Independent source details in collector.
    """
    p=OUT/'history_normalized.csv'
    if not p.exists():return {}
    rows=list(csv.DictReader(p.open(encoding='utf-8-sig')))
    result={}
    for r in rows:
        key=(r['ticker'],r['date']);assert key not in result,key
        result[key]=r
    return result

def screen(reg,raw,events,latest,calendars):
    history=load_history();by_event=defaultdict(list)
    for e in events:by_event[e['ticker']].append(e)
    stocks=[r for r in reg if r['scope'] in ('stock','ETF')]
    result=[];panel=[]
    for r in stocks:
        calendar_group='KASE Global (KZT)' if r['market']=='KASE Global' and r['currency']=='KZT' else r['market']
        days=calendars[calendar_group]
        code=r['ticker'];x=raw[code];snap=latest.get(code);obs=[]
        for d in days:
            a=history.get((code,d),{})
            state_=a.get('session_state','unavailable')
            o=dict(ticker=code,date=d,session_state=state_,close=num(a.get('close')),turnover_kzt=num(a.get('turnover_kzt')),deals=num(a.get('deals')),source_url=a.get('source_url',''))
            # The full latest daily result table is verified; absent ticker means
            # no reported deals in that segment that day, not an unavailable feed.
            if d=='2026-11-25':
                if snap and str(snap.get('last_deal_date',''))[:10]==d and (snap.get('dealcnt') or 0)>0:
                    o.update(session_state='traded',close=num(snap.get('last_deal_price')),turnover_kzt=num(snap.get('volkzt')),deals=num(snap.get('dealcnt')),source_url=snap['source_url'])
                elif not snap:
                    o.update(session_state='verified_no_trade',turnover_kzt=0,deals=0,source_url=BASE+'/en/information/trading-results/daily')
            if o['session_state']=='verified_no_trade':o['turnover_kzt']=0;o['deals']=0;o['close']=None
            obs.append(o);panel.append(o)
        window=obs[1:];traded=[o for o in window if o['session_state']=='traded'];known=[o for o in window if o['session_state'] in ('traded','verified_no_trade')]
        unavailable=20-len(known);prices={o['date']:o['close'] for o in obs if o['close'] is not None and o['session_state'] in ('traded','price_only')}
        # Exact-session endpoints, no carry-forward or compressed trading-day returns.
        ret=lambda n:(prices[days[-1]]/prices[days[-1-n]]-1)*100 if days[-1] in prices and days[-1-n] in prices and prices[days[-1-n]]>0 else None
        returns=[(prices[b]/prices[a]-1)*100 for a,b in zip(days[1:-1],days[2:]) if a in prices and b in prices and prices[a]>0]
        vol=statistics.stdev(returns) if len(returns)>=10 else None
        observed_last=max((o['date'] for o in obs if o['session_state']=='traded'),default='')
        source_last=(str(x.get('date0') or '')[:10])
        last_date=max(observed_last,source_last) if source_last else observed_last
        # Registry timestamp is a last-observation timestamp; label its provenance.
        last_basis='verified daily result/history' if observed_last and observed_last>=source_last else 'registry last-observation timestamp; last-trade date not independently confirmed'
        age=(TODAY-date.fromisoformat(last_date)).days if last_date else None
        ev=[e for e in by_event[code] if e['event_kind'] not in ('market_summary','routine_debt','ownership_disclosure','liquidity_class_notice','market_maker_notice')]
        recent=[e for e in ev if e['recent_30d']]
        future=[e for e in ev if any(TODAY.isoformat()<=e[k]<=HORIZON for k in ['scheduled_date','record_date','approval_date','payment_date','resumption_date','suspension_date'] if e[k])]
        flags=[]
        if unavailable:flags.append('partial_history')
        if len(known)<20:flags.append('frequency_lower_bound_only')
        if not last_date or (age is not None and age>7):flags.append('stale_or_unavailable_price')
        if len(known)==20 and len(traded)<10:flags.append('thin_trading')
        elif r['liquidity_class']==3:flags.append('official_liquidity_class_3')
        observed_turns=[o['turnover_kzt'] for o in window if o['turnover_kzt'] is not None]
        if len(observed_turns)>=15 and (median(observed_turns) or 0)<1000000:flags.append('low_observed_turnover')
        if r['trade_status']=='suspended':flags.append('suspended')
        if any(e['event_kind'] in ('dividend','corporate_action') and e.get('return_distortion_review',True) for e in recent):flags.append('corporate_action_review')
        if any(e['event_kind']=='financial_or_operating' and any(int(y)<2025 for y in re.findall(r'\b20\d{2}\b',e['title'])) and not e.get('reporting_year_verified') for e in recent):flags.append('old_reporting_period_or_headline_error')
        if any(e.get('reporting_year_verified') for e in recent):flags.append('source_headline_year_error_resolved')
        if any(e['event_kind']=='repo_restriction' for e in recent):flags.append('repo_restriction_notice')
        if any(abs(v)>15 for v in returns):flags.append('large_daily_move_review')
        if ret(5) is not None and ret(5)>15:flags.append('recent_price_jump_investigate')
        bid=num(snap.get('current_bid')) if snap else num(x.get('best_bid'));ask=num(snap.get('current_offer')) if snap else num(x.get('best_offer'))
        qtime=snap.get('change_date') if snap else x.get('date0')
        qstatus='historical' if (bid is not None or ask is not None) and qtime else 'unavailable'
        if bid is not None and ask is not None and bid>ask:flags.append('crossed_or_noncontemporaneous_quote')
        turns=[o['turnover_kzt'] for o in window if o['turnover_kzt'] is not None];deals=[o['deals'] for o in window if o['deals'] is not None]
        out=dict(ticker=code,listing_id=r['listing_id'],issuer=r['issuer'],issuer_id=r['issuer_id'],instrument_type=r['instrument_type'],scope=r['scope'],market=r['market'],currency=r['currency'],board=r['board'],trade_status=r['trade_status'],liquidity_class=r['liquidity_class'],
            calendar_group=calendar_group,window_start=days[1],window_end=days[-1],return_baseline=days[0],expected_sessions=20,verified_sessions=len(known),unavailable_sessions=unavailable,days_with_trades=len(traded),verified_no_trade_sessions=sum(o['session_state']=='verified_no_trade' for o in window),
            trading_frequency_pct=len(traded)/20*100 if len(known)==20 else None,
            last_trade_date=observed_last or None,registry_last_observation=source_last,last_price=num(snap.get('last_deal_price')) if snap else num(x.get('price')),price_age_calendar_days=age,last_date_basis=last_basis,
            median_daily_turnover_kzt=median(turns) if len(turns)==20 else None,turnover_observations=len(turns),observed_median_turnover_kzt=median(turns),
            median_daily_deals=median(deals) if len(deals)==20 else None,deal_count_observations=len(deals),observed_median_deals=median(deals),
            return_5_sessions_pct=ret(5),return_20_sessions_pct=ret(20),daily_return_volatility_pct=vol,consecutive_return_observations=len(returns),
            bid_observed=bid,ask_observed=ask,quote_timestamp=qtime,quote_time_zone='Asia/Qyzylorda (UTC+05)',quote_class=qstatus,quote_note='KASE summary fields; may aggregate non-simultaneous orders. No executable spread inferred.',
            recent_material_announcements=len(recent),verified_forward_events=len(future),latest_evidence_date=max((e['announcement_datetime'] for e in ev),default=''),
            data_quality_flags='; '.join(flags),price_convention='Unadjusted KASE last transaction, quoted currency; exact session endpoints; no forward-fill; excludes dividends/FX from returns.',
            missing_metrics_reason='20-session medians require 20 known values; exact endpoints required for returns; volatility requires >=10 adjacent-session returns. Unavailable sessions are never zeros.',source_url=r['source_url'],trade_source_url=snap['source_url'] if snap else '',
            history_source_url=next((history[(code,d)]['source_url'] for d in reversed(days) if (code,d) in history),''),
            history_source_urls='; '.join(dict.fromkeys(history[(code,d)]['source_url'] for d in days if (code,d) in history)),
            headline_event=recent[0]['title'] if recent else 'No material evidence found in the sources checked.',headline_event_date=recent[0]['announcement_datetime'][:10] if recent else '',headline_event_url=recent[0]['source_url'] if recent else '')
        result.append(out)
    write_csv(OUT/'session_panel.csv',panel)
    return result,by_event

def rank_rows(rows):
    """100 positive points; explicit penalties. Missing data earns zero credit."""
    for x in rows:
        # Frequency: verified trading days / fixed 20, even when unavailable.
        freq=35*x['days_with_trades']/20
        # Turnover/deal components are reliability-weighted, so a single large day
        # cannot receive the same score as a full history.
        tv=x['observed_median_turnover_kzt']
        liq=30*min(1,math.log10(1+max(tv or 0,0))/8)*x['turnover_observations']/20
        dn=x['observed_median_deals']
        deal=10*min(1,math.log10(1+max(dn or 0,0))/3)*x['deal_count_observations']/20
        cls={1:5,2:2.5,3:0}.get(x['liquidity_class'],0)
        freshness=5 if x['last_trade_date']==x['window_end'] else 2 if x['price_age_calendar_days'] is not None and x['price_age_calendar_days']<=7 else 0
        evidence=5 if x['recent_material_announcements'] else 0
        event=5 if x['verified_forward_events'] else 0
        coverage=5*x['verified_sessions']/20
        flags=x['data_quality_flags'];penalty=0
        if 'suspended' in flags:penalty+=35
        if 'stale_or_unavailable' in flags:penalty+=15
        if 'large_daily_move' in flags or 'recent_price_jump' in flags:penalty+=5
        if 'corporate_action_review' in flags:penalty+=3
        # Incomplete return observations cannot earn a lower volatility penalty
        # by omitting a turbulent day. Reserve the maximum volatility penalty
        # whenever any of the 19 in-window adjacent returns is unavailable.
        volatility_penalty=10 if x['consecutive_return_observations']<19 else min(10,x['daily_return_volatility_pct']) if x['daily_return_volatility_pct']>5 else 0
        penalty+=volatility_penalty
        penalty+=10*x['unavailable_sessions']/20
        x.update(score=round(freq+liq+deal+cls+freshness+evidence+event+coverage-penalty,4),score_frequency=round(freq,3),score_turnover=round(liq,3),score_deal_count=round(deal,3),score_official_liquidity=cls,score_freshness=freshness,score_news=evidence,score_events=event,score_coverage=round(coverage,3),score_volatility_penalty=round(volatility_penalty,3),score_penalty=round(penalty,3))
    rows.sort(key=lambda x:(-x['score'],-x['days_with_trades'],-(x['observed_median_turnover_kzt'] or 0),x['ticker']))
    stock_rank=0
    for i,x in enumerate(rows,1):
        x['scope_rank']=i
        if x['scope']=='stock':stock_rank+=1;x['stock_rank']=stock_rank
        else:x['stock_rank']=''
    return rows

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    latest=snapshots();reg,raw,counts=registry();events,news_cov,dups=news_records(reg,raw)
    days=sessions();rows,by_event=screen(reg,raw,events,latest,days);rows=rank_rows(rows)
    write_csv(ROOT/'screen.csv',rows)
    write_json(OUT/'run_state.json',dict(asof=ASOF,registry=reg,screen=rows,events=events,counts=counts,news_coverage=news_cov,duplicates=len(dups),sessions=days))
    print(json.dumps(dict(registry=len(reg),screened=len(rows),stocks=sum(r['scope']=='stock' for r in rows),ETFs=sum(r['scope']=='ETF' for r in rows),news_matched=len(events),deduplicated=len(dups),sessions=days),ensure_ascii=False))
    print('Top 30 compact preliminary candidates:')
    for x in [r for r in rows if r['scope']=='stock'][:30]:print(x['stock_rank'],x['ticker'],x['score'],x['days_with_trades'],x['verified_sessions'],x['observed_median_turnover_kzt'],x['data_quality_flags'])

if __name__=='__main__':main()
