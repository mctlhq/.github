"""The private-repository push detector (private-push-detector.yml).

Both ways for every finding: a converged push is clean, and each violation or
unreadable input fails the job. Unreadable is never clean.

The program under test is read out of the workflow file itself and run against a
stand-in `gh` serving canned API responses shaped like the real ones.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows" / "private-push-detector.yml"
WORKFLOW_DOC = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
JOB = WORKFLOW_DOC["jobs"]["detect"]
STEP = next(s for s in JOB["steps"] if s.get("id") == "inspect")

REPO = "mctlhq/foo"
BEFORE, AFTER, HEAD = "a" * 40, "b" * 40, "c" * 40
FEATURE = "d" * 40
MERGED = "2026-12-20T12:00:00Z"
EARLIER, LATER = "2026-12-20T11:00:00Z", "2026-12-20T13:00:00Z"

COMPARE = f"repos/{REPO}/compare/{BEFORE}...{AFTER}?per_page=100"
RUNS = f"repos/{REPO}/actions/runs?head_sha={HEAD}&per_page=100"
REVIEWS = f"repos/{REPO}/pulls/7/reviews?per_page=100"
COMMENTS = f"repos/{REPO}/issues/7/comments?per_page=100"
ISSUES = f"repos/{REPO}/issues?state=open&per_page=100"
NEW_ISSUE = f"repos/{REPO}/issues"


def jobs_path(run_id):
    return f"repos/{REPO}/actions/runs/{run_id}/jobs?filter=all&per_page=100"


def pulls_path(sha):
    return f"repos/{REPO}/commits/{sha}/pulls?per_page=100"


FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
route = next((a for a in args if a.startswith("repos/")), None)
method = args[args.index("-X") + 1] if "-X" in args else "GET"
body = sys.stdin.read() if "--input" in args else ""
with open(os.environ["GH_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({"method": method, "route": route, "body": body}) + "\\n")
routes = json.load(open(os.environ["GH_ROUTES"], encoding="utf-8"))
key = route if method == "GET" else method + " " + route
if key not in routes:
    sys.stderr.write("unrouted " + key)
    sys.exit(4)
entry = routes[key]
if "seq" in entry:
    seen = sum(1 for line in open(os.environ["GH_LOG"]) if json.loads(line)["route"] == route)
    entry = entry["seq"][min(seen, len(entry["seq"])) - 1]
if "error" in entry:
    sys.stderr.write("gh: ::error::echoed-text (HTTP %d)\\n" % entry["error"])
    sys.exit(1)
if "raw" in entry:
    sys.stdout.write(entry["raw"])
elif "pages" in entry:
    sys.stdout.write(json.dumps(entry["pages"]))
else:
    sys.stdout.write(json.dumps(entry["json"]))
"""


def pull(number=7, head=HEAD, merged=MERGED, base="main"):
    return {"number": number, "merged_at": merged, "head": {"sha": head},
            "base": {"ref": base, "repo": {"full_name": REPO}}}


def compare(shas, status="ahead", total=None):
    return {"pages": [{"status": status, "total_commits": len(shas) if total is None else total,
                       "commits": [{"sha": sha} for sha in shas]}]}


def listing(*items):
    return {"pages": [list(items)]}


def run(run_id, *reviewers):
    return {"id": run_id, "referenced_workflows": [
        {"path": f"mctlhq/.github/.github/workflows/{name}.yml@{'e' * 40}"} for name in reviewers]}


def counted(key, *items, total=None):
    return {"pages": [{"total_count": len(items) if total is None else total, key: list(items)}]}


def job(conclusion="success", name="claude-review / review", at=EARLIER):
    return {"name": name, "status": "completed", "conclusion": conclusion, "completed_at": at}


def caller(name):
    return (f"on: pull_request\njobs:\n  x:\n"
            f"    uses: mctlhq/.github/.github/workflows/{name}.yml@main\n")


class Harness(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / "bin").mkdir()
        fake = self.dir / "bin" / "gh"
        fake.write_text(FAKE_GH, encoding="utf-8")
        fake.chmod(0o755)
        self.event = {
            "ref": "refs/heads/main", "before": BEFORE, "after": AFTER, "forced": False,
            "repository": {"default_branch": "main"}, "sender": {"login": "mashkovd"},
            "commits": [{"id": AFTER, "message": "$(touch pwned) ::error::injected"}],
        }
        # A converged push: one merge commit of one reviewed pull request.
        self.routes = {
            COMPARE: compare([AFTER]),
            pulls_path(AFTER): listing(pull()),
            RUNS: counted("workflow_runs", run(1, "claude-review"), run(2, "codex-review"),
                          {"id": 3, "referenced_workflows": []}),
            jobs_path(1): counted("jobs", job(name="claude-review / gate"), job()),
            jobs_path(2): counted("jobs", job(name="codex-review / review")),
            REVIEWS: listing(),
            COMMENTS: listing(),
            ISSUES: listing(),
            f"POST {NEW_ISSUE}": {"json": {"number": 1}},
        }
        self.callers("claude-review", "codex-review")

    def callers(self, *names, ref=None):
        for sha in (ref,) if ref else (BEFORE, AFTER):
            self.routes[f"repos/{REPO}/commits/{sha}?per_page=1"] = {"json": {}}
            entries = [{"name": f"{name}.yml", "type": "file"} for name in names]
            self.routes[f"repos/{REPO}/contents/.github/workflows?ref={sha}"] = {"json": entries}
            for name in names:
                path = f"repos/{REPO}/contents/.github/workflows/{name}.yml?ref={sha}"
                self.routes[path] = {"raw": caller(name)}

    def detect(self, event_name="push"):
        for name in ("routes.json", "gh.log", "event.json", "summary"):
            (self.dir / name).write_text("", encoding="utf-8")
        (self.dir / "routes.json").write_text(json.dumps(self.routes), encoding="utf-8")
        (self.dir / "event.json").write_text(json.dumps(self.event), encoding="utf-8")
        env = {
            "PATH": f"{self.dir / 'bin'}{os.pathsep}{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
            "REPO": REPO, "RUN_URL": "https://example.invalid/run", "RETRY_SECONDS": "0",
            "GITHUB_EVENT_NAME": event_name, "GITHUB_EVENT_PATH": str(self.dir / "event.json"),
            "GITHUB_STEP_SUMMARY": str(self.dir / "summary"),
            "GH_ROUTES": str(self.dir / "routes.json"), "GH_LOG": str(self.dir / "gh.log"),
        }
        done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", STEP["run"]],
                              env=env, capture_output=True, text=True, cwd=self.dir)
        self.out = done.stdout + done.stderr
        self.calls = [json.loads(line) for line in (self.dir / "gh.log").read_text().splitlines()]
        self.writes = [(c["route"], json.loads(c["body"])) for c in self.calls if c["method"] != "GET"]
        self.summary = (self.dir / "summary").read_text()
        self.assertNotIn("unrouted", self.out)
        self.assertNotIn("Traceback", self.out)
        return done.returncode

    def assert_clean(self):
        self.assertEqual(self.detect(), 0, self.out)
        self.assertIn("Result: CLEAN", self.out)
        self.assertEqual(self.writes, [])

    def assert_violation(self, *keys):
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("Result: VIOLATION", self.out)
        self.assertEqual(len(self.writes), 1, self.out)
        body = self.writes[0][1]["body"]
        found = [line.split("<!-- finding:")[1].split(" -->")[0]
                 for line in body.splitlines() if "<!-- finding:" in line]
        self.assertEqual(sorted(found), sorted(keys), self.out)
        return body

    def assert_unknown(self, *needles):
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("Result: UNKNOWN", self.out)
        self.assertNotIn("CLEAN", self.summary)
        self.assertEqual(self.writes, [], self.out)
        for needle in needles:
            self.assertIn(needle, self.out)


class Clean(Harness):
    def test_reviewed_pull_request_is_clean(self):
        self.assert_clean()

    def test_branch_commits_of_a_merged_pull_request_are_clean(self):
        self.routes[COMPARE] = compare([FEATURE, AFTER])
        self.routes[pulls_path(FEATURE)] = listing(pull())
        self.assert_clean()

    def test_rerun_that_passed_before_the_merge_wins(self):
        self.routes[jobs_path(1)] = counted(
            "jobs", job("failure", at="2026-12-20T10:00:00Z"), job(), job("cancelled", at=MERGED),
            job("skipped", at=MERGED))
        self.assert_clean()

    def test_other_branch_is_not_applicable(self):
        self.event["ref"] = "refs/heads/feature"
        self.assertEqual(self.detect(), 0, self.out)
        self.assertEqual(self.calls, [])
        self.assertIn("NOT APPLICABLE", self.summary)

    def test_late_pull_request_link_is_retried(self):
        self.routes[pulls_path(AFTER)] = {"seq": [listing(), listing(pull())]}
        self.assert_clean()


class Violations(Harness):
    def test_direct_commit(self):
        self.routes[pulls_path(AFTER)] = listing()
        body = self.assert_violation(f"direct:{AFTER}")
        self.assertNotIn("touch pwned", body + self.out + self.summary)
        self.assertFalse((self.dir / "pwned").exists())

    def test_direct_commit_on_top_of_a_merge(self):
        self.routes[COMPARE] = compare([AFTER, FEATURE])
        self.event["commits"] = [{"id": AFTER}, {"id": FEATURE}]
        self.routes[pulls_path(FEATURE)] = listing()
        self.assert_violation(f"direct:{FEATURE}")

    def test_unmerged_or_other_base_pull_request_does_not_count(self):
        self.routes[pulls_path(AFTER)] = listing(pull(merged=None), pull(8, base="release"))
        self.assert_violation(f"direct:{AFTER}")

    def test_forced_flag(self):
        self.event["forced"] = True
        self.assert_violation(f"force-push:{BEFORE}:{AFTER}")

    def test_diverged_range_without_the_flag(self):
        self.routes[COMPARE] = compare([AFTER], status="diverged")
        self.assert_violation(f"force-push:{BEFORE}:{AFTER}")

    def test_reset_to_an_older_commit(self):
        self.routes[COMPARE] = compare([], status="behind")
        self.event["commits"] = []
        self.assert_violation(f"force-push:{BEFORE}:{AFTER}")

    def test_failed_reviews(self):
        self.routes[jobs_path(1)] = counted("jobs", job("failure"))
        self.routes[jobs_path(2)] = counted("jobs", job("timed_out", "codex-review / review"))
        self.assert_violation("review-failed:7:claude-review", "review-failed:7:codex-review")

    def test_latest_answer_before_the_merge_is_the_verdict(self):
        self.routes[jobs_path(1)] = counted(
            "jobs", job("success", at="2026-12-20T10:00:00Z"), job("failure"))
        self.assert_violation("review-failed:7:claude-review")

    def test_verdict_after_the_merge_does_not_count(self):
        self.routes[jobs_path(2)] = counted("jobs", job(name="codex-review / review", at=LATER))
        self.assert_violation("review-missing:7:codex-review")

    def test_skipped_review_is_not_a_review(self):
        self.routes[jobs_path(1)] = counted("jobs", job("skipped"))
        self.assert_violation("review-missing:7:claude-review")

    def test_no_run_at_all(self):
        self.routes[RUNS] = counted("workflow_runs")
        self.assert_violation("review-missing:7:claude-review", "review-missing:7:codex-review")

    def test_claude_requested_changes_with_a_green_job(self):
        self.routes[REVIEWS] = listing(
            {"user": {"login": "claude[bot]", "type": "Bot"}, "commit_id": HEAD,
             "state": "CHANGES_REQUESTED", "submitted_at": EARLIER})
        self.assert_violation("changes-requested:7")

    def test_later_approval_supersedes_requested_changes(self):
        review = {"user": {"login": "claude[bot]", "type": "Bot"}, "commit_id": HEAD}
        self.routes[REVIEWS] = listing(
            dict(review, state="CHANGES_REQUESTED", submitted_at="2026-12-20T10:00:00Z"),
            dict(review, state="APPROVED", submitted_at=EARLIER))
        self.assert_clean()

    def test_self_edit_skip_is_green_but_not_a_review(self):
        self.routes[COMMENTS] = listing(
            {"user": {"login": "github-actions[bot]"},
             "body": f"<!-- claude-review:self-edit:{HEAD} -->\nNo review."})
        self.assert_violation("review-missing:7:claude-review")
        self.routes[REVIEWS] = listing(
            {"user": {"login": "claude[bot]", "type": "Bot"}, "commit_id": HEAD,
             "state": "APPROVED", "submitted_at": EARLIER})
        self.assert_clean()

    def test_self_edit_with_a_red_job_is_one_finding(self):
        self.routes[jobs_path(1)] = counted("jobs", job("failure"))
        self.routes[COMMENTS] = listing(
            {"user": {"login": "github-actions[bot]"}, "body": f"<!-- claude-review:self-edit:{HEAD} -->"})
        self.assert_violation("review-failed:7:claude-review")

    def test_self_edit_notice_for_an_older_head_or_by_a_person_is_ignored(self):
        self.routes[COMMENTS] = listing(
            {"user": {"login": "github-actions[bot]"},
             "body": f"<!-- claude-review:self-edit:{FEATURE} -->"},
            {"user": {"login": "someone"}, "body": f"<!-- claude-review:self-edit:{HEAD} -->"})
        self.assert_clean()

    def test_repository_without_a_review_caller(self):
        self.callers()
        self.routes[RUNS] = counted("workflow_runs")
        body = self.assert_violation("no-review-caller")
        self.assertIn("NOT REVIEWABLE", body)

    def test_missing_workflow_directory_is_no_caller(self):
        for sha in (BEFORE, AFTER):
            self.routes[f"repos/{REPO}/contents/.github/workflows?ref={sha}"] = {"error": 404}
        self.routes[RUNS] = counted("workflow_runs")
        self.assert_violation("no-review-caller")

    def test_commented_out_caller_is_no_caller(self):
        self.callers("claude-review")
        for sha in (BEFORE, AFTER):
            self.routes[f"repos/{REPO}/contents/.github/workflows/claude-review.yml?ref={sha}"] = {
                "raw": "#   uses: mctlhq/.github/.github/workflows/claude-review.yml@main\n"}
        self.routes[RUNS] = counted("workflow_runs")
        self.assert_violation("no-review-caller")

    def test_caller_removed_by_the_push_is_still_expected(self):
        self.callers(ref=AFTER)
        self.routes[RUNS] = counted("workflow_runs")
        self.assert_violation("review-missing:7:claude-review", "review-missing:7:codex-review")

    def test_only_the_callers_present_are_expected(self):
        self.callers("claude-review")
        self.routes[RUNS] = counted("workflow_runs", run(1, "claude-review"))
        self.assert_clean()


class Unknowns(Harness):
    def test_every_failed_read(self):
        converged = dict(self.routes)
        reads = [k for k in converged if not k.startswith("POST") and k != ISSUES]
        for route in reads:
            with self.subTest(route=route):
                self.routes = dict(converged, **{route: {"error": 502}})
                self.assert_unknown("HTTP 502")
                self.assertNotIn("echoed-text", self.out)

    def test_unreadable_pulls_is_not_a_direct_commit(self):
        self.routes[pulls_path(AFTER)] = {"error": 422}
        self.assert_unknown("HTTP 422")

    def test_unreadable_runs_is_not_a_missing_review(self):
        self.routes[RUNS] = {"error": 403}
        self.assert_unknown("HTTP 403")

    def test_missing_commit_is_not_an_empty_workflow_directory(self):
        self.routes[f"repos/{REPO}/commits/{BEFORE}?per_page=1"] = {"error": 404}
        self.assert_unknown("HTTP 404")

    def test_malformed_body(self):
        self.routes[RUNS] = {"raw": "<html>"}
        self.assert_unknown("malformed JSON")

    def test_short_commit_range(self):
        self.routes[COMPARE] = compare([AFTER], total=2)
        self.assert_unknown("read 1 of 2 commits")

    def test_short_job_list(self):
        self.routes[jobs_path(1)] = counted("jobs", job(), total=2)
        self.assert_unknown("read 1 of 2")

    def test_truncated_payload(self):
        self.event["commits"] = [{"id": AFTER}] * 2048
        self.assert_unknown("truncated")

    def test_payload_names_a_commit_outside_the_range(self):
        self.event["commits"] = [{"id": FEATURE}]
        self.assert_unknown("disagree")

    def test_payload_without_commits(self):
        del self.event["commits"]
        self.assert_unknown("no commit list")

    def test_too_many_commits(self):
        shas = [f"{i:040x}" for i in range(1, 501)] + [AFTER]
        self.routes[COMPARE] = compare(shas)
        for sha in shas:
            self.routes[pulls_path(sha)] = listing(pull())
        self.assert_unknown("only 500 of 501")

    def test_created_or_deleted_branch(self):
        for field in ("before", "after"):
            with self.subTest(field=field):
                original = self.event[field]
                self.event[field] = "0" * 40
                self.assert_unknown("default branch was")
                self.event[field] = original

    def test_not_a_push(self):
        self.assertEqual(self.detect("workflow_dispatch"), 1, self.out)
        self.assertIn("UNKNOWN", self.out)

    def test_event_without_forced(self):
        del self.event["forced"]
        self.assert_unknown("forced")

    def test_observed_violation_survives_another_unknown(self):
        self.event["forced"] = True
        self.routes[COMPARE] = {"error": 500}
        body = self.assert_violation(f"force-push:{BEFORE}:{AFTER}")
        self.assertIn("may be incomplete", body)
        self.assertIn("UNKNOWN: commit range", self.out)


class Issue(Harness):
    def setUp(self):
        super().setUp()
        self.routes[pulls_path(AFTER)] = listing()
        self.existing = {"number": 4, "user": {"login": "github-actions[bot]"},
                         "body": "<!-- private-push-detector -->\n"}
        self.comments = f"repos/{REPO}/issues/4/comments?per_page=100"
        self.routes[ISSUES] = listing(self.existing)
        self.routes[self.comments] = listing()
        self.routes[f"POST repos/{REPO}/issues/4/comments"] = {"json": {}}

    def test_new_finding_is_added_to_the_open_issue(self):
        self.assert_violation(f"direct:{AFTER}")
        self.assertEqual(self.writes[0][0], f"repos/{REPO}/issues/4/comments")

    def test_recorded_finding_is_not_repeated_and_still_fails(self):
        marker = f"<!-- finding:direct:{AFTER} -->"
        in_body = (listing(dict(self.existing, body=self.existing["body"] + marker)), listing())
        in_comment = (listing(self.existing),
                      listing({"user": {"login": "github-actions[bot]"}, "body": marker}))
        for issues, comments in (in_body, in_comment):
            self.routes[ISSUES], self.routes[self.comments] = issues, comments
            self.assertEqual(self.detect(), 1, self.out)
            self.assertEqual(self.writes, [])

    def test_somebody_elses_issue_or_comment_does_not_silence_a_finding(self):
        marker = f"<!-- finding:direct:{AFTER} -->"
        self.routes[self.comments] = listing({"user": {"login": "someone"}, "body": marker})
        self.assert_violation(f"direct:{AFTER}")
        self.routes[ISSUES] = listing(dict(self.existing, user={"login": "someone"}))
        self.assert_violation(f"direct:{AFTER}")
        self.assertEqual(self.writes[0][0], NEW_ISSUE)

    def test_unreadable_issues_opens_nothing_and_fails(self):
        self.routes[ISSUES] = {"error": 500}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertEqual(self.writes, [])
        self.assertIn("the issue was not written", self.out)

    def test_failed_write_fails(self):
        self.routes[ISSUES] = listing()
        self.routes[f"POST {NEW_ISSUE}"] = {"error": 410}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("the issue was not written", self.out)


class Shape(unittest.TestCase):
    def test_permissions_and_no_interpolation_in_the_program(self):
        self.assertEqual(WORKFLOW_DOC["permissions"], {})
        self.assertEqual(JOB["permissions"], {
            "actions": "read", "contents": "read", "issues": "write", "pull-requests": "read"})
        self.assertNotIn("${{", STEP["run"])
        self.assertNotIn("secrets.", WORKFLOW.read_text(encoding="utf-8"))
        self.assertNotIn("concurrency", JOB)


if __name__ == "__main__":
    unittest.main()
