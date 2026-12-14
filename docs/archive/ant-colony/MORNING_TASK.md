# QAntity morning task

**Active V2 launch path:** follow [SCHEDULE_PROMPT_V2.md](SCHEDULE_PROMPT_V2.md)
and [docs/COUNCIL_V2.md](docs/COUNCIL_V2.md). After official-calendar/notices
preparation run `council-probe`, then `council-run --cap 3 --parent-searches N`.
Use the verified isolated CLI launcher, never desktop `advance` waves. The older
step 3 and runtime findings below are retained as historical setup context.

For the scheduled task, add `--scheduled` to its first `calendar-fetch --network`
command. Use the 25-name watchlist from December 2 and follow the overnight web
handoff in [Live sources](docs/LIVE_SOURCES.md) before `council-run`.

Use one standalone local Codex task in the existing QAntity folder with a fresh
chat for each run. The intended trigger is **08:00 Astana time (UTC+5) daily**.
The official calendar decides whether the exchange is working, including
exceptional weekend sessions. The parent runs on signed-in GPT-6.1 Sol, medium
effort, at Standard speed. Check those settings in the scheduled task itself.

## Task prompt

> Run the QAntity morning brief in the existing local project. Follow the daily
> run instructions in `MORNING_TASK.md` and the project's `AGENTS.md`. Publish
> today's watchlist, portfolio checks, and trading-day plan in this run's chat
> and save the evidence under today's `runs/YYYY-MM-DD/` folder on KASE trading
> days. Report closed or unknown exchange days in chat without creating a folder.

## Daily run instructions

1. Run `python -m qantity calendar-fetch --date DATE --network --scheduled`
   from the project folder. Post a skip in chat on a closed or unknown date.
   On a working day run `python -m qantity morning --date DATE --network`.
   Read the saved `morning_brief.md` and its linked evidence for all 25 active
   listings and the manually maintained portfolio.

2. Check current original KASE notices and the trading timetable. Verify cash
   versus repo trading, KASE Global currency and settlement restrictions, and
   any instrument suspension or resumption. Open the material disclosures from
   the snapshot and check original issuer releases for shortlisted names and
   recorded holdings as needed. Research by public ticker only. Save the
   original URLs, publication times, retrieval times, and any coverage gaps in
   `monitoring/analysis.md`. Keep the 08:00 information cutoff. Dates without a
   verified publication time, later evidence, and historical broker quotes
   cannot establish premarket execution terms.

3. Launch reviewers only after reviewing original notices and confirming that
   the scheduled session can enforce the project roles' model,
   effort, and tool restrictions. Use `SCHEDULE_PROMPT.md` and
   `docs/AGENT_CONTRACTS.md` for this review. Save a cutoff-matched notice
   receipt, use `prepare`, dispatch `advance` waves up to the supported cap, and
   `ingest` each result before sharing it. In a partial scope review, list the
   exact unresolved names in the notice receipt's `unverified_tickers` field.
   They can inform watchlist research and are excluded from the council plan.
   The outsider receives a fresh,
   public-only packet. Custom roles inherit the parent's MCP servers. Confirm
   the actual tools before sharing evidence and stop dispatch if reviewers can
   reach Node, files, apps, plugins, or memory. Preserve verified partial work
   and record the missing capability in `monitoring/analysis.md`.

4. Lead with the day's highest-priority observations and any portfolio action
   that has evidence behind it. Prioritize ideas with an original catalyst,
   local price or turnover evidence, and plausible liquidity. Show each
   shortlisted ticker's catalyst or price level, what to check at the open,
   and what would invalidate the idea.
   Where the reviews and portfolio checks clear, link the assembled council's
   plan with up to three advisory limit setups. Otherwise lead with **No opening
   orders** and the main gap, and include the observation plan. Save any final
   narrative in `monitoring/analysis.md`. Compare the actual publication time
   against the verified open before calling an idea pre-open. All account and
   order activity is the user's responsibility.

## Verification for the scheduled environment

Check that the dedicated scheduled session can read the local project and that
Python can reach `https://kase.kz` unattended. The December 1 repair verified
calendar and original-notice retrieval through normal approved host execution;
the restricted shell injects a network-deny proxy and returns `WinError 10061`.
Use the scoped approval path in `docs/LIVE_SOURCES.md`, never remove that proxy.
This interactive verification does not prove unattended scheduled approval.

The saved parent model is GPT-6.1 Sol at medium effort. Council startup now
uses a separate ephemeral CLI process, `agents.enabled=false`, and both
generations of subagent feature-disable switches in addition to the tool/code
hosts. Earlier December 1 probes confused wrapper labels with executable tools
and remain saved as failures. Probe V2 passed at 21:53:36 Astana after verifying
the runtime denied a synthetic read, zero tool events and an unchanged canary.
A successful fresh same-day, policy-matched probe remains mandatory before
research. Preserve all failed/legacy probes and use separate successors.
The parent retrieves originals and supplies the public source receipts to
workers. Calendar/watchlist/portfolio monitoring can publish verified partial
outputs when reviewer isolation is blocked.

[Codex scheduled tasks](https://learn.chatgpt.com/docs/automations?surface=app) · [Codex custom agents and inherited tools](https://learn.chatgpt.com/docs/agent-configuration/subagents)
