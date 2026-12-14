# QAntity setup verification

Checked 2026-11-26T20:50:38.118796+05:00.

- **52 tests passed** with `python -m unittest discover -s tests -v`.
- Dated fixture: `runs/2026-11-26/brief.md`; synthetic prices and model responses.
- All 24 logical workers completed; checker batches cover 8 + 8 + 8 distinct names.
- Three independent guard first passes and the public-only outsider were saved
  before council sharing. Outsider keys are allowlisted and alphabetically
  ordered; private tool restrictions are verified in its custom definition.
- Planted material currency error reached verification, an independent challenge,
  affected-only reassessment and the three final council responses.
- Closed/unknown calendar days launch no agents; instrument-specific Global
  closures retain local trading. Missing/stale/undated research causes abstention.
- Tests cover cutoff exclusion, missing versus zero trades, returns/volatility,
  share-volume versus KZT-turnover semantics, provenance/deduplication, aggregate
  cash/shares/fees, price caps, currency-safe liquidity, pending conversions,
  immutable hypotheses, actual versus paper fills, sale versus hold, and daily
  intrabar ambiguity.
- Crash recovery tests cover incomplete worker registration, saved result before
  state commit, and a failed report write. Saved jobs and budgets resume.
- Future proposal evidence and disagreements in numeric stops, order types or
  cancellation conditions are rejected. The assembler cannot choose a guard's
  execution terms or allocation priority.
- Original watchlist/profile/policy/portfolio snapshot hashes preserved: **True**.
- Read-only live KASE calendar, daily summary and one HSBK history adapter smoke
  check passed with approved network access. See `setup_checks/live_sources.json`.

No live model inference or account/order action was performed. Tests verify the
agent packet/definition restrictions; the scheduled client must also support
those restrictions and the exact requested models before live agent dispatch.

Remaining live setup: authorize Freedom/Alatau and institutional research in
`config/sources.json`; enter your real holdings and dated completeness/open-order
declarations; provide broker fees/lots and sourced FX where needed; confirm
unattended network access and Standard speed. Check live spread/depth at the open.
The schedule instructions are ready in `SCHEDULE_PROMPT.md`; activation is pending
your separate request. Fixture outcomes are not trading recommendations.
