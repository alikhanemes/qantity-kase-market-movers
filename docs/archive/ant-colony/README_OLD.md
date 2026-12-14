# QAntity

**Active council: public research plus mandatory portfolio-aware execution**, documented in [docs/COUNCIL_V2.md](docs/COUNCIL_V2.md) and [docs/COUNCIL_EXECUTION.md](docs/COUNCIL_EXECUTION.md).
After calendar/notices/data preparation, use `council-probe` and `council-run`.
Three analyst batches cover all 25 active names; independent reviewers use a signed-in
ephemeral CLI launcher with tool hosts disabled at startup. Only the three
execution guards receive a shared minimal private snapshot; the outsider never
does. Finish with execution-context and execution-run to obtain cash-constrained
buy/sell/hold strategies. The `advance` path below remains for legacy
evidence and fixture tests, not current scheduled dispatch.

A local, auditable premarket research workflow for KASE stocks and ETFs.
Python handles calendars, data, calculations, immutable job outputs, portfolio
reservations and reporting. Signed-in Codex supplies bounded reviews through
project custom agents. No trading integration or order-placement code exists.

The existing `All encompassing run #01/` archive, watchlist and profiles are
inputs and remain untouched. Its KZT 50,000/USD 300 per-share caps are retained
in editable `config/rules.json`; the contest is disabled by default.

From December 2, 2026, [the active watchlist changes](config/watchlist.json)
add IBIT_KZ, ANT_KZ and ETHA_KZ and retire CCBNp and CRM_KZ. Their archived
profiles are still in the original screen for
[CCBNp](All%20encompassing%20run%20%2301/tickers/CCBNp/profile.md) and
[CRM_KZ](All%20encompassing%20run%20%2301/tickers/CRM_KZ/profile.md).
Each prepared run keeps its dated watchlist snapshot.

## Run and inspect

Python 3.11+ is sufficient for core code/tests (tested on 3.13). PDF research
importing optionally needs `python -m pip install pypdf`; RSS/HTML/local text
and all fixture tests use the standard library. Work in this project folder.

```powershell
python -m unittest discover -s tests -v
python -m qantity dry-run --date 2026-11-26 --cap 3
python -m qantity status --date 2026-11-26
```

The dry run uses all original 24 assignments with clearly labeled synthetic
prices and model responses. It plants a material currency error and takes it
through verification, independent challenge, affected-only reassessment and
council. It creates no live recommendations and consumes no model/API calls.

Use [MORNING_TASK.md](MORNING_TASK.md) for the single 08:00 Astana task. Its
first command saves the all-stock brief before dispatching any reviewers:

```powershell
python -m qantity morning --network
```

The command writes `runs/YYYY-MM-DD/morning_brief.md` and a source and
portfolio snapshot under that run's `monitoring/` directory on KASE trading
days. Closed or unknown exchange dates report a skip in chat with no dated
directory. A working day includes any
available prior-session prices, original KASE disclosures, and saved-portfolio
checks even when cash trading scope or the review tools are unavailable. The
task adds current original-source analysis and, when the review gates clear,
the council's conditional plan.

`SCHEDULE_PROMPT.md` documents the full review path. For manual orchestration:

```powershell
python -m qantity calendar-fetch --date 2026-11-27 --network
# Review original current KASE notices and save a dated notice_review.json.
python -m qantity prepare --date 2026-11-27 --network --notice-review runs/2026-11-27/inputs/notice_review.json --cap 3
python -m qantity advance --date 2026-11-27
# Parent runs each ready custom agent on its packet and saves its returned JSON.
python -m qantity ingest --date 2026-11-27 --job worker_KSPI --file runs/2026-11-27/inbox/worker_KSPI.json
python -m qantity advance --date 2026-11-27
# Repeat ready waves; then publish the combined/partial brief.
python -m qantity assemble --date 2026-11-27
```

`prepare` needs a verified current calendar and cutoff-scoped notice receipt on
open days. It stops before agents on closed/unknown dates. If a first attempt
had unknown calendar coverage, rerun with `--network` and the review receipt;
the initial skip is retained. A completed/partial prepared run resumes saved
outputs. Use `assemble` after data/quota failures to publish the verified work.
Search budgets are reserved once across restarts. Reaching the elapsed budget
produces a partial report instead of launching more jobs. Do not reset state to
evade budgets. A stale `.runner.lock` may be removed manually only after checking
that no runner process is active.

Key dated outputs:

| Path within runs/DATE | Purpose |
|---|---|
| brief.md | Concise opening plan, all ticker statuses, reviews and gaps |
| preflight.json / inputs/notice_review.json | Exchange and instrument closure evidence |
| inputs/ | Frozen watchlist, rules, KASE bars, features, research and private portfolio |
| packets/ / results/ | Compact agent inputs and immutable first passes |
| corrections/flags.json | Exact claim IDs and source-check targets |
| results/verify_*, challenge_*, *_reassess.json | Correction trail without editing originals |
| council.json | Combined reservations, accepted/rejected proposals and disagreements |
| hypotheses.jsonl | Immutable timestamped ideas/no-trade decision |
| evaluations.jsonl / learning_summary.json | Subsequent paper/real outcomes and baselines |
| state.json | Job status, model, effort, budget, actual timestamps and resume state |

Review `docs/AGENT_CONTRACTS.md` for exact response fields and isolation rules.
Project custom TOMLs live in `.codex/agents/`; reviewable copies are also in
`config/agents/`, regenerated by `python tools/build_agent_definitions.py`.
They disable local-file/shell, app/plugin and memory access. The outsider never
receives the private snapshots. Do not share the entire run folder publicly:
it contains your private portfolio snapshot by design.

## Portfolio and execution assumptions

Maintain `portfolio/current portfolio status.md` yourself. Its initial holdings
table is empty (unknown), with KZT 150,000.00 and USD 270.59. Use one purchase lot
per row when dates/prices differ and the actual paid per-share price. The runner
never changes it. Its saved time is checked against the cutoff and freshness.
The optional dated `portfolio/asof.json` (schema in `asof.example.json`) declares
completeness and keeps holdings, fills and open orders distinct. Unknown open
orders block an opening list; they are not silently presumed empty. An empty
holdings table always remains unknown, even with a completeness declaration.

Proposals require documented lots, estimated fees and liquidity. Cash remains
separate by currency; existing open orders reserve cash/shares first. New sell
proceeds and proposed FX do not finance today's buys. A conversion may fund a
later order once the actual converted cash is entered (one business day planning
assumption). KZT turnover cannot size a USD order without a sourced, timestamped
conversion in optional `config/turnover_fx.json` (see its example); absent that,
USD ideas remain observation-only. Premarket bid/ask
is timestamped historical context; current spread/depth is checked by you.

## Learning and source readiness

Initial hypotheses record numeric rules before the open where possible. Late
logs are explicitly retrospective. Subsequent runs evaluate prior saved setups
using new completed KASE data, and append evaluations without editing originals.
To inspect a supplied evaluation case, save `{hypothesis,bars,fills}` JSON and
run `python -m qantity evaluate --date YYYY-MM-DD --file CASE.json`. Confirmed
user-supplied real fills remain distinct from paper price-touch simulations.
No trade has a zero-cost baseline; the simple price-only baseline buys the first
eligible open and exits at the stated horizon with the same modeled costs.
Daily bars cannot resolve which level was hit first: the result is indeterminate.

`docs/LIVE_SOURCES.md` lists endpoints and remaining setup. Broker/manager
registry entries are disabled until authorized feeds/documents and publication
metadata are supplied. Thin/stale research causes explicit guard abstention.
Without full reviews or complete portfolio/cost information, the watchlist
brief still publishes with **No opening orders**.

Import configured research independently with `python -m qantity import-research
--date YYYY-MM-DD --network`. `python tools/check_live_sources.py` saves an
endpoint-health report under `setup_checks/`, separately from premarket runs.
The setup's live smoke checks passed with approved outbound network access;
confirm that access for the unattended local schedule at activation.
