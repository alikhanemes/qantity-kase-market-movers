"""Build review artifacts from the Python screen and reviewed evidence overrides."""
import csv, json, html, re, shutil, posixpath
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from run_screen import ROOT, OUT, CACHE, ASOF, HORIZON, NEWS_START, BASE, write_csv, write_json, fmt, bodies
from watchlist_policy import eligible_stocks,price_eligibility,policy

EXCLUDED_NEWS={'market_summary','routine_debt','ownership_disclosure','liquidity_class_notice','market_maker_notice'}

def links(urls):return '; '.join(f'[source]({u})' for u in dict.fromkeys(u for u in urls if u))
def mdtable(headers,rows):
    return '| '+' | '.join(headers)+' |\n| '+' | '.join('---' for _ in headers)+' |\n'+'\n'.join('| '+' | '.join(str(v).replace('|','/') for v in rr)+' |' for rr in rows)
def loadcsv(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))

def card_html(text,ticker):
    """Render this generator's small Markdown subset for the offline viewer."""
    def inline(s):
        s=html.escape(s)
        def link(m):
            target=html.unescape(m[2])
            if not target.startswith('https://'):target=posixpath.normpath('tickers/'+ticker+'/'+target)
            return '<a href="'+html.escape(target,quote=True)+'">'+m[1]+'</a>'
        s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,s)
        s=re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',s)
        return re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
    out=[]
    for block in text.strip().split('\n\n'):
        if block.startswith('# '):out.append('<h2>'+inline(block[2:])+'</h2>')
        elif block.startswith('| '):
            rows=block.splitlines();out.append('<table>')
            for i,line in enumerate(rows):
                if i==1:continue
                tag='th' if i==0 else 'td'
                out.append('<tr>'+''.join('<'+tag+'>'+inline(v.strip())+'</'+tag+'>' for v in line.strip('|').split('|'))+'</tr>')
            out.append('</table>')
        else:out.append('<p>'+inline(block.removeprefix('- '))+'</p>')
    return ''.join(out)

def main():
    state=json.loads((OUT/'run_state.json').read_text(encoding='utf-8'))
    reg=state['registry'];rows=state['screen'];events=state['events'];rowmap={r['ticker']:r for r in rows};regmap={r['ticker']:r for r in reg}
    overrides=json.loads((ROOT/'review_overrides.json').read_text(encoding='utf-8')) if (ROOT/'review_overrides.json').exists() else {}
    byissuer=defaultdict(list);bye=defaultdict(list)
    for r in reg:byissuer[r['issuer_id']].append(r)
    for e in events:bye[e['ticker']].append(e)
    stockrows=[r for r in rows if r['scope']=='stock']
    eligible=eligible_stocks(rows)
    write_csv(OUT/'watchlist_eligibility.csv',[dict(ticker=x['ticker'],stock_rank=x['stock_rank'],currency=x['currency'],last_price=x['last_price'],price_date=x['last_trade_date'] or x['registry_last_observation'],price_cap=price_eligibility(x)[2],eligible=price_eligibility(x)[0],reason=price_eligibility(x)[1]) for x in stockrows])
    watch=[]
    for i,x in enumerate(eligible[:24],1):
        flags=x['data_quality_flags'];ov=overrides.get(x['ticker'],{})
        supported=x['verified_sessions']>=15 and x['turnover_observations']>=15
        core=supported and x['days_with_trades']>=18 and (x['median_daily_turnover_kzt'] or 0)>=1000000 and x['daily_return_volatility_pct'] is not None and not any(s in flags for s in ['corporate_action_review','large_daily_move_review','stale_or_unavailable','suspended'])
        tier='core' if core else 'conditional' if supported else 'provisional'
        tier=ov.get('tier',tier)
        liquidity=f"{x['days_with_trades']}/20 verified traded sessions through {x['window_end']}; "
        liquidity+=f"median KZT turnover {fmt(x['median_daily_turnover_kzt'],0)}." if x['median_daily_turnover_kzt'] is not None else f"{x['turnover_observations']}/20 turnover observations (observed median KZT {fmt(x['observed_median_turnover_kzt'],0)})."
        evidence=(x['headline_event_date']+': '+x['headline_event']) if x['headline_event_date'] else 'No material company announcement found in the checked 30-day feed.'
        risk=[]
        if 'large_daily_move' in flags:risk.append('large unadjusted daily move; verify corporate action or bad print')
        if 'corporate_action_review' in flags:risk.append('dividend/split evidence can distort unadjusted returns')
        if 'repo_restriction' in flags:risk.append('repo-only restriction; distinguish cash-share access')
        if x['currency']=='USD':risk.append('USD/KZT exposure and local execution depth')
        if 'partial_history' in flags:risk.append('incomplete daily history')
        if x['liquidity_class']==3:risk.append('official liquidity class 3')
        if x['median_daily_turnover_kzt'] is not None and x['median_daily_turnover_kzt']<1000000:risk.append('small local daily turnover')
        if not risk:risk.append('historical bid/ask is not an executable quote')
        checks=['verify current KASE order-book price and depth']
        if x['deal_count_observations']<20:checks.append('obtain historical daily deal counts')
        if 'corporate_action_review' in flags or 'large_daily_move' in flags:checks.append('verify ex-date/split adjustment before interpreting returns')
        if tier=='provisional':checks.insert(0,'fill missing historical sessions before accepting rank')
        if 'repo_restriction' in flags:checks.append('check restriction scope and resumption date')
        cap=price_eligibility(x)[2]
        next_check=ov.get('next_check','; '.join(checks))+f'; confirm current per-share KASE price <= {fmt(cap,0)} {x["currency"]} and broker minimum lot/fees'
        watch.append(dict(rank=i,ticker=x['ticker'],issuer=x['issuer'],currency=x['currency'],last_price=x['last_price'],price_date=x['last_trade_date'] or x['registry_last_observation'],price_cap=cap,price_basis='Saved KASE last transaction; before fees',unfiltered_stock_rank=x['stock_rank'],market=x['market'],instrument_type=x['instrument_type'],tier=tier,score=x['score'],rationale=liquidity+' '+ov.get('evidence',evidence),key_risk=ov.get('risk','; '.join(risk)),next_check=next_check,primary_source_urls='; '.join(dict.fromkeys(u for u in [x['source_url'],x['trade_source_url'],*x['history_source_urls'].split('; '),x['headline_event_url'],*ov.get('source_urls',[])] if u)),profile='tickers/'+x['ticker']+'/profile.md'))
    previous=ROOT/'watchlist_24.csv';backup=OUT/'watchlist_24_before_price_cap.csv'
    if not backup.exists():shutil.copyfile(previous,backup)
    write_csv(ROOT/'watchlist_24.csv',watch)
    before=loadcsv(backup);old={r['ticker']:r for r in before};new={r['ticker']:r for r in watch}
    changes=[dict(change='removed',ticker=t,currency=rowmap[t]['currency'],last_price=rowmap[t]['last_price'],price_cap=price_eligibility(rowmap[t])[2],reason='above_price_cap') for t in old if t not in new]
    changes += [dict(change='added',ticker=t,currency=rowmap[t]['currency'],last_price=rowmap[t]['last_price'],price_cap=price_eligibility(rowmap[t])[2],reason='next_highest_ranked_price_eligible_listing') for t in new if t not in old]
    write_csv(OUT/'price_cap_changes.csv',changes)
    alternates=[]
    for i,x in enumerate(eligible[24:29],25):
        alternates.append(dict(rank=i,unfiltered_stock_rank=x['stock_rank'],ticker=x['ticker'],issuer=x['issuer'],currency=x['currency'],last_price=x['last_price'],price_date=x['last_trade_date'] or x['registry_last_observation'],price_cap=price_eligibility(x)[2],score=x['score'],reason=f"Score {x['score']:.2f} below price-eligible cutoff {eligible[23]['score']:.2f}; {x['days_with_trades']}/20 verified traded sessions, median turnover KZT {fmt(x['median_daily_turnover_kzt'],0)}. "+overrides.get(x['ticker'],{}).get('review','Lower combined liquidity/frequency/evidence score.'),source_url=x['source_url']))
    write_csv(ROOT/'alternates_5.csv',alternates)
    watchmap={w['ticker']:w for w in watch}
    cards={}
    for r in reg:
        code=r['ticker'];x=rowmap.get(code);w=watchmap.get(code);rr=byissuer[r['issuer_id']]
        es=[e for e in bye[code] if e['event_kind'] not in EXCLUDED_NEWS]
        recent=[e for e in es if e['recent_30d']]
        conclusion=f"Monitoring rank {w['rank']} — {w['tier']}" if w else 'Screened; not in top 24' if x else 'Reconciliation entry; outside stock/ETF screen'
        if r['trade_status']=='suspended':conclusion='Suspended; retain in registry'
        elif x and x['days_with_trades']==0:conclusion='Inactive in verified sessions / insufficient history; no monitoring selection'
        lines=[f'# {code} — {r["issuer"]}',f'**{conclusion}.** As of {ASOF} (Asia/Qyzylorda).',
            f'{r["instrument_type"]} · {r["market"]} · {r["board"]}/{r["category"] or "no category"} · {r["currency"]} · ISIN **{r["isin"]}** · listing ID {r["listing_id"]}.',
            f'Listing: {r["listing_status"]}; trade status: {r["trade_status"]} (source value `{r["trade_status_source"]}`); opening: {r["trade_opening_date"] or "unavailable"}. Official liquidity class: {r["liquidity_class"]}; market makers: {r["market_maker"] or "not shown"}.',
            'Related issuer lines: '+', '.join(f'[{a["ticker"]}](../{a["ticker"]}/profile.md)' for a in rr)+'.']
        if str(r['liquidity_class_directory'])!=str(r['liquidity_class']):lines += [f'Liquidity-class discrepancy: directory {r["liquidity_class_directory"]}; the dated November official list gives {r["liquidity_class"]}, used in the score. [Class source]({r["liquidity_class_source"]}).']
        if x:
            if x['scope']=='stock':
                ok,reason,cap=price_eligibility(x)
                lines += [f'Watchlist affordability: **{"passes" if ok else "excluded: "+reason}**; saved price {fmt(x["last_price"])} {x["currency"]}, cap {fmt(cap,0)} {x["currency"]}. This is a per-share snapshot filter before fees; verify current price and broker lot size.']
            lines += [f'Window: **{x["window_start"]}–{x["window_end"]}**, 20 completed KASE sessions; 20-session return baseline {x["return_baseline"]}.',
                mdtable(['Metric','Value'],[
                    ['Days with trades / verified sessions',f'{x["days_with_trades"]} / {x["verified_sessions"]} of 20'],['Verified no-trade / unavailable sessions',f'{x["verified_no_trade_sessions"]} / {x["unavailable_sessions"]}'],
                    ['Last verified trade date',x['last_trade_date'] or 'unavailable'],['Registry last observation',x['registry_last_observation'] or 'unavailable'],['Last observed price',f'{fmt(x["last_price"])} {x["currency"]}'],
                    ['Median daily turnover, KZT',fmt(x['median_daily_turnover_kzt'],0)],['Median daily deal count',fmt(x['median_daily_deals'],1)],
                    ['5 / 20-session price return, %',f'{fmt(x["return_5_sessions_pct"])} / {fmt(x["return_20_sessions_pct"])}'],['Daily return volatility, %',fmt(x['daily_return_volatility_pct'])],
                    ['Return observations / turnover observations / deal-count observations',f'{x["consecutive_return_observations"]} / {x["turnover_observations"]} / {x["deal_count_observations"]}'],
                    ['Screen score / stock rank',f'{x["score"]:.2f} / {x["stock_rank"] or "ETF only"}']]),
                f'Price convention: {x["price_convention"]}',f'Observed quote: bid **{fmt(x["bid_observed"])}**, ask **{fmt(x["ask_observed"])}** {x["currency"]}; {x["quote_timestamp"] or "no timestamp"}, Asia/Qyzylorda; **{x["quote_class"]}**. {x["quote_note"]}',
                f'Data-quality flags: {x["data_quality_flags"] or "none"}.',f'Blank metrics: {x["missing_metrics_reason"]}']
        if w:lines += [f'Why monitor: {w["rationale"]}',f'Key risk: {w["key_risk"]}.',f'Next check: {w["next_check"]}.']
        if not recent:lines+=['No material evidence found in the sources checked for the last 30 calendar days. This does not establish absence of news elsewhere.']
        for e in (recent[:5]+[a for a in es if not a['recent_30d']][:2]):
            role_fields=[f'{k.replace("_"," ")}: {e[k]}' for k in ['scheduled_date','record_date','approval_date','payment_start_date','payment_date','suspension_date','resumption_date'] if e.get(k)]
            lines += [f'- **Announced {e["announcement_datetime"]}** — [{e["title"]}]({e["source_url"]}) ({e["event_kind"]}; {e["applicability"]}). '+('; '.join(role_fields)+'.' if role_fields else 'Other date roles remain unverified; see event excerpts.')+((' Review: '+e['review_note']+' '+links([e.get('date_source_url')])) if e.get('review_note') else '')]
        if overrides.get(code,{}).get('review'):lines += ['Candidate review: '+overrides[code]['review']]
        if x:lines += ['Trading evidence: '+links([x['trade_source_url'],*x['history_source_urls'].split('; ')])+'.']
        lines += [f'All matched announcements and separate date fields: [events.csv](../../data/events.csv); unclassified date mentions: [date_mentions.csv](../../data/date_mentions.csv).',
            'Primary sources: '+links([r['source_url'],*r['directory_urls'].split('; '),r['bulk_source_url']])+'.',
            'Historical raw status dates are retained in universe.csv. An old exclusion/suspension date does not override the current directory status. Monitoring research only.']
        text='\n\n'.join(lines)+'\n';folder=ROOT/'tickers'/code;folder.mkdir(parents=True,exist_ok=True);(folder/'profile.md').write_text(text,encoding='utf-8');cards[code]=text
    batches=ROOT/'review_batches';batches.mkdir(exist_ok=True)
    for offset in range(0,36,6):
        lines=[f'# Candidate review batch {offset//6+1}', 'Programmatic compact cards for review. Read with the linked source excerpts; price gains are investigation signals.']
        for x in stockrows[offset:offset+6]:
            ov=overrides.get(x['ticker'],{});es=[e for e in bye[x['ticker']] if e['event_kind'] not in EXCLUDED_NEWS and e['recent_30d']]
            lines += [f'## {x["stock_rank"]}. {x["ticker"]} — {x["issuer"]}',f'Score {x["score"]}; trades {x["days_with_trades"]}/20; verified {x["verified_sessions"]}; median turnover KZT {fmt(x["median_daily_turnover_kzt"],0)}; 5d {fmt(x["return_5_sessions_pct"])}%; 20d {fmt(x["return_20_sessions_pct"])}%; volatility {fmt(x["daily_return_volatility_pct"])}%.',f'Flags: {x["data_quality_flags"]}.']
            for e in es[:2]:lines+=[f'- {e["announcement_datetime"][:10]}: [{e["title"]}]({e["source_url"]})']
            lines += [f'Review: {ov.get("review","Review using source-backed liquidity, missing-data penalties, event scope and action flags; no unsupported narrative uplift.")}',f'[Full card](../tickers/{x["ticker"]}/profile.md)']
        (batches/f'batch_{offset//6+1:02}.md').write_text('\n\n'.join(lines)+'\n',encoding='utf-8')
    # Friendly copies of the rule sources alongside a full machine-readable manifest.
    srcdir=ROOT/'sources';srcdir.mkdir(exist_ok=True);manifest=[]
    for p in CACHE.glob('*.json'):
        m=json.loads(p.read_text(encoding='utf-8'));manifest.append(m)
        if m['url'].endswith('.pdf') and m['status']==200:
            dst=srcdir/m['url'].rsplit('/',1)[-1]
            shutil.copyfile(p.with_suffix('.body'),dst)
    write_csv(ROOT/'source_manifest.csv',sorted(manifest,key=lambda x:x['url']))
    (ROOT/'issuer_index.md').write_text('# Issuer comparison index\n\n'+'\n'.join(f'- **{rs[0]["issuer"]}**: '+', '.join(f'[{r["ticker"]}](tickers/{r["ticker"]}/profile.md) ({r["instrument_type"]}, {r["currency"]})' for r in rs) for _,rs in sorted(byissuer.items(),key=lambda it:it[1][0]['issuer'].casefold()))+'\n',encoding='utf-8')
    # Static offline review viewer: no dependencies and no network calls.
    data=[]
    for r in reg:
        x=rowmap.get(r['ticker'],{});w=watchmap.get(r['ticker'],{})
        data.append(dict(ticker=r['ticker'],issuer=r['issuer'],market=r['market'],type=r['instrument_type'],scope=r['scope'],status=r['trade_status'],currency=r['currency'],rank=w.get('rank',''),tier=w.get('tier',''),score=x.get('score',''),price=x.get('last_price'),turnover=x.get('median_daily_turnover_kzt'),trades=x.get('days_with_trades'),card=card_html(cards[r['ticker']],r['ticker'])))
    template='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>KASE — All encompassing run #01</title><style>body{font:15px system-ui;margin:0;background:#f4f6f5;color:#182c27}header{padding:24px 32px;background:#123b30;color:white}h1{font-size:26px;margin:0 0 8px}main{padding:20px;display:grid;grid-template-columns:minmax(560px,1.1fr) minmax(360px,1fr);gap:20px}input,select{padding:10px;border:1px solid #b5c6bd;border-radius:6px;margin:0 5px 10px 0}table{width:100%;border-collapse:collapse;background:white}th,td{text-align:left;padding:9px;border-bottom:1px solid #e0e6e2}th{cursor:pointer;background:#e2ece6;position:sticky;top:0}tr:hover{background:#eaf4ef;cursor:pointer}.pane{max-height:76vh;overflow:auto;border:1px solid #cfdbd3;border-radius:8px}article{padding:22px;background:white;white-space:pre-wrap;line-height:1.55;overflow-wrap:anywhere}small{color:#c3d8cf}a{color:#168054}.badge{font-size:12px;color:#46725c}@media(max-width:1000px){main{display:block}.pane{margin-bottom:20px;max-height:60vh}}</style><header><h1>All encompassing run #01</h1><div>195 listings · 141 shares · 27 ETFs · 24 monitoring selections</div><small>As of __ASOF__ · 20-session window ends 25 November 2026 · historical quotes</small></header><main><section><input id="q" placeholder="Search ticker or issuer"><select id="scope"><option value="all">All registry entries</option><option value="watch">Watchlist 24</option><option value="stock">Shares</option><option value="ETF">ETFs</option><option value="reconciliation_only">Receipts / other funds</option></select><select id="market"><option value="">Both markets</option><option>KASE local</option><option>KASE Global</option></select><p><a href="report.md">Report</a> · <a href="watchlist_24.csv">Watchlist CSV</a> · <a href="screen.csv">Full screen CSV</a> · <a href="issuer_index.md">Issuer comparison index</a> · <a href="README.md">Reproduce run</a></p><div class="pane"><table><thead><tr><th data-sort="rank">Rank</th><th data-sort="ticker">Ticker</th><th data-sort="issuer">Issuer</th><th data-sort="trades">Days</th><th data-sort="turnover">Median KZT</th></tr></thead><tbody id="body"></tbody></table></div><p id="count"></p></section><section><div class="pane"><article id="card">Select a ticker to read its evidence card. Markdown source links remain available in each profile.md.</article></div><p id="plink"></p></section></main><script>const data=__DATA__;const q=document.querySelector('#q'),scope=document.querySelector('#scope'),market=document.querySelector('#market');let sort='rank',ascending=true;const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function render(){let a=data.filter(x=>(x.ticker+' '+x.issuer).toLowerCase().includes(q.value.toLowerCase())&&(scope.value==='all'||scope.value==='watch'&&x.rank||x.scope===scope.value)&&(!market.value||x.market===market.value));a.sort((a,b)=>{let x=a[sort],y=b[sort];if(x===''||x==null)return 1;if(y===''||y==null)return -1;return (typeof x==='number'?x-y:String(x).localeCompare(String(y)))*(ascending?1:-1)});document.querySelector('#body').innerHTML=a.map(x=>`<tr data-t="${esc(x.ticker)}"><td>${x.rank||''}</td><td><b>${esc(x.ticker)}</b><br><span class="badge">${esc(x.tier||x.type)}</span></td><td>${esc(x.issuer)}<br><span class="badge">${esc(x.market)} · ${esc(x.currency)}</span></td><td>${x.trades??'—'}</td><td>${x.turnover==null?'—':Math.round(x.turnover).toLocaleString()}</td></tr>`).join('');document.querySelector('#count').textContent=a.length+' listings shown';document.querySelectorAll('[data-t]').forEach(el=>el.onclick=()=>{const x=data.find(y=>y.ticker===el.dataset.t);document.querySelector('#card').textContent=x.card;document.querySelector('#plink').innerHTML=`<a href="tickers/${encodeURIComponent(x.ticker)}/profile.md">Open ${esc(x.ticker)} profile.md</a>`})}q.oninput=scope.onchange=market.onchange=render;document.querySelectorAll('[data-sort]').forEach(el=>el.onclick=()=>{ascending=sort===el.dataset.sort?!ascending:true;sort=el.dataset.sort;render()});render();</script></html>'''
    template=template.replace('white-space:pre-wrap;','').replace("document.querySelector('#card').textContent=x.card","document.querySelector('#card').innerHTML=x.card")
    template=template.replace('195 listings · 141 shares · 27 ETFs · 24 monitoring selections','195 listings · 141 shares · 27 ETFs · 24 monitoring selections<br>Watchlist per-share caps: USD 300 / KZT 50,000 · saved November 25 prices')
    template=template.replace('<th data-sort="trades">Days</th>','<th data-sort="price">Saved price</th><th data-sort="trades">Days</th>')
    template=template.replace('<td>${x.trades??\'—\'}</td>','<td>${x.price==null?\'—\':x.price.toLocaleString()} ${esc(x.currency)}</td><td>${x.trades??\'—\'}</td>')
    (ROOT/'review_index.html').write_text(template.replace('__ASOF__',ASOF).replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('</','<\\/')),encoding='utf-8')
    write_report(state,watch,alternates,reg,rows,manifest,byissuer)
    verify(reg,rows,watch,cards,stockrows)
    print(json.dumps(dict(profiles=len(cards),screen=len(rows),watchlist=len(watch),watchlist_markets=dict(Counter(w['market'] for w in watch)),tiers=dict(Counter(w['tier'] for w in watch))),ensure_ascii=False))

def write_report(state,watch,alternates,reg,rows,manifest,byissuer):
    counts=state['counts'];stockrows=[r for r in rows if r['scope']=='stock'];missing=Counter()
    for r in rows:
        for f in r['data_quality_flags'].split('; '):
            if f:missing[f]+=1
    history_summary=(OUT/'history_collection_summary.json')
    hs=json.loads(history_summary.read_text(encoding='utf-8')) if history_summary.exists() else {}
    failures=[m for m in manifest if m.get('status')!=200]
    t=[ '# KASE universe screen — All encompassing run #01',
        f'Analysis cutoff: **{ASOF}**, Asia/Qyzylorda (UTC+05). Artifact generated {datetime.now(timezone.utc).isoformat()}. Latest completed session: **2026-11-25**. Local calculation window: **2026-10-29–2026-11-25**, baseline **2026-10-28**. Global USD window: **2026-10-28–2026-11-25**, baseline **2026-10-27**, excluding the November 11 Global USD closure. **AIR_KZ and GALP_KZ trade in KZT and use the local calendar**, including November 11. Each window has 20 completed sessions. Today’s session is excluded.',
        'Sector-calendar evidence: [KASE November schedule](https://kase.kz/en/information/news/show/1580912) closes Global USD trading on November 11 and November 26; [December schedule](https://kase.kz/en/information/news/show/1581160) closes all KASE markets on December 16. These closures must be considered when scheduling checks through December 17.',
        'Start with [review_index.html](review_index.html) for offline search and card review, [watchlist_24.csv](watchlist_24.csv) for the 24 selections, or [issuer_index.md](issuer_index.md) for related listings. This is a monitoring list for review.',
        '## Coverage and reconciliation',
        mdtable(['Directory','Ordinary','Preferred','ETF','Receipts','Other funds','Total'],[[name,c.get('ordinary share',0),c.get('preferred share',0),c.get('ETF',0),c.get('depository receipts',0),c.get('Mutual Funds',0),sum(c.values())] for name,c in counts.items()]),
        '**195 distinct listing IDs/tickers** reconcile between the full bulk response and the three instrument-directory transfer-state arrays: **141 shares (85 local, 56 Global), 27 ETFs, eight depositary receipts and 19 other funds**. All 195 have profile cards; all 168 shares/ETFs have screen rows; receipts and other funds remain reconciliation-only. No bonds enter the registry or rankings.',
        f'Full 20-session activity coverage is supported for **{sum(x["verified_sessions"]==20 for x in rows)} of 168 instruments** ({sum(x["scope"]=="stock" and x["verified_sessions"]==20 for x in rows)} shares and {sum(x["scope"]=="ETF" and x["verified_sessions"]==20 for x in rows)} ETFs). The rest retain partial history. Exact missing listing/session pairs are in [data/coverage_gaps.csv](data/coverage_gaps.csv); per-listing counts are in data/coverage_summary.csv. Historical daily deal-count medians are unsupported for every listing, and remain blank. All final 24 share selections have 20 verified traded sessions.',
        'Current suspended entries retained: '+', '.join(r['ticker']+' ('+r['instrument_type']+')' for r in reg if r['trade_status']=='suspended')+'. Zero observed trades in an incomplete history is labeled insufficient evidence, not proof of permanent inactivity.',
        'The requested 54 Global stocks differs from the retrieved current directory count of 56. The November monthly liquidity list lacks two currently listed ordinary shares, **MRVL_KZ** (listed November 3, opened November 5) and **ANT_KZ** (listed/opened November 19), which reconcile that difference. SKHYd is an additional receipt, not a stock. Counts follow current source data.',
        'The visible directory pages paginate their display, but the embedded public `/api/instruments/securities` arrays contain the full unpaginated directory. The complete filtered bulk API independently reconciles all IDs. The guessed `/instruments/kase-global` path returned the local default tab and was discarded; the correct Global directory path is `/instruments/global`. The market page’s recent-trading table is a subset, not the universe.',
        'Current status comes from directory `trade_status_en` and current inclusion. Raw historical suspension, resumption and exclusion dates are retained separately; several active listings have old exclusion dates from prior listing episodes. Missing prices are kept. Repo-only corporate-action restrictions are not treated as cash-share suspensions.',
        '## Rules and eligible instruments',
        'Official [listing rules](https://kase.kz/files/normative_base/listing_rules_eng.pdf), [November liquidity list](https://kase.kz/files/normative_base/liquid_2026_nov_eng.pdf), [liquidity methodology](https://kase.kz/files/normative_base/metodika_liquid.pdf), and [Global eligibility list](https://kase.kz/files/normative_base/list_exchanges_global_eng.pdf) are cached and copied to sources/. The Global eligibility list was approved November 17, 2026 and names eligible exchange segments and indices; it is not a replacement for the actual admitted-instrument directory. The official list effective November 1–30 takes precedence over 15 differing directory class values. The three new listings absent from the monthly list use directory values. Both values and their provenance are preserved in universe.csv and data/liquidity_reconciliation.csv.',
        '## Data, prices and calculations',
        'The ordinary daily-results API returns the latest session only and silently ignores `date_trade=2026-11-24`: its rows remained November 25. That response was not misused as historical data. The public KASE TradingView archive supplies daily OHLC bars. Its `v` field was validated as KZT turnover against HSBK, CCBNp and NVDA_KZ latest results; this is local KASE activity, including Global tickers. Historical per-session deal counts are not exposed by this archive.',
        'Every exact source URL is cached with timestamp, HTTP status and SHA256; successful bulk tables are reused, and failed history calls were retried once. See [source_manifest.csv](source_manifest.csv), data/history_normalized.csv and data/session_panel.csv. The archive collector records retrieval gaps. No U.S. primary-market price or volume is substituted.',
        'Unadjusted last-transaction close in the listing quote currency is used. Return over n sessions = `100 * (P_t / P_(t-n) - 1)`, using exact KASE-session endpoints, with no forward filling or compression to observed trades. Twenty-session returns require the extra baseline. Daily volatility is the sample standard deviation (ddof=1) of adjacent-session simple returns within the 20-session window (at most 19 pairs), in percent per day, requiring at least 10 valid pairs; it is not annualized. Prices are not dividend/split adjusted.',
        'Days with trades count positive-volume archive bars and verified daily results. Explicit zero-volume bars or absence from a complete latest-session segment table are verified no-trade observations. Missing archive bars are unavailable, not invented zero-volume sessions. Twenty-session turnover/deal medians require 20 supported observations including verified zeros; observed-sample medians and sample sizes are separate fields. Unsupported values remain blank. Return flags require corporate-action review rather than an assumed adjustment.',
        'Observed bid/offer fields retain their KASE timestamps and are historical. Many are crossed or aggregate non-simultaneous order observations. They are not current executable quotes, and no usable spread is calculated.',
        '## Ranking rubric',
        'Python ranks all 168 shares/ETFs; the watchlist selects the top 24 distinct share listings after the per-share price filter below. ETFs retain scores/cards and are not counted as stocks. Positive weights sum to 100: trading frequency 35, KZT turnover 30, deal count 10, official liquidity class 5, latest-trade freshness 5, recent material evidence 5, verified forward event 5, history coverage 5. Liquidity and frequency thus carry 80% of positive weight.',
        'Frequency = 35×verified traded days/20. Turnover = 30×min(1,log10(1+observed median KZT turnover)/8)×turnover observations/20. Deal-count score uses weight 10, log denominator 3 and deal observations/20. Class 1/2/3 gives 5/2.5/0. Latest-session trade gives 5 freshness points, an observation within seven calendar days gives 2. At least one recent material announcement or explicitly dated event through December 17 gives the corresponding 5 points. Coverage = 5×verified sessions/20.',
        'Penalties: unavailable sessions 10×missing/20; suspended status 35; stale/missing observation (>7 calendar days) 15; any >15% adjacent daily move or >15% five-session jump 5; dividend/split review flag 3. With all 19 adjacent in-window return pairs available, observed volatility >5% adds min(10, volatility); otherwise the maximum 10-point volatility-risk reserve applies, even if the supported subset looks calm. Removing price observations therefore cannot reduce the volatility penalty. The volatility metric itself remains blank below 10 pairs. Median turnover below KZT 1m with at least 15 observations is flagged low_observed_turnover. Exact score components are in screen.csv. Ties resolve by traded-day count, observed turnover, then exact ticker.',
        'Core requires at least 18 traded sessions, a full turnover median ≥KZT 1m, supported volatility, and no corporate-action/large-move/stale/suspended flag. Conditional requires at least 15 supported sessions and turnover observations, with an explicit next check. Less-supported slots are provisional. Human review checks source meaning and gaps; it does not add unsupported subjective score points. Historical deal-count gaps apply even to core monitoring candidates.',
        '## News and event coverage',
        f'Last 30 calendar days: **{NEWS_START}–2026-11-26**, through the analysis cutoff. English and Russian bulk feeds were fetched in full; an English **August 28–October 26** buffer was scanned for dates through **{HORIZON}**. Feed counts: '+', '.join(str(n['retrieved'])+'/'+str(n['count']) for n in state['news_coverage'])+f'. {state["duplicates"]} translation/reprint rows were deduplicated; audit in data/news_dedup_audit.csv.',
        'Exact tickers are case-sensitive and boundary-matched; issuer legal/short aliases are checked against headlines. Related share classes retain issuer-level evidence with an applicability warning. KASE (the exchange’s own ticker) is disambiguated from routine exchange attribution. Routine bond coupons, market summaries, ownership snapshots and market-maker notices do not get material-event score credit. Translation dedup uses matching publication timestamp/rubrics and identifiers where available; normalized identical-body reprints are also removed. Ambiguous rows remain, so absence/completeness of company disclosure is not asserted.',
        'Announcement, scheduled meeting, record, approval, payment-start, actual payment, suspension and resumption fields are separate in data/events.csv. Only explicitly identified date roles feed the forward-event score. Numbered multi-security notices are matched to each ticker’s block. Other dates remain contextual mentions in data/date_mentions.csv. Repo settlement cutoffs are not relabeled record dates; repo resumptions are operational monitoring events, not asserted dividend payments. Events announced before August 28 or not published in the checked KASE feeds may be missing.',
        'Automatic explicit-date extraction uses English text; ambiguous source years remain documented rather than guessed. Retained Russian-only matched items in this run are market summaries, ownership snapshots or market-maker notices, all excluded from material-event scoring. The 30-day feeds and older English buffer are complete for their requested API ranges, but this does not establish completeness of disclosures outside those ranges or KASE.',
        'Source review, including six supplemental checks, resolved key ambiguities: the Kaspi release covers Q3/9M 2026 despite a 2024 headline; the BAST attachment confirms the December 11, 2026 auditor-selection meeting despite a 2025 dateline; the KazTransOil subsidiary distribution is not a dividend on KZTO shares; KEGOC approval October 8, record October 14, payment-start November 1 and actual payment November 9 remain separate. No assumed ex-date or dividend entitlement is used.',
        '## Top 24',
        '**User price caps: USD 300 or KZT 50,000 per share, inclusive.** The cap uses the saved KASE last transaction in the listing currency, before fees, with price date shown below. No new live-price retrieval was performed for this revision. Missing/nonpositive prices or unsupported currencies cannot qualify. This is an eligibility filter after scoring: the full registry, screen metrics and original stock ranks remain available. Verify the current price and broker minimum lot before sizing a position.',
        f'{len(eligible_stocks(rows))} of {len(stockrows)} share listings pass the saved-price filter. All 24 selected prices are dated November 25. Removed from the prior watchlist: AAPL_KZ (USD 350.04), META_KZ (USD 578.23), MSFT_KZ (USD 480.50). Added: VZ_KZ (USD 47.92), CCBNp (KZT 5,851.60), F_KZ (USD 11.80). Audit: data/watchlist_eligibility.csv, data/price_cap_changes.csv and data/watchlist_24_before_price_cap.csv. Reruns retain this policy through selection_policy.json.',
        mdtable(['Rank','Ticker','Saved price','Price date','Market','Tier','Score','Rationale'],[[w['rank'],f'[{w["ticker"]}]({w["profile"]})',f'{fmt(w["last_price"])} {w["currency"]}',w['price_date'],w['market'],w['tier'],f'{w["score"]:.2f}',w['rationale']] for w in watch]),
        'Market split: '+', '.join(f'{k}: {v}' for k,v in Counter(w['market'] for w in watch).items())+'. Tier split: '+', '.join(f'{k}: {v}' for k,v in Counter(w['tier'] for w in watch).items())+'.',
    ]
    chosen=defaultdict(list)
    for w in watch:chosen[reg[[r['ticker'] for r in reg].index(w['ticker'])]['issuer_id']].append(w['ticker'])
    doubles=[codes for codes in chosen.values() if len(codes)>1]
    t += ['Same-issuer selections: '+('; '.join(', '.join(a)+' independently clears the price-eligible ticker ranking because each has its own local liquidity and share-class rights. Both are Bank CenterCredit exposure and do not add issuer diversification; assess their combined position size' for a in doubles) if doubles else 'none')+'.',
        '## First five price-eligible alternates',mdtable(['Rank','Ticker','Saved price','Why below cutoff'],[[a['rank'],a['ticker'],f'{fmt(a["last_price"])} {a["currency"]}',a['reason']] for a in alternates]),
        '## Review, spot checks and unresolved issues',
        'Compact review batches cover the top 36 unfiltered share candidates; all price-capped selections and first five alternates were included in that review. OXY_KZ and NEM_KZ were also reviewed because missing sessions could change their rank. See review_batches/ and review_overrides.json for all 38 source-specific review notes. All six supplemental issuer/exchange lookups were used and logged in supplemental_lookups.csv; the three required spot checks are included in that budget. The price-cap revision reuses those sources.',
        f'Price-eligible cutoff sensitivity: {watch[-1]["ticker"]} leads first alternate {alternates[0]["ticker"]} by {watch[-1]["score"]-alternates[0]["score"]:.4f} score points. OXY_KZ and NEM_KZ have one unavailable session each; a hypothetical completed-history scenario can move them across the cutoff, but this is not verified evidence and does not alter their saved rank. See [data/ranking_sensitivity.csv](data/ranking_sensitivity.csv). Current official data cannot distinguish those absent archive bars from no trading, and the supplemental budget is exhausted. Unknown historical deal counts could reorder close candidates; exact ranks should not be treated as robust economic differences.',
        'Required spot checks: **HSBK** ordinary, **CCBNp** preferred convertible, and **NVDA_KZ** Global ordinary. Their detail pages were compared with registry ticker/ISIN/currency/status, daily result close/turnover and archive close/turnover. See [data/spot_checks.csv](data/spot_checks.csv). CCBNp’s exact lower-case suffix is preserved.',
        'Material gaps: historical daily deal counts unavailable from the public archive; missing archive bars are not automatically no-trade days; quotes are historical and often crossed; returns remain unadjusted and may include corporate actions or anomalous prints; announcements can refer to older reporting periods; future-date extraction is conservative. Conditional/provisional next checks are in watchlist_24.csv and each card.',
        'Quality-flag counts: '+', '.join(f'{k}: {v}' for k,v in sorted(missing.items()))+'.',
        'Non-200 source requests: '+('; '.join(f'{m["status"]} {m["url"]}' for m in failures) if failures else 'none among retained cache requests')+'. Intentional no_data chart probes and ignored date parameters are documented in collector/probe notes; HTTP 200 alone is not evidence of historical coverage.',
        'All artifact counts and ticker IDs are asserted by build_artifacts.py; see verification.json. Rerun instructions and fixed-cutoff behavior are in README.md.'
    ]
    (ROOT/'report.md').write_text('\n\n'.join(t)+'\n',encoding='utf-8')

def verify(reg,rows,watch,cards,stockrows):
    regids={r['ticker']:r['listing_id'] for r in reg}
    assert len(regids)==len(reg)==195
    assert len(rows)==168 and sum(r['scope']=='stock' for r in rows)==141
    assert set(cards)==set(regids)
    assert {r['ticker'] for r in rows}=={r['ticker'] for r in reg if r['scope'] in ('stock','ETF')}
    assert all(regids[r['ticker']]==r['listing_id'] for r in rows)
    assert len({w['ticker'] for w in watch})==len(watch)==24
    assert [w['ticker'] for w in watch]==[x['ticker'] for x in eligible_stocks(rows)[:24]]
    assert all(0<w['last_price']<=policy()['price_caps'][w['currency']] for w in watch)
    assert all(w['price_date']=='2026-11-25' for w in watch)
    assert all((ROOT/'tickers'/r['ticker']/'profile.md').exists() for r in reg)
    assert len(list((ROOT/'tickers').glob('*/profile.md')))==195
    reviewed=json.loads((ROOT/'review_overrides.json').read_text(encoding='utf-8'))
    assert all(x['ticker'] in reviewed for x in stockrows[:36])
    assert len(loadcsv(ROOT/'supplemental_lookups.csv'))==6
    assert all(r['days_with_trades']+r['verified_no_trade_sessions']==r['verified_sessions'] for r in rows)
    assert all(r['verified_sessions']+r['unavailable_sessions']==20 for r in rows)
    assert all(r['median_daily_turnover_kzt'] is None or r['turnover_observations']==20 for r in rows)
    assert all(r['median_daily_deals'] is None or r['deal_count_observations']==20 for r in rows)
    write_json(ROOT/'verification.json',dict(passed=True,registry=195,screen=168,stocks=141,ETFs=27,profiles=195,watchlist=24,alternates=5,review_candidates=len(reviewed),supplemental_lookups=6,case_sensitive_ids_reconciled=True,session_state_arithmetic=True,medians_require_20_observations=True,watchlist_price_caps=policy()['price_caps'],price_eligible_stocks=len(eligible_stocks(rows)),watchlist_prices_within_caps=True,watchlist_price_date='2026-11-25'))

if __name__=='__main__':main()
