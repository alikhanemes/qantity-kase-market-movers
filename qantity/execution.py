"""Portfolio-aware advisory meetup after independent public research.

Only the three guards receive a minimal private snapshot. No broker/account
tools exist. The outsider remains entirely outside this stage.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import math
import tomllib

from .common import read_json, write_json, stamp, digest, parse_time, now
from .council import Council
from .isolated import execute
from .portfolio import size_council
from .workflow import GUARDS


def prepare_context(run, target):
    """Freeze the scheduled execution snapshot without editing manual files."""
    run, target = Path(run), Path(target)
    if target.exists():
        return target
    public = Council(run)
    root = run.parents[1]
    rules = read_json(run/'inputs/rules.json')
    portfolio = read_json(run/'inputs/portfolio.json', {})
    confirmation = read_json(root/'config/portfolio_confirmation.json', {})
    source = root/'portfolio/current portfolio status.md'
    cutoff = parse_time(public.state['cutoff'])
    if (confirmation.get('source_sha256') == digest(source.read_bytes()) and
            confirmation.get('holdings_complete') is True and confirmation.get('open_orders_complete') is True and
            0 <= (cutoff-parse_time(confirmation['confirmed_at'])).total_seconds() <= rules.get('portfolio_max_age_hours',36)*3600):
        from .portfolio import read_portfolio
        portfolio = read_portfolio(root,cutoff,rules.get('portfolio_max_age_hours',36))
        if portfolio['status'] not in ('missing','invalid','historical_unavailable','stale'):
            portfolio.update(status='current',asof=confirmation['confirmed_at'],holdings_complete=True,
                             open_orders_complete=True,open_orders=confirmation['open_orders'],
                             gaps=['Dated user confirmation matches the unchanged manual source; actual fills remain unknown.'])
    terms={c:dict(v,estimated_slippage_bps=rules.get('slippage_bps')) for c,v in rules.get('fees',{}).items() if isinstance(v,dict)}
    evidence=public.evidence
    identity={t:v['identity'] for t,v in evidence.items()}
    for lot in portfolio.get('holdings',[]):
        identity.setdefault(lot['ticker'],{'ticker':lot['ticker'],'currency':lot['currency'],'held_only':True})
    context={'workflow_kind':'scheduled','as_of':public.state['cutoff'],
             'authorization':read_json(root/'config/council.json')['execution_meetup']['authorization'],
             'notice_review_checked_at':read_json(run/'preflight.json')['notice_review']['checked_at'],
             'portfolio':portfolio,'rules':rules,'terms':terms,'public_evidence':evidence,
             'scope':{t:v.get('scope',{'status':'unknown'}) for t,v in evidence.items()},
             'eligible_identity':identity,'features':read_json(run/'inputs/features.json'),
             'planning_instructions':'Mandatory concrete portfolio-aware plan. Complete the same original run budget; do not reset timer/searches. Unknown book/scope means explicitly conditional after-open terms, not blind orders. Unknown balances/commitments cannot be assumed zero.'}
    write_json(target,context,immutable=True)
    return target

PROPOSAL_FIELDS = ('ticker','venue','currency','side','quantity','order_type','limit_price','lot_size',
                   'fee_rate','minimum_fee','estimated_slippage_bps','max_spread_bps','max_participation',
                   'reason','source_refs','trigger','invalidation','holding_period','live_conditions','when',
                   'trigger_price','stop_price','target_price','entry_rule','lookback_sessions','holding_sessions',
                   'market_open','start_date','end_date','exit_at_end')

CONTRACT = '''Return JSON only, with job_id,status (complete/partial),fixture:false,tool_calls:[],searches:[].
You are a portfolio-aware advisory execution guard. This user explicitly authorizes the three guards to
receive the same minimal private portfolio snapshot. Never transmit/cancel orders or access an account.
Use only supplied evidence. The packet as_of identifies this snapshot; preserve the earlier morning.
For an explicit current-data follow-up the user removed08:00. Original publication/observation times
determine financial fact eligibility; a later retrieved_at/check time does not turn a November release
into post-cutoff news. Use the actually supplied fresh facts, with their source and retrieval times.
Produce decisions, not just watchlists: cover EVERY held ticker with holding_actions:[{ticker,action
(hold/add/reduce/exit),quantity_held,quantity_to_trade,reason,invalidation,review_at}]. A hold is a concrete
decision and does not require inventing a sale. Existing holdings outside the active watchlist must still
receive a management decision, without adding them to the research watchlist. Missing issuer evidence
does not justify a sale. Existing unspent cash is an allocation; a cash reserve may be the best choice.
For each supported new trade give an exact integer quantity and full conditional execution terms, not
"watch". No blind auction order without a verified indicative price/depth. Missing live book data should
produce a specific after-open conditional plan, with numeric price/spread/depth/actual-turnover trigger,
placement/cancel window, stop/invalidation, target, lookback, holding horizon and costs. Never assume a
conditional trigger is already met. A price stop can gap and is not a maximum loss guarantee.
Respect the shared currency-specific cash and existing held shares, fees and commitments. Do not spend
the same cash in multiple alternatives. Planned FX or sale proceeds cannot fund opening buys. Show
portfolio_effect:{entry_cash_reserved_by_currency,remaining_cash_by_currency,modeled_stop_loss_by_currency}
for the combined list, including fees and stated slippage assumptions. No user loss tolerance was supplied;
label any chosen risk cap as an assistant planning assumption, not a user mandate. Prefer at most three
trades and keep an explicit reserve. No need to deploy all cash. Keep position risk including existing lots
visible. Approved fees are planning inputs; extra minimums/lot assumptions require broker-preview checks.
Unknown scope means conditional-only, never silently open. A known suspension blocks a proposal.
Every proposal requires proposal_id plus these fields: ''' + ','.join(PROPOSAL_FIELDS) + '''.
Numeric prices/quantity/horizon/lookback must be JSON numbers. source_refs are original URLs with
source_session_date or source_time and retrieved_at. Include assumptions:[] and gaps:[]; no made-up facts.
Use side exactly BUY or SELL (uppercase), venue KASE or KASE GLOBAL, and order_type exactly LIMIT.
Conditional timing belongs in trigger/entry_rule/live_conditions; conditional_limit is not an order type.
FIRST phase: independently return proposals:[] or up to three fully specified proposals, holding_actions,
portfolio_effect, no_auction_orders (boolean), reasons. Do not see peers before saving this first pass.
When supplemental candidates are requested, also return supplemental_decisions:[{ticker,decision
(buy_now/conditional_buy/wait/avoid),quantity,reason,entry_conditions,maximum_limit,cancel_at}]. Cover
ANT_KZ and OXY_KZ explicitly if present. Zero quantity is a concrete wait/avoid decision, not an order.
CHAIR phase: act as the strategist investment chair. Compare the saved independent plans and outsider.
Choose one combined executable conditional plan with proposals (max3), holding_actions, portfolio_effect,
no_auction_orders and disagreements. You have a vote; Python does not. Give your own reason for priorities.
Do not merely forward three incompatible watchlists. Preserve dissent. Your chosen terms are frozen for
the final two independent approvals. New terms need the same evidence and full schema.
APPROVAL phase: return approved_proposal_ids (exact chair IDs in allocation order), rejected_proposals
[{proposal_id,reason}], holding_actions, gaps, disagreements. Approve the exact combined quantities and
terms only if feasible within your remit. Do not silently change terms. An empty list is allowed with
specific economic/execution reasons, not simply because public research was formerly watch-only.
'''


def normalize_execution_result(value):
    """Normalize lexical labels only; never change economics or raw evidence."""
    value=__import__('copy').deepcopy(value)
    for p in value.get('proposals',[]):
        if isinstance(p.get('side'),str): p['side']=p['side'].upper()
        if isinstance(p.get('order_type'),str):
            label=p['order_type'].upper()
            if label in ('LIMIT','CONDITIONAL_LIMIT'): p['order_type']='LIMIT'
        if isinstance(p.get('venue'),str):
            label=p['venue'].upper()
            if label in ('KASE','KASE LOCAL'): p['venue']='KASE'
            elif label=='KASE GLOBAL': p['venue']='KASE GLOBAL'
    return value


def minimal_portfolio(snapshot):
    fields = ('asof','cutoff','status','holdings','cash','open_orders','holdings_complete','open_orders_complete','gaps')
    return {k: snapshot.get(k) for k in fields}


def validate_proposals(result, context):
    proposals = result.get('proposals', [])
    if not isinstance(proposals, list) or len(proposals) > 3:
        raise ValueError('At most three combined proposals required')
    ids = set()
    for p in proposals:
        if not isinstance(p, dict) or not p.get('proposal_id') or p['proposal_id'] in ids:
            raise ValueError('Unique proposal IDs required')
        ids.add(p['proposal_id'])
        if any(k not in p for k in PROPOSAL_FIELDS):
            raise ValueError('Proposal missing fields: ' + ','.join(k for k in PROPOSAL_FIELDS if k not in p))
        if p['ticker'] not in context['eligible_identity'] or p['side'] not in ('BUY','SELL') or p['order_type'] != 'LIMIT':
            raise ValueError('Unsupported instrument/side/order type')
        if context['scope'].get(p['ticker'],{}).get('status') == 'closed':
            raise ValueError('Known closure blocks proposal')
        for k in ('quantity','lot_size','lookback_sessions','holding_sessions'):
            if not isinstance(p[k], int) or isinstance(p[k], bool) or p[k] <= 0:
                raise ValueError('Positive integer required: ' + k)
        for k in ('limit_price','trigger_price','stop_price','target_price'):
            if not isinstance(p[k], (int,float)) or isinstance(p[k], bool) or not math.isfinite(p[k]) or p[k] <= 0:
                raise ValueError('Positive finite price required: ' + k)
        if p['side'] == 'BUY' and not p['stop_price'] < p['limit_price'] < p['target_price']:
            raise ValueError('Buy stop/entry/target ordering invalid')
        terms = context['terms'][p['currency']]
        for k in ('fee_rate','minimum_fee','estimated_slippage_bps'):
            if p[k] != terms[k]:
                raise ValueError('Changed supplied cost assumption: '+k)
        if not all(p[k] for k in ('source_refs','trigger','invalidation','holding_period','when','live_conditions')):
            raise ValueError('Complete sources, placement/cancellation and live conditions required')


class ExecutionMeetup:
    def __init__(self, run, folder, context_file):
        self.run, self.folder = Path(run), Path(folder)
        self.context = read_json(context_file)
        if not self.context or not self.context.get('authorization') or not self.context.get('notice_review_checked_at'):
            raise ValueError('Dated user authorization and parent notice check required')
        public = Council(self.run)
        calendar = read_json(self.run / 'inputs/calendar_raw.json', {})
        if not any(r['date0'] == self.run.name and r['is_work'] for r in calendar.get('rows', [])):
            raise ValueError('Official exchange calendar closed/unknown')
        if not public.isolation_attestation()['passed']:
            raise ValueError('Isolated launch probe must pass')
        if parse_time(self.context['portfolio']['asof']) > parse_time(self.context['as_of']):
            raise ValueError('Private snapshot is later than the meetup cutoff')
        self.public = public
        self.config = read_json(self.run.parents[1] / 'config/council.json')
        self.folder.mkdir(parents=True, exist_ok=True)
        write_json(self.folder / 'context.json', self.context, immutable=True)
        self.state = read_json(self.folder / 'state.json') or {'started_at':stamp(),'jobs':{},'status':'running',
              'context_sha256':digest(self.context),'max_elapsed_minutes':30,'cap':min(3,self.config['max_parallel'])}
        if self.context.get('workflow_kind') == 'scheduled':
            self.state['started_at'] = public.state['original_started_at']
            self.state['max_elapsed_minutes'] = self.context['rules']['max_elapsed_minutes']
        self.save()

    def save(self):
        write_json(self.folder / 'state.json', self.state)

    def packet(self, role, phase, **extra):
        if role not in GUARDS:
            raise ValueError('Private execution packets are restricted to the three guards')
        evidence = self.context.get('public_evidence') or self.public.guard_evidence(role)
        # Keep the decision packet compact without changing source facts.
        evidence=__import__('copy').deepcopy(evidence)
        keep=('last_price','last_date','latest_completed_session','return_1_pct','return_5_pct','return_20_pct',
              'median_turnover_kzt_20','latest_turnover_kzt','current_turnover_kzt','latest_intraday_trade_count',
              'current_trade_price','current_source_time','gaps','stale')
        for record in evidence.values():
            record.pop('latest_official_summary',None)
            record['features']={k:v for k,v in record.get('features',{}).items() if k in keep}
            for n in record.get('news',[]):
                n['body']=n.get('body','')[:1500]
        derived=read_json(self.folder.parent/'derived_features_addendum.json',{})
        for ticker,record in evidence.items():
            if ticker in derived.get('features',{}):
                record['features']={k:v for k,v in derived['features'][ticker].items() if k in keep}
        if role == 'price_guard':
            evidence = {t:{k:v for k,v in e.items() if k not in ('news','news_coverage')} for t,e in evidence.items()}
        context = {k:v for k,v in self.context.items() if k not in ('public_evidence','portfolio','features','current_price_summaries')}
        context['held_only_price_summaries']={t:v for t,v in self.context.get('current_price_summaries',{}).items() if t not in evidence}
        return dict(context, mode='guard_execution', phase=phase, evidence=evidence,
                    portfolio=minimal_portfolio(self.context['portfolio']),
                    isolation_attestation=self.public.isolation_attestation(), **extra)

    def validate(self, jid, phase, result):
        if result.get('job_id') != jid or result.get('status') not in ('complete','partial','blocked'):
            raise ValueError('Wrong execution result envelope')
        if result.get('fixture') is not False or result.get('tool_calls') != [] or result.get('searches') != []:
            raise ValueError('Live tool-free execution review required')
        if result['status'] == 'blocked':
            if not result.get('gaps'): raise ValueError('Blocked result needs gap')
            return
        held = {h['ticker'] for h in self.context['portfolio'].get('holdings', [])}
        actions = result.get('holding_actions', [])
        if {a.get('ticker') for a in actions} != held or len(actions) != len(held):
            raise ValueError('Every held ticker requires one explicit management decision')
        quantities={h['ticker']:h['quantity'] for h in self.context['portfolio'].get('holdings',[])}
        for action in actions:
            if action.get('action') not in ('hold','add','reduce','exit') or action.get('quantity_held') != quantities[action['ticker']]:
                raise ValueError('Held action must match actual recorded quantity')
        if phase in ('first','chair'):
            validate_proposals(result, self.context)
            if 'portfolio_effect' not in result or not isinstance(result.get('no_auction_orders'), bool):
                raise ValueError('Combined cash/risk effect and auction decision required')
        else:
            chair = read_json(self.folder / 'results' / (self.state.get('active_chair','strategist_guard_chair')+'.json'))
            ids = {p['proposal_id'] for p in chair.get('proposals', [])}
            approved = result.get('approved_proposal_ids', [])
            if not isinstance(approved,list) or not set(approved).issubset(ids) or len(set(approved)) != len(approved):
                raise ValueError('Approval must reference exact frozen chair IDs')
            if 'rejected_proposals' not in result:
                raise ValueError('Explicit rejection list required')

    def job(self, role, phase, packet, suffix=''):
        jid = role + '_' + phase + suffix
        saved = read_json(self.folder / 'results' / (jid+'.json'))
        if saved is not None:
            self.validate(jid,phase,saved)
            return saved
        packet = dict(packet,job_id=jid)
        write_json(self.folder / 'packets' / (jid+'.json'),packet,immutable=True)
        model, effort = self.config['models'][role]
        definition = tomllib.loads((self.run.parents[1] / 'config/agents' / ('qantity_'+role+'.toml')).read_text(encoding='utf-8'))
        if (definition['model'],definition['model_reasoning_effort']) != (model,effort):
            raise ValueError('Custom role does not match exact approved model/effort')
        prompt = CONTRACT+'\nROLE:\n'+definition['developer_instructions']+'\nPACKET:\n'+json.dumps(packet,ensure_ascii=False,separators=(',',':'))
        errors=[]
        for attempt in range(2):
            folder=self.folder/'launches'/jid/str(attempt)
            try:
                if (folder/'response.txt').exists():
                    receipt=read_json(folder/'launch_receipt.json',{})
                    if receipt.get('returncode') != 0 or receipt.get('tool_event_count') != 0:
                        raise ValueError('Saved launch did not pass; no unrestricted retry')
                    raw=(folder/'response.txt').read_text(encoding='utf-8')
                else:
                    raw,receipt=execute(prompt,folder,model,effort,timeout=420)
                result=normalize_execution_result(json.loads(raw.removeprefix('```json').removesuffix('```').strip()))
                self.validate(jid,phase,result)
                break
            except (ValueError,TypeError,KeyError) as exc:
                errors.append(str(exc))
                receipt=read_json(folder/'launch_receipt.json',{})
                if receipt.get('returncode') != 0 or receipt.get('tool_event_count') != 0 or not (folder/'response.txt').exists():
                    break
                prompt+='\nOne correction of unaccepted contract only: '+str(exc)
        else: result=None
        if errors and ('result' not in locals() or result is None or not self._valid(jid,phase,result)):
            result=dict(job_id=jid,status='blocked',fixture=False,tool_calls=[],searches=[],gaps=errors)
        write_json(self.folder/'inbox'/(jid+'.json'),result,immutable=True)
        write_json(self.folder/'results'/(jid+'.json'),result,immutable=True)
        return result

    def _valid(self,jid,phase,result):
        try: self.validate(jid,phase,result); return True
        except (ValueError,KeyError,TypeError): return False

    def run_meetup(self):
        if (now()-parse_time(self.state['started_at'])).total_seconds()>self.state['max_elapsed_minutes']*60:
            return self.assemble()
        print(json.dumps({'at':stamp(),'execution_wave':'independent_guard_plans'}),flush=True)
        with ThreadPoolExecutor(max_workers=self.state['cap']) as pool:
            first=dict(zip(GUARDS,pool.map(lambda role:self.job(role,'first',self.packet(role,'first',
                  own_public_review=self.public.results('council').get(role+'_council',{}))),GUARDS)))
        if (now()-parse_time(self.state['started_at'])).total_seconds()>self.state['max_elapsed_minutes']*60:
            return self.assemble()
        print(json.dumps({'at':stamp(),'execution_wave':'strategist_chair'}),flush=True)
        chair=self.job('strategist_guard','chair',self.packet('strategist_guard','chair',independent_plans=first,
                      outsider_public=self.public.outsider_reviews(),factual_checks=self.public.results('verify')))
        if chair['status']=='blocked': return self.assemble()
        if (now()-parse_time(self.state['started_at'])).total_seconds()>self.state['max_elapsed_minutes']*60:
            return self.assemble()
        print(json.dumps({'at':stamp(),'execution_wave':'independent_approvals'}),flush=True)
        with ThreadPoolExecutor(max_workers=min(2,self.state['cap'])) as pool:
            list(pool.map(lambda role:self.job(role,'approval',self.packet(role,'approval',chair=chair,independent_plans=first)),
                          ('broker_guard','price_guard')))
        return self.assemble()

    def assemble(self):
        chair=read_json(self.folder/'results'/(self.state.get('active_chair','strategist_guard_chair')+'.json'),{})
        approval_suffix=self.state.get('active_approval_suffix','')
        approvals={role:read_json(self.folder/'results'/(role+'_approval'+approval_suffix+'.json'),{}) for role in ('broker_guard','price_guard')}
        ids=[p['proposal_id'] for p in chair.get('proposals',[])]
        common=[pid for pid in ids if all(pid in a.get('approved_proposal_ids',[]) for a in approvals.values())]
        for a in approvals.values():
            if [pid for pid in a.get('approved_proposal_ids',[]) if pid in common] != common:
                common=[]
        proposals=[dict(p,agreed=True) for p in chair.get('proposals',[]) if p['proposal_id'] in common]
        # Unknown scope is kept distinct: these can be numerically sized as
        # conditional plans, but cannot become instructions to place now.
        blocked={t for t,s in self.context['scope'].items() if s.get('status')=='closed'}
        derived=read_json(self.folder.parent/'derived_features_addendum.json',{})
        sizing=size_council(proposals,self.context['portfolio'],self.context['rules'],blocked,derived.get('features',self.context['features']))
        conditional=sizing.get('orders',[])
        for p in conditional:
            p['scope_status']=self.context['scope'].get(p['ticker'],{}).get('status','unknown')
            if p['scope_status'] != 'open':
                p['live_conditions'].append('Verify this exact cash instrument is open and eligible with the broker before placement; unknown scope is not open.')
        final={'published_at':stamp(),'as_of':self.context['as_of'],'advisory_only':True,
               'no_auction_orders':chair.get('no_auction_orders',True),'conditional_orders':conditional,
               'chair_proposals':chair.get('proposals',[]),'unanimously_approved_ids':common,
               'holding_actions':chair.get('holding_actions',[]),'sizing':sizing,
               'disagreements':chair.get('disagreements',[])+[d for a in approvals.values() for d in a.get('disagreements',[])],
               'approval_results':{r:a.get('approved_proposal_ids',[]) for r,a in approvals.items()},
               'private_snapshot_sha256':digest(minimal_portfolio(self.context['portfolio']))}
        write_json(self.folder/'execution_plan.json',final)
        hypothesis=self.folder/'hypothesis_log.json'
        old=read_json(hypothesis,{})
        if old and old.get('orders') != conditional:
            hypothesis=self.folder/'hypothesis_versions'/(digest(conditional)+'.json')
        if not hypothesis.exists():
            write_json(hypothesis,{'recorded_at':stamp(),'as_of':self.context['as_of'],
                   'late_vs_morning_cutoff':now()>parse_time(self.run.name+'T08:00:00+05:00'),
                   'recorded_after_auction_start':now()>=parse_time(self.run.name+'T11:20:00+05:00'),
                   'recorded_after_continuous_open':now()>=parse_time(self.run.name+'T11:30:00+05:00'),
                   'orders':conditional,'paper_only':True,'confirmed_real_fills':[]},immutable=True)
        first_status={r:read_json(self.folder/'results'/(self.state.get('active_first_pass',{}).get(r,r+'_first')+'.json'),{}).get('status') for r in GUARDS}
        final['independent_first_pass_status']=first_status
        write_json(self.folder/'execution_plan.json',final)
        self.state.update(status='complete' if chair.get('status') in ('complete','partial') and all(a.get('status') in ('complete','partial') for a in approvals.values()) and all(s in ('complete','partial') for s in first_status.values()) else 'partial',completed_at=stamp())
        self.save()
        self.write_report(final, chair, approvals)
        print(str(self.folder/'execution_plan.json'),flush=True)
        return self.folder/'execution_plan.json'

    def write_report(self, final, chair, approvals):
        def cell(value):
            return str(value if value is not None else '').replace('|','/').replace('\n',' ')
        lines=['# QAntity concrete execution plan', '',
               f"Requested reference: {self.context.get('requested_reference',self.context['as_of'])}; evidence packet as_of {self.context['as_of']}; published {final['published_at']}. Actual last-trade and retrieval times remain separate. This is an after-open follow-up, not a backdated opening plan.", '',
               '**No immediate orders.** Every proposed trade below is conditional on its actual price, spread/depth, turnover and broker cash-eligibility checks.' if final['conditional_orders'] else '**No new orders approved.** Keep the stated cash allocation and manage existing holdings as below.', '',
               '| Side | Exact KASE ticker | Quantity | Order type | Limit price + currency | When to place / cancel | Reason |',
               '|---|---|---:|---|---|---|---|']
        for p in final['conditional_orders']:
            values=[p['side'],p['ticker'],p['quantity'],'LIMIT',f"{p['limit_price']} {p['currency']}",p['when'],p['reason']]
            lines.append('| '+' | '.join(cell(v) for v in values)+' |')
        lines+=['', '## Held-position decisions', '', '| Ticker | Held | Action | Quantity to trade | Reason / invalidation / review |', '|---|---:|---|---:|---|']
        actions=final['holding_actions']
        if not actions:
            actions=read_json(self.folder/'results/broker_guard_first.json',{}).get('holding_actions',[])
            lines+=['The chair did not provide accepted management decisions; the following are the saved independent fundamentals view, not council consensus.', '']
        for a in actions:
            lines.append('| '+' | '.join(cell(v) for v in [a.get('ticker'),a.get('quantity_held'),a.get('action'),a.get('quantity_to_trade'),
                         str(a.get('reason',''))+' / '+str(a.get('invalidation',''))+' / '+str(a.get('review_at',''))])+' |')
        reserve=final['sizing'].get('reservations',{})
        lines+=['', '## Combined cash allocation', '', '| Currency | Starting available | Reserved for proposed entries | Remaining after entries | Minimum planning reserve |', '|---|---:|---:|---:|---:|']
        for c,amount in self.context['portfolio'].get('cash',{}).items():
            lines.append(f"| {c} | {amount:.2f} | {reserve.get('new_order_cash',{}).get(c,0):.2f} | {reserve.get('remaining_cash',{}).get(c,amount):.2f} | {reserve.get('minimum_cash_reserve',{}).get(c,0):.2f} |")
        lines+=['', 'Amounts use the saved user-confirmed manual snapshot, not an account-live balance. Recheck any intervening fills/commitments. Sale proceeds and proposed FX do not fund these buys. Zero minimum fee, one-share lots and10bps/side slippage are planning assumptions; check broker preview for additional charges.', '',
                '## Supplemental entry decisions', '', '| Reviewer | Ticker | Decision | Quantity | Reason | Entry conditions |', '|---|---|---|---:|---|---|']
        for role in GUARDS:
            r=chair if role == 'strategist_guard' else approvals.get(role,{})
            if not r.get('supplemental_decisions'):
                r=read_json(self.folder/'results'/(self.state.get('active_first_pass',{}).get(role,role+'_first')+'.json'),{})
            for p in r.get('supplemental_decisions',[]):
                lines.append('| '+' | '.join(cell(v) for v in [role,p.get('ticker'),p.get('decision'),p.get('quantity'),p.get('reason'),p.get('entry_conditions')])+' |')
        lines+=['', 'The table uses the latest accepted chair/approval decisions when supplied. Earlier independent opinions and any superseded source interpretations remain linked below.']
        lines+=['', '## Actual price references', '', '| Ticker | Last trade | Currency | Source trade time | Retrieved |', '|---|---:|---|---|---|']
        selected=set(self.context['portfolio'].get('holdings',[])[i]['ticker'] for i in range(len(self.context['portfolio'].get('holdings',[])))) | {'ANT_KZ','OXY_KZ','KZTO','KMGZ','KSPI'}
        for t,q in self.context.get('current_price_summaries',{}).items():
            if t in selected:
                lines.append('| '+' | '.join(cell(v) for v in [t,q.get('price',q.get('last_deal_price')),q.get('currency_type'),q.get('source_time'),q.get('retrieved_at')])+' |')
        lines+=['', 'Last trades are not executable bid/ask. Crossed/non-simultaneous summary quotes cannot establish a usable spread. Unfinished daily bars cannot certify an entry sequence or fill.', '',
                '## Saved reviews and disagreements', '']
        for path in sorted((self.folder/'results').glob('*.json')):
            r=read_json(path)
            lines.append(f"- [{path.stem}](results/{path.name}): {r.get('status','unknown')}")
            if r.get('status')=='blocked':lines.extend('- Gap: '+cell(g) for g in r.get('gaps',[]))
        lines.extend('- '+cell(d) for d in final['disagreements'])
        if (self.folder.parent/'source_timing_correction_v2.json').exists():
            lines+=['', '[Explicit OXY source-timing correction](../source_timing_correction_v2.json): the November9 issuer release was eligible and was actually retrieved14:22:29, before the packet as_of. The earlier14:23:50 processing stamp was not its publication time. Original reviews remain saved.']
        lines+=['', '[Machine-readable plan](execution_plan.json); [original timestamped hypothesis log](hypothesis_log.json). No orders, funds, account or manual portfolio changes occurred. Paper and actual fills remain separate.', '']
        (self.folder/'execution_plan.md').write_text('\n'.join(lines),encoding='utf-8')
