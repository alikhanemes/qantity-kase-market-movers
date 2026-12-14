from __future__ import annotations
import json
from pathlib import Path
from .common import read_json, write_json, stamp, now, parse_time
from .workflow import Workflow
from .portfolio import size_council
from .learning import append_hypotheses

def cell(value):
    if isinstance(value, (dict,list)):
        value = json.dumps(value, ensure_ascii=False)
    return str(value if value is not None else "unavailable").replace("|", " / ").replace("\n", " ")

def assemble(run_dir):
    flow = Workflow(run_dir)
    proposals, blocked, disagreements = flow.council_result()
    features = {}
    currencies = {w["ticker"]:w["currency"] for w in flow.watch}
    for t,f in flow.features.items():
        features[t] = dict(f, turnover_currency="KZT", currency=currencies[t], venue="KASE")
    sizing = size_council(proposals, flow.portfolio, flow.rules, blocked, features)
    orders = sizing.get("orders", [])
    complete = flow.complete("council")
    # Missing reviews/time budgets can never create recommendations.
    if not complete or flow.state["fixture"]:
        orders = []
    for order in orders:
        if order["side"] == "SELL":
            order["reference_price"] = features[order["ticker"]].get("last_price")
            order["purchase_lots"] = [lot for lot in flow.portfolio.get("holdings",[]) if lot.get("ticker") == order["ticker"] and lot.get("currency") == order["currency"]]
    finished = stamp()
    write_json(Path(run_dir)/"council.json", {"orders":orders,"disagreements":disagreements,"blocked_tickers":sorted(blocked),"sizing":sizing,"completed_at":finished})
    append_hypotheses(Path(run_dir), orders, parse_time(flow.state["cutoff"]), now())
    context = "Synthetic calendar preflight passed; this is not today's live market assessment" if flow.state["fixture"] else flow.state["calendar"]["reason"]
    lines = ["# QAntity — " + flow.state["day"], "", "**FIXTURE DRY RUN — synthetic data, no live recommendations.**" if flow.state["fixture"] else "Advisory opening plan for your review; all fills remain paper unless supplied by you.", "", "Market context: " + context + ".", ""]
    if orders:
        lines += ["| Side | Exact KASE ticker | Quantity | Order type | Limit price + currency | When to place / cancel | Reason |", "|---|---|---:|---|---|---|---|"]
        for o in orders:
            lines.append("| " + " | ".join(cell(x) for x in (o["side"],o["ticker"],o["quantity"],"Limit",str(o["limit_price"])+" "+o["currency"],o.get("when",o.get("live_conditions")),o.get("reason"))) + " |")
    else:
        reason = "Synthetic dry run; live data, authorized research and a complete current portfolio have not been established." if flow.state["fixture"] else "No fully reviewed candidate clears the portfolio, evidence, cost and liquidity checks."
        lines += ["**No opening orders** — " + reason]
    lines += ["", f"Data cutoff: {flow.state['cutoff']}. Actual start: {flow.state['started_at']}. Completion: {finished}.", "Premarket prices are reference levels. Confirm current trading status, bid/ask timestamp, spread, displayed quantity, turnover, broker lot size and fees after the open.", "", "## Setups and testability"]
    if not orders:
        lines += ["No trade. Continue observation; do not convert an incomplete hypothesis into an order."]
    for o in orders[:3]:
        lines += ["", f"### {o['ticker']} — {o['venue']}", f"Thesis: {cell(o.get('reason'))}. Sources: {cell(o.get('source_refs'))}.", f"Trigger: {cell(o.get('trigger'))}. Invalidation: {cell(o.get('invalidation'))}. Holding period: {cell(o.get('holding_period'))}.", f"Live checks: {cell(o.get('live_conditions'))}. Costs: {cell(o.get('estimated_fee'))}; slippage assumption: {cell(o.get('estimated_slippage_bps'))} bps.", "Test the pre-recorded trigger and exit against subsequent KASE observations; compare net paper P&L with no trade and the price-only baseline. Daily-bar order ambiguity remains indeterminate."]
    lines += ["", "## Independent positions"]
    for role in ("broker_guard","strategist_guard","price_guard"):
        r = flow.results("first_pass").get(role+"_first")
        lines += ["", "### " + role, f"[Original review](results/{role}_first.json)"]
        if r:
            lines += ["; ".join(cell(g) for g in r.get("gaps",[]))]
            for p in r.get("positions",[]):
                lines += [f"- {cell(p.get('ticker'))}: {cell(p.get('position'))} — {cell(p.get('reason'))}"]
        else:
            lines += ["Not completed; no inferred vote."]
        revised = flow.results("reassess").get(role+"_reassess")
        if revised:
            lines += ["", f"**After correction** — [saved reassessment](results/{role}_reassess.json)"]
            lines += [f"- {cell(p.get('ticker'))}: {cell(p.get('position'))} — {cell(p.get('reason'))}" for p in revised.get("positions",[])]
        final = flow.results("council").get(role+"_council")
        if final:
            lines += [f"[Final council position](results/{role}_council.json): " + ("No opening proposals." if not final["proposals"] else cell(final["proposals"]))]
    outsider = flow.results("outsider").get("outsider_first")
    lines += ["", "### Outsider", "[Independent public-only review](results/outsider_first.json)", cell(outsider) if outsider else "Pending; no inferred view.", "", "## Material corrections and disagreements"]
    for r in flow.results("verify").values():
        lines.append(f"- {r['flag_id']}: {r['resolution']} — {r.get('correction','')} ({r['source_url']}; source time {r['source_time']}; checked {r['checked_at']}).")
    for r in flow.results("challenge").values():
        lines.append(f"- Second reviewer {r['flag_id']}: {r['verdict']} ({r['source_url']}).")
    lines += ["- " + cell(d) for d in disagreements]
    flags = read_json(Path(run_dir)/"corrections/flags.json", [])
    resolved = {r["flag_id"] for r in flow.results("verify").values() if r["resolution"] != "unresolved"}
    lines += ["- Unresolved: " + f["id"] + " — " + f["claim"] for f in flags if f["id"] not in resolved]
    lines += ["", "## Coverage and portfolio", "Portfolio status: " + cell(flow.portfolio.get("status")) + ". " + cell(flow.portfolio.get("gaps", [])), "Cash and pending commitments are reserved separately by currency. A proposed FX conversion funds a later order only after cash is available; one business day is the planning assumption.", "", "| Ticker | Status | Reference date | Price / currency | 5-session return % | Data gaps |", "|---|---|---|---|---:|---|"]
    workers = flow.results("worker")
    for w in flow.watch:
        t = w["ticker"]; f = flow.features[t]
        s = flow.state["calendar"]["instrument_status"].get(t,{}).get("status")
        job_id = "worker_" + t
        worker = workers.get(job_id, {})
        job = flow.state["jobs"].get(job_id, {})
        status = worker.get("status", job.get("status", "pending"))
        gaps = f.get("gaps", [])
        if status == "blocked":
            gaps = gaps + read_json(Path(run_dir)/"results"/(job_id+".json"), {}).get("gaps", [])
        lines.append("| " + " | ".join(cell(x) for x in (t,str(s)+" / "+status,f.get("last_date"),str(f.get("last_price"))+" "+w["currency"],f.get("return_5_pct"),gaps)) + " |")
    lines += ["", "## Learning log", "[Timestamped hypotheses](hypotheses.jsonl) are immutable. Evaluations are appended separately; paper outcomes and supplied real fills are distinct. A run completed after the open is a late record, never an ex-ante test.", "[Prior setup evaluations](learning_summary.json): " + cell(read_json(Path(run_dir)/"learning_summary.json",[])), "", "## Optional contest context", "Contest disabled; it does not determine eligibility, ranking or trade sizing." if not flow.rules.get("contest_enabled") else "Contest context enabled for manual review only; verify its current official rules separately.", ""]
    template = (Path(__file__).resolve().parents[1]/"templates/daily_brief.md").read_text(encoding="utf-8")
    text = template.replace("{{brief}}", "\n".join(lines))
    (Path(run_dir)/"brief.md").write_text(text, encoding="utf-8")
    # Only completed, unflagged cards earn last-verified status. Corrections are separate records.
    if complete and not flow.state["fixture"]:
        flagged = {f["ticker"] for f in flags}
        for jid,card in flow.results("worker").items():
            if card["ticker"] not in flagged and card["ticker"] not in blocked:
                write_json(Path(run_dir)/"verified_cards"/(card["ticker"]+".json"),card,immutable=True)
    # Mark completion only after the brief, hypotheses and evidence artifacts exist.
    flow.state["completion_time"] = stamp()
    flow.state["status"] = "complete" if complete else "partial"
    flow.save()
    return Path(run_dir)/"brief.md"
