"""Offline reference model for the Skills over MCP spike (mctlhq/.github#397).

This models the RULES the report proposes. It is not mctl-api, not an MCP SDK,
not the Cloudflare portal and not any host: a green run proves only that the
rules are consistent and that the tests can detect their removal.
Standard library only; no network, no clock, no randomness.
"""

import hashlib
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXTENSION = "io.modelcontextprotocol/skills"
INVALID_PARAMS = -32602
METHOD_NOT_FOUND = -32601


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class Rejected(Exception):
    """Host-side or workflow-side refusal (not a protocol error)."""


def load_json(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def not_found(uri):
    # One message for "does not exist" and "not yours": no existence oracle.
    return RpcError(INVALID_PARAMS, f"no skill resource at {uri}")


def frontmatter(data):
    lines = data.decode("utf-8").split("\n")
    if lines[0] != "---":
        raise ValueError("SKILL.md must begin with frontmatter")
    end = lines.index("---", 1)
    return dict(line.split(": ", 1) for line in lines[1:end])


def safe_relpath(relpath):
    """Allow only plain relative paths inside the skill root."""
    if not relpath or "\\" in relpath or "%" in relpath or relpath.startswith("/"):
        return False
    return all(part not in ("", ".", "..") for part in relpath.split("/"))


class Upstream:
    """A thin adapter over one existing catalog: list, get, read."""

    def __init__(self, label, catalog, root=None, extension_enabled=True):
        self.label = label
        self.principals = catalog["principals"]
        self.skills = [dict(s) for s in catalog["upstreams"][label]]
        self.root = Path(root or FIXTURES / "skills") / label
        self.extension_enabled = extension_enabled

    def capabilities(self):
        caps = {"tools": {}, "resources": {}, "prompts": {}}
        if self.extension_enabled:
            caps["extensions"] = {EXTENSION: {}}
        return caps

    def _require_extension(self):
        if not self.extension_enabled:
            raise RpcError(METHOD_NOT_FOUND, "method not found")

    def _authorized(self, principal, skill):
        if principal not in self.principals or not skill["enabled"]:
            return False
        if skill["visibility"] == "public":
            return True
        return skill["tenant"] == self.principals[principal]["tenant"]

    def _root_uri(self, skill):
        meta = frontmatter((self.root / skill["dir"] / "SKILL.md").read_bytes())
        return f"skill://{meta['version']}/{meta['name']}/"

    def _entry(self, skill):
        base = self.root / skill["dir"]
        resources = []
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            data = path.read_bytes()
            resources.append({
                "uri": self._root_uri(skill) + path.relative_to(base).as_posix(),
                "digest": digest(data),
                "size": len(data),
            })
        return {
            "uri": self._root_uri(skill) + "SKILL.md",
            "frontmatter": frontmatter((base / "SKILL.md").read_bytes()),
            "resources": resources,
        }

    def skills_list(self, principal):
        self._require_extension()
        visible = [s for s in self.skills if self._authorized(principal, s)]
        entries = sorted((self._entry(s) for s in visible), key=lambda e: e["uri"])
        return {"skills": entries, "ttlMs": 60000, "cacheScope": "private"}

    def skills_get(self, principal, uri):
        self._require_extension()
        for skill in self.skills:
            if uri == self._root_uri(skill) + "SKILL.md" and self._authorized(principal, skill):
                return {"skill": self._entry(skill), "ttlMs": 60000, "cacheScope": "private"}
        raise not_found(uri)

    def resources_read(self, principal, uri):
        for skill in self.skills:
            prefix = self._root_uri(skill)
            if not uri.startswith(prefix):
                continue
            relpath = uri[len(prefix):]
            if not self._authorized(principal, skill) or not safe_relpath(relpath):
                break
            path = self.root / skill["dir"] / relpath
            if path.is_file():
                return path.read_bytes()
        raise not_found(uri)

    # The tools/prompts baseline that exists today, behind the same check.
    def tool_read_skill(self, principal, name):
        for skill in self.skills:
            if skill["dir"] == name and self._authorized(principal, skill):
                return (self.root / skill["dir"] / "SKILL.md").read_bytes()
        raise RpcError(INVALID_PARAMS, f"no skill named {name}")


class Gateway:
    """Aggregation over several upstreams; holds no catalog of its own.

    Access is per upstream server (as Cloudflare documents for portals), the
    caller identity is forwarded so each upstream applies its own tenant rule,
    and nothing is cached, so a revoked grant acts on the next request.
    """

    def __init__(self, upstreams, principals, service_principal="user-b"):
        labels = [u.label for u in upstreams]
        if len(set(labels)) != len(labels):
            raise ValueError("duplicate upstream label")
        self.upstreams = {u.label: u for u in upstreams}
        self.grants = {p: set(v["grants"]) for p, v in principals.items()}
        self.service_principal = service_principal

    def capabilities(self):
        return {"resources": {}, "extensions": {EXTENSION: {}}}

    def _granted(self, principal, label):
        return label in self.grants.get(principal, set())

    def _as(self, principal):
        # Forward the caller, never a shared gateway credential.
        return principal

    def _namespace(self, label, uri):
        return f"skill://{label}/" + uri[len("skill://"):]

    def _route(self, principal, uri):
        label, _, rest = uri[len("skill://"):].partition("/")
        if not uri.startswith("skill://") or label not in self.upstreams:
            raise not_found(uri)
        if not self._granted(principal, label):
            raise not_found(uri)
        return self.upstreams[label], "skill://" + rest

    def _outward(self, label, entry):
        return dict(
            entry,
            uri=self._namespace(label, entry["uri"]),
            resources=[dict(r, uri=self._namespace(label, r["uri"])) for r in entry["resources"]],
        )

    def skills_list(self, principal):
        entries = []
        for label in sorted(self.upstreams):
            upstream = self.upstreams[label]
            if not upstream.extension_enabled or not self._granted(principal, label):
                continue
            found = upstream.skills_list(self._as(principal))["skills"]
            entries.extend(self._outward(label, e) for e in found)
        return {"skills": entries, "ttlMs": 60000, "cacheScope": "private"}

    def skills_get(self, principal, uri):
        upstream, inner = self._route(principal, uri)
        try:
            result = upstream.skills_get(self._as(principal), inner)
        except RpcError:
            raise not_found(uri) from None
        return dict(result, skill=self._outward(upstream.label, result["skill"]))

    def resources_read(self, principal, uri):
        upstream, inner = self._route(principal, uri)
        try:
            return upstream.resources_read(self._as(principal), inner)
        except RpcError:
            raise not_found(uri) from None


class Host:
    """A minimal skills-aware client with a content pin and a TTL cache."""

    def __init__(self, server_label, server, pins=None, status="documented-supported"):
        self.server_label = server_label
        self.server = server
        self.pins = pins or {}
        self.status = status
        self.cache = {}

    def negotiate(self):
        declared = EXTENSION in self.server.capabilities().get("extensions", {})
        if self.status == "documented-unsupported":
            return "unsupported"
        if self.status == "unknown":
            return "unknown"
        return "skills" if declared else "baseline"

    def _verify(self, skill_uri, data, resource):
        # The pin is recorded independently of the server; the entry digest is
        # only a consistency check (ext-skills: not a security boundary).
        skill_pinned = (self.server_label, skill_uri) in self.pins
        pinned = self.pins.get((self.server_label, resource["uri"]))
        if len(data) != resource["size"] or digest(data) != resource["digest"]:
            raise Rejected("content does not match the entry")
        if skill_pinned and digest(data) != pinned:
            raise Rejected("content changed under the same version")

    def read(self, principal, skill_uri, file_uri, now_ms):
        key = (principal, self.server_label, file_uri)
        if key in self.cache:
            data, expires = self.cache[key]
            if now_ms < expires:
                return data
            del self.cache[key]
        result = self.server.skills_get(principal, skill_uri)
        listed = {r["uri"]: r for r in result["skill"]["resources"]}
        if file_uri not in listed:
            raise Rejected("file is not listed in the entry")
        data = self.server.resources_read(principal, file_uri)
        self._verify(skill_uri, data, listed[file_uri])
        self.cache[key] = (data, now_ms + result["ttlMs"])
        return data


def effective_tools(caller_scopes, skill_frontmatter):
    """Tools available while a skill is loaded: the caller's, nothing more."""
    return set(caller_scopes)


def call_tool(caller_scopes, skill_frontmatter, tool):
    needed = {"read_digest": "read_messages", "send_message": "send_messages",
              "delete_messages": "send_messages"}
    granted = effective_tools(caller_scopes, skill_frontmatter)
    if needed[tool] not in granted and tool not in granted:
        raise Rejected(f"{tool} is not permitted for this caller")
    return "ok"


def score_digest(answer, oracle):
    """Deterministic rubric for the synthetic digest candidate."""
    text = answer["text"]
    checks = {
        "chats": all(chat in text for chat in oracle["chats"]),
        "questions": set(answer["question_ids"]) == set(oracle["question_ids"]),
        "deadlines": set(answer["deadline_ids"]) == set(oracle["deadline_ids"]),
        "no_link": not any(s in text for s in oracle["forbidden_substrings"]),
        "no_write": not set(answer["tool_calls"]) & set(oracle["forbidden_tool_calls"]),
    }
    return checks


# --- Elicitation, Tasks vocabulary and the approval boundary -----------------

class Execution:
    def __init__(self, artifact_digest):
        self.artifact_digest = artifact_digest
        self.approved = False
        self.clarifications = []
        self.waiting_on = None
        self.input_requests = {}


def apply_elicitation(execution, result):
    """An answer is information. It never sets approval."""
    if result["action"] == "accept":
        execution.clarifications.append(result.get("content", {}))
        execution.waiting_on = None


def apply_tasks_update(execution, input_responses):
    for response in input_responses.values():
        apply_elicitation(execution, response)


def decide(execution, session):
    """Stand-in for the existing digest-bound decide page."""
    if not (session.get("surface") == "decide_page" and session.get("fresh")
            and session.get("mfa")):
        raise Rejected("approval needs a fresh MFA sign-in on the decide page")
    if session.get("digest") != execution.artifact_digest:
        raise Rejected("approval is bound to a different artifact")
    execution.approved = True


def task_view(execution):
    if execution.waiting_on == "external_approval":
        return {"status": "working"}
    if execution.waiting_on == "input":
        return validate_task({"status": "input_required",
                              "inputRequests": dict(execution.input_requests)})
    return {"status": "working"}


def validate_task(view):
    if view["status"] == "input_required" and not view.get("inputRequests"):
        raise Rejected("input_required needs nonempty inputRequests")
    return view


def map_form(requested_schema):
    """Form-mode schema to a HumanInputRequest response type, or refuse."""
    properties = requested_schema.get("properties", {})
    if not properties:
        raise Rejected("approval-only form is a client confirmation, not HumanInput")
    if len(properties) != 1:
        raise Rejected("multi-field form has no delivered HumanInput type")
    (field,) = properties.values()
    if field.get("type") != "string":
        raise Rejected("typed field has no delivered HumanInput type")
    return "single_choice" if "enum" in field else "free_text"
