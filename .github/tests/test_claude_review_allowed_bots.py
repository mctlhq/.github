"""The platform bots are added to every caller's allowed-bots (mctlhq/.github).

The Claude review fails with "Workflow initiated by non-human actor" on a pull
request opened by a bot that is not in the caller's list. The platform's own
bots are named once, in the `Resolve allowed bots` step of claude-review.yml,
and both review steps must read that step's output instead of the raw input.

The step is read out of the workflow file itself and run, so a test cannot pass
against a copy that has drifted from what ships.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows" / "claude-review.yml"
DOC = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
STEPS = DOC["jobs"]["review"]["steps"]
BOTS = next(s for s in STEPS if s.get("id") == "bots")


def resolve(caller: str) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "output"
        out.touch()
        env = dict(os.environ, GITHUB_OUTPUT=str(out),
                   CALLER_BOTS=caller, PLATFORM_BOTS=BOTS["env"]["PLATFORM_BOTS"])
        subprocess.run(["bash", "-euo", "pipefail", "-c", BOTS["run"]], env=env, check=True)
        text = out.read_text(encoding="utf-8").strip()
    assert text.startswith("list="), text
    return text[len("list="):].split(",")


class AllowedBots(unittest.TestCase):
    def test_platform_bot_is_added_to_a_callers_list(self):
        got = resolve("mctl-claude-remote,github-actions,dependabot,mctl-agents,mctl-codex")
        self.assertIn("mctl-lab-bot", got)
        self.assertEqual(got[:5], ["mctl-claude-remote", "github-actions", "dependabot",
                                   "mctl-agents", "mctl-codex"])

    def test_empty_caller_list_leaves_the_platform_bots(self):
        self.assertEqual(resolve(""), ["mctl-lab-bot"])

    def test_a_bot_the_caller_already_lists_is_not_repeated(self):
        got = resolve("github-actions, mctl-lab-bot ,dependabot")
        self.assertEqual(got, ["github-actions", "mctl-lab-bot", "dependabot"])

    def test_a_wildcard_from_the_caller_is_passed_through_alone(self):
        # The action honours `*` only as the whole string; `*,x` is a literal entry.
        self.assertEqual(resolve("*"), ["*"])
        self.assertEqual(resolve(" * , github-actions"), ["*"])
        self.assertEqual(resolve("github-actions,*"), ["*"])

    def test_a_star_inside_a_name_is_not_a_wildcard(self):
        self.assertEqual(resolve("foo*"), ["foo*", "mctl-lab-bot"])

    def test_duplicates_are_matched_the_way_the_action_compares_names(self):
        self.assertEqual(resolve("MCTL-Lab-Bot[bot],dependabot"), ["MCTL-Lab-Bot[bot]", "dependabot"])

    def test_both_review_steps_read_the_resolved_list_not_the_raw_input(self):
        reviews = [s for s in STEPS if str(s.get("uses", "")).startswith("anthropics/claude-code-action")]
        self.assertEqual(len(reviews), 2)
        for step in reviews:
            self.assertEqual(step["with"]["allowed_bots"], "${{ steps.bots.outputs.list }}")

    def test_the_list_is_resolved_before_the_first_review_step(self):
        ids = [s.get("id") for s in STEPS]
        self.assertLess(ids.index("bots"), ids.index("review"))


if __name__ == "__main__":
    unittest.main()
