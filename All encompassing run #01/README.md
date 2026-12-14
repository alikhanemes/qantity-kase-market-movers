# All encompassing run #01

Open **[review_index.html](review_index.html)** in a browser to search all 195 listings, filter shares/ETFs/watchlist, sort the table and read linked evidence cards offline. Start with [report.md](report.md) for methodology and limitations. CSV files use UTF-8 BOM for Excel.

This is a completed one-time monitoring screen, fixed at **November 26, 2026, 10:30 UTC+05**, with completed trading sessions ending November 25. It is not an automatically updating watchlist.

The watchlist now applies the requested **USD 300 / KZT 50,000 inclusive per-share price caps** to saved local KASE last-transaction prices. Price, currency, price date and cap are shown in watchlist_24.csv and report.md; the dashboard shows saved prices. All 24 selected prices are dated November 25. This revision uses the existing snapshot. It leaves full-universe scores intact, then selects the highest-ranked eligible shares. Broker minimum lots, fees and the current executable price need checking before position sizing. CCBN and CCBNp are the same issuer exposure despite being separate share classes.

The policy is saved in selection_policy.json and applied by watchlist_policy.py on reruns. The original watchlist is retained in data/watchlist_24_before_price_cap.csv; data/price_cap_changes.csv records replacements, and data/watchlist_eligibility.csv records every stock's eligibility or exclusion reason.

## Main files

| File | Contents |
| --- | --- |
| universe.csv | 195 exact listing IDs: 141 shares, 27 ETFs, 8 receipts, 19 other funds; status and scope preserved |
| screen.csv | 168 shares/ETFs, metrics, sample sizes, quality flags and every score component |
| tickers/TICKER/profile.md | 195 compact sourced cards, including all shares, ETFs and reconciliation-only entries |
| watchlist_24.csv | 24 distinct share listings, core/conditional classification, rationale, risks and next checks |
| alternates_5.csv | First five alternates and reasons below cutoff |
| issuer_index.md | Related listing lines grouped by issuer |
| review_batches/ | Six compact batches of six candidates; additional missing-history cases in review_overrides.json |
| supplemental_lookups.csv | Six targeted checks, including required ordinary/preferred/Global spot checks |
| source_manifest.csv | Cached source URLs, timestamps, response status and SHA256 |
| verification.json | Artifact reconciliation; calculation/source checks are under data/ |

## Reproduce from the saved evidence

Use Python 3.10+ (executed with Python 3.13). The only runtime package is `requests`:

```powershell
cd 'C:\Users\Lenovo\Desktop\PROJECTS\KASE Ant Colony\All encompassing run #01'
python -m pip install -r requirements.txt
python rerun.py
```

The default run is **offline** and stops if a necessary cached URL is absent. Successful sources are never refreshed. `python rerun.py --allow-network` can retrieve an absent exact URL, but current directory responses can change; the fixed-run reconciliation then intentionally fails rather than silently mixing universes. To do a future screen, create a separate run, update dates/calendars and revalidate sources and review notes.

The scripts read cached full tables without sending them to a model. `run_screen.py` builds the registry, matches/deduplicates bulk news, computes metrics and ranks. `history_probe_collect.py` assembles exact-sector session history. `verify_sources.py` performs three detail-page checks and all available latest-day archive comparisons. `verify_calculations.py` checks calculations, event scoping and missing-data risk treatment. `build_artifacts.py` generates all review files. `finalize_notes.py` persists the reviewed source corrections and six-lookup log. No model API, trading API or account-management API is used.

## Evidence and conventions

- `cache/`: exact public source bytes plus URL-hashed metadata. All completed requests are reused. Initial failed history calls were retried once; probe/retry scripts are retained for audit, but are not run by the offline entry point.
- `data/directory_reconciliation.json`: full unpaginated directory counts. `registry_raw.json` retains the original fields.
- `data/sessions.csv`: market/currency-specific calendars, including an extra return baseline. Global USD trading was closed November 11; it is not a missing observation. AIR_KZ and GALP_KZ trade in KZT and use the local calendar, including November 11.
- `data/history_normalized.csv`: archive observations for each listing/session. `session_panel.csv` joins the independently verified latest daily table; blank history stays unavailable.
- `data/events.csv`: matched announcements with explicit date roles and correction notes. `date_mentions.csv` stores other date contexts without asserting their meaning. `news_dedup_audit.csv` documents translations/reprints.
- `sources/`: official rule, eligibility, liquidity and reviewed issuer PDFs. Extracted PDF text is cached; the archived vendor directory contains packages used for the original extraction and is not required for normal reproduction.
- Full-window turnover/deal medians require 20 known values. No-trade zeros require explicit evidence. Missing chart bars are unavailable, not zero. Historical deal counts are unavailable, so their full-window medians remain blank.
- Prices are unadjusted local KASE transaction prices, including Global listings. No external primary-market prices or volumes are substituted. Quotes are historical; crossed fields are not interpreted as executable spreads.
- Incomplete adjacent-return histories receive the maximum volatility-risk reserve. Missing observations cannot improve rank by appearing less volatile. Exact ordering around the cutoff is sensitive to new evidence; a monitoring rank is not an investment recommendation.

All files for this session are under this folder. The source determines the universe: 85 local shares and **56**, rather than the requested 54, Global shares. Receipts and other funds remain outside the stock/ETF screen.

The original run used one signed-in Codex chat and one GPT-6 Luna subagent for archive-source collection. Enumeration, calculations and card generation were performed with code. No external model API was used. Optional viewer check, if Node.js is installed: `node verify_viewer.cjs`.
