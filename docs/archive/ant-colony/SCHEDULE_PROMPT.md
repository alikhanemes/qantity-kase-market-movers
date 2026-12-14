# QAntity standalone morning task — ready to paste

**Superseded launch instructions:** the active prompt is
[SCHEDULE_PROMPT_V2.md](SCHEDULE_PROMPT_V2.md). Preserve the existing daily 08:00
automation; do not create another schedule. The text below records the legacy
setup and is not the current dispatch procedure.

Activation is intentionally **not performed** by this setup. At activation,
create a **standalone local scheduled task**, fresh chat per run, in project
**QAntity**, project ID `efb70543-c2c9-418c-a284-ab08b1bf33c3`, local path
`C:\Users\Lenovo\Desktop\PROJECTS\KASE Ant Colony`. Use the current local
project, not a new worktree. Set **08:00 Astana time (UTC+5)**, Monday–Friday,
signed-in Codex, **Standard** speed. Confirm the scheduler's displayed timezone
and next occurrence at activation. Select GPT-6.2 Sol, medium for the parent.
The requested worker and reviewer settings are in project custom agents.

The desktop schedule does not encode KASE exchange dates. The weekday trigger
below relies on the official-calendar preflight. A holiday can therefore create
a new chat and a skipped entry in Scheduled. If an exceptional Saturday equity
session is announced, run it manually or explicitly update the schedule.
Standalone project scope supplies the fresh QAntity project chat; do not create
a second chat inside the running task. The machine/app and project must be
available locally. Do not activate a heartbeat attached to this setup chat.

Paste the following as the task instructions:

---

Run QAntity's morning advisory workflow in this fresh chat under the QAntity
project, using the existing local checkout. Do not place orders or edit my
watchlist, research archive or manually maintained portfolio files. Use
signed-in Codex at Standard speed. Read AGENTS.md, README.md,
docs/AGENT_CONTRACTS.md, docs/LIVE_SOURCES.md and config/rules.json.

Resolve today's date in Astana UTC+5, not the host timezone. Set the information
cutoff to 08:00. Record actual start/completion times; all retrievals and source
facts need their own timestamps. Resume the existing runs/YYYY-MM-DD directory
and completed immutable results. Never restart completed jobs or reset budgets.
Do not mix the synthetic 2026-11-26 setup dry run with a live run.

First run `python -m qantity calendar-fetch --date YYYY-MM-DD --network --scheduled`.
Inspect its official equity calendar before launching any agents. On closed or
unknown dates publish the skip in chat and stop without creating a run folder.
On an open day, use current official KASE equity calendar and exchange notices
to verify the exact local/Global scope, currencies, cash versus repo modes,
instrument suspensions, resumptions, and trading/clearing times. Preserve URLs,
publication times and actual check time in
`runs/YYYY-MM-DD/inputs/notice_review.json`, using
`config/calendar_notices.example.json` only as a schema. Its `as_of` must equal
today at 08:00+05:00. Include only information published by cutoff. Unknown
instrument scope is a gap/closure, never silently treated as open.

Run `python -m qantity prepare --date YYYY-MM-DD --network --notice-review
runs/YYYY-MM-DD/inputs/notice_review.json --cap N`, where N is the minimum of
six and the actual available child-agent concurrency. This environment's setup
cap was three workers (four total slots including the parent). Use the exact
supported cap now; do not assume that a configuration can raise a service limit.
Python reads the 24-stock watchlist and profiles, local KASE prices/trades,
the latest saved portfolio, editable rules and authorized research registry.
It evaluates prior recorded setups when sufficient new data is available.
Incomplete/stale portfolio data never prevents a public watchlist brief.

Use `python -m qantity advance --date YYYY-MM-DD` to obtain each ready wave.
Load each reusable `.codex/agents/qantity_ROLE.toml` custom agent. Match its
exact model/effort: 24 workers GPT-6 Luna low; three checkers GPT-6.2 Sol medium;
three guards GPT-6.2 Sol high; outsider GPT-6.2 Sol medium. Use fresh agent
context and the packet plus compact output contract only. Verify shell/apps/
plugins/memories are disabled, particularly for the outsider. If these controls
or an exact model are unsupported, save the limitation, assemble a partial
no-order brief and stop affected jobs. Do not substitute an unrestricted agent
or another model. Do not use a model API key.

For each agent result, save its JSON to `runs/YYYY-MM-DD/inbox/JOB.json`, then
`python -m qantity ingest --date YYYY-MM-DD --job JOB --file
runs/YYYY-MM-DD/inbox/JOB.json`. Inspect validation errors and correct only the
unaccepted response within the correction budget; never overwrite a saved
worker/first-pass card. Each ticker needs a status, including no change, closed
or data missing. Keep the per-job and total model-search allowances. Prefer
targeted original-source lookups; save verified partial results when time,
quota or data runs out.

The queue produces exactly three checker groups of eight names. Guards get the
same read-only portfolio snapshot and independent idea evidence: approved
broker research, attributable manager/institutional sources, or chart-only
KASE history. Price guard web access must stay within KASE price/trade history.
Outsider gets only public data and watchlist identity; do not include holdings,
purchase prices, cash, orders, ranks, guards or this chat history in its inputs
or tools. Save all initial reviews and the outsider result before sharing them.

Follow the generated material-flag verification jobs, one verification pass and
one separate challenge pass by default. Consult original sources and record
confirmed/corrected/unresolved with time. Out-of-remit facts go to the factual
checker. Only affected guards reassess. Preserve initial views and surviving
disagreements. The council then compares plans with the outsider challenge and
each guard submits its final ordered proposals. An order needs agreed execution
terms and allocation priority; the Python assembler has no vote. Size the list
together, reserving existing commitments and currency-specific fees/cash/shares.
FX takes one business day for planning; proposed conversions or sale proceeds
do not fund today's opening buys.

Run `python -m qantity assemble --date YYYY-MM-DD` when reviews finish or the
time/data/quota budget stops progress. Read the resulting brief and lead this
chat with today's market context and at most three conditional opening setups.
Show the table: Side | Exact KASE ticker | Quantity | Order type | Limit price +
currency | When to place / cancel | Reason. If none clears the requirements,
write “No opening orders” and one sentence explaining why. Explain live spread,
trigger, displayed quantity/turnover, execution-cost and cancellation checks.
Premarket prices are reference levels. Present the plan for my review; I alone
decide which orders to place and manually update actual holdings and cash.

Show each guard and outsider position, material corrections and unresolved
disagreements. Link their saved original evidence/reviews. Make each setup
testable with numeric rule, lookback, trigger, invalidation, holding period and
cost assumptions. Ensure the timestamped hypothesis log exists before the open;
if late, label it honestly. Evaluate earlier setups without rewriting originals,
against doing nothing and a simple price-only baseline. Track triggers, paper
versus confirmed real fills, exits and net modeled costs; ambiguous intraday
sequences in daily bars are indeterminate. Keep optional contest context last.
Publish the result in this QAntity run chat and save it in runs/YYYY-MM-DD/.

---

Configuration references: [scheduled tasks](https://learn.chatgpt.com/docs/automations?surface=app),
[project custom agents](https://learn.chatgpt.com/docs/agent-configuration/subagents),
[speed selection](https://learn.chatgpt.com/docs/agent-configuration/speed).
