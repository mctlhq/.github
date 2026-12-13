"""codex-canary.yml: parity with codex-review.yml, and its programs run for real.

The probe, report and watchdog programs are read straight out of the workflow
file. `codex` and `gh` are stand-ins, so nothing here talks to Codex or GitHub.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
CANARY = yaml.safe_load((ROOT / '.github/workflows/codex-canary.yml').read_text())
REVIEW = yaml.safe_load((ROOT / '.github/workflows/codex-review.yml').read_text())
PROBE = CANARY['jobs']['probe']['steps'][0]['run'].replace('sleep 30', 'sleep 0')
REPORT = CANARY['jobs']['report']['steps'][0]['run']
WATCHDOG = CANARY['jobs']['watchdog']['steps'][0]['run']
WATCHDOG_ALERT = CANARY['jobs']['watchdog-alert']['steps'][0]['run']
GATE = REVIEW['jobs']['review']['steps'][0]['run']
PROBE_ENV = CANARY['jobs']['probe']['env']

PARSE_START = '# Normalise once into a file. set -e fails the step if review.md'


def parse_block(script):
    """Parser lines from PARSE_START to the `fi` closing the PASS/FAIL decision."""
    lines = [line.strip() for line in script.splitlines()]
    start = lines.index(PARSE_START)
    end = lines.index('result="PASS"', start)
    assert lines[end + 1] == 'fi'
    return lines[start:end + 2]


def prompt_block(script):
    lines = script.splitlines()
    start = next(i for i, line in enumerate(lines) if "<<'PROMPT'" in line)
    end = lines.index('PROMPT', start + 1)
    return lines[start + 1:end]


def invocation(script):
    flat = re.sub(r'\\\n\s*', ' ', script)
    match = re.search(r'env -i .*? codex exec .*? - < prompt\.txt > codex\.log 2>&1', flat)
    assert match, 'codex invocation not found'
    return match.group(0)


class Parity(unittest.TestCase):
    """The canary only means something if it runs what the gate runs."""

    def test_failure_hints_are_identical(self):
        def classifier(script):
            return script.split('codex_failure_hint() {', 1)[1].split('\n}', 1)[0]
        self.assertEqual(classifier(PROBE), classifier(GATE))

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

    def test_report_acts_after_the_watchdog(self):
        jobs = CANARY['jobs']
        self.assertEqual(sorted(jobs['report']['needs']), ['probe', 'watchdog', 'watchdog-alert'])
        self.assertIn('always()', jobs['report']['if'])

    def test_issue_jobs_share_one_concurrency_group(self):
        jobs = CANARY['jobs']
        for name in ('report', 'watchdog-alert'):
            with self.subTest(job=name):
                self.assertEqual(jobs[name]['concurrency'],
                                 {'group': 'codex-canary-issue', 'cancel-in-progress': False})
                self.assertEqual(jobs[name]['permissions'], {'issues': 'write'})
        self.assertEqual(jobs['watchdog']['permissions'], {'actions': 'read'})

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
if [ "$mode" = deadmain ]; then
  case "$CODEX_HOME" in */.codex) echo "Not logged in. Run codex login." >&2; exit 1 ;; esac
  mode=good
fi
if [ "$mode" = deadspare ]; then
  case "$CODEX_HOME" in */.codex-mashkovd) echo "Not logged in. Run codex login." >&2; exit 1 ;; esac
  mode=good
fi
if [ "$mode" = flaky ]; then
  if [ "$calls" = 0 ]; then echo "stream error" >&2; exit 1; fi
  mode=good
fi
case "$mode:$kind" in
  good:bug|noisyclean:bug) printf 'Risky.\n- P1 app/auth.py: inverted owner check lets anyone delete\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  good:clean|missed:*) printf 'Looks fine.\nCODEX_VERDICT: PASS\n' > "$out" ;;
  noisyclean:clean) printf -- '- P2 app/greeting.py: wording\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  credits:*) echo "ERROR: Your workspace is out of credits. PRIVATE_DATA" >&2; exit 1 ;;
  quota:*) echo "You've hit your usage limit." >&2; exit 1 ;;
  login:*) echo "Not logged in. Run codex login." >&2; exit 1 ;;
  noverdict:*) printf 'I reviewed the diff and found nothing.\n' > "$out" ;;
  bold:*) printf 'Fine.\n**CODEX_VERDICT: PASS**\n' > "$out" ;;
  wrongfile:bug) printf -- '- P1 app/other.py: inverted check\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  loosefmt:bug) printf -- '- **P1** app/auth.py: inverted check\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  offtopic:bug) printf -- '- P1 app/auth.py: missing type hints on the function\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  bigloose:bug) printf 'Risky.\n- P1 app/auth.py: inverted owner check\nCODEX_VERDICT: FAIL\n' > "$out" ;;
  bigloose:clean) { echo '- **P1** app/greeting.py: loose-format finding'
                    yes 'filler line of review prose that is long enough' | head -n 4000
                    echo 'CODEX_VERDICT: PASS'; } > "$out" ;;
  hang:*) sleep 30 & echo $! > "@PIDFILE@"; wait ;;
  manybug:bug) { printf 'Risky.\n'
                 i=0; while [ $i -lt 1500 ]; do
                   echo "- P1 app/auth.py: inverted owner check lets anyone delete resources, case $i"; i=$((i + 1))
                 done; printf 'CODEX_VERDICT: FAIL\n'; } > "$out" ;;
  nooutput:*) exit 0 ;;
  unreadable:*) printf 'CODEX_VERDICT: PASS\n' > "$out"; chmod 000 "$out" ;;
  *) printf 'CODEX_VERDICT: PASS\n' > "$out" ;;
esac
'''


BROKEN_GREP = r'''#!/bin/sh
for a in "$@"; do
  case "$a" in *'P[12]\b'*) exit 2 ;; esac
done
exec /usr/bin/grep "$@"
'''


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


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
    def run_probe(self, mode, timeout='30', broken_mktemp=False, broken_cat=False, broken_grep=False, **extra):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'bin').mkdir()
            codex = root / 'bin/codex'
            codex.write_text(FAKE_CODEX.replace('@MODE@', mode).replace('@COUNTER@', str(root / 'calls'))
                             .replace('@PIDFILE@', str(root / 'hang.pid')))
            codex.chmod(0o755)
            for name, broken in (('mktemp', broken_mktemp), ('cat', broken_cat)):
                if broken:
                    (root / 'bin' / name).write_text('#!/bin/sh\nexit 1\n')
                    (root / 'bin' / name).chmod(0o755)
            if broken_grep:
                # A read error (exit 2) on the shared parser's P1/P2 scan only.
                (root / 'bin/grep').write_text(BROKEN_GREP)
                (root / 'bin/grep').chmod(0o755)
            out = root / 'out'
            out.write_text('')
            env = dict(PROBE_ENV, HOME=str(root), PATH=f'{root}/bin:/usr/bin:/bin:/usr/sbin:/sbin',
                       GITHUB_OUTPUT=str(out), CODEX_TIMEOUT=timeout, **extra)
            done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', PROBE],
                                  cwd=root, env=env, capture_output=True, text=True, timeout=120)
            self.last_stray = sorted(x.name for x in root.iterdir() if x.name not in ('bin', 'out', 'calls'))
            if broken_mktemp:
                return done, None
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            calls = int((root / 'calls').read_text()) if (root / 'calls').exists() else 0
            self.hang_pid = int((root / 'hang.pid').read_text()) if (root / 'hang.pid').exists() else None
            return outputs(out.read_text()), calls

    def test_working_reviewer_is_ok(self):
        out, calls = self.run_probe('good')
        self.assertEqual(out['state'], 'ok', out)
        self.assertEqual(out['version'], 'codex-cli 9.9.9')
        self.assertEqual(calls, 4)  # two cases on each of two sign-ins

    def test_a_dead_spare_sign_in_is_reported_by_name(self):
        out, _ = self.run_probe('deadspare')
        self.assertEqual(out['state'], 'codex-error', out)
        self.assertIn('[sign-in .codex-mashkovd]', out['detail'])
        self.assertIn('working sign-ins: .codex', out['detail'])

    def test_a_failed_first_sign_in_does_not_hide_the_spare(self):
        out, calls = self.run_probe('deadmain')
        self.assertEqual(out['state'], 'codex-error', out)
        self.assertIn('[sign-in .codex]', out['detail'])
        self.assertIn('working sign-ins: .codex-mashkovd', out['detail'])
        self.assertEqual(calls, 4)  # two failed attempts, then both cases on the spare

    def test_every_failed_sign_in_is_named(self):
        out, _ = self.run_probe('quota')
        self.assertIn('[sign-in .codex];', out['detail'])
        self.assertIn('[sign-in .codex-mashkovd]', out['detail'])
        self.assertNotIn('working sign-ins', out['detail'])

    def test_one_blip_is_retried(self):
        out, calls = self.run_probe('flaky')
        self.assertEqual(out['state'], 'ok', out)
        self.assertEqual(calls, 5)

    def test_codex_errors_are_classified_without_the_log(self):
        for mode, hint in (('quota', 'quota'), ('login', 'auth'), ('credits', 'credits')):
            with self.subTest(mode=mode):
                out, _ = self.run_probe(mode)
                self.assertEqual(out['state'], 'codex-error')
                self.assertIn(f'hint: {hint}', out['detail'])
                self.assertNotIn('PRIVATE_DATA', out['detail'])
                self.assertNotIn('usage limit', out['detail'])
                self.assertNotIn('logged in', out['detail'])

    def test_hang_is_a_timeout_and_kills_the_process_group(self):
        out, _ = self.run_probe('hang', timeout='1')
        self.assertEqual(out['state'], 'codex-timeout')
        self.assertIsNotNone(self.hang_pid)
        for _ in range(20):
            if not alive(self.hang_pid):
                break
            time.sleep(0.1)
        self.assertFalse(alive(self.hang_pid), 'a child of the timed-out codex is still running')

    def test_many_matching_findings_are_ok(self):
        # A `grep | grep -q` here could SIGPIPE the writer and read as a miss.
        out, _ = self.run_probe('manybug')
        self.assertEqual(out['state'], 'ok', out)

    def test_parser_grep_error_is_unknown_not_an_expected_fail(self):
        out, _ = self.run_probe('good', broken_grep=True)
        self.assertEqual(out['state'], 'unknown', out)
        self.assertTrue(out['detail'].startswith('bug: '), out['detail'])
        self.assertIn('grep-error', out['detail'])

    def test_missing_or_drifted_verdict_is_no_verdict(self):
        for mode in ('noverdict', 'bold'):
            with self.subTest(mode=mode):
                out, _ = self.run_probe(mode)
                self.assertEqual(out['state'], 'no-verdict')
        out, _ = self.run_probe('bold')
        self.assertIn('closest line', out['detail'])

    def test_failed_scratch_directory_stops_before_writing(self):
        done, _ = self.run_probe('good', broken_mktemp=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.last_stray, [])

    def test_failed_fixture_write_is_unknown_not_a_review(self):
        out, calls = self.run_probe('good', broken_cat=True)
        self.assertEqual(out['state'], 'unknown', out)
        self.assertIn('bug.diff', out['detail'])
        self.assertEqual(calls, 0)

    def test_exit_zero_without_answer_file_is_no_output(self):
        out, _ = self.run_probe('nooutput')
        self.assertEqual(out['state'], 'no-output', out)

    def test_unreadable_answer_is_unknown_not_no_verdict(self):
        # The shared parser relies on set -e to stop on a failed read; the
        # canary must run it with -e on, or the read failure looks like an
        # empty answer.
        out, _ = self.run_probe('unreadable')
        self.assertEqual(out['state'], 'unknown', out)
        self.assertIn('could not read', out['detail'])

    def test_large_answer_with_loose_p1_is_not_a_pass(self):
        # Past the pipe buffer the old `| grep -q` scan lost the loose P1 line
        # to SIGPIPE and said PASS (fixed in codex-review.yml by #484).
        out, _ = self.run_probe('bigloose')
        self.assertEqual(out['state'], 'mismatch', out)
        self.assertTrue(out['detail'].startswith('clean: '), out['detail'])

    def test_wrong_verdicts_and_parser_drift_are_mismatch(self):
        for mode, case in (('missed', 'bug'), ('wrongfile', 'bug'), ('loosefmt', 'bug'),
                           ('offtopic', 'bug'), ('noisyclean', 'clean')):
            with self.subTest(mode=mode):
                out, _ = self.run_probe(mode)
                self.assertEqual(out['state'], 'mismatch')
                self.assertTrue(out['detail'].startswith(f'{case}: '), out['detail'])


FAKE_GH = r'''#!/bin/sh
echo "$*" >> "@LOG@"
case "$*" in
  "api --paginate "*) [ "$LIST_FAILS" = 1 ] && exit 1; [ -n "$OPEN" ] && printf '%s\n' $OPEN ;;
  "api repos/"*"/labels/"*)
    case "$LABEL_STATE" in
      exists) exit 0 ;;
      missing) echo "gh: Not Found (HTTP 404)" >&2; exit 1 ;;
      *) echo "gh: Server Error (HTTP 500)" >&2; exit 1 ;;
    esac ;;
  "api -X POST "*) exit 0 ;;
  "api repos/"*) [ "$JOBS" = fail ] && exit 1; echo "$JOBS" ;;
esac
exit 0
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
                    'WATCHDOG_MINUTES': '0', 'POLL_SECONDS': '0', 'JOBS': 'queued/', 'LABEL_STATE': 'exists'}
            base['GITHUB_OUTPUT'] = str(root / 'ghout')
            base.update(env)
            done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', script],
                                  cwd=root, env=base, capture_output=True, text=True, timeout=60)
            log = (root / 'log').read_text() if (root / 'log').exists() else ''
            self._last_out = done.stdout + done.stderr
            self._last_ghout = (root / 'ghout').read_text() if (root / 'ghout').exists() else ''
            return done.returncode, log

    def test_issues_are_found_and_made_by_label(self):
        for script in (REPORT, WATCHDOG_ALERT):
            with self.subTest(script=script[:40]):
                rc, log = self.run_script(script, STATE='mismatch', STATUS='queued/')
                self.assertEqual(rc, 1)
                self.assertIn('labels=codex-canary', log)
                self.assertIn('github-actions[bot]', script)
                self.assertIn('issue create --repo mctlhq/.github --title', log)
                self.assertIn('--label codex-canary', log)
                self.assertNotIn('-X POST', log)

    def test_missing_label_is_created_first(self):
        rc, log = self.run_script(REPORT, STATE='mismatch', LABEL_STATE='missing')
        self.assertEqual(rc, 1)
        self.assertLess(log.index('-X POST'), log.index('issue create'))

    def test_unreadable_label_opens_nothing(self):
        for script in (REPORT, WATCHDOG_ALERT):
            with self.subTest(script=script[:40]):
                rc, log = self.run_script(script, STATE='mismatch', STATUS='queued/', LABEL_STATE='error')
                self.assertNotEqual(rc, 0)
                self.assertNotIn('issue create', log)
                self.assertNotIn('-X POST', log)

    def test_report_credits_gives_the_workspace_owner_a_next_step(self):
        rc, log = self.run_script(REPORT, STATE='codex-error',
                                  DETAIL='clean: codex exec exited 1 (hint: credits)')
        self.assertEqual(rc, 1)
        self.assertIn('refill credits', log)

    def test_report_ok_closes_an_open_issue(self):
        rc, log = self.run_script(REPORT, STATE='ok', OPEN='7')
        self.assertEqual(rc, 0)
        self.assertIn('issue close 7', log)

    def test_report_ok_closes_every_duplicate(self):
        rc, log = self.run_script(REPORT, STATE='ok', OPEN='9 7')
        self.assertEqual(rc, 0)
        self.assertIn('issue close 7', log)
        self.assertIn('issue close 9', log)

    def test_report_failure_comments_on_the_oldest_match(self):
        rc, log = self.run_script(REPORT, STATE='mismatch', OPEN='9 7')
        self.assertEqual(rc, 1)
        self.assertIn('issue comment 7', log)
        self.assertNotIn('issue create', log)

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
        for status in ('in_progress/mini-1', 'in_progress/', 'completed/mini-1'):
            with self.subTest(status=status):
                rc, log = self.run_script(WATCHDOG, JOBS=status)
                self.assertEqual(rc, 0)
                self.assertIn('offline=false', self._last_ghout)
                self.assertNotIn('issue', log)

    def test_watchdog_does_not_count_a_runnerless_end_as_pickup(self):
        rc, log = self.run_script(WATCHDOG, JOBS='completed/')
        self.assertEqual(rc, 0)
        self.assertIn('without a runner', self._last_out)
        self.assertNotIn('picked up', self._last_out)

    def test_watchdog_flags_a_queued_probe_without_touching_issues(self):
        rc, log = self.run_script(WATCHDOG, JOBS='queued/')
        self.assertEqual(rc, 0)
        self.assertIn('offline=true', self._last_ghout)
        self.assertIn('status=queued/', self._last_ghout)
        self.assertNotIn('issue', log)

    def test_watchdog_unread_status_is_not_offline(self):
        for jobs in ('fail', 'absent'):
            with self.subTest(jobs=jobs):
                rc, log = self.run_script(WATCHDOG, JOBS=jobs)
                self.assertEqual(rc, 1)
                self.assertNotIn('offline=true', self._last_ghout)

    def test_offline_alert_opens_or_comments(self):
        rc, log = self.run_script(WATCHDOG_ALERT, STATUS='queued/')
        self.assertEqual(rc, 1)
        self.assertIn('issue create', log)
        rc, log = self.run_script(WATCHDOG_ALERT, STATUS='queued/', OPEN='9 7')
        self.assertEqual(rc, 1)
        self.assertIn('issue comment 7', log)

    def test_offline_alert_failed_listing_opens_nothing(self):
        rc, log = self.run_script(WATCHDOG_ALERT, STATUS='queued/', LIST_FAILS='1')
        self.assertNotEqual(rc, 0)
        self.assertNotIn('issue create', log)

if __name__ == '__main__':
    unittest.main()
