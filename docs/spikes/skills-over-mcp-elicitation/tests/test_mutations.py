"""Prove the negative tests can fail.

Each entry removes one rule from a throwaway copy of the model, runs only the
tests that are supposed to notice, and requires an assertion failure. The
tracked model.py is never touched. A replacement that no longer matches exactly
once fails the test, so a mutation cannot silently become a no-op.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]

# (rule removed, test class that must fail, original text, replacement)
MUTATIONS = (
    ("skill frontmatter grants tools", "T1MaliciousSkill",
     "return set(caller_scopes)\n",
     "return set(caller_scopes) | set(skill_frontmatter.get('allowed-tools', '').split())\n"),
    ("list is not filtered", "T2CrossTenant",
     "visible = [s for s in self.skills if self._authorized(principal, s)]",
     "visible = list(self.skills)"),
    ("get is not authorized", "T2CrossTenant",
     "match = self._resolve(uri, may=lambda s: self._authorized(principal, s))",
     "match = self._resolve(uri, may=lambda s: True)"),
    ("direct read is not authorized", "T2CrossTenant",
     "target = self._resolve(uri, may=lambda s: self._authorized(principal, s))",
     "target = self._resolve(uri, may=lambda s: True)"),
    ("denial differs from not found", "T2CrossTenant",
     "target = self._resolve(uri, may=lambda s: self._authorized(principal, s))\n",
     "target = self._resolve(uri, may=lambda s: True)\n"
     "        if target and not self._authorized(principal, target[0]):\n"
     "            raise RpcError(-32001, 'access denied')\n"),
    ("skill is read before authorization", "FailedReads",
     "if uri.startswith(root) and may(skill):",
     "self._files(skill)\n            if uri.startswith(root) and may(skill):"),
    ("failed read becomes an empty skill", "FailedReads",
     "            raise catalog_error()\n        return files", "            return {}\n        return files"),
    ("a skill without SKILL.md is served", "FailedReads",
     '"SKILL.md" not in files or ', ""),
    ("approval follows a changed artifact", "T8ApprovalBoundary",
     "and self.approved_digest == self.artifact_digest)", "and True)"),
    ("gateway advertises skills nobody serves", "GatewayErrorCodes",
     "if any(u.extension_enabled for u in self.upstreams.values()):", "if True:"),
    ("approval bound to no artifact", "T8ApprovalBoundary",
     "not execution.artifact_digest or ", ""),
    ("refusal leaves the request open", "T8ApprovalBoundary",
     'if action not in ("accept", "decline", "cancel"):', 'if action != "accept":'),
    ("refusal recorded as an answer", "T8ApprovalBoundary",
     'if action == "accept":\n        execution.clarifications', 'if action:\n        execution.clarifications'),
    ("any action settles", "T8ApprovalBoundary",
     'if action not in ("accept", "decline", "cancel"):', "if False:"),
    ("gateway collapses error codes on get", "GatewayErrorCodes",
     "if error.code != INVALID_PARAMS:", "if False:"),
    ("gateway collapses error codes on read", "GatewayErrorCodes",
     "if failure.code != INVALID_PARAMS:", "if False:"),
    ("cache ignores the principal", "CacheKey",
     "key = (principal, self.server_label, skill_uri, file_uri)",
     "key = (self.server_label, skill_uri, file_uri)"),
    ("cache ignores the skill", "CacheKey",
     "key = (principal, self.server_label, skill_uri, file_uri)",
     "key = (principal, self.server_label, file_uri)"),
    ("partial response ends the wait", "T8ApprovalBoundary",
     "    if not execution.input_requests:\n        execution.waiting_on = None\n",
     "    execution.waiting_on = None\n"),
    ("unknown request id is accepted", "T8ApprovalBoundary",
     ' or request_id not in execution.input_requests:\n        return\n',
     ':\n        return\n    execution.input_requests.setdefault(request_id, {})\n'),
    ("an answer ends an approval wait", "T8ApprovalBoundary",
     'execution.waiting_on != "input" or ', ""),
    ("unrecognised host status is supported", "T5UnsupportedHost",
     'if self.status != "documented-supported":', 'if self.status == "unknown":'),
    ("pinned digest is ignored", "T3ChangedContent",
     "if (skill_pinned or pinned is not None) and digest(data) != pinned:", "if False:"),
    ("supporting-file pin needs a skill pin", "T3ChangedContent",
     "if (skill_pinned or pinned is not None) and", "if skill_pinned and"),
    ("unreadable file is reported absent", "FailedReads",
     " or None in files.values():", ":"),
    ("upstreams are consumed once", "GatewayConstruction",
     "        upstreams = list(upstreams)\n", ""),
    ("task update approves", "T8ApprovalBoundary",
     "        apply_elicitation(execution, request_id, response)\n",
     "        apply_elicitation(execution, request_id, response)\n        execution.approved_digest = execution.artifact_digest\n"),
    ("extension is assumed", "T4NoNegotiation",
     'return "skills" if declared else "baseline"', 'return "skills"'),
    ("unknown host becomes unsupported", "T5UnsupportedHost",
     'return "unknown"\n', 'return "unsupported"\n'),
    ("unsupported host reported as failed", "T5UnsupportedHost",
     '            return "unsupported"\n', '            return "failed"\n'),
    ("approval not bound to the artifact", "T8ApprovalBoundary",
     'session.get("digest") != execution.artifact_digest:', "False:"),
    ("any surface may decide", "T8ApprovalBoundary",
     'session.get("surface") == "decide_page" and session.get("fresh")', 'session.get("fresh")'),
    ("upstream without the extension is listed", "GatewayFallbackAndProvenance",
     "if not upstream.extension_enabled or not self._granted(principal, label):",
     "if not self._granted(principal, label):"),
    ("reference is resolved as a path", "T6PathTraversal",
     "get(target[1])",
     "get(__import__('posixpath').normpath(target[1]))"),
    ("disabled skill stays served", "T7Revocation",
     ' or not skill["enabled"]:', ":"),
    ("cache never expires", "T7Revocation", "if now_ms < expires:", "if True:"),
    ("an accepted answer approves", "T8ApprovalBoundary",
     "    del execution.input_requests[request_id]\n",
     "    del execution.input_requests[request_id]\n    execution.approved_digest = execution.artifact_digest\n"),
    ("empty inputRequests accepted", "T8ApprovalBoundary",
     'if view["status"] == "input_required" and not view.get("inputRequests"):', "if False:"),
    ("approval wait reported as input_required", "T8ApprovalBoundary",
     'if execution.waiting_on == "external_approval":\n        return {"status": "working"}',
     'if execution.waiting_on == "external_approval":\n        return {"status": "input_required"}'),
    ("MFA not required", "T8ApprovalBoundary",
     '\n            and session.get("mfa")):', "):"),
    ("no upstream namespace", "T9SameName",
     'return f"skill://{label}/" + uri[len("skill://"):]', "return uri"),
    ("direct URI skips the upstream grant", "T10UpstreamGrant",
     "        if not self._granted(principal, label):\n            raise not_found(uri)\n", ""),
    ("list skips the upstream grant", "T10UpstreamGrant",
     "if not upstream.extension_enabled or not self._granted(principal, label):",
     "if not upstream.extension_enabled:"),
    ("gateway uses its own identity", "T10aTenantsOfOneUpstream",
     "return principal\n", "return self.service_principal\n"),
    ("private results marked public", "T10aTenantsOfOneUpstream",
     'return {"skill": self._entry(match[0]), "ttlMs": 60000, "cacheScope": "private"}',
     'return {"skill": self._entry(match[0]), "ttlMs": 60000, "cacheScope": "public"}'),
    ("revoked grant keeps issued URIs", "T11RevokedGrant",
     "        if not self._granted(principal, label):\n            raise not_found(uri)\n", ""),
)


class Mutations(unittest.TestCase):
    def run_class(self, root, name):
        return subprocess.run(
            [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", str(root / "tests"),
             "-p", "test_skills.py", "-k", f"test_skills.{name}."],
            capture_output=True, text=True, timeout=60)

    def test_every_removed_rule_is_noticed(self):
        source = (SPIKE / "model.py").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(SPIKE / "tests", root / "tests")
            for rule, name, old, new in MUTATIONS:
                with self.subTest(rule=rule):
                    self.assertEqual(source.count(old), 1, "mutation no longer matches")
                    (root / "model.py").write_text(source, encoding="utf-8")
                    clean = self.run_class(root, name)
                    self.assertEqual(clean.returncode, 0, clean.stderr)
                    self.assertNotIn("Ran 0 tests", clean.stderr)
                    (root / "model.py").write_text(source.replace(old, new), encoding="utf-8")
                    mutated = self.run_class(root, name)
                    self.assertNotEqual(mutated.returncode, 0, "negative test did not fail")
                    self.assertIn("AssertionError", mutated.stderr)


if __name__ == "__main__":
    unittest.main()
