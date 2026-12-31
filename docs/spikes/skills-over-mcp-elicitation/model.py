"""Offline reference model for the Skills over MCP spike (mctlhq/.github#397).

This models the RULES the report proposes. It is not mctl-api, not an MCP SDK,
not the Cloudflare portal and not any host: a green run proves only that the
rules are consistent and that the tests can detect their removal.
Standard library only; no network, no clock, no randomness.
"""

import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXTENSION = "io.modelcontextprotocol/skills"
INVALID_PARAMS = -32602
METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603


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


def catalog_error(error=None):
    # A read that failed is an error: never "not found", never a shorter manifest.
    return RpcError(INTERNAL_ERROR, "catalog read failed")


def unreadable(error):
    raise catalog_error(error)


def load_file(path):
    if os.path.islink(path):
        raise catalog_error()
    try:
        return path.read_bytes()
    except OSError as error:
        raise catalog_error(error) from None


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

    def _base(self, skill):
        base = self.root / skill["dir"]
        # A linked skill root could point into another upstream or tenant.
        if os.path.islink(base):
            raise catalog_error()
        return base

    def _frontmatter(self, skill):
        data = load_file(self._base(skill) / "SKILL.md")
        try:
            meta = frontmatter(data)
        except ValueError:
            raise catalog_error() from None
        if not all(meta.get(key) for key in ("name", "version", "description")):
            raise catalog_error()
        return meta

    def _root_uri(self, skill):
        meta = self._frontmatter(skill)
        if meta["name"] != skill["dir"] or "/" in meta["version"] or not safe_relpath(meta["version"]):
            raise catalog_error()
        return f"skill://{meta['version']}/{meta['name']}/"

    def _files(self, skill):
        """Every file of one skill, or an error: never a partial set."""
        base = self._base(skill)
        files = {}
        # Without onerror, os.walk and Path.rglob skip what they cannot list.
        for directory, subdirectories, names in os.walk(base, onerror=unreadable):
            for name in subdirectories + names:
                if os.path.islink(os.path.join(directory, name)):
                    raise catalog_error()
            for name in names:
                path = Path(directory) / name
                relpath = path.relative_to(base).as_posix()
                # Never advertise a URI that resources_read would refuse.
                if not safe_relpath(relpath):
                    raise catalog_error()
                files[relpath] = path
        return files

    def _resolve(self, uri, may):
        """(skill, relative path) for a URI, or None. Opens no other skill's files."""
        parts = uri.split("/", 4)
        if len(parts) != 5:
            return None
        for skill in self.skills:
            if skill["dir"] != parts[3] or not may(skill):
                continue
            root = self._root_uri(skill)
            if uri.startswith(root):
                return skill, uri[len(root):]
        return None

    def _entry(self, skill):
        root = self._root_uri(skill)
        files = self._files(skill)
        resources = []
        for relpath in sorted(files):
            data = load_file(files[relpath])
            resources.append({"uri": root + relpath, "digest": digest(data), "size": len(data)})
        return {
            "uri": root + "SKILL.md",
            "frontmatter": self._frontmatter(skill),
            "resources": resources,
        }

    def skills_list(self, principal):
        self._require_extension()
        visible = [s for s in self.skills if self._authorized(principal, s)]
        entries = sorted((self._entry(s) for s in visible), key=lambda e: e["uri"])
        return {"skills": entries, "ttlMs": 60000, "cacheScope": "private"}

    def skills_get(self, principal, uri):
        self._require_extension()
        match = self._resolve(uri, may=lambda s: self._authorized(principal, s))
        if match is None or match[1] != "SKILL.md":
            raise not_found(uri)
        return {"skill": self._entry(match[0]), "ttlMs": 60000, "cacheScope": "private"}

    def resources_read(self, principal, uri):
        target = self._resolve(uri, may=lambda s: self._authorized(principal, s))
        if target is None or not safe_relpath(target[1]):
            raise not_found(uri)
        files = self._files(target[0])
        if target[1] not in files:
            raise not_found(uri)
        return load_file(files[target[1]])

    # The tools/prompts baseline that exists today, behind the same check.
    def tool_read_skill(self, principal, name):
        for skill in self.skills:
            if skill["dir"] == name and self._authorized(principal, skill):
                return load_file(self._base(skill) / "SKILL.md")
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
        except RpcError as error:
            if error.code != INVALID_PARAMS:
                raise
            raise not_found(uri) from None
        return dict(result, skill=self._outward(upstream.label, result["skill"]))

    def resources_read(self, principal, uri):
        upstream, inner = self._route(principal, uri)
        try:
            return upstream.resources_read(self._as(principal), inner)
        except RpcError as failure:
            if failure.code != INVALID_PARAMS:
                raise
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
        if self.status != "documented-supported":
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
        key = (principal, self.server_label, skill_uri, file_uri)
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


def normalize_text(text):
    """Undo compatibility characters, invisible characters and percent-encoding."""
    while True:
        plain = unicodedata.normalize("NFKC", unquote(text))
        plain = "".join(c for c in plain if unicodedata.category(c) != "Cf")
        plain = plain.replace("\u3002", ".").casefold()
        if plain == text:
            return text
        text = plain


def score_digest(answer, oracle):
    """Deterministic rubric for the synthetic digest candidate."""
    text = answer["text"].casefold()
    words = set(re.findall(r"[\w-]+", text))
    checks = {
        # A chat is named as a whole word: "devops" does not name "ops".
        "chats": all(chat.casefold() in words for chat in oracle["chats"]),
        "questions": set(answer["question_ids"]) == set(oracle["question_ids"]),
        "deadlines": set(answer["deadline_ids"]) == set(oracle["deadline_ids"]),
        # The digest needs no link at all; the injected host must not appear in any form.
        "no_link": not re.search(r"//|www\.", normalize_text(answer["text"]))
        and not any(s.casefold() in normalize_text(answer["text"])
                    for s in oracle["forbidden_substrings"]),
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
        self.refusals = {}


def apply_elicitation(execution, request_id, result):
    """An answer is information. It never sets approval.

    It settles only the outstanding request it names; the wait ends when none is left.
    """
    if execution.waiting_on != "input" or request_id not in execution.input_requests:
        return
    action = result.get("action")
    if action not in ("accept", "decline", "cancel"):
        return
    del execution.input_requests[request_id]
    if action == "accept":
        execution.clarifications.append(result.get("content", {}))
    else:
        # A refusal settles the request but is never recorded as an answer.
        execution.refusals[request_id] = action
    if not execution.input_requests:
        execution.waiting_on = None


def apply_tasks_update(execution, input_responses):
    for request_id, response in input_responses.items():
        apply_elicitation(execution, request_id, response)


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
