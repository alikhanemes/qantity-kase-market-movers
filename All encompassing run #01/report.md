# KASE universe screen — All encompassing run #01

Analysis cutoff: **2026-11-26T10:30:00+05:00**, Asia/Qyzylorda (UTC+05). Artifact generated 2026-11-26T10:17:43.318553+00:00. Latest completed session: **2026-11-25**. Local calculation window: **2026-10-29–2026-11-25**, baseline **2026-10-28**. Global USD window: **2026-10-28–2026-11-25**, baseline **2026-10-27**, excluding the November 11 Global USD closure. **AIR_KZ and GALP_KZ trade in KZT and use the local calendar**, including November 11. Each window has 20 completed sessions. Today’s session is excluded.

Sector-calendar evidence: [KASE November schedule](https://kase.kz/en/information/news/show/1580912) closes Global USD trading on November 11 and November 26; [December schedule](https://kase.kz/en/information/news/show/1581160) closes all KASE markets on December 16. These closures must be considered when scheduling checks through December 17.

Start with [review_index.html](review_index.html) for offline search and card review, [watchlist_24.csv](watchlist_24.csv) for the 24 selections, or [issuer_index.md](issuer_index.md) for related listings. This is a monitoring list for review.

## Coverage and reconciliation

| Directory | Ordinary | Preferred | ETF | Receipts | Other funds | Total |
| --- | --- | --- | --- | --- | --- | --- |
| local | 70 | 15 | 0 | 4 | 0 | 89 |
| global | 56 | 0 | 25 | 4 | 0 | 85 |
| funds | 0 | 0 | 2 | 0 | 19 | 21 |

**195 distinct listing IDs/tickers** reconcile between the full bulk response and the three instrument-directory transfer-state arrays: **141 shares (85 local, 56 Global), 27 ETFs, eight depositary receipts and 19 other funds**. All 195 have profile cards; all 168 shares/ETFs have screen rows; receipts and other funds remain reconciliation-only. No bonds enter the registry or rankings.

Full 20-session activity coverage is supported for **67 of 168 instruments** (53 shares and 14 ETFs). The rest retain partial history. Exact missing listing/session pairs are in [data/coverage_gaps.csv](data/coverage_gaps.csv); per-listing counts are in data/coverage_summary.csv. Historical daily deal-count medians are unsupported for every listing, and remain blank. All final 24 share selections have 20 verified traded sessions.

Current suspended entries retained: BITO_KZ (ETF), SNDK_KZ (ordinary share), HKGMhg (Mutual Funds). Zero observed trades in an incomplete history is labeled insufficient evidence, not proof of permanent inactivity.

The requested 54 Global stocks differs from the retrieved current directory count of 56. The November monthly liquidity list lacks two currently listed ordinary shares, **MRVL_KZ** (listed November 3, opened November 5) and **ANT_KZ** (listed/opened November 19), which reconcile that difference. SKHYd is an additional receipt, not a stock. Counts follow current source data.

The visible directory pages paginate their display, but the embedded public `/api/instruments/securities` arrays contain the full unpaginated directory. The complete filtered bulk API independently reconciles all IDs. The guessed `/instruments/kase-global` path returned the local default tab and was discarded; the correct Global directory path is `/instruments/global`. The market page’s recent-trading table is a subset, not the universe.

Current status comes from directory `trade_status_en` and current inclusion. Raw historical suspension, resumption and exclusion dates are retained separately; several active listings have old exclusion dates from prior listing episodes. Missing prices are kept. Repo-only corporate-action restrictions are not treated as cash-share suspensions.

## Rules and eligible instruments

Official [listing rules](https://kase.kz/files/normative_base/listing_rules_eng.pdf), [November liquidity list](https://kase.kz/files/normative_base/liquid_2026_nov_eng.pdf), [liquidity methodology](https://kase.kz/files/normative_base/metodika_liquid.pdf), and [Global eligibility list](https://kase.kz/files/normative_base/list_exchanges_global_eng.pdf) are cached and copied to sources/. The Global eligibility list was approved November 17, 2026 and names eligible exchange segments and indices; it is not a replacement for the actual admitted-instrument directory. The official list effective November 1–30 takes precedence over 15 differing directory class values. The three new listings absent from the monthly list use directory values. Both values and their provenance are preserved in universe.csv and data/liquidity_reconciliation.csv.

## Data, prices and calculations

The ordinary daily-results API returns the latest session only and silently ignores `date_trade=2026-11-24`: its rows remained November 25. That response was not misused as historical data. The public KASE TradingView archive supplies daily OHLC bars. Its `v` field was validated as KZT turnover against HSBK, CCBNp and NVDA_KZ latest results; this is local KASE activity, including Global tickers. Historical per-session deal counts are not exposed by this archive.

Every exact source URL is cached with timestamp, HTTP status and SHA256; successful bulk tables are reused, and failed history calls were retried once. See [source_manifest.csv](source_manifest.csv), data/history_normalized.csv and data/session_panel.csv. The archive collector records retrieval gaps. No U.S. primary-market price or volume is substituted.

Unadjusted last-transaction close in the listing quote currency is used. Return over n sessions = `100 * (P_t / P_(t-n) - 1)`, using exact KASE-session endpoints, with no forward filling or compression to observed trades. Twenty-session returns require the extra baseline. Daily volatility is the sample standard deviation (ddof=1) of adjacent-session simple returns within the 20-session window (at most 19 pairs), in percent per day, requiring at least 10 valid pairs; it is not annualized. Prices are not dividend/split adjusted.

Days with trades count positive-volume archive bars and verified daily results. Explicit zero-volume bars or absence from a complete latest-session segment table are verified no-trade observations. Missing archive bars are unavailable, not invented zero-volume sessions. Twenty-session turnover/deal medians require 20 supported observations including verified zeros; observed-sample medians and sample sizes are separate fields. Unsupported values remain blank. Return flags require corporate-action review rather than an assumed adjustment.

Observed bid/offer fields retain their KASE timestamps and are historical. Many are crossed or aggregate non-simultaneous order observations. They are not current executable quotes, and no usable spread is calculated.

## Ranking rubric

Python ranks all 168 shares/ETFs; the watchlist selects the top 24 distinct share listings after the per-share price filter below. ETFs retain scores/cards and are not counted as stocks. Positive weights sum to 100: trading frequency 35, KZT turnover 30, deal count 10, official liquidity class 5, latest-trade freshness 5, recent material evidence 5, verified forward event 5, history coverage 5. Liquidity and frequency thus carry 80% of positive weight.

Frequency = 35×verified traded days/20. Turnover = 30×min(1,log10(1+observed median KZT turnover)/8)×turnover observations/20. Deal-count score uses weight 10, log denominator 3 and deal observations/20. Class 1/2/3 gives 5/2.5/0. Latest-session trade gives 5 freshness points, an observation within seven calendar days gives 2. At least one recent material announcement or explicitly dated event through December 17 gives the corresponding 5 points. Coverage = 5×verified sessions/20.

Penalties: unavailable sessions 10×missing/20; suspended status 35; stale/missing observation (>7 calendar days) 15; any >15% adjacent daily move or >15% five-session jump 5; dividend/split review flag 3. With all 19 adjacent in-window return pairs available, observed volatility >5% adds min(10, volatility); otherwise the maximum 10-point volatility-risk reserve applies, even if the supported subset looks calm. Removing price observations therefore cannot reduce the volatility penalty. The volatility metric itself remains blank below 10 pairs. Median turnover below KZT 1m with at least 15 observations is flagged low_observed_turnover. Exact score components are in screen.csv. Ties resolve by traded-day count, observed turnover, then exact ticker.

Core requires at least 18 traded sessions, a full turnover median ≥KZT 1m, supported volatility, and no corporate-action/large-move/stale/suspended flag. Conditional requires at least 15 supported sessions and turnover observations, with an explicit next check. Less-supported slots are provisional. Human review checks source meaning and gaps; it does not add unsupported subjective score points. Historical deal-count gaps apply even to core monitoring candidates.

## News and event coverage

Last 30 calendar days: **2026-10-28–2026-11-26**, through the analysis cutoff. English and Russian bulk feeds were fetched in full; an English **August 28–October 26** buffer was scanned for dates through **2026-12-17**. Feed counts: 864/864, 866/866, 1357/1357. 876 translation/reprint rows were deduplicated; audit in data/news_dedup_audit.csv.

Exact tickers are case-sensitive and boundary-matched; issuer legal/short aliases are checked against headlines. Related share classes retain issuer-level evidence with an applicability warning. KASE (the exchange’s own ticker) is disambiguated from routine exchange attribution. Routine bond coupons, market summaries, ownership snapshots and market-maker notices do not get material-event score credit. Translation dedup uses matching publication timestamp/rubrics and identifiers where available; normalized identical-body reprints are also removed. Ambiguous rows remain, so absence/completeness of company disclosure is not asserted.

Announcement, scheduled meeting, record, approval, payment-start, actual payment, suspension and resumption fields are separate in data/events.csv. Only explicitly identified date roles feed the forward-event score. Numbered multi-security notices are matched to each ticker’s block. Other dates remain contextual mentions in data/date_mentions.csv. Repo settlement cutoffs are not relabeled record dates; repo resumptions are operational monitoring events, not asserted dividend payments. Events announced before August 28 or not published in the checked KASE feeds may be missing.

Automatic explicit-date extraction uses English text; ambiguous source years remain documented rather than guessed. Retained Russian-only matched items in this run are market summaries, ownership snapshots or market-maker notices, all excluded from material-event scoring. The 30-day feeds and older English buffer are complete for their requested API ranges, but this does not establish completeness of disclosures outside those ranges or KASE.

Source review, including six supplemental checks, resolved key ambiguities: the Kaspi release covers Q3/9M 2026 despite a 2024 headline; the BAST attachment confirms the December 11, 2026 auditor-selection meeting despite a 2025 dateline; the KazTransOil subsidiary distribution is not a dividend on KZTO shares; KEGOC approval October 8, record October 14, payment-start November 1 and actual payment November 9 remain separate. No assumed ex-date or dividend entitlement is used.

## Top 24

**User price caps: USD 300 or KZT 50,000 per share, inclusive.** The cap uses the saved KASE last transaction in the listing currency, before fees, with price date shown below. No new live-price retrieval was performed for this revision. Missing/nonpositive prices or unsupported currencies cannot qualify. This is an eligibility filter after scoring: the full registry, screen metrics and original stock ranks remain available. Verify the current price and broker minimum lot before sizing a position.

103 of 141 share listings pass the saved-price filter. All 24 selected prices are dated November 25. Removed from the prior watchlist: AAPL_KZ (USD 350.04), META_KZ (USD 578.23), MSFT_KZ (USD 480.50). Added: VZ_KZ (USD 47.92), CCBNp (KZT 5,851.60), F_KZ (USD 11.80). Audit: data/watchlist_eligibility.csv, data/price_cap_changes.csv and data/watchlist_24_before_price_cap.csv. Reruns retain this policy through selection_policy.json.

| Rank | Ticker | Saved price | Price date | Market | Tier | Score | Rationale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | [KSPI](tickers/KSPI/profile.md) | 40,000.00 KZT | 2026-11-25 | KASE local | core | 90.39 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 103,155,802. The November 10 notice schedules a December 9 meeting with dividend approval on the agenda; the November 9 attachment verifies Q3/9M 2026 results despite its headline typo. |
| 2 | [GOOG_KZ](tickers/GOOG_KZ/profile.md) | 266.42 USD | 2026-11-25 | KASE Global | core | 88.15 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 27,175,815. The November 4 exchange notice schedules resumption of the affected repo trading on December 9; its cash-share history is complete through November 25. |
| 3 | [PYPL_KZ](tickers/PYPL_KZ/profile.md) | 55.52 USD | 2026-11-25 | KASE Global | core | 88.07 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 27,075,175. The October 29 notice schedules resumption of affected repo trading on December 7; all 20 local sessions have verified trades. |
| 4 | [BAC_KZ](tickers/BAC_KZ/profile.md) | 47.71 USD | 2026-11-25 | KASE Global | core | 87.93 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 24,980,288. The October 28 exchange notice schedules affected repo trading to resume December 7, within the monitoring horizon. |
| 5 | [HSBK](tickers/HSBK/profile.md) | 370.50 KZT | 2026-11-25 | KASE local | core | 85.50 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 135,145,342. The November 23 financial-results notice adds fresh issuer evidence to complete, high-turnover local trading through November 25. |
| 6 | [CCBN](tickers/CCBN/profile.md) | 5,461.01 KZT | 2026-11-25 | KASE local | core | 84.27 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 50,291,008. The November 5 exchange decision admitted the bank to digital-asset platforms; this is an operational development, not an earnings result. |
| 7 | [KMGZ](tickers/KMGZ/profile.md) | 36,000.01 KZT | 2026-11-25 | KASE local | core | 84.15 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 48,526,622. Complete local trading through November 25 supports monitoring; the announced December 24 shareholder meeting falls beyond this run's December 17 horizon. |
| 8 | [KEGC](tickers/KEGC/profile.md) | 1,497.99 KZT | 2026-11-25 | KASE local | core | 83.94 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 39,585,602. KASE's November 10 announcement states dividends were paid November 9; the detail table records October 8 approval, October 14 record date and November 1 payment start. |
| 9 | [NKE_KZ](tickers/NKE_KZ/profile.md) | 35.44 USD | 2026-11-25 | KASE Global | core | 83.91 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 2,088,999. The November 24 exchange notice suspends specified repo transactions from November 25 and schedules resumption December 3. |
| 10 | [AIRA](tickers/AIRA/profile.md) | 698.56 KZT | 2026-11-25 | KASE local | core | 83.60 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 33,051,951. November 12 financial results and the November 13 chairman statement provide recent issuer evidence alongside complete local trading. |
| 11 | [KZTO](tickers/KZTO/profile.md) | 1,363.97 KZT | 2026-11-25 | KASE local | core | 81.59 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 9,423,823. The November 23 nine-month results are fresh operating evidence; the November 17 MunaiTas distribution notice concerns a subsidiary paying its participants. |
| 12 | [KZAP](tickers/KZAP/profile.md) | 24,600.00 KZT | 2026-11-25 | KASE local | core | 80.50 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 173,276,106. Through November 25, full local trading and high turnover support monitoring despite a 15.76% unadjusted 20-session decline; no material announcement was found in the checked 30-day feed. |
| 13 | [KZTK](tickers/KZTK/profile.md) | 44,600.00 KZT | 2026-11-25 | KASE local | core | 79.75 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 3,586,082. The November 10 announcement reports the board's November 2 decision on an uncommitted trade-finance facility of at least 10% of equity. |
| 14 | [KO_KZ](tickers/KO_KZ/profile.md) | 97.59 USD | 2026-11-25 | KASE Global | core | 79.27 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 2,607,161. An October 19 notice, found in the older-announcement buffer, schedules affected repo trading to resume December 3. |
| 15 | [BAST](tickers/BAST/profile.md) | 3,240.00 KZT | 2026-11-25 | KASE local | conditional | 79.18 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 113,888. The October 27 issuer attachment confirms December 11, 2026 absentee voting/meeting on auditor selection, resolving the exchange notice's dateline typo. |
| 16 | [KCEL](tickers/KCEL/profile.md) | 3,194.90 KZT | 2026-11-25 | KASE local | core | 78.91 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 1,996,268. The November 18 notice postponed a joint shareholder meeting because of insufficient quorum; all 20 trading sessions are supported. |
| 17 | [NVDA_KZ](tickers/NVDA_KZ/profile.md) | 147.00 USD | 2026-11-25 | KASE Global | conditional | 78.62 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 205,202,749. High local turnover is offset by a 22.89% close-to-close jump on November 23; the November 20 notice schedules affected repo trading to resume December 4. |
| 18 | [PFE_KZ](tickers/PFE_KZ/profile.md) | 28.28 USD | 2026-11-25 | KASE Global | core | 78.28 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 29,852,031. All 20 local sessions through November 25 traded with about KZT 29.9m median turnover; the 4.35% period return has no verified catalyst in the checked feed. |
| 19 | [CRM_KZ](tickers/CRM_KZ/profile.md) | 193.86 USD | 2026-11-25 | KASE Global | core | 78.19 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 28,824,510. Full local history through November 25 supports about KZT 28.8m median turnover, but the unadjusted 20-session return is -20.21%. |
| 20 | [SBUX_KZ](tickers/SBUX_KZ/profile.md) | 106.45 USD | 2026-11-25 | KASE Global | core | 78.08 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 28,222,273. Complete local trading through November 25 and about KZT 28.2m median turnover put it narrowly above the monitoring cutoff; no material KASE news was matched. |
| 21 | [T_KZ](tickers/T_KZ/profile.md) | 23.22 USD | 2026-11-25 | KASE Global | core | 78.00 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 24,481,955. All 20 local sessions through November 25 traded with KZT 24.48m median turnover; saved local price is USD 23.22. |
| 22 | [VZ_KZ](tickers/VZ_KZ/profile.md) | 47.92 USD | 2026-11-25 | KASE Global | core | 77.89 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 24,160,647. All 20 local sessions through November 25 traded with KZT 24.16m median turnover; saved local price USD 47.92 clears the cap. |
| 23 | [CCBNp](tickers/CCBNp/profile.md) | 5,851.60 KZT | 2026-11-25 | KASE local | core | 77.88 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 1,094,736. All 20 local sessions through November 25 traded with KZT 1.09m median turnover; the exact preferred-convertible identity passed the spot check and saved price is KZT 5851.60. |
| 24 | [F_KZ](tickers/F_KZ/profile.md) | 11.80 USD | 2026-11-25 | KASE Global | core | 77.82 | 20/20 verified traded sessions through 2026-11-25; median KZT turnover 1,007,601. All 20 local sessions through November 25 traded with KZT 1.01m median turnover; saved price USD 11.80 clears the cap. The October 30 repo notice's November 12 resumption is already past. |

Market split: KASE local: 12, KASE Global: 12. Tier split: core: 22, conditional: 2.

Same-issuer selections: CCBN, CCBNp independently clears the price-eligible ticker ranking because each has its own local liquidity and share-class rights. Both are Bank CenterCredit exposure and do not add issuer diversification; assess their combined position size.

## First five price-eligible alternates

| Rank | Ticker | Saved price | Why below cutoff |
| --- | --- | --- | --- |
| 25 | RAHT | 17,800.00 KZT | Score 77.09 below price-eligible cutoff 77.82; 20/20 verified traded sessions, median turnover KZT 695,244. First price-eligible alternate: November 25 chairman election is fresh governance evidence, but median turnover KZT 695k yields a score 0.7299 below F_KZ. Saved KZT 17800 price passes the cap. |
| 26 | AMZN_KZ | 237.49 USD | Score 76.96 below price-eligible cutoff 77.82; 20/20 verified traded sessions, median turnover KZT 13,782,494. Second price-eligible alternate: saved price USD 237.49 passes the cap; complete history but lower median turnover and no material-event bonus leave it below F_KZ. |
| 27 | KZTKp | 26,095.00 KZT | Score 76.87 below price-eligible cutoff 77.82; 20/20 verified traded sessions, median turnover KZT 599,029. Third price-eligible alternate: saved KZT 26095 price passes the cap, but KZT 599k median turnover trails the selected Kazakhtelecom ordinary line. Share-class rights and issuer concentration need joint review. |
| 28 | ASBN | 10.42 KZT | Score 76.50 below price-eligible cutoff 77.82; 20/20 verified traded sessions, median turnover KZT 8,576,301. Fourth price-eligible alternate: saved KZT 10.42 price and complete local trading pass eligibility, but KZT 8.58m turnover and no matched material-news bonus leave its score below F_KZ. |
| 29 | GB_ALTN | 4,544.99 KZT | Score 75.94 below price-eligible cutoff 77.82; 20/20 verified traded sessions, median turnover KZT 6,461,362. Fifth price-eligible alternate: saved KZT 4544.99 price passes the cap; KZT 6.46m median turnover and no verified explanatory news for its 17.06% period decline leave it below F_KZ. |

## Review, spot checks and unresolved issues

Compact review batches cover the top 36 unfiltered share candidates; all price-capped selections and first five alternates were included in that review. OXY_KZ and NEM_KZ were also reviewed because missing sessions could change their rank. See review_batches/ and review_overrides.json for all 38 source-specific review notes. All six supplemental issuer/exchange lookups were used and logged in supplemental_lookups.csv; the three required spot checks are included in that budget. The price-cap revision reuses those sources.

Price-eligible cutoff sensitivity: F_KZ leads first alternate RAHT by 0.7299 score points. OXY_KZ and NEM_KZ have one unavailable session each; a hypothetical completed-history scenario can move them across the cutoff, but this is not verified evidence and does not alter their saved rank. See [data/ranking_sensitivity.csv](data/ranking_sensitivity.csv). Current official data cannot distinguish those absent archive bars from no trading, and the supplemental budget is exhausted. Unknown historical deal counts could reorder close candidates; exact ranks should not be treated as robust economic differences.

Required spot checks: **HSBK** ordinary, **CCBNp** preferred convertible, and **NVDA_KZ** Global ordinary. Their detail pages were compared with registry ticker/ISIN/currency/status, daily result close/turnover and archive close/turnover. See [data/spot_checks.csv](data/spot_checks.csv). CCBNp’s exact lower-case suffix is preserved.

Material gaps: historical daily deal counts unavailable from the public archive; missing archive bars are not automatically no-trade days; quotes are historical and often crossed; returns remain unadjusted and may include corporate actions or anomalous prints; announcements can refer to older reporting periods; future-date extraction is conservative. Conditional/provisional next checks are in watchlist_24.csv and each card.

Quality-flag counts: corporate_action_review: 3, crossed_or_noncontemporaneous_quote: 100, frequency_lower_bound_only: 101, large_daily_move_review: 8, low_observed_turnover: 24, official_liquidity_class_3: 71, partial_history: 101, repo_restriction_notice: 27, source_headline_year_error_resolved: 1, stale_or_unavailable_price: 66, suspended: 2.

Non-200 source requests: none among retained cache requests. Intentional no_data chart probes and ignored date parameters are documented in collector/probe notes; HTTP 200 alone is not evidence of historical coverage.

All artifact counts and ticker IDs are asserted by build_artifacts.py; see verification.json. Rerun instructions and fixed-cutoff behavior are in README.md.
