# Portfolio priority refresh — 2026-11-30

Owner agreed to the sequencing refresh in the 30 November conversation. This document records priority intent, not observed status, a new execution queue, or permission to start work. GitHub and RoadmapPublication remain authoritative for progress and readiness; the epic manifests remain authoritative for dependencies. All existing owner approvals, HOLDs, release gates and pilot restrictions remain in force.

## Wave 0: fixed operational P0 closeout

Keep the original nine-item cohort unchanged: mctl-api#1195, mctl-gitops#2993, .github#398, .github#428, .github#429, mctl-telegram#1446, mctl-telegram#1476, mctl-telegram#1566 and mctl-gitops#3004. #1566 supersedes #1445; #1582/#1584 are continuation/evidence for the same tracing objective, not new P0 slots. F0/F1 also contribute to #427; never sum the two cohorts as unique completed work.

- #1566: finish Phase B remediation, exact-head independent review, complete acceptance ledger and CI before merge. No enablement, deployment or pilot authorization.
- #1476: amend report evidence, reproduce the sample and local synthetic PostgreSQL and fail-closed/budget checks, then review against the original criteria. No CI dispatch or infrastructure spend authorized.
- #3004: existing HOLD. Separate owner GO for investigation and later implementation/activation; reuse the actual tracing, cost and queue measurement contracts.
- #1579 and #1572 remain follow-up CI stabilization/optimization, not extra cohort members. Keep PostgreSQL no-skip gate and the agreed ordinary-run evidence requirement before expanding parallelism.

## Parallel strategic P0

Engineering: #437 (long-running autonomous execution), with #281 (independent review) as an existing separate owner of the receipt contract and remediation. Prioritize #986, #957, registry consistency #1150, dependency gate #1151, scope completion #1153 and the bounded #1132 event-wake slice according to actual prerequisites and existing authorizations. Preserve #1132 HOLD and all worker/release gates. No duplicate implementation ownership for #986/#905/#907/#906 or Agent Platform items. The manifest is proposed pending review, not active.

Business: #427 (first revenue). F0/F1 are research deliverables, not evidence of qualified demand or payment eligibility. Prepare F2 only within its approved planning scope; five qualified conversations, lawful seller/payment rail and separate live/publication GO remain prerequisites. F3/F3a are optional expansion and must not block the first manual sale. Target EUR 100 gross and five distinct paying customers, not a claim of revenue.

## P1 sequencing intent

Priority bands within P1, not hard execution dependencies or blanket GO:

1. Reliable platform: Personal Assistant R1–R6 (mctl-telegram#1319), Agent Security & Continuous Assurance (.github#417), Multi-Provider AI Gateway (.github#414).
2. Product growth: MCP Apps interoperability (.github#376), Workspace Builder (#416), MCP App Builder (#430), External Connector Governance (#426).
3. Intelligence and orchestration: Unified Knowledge Graph (mctl-api#1190), AI-Native PDLC (.github#424), Agent Governance (#181), Automation Control Plane (#322).
4. Organic Discovery & Growth (#349) may advance in parallel within existing approved scope.

Preserve existing issues, manifests and gates. Do not demote or activate an already prioritized work item merely because this portfolio sequence exists; any differing canonical priority needs explicit review.

## Separate MCP protocol track

Track .github#405 Tasks, #406 Skills, #407 Events, #408 Elicitation, #409 Stateless MCP, #410 Server Cards, #411 OpenTelemetry and #412 Identity & Policy separately from the nine-item operational cohort. Preserve their existing issue priorities (some are proposed P0/P1) rather than treating all as P2. Remaining P2 inventory and exact priority reconciliation need further review; no implicit reprioritization.

## Execution boundaries

This change introduces two proposed EpicDefinitions and links the existing commercial research SpikeDefinitions. It does not approve a proposal, start a wave, modify runtime or issue states, change merge policy, or authorize deployment, pilot activation, merchant onboarding, customer messages or live payment. Unbound work items are planning placeholders; bind them to existing exact issues after deduplication, or create new issues only through the governed path. Validate schema and corpus uniqueness, review dependency DAG and confirm the priority bands before merging. Publication and any GitHub reconciliation follow normal reviewed workflows.
