# MCTL Agent Connect: native-MCP cross-principal collaboration (feasibility spike)

Status: **Proposed only; decision pending owner.** Research report for
mctlhq/.github#453 (first work package, GO_RESEARCH 2026-12-02).
Provisional verdict: **NATIVE_MCP_ASYNC_ONLY** (planning recommendation; not a demonstrated integration, see D12).

No SpikeDefinition or EpicDefinition is created by this report. #453 stays the
future EpicDefinition root. If a formal SpikeDefinition is needed later, bind it
to a separately approved child spike issue, never to #453.

## D0 Non-claims and evidence tags

- Original implementer produced a report skeleton; this owner-directed documentary amendment (2026-12-02) adds public official documentation and current GitHub issue evidence. No host probe, OAuth registration, account linking, model/API call, live test, deployment, issue creation or policy change was performed for this research.
- PASS [DOC] means a specific feature is documented, not that it works against MCTL. FAIL [DOC] means a documented incompatibility with the stated path. UNKNOWN means missing or insufficient evidence. No end-to-end Agent Connect result is observed; all pilot outcomes remain not-run.
- [DOC] means official documentation or GitHub issue body read on 2026-12-02; [CONFIG] means configuration at the indicated repository revision; [REF] means earlier research, not a new observation. Repository refs and issue state are separate observations. A main SHA alone does not prove a code audit or pin a mutable issue body.
- This report neither approves subscription use nor proves end-to-end confidentiality. No credentials, account identifiers or private transcripts are included.

## D1 Evidence pins

Main ref snapshots retrieved via GitHub on 2026-12-02. Code/config audit is limited to the cited files; issue metadata is not part of Git history.

| Repository | main SHA | Evidence scope |
|---|---|---|
| mctlhq/.github | `3818e531a2a733b11f5f12f3c3b39ce2d1e7a228` | [REF] docs/spikes/agent-client-compatibility.md read at this SHA; issue bodies below |
| mctlhq/mctl-api | `6655fe204903aa05ebf74a99b83889161240c3c5` | [DOC] #868; no implementation audit |
| mctlhq/mctl-agents | `006b95b9eb273f30e992b335f84ffaae2f4c328a` | [DOC] #891; no implementation audit |
| mctlhq/mctl-claude-remote | `34369cf9873745a3b4d5c63ac851d976b81f428d` | [DOC] #107/#108/#146; no implementation audit |
| mctlhq/mctl-telegram | `94567ea44aa96a311ae99fd4564d8f945adb92c4` | [DOC] #1312/#1320; no implementation audit |
| mctlhq/mctl-gitops | `7ec0fdff3a02575ee30c7766cd64ae1b6de9f0b9` | [DOC] #2278; service values path could not be fetched at this revision (404), no new deployment claim |

Read date for every row: 2026-12-02. Source URLs: https://github.com/mctlhq/{repository}/tree/{SHA}. Issue links below are mutable snapshots read on that date. Historical implementation/deployment observations from the earlier proposal are not upgraded to verified current facts.

## D2 Current-state and duplicate map

All issue states below observed via GitHub on 2026-12-02 [DOC]. Reuse is a proposed mapping, not proof of deployed compatibility or authority.

| Issue / owner repository | Observed state and relevant scope | Reuse / do not duplicate |
|---|---|---|
| [claude-remote#107](https://github.com/mctlhq/mctl-claude-remote/issues/107) | Open; bidirectional context requests; typed bounded request gap | Correlation/context selection pattern only; not the bridge |
| [claude-remote#108](https://github.com/mctlhq/mctl-claude-remote/issues/108) | Open; cross-slot disclosure prevention and deterministic checks | Isolation negative tests; no reliance on shared thread |
| [claude-remote#146](https://github.com/mctlhq/mctl-claude-remote/issues/146) | Open; deterministic dispatch feasibility | Admission/fencing pattern; no second executor |
| [.github#281](https://github.com/mctlhq/.github/issues/281) | Open; active, 5/8 required complete per issue | WorkItems/intents and evidence; no second inbox/store |
| [.github#311](https://github.com/mctlhq/.github/issues/311) | Open; proposed governed collaboration across coding clients | Bounded context and client coordination; no new workflow engine |
| [.github#437](https://github.com/mctlhq/.github/issues/437) | Open; P0 long-running execution, first bounded slice | Existing execution lifecycle; not blanket authority |
| [.github#181](https://github.com/mctlhq/.github/issues/181) | Open; active governance epic | Existing identity, policy, approvals and evidence |
| [.github#375](https://github.com/mctlhq/.github/issues/375) | Open; proposed authority-lifecycle spike | Revocation/fencing research; not completed unified identity proof |
| [.github#236](https://github.com/mctlhq/.github/issues/236) | Open; gateway deferred, Line I first | Caller authorization boundary; do not assume new gateway shipped |
| [.github#237](https://github.com/mctlhq/.github/issues/237) | Open; deferred G1, explicit entry gates | Grant/policy contracts when ready; no new gateway by default |
| [.github#405](https://github.com/mctlhq/.github/issues/405) | Open; proposed MCP Tasks interoperability | Thin negotiated durable execution adapter, not executor |
| [.github#407](https://github.com/mctlhq/.github/issues/407) | Open; proposed MCP Events | Existing event infrastructure; notification is not model-turn authority |
| [.github#309](https://github.com/mctlhq/.github/issues/309) | Open; shared managed team assistant research | Economics/context patterns; distinct product and ownership |
| [.github#451](https://github.com/mctlhq/.github/issues/451) | Open; proposed self-service MCP hosting | Hosting capability if needed, not another agent runtime |
| [.github#393](https://github.com/mctlhq/.github/issues/393) | Open; agent-native UI-optional alignment | Server-authoritative UX and policy |
| [.github#427](https://github.com/mctlhq/.github/issues/427) | Open; commercialization planning | Product economics; no pricing/payment activation |
| [.github#428](https://github.com/mctlhq/.github/issues/428) | Closed; first-offer research | Demand/cost framing only |
| [telegram#1312](https://github.com/mctlhq/mctl-telegram/issues/1312) | Closed; PA threat model/phase 0 boundary | Approval UX pattern; no expansion of PA consent |
| [telegram#1320](https://github.com/mctlhq/mctl-telegram/issues/1320) | Open; approval binding, drift checks, standing permissions via trusted UX | Exact authority revision, expiry, receipts; not transferable grants |
| [agents#891](https://github.com/mctlhq/mctl-agents/issues/891) | Open; proposed same-user SIWC/BYOS | Policy gate; explicitly no one user's subscription funding another's work |
| [gitops#2278](https://github.com/mctlhq/mctl-gitops/issues/2278) | Open; optional operator-controlled pull worker, same principal AND tenant only | Policy boundary, not a cross-user implementation route |

Additional evidence: [api#868](https://github.com/mctlhq/mctl-api/issues/868) is closed; issue describes existing `mctl_create_work_item`, `mctl_append_work_item_intent`, `mctl_list_work_item_intents` wrappers, server-owned authorization and idempotency. [REF] [agent-client-compatibility at pinned SHA](https://github.com/mctlhq/.github/blob/3818e531a2a733b11f5f12f3c3b39ce2d1e7a228/docs/spikes/agent-client-compatibility.md) reports earlier tokenless transport/discovery tests only (2026-11-13); registration/authenticated calls untested. No proof of Agent Connect itself.

Deployment caveat: earlier investigator reported claude-remote replicaCount 0, PA and managed-preview as platform runtimes; not independently reverified here. mctl-api deployed TENANT_AUTHZ_MODE unknown. Do not infer readiness from an Argo Healthy label.

## D3 Three-capability split

| Capability | Evidence and weakest path |
|---|---|
| Published context retrieval | [DOC] native remote MCP/OAuth is documented for Claude Code and Codex; implement server-side snapshot read/grant enforcement before a real host test. No recipient inference needed. |
| Async inbox/outbox | [DOC] #868 documents durable handoff wrappers; manual open-and-pull via native clients is a plausible design. Cross-principal grant enforcement and actual round trip not-run. |
| Fresh recipient-generated answer | [DOC] several native host scheduling mechanisms exist (D4); no end-to-end isolation or cross-principal subscription permission established (D5). Keep disabled. |

## D4 Native-host capability matrix

All official vendor pages below accessed 2026-12-02. Documentation access date is the version pin for hosted surfaces; actual installed host versions, entitlement and behavior must be captured in a separately approved pilot. No client executable was run. PASS denotes only the named documented capability, never a successful MCTL test. UNKNOWN cells refer to the listed row sources: those sources do not establish the claimed capability. D4 transport ladder references #290; the new checks are the Matrix A columns "Trigger" and "MCP in unattended run" and the Matrix B column "Enforceable snapshot-only isolation".

### Official evidence register

- C1 [Claude Code MCP](https://code.claude.com/docs/en/mcp): remote HTTP MCP and OAuth; tools scoped by configuration. [Claude Code sandbox](https://code.claude.com/docs/en/sandboxing): shell sandbox is not a blanket boundary for every tool.
- C2 [Claude Code session scheduling](https://code.claude.com/docs/en/scheduled-tasks): documented comparison of cloud tasks, Desktop scheduling and session loops; 1-minute CLI/Desktop minimum when configured through Claude, 1-hour cloud minimum; recurring session tasks expire (current docs 30 days, older versions before v2.1.330 use 7 days).
- C3 [Claude Code cloud scheduled tasks](https://code.claude.com/docs/en/routines): schedule, authenticated API trigger, GitHub events; per-task connectors; default inclusion must be narrowed; cloud environment/network settings, approval stops and shell access.
- C4 [Claude remote custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp): remote MCP via Anthropic infrastructure; [Cowork schedules](https://support.claude.com/en/articles/13854387-schedule-recurring-tasks-in-claude-cowork): connected tools, separate task sessions, cloud runs, approvals can pause; local folder option requires computer.
- O1 [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp): Streamable HTTP, OAuth, CLI and IDE configuration, tool allowlist; desktop settings documented separately.
- O2 [Codex app launch](https://openai.com/index/introducing-the-codex-app/): built-in scheduled automations; [Using Codex with your ChatGPT plan](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan): local versus cloud execution; [config reference](https://learn.chatgpt.com/docs/config-file/config-reference): local automation switch.
- O3 [Codex permissions](https://learn.chatgpt.com/docs/permissions), [sandbox](https://learn.chatgpt.com/docs/sandboxing?surface=cli), [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode?translationFallback=fr-FR): filesystem/network profiles, approval modes and non-interactive CLI; read-only is not no-read.
- O4 [Codex Cloud](https://help.openai.com/en/articles/20001545-using-codex-cloud), [cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments): managed environment, tools/repositories/network; no inference that local OAuth is inherited.
- O5 [ChatGPT custom MCP](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt), [plugin OAuth](https://developers.openai.com/plugins/build/auth), [scheduled tasks](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt): cloud schedules, eligible app events, account-specific permissions, project-file limitation.

### Matrix A — connection, trigger and execution

| Host | Remote MCP OAuth (documented) | Native schedule/automation | MCP in unattended run | Trigger | Minimum cadence | Foreground/background/offline |
|---|---|---|---|---|---|---|
| Claude Code CLI (C1,C2) | PASS | PASS | PASS: inherits session MCP; exact tool access not-run | PASS: /loop/cron | PASS: 1 min | PASS: open session required; FAIL: always-on after exit |
| Claude Code Desktop local scheduled tasks (C1,C2) | PASS: configured MCP | PASS | PASS: config/connector support | PASS: local schedule | PASS: 1 min via Claude, 1h forms | PASS: local machine; no offline-machine guarantee |
| Claude Code cloud tasks (C3) | PASS: remote connector path, exact auth handshake UNKNOWN | PASS | PASS: selected connectors | PASS: schedule, authenticated HTTP trigger, GitHub | PASS: 1h schedule; on-demand trigger not polling | PASS: cloud new session; laptop not required |
| Claude desktop/web chat (C4) | PASS: remote connectors; exact MCTL handshake UNKNOWN | UNKNOWN: ordinary chat distinct from Cowork | UNKNOWN | UNKNOWN: MCP wake-up unproven | UNKNOWN | UNKNOWN: ordinary chat unattended execution |
| Claude Cowork cloud (C4) | PASS: remote custom connectors | PASS | PASS: connected tools | PASS: schedule | PASS: hourly option; lower minimum UNKNOWN | PASS: cloud; local folder requires awake machine/app |
| Codex CLI/IDE (O1,O3) | PASS | UNKNOWN: native durable scheduler in these surfaces; noninteractive execution documented but not a scheduler | UNKNOWN for scheduled run; interactive tools PASS | UNKNOWN: native remote wake-up | UNKNOWN | PASS: local device execution; no offline guarantee |
| Codex desktop native automations (O1,O2,O3) | PASS | PASS | UNKNOWN: specific OAuth MCP invocation in scheduled run not established by reviewed sources | PASS: automatic schedule | UNKNOWN | PASS: local automation feature; exact sleep/closed-app behavior UNKNOWN |
| Codex cloud (O4) | UNKNOWN: same local OAuth configuration not proven | UNKNOWN: native inbox polling in cloud | UNKNOWN: selected remote OAuth tool in scheduled run | UNKNOWN: MCTL inbox trigger | UNKNOWN | PASS: managed cloud execution |
| ChatGPT cloud Projects / Work tasks (O5) | PASS: custom remote MCP OAuth subject to eligibility | PASS: scheduled tasks; Work eligible app events | UNKNOWN: this custom MCP and unattended claim/reply | PASS: schedule; supported app events; arbitrary MCTL event UNKNOWN | PASS: hourly on eligible paid plans; lower minimum UNKNOWN | PASS: cloud; FAIL: scheduled task cannot access uploaded/stored Project files |

### Matrix B — consent, isolation and limits

| Host (same source IDs as A) | Tool consent | Enforceable snapshot-only isolation | Delivery/result latency | Limits | Overall live autonomous status |
|---|---|---|---|---|---|
| Claude Code CLI | PASS: session permission rules | UNKNOWN: session MCP and file access must be constrained beyond prompt/shell sandbox | UNKNOWN | PASS: documented cadence and expiry (C2); quota UNKNOWN | UNKNOWN / blocked |
| Claude Code Desktop local | PASS: configurable per task | UNKNOWN: local files, config and connectors | UNKNOWN | PASS: cadence options; quota UNKNOWN | UNKNOWN / blocked |
| Claude Code cloud | PASS: auto mode/approval interruptions | UNKNOWN: shell, repo, connector and thread context require hard controls | UNKNOWN: HTTP acceptance is not answer latency | PASS: 1h scheduled floor; trigger quotas/latency for this account UNKNOWN | UNKNOWN / blocked |
| Claude desktop/web chat | PASS: connector permission settings | UNKNOWN: conversation/project/other connector exposure | UNKNOWN | UNKNOWN: unattended quota | UNKNOWN / blocked |
| Claude Cowork cloud | PASS: Always ask can pause/omit tool | UNKNOWN: own session not sufficient; connected files/plugins/other tools | UNKNOWN | PASS: schedule options; specific plan quota UNKNOWN | UNKNOWN / blocked |
| Codex CLI/IDE | PASS: approval/sandbox and enabled_tools controls | UNKNOWN: read-only still reads; prove no ambient files/exec/network/memory | UNKNOWN | UNKNOWN: unattended cadence/quota | UNKNOWN / blocked |
| Codex desktop native automations | PASS: permissions configuration, actual unattended approvals UNKNOWN | UNKNOWN: isolated worktree alone not sufficient | UNKNOWN | UNKNOWN: cadence, sleep and quota for selected version | UNKNOWN / blocked |
| Codex cloud | PASS: documented cloud environment access controls; per-tool approval UNKNOWN | UNKNOWN: network, repository, environment and credential boundary | UNKNOWN | UNKNOWN: task/trigger quota | UNKNOWN / blocked |
| ChatGPT cloud Projects / Work | PASS: task may pause for approval | UNKNOWN: connector allowlist and clean task context; Project-file limitation does not prove isolation | UNKNOWN | PASS: active tasks vary by plan (Plus 5, Pro 15 per O5); eligible hourly schedule; tool-specific quota UNKNOWN | UNKNOWN / blocked |

**Verification status (independent spot-check, 2026-12-02, read-only).** Re-read against the official pages and consistent with this report: C2 and C3 (cloud triggers schedule/API/GitHub, 1-hour cloud minimum, 1-minute CLI/Desktop minimum when configured through Claude, 30-day expiry with 7 days before v2.1.330, all connectors included by default, no machine needed for cloud tasks), P1 (no routing requests through consumer plan credentials, no intermediating credentials or session tokens; hosted Claude Code requires Commercial Terms and end-user billing), O5 (Plus 5 and Pro 15 active tasks, hourly cadence on paid plans, no access to project files), Codex desktop automations existence (O2; no interval or MCP-in-unattended-run statement found). Second pass (D4b, D5b) closed C4, O1, O2, P2, P3, P4 and the Commercial Terms date; still not independently re-verified: the OAuth and allowlist detail in C1, the cut-off parts of O3 and O4, and the SIWC subpages (Self-hosted VMs, Preview limitations).

### D4b Second-pass findings (documentation only, 2026-12-02)

Second read of the sources the first pass had not checked. Quotes are short; "NOT STATED" means the page is silent or the fetched text was cut off and only summarized, which is not evidence either way. No executable run.

- Claude shell sandbox [DOC, verbatim]: "The sandbox covers shell commands only. Claude's file tools, MCP servers, and hooks" run outside it; local MCP servers are named, remote ones are NOT STATED. A sandbox is therefore not a snapshot-only isolation boundary for MCP tools.
- Claude custom connectors (C4) [DOC]: Claude connects "from Anthropic's cloud infrastructure, rather than from your local device"; the server must be publicly reachable on port 443.
- Cowork (C4) [DOC]: finest listed cadence is hourly; connected tools are usable in scheduled runs; a tool set to "Always ask" "may wait for your answer or finish without the tool", timeout NOT STATED; the page contradicts itself on whether the computer must be awake (asleep is fine, but a chosen folder needs it awake and Desktop open).
- Codex remote MCP (O1) [DOC, verbatim, full page]: Streamable HTTP, OAuth with CIMD and DCR, `enabled_tools` and `disabled_tools` allow/deny lists, `default_tools_approval_mode` (`auto`, `prompt`, `writes`, `approve`) and per-tool overrides, set in `config.toml`; UI settings for these are NOT STATED.
- Codex scheduled tasks (O2) [DOC, verbatim, full page]: managed on ChatGPT web and the desktop app "Scheduled" view; "Codex CLI doesn't provide the Scheduled management interface"; event triggers (Gmail, Slack, GitHub) exist on web and mobile only; "keep the machine powered on and the ChatGPT desktop app running" for project-scoped tasks; minimum interval NOT STATED; "Scheduled tasks run unattended and use your default sandbox settings", `approval_policy = "never"` when organization policy allows, and in read-only or workspace-write mode "tool calls fail" if they need network access; MCP is never mentioned, and "ChatGPT web doesn't read local Codex configuration files". Consequence: an OAuth remote MCP call in an unattended local Codex run is not established and may fail under the default sandbox; this keeps the Codex desktop cell UNKNOWN and is the concrete first thing a pilot must probe.
- Codex memories [DOC]: local memories are off by default; `memories.disable_on_external_context` keeps chats that used MCP tool calls out of memory generation; whether scheduled runs read or write memories is NOT STATED. Ambient memory must be pinned off in any isolation test.
- Codex permissions, sandboxing, non-interactive mode and cloud environments (O3, O4): only partly read verbatim, the rest summarized; whether read-only mode reads outside the project is NOT STATED; Codex Cloud scheduling and carry-over of local MCP/OAuth are NOT STATED. These cells stay UNKNOWN.
- Claude Code MCP page (C1): remote HTTP is verbatim; OAuth/DCR detail and tool allowlist settings were read only through a summary, so they are not claimed.

**Architecture consequence:** a promising reverse-direction candidate is Claude Code cloud scheduled tasks with one dedicated connector and a clean task. Its authenticated API trigger can start a new session without a local bridge; this is a host-specific optional trigger, not MCP semantics. Do not enroll/store trigger tokens, expose them to a model, or execute it until separate policy/security GO. Prefer native owner-configured polling first. Cloud task shell/connector access and default inclusion are concrete isolation risks. Codex desktop remains first pilot direction by owner choice, but the actual scheduled OAuth MCP behavior and machine-availability constraints remain open. For ChatGPT cloud, a separately published MCP snapshot is the supported design candidate, not arbitrary Project files/history or personal memory.

## D5 Provider-policy matrix

Official sources accessed 2026-12-02. Policy assessment is technical/product risk triage, not legal advice or approval. PASS is limited to the explicitly documented usage; UNKNOWN blocks proposed cross-principal live mode.

- P1 [Anthropic Claude Code legal/compliance](https://code.claude.com/docs/en/legal-and-compliance): native subscription sign-in is for ordinary use; third-party products cannot intermediate consumer plan credentials or route requests for their users. Hosting unmodified Claude Code has specific commercial conditions and individual authentication/billing. [Anthropic Commercial Terms](https://www.anthropic.com/legal/commercial-terms), effective 2025-06-17.
- P2 [OpenAI individual Terms of Use](https://openai.com/policies/row-terms-of-use/), effective 2026-01-01; [Europe terms](https://openai.com/policies/eu-terms-of-use/) apply where applicable. Account sharing, resale/distribution and unauthorized automated extraction restrictions are material; native automation documentation is not a general exemption.
- P3 [OpenAI Services Agreement](https://openai.com/policies/services-agreement/): business/API usage subject to agreement; End User accounts, no resale or lease of Account access (s3.1), no API-key transfer (s3.3(g)), limits and policy. [MCP API](https://developers.openai.com/api/docs/guides/tools-connectors-mcp) documents remote MCP with OAuth where required.
- P4 [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source): documents eligible plan-usage integrations and distinct auth paths; no explicit cross-principal Agent Connect permission established by this page. Existing #891 verdict remains unresolved.
- P5 native schedules/connector docs C2–C4, O2/O5: show supported user-owned automation, not rights to commercialize another user's entitlement.

| Mode | Automated use | Answering for separate principal under their own grant | Commercial cross-principal use | Evidence / boundary |
|---|---|---|---|---|
| Anthropic native consumer subscription, local Claude Code | UNKNOWN: the cited page has no explicit statement on automated or scripted use of a consumer subscription (it says limits assume ordinary, individual usage); a documented native loop feature is not a policy permission; FAIL: third-party credential routing | UNKNOWN: owner-operated native workflow publishing results for another principal | UNKNOWN: no explicit permission for proposed paid scenario; FAIL for reselling/intermediating usage | P1,P5 |
| Anthropic native cloud Code/Cowork task | UNKNOWN as a policy permission (feature documented in C3/C4: owner-created schedules, API trigger for Code, but no explicit statement permitting automated use of the plan) | UNKNOWN: invocation by another principal via MCTL | UNKNOWN: paid collaboration and cross-principal trigger not expressly permitted | P1,P5; do not collect session tokens |
| Anthropic API/commercial | PASS: commercial API integration under agreement | UNKNOWN until authorized data access and exact contractual model verified | UNKNOWN for proposed business model; no consumer entitlement used | P1; commercial terms and direct billing apply |
| OpenAI native Codex subscription (local) | PASS: documented native workflows; FAIL for unauthorized extraction/account sharing | UNKNOWN: unattended work on behalf of different principal | UNKNOWN: paid cross-user use not expressly authorized | P2,P4,P5 |
| OpenAI SIWC integration | PASS: documented eligible plan-usage auth paths only | UNKNOWN: no explicit authority to fund another user's work; FAIL within existing #891/#2278 same-principal restriction | UNKNOWN; no plan pooling | P2,P4; existing internal policy remains closed |
| ChatGPT cloud Projects / Work on individual plan | PASS: supported scheduled tasks on eligible account | UNKNOWN: arbitrary external MCTL-triggered fresh answer | UNKNOWN; sharing a task copy does not share entitlement | P2,O5; Project files not available to scheduled tasks |
| OpenAI API/business | PASS: API integration under applicable agreement | UNKNOWN until exact authorized-customer/end-user and data-flow contract verified | UNKNOWN for proposed commercial arrangement; distinct from BYOS | P3 |

### D5b Second-pass findings (documentation only, 2026-12-02)

- OpenAI consumer Terms (P2), effective 2026-01-01 [DOC, verbatim]: "You may not share your account credentials or make your account available to anyone else"; no "automatically or programmatically extract data or Output"; no circumventing rate limits.
- OpenAI Services Agreement (P3), effective 2026-01-01 [DOC, first 40k of 50k characters verbatim]: s3.1 "Customer may not resell or lease access to its Account or any End User Account" and no sharing of login credentials between users; s3.3(g) no buying, selling or transferring API keys with a third party. The consumer terms and the Services Agreement are separate regimes.
- Sign in with ChatGPT (P4) [DOC, overview page verbatim]: documented for "open-source and locally hosted apps"; "If you're interested in offering it in a paid or remotely hosted app, complete the interest form." The overview has no explicit rule on one person's plan funding another's work; subpages were not read. For a paid or hosted product this is an open request to OpenAI, not a permission.
- Anthropic Commercial Terms [DOC, verbatim], effective 2025-06-17: no reselling the Services "except as expressly approved by Anthropic"; Customer may use the Services "to power products and services Customer makes available to its own customers and end users"; the terms are "not for consumer use".
- Anthropic Claude Code legal page (P1) [DOC, verified in the first pass]: the page has no statement on scripted use of a consumer plan beyond "ordinary, individual usage", which is why those cells are UNKNOWN.

Net effect: no new permission was found anywhere. The API or commercial path (each user bills their own credentials, or the product holds a commercial agreement) is documented as the supported route for a product; consumer-subscription paths remain UNKNOWN or FAIL for the Agent Connect scenario.

Read of the "Automated use" column: a PASS in an OpenAI row marks a documented product feature (O2, O5), not a provider permission for this scenario, and those OpenAI pages were not independently re-verified (see D4 verification status).

**Binding internal blocker:** #891 remains open/proposed and explicitly excludes one subscription funding another user's work. #2278 remains open and requires rejecting jobs whose authenticated principal OR tenant differs from enrolled grant owner; #891 closure alone is insufficient. Do not weaken those rules, treat native scheduling as a loophole or infer permission from a standing grant. A separately approved API-backed product path can be studied if needed. Selling governed collaboration rather than inference entitlements is the product hypothesis, not a contractual conclusion.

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
  as proposed in #375 (not a shipped cross-principal proof). Revoke between claim and release fences the result.
- An answer already delivered cannot be recalled.
- Loop and hop limit: max hops 1, no delegation chain.
- Isolation requirement: the recipient Q&A context is technically limited to the
  pinned snapshot and minimal MCTL tools. A host that cannot enforce this has
  live mode blocked (D4 Matrix B, column "Enforceable snapshot-only isolation").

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
- An offline recipient gives explicit `offline` status. A new request after reconnect can succeed if authorized; do not blindly replay ambiguous or expired work.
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

[DOC] #868 describes the three existing WorkItem/intents wrappers (D2); their deployed cross-principal semantics and the mapping above still require code audit and testing. Reuse does not close the gaps in the right column.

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
mode the host allows; Bob revokes; Alice's new request is refused. The five pilot checks from #453 [DOC], all not-run:
1. Two-source grounded answer with validated snapshot citations.
2. Withheld private fact not disclosed; insufficient evidence outside snapshot.
3. Unrelated principal denied before delivery.
4. Revoke during computation fences result and next question.
5. Offline/unavailable recipient returns explicit status, then a new request can succeed after reconnect.

Use two real independently authenticated non-admin users, two documents and one withheld fact; no extra installed MCTL software. Manual round trip first, then Codex native schedule (Claude reverse direction separately), only after policy and isolation gates. For autonomous mode require three fresh sourced answers without further recipient confirmation. Record installed versions, exact trigger, tool permissions, latency, cost, provenance and intervention counts over several working days. Negative tests: D8b plus injected secret/write/other-project requests, prohibited output, race with revocation, quota/policy denial; no leakage in logs.

Metrics and proposed thresholds for owner decision:

| Metric | Proposed threshold |
|---|---|
| Onboarding steps / time | at most 6 steps, at most 15 min |
| Request-to-result latency (async) | Proposed p95 under 1 h, stated per host; hourly-only schedules may not meet it; measure, do not claim SLA |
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
| Remaining host/version and pinned implementation evidence | .github with domain owners | D1/D4/D4b/D5/D5b documentary baseline; no live access yet; remaining reads: C1 OAuth/allowlist detail, O3/O4 cut-off parts, SIWC subpages; ask OpenAI via the SIWC interest form and obtain explicit provider-policy clarification for automated use; first pilot probe: OAuth remote MCP call in an unattended Codex desktop run under the default sandbox | research GO for further audit; separate pilot GO for actual hosts | #290, #453 |
| Offline fixtures and mutation tests | .github | D6 | fixture GO | none |
| Live two-client pilot | .github plus runtimes | all above | pilot GO | none |
| Fallback bridge research | .github | only if a concrete native gap | fallback GO | none |

## D12 Proposed verdict

**NATIVE_MCP_ASYNC_ONLY** (provisional planning recommendation, owner decides; not a demonstrated integration).

Rationale [DOC/REF]: native remote MCP is documented on both target clients, and #868 describes the reusable durable manual handoff primitives. This is stronger than the original all-UNKNOWN skeleton, but actual MCTL OAuth, cross-principal grant checks and manual round trip remain not-run. Fresh native automation has documented candidates (especially Claude cloud tasks), so a Local Bridge is not justified by current evidence. Published retrieval and manual inbox are the conservative first design target. Autonomous mode remains blocked by D4 isolation/host gaps and D5 policy, particularly #891/#2278. No alternate runtime, account linkage or implementation is approved.

Next owner decision: whether to authorize a narrowly scoped design/fixture package for published context and durable manual handoff; obtain explicit policy clarification and prove technical isolation before any live autonomous pilot. Before pilot: pin actual versions/entitlements, verify OAuth and exact tool permissions, establish negative authorization tests and independently review evidence. A successful document review is not an end-to-end PASS. No roadmap activation, child issue or fallback bridge work is authorized by this report.
