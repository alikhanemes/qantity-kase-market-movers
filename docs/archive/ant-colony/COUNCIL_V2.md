# Public-packet council V2

This public research stage is followed by the mandatory portfolio-aware
[execution meetup](COUNCIL_EXECUTION.md), authorized December1. Only those three
execution guards receive private inputs; all public packets/outsider protections
described below continue to apply to this research stage.

The user authorized this redesign and explicitly approved GPT-6.1 Sol on
December 1, 2026 after the CLI rejected GPT-6.2 Sol. Active exact models/efforts
are in config/council.json: Luna/low analysts, Sol6.1/medium checkers/outsider,
Sol6.1/high guards. The
08:00 UTC+5 cutoff, calendar preflight, immutable results, no-order safeguards,
private portfolio and the original watchlist/archive remain in force.

Desktop children inherit tools despite the custom flags. V2 instead starts a
fresh ephemeral signed-in CLI process for every review, ignoring personal MCP
configuration and disabling the tool/code hosts, shell, integrations, memory,
computer/browser tools, hooks and subagents at startup. Sandbox remains read-only;
managed rules remain enabled. No API key or credential copy is used. A synthetic
canary test must pass first; the December 1 probe passed with the tool host
failing closed. Input is public evidence via stdin. Tool events reject output.

The active launcher also sets the authoritative `agents.enabled=false` control;
legacy multi-agent feature switches alone did not remove the collaboration tools.
Probe V2 distinguishes fixed Code Mode wrapper declarations from executable
underlying tools. It requires a denied synthetic file-read gateway attempt,
native startup confirmation that the code host is disabled, an empty executable
tool catalog, zero actual tool events and an unchanged/unrevealed random canary.
Unknown wrappers, collaboration tools, missing proof or an executable tool fail.
The four recognized wrapper names alone cannot establish a pass. New or unknown
CLI item kinds are rejected rather than omitted from tool detection.

Probe receipts are dated and bound to the active launcher policy fingerprint.
Legacy receipts require a fresh probe. Subsequent attempts are saved separately
under `strict_probe/attempts/`; earlier originals stay immutable. The latest
matching attempt controls the gate, including a failed attempt. The CLI command,
public council and private execution meetup use the same receipt loader.

## Daily execution

Run the official calendar fetch first. Closed/unknown dates report a skip in
chat with no dated run folder. On a
working day review original exchange notices and prepare the normal frozen data
using a dated receipt. Partial instrument scope is permitted for research; every
unverified ticker remains ineligible for an execution proposal. Then use:

```powershell
python -m qantity council-probe --date YYYY-MM-DD
python -m qantity council-run --date YYYY-MM-DD --cap 3 --parent-searches N
python -m qantity council-status --date YYYY-MM-DD
# A preserved result can also be ingested manually:
python -m qantity council-ingest --date YYYY-MM-DD --job JOB --file runs/YYYY-MM-DD/council_v2/inbox/JOB.json
```

N is cumulative parent research-search calls already used. Existing legacy
reservations are carried into V2 without reset. V2 review jobs use zero searches,
because the parent supplies verified original evidence. Additional original
lookups remain parent work and must stay within the remaining total allowance.
Keep the original run elapsed timer; the budget does not restart with V2.

Three Luna/low analyst jobs cover the 25 active names in groups of 8, 8 and 9.
Three Sol/medium checkers audit the matching groups. Historical 24-name runs
retain their saved eight-name assignments.
The Sol/high fundamentals, catalyst/risk and chart guards independently cover
every frozen ticker. The Sol/medium outsider receives public evidence in alphabetical
order, without analyst cards, guard opinions or private information. All first
passes are saved before sharing. Fundamentals may use original issuer releases
when no broker feed is configured, but never call them broker endorsements.
The chart guard receives no news or analyst/institutional opinions.

Material flags get a factual verification job; material corrections get a
separate challenge. Unresolved facts exclude affected execution proposals.
Final Sol/high council responses preserve each guard's ordered watchlist and
disagreements. No majority consensus is invented. Python can size only three
unanimously identical execution sequences, using the private saved portfolio.
Missing portfolio/cost/scope/live-book data can block orders while the research
council still publishes useful, independently reasoned watch/avoid positions.

## Result contract

Every response: `{job_id,status,fixture:false,tool_calls:[],searches:[]}`. Status
is complete, partial or blocked. Python timestamps receipt; do not invent model
identity or a completion clock. Never report an exposed tool as an actual call.

- Analyst: `cards` with one `{ticker,assessment,thesis,facts,
  hypotheses,contrary_evidence,gaps}` record per assigned ticker. Facts have original source_url and
  either source_time (aware publication/observation) or source_session_date for
  completed daily prices. Do not invent an intraday timestamp from a daily bar.
- Checker: coverage (exact assigned tickers), flags with job-prefixed id, ticker, exact
  claim, reason, material and source_to_consult.
- First pass: positions (one `{ticker,position,reason}` per frozen ticker), ordered_watchlist
  (up to three exact names), proposals (empty when execution terms are missing),
  gaps. Optional observation_setups contain testable numeric rules/lookbacks.
- Outsider: shortlist, overlooked, avoid_reasons.
- Verify: flag_id, resolution confirmed/corrected/unresolved, correction and
  source support. Unavailable packet support means unresolved; no web tools.
- Challenge: flag_id, verdict accepted/rejected/unresolved and explanation.
- Council: ordered_watchlist (up to three), proposals, disagreements. Proposed
  orders still need the legacy complete execution schema and unanimous terms.

Results and per-ticker cards are immutable. A blocked batch gets explicit
data_missing cards and cannot silently create a vote; other groups can proceed.
The previous workflow/results remain preserved under the same dated run. New
batch analysis is a structural successor, not a rewrite of an accepted blocked
worker. V2 state and evidence live in runs/DATE/council_v2/.

Every packet includes the public successful isolation receipt. A missing receipt
in an older accepted review permits a separate operational addendum, preserving
that original. Rich ordered lists are adapted to ticker strings without changing
order or reasoning; the raw response remains saved. A contract-only recovery
uses no new model call. If it supplies evidence omitted from the initial council,
one separately saved final council addendum can consider it before the original
deadline. Changed factual flag sets use versioned snapshots, never overwrite the
initial flags. Resolved corrections with accepted challenges do not remain
permanently blocked merely because the original flag exists.

Execution candidates are conditional on explicit public terms: verified scope,
configured lots, fee_rate/minimum_fee with source_url and cutoff-valid source_time,
and a stated slippage assumption. These terms belong in the editable rules before
prepare freezes them. With no eligible terms, proposals stay empty. With terms,
guards may propose public liquidity-bounded quantity ceilings and complete numeric
test/cancellation rules; private sizing can only reject or reduce them. No reviewer
receives private affordability, holdings or commitments. Model configuration is
mandatory and must match the saved job and custom role exactly; no fallback.
