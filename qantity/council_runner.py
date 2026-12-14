"""Run the saved public-evidence council through isolated signed-in reviewers."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tomllib

from .common import read_json, stamp, write_json
from .council import Council
from .isolated import execute

CONTRACTS = {
 'analyst': 'Return cards with exactly the assigned tickers. Each card: {ticker,assessment (watch/avoid/neutral/data_missing),thesis (short concrete reasoning),facts:[{claim,source_url,source_time OR source_session_date}],hypotheses:[],contrary_evidence:[],gaps:[]}. Up to two short facts per ticker. If a useful testable observation exists, hypotheses may include {lookback_sessions,trigger_price,invalidation_price,horizon_sessions,rule,cost_assumptions}; otherwise []. Do not force a trade. Cite only the exact supplied URLs. Daily prices use their session date, never a made-up time. Clearly distinguish cash from repo notices.',
 'checker': 'Return coverage (exact assigned tickers), flags:[{id:JOB-F001,ticker,claim,reason,material:true/false,source_to_consult,affected_decisions:[],remit:price/issuer/market}]. Check card facts against supplied originals, time/currency, last-trade versus auction-close conventions, liquidity units and numeric claims. A missing source or a cautious watch position alone is not an error. Do not invent flags; [] is valid.',
 'first_pass': 'Return positions:[{ticker,position (watch/avoid/neutral/abstain),reason}] for every frozen watchlist ticker; ordered_watchlist:[up to three exact tickers], observation_setups:[] (optional numeric testable triggers), proposals:[], gaps:[]. This independent first pass has no peer opinions. No broker feed means do not invent an endorsement; fundamentals can still assess issuer evidence. Price guard must use only KASE history. Instrument scope and execution costs are incomplete, so proposals MUST remain empty. Research watchlists are permitted and should reflect your independent judgment, with strongest contrary evidence.',
 'outsider': 'Return shortlist:[up to three exact tickers], overlooked:[exact tickers], avoid_reasons:[{ticker,reason}]. Independently review supplied public market/issuer evidence. Consider every shortlisted candidate\'s strongest counterargument. You have no other reviewers\' views or private data.',
 'verify': 'Return flag_id,resolution (confirmed/corrected/unresolved),correction,source_url,source_time OR source_session_date,affected_reviewers:[subset of broker_guard/strategist_guard/price_guard],material_change:true/false. Verify the exact supplied flag against original evidence. No packet support => unresolved. Confirmed means the original claim was correct. Corrected means explain the factual correction.',
 'challenge': 'Return flag_id,verdict (accepted/rejected/unresolved),reason,source_url,source_time OR source_session_date. Perform a fresh factual challenge of the correction from the supplied original evidence. Do not treat the previous reviewer as an authority.',
 'reassess': 'Return positions (every frozen watchlist ticker),ordered_watchlist (max3),proposals:[],gaps:[],observation_setups:[] optional. Reassess only materially affected hypotheses; preserve unaffected opinions. Do not change original saved first pass.',
 'council': 'Return ordered_watchlist:[up to three exact tickers],proposals:[],disagreements:[short concrete unresolved differences or reasons]. Compare the saved independent views, outsider and factual checks. Keep your own final ordered public watchlist and explain material dissent. All execution scope/cost/current-portfolio checks remain incomplete, so proposals MUST be empty; do not turn an observation into an order.'
}
CONTRACTS['outsider_completion'] = CONTRACTS['outsider']


def normalize_response(result):
    """Adapt a rich ordered list without changing its order or opinions.

    The untouched response remains in launch evidence. This is a structural
    adapter, not another model correction or an investment judgment.
    """
    result = __import__('copy').deepcopy(result)
    for key in ('ordered_watchlist', 'shortlist', 'overlooked'):
        items = result.get(key, [])
        if items and all(isinstance(item, dict) and isinstance(item.get('ticker'), str) for item in items):
            result[key] = [item['ticker'] for item in items]
            result[key + '_details'] = [{k: v for k, v in item.items() if k in
                                        ('ticker', 'reason', 'next_evidence', 'invalidation_condition')} for item in items]
    return result


def phase_contract(phase, packet):
    contract = CONTRACTS[phase]
    if phase in ('first_pass', 'reassess', 'council') and packet.get('execution_policy', {}).get('eligible_terms'):
        contract = contract.replace('proposals:[]', 'proposals (conditional candidates, or [])')
        contract = contract.replace('Instrument scope and execution costs are incomplete, so proposals MUST remain empty.', '')
        contract = contract.replace('All execution scope/cost/current-portfolio checks remain incomplete, so proposals MUST be empty; do not turn an observation into an order.', '')
        contract += (' Use only execution_policy.eligible_terms. Each optional proposal requires ticker,venue,side,quantity,order_type:LIMIT,limit_price,'
                     'currency,lot_size,fee_rate,minimum_fee,estimated_slippage_bps,max_spread_bps,max_participation,reason,source_refs,'
                     'trigger,invalidation,holding_period,live_conditions,when,trigger_price,stop_price,target_price,entry_rule,'
                     'lookback_sessions,holding_sessions,start_date,end_date,exit_at_end,trigger_direction. Quantity is a public liquidity-bounded ceiling,'
                     ' never a claim about private affordability or owned shares. Include placement and cancellation conditions. No forced proposal.')
    return contract


def run_job(council, job):
    jid = job['job_id']
    saved = read_json(council.folder / 'inbox' / (jid + '.json'))
    if saved is not None:
        council.validate(jid, saved)
        return saved
    packet = read_json(job['packet'])
    definition = Path(__file__).resolve().parents[1] / 'config/agents' / ('qantity_' + job['role'] + '.toml')
    configured = tomllib.loads(definition.read_text(encoding='utf-8'))
    if (configured['model'], configured['model_reasoning_effort']) != (job['model'], job['effort']):
        result = dict(job_id=jid, status='blocked', fixture=False, tool_calls=[], searches=[],
                      gaps=['Saved job and active custom definition model/effort differ; explicit migration required.'])
        write_json(council.folder / 'inbox' / (jid + '.json'), result, immutable=True)
        return result
    mandate = configured['developer_instructions']
    prompt = ('QAntity isolated supplied-public-evidence review. No tools are available or permitted. Never access accounts or orders. '
              'Return ONLY JSON with envelope {job_id,status:"complete" or "partial",fixture:false,tool_calls:[],searches:[]} plus phase fields. '
              'No completion clock is needed; parent records receipt. Keep reasoning concise, but every ticker must have a useful status. '
              + phase_contract(job['phase'], packet) + '\nROLE:\n' + mandate + '\nPUBLIC PACKET:\n' + json.dumps(packet, ensure_ascii=False, separators=(',', ':')))
    errors = []
    for attempt in range(2):
        folder = council.folder / 'launches' / jid / str(attempt)
        try:
            if (folder / 'response.txt').exists():
                receipt = read_json(folder / 'launch_receipt.json', {})
                if (receipt.get('returncode') != 0 or receipt.get('tool_event_count') != 0
                        or receipt.get('model_requested') != job['model'] or receipt.get('effort_requested') != job['effort']):
                    raise ValueError('Saved launch lacks a matching successful tool-free receipt; no relaunch')
                raw = (folder / 'response.txt').read_text(encoding='utf-8')
            else:
                raw, receipt = execute(prompt, folder, job['model'], job['effort'], timeout=240)
            raw = raw.removeprefix('```json').removesuffix('```').strip()
            result = normalize_response(json.loads(raw))
            council.validate(jid, result)
            write_json(council.folder / 'inbox' / (jid + '.json'), result, immutable=True)
            return result
        except (ValueError, KeyError, TypeError, TimeoutError, __import__('subprocess').TimeoutExpired) as exc:
            errors.append(str(exc))
            # A model/config/isolation launch failure is not permission to retry
            # another model or weaken the launcher. Only invalid JSON/contract
            # from an otherwise successful invocation gets one correction.
            if not (folder / 'response.txt').exists() or not (folder / 'launch_receipt.json').exists():
                break
            if read_json(folder / 'launch_receipt.json').get('returncode') or read_json(folder / 'launch_receipt.json').get('tool_event_count'):
                break
            prompt += '\nCORRECTION: Your unaccepted response failed validation: ' + str(exc) + '. Return corrected JSON only; preserve the original supplied evidence.'
    result = dict(job_id=jid, status='blocked', fixture=False, tool_calls=[], searches=[], gaps=errors or ['Launch unavailable'])
    write_json(council.folder / 'inbox' / (jid + '.json'), result, immutable=True)
    return result


def run(council):
    while True:
        jobs = council.next()
        if not jobs:
            break
        print(json.dumps({'at': stamp(), 'dispatch': [j['job_id'] for j in jobs]}), flush=True)
        # Parent controller owns files; each subprocess sees only its stdin
        # public packet, empty workspace and startup-disabled tool surface.
        with ThreadPoolExecutor(max_workers=council.state['cap']) as pool:
            results = list(pool.map(lambda j: run_job(council, j), jobs))
        for job, result in zip(jobs, results):
            council.ingest(job['job_id'], result)
            print(json.dumps({'at': stamp(), 'ingested': job['job_id'], 'status': result['status']}), flush=True)
    path = council.assemble()
    print(str(path), flush=True)
    return path
