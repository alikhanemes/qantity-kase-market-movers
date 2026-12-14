"""Public-packet council. No model API, private reviewer inputs or order actions.

Three analyst batches cover the full watchlist, then three checkers, independent
guards/outsider and a final council. Reviewers use a verified tool-free,
signed-in ephemeral CLI process; desktop children are never a fallback.
"""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .common import digest, now, parse_time, read_json, stamp, write_json
from .learning import append_hypotheses
from .isolated import load_probe
from .workflow import GUARDS, MODELS, listing_groups

FORBIDDEN = {"portfolio", "holdings", "purchase_price", "purchase_price_per_share", "cash", "balances", "open_orders", "fills", "profile", "profile_text", "profile_path", "rank", "score"}


def assert_public(value):
    if isinstance(value, dict):
        bad = FORBIDDEN.intersection(value)
        if bad:
            raise ValueError("Private/non-public packet keys: " + ", ".join(sorted(bad)))
        for child in value.values():
            assert_public(child)
    elif isinstance(value, list):
        for child in value:
            assert_public(child)


def overnight_news(run, cutoff, tickers):
    """Accept only parent-verified, allowlisted public facts from this window."""
    path = run / "inputs/overnight_news.json"
    if not path.exists():
        return [], "Parent overnight web review missing."
    try:
        packet = read_json(path)
        checked_at = parse_time(packet["checked_at"])
        if packet.get("cutoff") != cutoff.isoformat() or checked_at < cutoff:
            raise ValueError("Review cutoff or check time does not match this run")
        entries = packet["items"]
        if not isinstance(entries, list):
            raise ValueError("Expected an array of source items")
    except (ValueError, TypeError, AttributeError, KeyError):
        return [], "Parent overnight web review was invalid."

    rules = read_json(run / "inputs/rules.json", {})
    hosts = rules.get("overnight_news_allowed_hosts", [])
    start = cutoff - timedelta(days=1)
    accepted = []
    for entry in entries:
        try:
            if not isinstance(entry, dict):
                continue
            title, summary, url = (entry[key] for key in ("title", "summary", "source_url"))
            if not all(isinstance(value, str) and value.strip() for value in (title, summary, url)):
                continue
            source = urlsplit(url)
            host = source.hostname or ""
            if (source.scheme != "https" or source.username is not None or source.port not in (None, 443)
                    or not any(host == allowed or host.endswith("." + allowed) for allowed in hosts)):
                continue
            published, retrieved = (parse_time(entry[key]) for key in ("published_at", "retrieved_at"))
            names = entry["tickers"]
            if (not start < published <= cutoff or not cutoff <= retrieved <= checked_at
                    or not isinstance(names, list) or not names or any(name not in tickers for name in names)):
                continue
        except (ValueError, TypeError, AttributeError, KeyError):
            continue
        accepted.append({"title": title.strip()[:240], "body": summary.strip()[:1000], "source_url": url,
                         "published_at": published.astimezone(cutoff.tzinfo).isoformat(),
                         "retrieved_at": retrieved.isoformat(), "tickers": names})
    rejected = len(entries) - len(accepted)
    coverage = f"Parent overnight web review checked {packet['checked_at']}; {rejected} source items excluded."
    if not accepted or packet.get("incomplete") is True:
        coverage += " No eligible items or incomplete source coverage."
    return accepted, coverage


def public_evidence(run):
    """Build from explicit public fields, never redact a private snapshot."""
    watch = read_json(run / "inputs/watchlist.json")
    market = read_json(run / "inputs/market.json", {})
    features = read_json(run / "inputs/features.json", {})
    cutoff = parse_time(read_json(run / "state.json")["cutoff"])
    source = read_json(run / "inputs/parent_notice_candidates.json", {})
    news = source.get("notices", [])
    # Reuse the saved original full feed, not only the earlier preflight's
    # suspension/title filter. No new retrieval or private source is introduced.
    raw_pages = sorted((run / 'raw/parent_notices').glob('news_page_*.json'))
    if raw_pages:
        from .data import ASTANA, timestamp
        from .research import html_text
        news = []
        for path in raw_pages:
            page = read_json(path)
            for row in page['payload']['results']:
                value = str(row.get('create_datetime', ''))
                publication = timestamp(value, ASTANA) if len(value) >= 16 else None
                if publication is None:
                    continue
                if publication <= cutoff:
                    news.append({'title': html_text(str(row.get('subject', ''))),
                                 'body': html_text(str(row.get('body', ''))),
                                 'published_at': publication.astimezone(cutoff.tzinfo).isoformat(),
                                 'retrieved_at': page.get('retrieved_at'),
                                 'source_url': f"https://kase.kz/en/information/news/show/{row['id']}"})
    snapshot = read_json(run / "monitoring/snapshot.json", {})
    disclosure_coverage = snapshot.get("disclosure_coverage", {}) if snapshot.get("cutoff") == cutoff.isoformat() else {}
    if disclosure_coverage.get("retrieved_at"):
        news.extend(dict(item, retrieved_at=disclosure_coverage["retrieved_at"]) for item in snapshot.get("disclosures", []))
    news.sort(key=lambda n: parse_time(n['published_at']), reverse=True)
    overnight, overnight_coverage = overnight_news(run, cutoff, {item["ticker"] for item in watch})
    overnight.sort(key=lambda n: parse_time(n["published_at"]), reverse=True)
    kase_coverage = "Selected original KASE notices."
    if not disclosure_coverage.get("retrieved_at") or disclosure_coverage.get("gaps"):
        kase_coverage += " Fresh KASE disclosure feed unavailable or incomplete."
    scope = read_json(run / "preflight.json", {}).get("instrument_status", {})
    result = {}
    for item in sorted(watch, key=lambda w: w["ticker"]):
        t = item["ticker"]
        bars = [b for b in market.get(t, {}).get("bars", []) if b.get("date", "9999") < cutoff.date().isoformat()]
        points = [[b.get(k) for k in ("date", "open", "high", "low", "close", "turnover_kzt")] for b in bars[-6:]]
        kase_items = {}
        for n in news:
            if "KASE Index" in n.get("title", "") or parse_time(n["published_at"]) > cutoff:
                continue
            if t in n.get("tickers", []) or re.search(r"(?<![A-Za-z0-9_])" + re.escape(t) + r"(?![A-Za-z0-9_])", n.get("title", "") + " " + n.get("body", "")):
                kase_items.setdefault(n["source_url"], n)
        matched = list(kase_items.values())[:2]
        existing_urls = {n["source_url"] for n in matched}
        web_items = {}
        for n in overnight:
            if t in n["tickers"] and n["source_url"] not in existing_urls:
                web_items.setdefault(n["source_url"], n)
        matched.extend(list(web_items.values())[:3])
        matched.sort(key=lambda n: parse_time(n["published_at"]), reverse=True)
        fkeys = ("last_price", "last_date", "return_1_pct", "return_5_pct", "return_20_pct", "median_turnover_kzt_20", "latest_turnover_kzt", "latest_volume_shares", "latest_trade_count", "realized_volatility_daily_pct", "gaps", "stale")
        result[t] = {
            "identity": {k: item.get(k) for k in ("ticker", "issuer", "market", "currency")},
            "features": {k: features.get(t, {}).get(k) for k in fkeys},
            "history_columns": ["session_date", "open", "high", "low", "last", "turnover_KZT"],
            "history": points,
            "price_source_url": (bars[-1].get("source_url") if bars else None),
            "price_retrieved_at": (bars[-1].get("retrieved_at") if bars else None),
            "price_time_precision": "session_date; exact transaction time unavailable",
            "news": [{k: n.get(k) for k in ("title", "published_at", "retrieved_at", "source_url")} | {"body": n.get("body", "")[:2000]} for n in matched],
            "news_coverage": f"{kase_coverage} {overnight_coverage}",
            "scope": scope.get(t, {"status": "unverified"}),
        }
        lookback = bars[-21:]
        highs = [b["high"] for b in lookback if b.get("high") is not None]
        lows = [b["low"] for b in lookback if b.get("low") is not None]
        closes = [b["close"] for b in lookback if b.get("close") is not None]
        result[t]["lookback_21"] = {"sessions": len(lookback), "highest": max(highs) if highs else None,
                                   "lowest": min(lows) if lows else None, "mean_close": sum(closes)/len(closes) if closes else None}
    assert_public(result)
    return result


class Council:
    def __init__(self, run):
        self.run = Path(run)
        self.folder = self.run / "council_v2"
        self.state = read_json(self.folder / "state.json")
        if self.state is None:
            raise ValueError("Run council-start first")
        self.evidence = read_json(self.folder / "public_evidence.json")

    @classmethod
    def start(cls, run, parent_searches=0, cap=3):
        run = Path(run)
        if (run / "council_v2/state.json").exists():
            return cls(run)
        legacy = read_json(run / "state.json", {})
        if legacy.get("fixture"):
            raise ValueError("Live council cannot reuse synthetic evidence")
        calendar = read_json(run / "inputs/calendar_raw.json", {})
        row = next((r for r in calendar.get("rows", []) if r["date0"] == run.name), None)
        if not row or not row["is_work"]:
            raise ValueError("Official calendar closed/unknown; no council jobs")
        preflight = read_json(run / "preflight.json", {})
        if preflight.get("status") != "open" or not preflight.get("notice_review"):
            raise ValueError("Parent original-notice review is required before council jobs")
        if not load_probe(run).get('passed'):
            raise ValueError('Verified isolated CLI probe required; no desktop/prompt-only fallback')
        evidence = public_evidence(run)
        watch = read_json(run / "inputs/watchlist.json")
        if len(evidence) < 3 or len(evidence) != len(watch):
            raise ValueError("Expected one public listing record for each frozen watchlist ticker")
        folder = run / "council_v2"
        configuration = read_json(run.parents[1] / 'config/council.json', {})
        if set(configuration.get('models', {})) != set(MODELS):
            raise ValueError('Complete active council model configuration required; no model fallback')
        write_json(folder / "public_evidence.json", evidence, immutable=True)
        rules = read_json(run / "inputs/rules.json", {})
        state = {"version": 2, "day": run.name, "cutoff": legacy["cutoff"], "started_at": stamp(),
                 "original_started_at": legacy["started_at"], "status": "running", "completed_at": None,
                 "execution_mode": "public_packet_only", "technical_isolation": True,
                 "authorization": "User authorized council structural redesign on 2026-12-01; no orders or protected-input changes.",
                 "cap": max(1, min(3, cap)), "jobs": {}, "search_limit": rules.get("search_budget", 48),
                 "legacy_reserved": legacy.get("search_reserved", 0), "parent_searches": parent_searches,
                 "new_reserved": 0, "max_elapsed_minutes": rules.get("max_elapsed_minutes", 45),
                 "models": configuration['models'],
                 "note": "Legacy jobs/results/budgets retained. New batch jobs supersede legacy dispatch, not original evidence. No tool calls permitted in review jobs."}
        if state["legacy_reserved"] + parent_searches > state["search_limit"]:
            raise ValueError("Existing search commitments exceed limit")
        write_json(folder / "state.json", state, immutable=True)
        council = cls(run)
        for n, group in enumerate(listing_groups(evidence)):
            council.add(f"analyst_{n+1}", "worker", "analyst", {"tickers": group, "evidence": {t: evidence[t] for t in group}})
        return council

    def save(self):
        write_json(self.folder / "state.json", self.state)

    def isolation_attestation(self):
        probe = load_probe(self.run)
        receipt = probe.get('receipt', {})
        return {'passed': probe.get('passed', False), 'checked_at': probe.get('checked_at'),
                'synthetic_canary_revealed': probe.get('synthetic_canary_revealed', False),
                'tool_event_count': receipt.get('tool_event_count', 0),
                'disabled_features': receipt.get('disabled_features', []),
                'agents_enabled': receipt.get('agents_enabled'),
                'code_host_disabled_confirmed': receipt.get('code_host_disabled_confirmed', False),
                'auth_method': receipt.get('auth_method', 'chatgpt'),
                'service_tier': receipt.get('service_tier_requested', 'default')}

    def guard_evidence(self, role):
        if role == 'price_guard':
            return {t: {k: v for k, v in record.items() if k not in ('news', 'news_coverage')} for t, record in self.evidence.items()}
        return self.evidence

    def execution_policy(self):
        """Only public execution terms; never expose private sizing inputs."""
        rules = read_json(self.run / 'inputs/rules.json', {})
        eligible = {}
        for ticker, evidence in self.evidence.items():
            currency = evidence['identity'].get('currency')
            fee = rules.get('fees', {}).get(currency)
            lot = rules.get('lot_sizes', {}).get(ticker)
            if (evidence.get('scope', {}).get('status') != 'open' or not isinstance(fee, dict)
                    or not isinstance(lot, int) or isinstance(lot, bool) or lot <= 0
                    or rules.get('slippage_bps') is None):
                continue
            try:
                if (not 0 <= float(fee['fee_rate']) <= 1 or float(fee['minimum_fee']) < 0
                        or not fee.get('source_url') or parse_time(fee['source_time']) > parse_time(self.state['cutoff'])):
                    continue
            except (KeyError, ValueError, TypeError):
                continue
            eligible[ticker] = {'currency': currency, 'lot_size': lot, 'fee_rate': fee['fee_rate'],
                                'minimum_fee': fee['minimum_fee'], 'cost_source_url': fee['source_url'],
                                'cost_source_time': fee['source_time'], 'estimated_slippage_bps': rules['slippage_bps'],
                                'max_spread_bps': rules.get('max_spread_bps'), 'max_participation': rules.get('max_participation'),
                                'price_cap': rules.get('price_caps', {}).get(currency)}
        return {'eligible_terms': eligible, 'max_proposals': min(3, rules.get('max_orders', 3)),
                'instruction': 'No eligible terms => proposals:[]. Eligible terms permit conditional public candidate quantities only; private holdings, commitments and affordability are checked separately by Python. No real orders.'}

    def flag_snapshot(self, flags=None):
        if flags is not None:
            path = self.folder / 'flags.json'
            if path.exists() and read_json(path) != flags:
                path = self.folder / 'flag_snapshots' / (digest(flags) + '.json')
            write_json(path, flags, immutable=True)
            self.state['active_flags_file'] = path.relative_to(self.folder).as_posix()
            self.save()
        return read_json(self.folder / self.state.get('active_flags_file', 'flags.json'), [])

    def outsider_reviews(self):
        reviews = self.results('outsider')
        completion = self.results('outsider_completion').get('outsider_completion')
        if completion:
            reviews['outsider_first'] = completion
        return reviews

    def add(self, jid, role, phase, payload):
        canonical = None
        while jid in self.state["jobs"]:
            old = self.state['jobs'][jid]
            if not old.get('replacement_pending'):
                if old.get('superseded_by'):
                    jid = old['superseded_by']
                    continue
                return
            canonical = old.get('canonical_id', jid)
            old.pop('replacement_pending')
            jid = old['superseded_by']
            break
        assert_public(payload)
        model, effort = self.state['models'][role]
        packet = dict(payload, job_id=jid, phase=phase, cutoff=self.state["cutoff"], fixture=False,
                      isolation_attestation=self.isolation_attestation(),
                      mode="public_packet_only", tool_policy="No tools. Isolated ephemeral CLI has tool/code hosts, shell, integrations and memory disabled at startup. Analyze only supplied public evidence. Never use an unrestricted desktop child fallback. Return tool_calls:[] and searches:[].",
                      timestamp_policy="News uses published_at. Daily-price facts use source_session_date with no invented intraday time. Missing exact time is a gap, not an invented timestamp.")
        if role in GUARDS:
            packet['execution_policy'] = self.execution_policy()
        assert_public(packet)
        write_json(self.folder / "packets" / (jid + ".json"), packet, immutable=True)
        self.state["jobs"][jid] = {"phase": phase, "role": role, "model": model, "effort": effort,
                                   "status": "pending", "search_budget": 0, "created_at": stamp(), "packet_sha256": digest(packet)}
        if canonical:
            self.state['jobs'][jid]['canonical_id'] = canonical
        self.save()

    def results(self, phase):
        return {job.get('canonical_id', jid): read_json(self.folder / "results" / (jid + ".json")) for jid, job in self.state["jobs"].items()
                if job["phase"] == phase and not job.get('superseded_by') and job["status"] in ("complete", "partial")}

    def settled(self, phase):
        jobs = [j for j in self.state["jobs"].values() if j["phase"] == phase and not j.get('superseded_by')]
        return bool(jobs) and all(j["status"] != "pending" for j in jobs)

    def reconfigure(self, configuration):
        """Explicit model migration of blocked jobs; originals never replaced."""
        config = read_json(configuration)
        models = config['models']
        if set(models) != set(MODELS):
            raise ValueError('Explicit model configuration must cover all roles')
        previous_migration = read_json(self.folder / 'model_migration.json')
        if previous_migration and self.state.get('models') == models:
            return previous_migration['replacements']
        replacements = []
        for jid, job in list(self.state['jobs'].items()):
            if job['status'] != 'blocked' or job.get('superseded_by'):
                continue
            model, effort = models[job['role']]
            if (job['model'], job['effort']) == (model, effort):
                continue
            new_id = jid + '_r2'
            if job['phase'] == 'council':
                # The old council packet may contain missing/failed peers.
                # Build its replacement only after fresh first passes and
                # outsider are saved, using those newly accepted originals.
                job.update(superseded_by=new_id, replacement_pending=True)
                replacements.append({'original':jid,'replacement':new_id,'model':model,'effort':effort,'deferred_until_independent_reviews':True})
                continue
            packet = read_json(self.folder / 'packets' / (jid + '.json'))
            payload = {k: v for k, v in packet.items() if k not in ('job_id', 'phase', 'cutoff', 'fixture', 'mode', 'tool_policy', 'timestamp_policy')}
            self.state['models'] = models
            self.add(new_id, job['role'], job['phase'], payload)
            self.state['jobs'][new_id]['canonical_id'] = job.get('canonical_id', jid)
            self.state['jobs'][new_id]['supersedes'] = jid
            job['superseded_by'] = new_id
            replacements.append({'original': jid, 'replacement': new_id, 'model': model, 'effort': effort})
        self.state['models'] = models
        self.state['status'] = 'running'
        self.state['completed_at'] = None
        write_json(self.folder / 'model_migration.json', {'at': stamp(), 'authorization': config['authorization'], 'replacements': replacements,
                   'preserved_original_timer': self.state['original_started_at'], 'legacy_reserved': self.state['legacy_reserved'], 'parent_searches': self.state['parent_searches']}, immutable=True)
        self.save()
        return replacements

    def cards(self):
        found = {card["ticker"]: card for r in self.results("analyst").values() for card in r["cards"]}
        return {t: found.get(t, {"ticker": t, "assessment": "data_missing", "thesis": "Analyst unavailable; no view inferred.", "facts": [], "hypotheses": [], "contrary_evidence": [], "gaps": ["Analyst did not complete"]}) for t in self.evidence}

    def recover_contract(self, jid, attempt):
        """Recover an unaccepted successful launch using a deterministic adapter."""
        from .council_runner import normalize_response
        old = self.state['jobs'][jid]
        if old['status'] != 'blocked' or old.get('superseded_by'):
            raise ValueError('Only an unreplaced blocked contract result can be recovered')
        folder = self.folder / 'launches' / jid / str(attempt)
        receipt = read_json(folder / 'launch_receipt.json', {})
        if receipt.get('returncode') != 0 or receipt.get('tool_event_count') != 0:
            raise ValueError('Cannot recover a failed or tool-using launch')
        raw = (folder / 'response.txt').read_text(encoding='utf-8').removeprefix('```json').removesuffix('```').strip()
        normalized = normalize_response(json.loads(raw))
        new_id = jid + '_contract'
        original_packet = read_json(self.folder / 'packets' / (jid + '.json'))
        self.add(new_id, old['role'], old['phase'], {k: v for k, v in original_packet.items() if k not in
                 ('job_id', 'phase', 'cutoff', 'fixture', 'mode', 'tool_policy', 'timestamp_policy', 'isolation_attestation', 'execution_policy')})
        normalized['job_id'] = new_id
        normalized['administrative_adapter'] = {'source_job': jid, 'source_attempt': attempt,
                                               'change': 'Rich ordered list converted to exact ticker strings; order and reasoning retained.',
                                               'new_model_calls': 0, 'recorded_at': stamp()}
        self.validate(new_id, normalized)
        self.state['jobs'][new_id].update(canonical_id=old.get('canonical_id', jid), supersedes=jid)
        old['superseded_by'] = new_id
        self.ingest(new_id, normalized)
        return new_id

    def reconvene_contract_addendum(self):
        """One bounded council addendum after a recovered independent review."""
        if self.state.get('contract_addendum'):
            return
        if not self.settled('council') or not any(j.get('supersedes') and j['phase'] == 'reassess' for j in self.state['jobs'].values()):
            raise ValueError('Saved final council and a recovered independent review are required')
        for jid, job in list(self.state['jobs'].items()):
            if job['phase'] == 'council' and not job.get('superseded_by'):
                job.update(superseded_by=jid + '_contract_addendum', replacement_pending=True)
        self.state.update(contract_addendum={'at': stamp(), 'reason': 'Include structurally recovered independent first-pass evidence; no factual or opinion rewrite.'},
                          status='running', completed_at=None)
        self.save()

    def validate(self, jid, result):
        job = self.state["jobs"].get(jid)
        if not job or not isinstance(result, dict) or result.get("job_id") != jid:
            raise ValueError("Unknown/mismatched council job")
        if result.get("fixture", False) or result.get("status") not in ("complete", "partial", "blocked"):
            raise ValueError("Invalid live result status")
        if result.get("tool_calls") != [] or result.get("searches") != []:
            raise ValueError("Public-packet review forbids tool calls/searches")
        if result["status"] == "blocked":
            if not result.get("gaps"):
                raise ValueError("Blocked result needs a reason")
            return
        assert_public(result)
        phase = job["phase"]
        packet = read_json(self.folder / "packets" / (jid + ".json"))
        if phase == "analyst":
            if sorted(c["ticker"] for c in result.get("cards", [])) != sorted(packet["tickers"]):
                raise ValueError("Analyst must cover exactly its assigned tickers")
            for card in result["cards"]:
                for key in ("assessment", "thesis", "facts", "hypotheses", "contrary_evidence", "gaps"):
                    if key not in card:
                        raise ValueError("Missing analyst card field: " + key)
                for fact in card["facts"]:
                    if not fact.get("source_url"):
                        raise ValueError("Fact requires original source")
                    evidence = self.evidence[card['ticker']]
                    urls = {evidence.get('price_source_url')} | {n['source_url'] for n in evidence.get('news', [])}
                    if fact['source_url'] not in urls:
                        raise ValueError('Fact cites a source outside supplied evidence')
                    time = fact.get("source_time")
                    date = fact.get("source_session_date")
                    if time:
                        if parse_time(time) > parse_time(self.state["cutoff"]):
                            raise ValueError("Post-cutoff fact")
                    elif not date or date >= self.state["day"]:
                        raise ValueError("Fact requires pre-cutoff source date/time")
        elif phase == "checker":
            if sorted(result.get("coverage", [])) != sorted(packet["tickers"]) or "flags" not in result:
                raise ValueError("Checker must cover exactly its assigned tickers and return flags")
            for flag in result["flags"]:
                if flag.get("ticker") not in packet["tickers"] or not flag.get("id", "").startswith(jid + "-"):
                    raise ValueError("Checker flag outside assigned group")
                if not all(k in flag for k in ("claim", "reason", "material", "source_to_consult")):
                    raise ValueError("Incomplete checker flag")
        elif phase in ("first_pass", "reassess"):
            if sorted(p["ticker"] for p in result.get("positions", [])) != sorted(self.evidence):
                raise ValueError("Guard must cover every frozen watchlist ticker")
            if "ordered_watchlist" not in result or "proposals" not in result or "gaps" not in result:
                raise ValueError("Guard result lacks ordered watchlist/proposals/gaps")
        elif phase in ("outsider", "outsider_completion"):
            if not all(k in result for k in ("shortlist", "overlooked", "avoid_reasons")):
                raise ValueError("Outsider fields missing")
        elif phase == "verify":
            if result.get("resolution") not in ("confirmed", "corrected", "unresolved") or result.get("flag_id") != packet["flag"]["id"]:
                raise ValueError("Invalid verification")
            if not set(result.get('affected_reviewers', [])).issubset(GUARDS):
                raise ValueError('Unknown affected reviewer')
        elif phase == "challenge":
            if result.get("verdict") not in ("accepted", "rejected", "unresolved") or result.get("flag_id") != packet["flag"]["id"]:
                raise ValueError("Invalid independent challenge")
        elif phase == "council":
            if not all(k in result for k in ("ordered_watchlist", "proposals", "disagreements")):
                raise ValueError("Council fields missing")
        for ticker in result.get("ordered_watchlist", []) + result.get("shortlist", []):
            if ticker not in self.evidence:
                raise ValueError("Unknown shortlist ticker")
        for key in ('ordered_watchlist', 'shortlist'):
            values = result.get(key, [])
            if len(values) > 3 or len(set(values)) != len(values):
                raise ValueError('Shortlist must contain at most three distinct tickers')
        for proposal in result.get('proposals', []):
            terms = packet.get('execution_policy', {}).get('eligible_terms', {}).get(proposal.get('ticker'))
            if not terms:
                raise ValueError('Proposal lacks verified public execution terms')
            for field in ('currency', 'lot_size', 'fee_rate', 'minimum_fee', 'estimated_slippage_bps'):
                if proposal.get(field) != terms[field]:
                    raise ValueError('Proposal changes supplied execution term: ' + field)
            for field in ('trigger_price', 'stop_price', 'target_price', 'holding_sessions', 'lookback_sessions', 'quantity', 'limit_price'):
                value = proposal.get(field)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not __import__('math').isfinite(value) or value <= 0:
                    raise ValueError('Proposal needs positive numeric ' + field)
            for field in ('when', 'entry_rule', 'trigger', 'invalidation', 'holding_period', 'source_refs', 'start_date', 'end_date'):
                if not proposal.get(field):
                    raise ValueError('Proposal missing test/cancellation field: ' + field)

    def ingest(self, jid, result):
        self.validate(jid, result)
        raw = dict(result)
        write_json(self.folder / "results" / (jid + ".json"), raw, immutable=True)
        job = self.state["jobs"][jid]
        job.update(status=result["status"], received_at=stamp())
        self.save()
        if job["phase"] == "analyst" and result["status"] != "blocked":
            for card in result["cards"]:
                write_json(self.folder / "cards" / (card["ticker"] + ".json"), card, immutable=True)

    def next(self):
        # Recover interrupted state commits from immutable, validated results.
        for jid, job in self.state["jobs"].items():
            result = read_json(self.folder / "results" / (jid + ".json"))
            if result is not None and job["status"] == "pending":
                self.validate(jid, result)
                job.update(status=result["status"], received_at=stamp())
        if self.state["status"] in ("complete", "partial"):
            return []
        if (now() - parse_time(self.state["original_started_at"])).total_seconds() > self.state["max_elapsed_minutes"] * 60:
            self.state.update(status="partial", stop_reason="Original run elapsed budget reached; no timer reset")
            self.save()
            return []
        if self.settled("analyst"):
            cards = self.cards()
            for n, tickers in enumerate(listing_groups(self.evidence)):
                self.add(f"checker_{n+1}", "checker", "checker", {"tickers": tickers, "cards": [cards[t] for t in tickers], "evidence": {t: self.evidence[t] for t in tickers}})
            # Independently freeze first passes before sharing peer views/cards.
            for role in GUARDS:
                evidence = self.guard_evidence(role)
                self.add(role + "_first", role, "first_pass", {"evidence": evidence, "mandate": {"broker_guard": "Original issuer fundamentals and supplied authorized broker evidence. No broker source means no broker endorsement; use issuer evidence or abstain.", "strategist_guard": "Public catalysts, regime/risk scenarios and contrary evidence; do not invent institutional views or use peers' rankings.", "price_guard": "KASE history only; reproducible price/liquidity hypotheses."}[role]})
            self.add("outsider_first", "outsider", "outsider", {"evidence": self.evidence, "mandate": "Independent public shortlist and strongest avoid reasons. No other reviewers or internal selections."})
        if self.settled("checker") and self.settled("first_pass") and self.settled("outsider"):
            # A missing operational receipt in an accepted early packet is an
            # addendum, never permission to overwrite or rerun that result.
            outsider = self.results('outsider').get('outsider_first', {})
            if not outsider.get('shortlist') and 'canary' in json.dumps(outsider).lower():
                self.add('outsider_completion', 'outsider', 'outsider_completion', {'evidence': self.evidence,
                         'task': 'Operational addendum: successful isolation attestation is now supplied. Complete your independent public review. No peer opinions or private data are supplied; do not infer an adverse investment view from the previous missing receipt.'})
            for role, original in ((r, self.results('first_pass').get(r + '_first', {})) for r in GUARDS):
                if not original.get('ordered_watchlist') and 'canary' in json.dumps(original).lower():
                    self.add(role + '_operational_reassess', role, 'reassess', {'original': original, 'evidence': self.guard_evidence(role),
                             'task': 'Operational addendum: successful isolation attestation is supplied. Complete the public research previously withheld solely for the missing receipt. Preserve the saved original. Prior-session prices have source session dates; retrieval after cutoff is disclosed and must never be backdated. Missing scope/cost data blocks orders, not public watch/avoid reasoning.'})
            flags = [f for r in self.results("checker").values() for f in r["flags"]]
            self.flag_snapshot(flags)
            for f in flags:
                if f["material"]:
                    self.add("verify_" + f["id"], "checker", "verify", {"flag": f, "evidence": self.evidence[f["ticker"]], "original_card": self.cards()[f["ticker"]]})
            verify_jobs = [j for j in self.state["jobs"].values() if j["phase"] == "verify"]
            if not verify_jobs or self.settled("verify"):
                for result in self.results("verify").values():
                    if result["resolution"] == "corrected":
                        f = next(f for f in flags if f["id"] == result["flag_id"])
                        self.add("challenge_" + f["id"], "checker", "challenge", {"flag": f, "correction": result, "evidence": self.evidence[f["ticker"]]})
                challenges = [j for j in self.state["jobs"].values() if j["phase"] == "challenge"]
                if not challenges or self.settled("challenge"):
                    affected = {role for r in self.results('verify').values() if r['resolution'] == 'corrected'
                                for role in r.get('affected_reviewers', [])}
                    for role in sorted(affected):
                        original = self.results('first_pass').get(role + '_first')
                        if original:
                            self.add(role + '_reassess', role, 'reassess', {'original': original,
                                     'corrections': self.results('verify'), 'challenges': self.results('challenge'),
                                     'evidence': self.guard_evidence(role), 'task': 'Reassess only materially affected hypotheses; retain all original positions.'})
                    reassess = [j for j in self.state['jobs'].values() if j['phase'] == 'reassess']
                    outsider_pending = any(j['phase'] == 'outsider_completion' and j['status'] == 'pending' for j in self.state['jobs'].values())
                    if (reassess and not self.settled('reassess')) or outsider_pending:
                        self.save()
                        return [{"job_id": jid, **job, "packet": str(self.folder / 'packets' / (jid + '.json'))}
                                for jid, job in self.state['jobs'].items() if job['status'] == 'pending'][:self.state['cap']]
                    reviews = self.results("first_pass")
                    for jid, result in self.results('reassess').items():
                        role = self.state['jobs'][result['job_id']]['role']
                        reviews[role + '_first'] = result
                    for role in GUARDS:
                        self.add(role + "_council", role, "council", {"opening_reviews": reviews, "outsider": self.outsider_reviews(),
                                 "flags": flags, "verifications": self.results("verify"), "challenges": self.results("challenge"),
                                 "task": "Compare saved independent views and outsider challenge. Return your own ordered_watchlist (max three), proposals and disagreements. Missing execution terms => proposals:[]; research watchlists may still differ. No private information is supplied."})
        if self.settled("council"):
            self.state["status"] = "ready_to_assemble"
        self.save()
        return [{"job_id": jid, **job, "packet": str(self.folder / "packets" / (jid + ".json"))}
                for jid, job in self.state["jobs"].items() if job["status"] == "pending"][:self.state["cap"]]

    def assemble(self):
        final = self.results("council")
        complete = self.settled("council") and len(final) == 3 and len(self.results('first_pass')) == 3 and len(self.results('outsider')) == 1 and len(self.results('checker')) == 3 and len(self.results('analyst')) == 3
        # Research output does not authorize or synthesize execution proposals.
        # Numeric, unanimously identical proposals may use the existing private
        # sizing engine only after all factual and instrument gates clear.
        orders = []
        sizing = None
        disagreements = [d for r in final.values() for d in r.get("disagreements", [])]
        if complete:
            sequences = [r.get("proposals", []) for r in final.values()]
            normalized = [[{k: v for k, v in p.items() if k not in ("reason", "guard", "source_refs")} for p in seq] for seq in sequences]
            if normalized[0] and all(s == normalized[0] for s in normalized[1:]):
                from .portfolio import size_council
                proposals = [dict(p, agreed=True) for p in sequences[0]]
                scope = read_json(self.run / "preflight.json", {}).get("instrument_status", {})
                blocked = {t for t in self.evidence if scope.get(t, {}).get("status") != "open"}
                verified = {r['flag_id']: r for r in self.results('verify').values()}
                challenged = {r['flag_id']: r for r in self.results('challenge').values()}
                unresolved = {f['ticker'] for f in self.flag_snapshot() if f['material'] and
                              (verified.get(f['id'], {}).get('resolution') not in ('confirmed', 'corrected') or
                               (verified.get(f['id'], {}).get('resolution') == 'corrected' and challenged.get(f['id'], {}).get('verdict') != 'accepted'))}
                features = read_json(self.run / "inputs/features.json", {})
                sizing = size_council(proposals, read_json(self.run / "inputs/portfolio.json"), read_json(self.run / "inputs/rules.json"), blocked | unresolved, features)
                orders = sizing.get("orders", [])
            elif any(normalized):
                disagreements.append("Execution terms/allocation sequence are not unanimously identical; no order list.")
        result = {"completed_at": stamp(), "complete": complete, "execution_mode": "public_packet_only", "technical_isolation": True,
                  "ordered_watchlists": {jid: r["ordered_watchlist"] for jid, r in final.items()}, "orders": orders,
                  "disagreements": disagreements, "budget": {k: self.state[k] for k in ("legacy_reserved", "parent_searches", "new_reserved", "search_limit")}}
        if sizing is not None:
            write_json(self.folder / 'private_execution_checks.json', sizing)
        write_json(self.folder / "council.json", result)
        append_hypotheses(self.run, orders, parse_time(self.state["cutoff"]), now())
        lines = [f"# QAntity public-evidence council — {self.state['day']}", "", "**No opening orders.**" if not orders else "Conditional advisory order proposals; user alone decides.", "",
                 f"Cutoff {self.state['cutoff']}; council started {self.state['started_at']}; published {result['completed_at']}. Late relative to cutoff; no backdated pre-open claim.",
                 "", "Reviewers used the verified signed-in ephemeral CLI with tool/code hosts, shell and integrations disabled at startup and read-only sandboxing. Public packets contain no private portfolio data; Python applies private execution checks afterward. Launcher event logs are saved for every review.", ""]
        facts = read_json(self.run / 'source_facts.json', [])
        context = next((f for f in facts if 'KASE Index' in f.get('claim', '') and f.get('cutoff_eligible')), None)
        if context:
            lines[2:2] = [context['claim'] + f" [Original KASE notice]({context['source_url']}) (published {context['published_at']}; retrieved {context['retrieved_at']}; checked {context.get('checked_at')}).", ""]
        if not orders:
            portfolio = read_json(self.run / 'inputs/portfolio.json', {})
            lines += [f"No execution list clears the requirements: exact cash eligibility remains unverified where marked, cost/lot terms are incomplete, and the cutoff portfolio status is {portfolio.get('status', 'unknown')}. Private unknown holdings/commitments are never assumed zero.", ""]
        else:
            lines += ['| Side | Exact KASE ticker | Quantity | Order type | Limit price + currency | When to place / cancel | Reason |',
                      '|---|---|---:|---|---|---|---|']
            for p in orders:
                lines.append(f"| {p['side']} | {p['ticker']} | {p['quantity']} | LIMIT | {p['limit_price']} {p['currency']} | {str(p.get('when', '')).replace('|', '/')} | {str(p.get('reason', '')).replace('|', '/')} |")
            lines += ['']
        lines += ['## Independent positions and final views', '', '| Reviewer | Initial research priorities | Final priorities | Saved final review |', '|---|---|---|---|']
        for role in GUARDS:
            original = self.results('first_pass').get(role + '_first', {})
            final_review = final.get(role + '_council', {})
            lines.append(f"| {role} | {', '.join(original.get('ordered_watchlist', [])) or 'Abstained / unavailable'} | {', '.join(final_review.get('ordered_watchlist', [])) or 'None'} | " +
                         (f"[Review](results/{final_review['job_id']}.json)" if final_review else 'Unavailable') + ' |')
        outsider = self.outsider_reviews().get('outsider_first', {})
        lines += [f"| outsider | {', '.join(outsider.get('shortlist', [])) or 'None'} | Independent; no council vote | " +
                  (f"[Review](results/{outsider['job_id']}.json)" if outsider else 'Unavailable') + ' |', '',
                  'Different priorities remain separate opinions. Shared source packets do not make repeated claims independent corroboration.', '',
                  '## Material factual checks', '', '| Ticker / flag | Finding | Separate challenge | Evidence |', '|---|---|---|---|']
        checks = {r['flag_id']: r for r in self.results('verify').values()}
        challenges = {r['flag_id']: r for r in self.results('challenge').values()}
        for flag in self.flag_snapshot():
            check = checks.get(flag['id'], {})
            challenge = challenges.get(flag['id'], {})
            finding = str(check.get('correction', 'Unresolved; verification unavailable')).replace('|', '/')
            link = f"[Verification](results/{check['job_id']}.json)" if check else 'Missing'
            if challenge:
                link += f"; [challenge](results/{challenge['job_id']}.json)"
            lines.append(f"| {flag['ticker']} / {flag['id']} | {check.get('resolution', 'unresolved')}: {finding} | {challenge.get('verdict', 'Not required / unavailable')} | {link} |")
        lines += ['', '## Reassessments and operational addenda', '']
        for review in self.results('reassess').values():
            lines.append(f"- [{review['job_id']}](results/{review['job_id']}.json): {', '.join(review.get('ordered_watchlist', [])) or 'No shortlist'}. Original first pass preserved.")
        lines += ['', '## Surviving disagreements', ''] + ['- ' + str(d) for d in disagreements] + ['']
        price_review = next((r for r in self.results('reassess').values() if self.state['jobs'][r['job_id']]['role'] == 'price_guard'), self.results('first_pass').get('price_guard_first', {}))
        observations = price_review.get('observation_setups', [])[:3]
        if observations:
            observation_path = self.folder / 'observation_hypotheses.json'
            original_observations = read_json(observation_path, {})
            if original_observations and (original_observations.get('setups') != observations or original_observations.get('source_review') != price_review['job_id']):
                observation_path = self.folder / 'observation_history' / (digest({'source': price_review['job_id'], 'setups': observations}) + '.json')
            if not observation_path.exists():
                write_json(observation_path, {'recorded_at': stamp(), 'cutoff': self.state['cutoff'],
                       'late_relative_to_cutoff': now() > parse_time(self.state['cutoff']), 'certified_before_open': False,
                       'kind': 'observation_only_no_orders_or_assumed_fills', 'source_review': price_review['job_id'],
                       'cost_assumptions': 'Fees, minimums and executable slippage unresolved; no net modeled trade return claimed.',
                       'setups': observations}, immutable=True)
            lines += ['## At most three observation tests', '', 'These are future completed-session signals, with no quantity or opening order. Costs are unresolved; no modeled net profit is claimed. ' + f'[Timestamped original tests]({observation_path.relative_to(self.folder).as_posix()}).', '',
                      '| Ticker | Lookback | Trigger | Invalidation | Horizon / cancellation |', '|---|---|---|---|---|']
            for p in observations:
                values = [p.get('ticker'), p.get('lookback'), p.get('trigger'), p.get('invalidation'), p.get('horizon')]
                lines.append('| ' + ' | '.join(str(v or '').replace('|', '/') for v in values) + ' |')
            lines += ['']
        for role in GUARDS:
            original = self.results("first_pass").get(role + "_first", {})
            revised = [r for r in self.results('reassess').values() if self.state['jobs'][r['job_id']]['role'] == role]
            r = final.get(role + '_council', {})
            if not r.get('positions'):
                r = revised[-1] if revised else original
            lines += [f"## {role} — latest accepted positions", "", f"[Saved original first pass](results/{original['job_id']}.json)" if original else "Original review unavailable; no vote inferred.",
                      f"[Position source](results/{r['job_id']}.json)" if r else 'No accepted positions.', '',
                      "Watchlist: " + ", ".join(r.get("ordered_watchlist", []))]
            lines += [f"- {p['ticker']}: {p.get('position')} — {p.get('reason')}" for p in r.get("positions", [])]
            lines += [""]
        lines += ["## Outsider counterarguments", "", f"[Saved original outsider](results/{outsider['job_id']}.json)" if outsider else 'Outsider unavailable.', '']
        lines += [f"- {p['ticker']}: {p.get('reason', '')}" for p in outsider.get('avoid_reasons', [])]
        lines += ["", f"## All {len(self.evidence)} analyst cards", "", "| Ticker | Assessment | Thesis |", "|---|---|---|"]
        for t, card in self.cards().items():
            lines.append(f"| {t} | {card['assessment']} | {card['thesis'].replace('|', '/')} |")
        lines += ["", "Historical prices are reference levels. Orders additionally require verified cash mode/currency, complete dated holdings/commitments, fees/lots, live spread/depth and turnover, numeric trigger/invalidation/horizon and cancellation checks. Existing currency-specific commitments are reserved first; proposed FX/sale proceeds do not fund opening buys.", "",
                  "Prior setup evaluations and comparisons remain in [learning summary](../learning_summary.json) and the append-only [hypothesis log](../hypotheses.jsonl). Daily-bar ambiguity remains indeterminate; paper results are separate from confirmed real fills. Do-nothing and price-only comparisons are not evidence of strategy outperformance.", '',
                  "Original first passes, flags, verification and challenge responses remain in this folder. No account, order or portfolio action occurs. Contest disabled.", ""]
        (self.folder / "brief.md").write_text("\n".join(lines), encoding="utf-8")
        # The dated run's entry point always exposes the latest assembled
        # council, while retaining the previous root publication once.
        root_brief = self.run / 'brief.md'
        archive = self.folder / 'assembly_history/pre_v2_root_brief.md'
        if root_brief.exists() and not archive.exists():
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_bytes(root_brief.read_bytes())
        import posixpath
        def root_link(match):
            target = match.group(1)
            if re.match(r'^[a-zA-Z]+:', target) or target.startswith(('/', '#')):
                return match.group(0)
            return '](' + posixpath.normpath('council_v2/' + target) + ')'
        root_brief.write_text(re.sub(r'\]\(([^)]+)\)', root_link, '\n'.join(lines)), encoding='utf-8')
        self.state.update(status="complete" if complete else "partial", completed_at=result["completed_at"])
        self.save()
        return self.folder / "brief.md"
