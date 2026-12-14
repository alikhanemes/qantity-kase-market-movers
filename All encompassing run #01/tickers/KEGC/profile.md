# KEGC — KEGOC

**Monitoring rank 8 — core.** As of 2026-11-26T10:30:00+05:00 (Asia/Qyzylorda).

ordinary share · KASE local · main/premium · KZT · ISIN **KZ1C00000959** · listing ID 7188.

Listing: official; trade status: opened (source value `19.12.14`); opening: 2014-12-19. Official liquidity class: 1; market makers: BCC Invest; Alatau City Invest JSC; Freedom Finance; BHM Capital; Teniz Capital Investment Banking.

Related issuer lines: [KEGC](../KEGC/profile.md).

Watchlist affordability: **passes**; saved price 1,497.99 KZT, cap 50,000 KZT. This is a per-share snapshot filter before fees; verify current price and broker lot size.

Window: **2026-10-29–2026-11-25**, 20 completed KASE sessions; 20-session return baseline 2026-10-28.

| Metric | Value |
| --- | --- |
| Days with trades / verified sessions | 20 / 20 of 20 |
| Verified no-trade / unavailable sessions | 0 / 0 |
| Last verified trade date | 2026-11-25 |
| Registry last observation | 2026-11-25 |
| Last observed price | 1,497.99 KZT |
| Median daily turnover, KZT | 39,585,602 |
| Median daily deal count | — |
| 5 / 20-session price return, % | 1.70 / 3.60 |
| Daily return volatility, % | 0.54 |
| Return observations / turnover observations / deal-count observations | 19 / 20 / 1 |
| Screen score / stock rank | 83.94 / 8 |

Price convention: Unadjusted KASE last transaction, quoted currency; exact session endpoints; no forward-fill; excludes dividends/FX from returns.

Observed quote: bid **1,500.00**, ask **1,480.00** KZT; 2026-11-25T17:31:39, Asia/Qyzylorda; **historical**. KASE summary fields; may aggregate non-simultaneous orders. No executable spread inferred.

Data-quality flags: crossed_or_noncontemporaneous_quote.

Blank metrics: 20-session medians require 20 known values; exact endpoints required for returns; volatility requires >=10 adjacent-session returns. Unavailable sessions are never zeros.

Why monitor: 20/20 verified traded sessions through 2026-11-25; median KZT turnover 39,585,602. KASE's November 10 announcement states dividends were paid November 9; the detail table records October 8 approval, October 14 record date and November 1 payment start.

Key risk: Payment date is not an ex-date; historical quotes and missing deal-count history limit execution assessment..

Next check: Check current depth and any new dividend decisions; preserve approval, record and actual payment dates separately.; confirm current per-share KASE price <= 50,000 KZT and broker minimum lot/fees.

- **Announced 2026-11-10T16:32:00** — [KEGOC paid dividends on common shares KZ1C00000959 (KEGC) for first half of 2026](https://kase.kz/en/information/news/show/1580087) (dividend; listing). record date: 2026-10-14; approval date: 2026-10-08; payment start date: 2026-11-01; payment date: 2026-11-09. Review: KEGOC instrument dividend table supplies protocol (approval), fixation (record), and payment-start dates. KASE's November 10 announcement states actual payment on November 9. Keep start and actual payment separate. Record date precedes the 20-session window; payment date alone is not an ex-date. [source](https://kase.kz/en/investors/shares/KEGC)

- **Announced 2026-11-05T15:15:00** — [KEGOC JSC executed transaction to sell Energoinform JSC](https://kase.kz/en/information/news/show/1579751) (issuer_notice; listing). Other date roles remain unverified; see event excerpts.

Candidate review: Supplemental dividend-table check resolves separate date roles. Record date precedes the calculation window; actual payment alone does not justify an ex-dividend return adjustment.

Trading evidence: [source](https://kase.kz/api/trade-results/shares); [source](https://kase.kz/tv-charts/securities/history?symbol=KEGC&resolution=D&from=1793145600&to=1795651200).

All matched announcements and separate date fields: [events.csv](../../data/events.csv); unclassified date mentions: [date_mentions.csv](../../data/date_mentions.csv).

Primary sources: [source](https://kase.kz/en/investors/shares/KEGC); [source](https://kase.kz/en/investors/instruments/shares); [source](https://kase.kz/api/instruments/securities?is_excluded=false&sec_type=share,dept,mif).

Historical raw status dates are retained in universe.csv. An old exclusion/suspension date does not override the current directory status. Monitoring research only.
