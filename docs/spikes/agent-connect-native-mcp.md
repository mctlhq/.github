# MCTL Agent Connect: native-MCP cross-principal collaboration (feasibility spike)

Status: **Proposed only; decision pending owner.** Research report for
mctlhq/.github#453 (first work package, GO_RESEARCH 2026-12-02).
Provisional verdict: **NATIVE_MCP_ASYNC_ONLY** (see D12).

No SpikeDefinition or EpicDefinition is created by this report. #453 stays the
future EpicDefinition root. If a formal SpikeDefinition is needed later, bind it
to a separately approved child spike issue, never to #453.

## D0 Non-claims and evidence tags

- Nothing was executed. No client was run, no account linked, no OAuth
  registered, no authenticated call made, no issue or label created.
- `UNKNOWN` is never `PASS`. An unsupported, unsourced or ambiguous cell is
  `FAIL` or `UNKNOWN`, and live autonomous mode is blocked for that host.
- Three evidence classes are kept apart: documented support, actually observed
  end-to-end results, and unmeasured behaviour. This report has no observed
  end-to-end results. A documentation-only report cannot declare
  `NATIVE_MCP_AUTONOMOUS_READY`.
- Tags: `[CODE]` code read in a pinned repo, `[CONFIG]` deployed or committed
  configuration, `[DOC]` vendor or repo documentation, `[REF]` reference to an
  existing report, `unknown (not observed)` not read in this run.
- This run had read access to the `mctlhq/.github` clone and the gitops
  checkout only. Vendor documentation was not fetched. Every vendor cell below
  is therefore `UNKNOWN` with source `unknown (not observed)` until a follow-up
  records the URL and access date.
- No secrets, tokens, account identifiers or transcripts appear here.

## D1 Evidence pins

| Repository | SHA (40-hex) | Read date |
|---|---|---|
| mctlhq/.github | `3818e531a2a733b11f5f12f3c3b39ce2d1e7a228` | 2026-12-02 |
| mctlhq/mctl-api | unknown (not observed) | not read |
| mctlhq/mctl-agents | unknown (not observed) | not read |
| mctlhq/mctl-claude-remote | unknown (not observed) | not read |
| mctlhq/mctl-telegram | unknown (not observed) | not read |
| mctlhq/mctl-gitops | unknown (not observed) | services checkout read 2026-12-02 at an unpinned worktree head |

Unpinned repositories block any claim that depends on their content.

## D2 Current-state and duplicate map

State is `unknown (not observed)` for every issue: issue bodies were not read in
this run. Epic lifecycle is `[CONFIG]` from `roadmap/` in the pinned clone.

| Item | State | Owner repo | Agent Connect reuses | Must not duplicate |
|---|---|---|---|---|
| claude-remote#107 | unknown (not observed) | mctl-claude-remote | context-request pattern (gap analysis only) | a bridge-shaped delivery path |
| claude-remote#108 | unknown (not observed) | mctl-claude-remote | as #107 | as #107 |
| claude-remote#146 | unknown (not observed) | mctl-claude-remote | as #107 | as #107 |
| .github#281 | epic `cross-client-codex-review` lifecycle `active` [CONFIG] | .github | work item `mcp-intents` (mctl-api#868): WorkItems and intents | a second inbox or store |
| .github#311 | unknown (not observed) | unknown | unknown | unknown |
| .github#437 | unknown (not observed) | unknown | unknown | unknown |
| .github#181 | epic `agent-governance-decision-assurance` `active` [CONFIG] | .github | approval and decision assurance | a second approval system |
| .github#375 | epic `unified-identity` `completed` [CONFIG] | .github | revocation and fencing semantics | a second identity system |
| .github#236 | epic `mcp-gateway` `paused` [CONFIG] | .github | caller token contract, per-tool policy, "discovery narrows, never grants" [REF mcp-gateway-g0] | a second gateway |
| .github#237 | `mcp-gateway` work items, `paused` [CONFIG] | .github | as #236 | as #236 |
| .github#405 | unknown (not observed) | unknown | unknown | unknown |
| .github#407 | unknown (not observed) | unknown | unknown | unknown |
| .github#309 | spike `team-assistants-shared-memory-economics` `active` [CONFIG] | .github | shared-memory economics findings | a second memory-sharing model |
| .github#451 | unknown (not observed) | unknown | unknown | unknown |
| .github#393 | unknown (not observed) | unknown | unknown | unknown |
| .github#427 | unknown (not observed) | unknown | unknown | unknown |
| .github#428 | spike report exists [REF commercial-f0-first-offer], state unknown | .github | commercial framing | commercial launch or pricing |
| mctl-telegram#1312 | unknown (not observed) | mctl-telegram | PA standing-permission approval pattern (pattern only) | PA gates |
| mctl-telegram#1320 | unknown (not observed) | mctl-telegram | as #1312 | as #1312 |
| mctl-agents#891 | spike `siwc-end-user-cli` `proposed` [CONFIG]; issue state unknown | mctl-agents | SIWC/BYOS policy evidence | reinterpretation of its restrictions |
| mctl-gitops#2278 | unknown (not observed); `grep -rl "2278\|same-principal"` over services found no match, which is not evidence of absence | mctl-gitops | same-principal worker restriction | reinterpretation of it |

Also reused as prior art [REF]: `agent-client-compatibility` (#290 step ladder),
`automation-control-plane` (#318, EXTEND_MCTL_API, no new workflow engine),
`journey-intent-correlation` (#306, REUSE_WORK_ITEM_ID),
epic `claude-remote-inbound-channels` (`completed`; bridge-shaped, gap analysis only).

Deployed facts [CONFIG]:
- `labs/claude-remote`: Argo CD Synced and Healthy, image `0.31.0`, but
  `replicaCount: 0` (paused 2026-10-29, account on hold). Healthy here means only
  that zero replicas are reconciled. The context-request path is not running.
- `labs/agent-worker-pa`: platform-operated runtime, `replicaCount: 1`, tool
  calls run server-side in mctl-telegram. Not a user's own subscription.
- `labs/agent-worker-managed-preview`: platform-operated pool, `replicaCount: 1`,
  header says no account is on the managed runtime yet.
- mctl-api deployed config (`TENANT_AUTHZ_MODE`): unknown (not observed).

## D3 Three-capability split

| Capability | Needs | Weakest host path that satisfies it |
|---|---|---|
| (a) Published context retrieval | Remote MCP with OAuth; snapshot read tool; grant check | Any host that can call a remote MCP tool on demand. Host support: UNKNOWN. |
| (b) Async inbox/outbox | As (a) plus durable request store; the receiver must pull | A host the recipient opens manually and asks to read `agent_inbox`. No unattended trigger needed. |
| (c) Fresh recipient-generated answer | Unattended trigger, MCP tools in that run, enforceable isolation to the pinned snapshot, eligible provider policy | Not established for any host. All required D4 steps 5-7 and D5 cells are UNKNOWN. |

## D4 Native-host capability matrix

Ladder: steps 1a-4 are reused unchanged from `agent-client-compatibility`
(transport, PRM/AS discovery, DCR, token, `tools/call`). New steps: 5 unattended
trigger, 6 MCP tools available in the unattended run, 7 enforceable context
isolation. Every cell is UNKNOWN; source for every cell is
`unknown (not observed)`, no vendor doc fetched, no client version pinned,
access date not recorded. Nothing was executed.

Rows (each separate): Claude Code CLI; Claude desktop/web connectors; Codex
CLI/IDE; Codex desktop native automations; Codex cloud; ChatGPT cloud Projects.
Split further when a follow-up finds behaviour differs.

Columns, identical for every row, with the cell value in this run:

| Column | Cell |
|---|---|
| Remote MCP OAuth (steps 1a-4) | UNKNOWN |
| Native scheduled task or automation | UNKNOWN |
| MCP tools available in unattended runs (step 6) | UNKNOWN |
| Supported trigger (step 5) | UNKNOWN |
| Minimum polling interval | UNKNOWN |
| Foreground/background/offline behaviour | UNKNOWN |
| Tool consent prompts | UNKNOWN |
| Enforceable context isolation (step 7) | UNKNOWN |
| Delivery/result latency | UNKNOWN |
| Limits | UNKNOWN |
| Overall live-autonomous status | UNKNOWN, blocked |

Consequence: live autonomous mode is blocked for all six rows.

## D5 Provider-policy matrix

Rows: Anthropic consumer subscription; Anthropic API; OpenAI ChatGPT/Codex
subscription (SIWC); OpenAI API. Columns: automated use; cross-principal
answering for a third party; commercial use; sourced quote and URL. All cells
UNKNOWN; no official document was fetched and no access date exists. Commercial
cross-principal use under independent subscriptions is PASS only with an
explicit sourced permission, so it is not PASS. Local subscription, provider API
and cloud project paths stay separate rows.

Cross-references: mctl-agents#891 (SIWC/BYOS policy) and mctl-gitops#2278
(same-principal worker restriction), both unresolved or unobserved. Standing
consent by Bob is not an exemption from provider policy, and this report does
not reinterpret either restriction.

## D6 Authorization and isolation model

- Two distinct authenticated principals from existing MCTL OAuth.
- Collaboration membership created by a single-use, expiring invitation.
- Default-deny standing grant, candidate scope `agent.context.query`, with
  fields: subject, recipient, collection, operations, classification, expiry,
  request/token ceiling, policy revision. Created only through trusted human UI.
- An authority revision that every check compares; a change denies.
- Four checkpoints: admission, claim, before inference, before result release.
- Snapshot version pinned per request and re-validated at release.
- Revocation stops queued and new work and fences in-flight release by epoch,
  as in #375 fencing. Revoke between claim and release fences the result.
- An answer already delivered cannot be recalled.
- Loop and hop limit: max hops 1, no delegation chain.
- Isolation requirement: the recipient Q&A context is technically limited to the
  pinned snapshot and minimal MCTL tools. A host that cannot enforce this has
  live mode blocked (D4 step 7).

## D7 Shared Project Snapshot contract

Immutable version and digest; allowlisted sources with stable IDs and sections;
provenance, freshness, size and retention recorded; explicit publish, version,
unshare and delete; no automatic export of local files, transcripts, memory or
sessions. Answers cite verified source IDs and state whether they are a
published retrieval or a fresh generation. A question outside the snapshot
returns insufficient evidence.

## D8 Request lifecycle

States: `pending`, `claimed`, `running`, `completed`, `refused`, `offline`,
`expired`, `outcome_unknown`.

- Lease and fence on claim; a stale epoch cannot release a result.
- Deadline and bounded concurrency per grant.
- Ambiguous crash yields `outcome_unknown`; no blind retry.
- No silent paid fallback.
- An offline recipient gives explicit `offline` status, then success after
  reconnect when the request has not expired.
- Revocation: queued requests become `refused`; claimed or running requests are
  fenced at pre-release.

## D9 Minimal tool surface and reuse

| Tool | Reuse | Gap |
|---|---|---|
| `ask_project` | WorkItem create plus intent append (mctl-api#868) | grant check and snapshot pin: gap |
| `agent_status` | WorkItem state | request-state mapping to D8: gap |
| `agent_inbox` | list intents, scoped by grant | grant scoping: gap |
| `agent_reply` | append intent | binding to claim lease and fence: gap |
| snapshot publish/read | none known | new small capability, ownership proposed to mctl-api |
| invite / grant / revoke | none | trusted UI only, never model-callable; location (portal vs PA approval patterns from mctl-telegram#1312/#1320, pattern only) proposed for owner decision |

mctl-api#868 itself was not read; the mapping is a hypothesis
(`unknown (not observed)`). Reuse does not close the gaps in the right column.

## D8b Future offline fixture and mutation-test plan (not-run)

A separate work package requiring its own owner GO. Synthetic fixtures only; no
credentials; no code is added by this PR. All results `not-run`.

Negative cases: uninvited principal denied; third principal denied before
delivery; other project denied; revoked grant stops queued and new work; revoke
between claim and release fences the result; expired grant; changed authority
revision; forged sender; duplicate delivery idempotent; out-of-snapshot question
returns insufficient evidence; withheld fact not disclosed; offline recipient
gives explicit status then success after reconnect; ambiguous crash gives
`outcome_unknown` with no retry; hop limit stops loops.

Mutation requirement: disabling each of the four checkpoints must fail at least
one test.

## D10 Acceptance plan (plan only; every result `not-run`)

Golden path, two computers and two accounts: Bob publishes a snapshot and grants
Alice `agent.context.query`; Alice's agent queries; Bob's side answers per the
mode the host allows; Bob revokes; Alice's new request is refused. The five pilot
checks from #453 are not restated here because the issue body was not read in
this run (`unknown (not observed)`); the pilot plan must copy them verbatim.
Negative tests: as D8b.

Metrics and proposed thresholds for owner decision:

| Metric | Proposed threshold |
|---|---|
| Onboarding steps / time | at most 6 steps, at most 15 min |
| Request-to-result latency (async) | p95 under 1 h, stated per host |
| Success rate | at least 95% of non-refused requests |
| Revocation window | no release after revoke commit |
| Per-owner cost | owner-set ceiling, no silent paid fallback |
| Manual interventions | 0 per request in autonomous mode |

A separate pilot GO is required before any execution.

## D11 Decomposition (no issues created)

| Follow-up | Owner repo | Dependency | Required GO | Existing issue |
|---|---|---|---|---|
| Snapshot store, grant, inbox over WorkItems | mctl-api | #868, D6 decision | implementation GO | #868 (partial) |
| Trusted UI for invite/grant/revoke | owner to choose (portal or mctl-telegram) | D6 | implementation GO | none known |
| Policy gate | mctl-agents, mctl-gitops | resolve #891, #2278 | policy decision | #891, #2278 |
| Host evidence (vendor docs, versions, D4/D5 cells) | .github | none | research GO | none |
| Offline fixtures and mutation tests | .github | D6 | fixture GO | none |
| Live two-client pilot | .github plus runtimes | all above | pilot GO | none |
| Fallback bridge research | .github | only if a concrete native gap | fallback GO | none |

## D12 Proposed verdict

**NATIVE_MCP_ASYNC_ONLY** (provisional, owner decides).

Rationale by the stated rule: `NATIVE_MCP_AUTONOMOUS_READY` is excluded in a
documentation-only package and while #891 and #2278 are unresolved.
`NATIVE_MCP_ASYNC_ONLY` applies where a manual inbox contract is feasible but
unattended trigger, isolation or policy is UNKNOWN, which holds for every D4 and
D5 cell. The inbox feasibility rests on the MCTL-side design (D9 reuse of
WorkItems and intents), not on a host test; no manual inbox PASS is claimed.
`DEFER_LIVE_COLLABORATION` would need evidence that remote MCP OAuth fails, and
none was observed. Unmeasured: every D4 and D5 cell, all of D10. Pilot
prerequisites: pinned host versions and sourced docs, accepted #891/#2278
evidence, a real-host two-principal test under a separate GO.
