# Official KASE data

## Calendar and price tables

The [KASE calendar and market timetable](https://kase.kz/en/members/trading-and-clearing-regulation) and dated [KASE news](https://kase.kz/en/information/news) establish the run date, session dates and exceptions. Start with `python -B -m qantity.movers calendar --date DATE`. It uses [KASE's public calendar data](https://kase.kz/api/calendar) and returns a compact receipt. If Python cannot connect, use the rendered original calendar on the same day and pass its receipt to `calendar --input`. If the date is unverified or the exchange is closed, stop before creating a dated folder. A holiday limited to a currency or product is a segment restriction.

Use the [Daily Trading Results](https://kase.kz/en/information/trading-results/daily) selected tabs. Their headings must show the most recent completed KASE working date before the run date. Preserve the capture time separately. The [instrument directory](https://kase.kz/en/investors/instruments/all) and each market's linked instrument page are the sources for ISINs, price currencies and expiry. A trading-results tab can omit an instrument without regular deals.

| Results tab | Comparison field |
|---|---|
| Stocks, GDR/ADR, KASE Global, Securities of Investment Funds | Last transaction, exact ticker and trading mode |
| Bonds, Government securities, IFO securities | Last transaction in the **Clean price** view |
| Spot | Last traded quote for the same currency pair and settlement code |
| Derivatives | Last traded price for the same futures expiry and code |
| Repo, Swap | Published financing context |

The gain formula is `100 × (latest / baseline − 1)` in the same local price units. Compare unrounded prices against 2%. Use the most recent usable frozen snapshot dated before this run, including across missed or closed days. A stale close, quote-only row, newly listed name, changed board, missing price or different futures expiry has no comparable pair. A recent prior snapshot supersedes older ones even if an individual row was missing. Report how many current prices were comparable. When there is no usable snapshot, seed a baseline. A repeated session is never a new move.

KASE's public results show regular market deals and omit certain specialized trades. A dated no-deals marker is valid. Missing tables, stale dates and changed schemas are coverage gaps. An unusual gain accompanied by few deals, low turnover, a low VWAP relative to the last trade or a large price discontinuity calls for a thin-print or corporate-action check. Raw local prices can contain splits, distributions, changes in denomination or other mechanical movements. Describe the adjustment if it is verified and retain the original prints. Prices from a foreign listing serve as context for the local move.

## Public browser capture

Use the two pages above. On the browser's documented public page interface, load the functions in [movers_browser.js](../tools/movers_browser.js). The functions read only the rendered tables and visible calendar. Open the English calendar for the run's year and current Astana month. On an early-month run the collector also reads the previous month if required.

- `collectKaseCalendar(calendarTab, "DATE")` returns the calendar receipt. Use the receipt from the Python command if it succeeds.
- `collectKaseMarkets(resultsTab)` returns the eleven named tables. When transferring text through a tool, use compact JSON and print one market at a time if needed. Keep the original `row_count` for validation after transfer. Preserve tab errors as `{"error":"reason"}`.
- Create the capture `{"calendar": CALENDAR, "notices": NOTICES, "tables": TABLES}` as UTF-8 JSON in scratch. The notice object contains `checked_at` (full timestamp), `exchange_closed` (boolean), `sources` (array of original KASE `{url, scope}`), and optional `unverified_markets` (market key to reason). Use an official exchange notice when one applies and save the exact dates, market and instruments affected in its scope.
- The scanner verifies original URLs, dates, price basis, full row counts, mode identity, trade counts and stale-session gaps before ranking. This method needs no access to accounts, hidden feeds or an unofficial market-data API.

See [KASE’s historical data description](https://kase.kz/en/information/information-about-trading-results) for the difference between the public results and KASE's licensed end-of-day data service.
