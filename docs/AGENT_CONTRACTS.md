# Luna catalyst research

The parent verifies the official calendar and original schedule notices before dispatch. Python sets the qualifying price observations. Each qualifying listing receives its own GPT-6 Luna low research-planning job, then an independent evidence review. The synthesis job reviews connections across the full qualifying set. The signed-in ephemeral launcher allows up to three concurrent jobs at Standard speed. Run `probe` and require a same-day passing synthetic canary, matching launcher policy and model, before any research. Raw answers, launcher receipts and failed attempts are saved. A malformed answer may have one successor. An unauthorized tool event or launcher/model failure blocks that job.

The workers request and refine public searches. The parent executes the queries through live web access. A worker receives only its public data, vetted source summaries and receipts. It gets no private files, account data, old watchlist profiles, broker data, connected apps, local files, shell or direct browsing. Use `tool_calls:[]` and `searches:[]` in worker responses. The saved search log records the actual parent searches. If the workers are unavailable, the parent researches each qualifying name with the same evidence checks and labels its own assessments.

For each name, search the exact KASE code and legal issuer, recent KASE notices and company disclosures, home-exchange/regulator filings, corporate actions, fund or underlying announcements and relevant industry, FX, rate or commodity news. Use peer prices and contradictory evidence where possible. Corporate and sovereign bond findings should check issue terms, liquidity, credit news and the yield curve. Foreign and cross-listed moves should match KASE's actual session hours and currency. A news story between runs can follow the actual last traded move. A related story may explain the next session without explaining this one.

Use these fields when handing off the checked evidence.

```json
{
  "sources": [
    {
      "id": "S1",
      "keys": ["shares/EXAMPLE@TQBR"],
      "kind": "issuer",
      "url": "https://example.com/investor-release",
      "title": "Public source title",
      "fact": "Verified public fact and how it relates to the affected listing.",
      "upstream": "Issuer and filing or announcement ID",
      "published_at": "2026-12-07T12:15:00+05:00",
      "retrieved_at": "2026-12-08T08:04:00+05:00"
    }
  ],
  "searches": [
    {"key": "shares/EXAMPLE@TQBR", "query": "EXAMPLE 7 December issuer KASE",
     "source_ids": ["S1"], "gap": null}
  ]
}
```

Use `exchange`, `issuer`, `regulator`, `official_market` or `independent_press` as the source kind. Use only opened, checked public originals or independent reporting. Verify issuer-controlled domains against a KASE disclosure or official directory. Deduplicate syndicated copies against the same upstream event. Preserve dates of untimed items in the fact, with `published_at: null`. Record null/empty search results and blockers. Include enough timing detail to distinguish before the price move, during the move and after the move.

Confidence should describe the evidence for a price connection. A **documented** catalyst needs a timed primary source within the price window and a clear link supported by the trading chronology. **Plausible** covers incomplete attribution, such as corroborated shared sector news with uncertain market transmission. **Mechanical** covers evidenced changes such as a split or quote convention change. Use **unresolved** for unexplained or unsupported moves and identify the missing evidence. Workers and parent provide specific counterevidence or a discriminating check.

The optional parent analysis JSON contains `assessments` objects with `key, confidence, finding, counterevidence, source_ids`, and `connections` objects with `keys, confidence, mechanism, counterevidence, source_ids`. Use `documented` or `plausible` for a connection. Each affected instrument must be supported by checked evidence. Keep parent assessments and Luna originals separately.
