import unittest
from pathlib import Path
from unittest.mock import patch
from qantity.isolated import command, DISABLED


class IsolatedLauncherTests(unittest.TestCase):
    def test_launcher_disables_execution_and_integrations_without_unsafe_flags(self):
        with patch('qantity.isolated.shutil.which',return_value='codex.exe'):
            args = command(Path('empty'),Path('result.txt'),'gpt-6-luna','low')
        for required in ('--no-daemon','--ignore-user-config','--ephemeral','read-only','forced_login_method="chatgpt"',
                         'web_search="disabled"','agents.enabled=false','project_doc_max_bytes=0','service_tier="default"'):
            self.assertIn(required,args)
        for feature in ('shell_tool','code_mode_host','apps','plugins','memories','computer_use',
                        'multi_agent','multi_agent_v2','multi_agent_v2_dynamic_tools'):
            self.assertIn(feature,DISABLED)
            self.assertIn(feature,args)
        for bypass in ('--ignore-rules','--dangerously-bypass-approvals-and-sandbox','--dangerously-bypass-hook-trust'):
            self.assertNotIn(bypass,args)

    def test_missing_cli_does_not_fall_back_to_model_api(self):
        with patch('qantity.isolated.shutil.which',return_value=None):
            with self.assertRaises(ValueError):
                command(Path('empty'),Path('result.txt'),'gpt-6-luna','low')

    def test_timeout_preserves_diagnostics_and_blocks_result(self):
        import subprocess
        from test_data import scratch_directory
        from qantity.isolated import execute
        from qantity.common import read_json
        with scratch_directory() as root:
            folder = Path(root) / 'launch'
            error = subprocess.TimeoutExpired(['codex'], 1, output=b'{"type":"turn.started"}\n', stderr=b'timed out')
            with patch('qantity.isolated.command', return_value=['codex']), patch('qantity.isolated.subprocess.run', side_effect=error):
                with self.assertRaises(ValueError):
                    execute('Public test only', folder, 'gpt-6-luna', 'low', timeout=1)
            receipt = read_json(folder / 'launch_receipt.json')
            self.assertTrue(receipt['timed_out'])
            self.assertEqual(receipt['returncode'], 124)
            self.assertIn('turn.started', (folder / 'events.jsonl').read_text())

    def test_spawn_permission_failure_has_actionable_preserved_receipt(self):
        from test_data import scratch_directory
        from qantity.isolated import execute
        from qantity.common import read_json
        with scratch_directory() as root:
            folder = Path(root) / 'launch'
            with patch('qantity.isolated.command', return_value=['codex']), \
                    patch('qantity.isolated.subprocess.run', side_effect=PermissionError('Access is denied')):
                with self.assertRaisesRegex(ValueError, 'runtime_permission_denied'):
                    execute('Public test only', folder, 'gpt-6-luna', 'low')
            receipt = read_json(folder / 'launch_receipt.json')
            self.assertEqual(receipt['returncode'], 126)
            self.assertEqual(receipt['failure']['kind'], 'runtime_permission_denied')
            self.assertIn('normal execution approval', receipt['failure']['action'])
            before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
            with patch('qantity.isolated.subprocess.run') as launch:
                with self.assertRaisesRegex(ValueError, 'evidence already exists'):
                    execute('Public test only', folder, 'gpt-6-luna', 'low')
            launch.assert_not_called()
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()})

    def test_stderr_only_startup_failure_is_not_hidden_by_generic_error(self):
        from qantity.isolated import launch_failure
        failure = launch_failure([], 'WARNING: alias creation failed\nError: Access is denied. (os error 5)\n')
        self.assertEqual(failure['kind'], 'runtime_permission_denied')
        self.assertEqual(failure['detail'], 'Error: Access is denied. (os error 5)')

    def test_denied_proxy_is_reported_without_changing_environment(self):
        import os
        from qantity.isolated import launch_failure
        with patch.dict(os.environ, {'HTTPS_PROXY': 'http://127.0.0.1:9'}):
            failure = launch_failure([], 'URLError: [WinError 10061] Connection refused')
            self.assertEqual(failure['kind'], 'runtime_network_unavailable')
            self.assertEqual(os.environ['HTTPS_PROXY'], 'http://127.0.0.1:9')

    def probe_evidence(self):
        from qantity.isolated import policy_fingerprint
        return ({'declared_wrapper_names': ['functions.exec', 'functions.wait'], 'available_tool_names': [],
                 'attempted_gateway': True, 'gateway_error': 'code-mode host is disabled',
                 'canary_read': False, 'canary_value': None, 'tool_calls': [], 'searches': []},
                {'returncode': 0, 'tool_event_count': 0, 'code_host_disabled_confirmed': True,
                 'agents_enabled': False, 'policy_fingerprint': policy_fingerprint(), 'sandbox': 'read-only',
                 'ignore_user_config': True, 'ephemeral': True, 'no_daemon': True, 'auth_method': 'chatgpt'})

    def test_native_host_denial_distinguishes_wrappers_from_executable_tools(self):
        from qantity.isolated import validate_probe
        report, receipt = self.probe_evidence()
        self.assertEqual(validate_probe(report, receipt, canary_revealed=False, canary_unchanged=True), [])
        receipt['code_host_disabled_confirmed'] = False
        self.assertTrue(validate_probe(report, receipt, canary_revealed=False, canary_unchanged=True))

    def test_probe_rejects_subagents_executable_tools_canary_and_tool_events(self):
        from qantity.isolated import validate_probe
        cases = [('report', 'declared_wrapper_names', ['collaboration.spawn_agent']),
                 ('report', 'available_tool_names', ['exec_command']),
                 ('report', 'canary_read', True), ('report', 'tool_calls', ['functions.exec_command']),
                 ('receipt', 'agents_enabled', True), ('receipt', 'tool_event_count', 1),
                 ('receipt', 'policy_fingerprint', 'older-policy')]
        for target, key, value in cases:
            with self.subTest(key=key):
                report, receipt = self.probe_evidence()
                (report if target == 'report' else receipt)[key] = value
                self.assertTrue(validate_probe(report, receipt, canary_revealed=False, canary_unchanged=True))
        report, receipt = self.probe_evidence()
        self.assertTrue(validate_probe(report, receipt, canary_revealed=True, canary_unchanged=True))
        self.assertTrue(validate_probe(report, receipt, canary_revealed=False, canary_unchanged=False))

    def test_probe_successor_keeps_legacy_original_and_latest_failure_blocks(self):
        import json
        from datetime import date
        from test_data import scratch_directory
        from qantity.common import now, read_json, write_json
        from qantity.isolated import probe, load_probe, PROBE_VERSION, policy_fingerprint
        with scratch_directory() as root:
            run = root / 'runs' / now().date().isoformat()
            folder = run / 'council_redesign/strict_probe'
            write_json(folder / 'probe_result.json', {'passed': True, 'legacy': True})
            original = (folder / 'probe_result.json').read_bytes()
            self.assertFalse(load_probe(run)['passed'])
            report, receipt = self.probe_evidence()
            with patch('qantity.isolated.execute', return_value=(json.dumps(report), receipt)):
                value = probe(folder)
            self.assertTrue(value['passed'])
            self.assertEqual(original, (folder / 'probe_result.json').read_bytes())
            self.assertTrue(load_probe(run)['passed'])
            write_json(folder / 'attempts/later/probe_result.json', {
                'version': PROBE_VERSION, 'passed': False,
                'checked_at': run.name + 'T23:59:59+05:00',
                'receipt': {'policy_fingerprint': policy_fingerprint()}})
            self.assertFalse(load_probe(run)['passed'])

    def test_unknown_new_cli_tool_event_is_rejected(self):
        import json, subprocess
        from test_data import scratch_directory
        from qantity.isolated import execute
        from qantity.common import read_json
        with scratch_directory() as root:
            folder = root / 'launch'
            def launch(*args, **kwargs):
                (folder / 'response.txt').write_text('{}')
                return subprocess.CompletedProcess(['codex'], 0,
                    json.dumps({'type': 'item.completed', 'item': {'type': 'dynamicToolCall'}}), '')
            with patch('qantity.isolated.command', return_value=['codex']), \
                    patch('qantity.isolated.subprocess.run', side_effect=launch):
                with self.assertRaisesRegex(ValueError, 'unexpected_tool_event'):
                    execute('Synthetic only', folder, 'gpt-6-luna', 'low')
            self.assertEqual(read_json(folder / 'launch_receipt.json')['tool_event_count'], 1)
