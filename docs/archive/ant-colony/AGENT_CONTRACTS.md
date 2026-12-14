# QAntity agent contracts

The mandatory portfolio-aware execution stage is [COUNCIL_EXECUTION.md](COUNCIL_EXECUTION.md).
Only its three isolated guards receive the minimal dated private snapshot; the
outsider and all public phases remain private-free. qantity/execution.py defines
the exact concrete-plan and frozen-ID approval contracts.

The active workflow is [Council V2](COUNCIL_V2.md). Its public-only packets,
three analyst batches and verified isolated CLI launcher supersede the
legacy portfolio-sharing/desktop dispatch below. Exact role models/efforts,
cutoff, immutable originals and no-order safeguards remain in force. The legacy
contract is retained for saved results and fixture tests.

The signed-in Codex parent runs the jobs; Python does not buy model API credits
or call the model API. Read a ready job's packet and the corresponding custom
agent definition. Supply this contract with it. Use fresh context (`fork_turns="none"`
when supported). Capture JSON in `runs/DATE/inbox/JOB.json` and use `ingest`.
The output envelope is `{job_id, status, fixture, completed_at, searches}`.
`searches` is an array with query, time, original URLs and purpose for each tool
call, not one entry per result. Numeric search limits are cooperative tool-use
budgets; Python also rejects results exceeding their reserved allowance.

A capability failure may return only the envelope with `status: "blocked"`,
an empty `searches` array, and `gaps` describing the unavailable controls.
Python saves this receipt and excludes it from completed reviews and votes.

Required phase fields:

| Phase | Fields in addition to envelope |
|---|---|
| worker | ticker, changes[], facts[{claim,source_url,time}], hypotheses[], contrary_evidence[], gaps[] |
| checker | coverage[exactly the assigned tickers], flags[] |
| first_pass / reassess | positions[{ticker,position,reason}], proposals[], gaps[] |
| outsider | shortlist[], overlooked[], avoid_reasons[{ticker,reason}] |
| verify | flag_id, resolution (confirmed/corrected/unresolved), source_url, source_time, checked_at, correction, affected_reviewers[], material_change boolean |
| challenge | flag_id, verdict (accepted/rejected/unresolved), source_url, source_time |
| council | proposals[], disagreements[] |

Checker flags: `{id:"checker_1-F001",ticker,claim,reason,source_to_consult,
affected_decisions:[],material:true,remit:"market"}`. Other remits: price, broker,
strategist, issuer. Issuer facts route to a separate checker, not an investment
guard with the wrong evidence mandate. Confirmed means the original claim is
correct. A correction that materially changes a hypothesis needs a separate
reviewer; an unavailable source is unresolved, never quietly accepted.

All times include a timezone. Use the source observation/publication time,
separate from `completed_at`/`checked_at`. Source facts after cutoff are excluded.
Each guard's first pass must cover all frozen watchlist names, including abstention and leave
alone, and include proposals before other views are shared. Portfolio details
are permitted only in the guard/council packets.

A proposal contains exact ticker, venue (`KASE`), currency, side (`BUY`/`SELL`),
quantity, order_type (`LIMIT`), limit_price, lot_size, fee_rate (fraction),
minimum_fee, estimated_slippage_bps, max_spread_bps, max_participation (fraction),
reason, source_refs[{source_url or document_id,time}], trigger, invalidation, holding_period, live_conditions[],
when (place/cancel conditions), and guard. Only propose values supported by
evidence; unknown costs/lot rules mean abstain. Include numeric `trigger_price`,
`stop_price`, `target_price`, `entry_rule`, `market_open` (verified official
opening time with offset), `start_date`, `end_date` and `exit_at_end` for a
testable paper setup. Source times must be explicit timezone-bearing timestamps
at or before the cutoff, not retrieval times. A string-only hypothesis is not
backtestable. Use `holding_sessions` and `trigger_direction` (above/below) for
the evaluator; defaults are one session and above. For sales, the assembler
attaches the saved reference price and matching purchase lots; sale-versus-hold
results are not short positions.

All three council responses must agree on material execution terms. Python
then sizes the combined list deterministically in the agreed sequence, at most
three orders, reserving existing commitments first. It may reduce quantity for
cash/shares/liquidity but cannot create or rank a trade thesis. A surviving
material disagreement excludes the order. No orders are sent anywhere.

Custom agents disable shell, apps, plugins, memories and permission tools. This
is required for outsider tool isolation; a prompt-only ban is insufficient.
If the client cannot load these capability restrictions, do not launch the
outsider in a shared project tool environment. Mark that review unavailable
and publish a partial no-order brief. Never bypass the limitation by giving it
the whole project or this chat history. The parent must not paste portfolio
content into outsider messages. Public web is the outsider's only research tool.

The root chat's speed applies to custom agents. Select Standard before running.
If either exact requested model is unavailable, record the blocked jobs and
publish verified partial results; do not substitute a model or switch to an API.
