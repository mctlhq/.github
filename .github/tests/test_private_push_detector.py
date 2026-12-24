"""The private-repository push detector (private-push-detector.yml).

Both ways for every finding: a converged push is clean, and each violation or
unreadable input fails the job. Unreadable is never clean.

The program under test is read out of the workflow file itself and run against a
stand-in `gh` serving canned API responses shaped like the real ones.
"""

from __future__ import annotations

import itertools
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
# YAML reads the key `on` as true.
INPUT = WORKFLOW_DOC[True]["workflow_call"]["inputs"]["reviewers"]

REPO = "mctlhq/foo"
BEFORE, AFTER, HEAD = "a" * 40, "b" * 40, "c" * 40
FEATURE = "d" * 40
MERGED = "2026-12-20T12:00:00Z"
EARLIER, LATER = "2026-12-20T11:00:00Z", "2026-12-20T13:00:00Z"

COMPARE = f"repos/{REPO}/compare/{BEFORE}...{AFTER}?per_page=100"
RUNS = f"repos/{REPO}/actions/runs?head_sha={HEAD}&per_page=100"
REVIEWS = f"repos/{REPO}/pulls/7/reviews?per_page=100"
ISSUES = f"repos/{REPO}/issues?state=open&per_page=100"
NEW_ISSUE = f"repos/{REPO}/issues"
OLD = "1" * 40
SKIPPED = "2" * 40
# The merge commit's first parent is BEFORE; an approval names OLD as its base.
MERGE_COMMIT = f"repos/{REPO}/commits/{AFTER}"
EARLIEST = "2026-12-20T09:00:00Z"
HISTORY = (f"repos/{REPO}/actions/workflows/private-push-detector.yml/runs"
           "?branch=main&status=completed&per_page=50")
RUN_ID = 1000
BRANCH, OPENED = "feat/x", "2026-12-20T08:00:00Z"
SHARING = f"repos/{REPO}/pulls?state=all&head=mctlhq%3Afeat%2Fx&per_page=100"
EVENTS = f"repos/{REPO}/issues/7/events?per_page=100"


def base_path(base, tip=BEFORE):
    return f"repos/{REPO}/compare/{base}...{tip}?per_page=1"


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


def pull(number=7, head=HEAD, merged=MERGED, base="main", made=AFTER, ref=BRANCH,
         opened=OPENED, closed=None):
    return {"number": number, "merged_at": merged, "created_at": opened,
            "closed_at": closed or merged, "head": {"sha": head, "ref": ref},
            "merge_commit_sha": made, "base": {"ref": base, "repo": {"full_name": REPO}}}


def commit(parents=(BEFORE, HEAD), login="web-flow", verified=True, reason="valid"):
    """A commit as the API returns it; login None is a committer without an account."""
    return {"json": {"parents": [{"sha": sha} for sha in parents],
                     "committer": None if login is None else {"login": login},
                     "commit": {"verification": {"verified": verified, "reason": reason}}}}


IDS = itertools.count(5000)


def compare(shas, status="ahead", total=None):
    return {"pages": [{"status": status, "total_commits": len(shas) if total is None else total,
                       "commits": [{"sha": sha, "parents": [{}]} for sha in shas]}]}


def listing(*items):
    return {"pages": [list(items)]}


def run(run_id, *reviewers, event=None, head=HEAD, created=EARLIEST, branch=BRANCH):
    event = event or ("pull_request_target" if reviewers == ("codex-review",) else "pull_request")
    return {"id": run_id, "event": event, "head_sha": head, "head_branch": branch,
            "created_at": created, "referenced_workflows": [
        {"path": f"mctlhq/.github/.github/workflows/{name}.yml@{'e' * 40}"} for name in reviewers]}


def counted(key, *items, total=None):
    items = [dict(item, id=item.get("id", next(IDS))) for item in items]
    return {"pages": [{"total_count": len(items) if total is None else total, key: items}]}


def job(conclusion="success", name="claude-review / review", at=EARLIER):
    return {"name": name, "status": "completed", "conclusion": conclusion, "completed_at": at}


def review(state="APPROVED", at=EARLIER, body=None, commit=HEAD, order=None):
    return {"id": next(IDS) if order is None else order,
            "user": {"login": "claude[bot]", "type": "Bot"}, "commit_id": commit, "state": state,
            "submitted_at": at,
            "body": f"Reviewed head={commit} base={OLD}" if body is None else body}


def detector_run(run_id=900, head=BEFORE, event="push", branch="main"):
    return {"id": run_id, "head_sha": head, "event": event, "head_branch": branch,
            "referenced_workflows": [{"path": "mctlhq/.github/.github/workflows/"
                                      f"private-push-detector.yml@refs/heads/main"}]}


def detector_job(recorded="success", name="private-push-detector / detect"):
    return {"name": name, "status": "completed",
            "steps": [{"name": "Inspect the default branch", "conclusion": "failure"},
                      {"name": "Inspection recorded", "conclusion": recorded}]}


def history(*runs, total=None):
    """One page, read without pagination."""
    return {"json": {"total_count": len(runs) if total is None else total, "workflow_runs": list(runs)}}


class Harness(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / "bin").mkdir()
        fake = self.dir / "bin" / "gh"
        fake.write_text(FAKE_GH, encoding="utf-8")
        fake.chmod(0o755)
        # None leaves the variable unset.
        self.reviewers = INPUT["default"]
        self.event = {
            "ref": "refs/heads/main", "before": BEFORE, "after": AFTER, "forced": False,
            "repository": {"default_branch": "main"}, "sender": {"login": "mashkovd"},
            "commits": [{"id": AFTER, "message": "$(touch pwned) ::error::injected"}],
        }
        # A converged push: one merge commit of one reviewed pull request, after
        # an earlier run that recorded its inspection of everything up to it.
        self.routes = {
            COMPARE: compare([AFTER]),
            pulls_path(AFTER): listing(pull()),
            RUNS: counted("workflow_runs", run(1, "claude-review"), run(2, "codex-review"),
                          {"id": 3, "referenced_workflows": []}),
            HISTORY: history(detector_run()),
            jobs_path(900): counted("jobs", detector_job()),
            jobs_path(1): counted("jobs", job(name="claude-review / gate"), job()),
            jobs_path(2): counted("jobs", job(name="codex-review / review")),
            REVIEWS: listing(review()),
            SHARING: listing(pull()),
            MERGE_COMMIT: commit(),
            base_path(OLD): {"json": {"status": "ahead"}},
            ISSUES: listing(),
            f"POST {NEW_ISSUE}": {"json": {"number": 1}},
        }

    def detect(self, event_name="push", head=AFTER):
        for name in ("routes.json", "gh.log", "event.json", "summary", "output"):
            (self.dir / name).write_text("", encoding="utf-8")
        (self.dir / "routes.json").write_text(json.dumps(self.routes), encoding="utf-8")
        (self.dir / "event.json").write_text(json.dumps(self.event), encoding="utf-8")
        env = {
            "PATH": f"{self.dir / 'bin'}{os.pathsep}{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
            "REPO": REPO, "RUN_URL": "https://example.invalid/run", "RETRY_SECONDS": "0",
            "GITHUB_EVENT_NAME": event_name, "GITHUB_EVENT_PATH": str(self.dir / "event.json"),
            "GITHUB_STEP_SUMMARY": str(self.dir / "summary"),
            "GITHUB_OUTPUT": str(self.dir / "output"), "GITHUB_RUN_ID": str(RUN_ID),
            "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": head,
            "GITHUB_WORKFLOW_REF":
                f"{REPO}/.github/workflows/private-push-detector.yml@refs/heads/main",
            "GH_ROUTES": str(self.dir / "routes.json"), "GH_LOG": str(self.dir / "gh.log"),
        }
        if self.reviewers is not None:
            env["EXPECTED_REVIEWERS"] = self.reviewers
        done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", STEP["run"]],
                              env=env, capture_output=True, text=True, cwd=self.dir)
        self.out = done.stdout + done.stderr
        self.calls = [json.loads(line) for line in (self.dir / "gh.log").read_text().splitlines()]
        self.writes = [(c["route"], json.loads(c["body"])) for c in self.calls if c["method"] != "GET"]
        self.summary = (self.dir / "summary").read_text()
        self.recorded = "complete=true" in (self.dir / "output").read_text()
        self.assertNotIn("unrouted", self.out)
        self.assertNotIn("Traceback", self.out)
        return done.returncode

    def assert_clean(self, **kwargs):
        self.assertEqual(self.detect(**kwargs), 0, self.out)
        self.assertIn("Result: CLEAN", self.out)
        self.assertEqual(self.writes, [])

    def assert_violation(self, *keys, **kwargs):
        self.assertEqual(self.detect(**kwargs), 1, self.out)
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
        self.assertFalse(self.recorded)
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
        self.routes[REVIEWS] = listing()
        self.routes[jobs_path(1)] = counted("jobs", job("failure"))
        self.routes[jobs_path(2)] = counted("jobs", job("timed_out", "codex-review / review"))
        self.assert_violation("review-failed:7:claude-review", "review-failed:7:codex-review")

    def test_latest_answer_before_the_merge_is_the_verdict(self):
        self.routes[REVIEWS] = listing()
        self.routes[jobs_path(1)] = counted(
            "jobs", job("success", at="2026-12-20T10:00:00Z"), job("failure"))
        self.assert_violation("review-failed:7:claude-review")

    def test_verdict_after_the_merge_does_not_count(self):
        self.routes[jobs_path(2)] = counted("jobs", job(name="codex-review / review", at=LATER))
        self.assert_violation("review-missing:7:codex-review")

    def test_skipped_review_is_not_a_review(self):
        self.routes[REVIEWS] = listing()
        self.routes[jobs_path(1)] = counted("jobs", job("skipped"))
        self.assert_violation("review-missing:7:claude-review")

    def test_no_run_at_all(self):
        self.routes[REVIEWS] = listing()
        self.routes[RUNS] = counted("workflow_runs")
        self.assert_violation("review-missing:7:claude-review", "review-missing:7:codex-review")

    def test_claude_requested_changes_with_a_green_job(self):
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED"))
        self.assert_violation("changes-requested:7")

    def test_later_approval_supersedes_requested_changes(self):
        self.routes[REVIEWS] = listing(
            review("CHANGES_REQUESTED", at="2026-12-20T10:00:00Z"), review())
        self.assert_clean()



class Expectation(Harness):
    """The caller's `reviewers` input, and nothing else, says whose verdict is required."""

    def setUp(self):
        super().setUp()
        # Nothing reviewed #7 at all.
        self.routes[RUNS] = counted("workflow_runs")
        self.routes[REVIEWS] = listing()

    def test_left_out_it_is_both(self):
        self.assert_violation("review-missing:7:claude-review", "review-missing:7:codex-review")

    def test_only_the_declared_reviewers_are_required(self):
        for value, missing in (("claude-review", "claude-review"), ("codex-review", "codex-review")):
            with self.subTest(value=value):
                self.reviewers = value
                self.assert_violation(f"review-missing:7:{missing}")

    def test_order_and_spaces_do_not_matter(self):
        self.reviewers = " codex-review, claude-review\n"
        self.assert_violation("review-missing:7:claude-review", "review-missing:7:codex-review")

    def test_a_failure_is_reported_whoever_is_expected(self):
        self.routes[RUNS] = counted("workflow_runs", run(2, "codex-review"))
        self.routes[jobs_path(2)] = counted("jobs", job("failure", "codex-review / review"))
        self.routes[REVIEWS] = listing(review())
        self.reviewers = "claude-review"
        self.assert_violation("review-failed:7:codex-review")
        self.routes[RUNS] = counted("workflow_runs")
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED"))
        self.reviewers = "codex-review"
        self.assert_violation("changes-requested:7", "review-missing:7:codex-review")

    def test_an_unreadable_list_is_unknown_and_never_clean(self):
        for value in (None, "", " ", ",", "claude", "Codex-Review", "claude-review,other",
                      "claude-review codex-review", "claude-review,claude-review",
                      "claude-review,codex-review,", "::error::injected"):
            with self.subTest(value=value):
                self.reviewers = value
                # Which verdicts are missing is not known, so none is reported.
                self.assert_unknown("the `reviewers` input")
                self.assertNotIn("injected", self.out + self.summary)

    def test_an_unreadable_list_hides_no_other_finding(self):
        self.reviewers = ""
        self.event["forced"] = True
        body = self.assert_violation(f"force-push:{BEFORE}:{AFTER}")
        self.assertIn("may be incomplete", body)
        self.assertFalse(self.recorded)

    def test_an_unreadable_list_fails_a_push_to_another_branch_too(self):
        self.reviewers = "nobody"
        self.event["ref"] = "refs/heads/feature"
        self.assert_unknown("the `reviewers` input")

    def test_no_workflow_file_is_read(self):
        self.detect()
        self.assertFalse([c for c in self.calls if "/contents/" in str(c["route"])])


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
        shas = [f"{i:040x}" for i in range(1, 201)] + [AFTER]
        self.routes[COMPARE] = compare(shas)
        for sha in shas:
            self.routes[pulls_path(sha)] = listing(pull())
        body = self.assert_violation(f"uninspected:{BEFORE}:{AFTER}")
        self.assertIn("1 older commits", body)
        self.assertTrue(self.recorded)

    def test_deleted_branch(self):
        self.event["after"] = "0" * 40
        self.assert_unknown("default branch was deleted")

    def test_created_branch_without_a_baseline(self):
        self.event["before"] = "0" * 40
        self.routes[HISTORY] = history()
        self.assert_violation(f"no-baseline:{AFTER}")
        self.assertIn("UNKNOWN: the default branch was created", self.out)
        self.assertFalse(self.recorded)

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


class ClaudeApproval(Harness):
    def setUp(self):
        super().setUp()
        # No dismissal event: a dismissed review stays one.
        self.routes[EVENTS] = listing()

    def test_green_job_without_a_verdict_is_missing(self):
        self.routes[REVIEWS] = listing()
        self.assert_violation("review-missing:7:claude-review")

    def test_approval_of_another_head_or_after_the_merge_or_by_a_person(self):
        for item in (review(commit=FEATURE), review(at=LATER),
                     dict(review(), user={"login": "someone", "type": "User"}),
                     review(body=f"Reviewed head={FEATURE} base={OLD}"),
                     review(body=""), review(body="LGTM")):
            with self.subTest(item=item):
                self.routes[REVIEWS] = listing(item)
                self.assert_violation("review-missing:7:claude-review")

    def test_approval_naming_this_head_is_accepted(self):
        self.routes[REVIEWS] = listing(review(body=f"Good. Reviewed head={HEAD} base={OLD}"))
        self.assert_clean()

    def test_dismissed_review_is_a_finding(self):
        self.routes[REVIEWS] = listing(review("DISMISSED"))
        self.assert_violation("review-dismissed:7")

    def test_dismissal_after_an_approval_is_a_finding(self):
        self.routes[REVIEWS] = listing(
            review(at="2026-12-20T10:00:00Z"), review("DISMISSED"))
        self.assert_violation("review-dismissed:7")

    def test_approval_after_a_dismissed_review_answers_it(self):
        self.routes[REVIEWS] = listing(
            review("DISMISSED", at="2026-12-20T10:00:00Z"), review())
        self.assert_clean()

    def test_approval_after_a_failed_job_recovers_it(self):
        self.routes[jobs_path(1)] = counted("jobs", job("failure", at="2026-12-20T10:00:00Z"))
        self.assert_clean()

    def test_approval_without_a_listed_run_is_a_review(self):
        self.routes[RUNS] = counted("workflow_runs", run(2, "codex-review"))
        self.assert_clean()

    def test_approval_before_a_failed_job_does_not_recover_it(self):
        self.routes[REVIEWS] = listing(review(at="2026-12-20T10:00:00Z"))
        self.routes[jobs_path(1)] = counted("jobs", job("failure"))
        self.assert_violation("review-failed:7:claude-review")

    def test_reviews_within_one_second_are_ordered_as_submitted(self):
        # The listing order is not relied on: the ids are.
        self.routes[REVIEWS] = listing(
            review("CHANGES_REQUESTED", order=2), review(order=1))
        self.assert_violation("changes-requested:7")
        self.routes[REVIEWS] = listing(
            review(order=2), review("CHANGES_REQUESTED", order=1))
        self.assert_clean()

    def test_dismissed_review_and_approval_within_one_second(self):
        self.routes[REVIEWS] = listing(review("DISMISSED", order=1), review(order=2))
        self.assert_clean()
        self.routes[REVIEWS] = listing(review(order=1), review("DISMISSED", order=2))
        self.assert_violation("review-dismissed:7")

    def test_a_review_with_a_missing_field_is_unknown(self):
        # Skipping it would leave the approval before it as the last word.
        for field in ("user", "commit_id", "state", "submitted_at", "id"):
            with self.subTest(field=field):
                broken = review("CHANGES_REQUESTED")
                del broken[field]
                self.routes[REVIEWS] = listing(review(), broken)
                self.assert_unknown("reviews of #7")

    def test_a_review_of_a_deleted_account_is_passed_over(self):
        self.routes[REVIEWS] = listing(dict(review("CHANGES_REQUESTED"), user=None), review())
        self.assert_clean()


class Attribution(Harness):
    FAILED = "2026-12-20T10:00:00Z"

    def test_pull_request_run_cannot_answer_for_codex(self):
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review"),
            run(4, "codex-review", event="pull_request"))
        self.routes[jobs_path(2)] = counted(
            "jobs", job("failure", "codex-review / review", at=self.FAILED))
        self.routes[jobs_path(4)] = counted("jobs", job(name="codex-review / review"))
        self.assert_violation("review-failed:7:codex-review")

    def test_one_run_calling_both_cannot_hide_a_failure(self):
        self.routes[RUNS] = counted("workflow_runs", run(1, "claude-review", "codex-review"))
        self.routes[REVIEWS] = listing()
        self.routes[jobs_path(1)] = counted(
            "jobs", job("failure", "claude / review", at=self.FAILED),
            job(name="codex / review"))
        # A pull_request run is no codex-review verdict either.
        self.assert_violation("review-failed:7:claude-review", "review-missing:7:codex-review")

    def test_a_local_job_named_review_is_not_a_reviewer(self):
        self.routes[jobs_path(2)] = counted("jobs", job(name="review"))
        self.assert_violation("review-missing:7:codex-review")

    def test_another_called_review_job_is_not_the_verdict(self):
        self.routes[jobs_path(2)] = counted(
            "jobs", job("skipped", "codex-review / review"), job(name="other / review"))
        self.assert_violation("review-missing:7:codex-review")

    def test_two_answers_within_one_second_take_the_bad_one(self):
        self.routes[jobs_path(2)] = counted(
            "jobs", job("failure", "codex-review / review"), job(name="codex-review / review"))
        self.assert_violation("review-failed:7:codex-review")

    def test_an_issue_comment_run_is_not_looked_up(self):
        # Its jobs have no route: asking for them fails the test.
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review"),
            run(5, "claude-review", event="issue_comment"))
        self.assert_clean()

    def test_a_run_of_another_head_is_not_evidence(self):
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review", head=FEATURE))
        self.assert_unknown("another head")

    def test_missing_fields_of_a_run_or_job_are_unknown(self):
        converged = dict(self.routes)
        for field in ("referenced_workflows", "event", "head_sha", "head_branch", "created_at"):
            with self.subTest(run=field):
                broken = run(1, "claude-review")
                del broken[field]
                self.routes = dict(converged, **{RUNS: counted("workflow_runs", broken)})
                self.assert_unknown(f"runs on {HEAD}")
        for field in ("name", "status"):
            with self.subTest(job=field):
                broken = job(name="codex-review / review")
                del broken[field]
                self.routes = dict(converged, **{jobs_path(2): counted("jobs", broken)})
                self.assert_unknown("no name or status")


class SameHead(Harness):
    """A run does not say which pull request it reviewed: each is judged alone."""

    FAILED = "2026-12-20T10:00:00Z"

    def two_codex_runs(self, *attempts, created=EARLIEST):
        """Run 2 is this pull request's, run 4 another one's with the same head, which passed."""
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review", created=created),
            run(4, "codex-review"))
        self.routes[jobs_path(2)] = counted("jobs", *attempts)
        self.routes[jobs_path(4)] = counted("jobs", job(name="codex-review / review"))

    def codex(self, conclusion="success", at=EARLIER):
        return job(conclusion, "codex-review / review", at)

    def running(self, status="in_progress"):
        return {"name": "codex-review / review", "status": status, "conclusion": None,
                "completed_at": None}

    def test_a_pass_from_another_run_does_not_erase_a_failure(self):
        self.two_codex_runs(self.codex("failure", self.FAILED))
        self.assert_violation("review-failed:7:codex-review")

    def test_a_rerun_of_the_same_run_recovers_it(self):
        self.routes[jobs_path(2)] = counted(
            "jobs", self.codex("failure", self.FAILED), self.codex())
        self.assert_clean()

    def test_a_pass_from_another_claude_run_does_not_erase_a_failure(self):
        self.routes[REVIEWS] = listing(review(at=EARLIEST))
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review"), run(4, "claude-review"))
        self.routes[jobs_path(1)] = counted("jobs", job("failure", at=self.FAILED))
        self.routes[jobs_path(4)] = counted("jobs", job())
        self.assert_violation("review-failed:7:claude-review")

    def test_a_run_not_answered_by_the_merge_is_not_answered_by_another(self):
        for attempt in (self.running(), self.running("queued"), self.codex("failure", LATER),
                        self.codex(at=LATER)):
            with self.subTest(attempt=attempt):
                self.two_codex_runs(attempt)
                body = self.assert_violation("review-missing:7:codex-review")
                self.assertIn("had not answered", body)

    def test_a_cancelled_or_skipped_run_is_passed_over(self):
        for conclusion in ("cancelled", "skipped"):
            with self.subTest(conclusion=conclusion):
                self.two_codex_runs(self.codex(conclusion, LATER))
                self.assert_clean()

    def test_a_run_started_after_the_merge_is_not_waited_for(self):
        self.two_codex_runs(self.running(), created=LATER)
        self.assert_clean()

    def test_a_rerun_in_progress_after_the_merge_keeps_the_earlier_answer(self):
        self.routes[jobs_path(2)] = counted("jobs", self.codex(), self.running())
        self.assert_clean()


class ReviewedBase(Harness):
    """An approval covers head minus its base: the base must already have been on main."""

    def approved_against(self, base, status):
        self.routes[REVIEWS] = listing(review(body=f"ok Reviewed head={HEAD} base={base}"))
        self.routes[base_path(base)] = {"json": {"status": status}}

    def test_a_retargeted_stacked_pull_request_is_reported(self):
        # The parent branch's commit came in with #7, so GitHub links it to #7,
        # and after the merge it IS an ancestor of the default branch's head.
        self.routes[COMPARE] = compare([SKIPPED, AFTER])
        self.routes[pulls_path(SKIPPED)] = listing(pull())
        self.approved_against(FEATURE, "diverged")
        self.routes[base_path(FEATURE, AFTER)] = {"json": {"status": "ahead"}}
        self.assert_violation("review-base:7")

    def test_a_base_ahead_of_the_default_branch_is_reported(self):
        self.approved_against(FEATURE, "behind")
        self.assert_violation("review-base:7")

    def test_a_base_the_default_branch_had_moved_past_is_clean(self):
        for status in ("ahead", "identical"):
            with self.subTest(status=status):
                self.approved_against(FEATURE, status)
                self.assert_clean()

    def test_the_parent_itself_needs_no_compare(self):
        self.routes[REVIEWS] = listing(review(body=f"Reviewed head={HEAD} base={BEFORE}"))
        self.assert_clean()
        self.assertNotIn(base_path(BEFORE), [call["route"] for call in self.calls])

    def test_an_approval_on_the_default_branch_answers_beside_one_that_is_not(self):
        self.routes[base_path(FEATURE)] = {"json": {"status": "diverged"}}
        self.routes[REVIEWS] = listing(
            review(at=EARLIEST), review(body=f"Reviewed head={HEAD} base={FEATURE}"))
        self.assert_clean()

    def test_an_off_base_approval_answers_no_failed_job(self):
        self.approved_against(FEATURE, "diverged")
        self.routes[jobs_path(1)] = counted("jobs", job("failure", at="2026-12-20T10:00:00Z"))
        self.assert_violation("review-failed:7:claude-review", "review-base:7")

    def test_an_unreadable_base_is_unknown(self):
        converged = dict(self.routes)
        for route, entry, needle in (
                (MERGE_COMMIT, {"json": {"parents": []}}, "no parent"),
                (MERGE_COMMIT, {"json": {}}, "no parent"),
                (base_path(OLD), {"json": {}}, "unknown status"),
                (base_path(OLD), {"error": 404}, "HTTP 404"),
                (pulls_path(AFTER), listing(dict(pull(), merge_commit_sha=None)), "malformed field")):
            with self.subTest(route=route, needle=needle):
                self.routes = dict(converged, **{route: entry})
                self.detect()
                self.assertIn(needle, self.out)
                self.assertIn("UNKNOWN", self.out)
                self.assertNotIn("review-base", json.dumps(self.writes))
                self.assertFalse(self.recorded)

    def test_an_approval_without_a_base_commit_is_not_one(self):
        self.routes[REVIEWS] = listing(review(body=f"Reviewed head={HEAD} base=main"))
        self.assert_violation("review-missing:7:claude-review")


class Listings(Harness):
    def moved(self, key, first, second):
        """Two pages that repeat a row while another one fell between them."""
        return {"pages": [{"total_count": 3, key: [first, second]},
                          {"total_count": 3, key: [second]}]}

    def test_a_row_on_two_pages_is_not_a_complete_read(self):
        self.routes[RUNS] = self.moved("workflow_runs", run(1, "claude-review"),
                                       run(2, "codex-review"))
        self.assert_unknown("the same entry twice")

    def test_a_job_on_two_pages_is_not_a_complete_read(self):
        self.routes[jobs_path(2)] = self.moved(
            "jobs", dict(job(name="x"), id=1), dict(job(name="codex-review / review"), id=2))
        self.assert_unknown("the same entry twice")

    def test_a_row_without_an_id_is_not_counted(self):
        self.routes[jobs_path(1)] = {"pages": [{"total_count": 1, "jobs": [job()]}]}
        self.assert_unknown("malformed entry")

    def test_a_commit_without_parents_is_malformed(self):
        self.routes[COMPARE] = {"pages": [{"status": "ahead", "total_commits": 1,
                                           "commits": [{"sha": AFTER}]}]}
        self.assert_unknown("malformed commit")


class Reconciliation(Harness):
    """A push that started no run is inspected by the next run that does start."""

    def setUp(self):
        super().setUp()
        self.routes[HISTORY] = history(detector_run(head=OLD))
        self.routes[jobs_path(900)] = counted("jobs", detector_job())
        self.routes[f"repos/{REPO}/compare/{OLD}...{AFTER}?per_page=100"] = compare([SKIPPED, AFTER])
        self.routes[pulls_path(SKIPPED)] = listing()
        self.routes[f"repos/{REPO}"] = {"json": {"default_branch": "main"}}

    def test_commit_of_a_skipped_push_is_found_by_the_next_push(self):
        body = self.assert_violation(f"direct:{SKIPPED}")
        # The sender of this push did not necessarily push it.
        self.assertNotIn("pushed by", body)
        self.assertTrue(self.recorded)

    def test_schedule_finds_it_without_a_push(self):
        self.assert_violation(f"direct:{SKIPPED}", event_name="schedule")
        self.assertTrue(self.recorded)

    def test_schedule_with_nothing_new_is_clean(self):
        self.routes[HISTORY] = history(detector_run(head=AFTER))
        self.routes[f"repos/{REPO}/compare/{AFTER}...{AFTER}?per_page=100"] = compare(
            [], status="identical")
        self.assert_clean(event_name="schedule")
        self.assertTrue(self.recorded)

    def test_rewrite_that_started_no_run(self):
        self.routes[f"repos/{REPO}/compare/{OLD}...{AFTER}?per_page=100"] = compare(
            [AFTER], status="diverged")
        self.assert_violation(f"force-push:{OLD}:{AFTER}", event_name="schedule")

    def test_runs_that_did_not_record_are_passed_over(self):
        other = detector_run(950, head=AFTER)
        self.routes[HISTORY] = history(
            detector_run(RUN_ID, head=AFTER), detector_run(1001, head=AFTER),
            detector_run(980, head=AFTER, branch="feature"),
            detector_run(970, head=AFTER, event="pull_request"),
            dict(detector_run(960, head=AFTER), referenced_workflows=[]), other,
            detector_run(head=OLD))
        self.routes[jobs_path(950)] = counted("jobs", detector_job("skipped"))
        self.assert_violation(f"direct:{SKIPPED}")

    def test_first_run_is_not_a_clean_baseline(self):
        # An earlier direct push may have skipped CI: only this push's range is read.
        self.routes[HISTORY] = history()
        self.assert_violation(f"no-baseline:{AFTER}")
        self.assertTrue(self.recorded)

    def test_a_record_from_another_job_is_not_a_record(self):
        self.routes[HISTORY] = history(detector_run(950, head=AFTER), detector_run(head=OLD))
        self.routes[jobs_path(950)] = counted("jobs", detector_job(name="lint / detect"))
        self.assert_violation(f"direct:{SKIPPED}")

    def test_a_short_or_repeated_history_is_unknown(self):
        for broken, needle in ((history(detector_run(head=OLD), total=2), "short page"),
                               (history(detector_run(head=OLD), detector_run(head=OLD)),
                                "the same entry twice")):
            with self.subTest(needle=needle):
                self.routes[HISTORY] = broken
                self.assert_history_unknown(needle)

    def test_missing_fields_in_the_history_are_unknown(self):
        for field in ("head_branch", "event", "referenced_workflows"):
            with self.subTest(run=field):
                broken = detector_run(head=OLD)
                del broken[field]
                self.routes[HISTORY] = history(broken)
                self.assert_history_unknown("earlier detector runs")
        self.routes[HISTORY] = history(detector_run(head=OLD))
        for field in ("name", "steps"):
            with self.subTest(job=field):
                broken = detector_job()
                del broken[field]
                self.routes[jobs_path(900)] = counted("jobs", broken)
                self.assert_history_unknown("earlier detector runs")
        broken = detector_job()
        del broken["steps"][1]["conclusion"]
        self.routes[jobs_path(900)] = counted("jobs", broken)
        self.assert_history_unknown("malformed steps")

    def assert_history_unknown(self, needle):
        # The push's own range is still inspected, so it may report as well.
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("UNKNOWN: ", self.out)
        self.assertIn(needle, self.out)
        self.assertNotIn("no-baseline", json.dumps(self.writes))
        self.assertFalse(self.recorded)

    def test_earlier_runs_but_no_record(self):
        self.routes[jobs_path(900)] = counted("jobs", detector_job("skipped"))
        self.assert_violation(f"no-baseline:{AFTER}")
        self.assertTrue(self.recorded)

    def test_schedule_without_any_earlier_run_inspects_the_head_and_says_so(self):
        self.routes[HISTORY] = history()
        self.assert_violation(f"no-baseline:{AFTER}", event_name="schedule")

    def test_unreadable_history_is_not_a_missing_baseline(self):
        self.routes[HISTORY] = {"error": 502}
        for event in ("push", "schedule"):
            with self.subTest(event=event):
                self.assertEqual(self.detect(event), 1, self.out)
                self.assertIn("Result: UNKNOWN", self.out)
                self.assertEqual(self.writes, [])
                self.assertFalse(self.recorded)

    def test_the_record_step_follows_the_output(self):
        step = JOB["steps"][-1]
        self.assertEqual(step["name"], "Inspection recorded")
        self.assertEqual(step["if"], "always() && steps.inspect.outputs.complete == 'true'")


class Budget(Harness):
    def many(self, count, linked=False):
        shas = [f"{i:040x}" for i in range(1, count)] + [AFTER]
        self.routes[COMPARE] = compare(shas)
        for sha in shas:
            self.routes[pulls_path(sha)] = listing(pull()) if linked else listing()
        return shas

    def test_large_direct_push_is_written_within_the_rate_limit(self):
        shas = self.many(400)
        self.assertEqual(self.detect(), 1, self.out)
        self.assertLess(len(self.calls), 300)
        self.assertEqual(len(self.writes), 1, self.out)
        body = self.writes[0][1]["body"]
        self.assertIn(f"<!-- finding:uninspected:{BEFORE}:{AFTER} -->", body)
        self.assertIn(f"<!-- finding:direct:{shas[-200]} -->", body)
        # More lines than one comment holds: the rest must be written later.
        self.assertFalse(self.recorded)

    def test_issue_is_written_before_the_pull_request_checks(self):
        self.routes[COMPARE] = compare([FEATURE, AFTER])
        self.routes[pulls_path(FEATURE)] = listing()
        self.routes[RUNS] = {"error": 403}
        self.event["commits"] = [{"id": AFTER}]
        self.assertEqual(self.detect(), 1, self.out)
        order = [(call["method"], call["route"]) for call in self.calls]
        self.assertLess(order.index(("POST", NEW_ISSUE)), order.index(("GET", RUNS)))

    def test_later_findings_go_to_the_issue_just_opened(self):
        self.routes[COMPARE] = compare([FEATURE, AFTER])
        self.routes[pulls_path(FEATURE)] = listing()
        self.routes[jobs_path(2)] = counted("jobs", job("failure", "codex-review / review"))
        self.routes[f"POST repos/{REPO}/issues/1/comments"] = {"json": {}}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertEqual([route for route, _ in self.writes],
                         [NEW_ISSUE, f"repos/{REPO}/issues/1/comments"])
        self.assertNotIn(FEATURE, self.writes[1][1]["body"])

    def test_too_many_pull_requests_are_named(self):
        self.reviewers = "claude-review"
        shas = self.many(61, linked=True)
        for number, sha in enumerate(shas, 1):
            self.routes[pulls_path(sha)] = listing(pull(number))
            self.routes[f"repos/{REPO}/pulls/{number}/reviews?per_page=100"] = listing(review())
        body = self.assert_violation(f"unchecked-pulls:{BEFORE}:{AFTER}")
        self.assertIn("#1 were NOT checked", body)

    def test_only_a_few_unlinked_commits_are_asked_again(self):
        self.many(100)
        self.detect()
        lookups = [c for c in self.calls if str(c["route"]).endswith("/pulls?per_page=100")]
        self.assertEqual(len(lookups), 100 + 2 * 10)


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
        self.assertFalse(self.recorded)
        self.assertIn("the issue was not written", self.out)

    def test_failed_write_fails(self):
        self.routes[ISSUES] = listing()
        self.routes[f"POST {NEW_ISSUE}"] = {"error": 410}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertFalse(self.recorded)
        self.assertIn("the issue was not written", self.out)
        self.assertIn("Issues disabled", self.out)


class BeforeTheMerge(Harness):
    """Times are whole seconds: the merge's own second is not before the merge."""

    def test_a_codex_pass_in_the_same_second_is_no_verdict(self):
        self.routes[jobs_path(2)] = counted("jobs", job(name="codex-review / review", at=MERGED))
        self.assert_violation("review-missing:7:codex-review")

    def test_an_approval_in_the_same_second_is_no_verdict(self):
        self.routes[REVIEWS] = listing(review(at=MERGED))
        self.assert_violation("review-missing:7:claude-review")

    def test_an_answer_against_it_in_the_same_second_counts(self):
        self.routes[jobs_path(2)] = counted(
            "jobs", job(name="codex-review / review"),
            job("failure", "codex-review / review", at=MERGED))
        self.routes[REVIEWS] = listing(review(), review("CHANGES_REQUESTED", at=MERGED))
        self.assert_violation("review-failed:7:codex-review", "changes-requested:7")

    def test_a_rerun_passing_in_that_second_leaves_the_earlier_pass(self):
        self.routes[jobs_path(2)] = counted(
            "jobs", job(name="codex-review / review"),
            job(name="codex-review / review", at=MERGED))
        self.assert_clean()


class ApprovalBody(Harness):
    def test_an_approval_without_a_readable_body_is_unknown(self):
        for broken in ({k: v for k, v in review().items() if k != "body"},
                       dict(review(), body=None)):
            with self.subTest(broken=sorted(broken)):
                self.routes[REVIEWS] = listing(broken)
                self.assert_unknown("an approval has no body")

    def test_the_last_evidence_line_is_the_verdicts(self):
        self.routes[base_path(FEATURE)] = {"json": {"status": "diverged"}}
        quoted = f"Reviewed head={HEAD} base={OLD}"
        self.routes[REVIEWS] = listing(
            review(body=f"Earlier: {quoted}\nNow: Reviewed head={HEAD} base={FEATURE}"))
        self.assert_violation("review-base:7")
        self.routes[REVIEWS] = listing(
            review(body=f"Earlier: Reviewed head={FEATURE} base={OLD}\n{quoted}"))
        self.assert_clean()


class Dismissal(Harness):
    """A dismissed review keeps its submission time: the event dates the dismissal."""

    def dismissed(self, at, state="approved", **kwargs):
        self.routes[REVIEWS] = listing(review("DISMISSED", order=41, **kwargs))
        self.routes[EVENTS] = listing(
            {"event": "merged", "created_at": MERGED},
            {"event": "review_dismissed", "created_at": at,
             "dismissed_review": {"review_id": 41, "state": state, "dismissal_message": None}})

    def test_an_approval_dismissed_after_the_merge_stood_at_the_merge(self):
        self.dismissed(LATER)
        self.assert_clean()

    def test_requested_changes_dismissed_after_the_merge_stood_too(self):
        self.dismissed(LATER, "changes_requested")
        self.assert_violation("changes-requested:7")

    def test_dismissed_by_the_merge_is_dismissed(self):
        for at in (EARLIER, MERGED):
            with self.subTest(at=at):
                self.dismissed(at)
                self.assert_violation("review-dismissed:7")

    def test_a_dismissal_without_its_event_stays_one(self):
        self.dismissed(LATER)
        self.routes[EVENTS] = listing()
        self.assert_violation("review-dismissed:7")

    def test_a_dismissed_approval_still_needs_to_name_the_head(self):
        self.dismissed(LATER, body="LGTM")
        self.assert_violation("review-missing:7:claude-review")

    def test_unreadable_events_are_unknown(self):
        for entry, needle in (
                ({"error": 502}, "HTTP 502"),
                (listing({"created_at": LATER}), "malformed entry"),
                (listing({"event": "review_dismissed", "created_at": LATER}), "malformed dismissal"),
                (listing({"event": "review_dismissed", "dismissed_review": {}}), "malformed dismissal")):
            with self.subTest(needle=needle, entry=entry):
                self.dismissed(LATER)
                self.routes[EVENTS] = entry
                self.assert_unknown(needle)

    def test_events_are_read_only_for_a_dismissed_review(self):
        self.assert_clean()
        self.assertNotIn(EVENTS, [call["route"] for call in self.calls])


class SharedHead(Harness):
    """A codex-review pass that could belong to another pull request is not credited."""

    def shared_with(self, **other):
        self.routes[SHARING] = listing(pull(), pull(8, **other))

    def test_another_pull_request_open_from_the_branch_takes_the_credit_away(self):
        # #7's own run was skipped; the one that passed may be #8's.
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review"), run(4, "codex-review"))
        self.routes[jobs_path(2)] = counted("jobs", job("skipped", "codex-review / review"))
        self.routes[jobs_path(4)] = counted("jobs", job(name="codex-review / review"))
        for other in ({"base": "release", "merged": None},
                      {"merged": None, "closed": EARLIER},
                      {"merged": None, "opened": MERGED},
                      {"merged": None, "closed": OPENED, "opened": EARLIEST}):
            with self.subTest(other=other):
                self.shared_with(**other)
                body = self.assert_violation("review-missing:7:codex-review")
                self.assertIn("shared its head branch with #8", body)

    def test_a_pull_request_that_was_not_open_beside_it_is_no_doubt(self):
        for other in ({"opened": EARLIEST, "closed": "2026-12-20T07:00:00Z"},
                      {"opened": LATER, "merged": None}, {"ref": "feat/y", "merged": None}):
            with self.subTest(other=other):
                self.shared_with(**other)
                self.assert_clean()

    def test_a_run_of_another_branch_is_not_this_pull_requests(self):
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review", branch="feat/y"))
        self.assert_violation("review-missing:7:codex-review")

    def test_a_run_from_before_the_pull_request_is_not_its(self):
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"),
            run(2, "codex-review", created="2026-12-20T07:00:00Z"))
        self.assert_violation("review-missing:7:codex-review")

    def test_a_failure_counts_from_any_branch(self):
        self.routes[RUNS] = counted(
            "workflow_runs", run(1, "claude-review"), run(2, "codex-review"),
            run(4, "codex-review", branch="feat/y"))
        self.routes[jobs_path(4)] = counted("jobs", job("failure", "codex-review / review"))
        self.assert_violation("review-failed:7:codex-review")

    def test_a_listing_that_does_not_answer_is_unknown(self):
        for entry, needle in (
                (listing(), "#7 itself is not listed"),
                (listing(pull(), {"number": 8}), "a field is missing"),
                (listing(pull(), dict(pull(8), closed_at="yesterday")), "malformed field"),
                (listing(pull(), dict(pull(8), created_at=None)), "malformed field")):
            with self.subTest(needle=needle):
                self.routes[SHARING] = entry
                self.assert_unknown(needle)

    def test_it_is_not_asked_when_codex_is_not_expected(self):
        self.reviewers = "claude-review"
        self.assert_clean()
        self.assertNotIn(SHARING, [call["route"] for call in self.calls])


class PushedAsMerge(Harness):
    """The head itself as the merge commit: pushed, not merged by GitHub."""

    def setUp(self):
        super().setUp()
        self.routes[pulls_path(AFTER)] = listing(pull(made=HEAD))

    def test_it_says_what_happened(self):
        body = self.assert_violation("pushed-as-merge:7")
        self.assertIn("was pushed to the default branch", body)

    def test_it_is_said_beside_the_reviews_that_are_missing(self):
        self.routes[REVIEWS] = listing()
        self.assert_violation("pushed-as-merge:7", "review-missing:7:claude-review")
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED", at=EARLIEST), review())
        self.assert_violation("pushed-as-merge:7", "changes-requested:7")

    def test_its_unchecked_approval_answers_no_failed_job(self):
        self.routes[jobs_path(1)] = counted("jobs", job("failure", at="2026-12-20T10:00:00Z"))
        self.assert_violation("pushed-as-merge:7", "review-failed:7:claude-review")

    def test_it_survives_an_unreadable_review_list(self):
        self.routes[SHARING] = {"error": 502}
        body = self.assert_violation("pushed-as-merge:7")
        self.assertIn("may be incomplete", body)


class LocalMerge(Harness):
    """A merge commit made outside GitHub and pushed marks the pull request merged too."""

    FAILED = "2026-12-20T10:00:00Z"

    def setUp(self):
        super().setUp()
        self.local = commit(login="someone", verified=False, reason="unsigned")

    def test_a_merge_commit_github_did_not_make_is_reported(self):
        self.routes[MERGE_COMMIT] = self.local
        body = self.assert_violation("pushed-as-merge:7")
        self.assertIn(f"the merge commit `{AFTER}`, which GitHub did not make", body)
        self.assertTrue(self.recorded)

    def test_the_committer_and_the_signature_are_both_needed(self):
        for entry in (commit(verified=False, reason="unsigned"), commit(verified=False, reason="invalid"),
                      commit(login="someone"), commit(login=None, verified=False, reason="no_user"),
                      commit(parents=(BEFORE, HEAD, FEATURE), login="someone")):
            with self.subTest(entry=entry):
                self.routes[MERGE_COMMIT] = entry
                self.assert_violation("pushed-as-merge:7")

    def test_one_parent_is_a_squash_or_rebase_merge(self):
        # GitHub does not sign a rebase merge.
        self.routes[MERGE_COMMIT] = commit(
            parents=(BEFORE,), login="someone", verified=False, reason="unsigned")
        self.assert_clean()

    def test_its_unchecked_approval_answers_no_failed_job(self):
        self.routes[MERGE_COMMIT] = self.local
        self.routes[jobs_path(1)] = counted("jobs", job("failure", at=self.FAILED))
        self.assert_violation("pushed-as-merge:7", "review-failed:7:claude-review")

    def test_fields_that_cannot_be_read_are_unknown(self):
        def without(*path, value=...):
            broken = commit()
            node = broken["json"]
            for key in path[:-1]:
                node = node[key]
            if value is ...:
                del node[path[-1]]
            else:
                node[path[-1]] = value
            return broken

        for entry, needle in (
                (without("committer"), "no committer"),
                (without("committer", value={}), "no committer"),
                (without("commit"), "no signature verification"),
                (without("commit", "verification"), "no signature verification"),
                (without("commit", "verification", "verified", value="false"),
                 "no signature verification"),
                (commit(verified=False, reason=None), "the signature was not checked"),
                (commit(verified=False, reason="gpgverify_error"), "the signature was not checked"),
                (commit(verified=False, reason="gpgverify_unavailable"),
                 "the signature was not checked"),
                (without("parents", value=[{"sha": BEFORE}, {}]), "no parent")):
            with self.subTest(entry=entry):
                self.routes[MERGE_COMMIT] = entry
                self.assert_unknown(needle)

    def test_an_unread_merge_commit_hides_no_finding_that_needs_no_approval(self):
        self.routes[MERGE_COMMIT] = {"error": 502}
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED"))
        body = self.assert_violation("changes-requested:7")
        self.assertIn("may be incomplete", body)
        self.routes[REVIEWS] = listing()
        self.assert_violation("review-missing:7:claude-review")
        self.assertFalse(self.recorded)

    def test_an_unread_merge_commit_reports_nothing_an_approval_could_answer(self):
        self.routes[MERGE_COMMIT] = {"error": 502}
        self.routes[jobs_path(1)] = counted("jobs", job("failure", at=self.FAILED))
        self.assert_unknown("HTTP 502")
        # The base is not held against a default branch nobody read.
        self.assertFalse([c for c in self.calls if "...None" in str(c["route"])])
        self.assertEqual(self.out.count("::error::UNKNOWN: "), 1, self.out)


class MissingFields(Harness):
    """A field that was not returned is not an empty one."""

    def test_an_unreadable_base_of_a_pull_request_is_not_another_base(self):
        for broken in (dict(pull(), base={"ref": None, "repo": {"full_name": REPO}}),
                       dict(pull(), base={"ref": "main", "repo": {"full_name": None}}),
                       dict(pull(), head={"sha": HEAD}),
                       dict(pull(), head={"sha": HEAD, "ref": None}),
                       dict(pull(), created_at="yesterday"),
                       {k: v for k, v in pull().items() if k != "created_at"}):
            with self.subTest(broken=broken):
                self.routes[pulls_path(AFTER)] = listing(broken)
                self.assert_unknown(f"pull requests of commit {AFTER}")

    def test_an_issue_or_comment_without_author_or_body_writes_nothing(self):
        self.routes[pulls_path(AFTER)] = listing()
        mine = {"number": 4, "user": {"login": "github-actions[bot]"},
                "body": "<!-- private-push-detector -->\n"}
        comments = f"repos/{REPO}/issues/4/comments?per_page=100"
        for issues, found in (
                (listing({k: v for k, v in mine.items() if k != "body"}), listing()),
                (listing({k: v for k, v in mine.items() if k != "user"}), listing()),
                (listing(mine), listing({"user": {"login": "github-actions[bot]"}})),
                (listing(mine), listing({"body": "text"}))):
            with self.subTest(issues=issues, comments=found):
                self.routes[ISSUES], self.routes[comments] = issues, found
                self.assertEqual(self.detect(), 1, self.out)
                self.assertEqual(self.writes, [], self.out)
                self.assertFalse(self.recorded)
                self.assertIn("no author or body", self.out)


class Shape(unittest.TestCase):
    def test_permissions_and_no_interpolation_in_the_program(self):
        self.assertEqual(WORKFLOW_DOC["permissions"], {})
        self.assertEqual(JOB["permissions"], {
            "actions": "read", "contents": "read", "issues": "write", "pull-requests": "read"})
        self.assertNotIn("${{", STEP["run"])
        self.assertNotIn("secrets.", WORKFLOW.read_text(encoding="utf-8"))
        self.assertNotIn("concurrency", JOB)

    def test_the_reviewers_input_defaults_to_both_and_reaches_the_program_by_env(self):
        self.assertEqual(INPUT["type"], "string")
        self.assertEqual(INPUT["default"], "claude-review,codex-review")
        self.assertEqual(JOB["env"]["EXPECTED_REVIEWERS"], "${{ inputs.reviewers }}")
        self.assertNotIn("inputs.", STEP["run"])


if __name__ == "__main__":
    unittest.main()
