# QAntity KASE Market Movers

QAntity tracks **every comparable KASE instrument that gained at least 2% since the previous saved run** and investigates the timing, market context and strongest evidence for the move. The **08:00 Astana** brief uses completed local sessions and links to original sources.

| Start here | Where to look |
|---|---|
| Scheduled workflow | [SCHEDULE_PROMPT_V2.md](SCHEDULE_PROMPT_V2.md) |
| Market coverage, price rules and collection | [LIVE_SOURCES.md](docs/LIVE_SOURCES.md) |
| Luna research and source receipts | [AGENT_CONTRACTS.md](docs/AGENT_CONTRACTS.md) |
| Daily reports and evidence | `runs/YYYY-MM-DD/movers/` |
| Historical council | [ant-colony archive](docs/archive/ant-colony/) |

The screen covers KASE-listed shares, GDRs/ADRs, KASE Global, funds, corporate and government bonds, bonds of international financial organizations, spot FX and individual futures contracts when comparable prices are available. Repo and currency-swap tables provide financing context. Coverage is shown for each tab.

Each brief gives the two dated prices, net change, deals, turnover where available, liquidity flags, and a catalyst assessment for each qualifying instrument. Cross-market notes identify which names share a possible mechanism and which evidence strengthens or weakens the connection. The first usable run establishes the comparison baseline.

Run `python -B -m qantity.movers --help` from the project root. The collector uses Python's standard library plus the signed-in project's public web and browser surfaces. Use `python -B -m unittest discover -s tests` for regression checks. The council runner and its profiles are retained for historical replay.

## Public repository contents

This repository includes application code, tests, documentation, worker profiles, configuration and the original public research archive. Private portfolio files, historical daily run and execution logs, portfolio confirmations, local verification logs, downloaded dependencies and source caches are excluded. Reports are generated locally under `runs/`; the public repository does not include personal holdings or account balances.

The active movers workflow uses public evidence only. Historical council code is retained for audit and replay; it does not place orders. Scheduled execution is configured separately and is not enabled by cloning this repository.
