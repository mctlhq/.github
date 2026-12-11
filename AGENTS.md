# Commit attribution

- Every commit ends with an `Agent:` trailer naming the tool that wrote it: `claude`, `codex`, `agy`, or `none` for a person working without an assistant. Merge commits and commits by a bot account are exempt. It sits in the last paragraph of the message, next to `Claude-Session` where that applies, and never replaces it. Do not use `Co-Authored-By`.
- A commit without the trailer counts as `unknown`, never as human. Older commits stay `unknown`; history is not rewritten.
- The trailer is self-declared. It records what the tool stated, so it is not a security or approval signal, and neither is the `agent:<name>` PR label derived from it by `.github/workflows/agent-trailer.yml` (mctlhq/.github#316).

# PR reviewers

- Two automated reviewers: Claude (`claude-review.yml`, called via `pr-review.yml` here) and Codex (`codex-review.yml`, called via `codex-pr-review.yml` here and a `codex-review.yml` caller on `pull_request_target` in each repository). The check `codex-review / review` is required in every repository that calls Codex, except mctl-gitops, whose merge queue cannot run it.
- agy was retired on 2026-12-10 and its reusable reviewer, caller, canary, formal-review publisher, dispatch and independent-review gate controller were removed on 2026-12-11. The formal reviews did run: `agy-formal-dispatch.yml` recorded 964 runs, the last on 2026-11-30. The gate controller ran 37 times, with 1 success; since `AGY_REVIEW_GATE_ENABLED` was unset its scheduled runs were skipped. Evidence checked on 2026-12-11 before the removal:
  - Callers on default branches. No non-archived mctlhq repository has an agy workflow file on its default branch (contents API). The org-wide code searches for `agy-review.yml`, `agy-formal-review.yml` and `agy-formal-dispatch` find workflow references only in this repository's own files, which are removed here. The remaining workflow-registry entries `mctl-claude-remote` `agy-probe.yml` and `mctl-gitops` `agy-formal-token-check.yml` point at files that are already deleted (404 on main).
  - Callers on other branches and open PRs. Every former agy caller was disabled with `gh workflow disable` on 2026-12-10 and then replaced on main by a Codex caller. A stale caller on an old branch or open PR can still run on `pull_request`. After this removal it can no longer resolve the deleted reusable workflow, so it fails. No branch rule requires its check (see below), so that failure blocks nothing. The only open PR that edits an agy caller, mctl-agents#1205, is superseded by mctl-agents#1209.
  - Required checks. In the 22 repositories whose rules could be read, none requires a context containing `agy`, `formal` or `independent`. The other 3 (mctl-support, projects-mcp, mctl-rules) are private repositories of a free-plan organization. GitHub answers 403 "Upgrade to GitHub Pro or make this repository public to enable this feature" for both their rulesets and their classic protection. That is GitHub stating the feature is unavailable on those repositories, so no rule there can require a check. None of their workflows calls agy.
  - Every former agy caller now calls Codex.
- Codex sees only the diff plus the base branch's AGENTS.md/CLAUDE.md, not other repositories. It cannot verify cross-repository claims itself, so record the evidence for such changes here or in the diff.

# Active plans

- [Agent Commerce](docs/plans/agent-commerce.md): capability commerce foundation,
  live audit and acceptance rationale (root mctlhq/.github#173). The dependency
  graph is owned by `roadmap/epics/agent-commerce.yaml`, not by the plan.

# Spike issue creation rules

- Every spike issue MUST be created from the current `.github/ISSUE_TEMPLATE/spike.yml` on `main`. Before creating a spike through an API, connector, CLI, or agent, fetch the template first; do not rely on remembered or cached fields.
- Preserve the template title prefix and every required body field, including `Source`, `Question`, `Outcomes`, `Lifecycle`, `Related`, and `Why mctl`. Apply all labels declared by the template. Extra detail may follow the template block, but must not replace or remove required fields.
- Keep `Source:` as the canonical deduplication key. Check for an existing spike with the same source before creating a new one.
- Before handing a spike to `agents:intake` or starting DevLoop, re-read the created issue and verify its title, body, and labels against the current template. If it does not conform, fix the issue first and do not start the workflow.
- If the template changes, the latest version on `main` wins over these examples or any remembered convention.

# Spikes

- [Agent Governance and Decision Assurance](docs/spikes/agent-governance-decision-assurance.md):
  current-state audit report for mctlhq/.github#182 (carrier #199).
- [Security finding lifecycle](docs/spikes/security-finding-lifecycle.md):
  spike report and reference model for mctlhq/.github#209.
- [CVE advisory to affected-service PR](docs/spikes/cve-advisory-impact.md):
  spike report and reference model for mctlhq/.github#222.
- [MCP gateway G0](docs/spikes/mcp-gateway-g0.md): identity, per-tool policy and
  tenant isolation decision spike for mctlhq/.github#195, with a Go reference
  model in `docs/spikes/mcp-gateway-g0/`.
- [Agent UI: AG-UI 1.0](docs/spikes/agent-ui-ag-ui.md): Phase A evaluation of AG-UI
  as the northbound agent-to-user protocol, spike report for mctlhq/.github#258.
- [Edge config: Workers KV Instant vs Valkey](docs/spikes/edge-config-kv-instant.md):
  spike report for mctlhq/.github#272, proposed verdict KEEP_VALKEY.
- [Journey-level correlation: `mctl.intent.id`](docs/spikes/journey-intent-correlation.md):
  spike report for mctlhq/.github#306, proposed verdict REUSE_WORK_ITEM_ID.
- [Automation control plane](docs/spikes/automation-control-plane.md): decided
  EXTEND_MCTL_API for mctlhq/.github#318 (research PR #319); implementation
  planning epic #322 remains proposed, with a Go reference model and real
  Temporal dev-server proof in `docs/spikes/automation-control-plane/`.
- [Finance Assistant](docs/spikes/finance-assistant.md): read-only personal
  finance for the Assistant Catalog, spike report for mctlhq/.github#325,
  proposed verdict RESEARCH_ONLY_DEFER, with a stdlib Python reference model in
  `docs/spikes/finance-assistant/`.
- [Web platform unification](docs/spikes/web-platform-unification.md): decided
  STANDARDIZE_CONTRACTS_KEEP_RUNTIMES for mctlhq/.github#328; architecture-only
  owner verdict, with proposed adoption epic #330 and independently gated followups.
  Live HTTP/browser observations still have explicit unknown/not-run boundaries.
- [Agent-client compatibility](docs/spikes/agent-client-compatibility.md): draft
  slice S1a for mctlhq/.github#290 (#340); probe, offline tests and a doc-sourced
  matrix, verdict pending live run (#290).
- [Enterprise identity](docs/spikes/enterprise-identity.md): proposal revision 2
  for mctlhq/.github#374, separate federation and SCIM lifecycle gates; proposed
  only, DEFER stands.
- [Commercial F0: first paid offer](docs/spikes/commercial-f0-first-offer.md): research-only
  spike report for mctlhq/.github#428, proposed only, with a stdlib scoring model in
  `docs/spikes/commercial-f0-first-offer/`; every conversation record is `not-run`.
- [Commercial F1: seller payments](docs/spikes/commercial-f1-seller-payments.md):
  seller eligibility, hosted checkout and payout research for mctlhq/.github#429,
  proposed verdict DEFER_NO_ELIGIBLE_RAIL, with a stdlib reference model in
  `docs/spikes/commercial-f1-seller-payments/`.
- [Agent Connect: native-MCP collaboration](docs/spikes/agent-connect-native-mcp.md):
  feasibility report for mctlhq/.github#453, proposed only; decision pending owner.
