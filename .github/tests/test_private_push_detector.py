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

REPO = "mctlhq/foo"
BEFORE, AFTER, HEAD = "a" * 40, "b" * 40, "c" * 40
FEATURE = "d" * 40
MERGED = "2026-12-20T12:00:00Z"
EARLIER, LATER = "2026-12-20T11:00:00Z", "2026-12-20T13:00:00Z"

COMPARE = f"repos/{REPO}/compare/{BEFORE}...{AFTER}?per_page=100"
REVIEWS = f"repos/{REPO}/pulls/7/reviews?per_page=100"
ISSUES = f"repos/{REPO}/issues?state=open&per_page=100"
NEW_ISSUE = f"repos/{REPO}/issues"
OLD = "1" * 40
SKIPPED = "2" * 40
# The merge commit's first parent is BEFORE; an approval names OLD as its base.
MERGE_COMMIT = f"repos/{REPO}/commits/{AFTER}"
EARLIEST = "2026-12-20T09:00:00Z"
HISTORY = (f"repos/{REPO}/actions/workflows/private-push-detector.yml/runs"
           "?branch=main&status=completed&per_page=100")
RUN_ID = 1000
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
    said = entry.get("message", "::error::echoed-text")
    sys.stderr.write("gh: %s (HTTP %d)\\n" % (said, entry["error"]))
    sys.exit(1)
if "raw" in entry:
    sys.stdout.write(entry["raw"])
elif "pages" in entry:
    sys.stdout.write(json.dumps(entry["pages"]))
else:
    sys.stdout.write(json.dumps(entry["json"]))
"""


def pull(number=7, head=HEAD, merged=MERGED, base="main", made=AFTER):
    return {"id": 100 + number, "number": number, "merged_at": merged, "head": {"sha": head},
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
    """One page; every row GitHub lists has an id."""
    return {"pages": [[dict(item, id=item.get("id", next(IDS))) for item in items]]}


def counted(key, *items, total=None):
    items = [dict(item, id=item.get("id", next(IDS))) for item in items]
    return {"pages": [{"total_count": len(items) if total is None else total, key: items}]}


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
            HISTORY: history(detector_run()),
            jobs_path(900): counted("jobs", detector_job()),
            REVIEWS: listing(review()),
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
        done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", STEP["run"]],
                              env=env, capture_output=True, text=True, cwd=self.dir)
        self.out = done.stdout + done.stderr
        self.calls = [json.loads(line) for line in (self.dir / "gh.log").read_text().splitlines()]
        self.writes = [(c["route"], json.loads(c["body"])) for c in self.calls if c["method"] != "GET"]
        self.summary = (self.dir / "summary").read_text()
        self.recorded = "complete=true" in (self.dir / "output").read_text()
        asked = [c["route"] if c["method"] == "GET" else f"{c['method']} {c['route']}"
                 for c in self.calls]
        self.assertEqual([route for route in asked if route not in self.routes], [], self.out)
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

    def assert_unknown(self, *needles, **kwargs):
        self.assertEqual(self.detect(**kwargs), 1, self.out)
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

    def test_other_branch_is_not_applicable(self):
        self.event["ref"] = "refs/heads/feature"
        self.assertEqual(self.detect(), 0, self.out)
        self.assertEqual(self.calls, [])
        self.assertIn("NOT APPLICABLE", self.summary)

    def test_late_pull_request_link_is_retried(self):
        self.routes[pulls_path(AFTER)] = {"seq": [listing(), listing(pull())]}
        self.assert_clean()

    def test_no_reviewer_run_job_or_workflow_file_is_read(self):
        self.assert_clean()
        routes = [str(call["route"]) for call in self.calls]
        self.assertIn(REVIEWS, routes)
        self.assertFalse([r for r in routes if "head_sha=" in r or "/contents/" in r])
        # The only jobs read are those of the detector's own earlier run.
        self.assertEqual([r for r in routes if "/jobs" in r], [jobs_path(900)])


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
        self.assert_violation(f"force-push:{BEFORE}:{AFTER}:{RUN_ID}")

    def test_diverged_range_without_the_flag(self):
        self.routes[COMPARE] = compare([AFTER], status="diverged")
        self.assert_violation(f"force-push:{BEFORE}:{AFTER}")

    def test_reset_to_an_older_commit(self):
        self.routes[COMPARE] = compare([], status="behind")
        self.event["commits"] = []
        self.assert_violation(f"force-push:{BEFORE}:{AFTER}")

    def test_no_verdict_at_all(self):
        self.routes[REVIEWS] = listing()
        self.assert_violation("review-missing:7:claude-review")

    def test_a_commented_review_is_not_a_verdict(self):
        self.routes[REVIEWS] = listing(review("COMMENTED"))
        self.assert_violation("review-missing:7:claude-review")

    def test_claude_requested_changes(self):
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED"))
        self.assert_violation("changes-requested:7")

    def test_requested_changes_after_an_approval_are_reported(self):
        self.routes[REVIEWS] = listing(
            review(at=EARLIEST), review("CHANGES_REQUESTED", at=EARLIER))
        self.assert_violation("changes-requested:7")

    def test_later_approval_supersedes_requested_changes(self):
        self.routes[REVIEWS] = listing(
            review("CHANGES_REQUESTED", at="2026-12-20T10:00:00Z"), review())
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

    def test_unreadable_reviews_are_not_a_missing_review(self):
        self.routes[REVIEWS] = {"error": 403}
        self.assert_unknown("HTTP 403")

    def test_malformed_body(self):
        self.routes[REVIEWS] = {"raw": "<html>"}
        self.assert_unknown("malformed JSON")

    def test_short_commit_range(self):
        self.routes[COMPARE] = compare([AFTER], total=2)
        self.assert_unknown("read 1 of 2 commits")

    def test_short_job_list(self):
        self.routes[jobs_path(900)] = counted("jobs", detector_job(), total=2)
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
        body = self.assert_violation(f"force-push:{BEFORE}:{AFTER}:{RUN_ID}")
        self.assertIn("may be incomplete", body)
        self.assertIn("UNKNOWN: commit range", self.out)


class ClaudeApproval(Harness):
    def setUp(self):
        super().setUp()
        # No dismissal event: a dismissed review stays one.
        self.routes[EVENTS] = listing()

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

    def test_the_answer_against_wins_within_one_second(self):
        # A review gets its id when it is started, so a pending one can be
        # submitted last with the lower id: nothing proves the order.
        for state, key in (("CHANGES_REQUESTED", "changes-requested:7"),
                           ("DISMISSED", "review-dismissed:7")):
            for against, approval in ((1, 2), (2, 1)):
                pair = [review(state, order=against), review(order=approval)]
                for reviews in (pair, pair[::-1]):
                    with self.subTest(state=state, ids=[item["id"] for item in reviews]):
                        self.routes[REVIEWS] = listing(*reviews)
                        self.assert_violation(key)

    def test_a_review_with_a_missing_field_is_unknown(self):
        # Skipping it would leave the approval before it as the last word.
        for field in ("user", "commit_id", "state", "submitted_at", "id"):
            with self.subTest(field=field):
                broken = review("CHANGES_REQUESTED")
                del broken[field]
                self.routes[REVIEWS] = {"pages": [[review(), broken]]}
                self.assert_unknown("reviews of #7")

    def test_a_review_of_a_deleted_account_is_passed_over(self):
        self.routes[REVIEWS] = listing(dict(review("CHANGES_REQUESTED"), user=None), review())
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
        self.approved_against(FEATURE, "ahead")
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

    def test_an_off_base_approval_answers_no_requested_changes(self):
        self.routes[base_path(FEATURE)] = {"json": {"status": "diverged"}}
        self.routes[REVIEWS] = listing(
            review("CHANGES_REQUESTED", at=EARLIEST),
            review(body=f"Reviewed head={HEAD} base={FEATURE}"))
        self.assert_violation("changes-requested:7", "review-base:7")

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
    """A listing that moved between two pages repeats one row and drops another."""

    def test_a_repeated_review_is_not_a_complete_read(self):
        # The dropped row may be the requested changes after the approval.
        approval = review()
        self.routes[REVIEWS] = {"pages": [[review(at=EARLIEST), approval], [approval]]}
        self.assert_unknown("reviews of #7: the same entry twice")

    def test_a_repeated_event_is_not_a_complete_read(self):
        self.routes[REVIEWS] = listing(review("DISMISSED"))
        event = {"id": 1, "event": "merged", "created_at": MERGED}
        self.routes[EVENTS] = {"pages": [[event], [event]]}
        self.assert_unknown("events of #7: the same entry twice")

    def test_a_repeated_pull_request_is_not_a_complete_read(self):
        self.routes[pulls_path(AFTER)] = {"pages": [[pull()], [pull()]]}
        self.assert_unknown(f"pull requests of commit {AFTER}: the same entry twice")

    def test_a_repeated_issue_or_comment_writes_nothing(self):
        self.routes[pulls_path(AFTER)] = listing()
        mine = {"id": 1, "number": 4, "user": {"login": "github-actions[bot]"},
                "body": "<!-- private-push-detector -->\n"}
        comments = f"repos/{REPO}/issues/4/comments?per_page=100"
        comment = {"id": 2, "user": {"login": "someone"}, "body": "text"}
        for issues, found in (({"pages": [[mine], [mine]]}, listing()),
                              (listing(mine), {"pages": [[comment], [comment]]})):
            with self.subTest(issues=issues, comments=found):
                self.routes[ISSUES], self.routes[comments] = issues, found
                self.assertEqual(self.detect(), 1, self.out)
                self.assertEqual(self.writes, [], self.out)
                self.assertFalse(self.recorded)
                self.assertIn("the same entry twice", self.out)

    def test_a_job_on_two_pages_is_not_a_complete_read(self):
        first, second = dict(detector_job(), id=1), dict(detector_job(), id=2)
        self.routes[jobs_path(900)] = {"pages": [{"total_count": 3, "jobs": [first, second]},
                                                 {"total_count": 3, "jobs": [second]}]}
        self.assert_unknown("the same entry twice")

    def test_a_row_without_an_id_is_not_counted(self):
        broken = review()
        del broken["id"]
        for route, entry in ((REVIEWS, {"pages": [[broken]]}),
                             (jobs_path(900),
                              {"pages": [{"total_count": 1, "jobs": [detector_job()]}]})):
            with self.subTest(route=route):
                self.setUp()
                self.routes[route] = entry
                self.assert_unknown("malformed entry")

    def test_a_commit_without_parents_is_malformed(self):
        self.routes[COMPARE] = {"pages": [{"status": "ahead", "total_commits": 1,
                                           "commits": [{"sha": AFTER}]}]}
        self.assert_unknown("malformed commit")


class Reconciliation(Harness):
    """A push that started no run is inspected by the next run that does start."""

    def setUp(self):
        super().setUp()
        self.event["before"] = SKIPPED
        # What the push's own range is, when no record can be read.
        self.routes[f"repos/{REPO}/compare/{SKIPPED}...{AFTER}?per_page=100"] = compare([AFTER])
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
        self.event["before"] = BEFORE
        self.routes[HISTORY] = history()
        self.assert_violation(f"no-baseline:{AFTER}")
        self.assertTrue(self.recorded)

    def test_a_record_from_another_job_is_not_a_record(self):
        self.routes[HISTORY] = history(detector_run(950, head=AFTER), detector_run(head=OLD))
        self.routes[jobs_path(950)] = counted("jobs", detector_job(name="lint / detect"))
        self.assert_violation(f"direct:{SKIPPED}")

    def test_a_short_or_repeated_history_is_unknown(self):
        for broken, needle in ((history(detector_run(head=OLD), total=2), "does not match its count"),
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
        self.event["before"] = BEFORE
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

    def test_large_direct_push_is_written_whole_within_the_rate_limit(self):
        shas = self.many(400)
        self.routes[f"POST repos/{REPO}/issues/1/comments"] = {"json": {}}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertLess(len(self.calls), 300)
        self.assertEqual([route for route, _ in self.writes],
                         [NEW_ISSUE, f"repos/{REPO}/issues/1/comments"], self.out)
        bodies = [body["body"] for _, body in self.writes]
        self.assertTrue(all(body.count("<!-- finding:") <= 150 for body in bodies))
        written = "".join(bodies)
        # A run that records must have written every finding it made.
        self.assertIn(f"<!-- finding:uninspected:{BEFORE}:{AFTER} -->", written)
        for sha in shas[-200:]:
            self.assertIn(f"<!-- finding:direct:{sha} -->", written)
        self.assertEqual(written.count("<!-- finding:"), 201)
        self.assertTrue(self.recorded)

    def test_a_finding_that_was_not_written_stops_the_record(self):
        self.many(400)
        self.routes[f"POST repos/{REPO}/issues/1/comments"] = {"error": 502}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("the issue was not written", self.out)
        self.assertFalse(self.recorded)
        # The unwritten rest was tried again, the written part was not.
        comments = [body["body"] for route, body in self.writes if route != NEW_ISSUE]
        self.assertEqual([body.count("<!-- finding:") for body in comments], [51, 51])

    def test_another_list_of_unchecked_pull_requests_is_written(self):
        shas = self.many(61, linked=True)
        for number, sha in enumerate(shas, 1):
            self.routes[pulls_path(sha)] = listing(pull(number))
            self.routes[f"repos/{REPO}/pulls/{number}/reviews?per_page=100"] = listing(review())
        # Written by an earlier run of the same range, when #2 was the one left out.
        old = f"<!-- private-push-detector -->\n<!-- finding:unchecked-pulls:{BEFORE}:{AFTER}:2 -->"
        self.routes[ISSUES] = listing(
            {"number": 4, "user": {"login": "github-actions[bot]"}, "body": old})
        self.routes[f"repos/{REPO}/issues/4/comments?per_page=100"] = listing()
        self.routes[f"POST repos/{REPO}/issues/4/comments"] = {"json": {}}
        self.assert_violation(f"unchecked-pulls:{BEFORE}:{AFTER}:1")

    def test_issue_is_written_before_the_pull_request_checks(self):
        self.routes[COMPARE] = compare([FEATURE, AFTER])
        self.routes[pulls_path(FEATURE)] = listing()
        self.routes[REVIEWS] = {"error": 403}
        self.event["commits"] = [{"id": AFTER}]
        self.assertEqual(self.detect(), 1, self.out)
        order = [(call["method"], call["route"]) for call in self.calls]
        self.assertLess(order.index(("POST", NEW_ISSUE)), order.index(("GET", REVIEWS)))

    def test_later_findings_go_to_the_issue_just_opened(self):
        self.routes[COMPARE] = compare([FEATURE, AFTER])
        self.routes[pulls_path(FEATURE)] = listing()
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED"))
        self.routes[f"POST repos/{REPO}/issues/1/comments"] = {"json": {}}
        self.assertEqual(self.detect(), 1, self.out)
        self.assertEqual([route for route, _ in self.writes],
                         [NEW_ISSUE, f"repos/{REPO}/issues/1/comments"])
        self.assertNotIn(FEATURE, self.writes[1][1]["body"])

    def test_too_many_pull_requests_are_named(self):
        shas = self.many(61, linked=True)
        for number, sha in enumerate(shas, 1):
            self.routes[pulls_path(sha)] = listing(pull(number))
            self.routes[f"repos/{REPO}/pulls/{number}/reviews?per_page=100"] = listing(review())
        body = self.assert_violation(f"unchecked-pulls:{BEFORE}:{AFTER}:1")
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

    def test_an_approval_in_the_same_second_is_no_verdict(self):
        self.routes[REVIEWS] = listing(review(at=MERGED))
        self.assert_violation("review-missing:7:claude-review")

    def test_an_answer_against_it_in_the_same_second_counts(self):
        self.routes[REVIEWS] = listing(review(), review("CHANGES_REQUESTED", at=MERGED))
        self.assert_violation("changes-requested:7")

    def test_an_answer_after_the_merge_does_not(self):
        self.routes[REVIEWS] = listing(review(), review("CHANGES_REQUESTED", at=LATER))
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


class Independence(Harness):
    """A failed read holds back only the findings it could change."""

    FIRST, SECOND, THIRD = EARLIEST, "2026-12-20T10:00:00Z", EARLIER

    def assert_partial(self, *keys):
        body = self.assert_violation(*keys)
        self.assertIn("may be incomplete", body)
        self.assertIn("::error::UNKNOWN: #7: ", self.out)
        self.assertFalse(self.recorded)

    def events_fail(self, *reviews):
        self.routes[REVIEWS] = listing(*reviews)
        self.routes[EVENTS] = {"error": 502}

    def test_unreadable_events_keep_requested_changes_after_the_dismissed_review(self):
        self.events_fail(review("DISMISSED", at=self.FIRST),
                         review("CHANGES_REQUESTED", at=self.SECOND))
        self.assert_partial("changes-requested:7")

    def test_unreadable_events_report_nothing_the_dismissed_review_could_answer(self):
        # It may have been an approval that was still standing at the merge.
        self.events_fail(review("CHANGES_REQUESTED", at=self.FIRST),
                         review("DISMISSED", at=self.SECOND))
        self.assert_unknown("HTTP 502")

    def test_an_unread_review_hides_no_requested_changes_of_the_same_second(self):
        for pair in ((("CHANGES_REQUESTED", 1), ("DISMISSED", 2)),
                     (("DISMISSED", 2), ("CHANGES_REQUESTED", 1))):
            with self.subTest(pair=pair):
                self.events_fail(*(review(state, at=self.FIRST, order=order) for state, order in pair))
                self.assert_partial("changes-requested:7")

    def test_unreadable_events_are_asked_once_and_are_no_missing_review(self):
        self.events_fail(review("DISMISSED", at=self.FIRST), review("DISMISSED", at=self.SECOND))
        self.assert_unknown("HTTP 502")
        self.assertEqual(self.out.count("::error::UNKNOWN: "), 1, self.out)
        self.assertEqual([c["route"] for c in self.calls].count(EVENTS), 1)

    def test_a_later_dismissal_is_reported_after_an_unread_one(self):
        self.routes[REVIEWS] = listing(review(at=self.SECOND, body=f"Reviewed head={HEAD} base={FEATURE}"),
                                       review("DISMISSED", at=self.THIRD, order=41))
        self.routes[base_path(FEATURE)] = {"error": 502}
        self.routes[EVENTS] = listing()
        self.assert_partial("review-dismissed:7")

    def unread_base(self, *reviews):
        self.routes[base_path(FEATURE)] = {"error": 502}
        self.routes[REVIEWS] = listing(*reviews)

    def unread(self, at):
        return review(at=at, body=f"Reviewed head={HEAD} base={FEATURE}")

    def test_an_unread_base_keeps_requested_changes_after_it(self):
        self.unread_base(self.unread(self.FIRST), review("CHANGES_REQUESTED", at=self.SECOND))
        self.assert_partial("changes-requested:7")

    def test_an_unread_base_reports_nothing_that_approval_could_answer(self):
        self.routes[base_path(SKIPPED)] = {"json": {"status": "diverged"}}
        off_base = review(at=self.SECOND, body=f"Reviewed head={HEAD} base={SKIPPED}")
        for reviews in ((review("CHANGES_REQUESTED", at=self.FIRST), self.unread(self.SECOND)),
                        (self.unread(self.FIRST), off_base),
                        (self.unread(self.FIRST),)):
            with self.subTest(reviews=reviews):
                self.unread_base(*reviews)
                self.assert_unknown("HTTP 502")

    def test_a_later_approval_that_was_read_still_counts(self):
        self.unread_base(self.unread(self.FIRST), review(at=self.SECOND))
        self.assert_unknown("HTTP 502")

    def test_an_unread_merge_commit_keeps_requested_changes_after_the_approval(self):
        self.routes[MERGE_COMMIT] = {"error": 502}
        self.routes[REVIEWS] = listing(review(at=self.FIRST),
                                       review("CHANGES_REQUESTED", at=self.SECOND))
        self.assert_partial("changes-requested:7")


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

    def test_it_survives_an_unreadable_review_list(self):
        self.routes[REVIEWS] = {"error": 502}
        body = self.assert_violation("pushed-as-merge:7")
        self.assertIn("may be incomplete", body)


class LocalMerge(Harness):
    """A merge commit made outside GitHub and pushed marks the pull request merged too."""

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
        self.routes[REVIEWS] = listing(review("CHANGES_REQUESTED", at=EARLIEST), review())
        self.assert_unknown("HTTP 502")
        # The base is not held against a default branch nobody read.
        self.assertFalse([c for c in self.calls if "...None" in str(c["route"])])
        self.assertEqual(self.out.count("::error::UNKNOWN: "), 1, self.out)


class MissingFields(Harness):
    """A field that was not returned is not an empty one."""

    def test_an_unreadable_base_of_a_pull_request_is_not_another_base(self):
        for broken in (dict(pull(), base={"ref": None, "repo": {"full_name": REPO}}),
                       dict(pull(), base={"ref": "main", "repo": {"full_name": None}}),
                       dict(pull(), head={}),
                       dict(pull(), merged_at="yesterday"),
                       {k: v for k, v in pull().items() if k != "merged_at"}):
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


class ReplacedCommits(Harness):
    """What `before` holds was on the default branch, whatever replaced it since."""

    def setUp(self):
        super().setUp()
        # A skipped push added SKIPPED after the record at BEFORE; this one removes it.
        self.event.update(before=SKIPPED, after=BEFORE, forced=True, commits=[])
        self.routes[f"repos/{REPO}/compare/{BEFORE}...{BEFORE}?per_page=100"] = compare(
            [], status="identical")
        self.replaced = f"repos/{REPO}/compare/{BEFORE}...{SKIPPED}?per_page=100"
        self.routes[self.replaced] = compare([SKIPPED])
        self.routes[pulls_path(SKIPPED)] = listing()
        self.force = f"force-push:{SKIPPED}:{BEFORE}:{RUN_ID}"

    def test_the_removed_commit_is_inspected(self):
        self.assert_violation(self.force, f"direct:{SKIPPED}")
        self.assertTrue(self.recorded)

    def test_an_unreadable_removed_range_records_nothing(self):
        self.routes[self.replaced] = {"error": 404}
        body = self.assert_violation(self.force)
        self.assertIn("may be incomplete", body)
        self.assertFalse(self.recorded)

    def test_more_removed_commits_than_are_inspected_are_named(self):
        shas = [f"{i:040x}" for i in range(100, 300)] + [SKIPPED]
        self.routes[self.replaced] = compare(shas)
        for sha in shas:
            self.routes[pulls_path(sha)] = listing(pull())
        body = self.assert_violation(self.force, f"uninspected:{BEFORE}:{BEFORE}:{SKIPPED}")
        self.assertIn(f"`{BEFORE}...{SKIPPED}`", body)

    def test_a_before_the_record_already_covers_adds_nothing(self):
        # A scheduled run recorded this push's head before the push run started.
        self.event.update(before=BEFORE, after=AFTER, forced=False)
        self.routes[HISTORY] = history(detector_run(head=AFTER))
        self.routes[f"repos/{REPO}/compare/{AFTER}...{AFTER}?per_page=100"] = compare(
            [], status="identical")
        self.routes[f"repos/{REPO}/compare/{AFTER}...{BEFORE}?per_page=100"] = compare(
            [], status="behind")
        self.assert_clean()
        self.assertTrue(self.recorded)

    def test_the_same_force_push_again_is_written_again(self):
        old = f"<!-- private-push-detector -->\n<!-- finding:force-push:{SKIPPED}:{BEFORE}:900 -->"
        self.routes[ISSUES] = listing(
            {"number": 4, "user": {"login": "github-actions[bot]"}, "body": old})
        self.routes[f"repos/{REPO}/issues/4/comments?per_page=100"] = listing()
        self.routes[f"POST repos/{REPO}/issues/4/comments"] = {"json": {}}
        self.assert_violation(self.force, f"direct:{SKIPPED}")


def unrelated(base, head):
    """GitHub's answer to a compare of two commits that share no history."""
    return {"error": 404, "message": f"No common ancestor between {base} and {head}."}


class RewrittenHistory(Harness):
    """The recorded head shares no history with the default branch any more."""

    NEW = "9" * 40

    def setUp(self):
        super().setUp()
        self.routes[HISTORY] = history(detector_run(head=OLD))
        self.routes[self.since(OLD, AFTER)] = unrelated(OLD, AFTER)
        self.routes[pulls_path(AFTER)] = listing()
        self.routes[f"repos/{REPO}"] = {"json": {"default_branch": "main"}}

    @staticmethod
    def since(base, head):
        return f"repos/{REPO}/compare/{base}...{head}?per_page=100"

    def test_the_rewriting_push_is_reported_and_recorded(self):
        self.event.update(before=OLD, forced=True)
        self.assert_violation(f"unrelated:{OLD}:{AFTER}", f"direct:{AFTER}",
                              f"force-push:{OLD}:{AFTER}:{RUN_ID}")
        self.assertTrue(self.recorded, self.out)

    def test_a_later_push_has_its_own_commits_inspected(self):
        self.event["before"] = self.NEW
        self.event["commits"] = [{"id": FEATURE}, {"id": AFTER}]
        self.routes[self.since(self.NEW, AFTER)] = compare([FEATURE, AFTER])
        self.routes[pulls_path(FEATURE)] = listing()
        self.routes[self.since(OLD, self.NEW)] = unrelated(OLD, self.NEW)
        self.routes[pulls_path(self.NEW)] = listing(pull())
        self.assert_violation(f"unrelated:{OLD}:{AFTER}", f"unrelated:{OLD}:{self.NEW}",
                              f"direct:{FEATURE}", f"direct:{AFTER}")
        self.assertTrue(self.recorded, self.out)

    def test_the_schedule_looks_at_the_head_and_records(self):
        self.assert_violation(f"unrelated:{OLD}:{AFTER}", f"direct:{AFTER}", event_name="schedule")
        self.assertTrue(self.recorded, self.out)

    def test_commits_removed_after_the_rewrite_are_still_inspected(self):
        # A push that started no run added SKIPPED to the old history.
        self.event.update(before=SKIPPED, forced=True)
        self.routes[self.since(SKIPPED, AFTER)] = unrelated(SKIPPED, AFTER)
        self.routes[self.since(OLD, SKIPPED)] = compare([SKIPPED])
        self.routes[pulls_path(SKIPPED)] = listing()
        self.assert_violation(f"unrelated:{OLD}:{AFTER}", f"unrelated:{SKIPPED}:{AFTER}",
                              f"direct:{AFTER}", f"direct:{SKIPPED}",
                              f"force-push:{SKIPPED}:{AFTER}:{RUN_ID}")
        self.assertTrue(self.recorded, self.out)

    def test_any_other_answer_is_unknown_and_the_push_is_still_inspected(self):
        self.event["before"] = self.NEW
        self.routes[self.since(self.NEW, AFTER)] = compare([AFTER])
        self.routes[self.since(OLD, self.NEW)] = compare([self.NEW])
        self.routes[pulls_path(self.NEW)] = listing(pull())
        for answer in ({"error": 404}, {"error": 502},
                       {"error": 502, "message": "No common ancestor between x and y."}):
            with self.subTest(answer=answer):
                self.routes[self.since(OLD, AFTER)] = answer
                self.assert_violation(f"direct:{AFTER}")
                self.assertIn(f"UNKNOWN: commit range: HTTP {answer['error']}", self.out)
                self.assertFalse(self.recorded)

    def test_an_approval_base_without_common_history_is_off_the_default_branch(self):
        self.routes[HISTORY] = history(detector_run())
        self.routes[pulls_path(AFTER)] = listing(pull())
        self.routes[base_path(OLD)] = unrelated(OLD, BEFORE)
        self.assert_violation("review-base:7")
        self.assertTrue(self.recorded, self.out)


class BoundedSearch(Harness):
    """Running out of the runs looked at is not there being no record."""

    def setUp(self):
        super().setUp()
        self.routes[f"repos/{REPO}"] = {"json": {"default_branch": "main"}}

    def runs(self, count):
        """`count` runs that did not record, newest first."""
        found = [detector_run(999 - i, head=AFTER) for i in range(count)]
        for run in found:
            self.routes[jobs_path(run["id"])] = counted("jobs", detector_job("skipped"))
        return found

    def test_a_record_behind_twenty_failed_runs_is_found(self):
        self.routes[HISTORY] = history(*self.runs(20), detector_run(900, head=BEFORE))
        self.assert_clean()
        self.assertTrue(self.recorded)

    def test_no_record_among_the_newest_runs_is_unknown(self):
        self.routes[HISTORY] = history(*self.runs(100), total=101)
        self.assert_unknown("older runs were not looked at", event_name="schedule")
        # The push still inspects its own range, and reports no missing baseline.
        self.assert_unknown("older runs were not looked at")

    def test_no_record_at_all_is_still_an_absence(self):
        self.routes[HISTORY] = history(*self.runs(100))
        self.assert_violation(f"no-baseline:{AFTER}")
        self.assertTrue(self.recorded)


class Contradictions(Harness):
    """A response that disagrees with itself was not read."""

    def setUp(self):
        super().setUp()
        self.routes[f"repos/{REPO}"] = {"json": {"default_branch": "main"}}

    def test_a_contradictory_range(self):
        other = f"repos/{REPO}/compare/{OLD}...{AFTER}?per_page=100"
        self.routes[HISTORY] = history(detector_run(head=OLD))
        pages = compare([FEATURE, AFTER])["pages"][0]
        for entry, needle in (
                (compare([], status="identical"), "does not fit"),
                (compare([], status="ahead"), "does not fit"),
                (compare([], status="diverged"), "does not fit"),
                (compare([AFTER], status="behind"), "does not fit"),
                (compare([FEATURE]), "the head is not among"),
                (compare([AFTER, AFTER], total=1), "read 1 of 1 commits"),
                ({"pages": [pages, dict(pages, status="behind")]}, "the pages disagree"),
                ({"pages": [pages, dict(pages, total_commits=3)]}, "the pages disagree")):
            with self.subTest(entry=entry):
                self.routes[other] = entry
                self.assert_unknown(needle, event_name="schedule")

    def test_the_same_head_is_identical_or_unknown(self):
        self.routes[HISTORY] = history(detector_run(head=AFTER))
        self.routes[f"repos/{REPO}/compare/{AFTER}...{AFTER}?per_page=100"] = compare(
            [], status="behind")
        self.assert_unknown("does not fit", event_name="schedule")

    def test_two_commits_are_not_identical(self):
        self.routes[base_path(OLD)] = {"json": {"status": "identical"}}
        self.assert_unknown("not identical")

    def test_a_count_below_the_entries(self):
        self.routes[jobs_path(900)] = counted("jobs", detector_job(), total=0)
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("read 1 of 0", self.out)
        self.assertFalse(self.recorded)
        self.routes[jobs_path(900)] = counted("jobs", detector_job())
        self.routes[HISTORY] = history(detector_run(), total=0)
        self.assertEqual(self.detect(), 1, self.out)
        self.assertIn("does not match its count", self.out)
        self.assertFalse(self.recorded)

    def test_a_review_dismissed_twice(self):
        self.routes[REVIEWS] = listing(review("DISMISSED", order=41))
        self.routes[EVENTS] = listing(*(
            {"event": "review_dismissed", "created_at": at,
             "dismissed_review": {"review_id": 41, "state": "approved"}}
            for at in (EARLIER, LATER)))
        self.assert_unknown("dismissed twice")


class Shape(unittest.TestCase):
    def test_permissions_and_no_interpolation_in_the_program(self):
        self.assertEqual(WORKFLOW_DOC["permissions"], {})
        self.assertEqual(JOB["permissions"], {
            "actions": "read", "contents": "read", "issues": "write", "pull-requests": "read"})
        self.assertNotIn("${{", STEP["run"])
        self.assertNotIn("secrets.", WORKFLOW.read_text(encoding="utf-8"))
        self.assertNotIn("concurrency", JOB)

    def test_the_workflow_takes_no_input(self):
        # YAML reads the key `on` as true.
        self.assertEqual(WORKFLOW_DOC[True], {"workflow_call": None})
        self.assertNotIn("inputs.", WORKFLOW.read_text(encoding="utf-8"))


class RunnerRoutingTest(unittest.TestCase):
    def test_only_trusted_private_events_can_opt_in(self):
        self.assertEqual(
            WORKFLOW_DOC["jobs"]["detect"]["runs-on"],
            "${{ vars.ARC_SERVICE_CHECKS == 'true' && github.event.repository.private && "
            "(github.event_name == 'push' || github.event_name == 'schedule') "
            "&& 'mctlhq-linux' || 'ubuntu-latest' }}",
        )


if __name__ == "__main__":
    unittest.main()
