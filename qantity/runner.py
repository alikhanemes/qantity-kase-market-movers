from __future__ import annotations
import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from .common import read_json, run_lock, write_json, stamp, now, parse_time, cutoff_for, digest
from .calendar import preflight, scheduled_calendar
from .data import load_watchlist, collect_market, compute_features
from .research import import_sources
from .portfolio import read_portfolio
from .workflow import Workflow, fixture_result

def fixture_market(watch, calendar):
    data = {}
    for n,w in enumerate(watch):
        bars = []
        for i,d in enumerate(calendar["sessions_by_ticker"][w["ticker"]]):
            p = (100 if w["currency"] == "KZT" else 20) + i * .1
            bars.append({"date":d,"close":p,"high":p+1,"low":p-1,"open":p-.2,"turnover_kzt":1000000+i*1000,"volume_shares":1000+i,"trade_count":100,"state":"traded","source_url":"fixture://KASE/"+w["ticker"],"retrieved_at":stamp(),"price_convention":"unadjusted local KASE fixture last transaction"})
        if n == 22:
            bars[-1].update(state="verified_no_trade",close=None,volume_shares=0,turnover_kzt=0,trade_count=0)
        if n == 23:
            bars=[]
        data[w["ticker"]] = {"bars":bars,"quote":None,"gaps":["Synthetic fixture, not live market data"]}
    return data

def prepare(root, run, day, fixture=False, network=False, notice_file=None, cap=None):
    cutoff = cutoff_for(day)
    exchange = preflight(run, day, cutoff, [], network=network, fixture=fixture, history_only=True)
    if exchange["status"] != "open":
        return {"day": str(day), "status": exchange["status"], "calendar": exchange, "jobs": {}}
    state = read_json(run/"state.json")
    if state:
        if state["fixture"] != fixture:
            raise ValueError("Existing dated run has a different fixture/live mode; never mix evidence")
        if state["status"] != "unknown" or not (network or notice_file):
            return state
        # Retain the skipped attempt as evidence while allowing a verified retry.
        write_json(run/"preflight_attempts"/(stamp().replace(":", "-")+".json"),state,immutable=True)
    scheduled_start = read_json(run / "inputs/scheduled_start.json", {})
    started = state["started_at"] if state else scheduled_start.get("started_at") or stamp()
    rules = read_json(root/"config/rules.json")
    inherited = []
    for rule_path in rules.get("research_rules_files", []):
        p = (root/rule_path).resolve()
        if not p.is_relative_to(root):
            raise ValueError("Research rule files must stay within this project")
        inherited.append({"path":rule_path,"text":p.read_text(encoding="utf-8-sig") if p.exists() else "MISSING", "sha256":digest(p.read_bytes()) if p.exists() else None})
    if cap is not None:
        rules["supported_worker_cap"] = max(1,min(6,cap))
    watch = read_json(run/"inputs/watchlist.json") or load_watchlist(root, day)
    receipt = read_json(notice_file) if notice_file else read_json(run/"inputs/notice_review.json")
    calendar = preflight(run, day, cutoff, watch, receipt, fixture=fixture)
    state = {"version":1,"day":str(day),"cutoff":cutoff.isoformat(),"started_at":started,"completion_time":None,"fixture":fixture,"status":calendar["status"],"calendar":calendar,"jobs":{},"search_reserved":0,"mode":"signed-in Codex, Standard; Python deterministic"}
    write_json(run/"preflight.json",calendar)
    if calendar["status"] != "open":
        state["completion_time"] = stamp()
        write_json(run/"state.json",state)
        (run/"brief.md").write_text(f"# QAntity — {day}\n\n**No opening orders** — {calendar['reason']}.\n\nNo agents launched. Data cutoff {cutoff.isoformat()}; actual start {started}; completed {state['completion_time']}.\n",encoding="utf-8")
        return state
    # Freeze a read-only snapshot, never modify originals or user portfolio.
    portfolio = read_json(run/"inputs/portfolio.json") or read_portfolio(root,cutoff,rules["portfolio_max_age_hours"])
    market = read_json(run/"inputs/market.json") or (fixture_market(watch,calendar) if fixture else collect_market(root,run,day,cutoff,calendar,network))
    features = {w["ticker"]:dict(compute_features(market[w["ticker"]]["bars"],calendar["sessions_by_ticker"][w["ticker"]]),venue="KASE",currency=w["currency"],turnover_currency="KZT",cutoff=cutoff.isoformat()) for w in watch}
    # Optional user-maintained dated FX evidence; never manufacture an exchange rate.
    fx = read_json(root/"config/turnover_fx.json",{})
    for feature in features.values():
        if feature["currency"] in fx:
            feature["turnover_fx"] = fx[feature["currency"]]
    research = read_json(run/"inputs/research.json") or ({"broker":[],"strategist":[],"public":[],"gaps":["Fixture: broker and strategist research intentionally missing"]} if fixture else import_sources(root,run,cutoff,network))
    for name,value in (("rules",rules),("research_rules",inherited),("watchlist",watch),("portfolio",portfolio),("market",market),("features",features),("research",research)):
        write_json(run/"inputs"/(name+".json"),value,immutable=True)
    paths=[root/"All encompassing run #01/watchlist_24.csv", root/"All encompassing run #01/selection_policy.json",root/"portfolio/current portfolio status.md", root/"config/watchlist.json"]
    paths += [root/"All encompassing run #01"/w["profile"] for w in watch if w.get("profile")]
    write_json(run/"inputs/original_hashes.json",{str(p.relative_to(root)):digest(p.read_bytes()) for p in paths if p.exists()},immutable=True)
    # Compact saved last-verified cards only, never fixture opinions.
    previous = sorted((root/"runs").glob("????-??-??/verified_cards"),reverse=True)
    for w in watch:
        for folder in previous:
            p=folder/(w["ticker"]+".json")
            if folder.parent.name < str(day) and p.exists():
                write_json(run/"inputs/last_verified"/p.name,read_json(p),immutable=True)
                break
    state["status"]="running"
    write_json(run/"state.json",state)
    Workflow(run).initialize_workers()
    if not fixture:
        evaluate_prior(root,run,day,market,portfolio)
    return read_json(run/"state.json")

def evaluate_prior(root,run,day,market,portfolio):
    from .learning import evaluate_hypothesis, append_evaluations
    evaluations=[]
    for path in sorted((root/"runs").glob("????-??-??/hypotheses.jsonl")):
        if path.parent.name >= str(day) or read_json(path.parent/"state.json",{}).get("fixture",True):
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():continue
            hypothesis=json.loads(line)
            t=hypothesis.get("setup",{}).get("ticker")
            bars=market.get(t,{}).get("bars",[])
            result=evaluate_hypothesis(hypothesis,bars,portfolio.get("fills",[]))
            result["original_log"]=str(path.relative_to(root))
            evaluations.append(result)
    append_evaluations(run,evaluations)
    write_json(run/"learning_summary.json",evaluations)
    return evaluations

def main(argv=None):
    parser=argparse.ArgumentParser(description="QAntity local advisory research runner")
    parser.add_argument("command",choices=["morning","calendar-fetch","import-research","prepare","advance","ingest","status","assemble","dry-run","evaluate","council-start","council-next","council-ingest","council-assemble","council-status","council-probe","council-run","council-reconfigure","execution-context","execution-run","execution-assemble"])
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--date",default=now().date().isoformat())
    parser.add_argument("--network",action="store_true")
    parser.add_argument("--scheduled", action="store_true", help="Check the calendar and record the first scheduled workflow command")
    parser.add_argument("--fixture",action="store_true")
    parser.add_argument("--notice-review",type=Path)
    parser.add_argument("--cap",type=int)
    parser.add_argument("--job")
    parser.add_argument("--file",type=Path)
    parser.add_argument("--parent-searches",type=int,default=0)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args(argv)
    root=args.root.resolve(); day=date.fromisoformat(args.date); run=root/"runs"/str(day)
    try:
        if args.scheduled:
            if args.command != "calendar-fetch" or not args.network:
                raise ValueError("--scheduled requires calendar-fetch --network")
            print(json.dumps(scheduled_calendar(run, day), indent=2))
            return
        if args.command == "calendar-fetch" and not args.network:
            raise ValueError("calendar-fetch requires --network")
        if args.command in ("calendar-fetch", "morning", "prepare", "dry-run", "import-research"):
            exchange = preflight(
                run, day, cutoff_for(day), [], network=args.network,
                fixture=args.fixture or args.command == "dry-run", history_only=True,
            )
            if args.command == "calendar-fetch" or exchange["status"] != "open":
                fields = ("day", "cutoff", "status", "reason", "source_url", "retrieved_at")
                print(json.dumps({key: exchange[key] for key in fields if key in exchange}, indent=2))
                return
        elif not run.is_dir():
            raise ValueError(f"No saved run for {day}")
        with run_lock(run):
            if args.command.startswith('execution-'):
                from .execution import ExecutionMeetup, prepare_context
                context_file=args.file or run/'inputs/execution_context.json'
                if args.command == 'execution-context':
                    print(prepare_context(run,context_file)); return
                meetup=ExecutionMeetup(run,args.output or run/'execution_council',context_file)
                print(meetup.run_meetup() if args.command=='execution-run' else meetup.assemble()); return
            if args.command.startswith("council-"):
                if args.command == 'council-probe':
                    from .isolated import probe, load_probe
                    calendar = read_json(run / 'inputs/calendar_raw.json', {})
                    row = next((r for r in calendar.get('rows', []) if r['date0'] == str(day)), {})
                    if row.get('is_work') is not True:
                        raise ValueError('Official calendar closed/unknown; no reviewer probe')
                    saved = load_probe(run)
                    if saved.get('passed'):
                        print(json.dumps(saved, indent=2)); return
                    print(json.dumps(probe(run / 'council_redesign/strict_probe'), indent=2)); return
                from .council import Council
                council = (Council.start(run, args.parent_searches, args.cap or 3)
                           if args.command in ("council-start", 'council-run') else Council(run))
                if args.command == 'council-run':
                    from .council_runner import run as run_council
                    run_council(council); return
                if args.command == 'council-reconfigure':
                    print(json.dumps(council.reconfigure(root / 'config/council.json'), indent=2)); return
                if args.command == "council-ingest":
                    if not args.job or not args.file:
                        raise ValueError("council-ingest requires --job and --file")
                    council.ingest(args.job, read_json(args.file))
                if args.command == "council-assemble":
                    print(council.assemble()); return
                if args.command == "council-status":
                    print(json.dumps(council.state, indent=2)); return
                print(json.dumps({"status":council.state["status"], "ready":council.next()},indent=2)); return
            if args.command == "morning":
                if args.fixture:
                    raise ValueError("morning uses saved or current official KASE data")
                from .morning import build_morning
                print(build_morning(root, run, day, args.network))
                return
            if args.command=="import-research":
                print(json.dumps(import_sources(root,run,cutoff_for(day),args.network),indent=2));return
            if args.command in ("prepare","dry-run"):
                state=prepare(root,run,day,args.fixture or args.command=="dry-run",args.network,args.notice_review,args.cap)
                if state["status"] in ("closed","unknown"):
                    print(json.dumps(state,indent=2));return
            state=read_json(run/"state.json")
            if state and state["status"] in ("closed","unknown"):
                print(str(run/"brief.md") if args.command=="assemble" else json.dumps(state,indent=2))
                return
            flow=Workflow(run)
            if args.command=="dry-run":
                for _ in range(60):
                    jobs=flow.advance()
                    if flow.state["status"]=="ready_to_assemble":break
                    if not jobs:break
                    for job in jobs: flow.ingest(job["job_id"],fixture_result(flow,job["job_id"]))
                from .report import assemble
                print(assemble(run));return
            if args.command=="ingest":
                if not args.job or not args.file:raise ValueError("ingest requires --job and --file")
                flow.ingest(args.job,read_json(args.file))
            if args.command=="assemble":
                from .report import assemble
                print(assemble(run));return
            if args.command=="evaluate":
                if not args.file:raise ValueError("evaluate requires --file with {hypothesis,bars,fills}")
                from .learning import evaluate_hypothesis, append_evaluations
                p=read_json(args.file)
                result=evaluate_hypothesis(p["hypothesis"],p["bars"],p.get("fills",[]))
                append_evaluations(run,[result])
                print(json.dumps(result,indent=2));return
            elapsed=(now()-parse_time(flow.state["started_at"])).total_seconds()/60
            if elapsed>flow.rules["max_elapsed_minutes"] and not flow.state["fixture"]:
                from .report import assemble
                print("Time budget reached; saved partial report: "+str(assemble(run)));return
            jobs=flow.advance()
            print(json.dumps({"status":flow.state["status"],"ready":jobs,"counts":{s:sum(j["status"]==s for j in flow.state["jobs"].values()) for s in ("pending","complete","blocked")},"run":str(run)},indent=2))
    except (ValueError,OSError,KeyError) as exc:
        parser.exit(2,"QAntity: "+str(exc)+"\n")

if __name__=="__main__":main()
