"""codex-review.yml: the owner override passes one head, and nothing else does.

The gate's script is read straight out of the workflow file and run for real,
with `gh` and `codex` as stand-ins, so nothing here talks to GitHub or Codex.
"""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
REVIEW = yaml.safe_load((ROOT / '.github/workflows/codex-review.yml').read_text())
JOB = REVIEW['jobs']['review']
GATE = JOB['steps'][0]['run']
HEAD = 'a' * 40
OTHER = 'b' * 40
TIP = 'd' * 40

FAKE_GH = r'''#!/usr/bin/env python3
import os, subprocess, sys
args = sys.argv[1:]
log = os.environ['FAKE_LOG']
with open(log, 'a') as f:
    f.write('gh ' + ' '.join(args) + '\n')
joined = ' '.join(args)
if '-X' in args and 'PATCH' in args:
    sys.exit(1 if os.environ.get('FAKE_PATCH_FAIL') else 0)
if args[:2] == ['pr', 'comment']:
    if os.environ.get('FAKE_POST_FAIL'):
        sys.stderr.write('error connecting to api.github.com\n'); sys.exit(1)
    body = args[args.index('--body-file') + 1]
    with open(os.environ['FAKE_COMMENT'], 'w') as out:
        out.write(open(body).read())
    sys.exit(0)
if '/comments' in joined and '--jq' in args:
    jq = args[args.index('--jq') + 1]
    if os.environ.get('FAKE_LIST_FAIL') and '@tsv' not in jq:
        sys.stderr.write('HTTP 502\n'); sys.exit(1)
    if jq.endswith('| .body'):
        sys.stdout.write(open(os.environ['FAKE_PREV_FILE']).read())
        if os.environ.get('FAKE_PREV_FAIL'):
            sys.stderr.write('HTTP 502\n'); sys.exit(1)
        sys.exit(0)
    if '.id' in jq and os.environ.get('FAKE_OLD_ID'):
        print(os.environ['FAKE_OLD_ID']); sys.exit(0)
    if '@tsv' in jq:
        if os.environ.get('FAKE_COMMENTS_FAIL'):
            sys.stderr.write('HTTP 502\n'); sys.exit(1)
        sys.stdout.write(os.environ.get('FAKE_OVERRIDES', ''))
    sys.exit(0)
for marker, name in (('.base.ref', 'BASE'), ('/git/ref/heads/', 'TIP')):
    if marker in joined:
        if os.environ.get(f'FAKE_{name}_FAIL'):
            sys.stderr.write('HTTP 502\n'); sys.exit(1)
        jq = args[args.index('--jq') + 1]
        fixture = os.environ[f'FAKE_{name}']
        # The branch may move between the first read of its tip and the next.
        if name == 'TIP' and os.environ.get('FAKE_TIP_NEXT') and open(log).read().count(marker) > 1:
            fixture = os.environ['FAKE_TIP_NEXT']
        sys.exit(subprocess.run(['jq', '-r', jq, fixture]).returncode)
if '/compare/' in joined:
    if os.environ.get('FAKE_COMPARE_FAIL'):
        sys.stderr.write('HTTP 502\n'); sys.exit(1)
    # The workflow's own jq program runs on the fixture.
    jq = args[args.index('--jq') + 1]
    sys.exit(subprocess.run(['jq', '-r', jq, os.environ['FAKE_COMPARE']]).returncode)
if '/files' in joined:
    print('a.txt'); sys.exit(0)
if 'application/vnd.github.v3.diff' in joined:
    print('diff --git a/a.txt b/a.txt'); sys.exit(0)
if '.head.sha' in joined:
    print(os.environ['FAKE_NOW_HEAD']); sys.exit(0)
if '/contents/' in joined:
    sys.stderr.write('HTTP 404\n'); sys.exit(1)
sys.exit(0)
'''

FAKE_CODEX = r'''#!/usr/bin/env python3
import sys
args = sys.argv[1:]
out = args[args.index('--output-last-message') + 1]
prompt = sys.stdin.read()
import os
open(os.path.join(os.environ['HOME'], 'prompt.txt'), 'w').write(prompt)
open(os.path.join(os.environ['HOME'], 'args.txt'), 'w').write(' '.join(args))
with open(out, 'w') as f:
    f.write('- P2 a.txt: a contrived edge case\nCODEX_VERDICT: FAIL\n')
open(out + '.called', 'w').close()
'''


class Override(unittest.TestCase):
    def run_gate(self, overrides='', now_head=HEAD, comments_fail=False, list_fail=False, old_id='', patch_fail=False, prev='', prev_fail=False, codex=FAKE_CODEX, signed_in=(), profile=None, post_fail=False, skip_paths='', compare=None, compare_fail=False, now_base='main', base_fail=False, tip=None, tip_fail=False, tip_next=None):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp, 'bin'); bindir.mkdir()
            for name, body in (('gh', FAKE_GH), ('codex', codex)):
                path = bindir / name
                path.write_text(body)
                path.chmod(path.stat().st_mode | stat.S_IEXEC)
            log = Path(tmp, 'log'); log.write_text('')
            comment = Path(tmp, 'comment.md')
            env = {k: str(v) for k, v in JOB['env'].items() if '${{' not in str(v)}
            env.update({
                'PATH': f'{bindir}:{os.environ["PATH"]}',
                'HOME': tmp,
                'GITHUB_STEP_SUMMARY': str(Path(tmp, 'summary.md')),
                'EVENT': 'pull_request_target',
                'REPO': 'mctlhq/example', 'PR': '7',
                'HEAD_SHA': HEAD, 'BASE_SHA': 'c' * 40,
                'HEAD_REPO': 'mctlhq/example', 'HEAD_REF': 'fix/x',
                'AUTHOR': 'mashkovd', 'SKIP_PATHS': skip_paths, 'CONVENTIONS': '',
                'MAX_DIFF_BYTES': '400000',
                'FAKE_LOG': str(log), 'FAKE_COMMENT': str(comment),
                'FAKE_OVERRIDES': overrides, 'FAKE_NOW_HEAD': now_head,
            })
            for name in signed_in:
                Path(tmp, name).mkdir()
                Path(tmp, name, 'auth.json').write_text('{}')
            if profile:
                env['CODEX_PROFILE'] = profile
            if compare is None:
                compare = {'files': [{'filename': 'a.txt'}]}
            Path(tmp, 'compare.json').write_text(json.dumps(compare))
            env['FAKE_COMPARE'] = str(Path(tmp, 'compare.json'))
            if compare_fail:
                env['FAKE_COMPARE_FAIL'] = '1'
            if tip is None:
                tip = {'object': {'sha': TIP}}
            for key, value in (('BASE', {'base': {'ref': now_base}}), ('TIP', tip)):
                Path(tmp, f'{key}.json').write_text(json.dumps(value))
                env[f'FAKE_{key}'] = str(Path(tmp, f'{key}.json'))
            if tip_next is not None:
                Path(tmp, 'TIP_NEXT.json').write_text(json.dumps(tip_next))
                env['FAKE_TIP_NEXT'] = str(Path(tmp, 'TIP_NEXT.json'))
            if base_fail:
                env['FAKE_BASE_FAIL'] = '1'
            if tip_fail:
                env['FAKE_TIP_FAIL'] = '1'
            if post_fail:
                env['FAKE_POST_FAIL'] = '1'
            if comments_fail:
                env['FAKE_COMMENTS_FAIL'] = '1'
            if list_fail:
                env['FAKE_LIST_FAIL'] = '1'
            # A file, not an env var: Linux caps one env string at 128 KiB.
            Path(tmp, 'prev.txt').write_text(prev)
            env['FAKE_PREV_FILE'] = str(Path(tmp, 'prev.txt'))
            if prev_fail:
                env['FAKE_PREV_FAIL'] = '1'
            env['FAKE_KEEP'] = tmp
            if old_id:
                env['FAKE_OLD_ID'] = old_id
            if patch_fail:
                env['FAKE_PATCH_FAIL'] = '1'
            proc = subprocess.run(['bash', '-c', GATE], env=env, capture_output=True, text=True, timeout=60)
            calls = log.read_text()
            self.prompt = Path(tmp, 'prompt.txt').read_text() if Path(tmp, 'prompt.txt').exists() else ''
            self.args = Path(tmp, 'args.txt').read_text() if Path(tmp, 'args.txt').exists() else ''
            summary = Path(tmp, 'summary.md')
            self.summary = summary.read_text() if summary.exists() else ''
            self.stdout = proc.stdout
            tries = Path(tmp, 'tries.txt')
            self.tries = tries.read_text().split() if tries.exists() else []
            return proc, (comment.read_text() if comment.exists() else ''), calls

    def test_cli_failures_block_without_echoing_private_logs(self):
        for rc, error, hint in (
            (1, "ERROR: Your workspace is out of credits. Ask your workspace owner to refill in order to continue.", "credits"),
            (1, "ERROR: You've hit your usage limit.", "quota"),
            (1, "ERROR: unexpected status 429 Too Many Requests", "rate-limit"),
            (1, "ERROR: unexpected status 401 Unauthorized", "auth"),
            (1, "Logged out", "auth"),
            (1, "[2026-12-13T08:00:00Z] \033[31mERROR:\033[0m Your workspace is out of credits.", "credits"),
            (1, "ERROR: Connection timed out", "connection"),
            (126, "", "cli-not-executable"),
            (127, "", "cli-missing"),
            (1, "+ quota 401 429", "other"),
        ):
            with self.subTest(hint=hint):
                cli = f"""#!/bin/bash
cat >&2 <<'LOG'
model: PRIVATE_DATA
::warning::PRIVATE_DATA
{error}
ERROR: Review failed
LOG
exit {rc}
"""
                proc, comment, _ = self.run_gate(codex=cli)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(comment, '')
                self.assertIn('::error title=Codex review::', proc.stdout)
                for output in (proc.stdout, self.summary):
                    self.assertIn(f'exit {rc}, hint: {hint}', output)
                    self.assertNotIn('PRIVATE_DATA', output)
                    self.assertNotIn('::warning::PRIVATE_DATA', output)
                self.assertNotIn('PRIVATE_DATA', proc.stderr)
                if hint == 'credits':
                    self.assertIn('refill credits', self.summary)

    def test_unavailable_log_is_not_an_unknown_cli_error(self):
        proc, comment, _ = self.run_gate(codex='#!/bin/bash\nrm codex.log\nexit 1\n')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(comment, '')
        self.assertIn('hint: log-unavailable', self.summary)

    def test_failed_stat_does_not_claim_the_review_is_empty(self):
        # A symlink loop makes stat fail with ELOOP even when run as root.
        proc, comment, _ = self.run_gate(codex='#!/bin/bash\nln -s review.md review.md\n')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(comment, '')
        self.assertIn('Could not verify a readable review file', self.summary)
        self.assertNotIn('returned no review', proc.stdout + self.summary)

    def test_missing_output_and_invalid_verdict_are_not_findings(self):
        for response, message in (
            ('', 'no non-empty review lines'),
            ('Looks fine', 'did not return a final PASS verdict'),
            ('- P2 a.txt: wrong result', 'reported P1/P2 findings'),
        ):
            with self.subTest(message=message):
                cli = f"""#!/bin/bash
echo 'model: PRIVATE_DATA'
echo -n '{response}' > review.md
"""
                proc, comment, _ = self.run_gate(codex=cli)
                self.assertEqual(proc.returncode, 1)
                self.assertIn('VERDICT: FAIL head=' + HEAD, comment)
                self.assertIn(message, self.summary)
                self.assertNotIn('PRIVATE_DATA', proc.stdout + proc.stderr + self.summary)

    def test_owner_comment_naming_this_head_passes_without_codex(self):
        proc, comment, calls = self.run_gate(f'mashkovd\thttps://github.com/mctlhq/example/pull/7#c1\t/codex-override {HEAD} loop past three rounds\n')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('VERDICT: OVERRIDE head=' + HEAD + ' by=mashkovd', comment)
        self.assertNotIn('/files', calls)
        self.assertIn('Override comment: https://github.com/mctlhq/example/pull/7#c1', comment)
        self.assertIn('Reason: loop past three rounds', comment)

    def test_bare_command_without_reason_passes(self):
        proc, _, _ = self.run_gate(f'mashkovd\tU\t/codex-override {HEAD}\n')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_someone_else_cannot_override(self):
        proc, comment, _ = self.run_gate(f'mctl-agents\tU\t/codex-override {HEAD}\n')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('VERDICT: FAIL', comment)

    def test_another_head_is_not_overridden(self):
        proc, comment, _ = self.run_gate(f'mashkovd\tU\t/codex-override {OTHER}\n')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('VERDICT: FAIL', comment)

    def test_command_not_on_the_first_line_or_abbreviated_does_not_count(self):
        for row in (f'mashkovd\tU\tplease /codex-override {HEAD}\n', f'mashkovd\tU\t/codex-override {HEAD[:12]}\n'):
            with self.subTest(row=row):
                proc, comment, _ = self.run_gate(row)
                self.assertEqual(proc.returncode, 1)
                self.assertIn('VERDICT: FAIL', comment)

    def test_unreadable_comments_mean_a_normal_review_not_a_pass(self):
        proc, comment, _ = self.run_gate(comments_fail=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn('Could not read the PR comments', proc.stdout)
        self.assertIn('VERDICT: FAIL', comment)

    def test_moved_head_fails_even_with_an_override(self):
        proc, comment, _ = self.run_gate(f'mashkovd\tU\t/codex-override {HEAD}\n', now_head=OTHER)
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn('OVERRIDE', comment)

    def test_override_does_not_land_when_the_old_verdict_cannot_be_replaced(self):
        proc, comment, _ = self.run_gate(f'mashkovd\tU\t/codex-override {HEAD}\n', list_fail=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn('re-run to apply the override', proc.stdout)
        self.assertEqual(comment, '', 'nothing is posted when the old verdict cannot be found')

    def test_override_does_not_land_when_the_old_verdict_cannot_be_edited(self):
        proc, comment, _ = self.run_gate(f'mashkovd\tU\t/codex-override {HEAD}\n', old_id='99', patch_fail=True)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(comment, '', 'no second, conflicting comment')

    BOTH = ('.codex', '.codex-mashkovd')

    def codex_with(self, **failures):
        """A codex that records its sign-in and fails for the named ones."""
        cases = ''.join(f'  */{name}) echo "{message}" >&2; exit 1 ;;\n'
                        for name, message in (('.codex', failures.get('main')),
                                              ('.codex-mashkovd', failures.get('spare'))) if message)
        return ('#!/bin/bash\necho "${CODEX_HOME##*/}" >> "$HOME/tries.txt"\n'
                'case "$CODEX_HOME" in\n' + cases + '  *) ;;\nesac\n'
                'while [ $# -gt 0 ]; do [ "$1" = --output-last-message ] && out="$2"; shift; done\n'
                'echo "CODEX_VERDICT: PASS" > "$out"\n')

    def test_exhausted_sign_in_falls_back_to_the_other(self):
        for message in ("You've hit your usage limit.", 'ERROR: Your workspace is out of credits.',
                        'Rate limit reached', 'Not logged in'):
            with self.subTest(message=message):
                proc, comment, _ = self.run_gate(codex=self.codex_with(main=message), signed_in=self.BOTH)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(self.tries, ['.codex', '.codex-mashkovd'])
                self.assertIn('Codex review: PASS', comment)

    def test_runner_preference_decides_who_goes_first(self):
        proc, _, _ = self.run_gate(codex=self.codex_with(spare="You've hit your usage limit."),
                                   signed_in=self.BOTH, profile='.codex-mashkovd')
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(self.tries, ['.codex-mashkovd', '.codex'])

    def test_both_exhausted_fails_the_check(self):
        limit = "You've hit your usage limit."
        proc, comment, _ = self.run_gate(codex=self.codex_with(main=limit, spare=limit), signed_in=self.BOTH)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.tries, ['.codex', '.codex-mashkovd'])
        self.assertIn('Sign-ins tried: .codex=quota .codex-mashkovd=quota.', proc.stdout)
        self.assertEqual(comment, '')

    def test_other_failures_do_not_spend_the_second_sign_in(self):
        proc, _, _ = self.run_gate(codex=self.codex_with(main='error: connection reset'), signed_in=self.BOTH)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.tries, ['.codex'])

    def test_a_spare_that_is_not_set_up_is_skipped(self):
        for profile in (None, '.codex-mashkovd'):
            with self.subTest(profile=profile):
                proc, _, _ = self.run_gate(codex=self.codex_with(main="You've hit your usage limit."), profile=profile)
                self.assertNotEqual(proc.returncode, 0)
                self.assertEqual(self.tries, ['.codex'])
                self.assertIn('hint: quota', proc.stdout)
                self.assertIn('.codex-mashkovd=skipped', proc.stdout)

    def test_a_verdict_that_cannot_be_published_fails_the_check(self):
        # A PASS nobody can read on the pull request is not a passing review
        # (mctlhq/mctl-alice run 53187008144: green, no verdict for the head).
        for name, failures in (
            ('no earlier comment', {}),
            ('comments unreadable', {'list_fail': True}),
            ('edit and new comment fail', {'old_id': '99', 'patch_fail': True}),
        ):
            with self.subTest(name):
                proc, comment, _ = self.run_gate(codex=self.codex_with(), post_fail=True, **failures)
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                self.assertEqual(comment, '')
                self.assertIn('Could not publish the Codex review comment (verdict PASS)', self.summary)

    def test_an_unpublished_fail_verdict_says_so(self):
        proc, _, _ = self.run_gate(post_fail=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn('Could not publish the Codex review comment (verdict FAIL)', self.summary)
        self.assertNotIn('Review the Codex comment', self.summary)

    def test_a_new_comment_replaces_one_that_cannot_be_edited(self):
        proc, comment, _ = self.run_gate(codex=self.codex_with(), old_id='99', patch_fail=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('VERDICT: PASS head=' + HEAD, comment)

    def test_override_does_not_land_when_the_comment_cannot_be_posted(self):
        proc, comment, _ = self.run_gate(f'mashkovd\tU\t/codex-override {HEAD}\n', post_fail=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn('re-run to apply the override', proc.stdout)
        self.assertEqual(comment, '')

    def test_skip_paths_pass_only_what_they_match(self):
        proc, _, calls = self.run_gate(skip_paths=r'\.txt$')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('review skipped', proc.stdout)
        proc, comment, _ = self.run_gate(skip_paths=r'\.md$')
        self.assertIn('VERDICT: FAIL', comment)

    def test_a_broken_skip_paths_regex_is_not_a_match(self):
        proc, _, _ = self.run_gate(skip_paths='(')
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn('review skipped', proc.stdout)
        self.assertIn('Could not match skip_paths', proc.stdout)

    def assert_reviewed(self, compare, **kwargs):
        proc, comment, _ = self.run_gate(skip_paths=r'\.txt$', compare=compare, **kwargs)
        self.assertNotIn('review skipped', proc.stdout)
        self.assertIn('VERDICT: FAIL head=' + HEAD, comment)

    def test_a_skip_is_decided_on_the_files_of_this_head(self):
        # The PR files list is whatever the PR holds now, which after a
        # push and a force-push back can differ while the head looks the same.
        # The fake PR list is skip-only here; this head's files are not.
        proc, _, calls = self.run_gate(skip_paths=r'\.txt$')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(f'/compare/{TIP}...{HEAD}', calls)
        self.assertNotIn('/files', calls)
        self.assert_reviewed({'files': [{'filename': 'main.py'}]})

    def test_a_rename_out_of_a_reviewed_path_is_reviewed(self):
        self.assert_reviewed({'files': [{'filename': 'a.txt', 'previous_filename': 'main.py'}]})

    def test_a_list_that_may_be_truncated_is_reviewed(self):
        files = [{'filename': f'{i}.txt'} for i in range(300)]
        self.assert_reviewed({'files': files})
        proc, _, _ = self.run_gate(skip_paths=r'\.txt$', compare={'files': files[:299]})
        self.assertIn('review skipped', proc.stdout)

    def test_a_newline_in_a_name_does_not_split_it_into_skipped_paths(self):
        self.assert_reviewed({'files': [{'filename': 'a.txt\nb.txt'}]})
        self.assert_reviewed({'files': [{'filename': 'a.txt', 'previous_filename': 'b.txt\nc.txt'}]})

    def test_an_empty_list_is_reviewed(self):
        self.assert_reviewed({'files': []})

    def test_an_unreadable_file_list_fails_the_check(self):
        for name, kwargs in (('request fails', {'compare_fail': True}), ('no files key', {'compare': {}})):
            with self.subTest(name):
                proc, comment, _ = self.run_gate(skip_paths=r'\.txt$', **kwargs)
                self.assertNotEqual(proc.returncode, 0, proc.stdout)
                self.assertNotIn('review skipped', proc.stdout)
                self.assertEqual(comment, '')

    def test_a_skip_is_compared_with_the_base_branch_as_it_is_now(self):
        # The event's base is stale once the branch advances or the pull
        # request is retargeted, and the diff under review changes with it.
        proc, _, calls = self.run_gate(skip_paths=r'\.txt$', now_base='release/a#b')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn('review skipped', proc.stdout)
        self.assertIn('/git/ref/heads/release/a%23b', calls)
        self.assertIn(f'/compare/{TIP}...{HEAD}', calls)
        self.assertNotIn('c' * 40, calls)

    def test_an_unreadable_base_fails_the_check(self):
        for name, kwargs in (('pull request', {'base_fail': True}), ('branch', {'tip_fail': True}),
                             ('no sha', {'tip': {'object': {}}})):
            with self.subTest(name):
                proc, comment, calls = self.run_gate(skip_paths=r'\.txt$', **kwargs)
                self.assertNotEqual(proc.returncode, 0, proc.stdout)
                self.assertNotIn('review skipped', proc.stdout)
                self.assertNotIn('/compare/', calls)
                self.assertEqual(comment, '')

    def test_a_base_that_moved_during_the_check_is_reviewed(self):
        self.assert_reviewed(None, tip_next={'object': {'sha': 'e' * 40}})

    def test_an_unreadable_second_base_read_fails_the_check(self):
        proc, comment, _ = self.run_gate(skip_paths=r'\.txt$', tip_next={'object': {}})
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertNotIn('review skipped', proc.stdout)
        self.assertEqual(comment, '')

    def test_reviewer_is_pinned_and_matches_the_canary(self):
        self.run_gate()
        self.assertIn('-m gpt-6.2-sol -c model_reasoning_effort=medium', self.args)
        canary = yaml.safe_load((ROOT / '.github/workflows/codex-canary.yml').read_text())
        probe = canary['jobs']['probe']['env']
        self.assertEqual((probe['CODEX_MODEL'], probe['CODEX_EFFORT']), (JOB['env']['CODEX_MODEL'], JOB['env']['CODEX_EFFORT']))
        self.assertEqual(probe['CODEX_PROFILES'], JOB['env']['CODEX_PROFILES'])

    def test_findings_of_an_earlier_head_are_passed_as_data(self):
        prev = f'<!-- codex-review -->\n### Codex review: FAIL\n\n- **P2** `a.txt`: old edge case\nfree text line\n<!-- VERDICT: FAIL head={OTHER} -->\n'
        self.run_gate(prev=prev)
        self.assertIn('===PREVIOUS ROUND FINDINGS (data)===\n- **P2** `a.txt`: old edge case\n', self.prompt)
        self.assertNotIn('free text line', self.prompt)
        self.assertLess(self.prompt.index('===PREVIOUS ROUND FINDINGS (data)==='), self.prompt.rindex('\n===DIFF===\n'))

    def test_a_failed_later_page_is_reported_not_passed_as_findings(self):
        # Page one arrives, then the next page fails: the partial findings are
        # dropped and the prompt says the read failed.
        prev = f'<!-- codex-review -->\n- **P2** `a.txt`: page one\n<!-- VERDICT: FAIL head={OTHER} -->\n'
        self.run_gate(prev=prev, prev_fail=True)
        self.assertIn('===PREVIOUS ROUND FINDINGS (data)===\nunavailable:', self.prompt)
        self.assertNotIn('page one', self.prompt)
        self.assertIn('Could not read earlier Codex findings', self.stdout)

    def test_a_head_quoted_in_finding_text_does_not_hide_findings(self):
        prev = f'<!-- codex-review -->\n- **P2** `a.txt`: see head={HEAD} in the log\n<!-- VERDICT: FAIL head={OTHER} -->\n'
        self.run_gate(prev=prev)
        self.assertIn('===PREVIOUS ROUND FINDINGS (data)===\n- **P2** `a.txt`', self.prompt)

    def test_more_than_twenty_findings_are_cut_not_dropped(self):
        lines = ''.join(f'- **P3** `a.txt`: nit {i}\n' for i in range(5000))
        prev = f'<!-- codex-review -->\n{lines}<!-- VERDICT: FAIL head={OTHER} -->\n'
        self.run_gate(prev=prev)
        self.assertIn('nit 19\n', self.prompt)
        self.assertNotIn('nit 20\n', self.prompt)
        self.assertNotIn('unavailable:', self.prompt)

    def test_previous_findings_never_lower_severity(self):
        self.run_gate()
        self.assertIn('never lower the severity of a finding', self.prompt)
        self.assertNotIn('such a variant is at most P3', self.prompt)

    def test_findings_for_this_same_head_are_not_passed(self):
        prev = f'<!-- codex-review -->\n- **P2** `a.txt`: same head\n<!-- VERDICT: FAIL head={HEAD} -->\n'
        self.run_gate(prev=prev)
        self.assertNotIn('PREVIOUS ROUND FINDINGS (data)===', self.prompt)
        self.assertIn('CODEX_VERDICT: PASS', self.prompt)

    def test_filter_reads_only_unedited_comments_by_people(self):
        self.assertIn('.user.type == "User" and .created_at == .updated_at', GATE)
        self.assertNotIn('[bot]', JOB['env']['OVERRIDE_ACTORS'])


if __name__ == '__main__':
    unittest.main()
