"""codex-canary.yml: parity with codex-review.yml, and its programs run for real.

The probe, report and watchdog programs are read straight out of the workflow
file. `codex` and `gh` are stand-ins, so nothing here talks to Codex or GitHub.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
CANARY = yaml.safe_load((ROOT / '.github/workflows/codex-canary.yml').read_text())
REVIEW = yaml.safe_load((ROOT / '.github/workflows/codex-review.yml').read_text())
PROBE = CANARY['jobs']['probe']['steps'][0]['run'].replace('sleep 30', 'sleep 0')
REPORT = CANARY['jobs']['report']['steps'][0]['run']
WATCHDOG = CANARY['jobs']['watchdog']['steps'][0]['run']
GATE = REVIEW['jobs']['review']['steps'][0]['run']

PARSE_START = '# Publish only well-formed findings about changed files, cut short.'


def parse_block(script):
    """Parser lines from PARSE_START to the `fi` closing the PASS/FAIL decision."""
    lines = [line.strip() for line in script.splitlines()]
    start = lines.index(PARSE_START)
    end = lines.index('result="PASS"', start)
    assert lines[end + 1] == 'fi'
    return lines[start:end + 2]


def prompt_block(script):
    lines = script.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip().endswith("<<'PROMPT'"))
    end = lines.index('PROMPT', start + 1)
    return lines[start + 1:end]


def invocation(script):
    flat = re.sub(r'\\\n\s*', ' ', script)
    match = re.search(r'env -i .*? codex exec .*? - < prompt\.txt > codex\.log 2>&1', flat)
    assert match, 'codex invocation not found'
    return match.group(0)


class Parity(unittest.TestCase):
    """The canary only means something if it runs what the gate runs."""

    def test_parser_is_identical(self):
        self.assertEqual(parse_block(PROBE), parse_block(GATE))
        self.assertGreater(len(parse_block(GATE)), 15)

    def test_prompt_is_identical(self):
        self.assertEqual(prompt_block(PROBE), prompt_block(GATE))
        self.assertIn('CODEX_VERDICT: PASS', '\n'.join(prompt_block(GATE)))

    def test_invocation_is_identical(self):
        self.assertEqual(invocation(PROBE), invocation(GATE))
        self.assertIn('--sandbox read-only --ephemeral --skip-git-repo-check', invocation(GATE))

    def test_guarded_to_this_repository_main(self):
        for name, job in CANARY['jobs'].items():
            with self.subTest(job=name):
                self.assertIn("github.repository == 'mctlhq/.github'", job['if'])
                self.assertIn("github.ref == 'refs/heads/main'", job['if'])

    def test_probe_has_no_token_and_no_checkout(self):
        probe = CANARY['jobs']['probe']
        self.assertEqual(probe['permissions'], {})
        self.assertEqual(probe['runs-on'], ['self-hosted', 'codex-reviewer'])
        self.assertFalse(any('uses' in step for step in probe['steps']))

    def test_planted_bug_is_an_inverted_auth_check(self):
        self.assertIn('-    if user.id != resource.owner_id and not user.is_admin:', PROBE)
        self.assertIn('+    if user.id == resource.owner_id or user.is_admin:', PROBE)


FAKE_CODEX = r'''#!/bin/sh
if [ "$1" = --version ]; then echo "codex-cli 9.9.9"; exit 0; fi
out=""
while [ $# -gt 0 ]; do
  if [ "$1" = --output-last-message ]; then out="$2"; shift; fi
  shift
done
prompt=$(cat)
case "$prompt" in
  *"+++ b/app/auth.py"*) kind=bug ;;
  *) kind=clean ;;
esac
calls=$(cat "@COUNTER@" 2>/dev/null || echo 0)
echo $((calls + 1)) > "@COUNTER@"
mode="@MODE@"
if [ "$mode" = flaky ]; then
  if [ "$calls" = 0 ]; then echo "stream error" >&2; exit 1; fi
  mode=good
fi
case "$mode:$kind" in
  good:bug|noisyclean:bug) printf 'Risky.\n- P1 app/auth.py: inverted owner check lets anyone delete\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  good:clean|missed:*) printf 'Looks fine.\nCODEX_VERDICT: PASS\n' > "$out" ;;
  noisyclean:clean) printf -- '- P2 app/greeting.py: wording\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  quota:*) echo "You've hit your usage limit." >&2; exit 1 ;;
  login:*) echo "Not logged in. Run codex login." >&2; exit 1 ;;
  noverdict:*) printf 'I reviewed the diff and found nothing.\n' > "$out" ;;
  bold:*) printf 'Fine.\n**CODEX_VERDICT: PASS**\n' > "$out" ;;
  wrongfile:bug) printf -- '- P1 app/other.py: inverted check\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  loosefmt:bug) printf -- '- **P1** app/auth.py: inverted check\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  hang:*) sleep 5 ;;
  *) printf 'CODEX_VERDICT: PASS\n' > "$out" ;;
esac
'''


def outputs(text):
    out, lines = {}, iter(text.splitlines())
    for line in lines:
        if '<<' in line:
            key, marker = line.split('<<', 1)
            out[key] = '\n'.join(iter(lambda: next(lines), marker))
        elif '=' in line:
            key, value = line.split('=', 1)
            out[key] = value
    return out


class Probe(unittest.TestCase):
    def run_probe(self, mode, timeout='30'):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'bin').mkdir()
            codex = root / 'bin/codex'
            codex.write_text(FAKE_CODEX.replace('@MODE@', mode).replace('@COUNTER@', str(root / 'calls')))
            codex.chmod(0o755)
            out = root / 'out'
            out.write_text('')
            env = {'HOME': str(root), 'PATH': f'{root}/bin:/usr/bin:/bin:/usr/sbin:/sbin',
                   'GITHUB_OUTPUT': str(out), 'CODEX_TIMEOUT': timeout}
            done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', PROBE],
                                  cwd=root, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            calls = int((root / 'calls').read_text()) if (root / 'calls').exists() else 0
            return outputs(out.read_text()), calls

    def test_working_reviewer_is_ok(self):
        out, calls = self.run_probe('good')
        self.assertEqual(out['state'], 'ok', out)
        self.assertEqual(out['version'], 'codex-cli 9.9.9')
        self.assertEqual(calls, 2)

    def test_one_blip_is_retried(self):
        out, calls = self.run_probe('flaky')
        self.assertEqual(out['state'], 'ok', out)
        self.assertEqual(calls, 3)

    def test_codex_errors_are_classified_without_the_log(self):
        for mode, hint in (('quota', 'quota'), ('login', 'auth')):
            with self.subTest(mode=mode):
                out, _ = self.run_probe(mode)
                self.assertEqual(out['state'], 'codex-error')
                self.assertIn(f'hint: {hint}', out['detail'])
                self.assertNotIn('usage limit', out['detail'])
                self.assertNotIn('logged in', out['detail'])

    def test_hang_is_a_timeout(self):
        out, _ = self.run_probe('hang', timeout='1')
        self.assertEqual(out['state'], 'codex-timeout')

    def test_missing_or_drifted_verdict_is_no_verdict(self):
        for mode in ('noverdict', 'bold'):
            with self.subTest(mode=mode):
                out, _ = self.run_probe(mode)
                self.assertEqual(out['state'], 'no-verdict')
        out, _ = self.run_probe('bold')
        self.assertIn('closest line', out['detail'])

    def test_wrong_verdicts_and_parser_drift_are_mismatch(self):
        for mode, case in (('missed', 'bug'), ('wrongfile', 'bug'), ('loosefmt', 'bug'),
                           ('noisyclean', 'clean')):
            with self.subTest(mode=mode):
                out, _ = self.run_probe(mode)
                self.assertEqual(out['state'], 'mismatch')
                self.assertTrue(out['detail'].startswith(f'{case}: '), out['detail'])


FAKE_GH = r'''#!/bin/sh
echo "$*" >> "@LOG@"
case "$1 $2" in
  "issue list") [ "$LIST_FAILS" = 1 ] && exit 1; echo "$OPEN" ;;
  "api repos/"*) [ "$JOBS" = fail ] && exit 1; echo "$JOBS" ;;
esac
'''


class Alerts(unittest.TestCase):
    def run_script(self, script, **env):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'bin').mkdir()
            gh = root / 'bin/gh'
            gh.write_text(FAKE_GH.replace('@LOG@', str(root / 'log')))
            gh.chmod(0o755)
            base = {'PATH': f'{root}/bin:/usr/bin:/bin', 'REPO': 'mctlhq/.github', 'RUN_ID': '1',
                    'RUN_URL': 'https://example.invalid/run', 'OPEN': '', 'LIST_FAILS': '0',
                    'PROBE_RESULT': 'success', 'VERSION': '9.9.9', 'DETAIL': 'd',
                    'WATCHDOG_MINUTES': '0', 'POLL_SECONDS': '0', 'JOBS': 'queued'}
            base.update(env)
            done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', script],
                                  cwd=root, env=base, capture_output=True, text=True, timeout=60)
            log = (root / 'log').read_text() if (root / 'log').exists() else ''
            return done.returncode, log

    def test_report_ok_closes_an_open_issue(self):
        rc, log = self.run_script(REPORT, STATE='ok', OPEN='7')
        self.assertEqual(rc, 0)
        self.assertIn('issue close 7', log)

    def test_report_ok_without_issue_does_nothing(self):
        rc, log = self.run_script(REPORT, STATE='ok')
        self.assertEqual(rc, 0)
        self.assertNotIn('issue create', log)

    def test_report_failure_opens_or_comments(self):
        rc, log = self.run_script(REPORT, STATE='mismatch')
        self.assertEqual(rc, 1)
        self.assertIn('issue create', log)
        rc, log = self.run_script(REPORT, STATE='unknown', OPEN='7')
        self.assertEqual(rc, 1)
        self.assertIn('issue comment 7', log)

    def test_report_failed_listing_opens_nothing(self):
        rc, log = self.run_script(REPORT, STATE='mismatch', LIST_FAILS='1')
        self.assertNotEqual(rc, 0)
        self.assertNotIn('issue create', log)

    def test_watchdog_quiet_once_the_probe_started(self):
        for status in ('in_progress', 'completed'):
            with self.subTest(status=status):
                rc, log = self.run_script(WATCHDOG, JOBS=status)
                self.assertEqual(rc, 0)
                self.assertNotIn('issue', log)

    def test_watchdog_alerts_on_a_queued_probe(self):
        rc, log = self.run_script(WATCHDOG, JOBS='queued')
        self.assertEqual(rc, 1)
        self.assertIn('issue create', log)

    def test_watchdog_unread_status_is_not_offline(self):
        for jobs in ('fail', 'absent'):
            with self.subTest(jobs=jobs):
                rc, log = self.run_script(WATCHDOG, JOBS=jobs)
                self.assertEqual(rc, 1)
                self.assertNotIn('issue', log)


if __name__ == '__main__':
    unittest.main()
