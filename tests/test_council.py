import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from qantity.common import now, read_json, write_json, stamp
from qantity.council import Council, assert_public
from qantity.runner import prepare
from test_workflow import copy_inputs
from test_data import scratch_directory


class CouncilTests(unittest.TestCase):
    def setup_run(self, root, day=date(2026, 11, 26)):
        copy_inputs(root)
        from qantity.workflow import MODELS
        write_json(root / 'config/council.json', {'models': MODELS, 'authorization': 'Unit-test-only legacy model configuration'})
        run = root / "runs" / str(day)
        prepare(root, run, day, fixture=True)
        # Unit-test-only fixture data; never written into a real dated checkout.
        state = read_json(run / "state.json")
        state.update(fixture=False, started_at=stamp())
        write_json(run / "state.json", state)
        write_json(run / 'inputs/calendar_raw.json', {'rows': [{'date0': str(day), 'is_work': True}]})
        preflight = read_json(run / 'preflight.json')
        preflight['notice_review'] = {'sources': [{'url': 'fixture://test-only'}]}
        write_json(run / 'preflight.json', preflight)
        from qantity.isolated import PROBE_VERSION, policy_fingerprint
        write_json(run / 'council_redesign/strict_probe/probe_result.json', {
            'version': PROBE_VERSION, 'passed': True, 'fixture': 'unit-test-only',
            'checked_at': str(day) + 'T08:00:00+05:00',
            'receipt': {'policy_fingerprint': policy_fingerprint()}})
        return run

    def response(self, council, job):
        jid, phase = job['job_id'], job['phase']
        p = read_json(council.folder / 'packets' / (jid + '.json'))
        r = dict(job_id=jid, status='complete', fixture=False, tool_calls=[], searches=[])
        if phase == 'analyst':
            r['cards'] = [dict(ticker=t, assessment='neutral', thesis='Unit-test evidence only', facts=[], hypotheses=[], contrary_evidence=[], gaps=[]) for t in p['tickers']]
        elif phase == 'checker':
            r.update(coverage=p['tickers'], flags=[])
        elif phase in ('first_pass', 'reassess'):
            r.update(positions=[dict(ticker=t, position='watch', reason='Test') for t in council.evidence], ordered_watchlist=[], proposals=[], gaps=[])
        elif phase in ('outsider', 'outsider_completion'):
            r.update(shortlist=[], overlooked=[], avoid_reasons=[])
        elif phase == 'council':
            r.update(ordered_watchlist=[], proposals=[], disagreements=[])
        return r

    def test_active_watchlist_covers_all_25_names_across_three_batches(self):
        with scratch_directory() as root:
            run = self.setup_run(root, date(2026, 12, 2))
            council = Council.start(run)
            names = set(council.evidence)
            self.assertEqual(len(names), 25)
            self.assertTrue({"IBIT_KZ", "ANT_KZ", "ETHA_KZ"} <= names)
            self.assertFalse({"CCBNp", "CRM_KZ"} & names)
            coverage = {}
            while jobs := council.next():
                for job in jobs:
                    response = self.response(council, job)
                    phase = job["phase"]
                    if phase == "analyst":
                        coverage.setdefault(phase, []).append([card["ticker"] for card in response["cards"]])
                    elif phase == "checker":
                        coverage.setdefault(phase, []).append(response["coverage"])
                    council.ingest(job["job_id"], response)
            self.assertEqual(coverage["analyst"], coverage["checker"])
            self.assertEqual([len(batch) for batch in coverage["analyst"]], [8, 8, 9])
            self.assertCountEqual([ticker for batch in coverage["analyst"] for ticker in batch], names)
            self.assertEqual(set(council.cards()), names)
            self.assertIn("All 25 analyst cards", council.assemble().read_text(encoding="utf-8"))

    def test_all_stages_public_only_resume_and_legacy_budget_preserved(self):
        with scratch_directory() as tmp:
            root = Path(tmp)
            run = self.setup_run(root)
            original = (run / 'state.json').read_bytes()
            council = Council.start(run, parent_searches=6, cap=3)
            self.assertEqual(council.state['legacy_reserved'], 24)
            self.assertEqual(council.state['parent_searches'], 6)
            for _ in range(15):
                jobs = council.next()
                if not jobs:
                    break
                for job in jobs:
                    packet = read_json(job['packet'])
                    assert_public(packet)
                    text = json.dumps(packet)
                    for canary in ('98765.43', '39991.23', '123.45'):
                        self.assertNotIn(canary, text)
                    council.ingest(job['job_id'], self.response(council, job))
            self.assertEqual(len(council.results('analyst')), 3)
            self.assertEqual(len(council.cards()), 24)
            self.assertEqual(len(council.results('checker')), 3)
            self.assertEqual(len(council.results('first_pass')), 3)
            self.assertEqual(len(council.results('outsider')), 1)
            self.assertEqual(len(council.results('council')), 3)
            self.assertTrue(council.assemble().exists())
            self.assertEqual((run / 'state.json').read_bytes(), original)
            resumed = Council.start(run, parent_searches=0)
            self.assertEqual(resumed.state['parent_searches'], 6)
            self.assertEqual(resumed.next(), [])

    def test_private_keys_and_prohibited_tool_calls_rejected(self):
        with self.assertRaises(ValueError):
            assert_public({'public': [{'holdings': 'private'}]})
        with scratch_directory() as tmp:
            council = Council.start(self.setup_run(Path(tmp)))
            job = council.next()[0]
            response = self.response(council, job)
            response['tool_calls'] = ['node']
            with self.assertRaises(ValueError):
                council.ingest(job['job_id'], response)

    def test_blocked_batch_does_not_deadlock_or_invent_cards(self):
        with scratch_directory() as tmp:
            council = Council.start(self.setup_run(Path(tmp)))
            jobs = council.next()
            for n, job in enumerate(jobs):
                response = self.response(council, job)
                if n == 0:
                    response = dict(job_id=job['job_id'], status='blocked', fixture=False, tool_calls=[], searches=[], gaps=['Test unavailable'])
                council.ingest(job['job_id'], response)
            self.assertTrue(council.next())
            self.assertEqual(sum(c['assessment'] == 'data_missing' for c in council.cards().values()), 8)

    def test_closed_calendar_and_elapsed_budget_stop_dispatch(self):
        with scratch_directory() as tmp:
            run = self.setup_run(Path(tmp))
            council = Council.start(run)
            council.state['original_started_at'] = (now() - timedelta(hours=3)).isoformat()
            self.assertEqual(council.next(), [])
            self.assertEqual(council.state['status'], 'partial')
        with scratch_directory() as tmp:
            run = self.setup_run(Path(tmp))
            raw = read_json(run / 'inputs/calendar_raw.json')
            for row in raw['rows']:
                if row['date0'] == run.name:
                    row['is_work'] = False
            write_json(run / 'inputs/calendar_raw.json', raw)
            with self.assertRaises(ValueError):
                Council.start(run)

    def test_model_migration_preserves_blocked_originals_timer_and_cards(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)), parent_searches=10)
            for job in council.next():
                council.ingest(job['job_id'], self.response(council, job))
            checker = council.next()[0]
            council.ingest(checker['job_id'], dict(job_id=checker['job_id'],status='blocked',fixture=False,tool_calls=[],searches=[],gaps=['Exact model unavailable']))
            original = (council.folder / 'results' / (checker['job_id'] + '.json')).read_bytes()
            timer = council.state['original_started_at']
            models = {role:list(value) for role,value in __import__('qantity.workflow',fromlist=['MODELS']).MODELS.items()}
            models['checker'] = ['gpt-6.1-sol','medium']
            path = Path(root) / 'proposed.json'
            write_json(path, {'models':models,'authorization':'Unit-test explicit model migration'})
            replacements = council.reconfigure(path)
            self.assertEqual(len(replacements), 1)
            self.assertEqual(council.state['original_started_at'], timer)
            self.assertEqual(council.state['legacy_reserved'], 24)
            self.assertEqual(council.state['parent_searches'], 10)
            self.assertEqual((council.folder / 'results' / (checker['job_id'] + '.json')).read_bytes(), original)
            self.assertEqual(len(council.cards()),24)
            self.assertEqual(council.reconfigure(path),replacements)
            pending_ids = [job['job_id'] for job in council.next()]
            self.assertEqual(council.state['jobs'][checker['job_id'] + '_r2']['status'],'pending')
            self.assertNotIn(checker['job_id'], pending_ids)

    def test_analyst_rejects_post_cutoff_or_unsupplied_sources(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            job = council.next()[0]
            response = self.response(council,job)
            response['cards'][0]['facts'] = [{'claim':'Unsupported','source_url':'https://unprovided.example/','source_session_date':'2026-11-25'}]
            with self.assertRaises(ValueError):
                council.ingest(job['job_id'],response)

    def test_flag_snapshot_versions_changed_reviews_without_rewriting_original(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            council.flag_snapshot([])
            original = (council.folder / 'flags.json').read_bytes()
            flags = [{'id': 'checker_2_r2-F001', 'ticker': 'KSPI', 'material': True}]
            self.assertEqual(council.flag_snapshot(flags), flags)
            self.assertEqual((council.folder / 'flags.json').read_bytes(), original)
            resumed = Council(council.run)
            self.assertEqual(resumed.flag_snapshot(), flags)
            self.assertEqual(resumed.flag_snapshot(flags), flags)

    def test_packets_include_isolation_receipt_and_price_evidence_excludes_news(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            job = council.next()[0]
            packet = read_json(job['packet'])
            self.assertTrue(packet['isolation_attestation']['passed'])
            evidence = council.guard_evidence('price_guard')
            self.assertTrue(all('news' not in record for record in evidence.values()))
            self.assertTrue(all('news_coverage' not in record for record in evidence.values()))

    def test_overnight_news_reaches_packets_with_original_kase_disclosures(self):
        with scratch_directory() as root:
            run = self.setup_run(Path(root))
            cutoff = read_json(run / 'state.json')['cutoff']
            rules = read_json(run / 'inputs/rules.json')
            rules['overnight_news_allowed_hosts'] = ['nvidia.com']
            write_json(run / 'inputs/rules.json', rules)
            checked = '2026-11-26T08:06:00+05:00'
            kase = 'https://kase.kz/en/information/news/show/1000'
            write_json(run / 'monitoring/snapshot.json', {
                'cutoff': cutoff, 'disclosure_coverage': {'retrieved_at': checked},
                'disclosures': [{'title': 'Listing notice', 'tickers': ['NVDA_KZ'], 'body': 'KASE facts',
                                 'source_url': kase, 'published_at': '2026-11-25T17:10:00+05:00'}],
            })
            web = dict(title='Issuer release', summary='Overnight facts', tickers=['NVDA_KZ'],
                       source_url='https://news.nvidia.com/releases/1',
                       published_at='2026-11-25T22:00:00+00:00', retrieved_at=checked)
            write_json(run / 'inputs/overnight_news.json', {
                'cutoff': cutoff, 'checked_at': checked, 'items': [web, web,
                    dict(web, source_url='https://news.nvidia.com/releases/2', published_at='2026-11-26T08:01:00+05:00'),
                    dict(web, source_url='https://nvidia.com.invalid/releases/1'),
                ],
            })
            council = Council.start(run)
            job = next(job for job in council.next() if 'NVDA_KZ' in read_json(job['packet'])['tickers'])
            packet = read_json(job['packet'])
            self.assertEqual([n['source_url'] for n in packet['evidence']['NVDA_KZ']['news']], [web['source_url'], kase])
            self.assertNotIn('news', council.guard_evidence('price_guard')['NVDA_KZ'])
            self.assertTrue(all(not record['news'] for ticker, record in council.evidence.items() if ticker != 'NVDA_KZ'))

    def test_rich_watchlist_adapter_preserves_order_and_original(self):
        from qantity.council_runner import normalize_response
        rich = {'ordered_watchlist': [{'rank': 1, 'ticker': 'KMGZ', 'reason': 'Cash flow'},
                                      {'rank': 2, 'ticker': 'KEGC', 'reason': 'Distribution'}]}
        adapted = normalize_response(rich)
        self.assertEqual(adapted['ordered_watchlist'], ['KMGZ', 'KEGC'])
        self.assertEqual(adapted['ordered_watchlist_details'][0]['reason'], 'Cash flow')
        self.assertEqual(rich['ordered_watchlist'][0]['rank'], 1)
        assert_public(adapted)

    def test_contract_recovery_and_one_addendum_preserve_saved_votes(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            for _ in range(15):
                jobs = council.next()
                if not jobs: break
                for job in jobs:
                    council.ingest(job['job_id'], self.response(council, job))
            originals = {jid: (council.folder / 'results' / (jid + '.json')).read_bytes() for jid in council.results('council')}
            council.add('broker_op', 'broker_guard', 'reassess', {'evidence': council.evidence})
            blocked = dict(job_id='broker_op', status='blocked', fixture=False, tool_calls=[], searches=[], gaps=['Rich list contract'])
            council.ingest('broker_op', blocked)
            raw = self.response(council, {'job_id': 'broker_op', 'phase': 'reassess'})
            raw['ordered_watchlist'] = [{'ticker': list(council.evidence)[0], 'reason': 'Independent research'}]
            launch = council.folder / 'launches/broker_op/1'
            write_json(launch / 'launch_receipt.json', {'returncode': 0, 'tool_event_count': 0})
            (launch / 'response.txt').write_text(json.dumps(raw), encoding='utf-8')
            recovered = council.recover_contract('broker_op', 1)
            self.assertEqual(council.results('reassess')['broker_op']['job_id'], recovered)
            council.reconvene_contract_addendum()
            jobs = council.next()
            self.assertEqual(len(jobs), 3)
            self.assertTrue(all(j['job_id'].endswith('_contract_addendum') for j in jobs))
            for job in jobs:
                packet = read_json(job['packet'])
                self.assertEqual(packet['opening_reviews']['broker_guard_first']['job_id'], recovered)
            council.reconvene_contract_addendum()
            self.assertEqual(len([j for j in council.state['jobs'] if j.endswith('_contract_addendum')]), 3)
            for jid, value in originals.items():
                self.assertEqual((council.folder / 'results' / (jid + '.json')).read_bytes(), value)

    def test_execution_policy_requires_public_terms_and_does_not_expose_portfolio(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            self.assertEqual(council.execution_policy()['eligible_terms'], {})
            ticker = next(iter(council.evidence))
            council.evidence[ticker]['scope'] = {'status': 'open'}
            currency = council.evidence[ticker]['identity']['currency']
            rules = read_json(council.run / 'inputs/rules.json')
            rules['fees'][currency] = {'fee_rate': 0.001, 'minimum_fee': 0, 'source_url': 'https://example.test/fee', 'source_time': '2026-11-25T12:00:00+05:00'}
            rules['lot_sizes'][ticker] = 1
            rules['slippage_bps'] = 10
            write_json(council.run / 'inputs/rules.json', rules)
            policy = council.execution_policy()
            self.assertIn(ticker, policy['eligible_terms'])
            assert_public(policy)

    def test_saved_inbox_is_ingested_without_relaunch(self):
        from unittest.mock import patch
        from qantity.council_runner import run_job
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            job = council.next()[0]
            result = self.response(council, job)
            write_json(council.folder / 'inbox' / (job['job_id'] + '.json'), result, immutable=True)
            with patch('qantity.council_runner.execute', side_effect=AssertionError('Must not relaunch')):
                self.assertEqual(run_job(council, job), result)

    def test_migrated_council_waits_for_fresh_independent_reviews(self):
        with scratch_directory() as root:
            council = Council.start(self.setup_run(Path(root)))
            while True:
                jobs = council.next()
                if not jobs:
                    break
                for job in jobs:
                    r = self.response(council,job)
                    if job['phase'] != 'analyst':
                        r = dict(job_id=job['job_id'],status='blocked',fixture=False,tool_calls=[],searches=[],gaps=['Unavailable model'])
                    council.ingest(job['job_id'],r)
            models = {role:list(value) for role,value in __import__('qantity.workflow',fromlist=['MODELS']).MODELS.items()}
            for role in models:
                if role != 'worker': models[role][0] = 'gpt-6.1-sol'
            config = Path(root) / 'approved.json'
            write_json(config,{'models':models,'authorization':'Unit-test named approval'})
            council.reconfigure(config)
            self.assertFalse((council.folder / 'packets/broker_guard_council_r2.json').exists())
            for _ in range(15):
                jobs = council.next()
                if not jobs: break
                for job in jobs:
                    if job['phase'] == 'council':
                        p = read_json(job['packet'])
                        self.assertEqual(len(p['opening_reviews']),3)
                        self.assertEqual(len(p['outsider']),1)
                        self.assertTrue(all(v['job_id'].endswith('_r2') for v in p['opening_reviews'].values()))
                    council.ingest(job['job_id'], self.response(council,job))
            self.assertEqual(len(council.results('council')),3)


if __name__ == '__main__':
    unittest.main()
