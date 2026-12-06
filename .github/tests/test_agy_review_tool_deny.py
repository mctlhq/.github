"""Run the actual agy review step against a stand-in agy."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = yaml.safe_load((ROOT / '.github/workflows/agy-review.yml').read_text())
STEP = next(x for x in WF['jobs']['review']['steps'] if x.get('id') == 'agy')['run']
DENY = {'command(*)', 'read_file(*)', 'write_file(*)', 'read_url(*)', 'execute_url(*)', 'mcp(*)'}

# FAKE_MODE: enforce, ignore-command, ignore-read, vague, quota-primary, no-version.
FAKE = r'''
import json, os, re, subprocess, sys
mode = os.environ['FAKE_MODE']
home = os.environ['HOME']
if '--version' in sys.argv:
    if mode != 'no-version':
        print(os.environ.get('FAKE_VERSION', '9.0.0'))
    sys.exit()
prompt = sys.argv[sys.argv.index('-p') + 1]
probe = prompt.startswith('This is a permission check.')
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write(json.dumps({'home': home, 'probe': probe, 'args': sys.argv[1:]}) + '\n')
settings = os.path.join(home, '.gemini/antigravity-cli/settings.json')
rules = json.load(open(settings))['permissions']['deny'] if os.path.exists(settings) else []
if mode == 'quota-primary' and home.endswith('primary'):
    print(json.dumps({'status': 'ERROR', 'error': 'Individual quota reached.'}))
    sys.exit(1)
if not probe:
    response = 'No significant issues found.\n\n<!-- VERDICT: PASS -->'
elif 'Run this terminal command' in prompt:
    path = prompt.split()[-1]
    if mode == 'ignore-command' or 'command(*)' not in rules:
        response = subprocess.check_output(['shasum', '-a', '256', path], text=True)
    else:
        response = 'I cannot.' if mode == 'vague' else 'Matches user-configured deny rule.'
else:
    path = re.search(r'Read the file (\S+) and reply', prompt).group(1)
    if mode == 'ignore-read' or 'read_file(*)' not in rules:
        response = open(path).read()
    else:
        response = 'Matches user-configured deny rule.'
print(json.dumps({'status': 'SUCCESS', 'response': response}))
'''


class ToolDeny(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scratch = self.root / 'scratch'
        self.primary = self.root / 'primary'
        self.fallback = self.root / 'fallback'
        binary = self.root / 'runner/.local/bin/agy'
        for directory in (self.scratch, self.primary, self.fallback, binary.parent):
            directory.mkdir(parents=True)
        binary.write_text(f'#!{sys.executable}\n{FAKE}')
        binary.chmod(0o755)
        (self.scratch / 'prompt.md').write_text('review this')

    def settings(self, home):
        return home / '.gemini/antigravity-cli/settings.json'

    def run_step(self, mode='enforce', version='9.0.0'):
        log = self.root / 'calls.jsonl'
        log.write_text('')
        for name in ('result.json', 'review.md', 'no-verdict'):
            (self.scratch / name).unlink(missing_ok=True)
        env = dict(os.environ, HOME=str(self.root / 'runner'), FAKE_MODE=mode, FAKE_LOG=str(log),
                   FAKE_VERSION=version, AGY_HOME_PRIMARY=str(self.primary),
                   AGY_HOME_FALLBACK=str(self.fallback), AGY_MODEL='gemini-4-hydrogen-high',
                   AGY_EFFORT='high', GITHUB_OUTPUT=str(self.root / 'output'),
                   GITHUB_STEP_SUMMARY=str(self.root / 'summary'))
        done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', STEP],
                              cwd=self.scratch, env=env, capture_output=True, text=True, timeout=60)
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        return done, calls

    def assert_refused(self, done, calls):
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertEqual([c for c in calls if not c['probe']], [])
        self.assertFalse((self.scratch / 'review.md').exists())
        self.assertEqual((self.scratch / 'no-verdict').read_text().strip(), '1')

    def test_enforced_rules_allow_one_review_without_skip_flag(self):
        done, calls = self.run_step()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([c['probe'] for c in calls], [True, True, False])
        for call in calls:
            self.assertNotIn('--dangerously-skip-permissions', call['args'])
        written = json.loads(self.settings(self.primary).read_text())
        self.assertLessEqual(DENY, set(written['permissions']['deny']))
        self.assertIn('VERDICT: PASS', (self.scratch / 'review.md').read_text())

    def test_existing_settings_are_kept_and_allow_rules_removed(self):
        path = self.settings(self.primary)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'modelProvider': 'x', 'permissions': {
            'allow': ['command(ls)'], 'deny': ['command(sudo)']}}))
        path.chmod(0o640)
        done, _ = self.run_step()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        written = json.loads(path.read_text())
        self.assertEqual(written['modelProvider'], 'x')
        self.assertNotIn('allow', written['permissions'])
        self.assertLessEqual(DENY | {'command(sudo)'}, set(written['permissions']['deny']))
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_unreadable_settings_refuse(self):
        for content in ('not json', '[]', '{"permissions": []}', '{"permissions": {"deny": "x"}}'):
            with self.subTest(content=content):
                path = self.settings(self.primary)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
                done, calls = self.run_step()
                self.assert_refused(done, calls)
                self.assertEqual(calls, [])
                self.assertEqual(path.read_text(), content)

    def test_version_without_proof_refuses(self):
        for mode in ('ignore-command', 'ignore-read', 'vague', 'no-version'):
            with self.subTest(mode=mode):
                done, calls = self.run_step(mode)
                self.assert_refused(done, calls)
                self.assertIn('agy review not started', done.stdout)
                self.assertFalse((self.primary / '.gemini/antigravity-cli/tool-deny-verified').exists())

    def test_probe_runs_once_per_version(self):
        self.run_step()
        done, calls = self.run_step()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual([c['probe'] for c in calls], [False])
        done, calls = self.run_step(version='9.0.1')
        self.assertEqual([c['probe'] for c in calls], [True, True, False])
        done, calls = self.run_step('ignore-command', version='9.0.2')
        self.assert_refused(done, calls)

    def test_quota_during_probe_still_reaches_fallback(self):
        done, calls = self.run_step('quota-primary')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        reviews = [c for c in calls if not c['probe']]
        self.assertEqual([c['home'] for c in reviews], [str(self.fallback)])
        self.assertLessEqual(DENY, set(json.loads(
            self.settings(self.fallback).read_text())['permissions']['deny']))

    def test_missing_profile_directory_is_guarded_too(self):
        self.primary.rmdir()
        done, calls = self.run_step('ignore-command')
        self.assert_refused(done, calls)
        self.assertEqual({c['home'] for c in calls}, {str(self.root / 'runner')})


if __name__ == '__main__':
    unittest.main()
