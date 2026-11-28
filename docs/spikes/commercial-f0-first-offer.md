# Spike F0: select the first paid MCTL offer and validate demand (research only)

Spike report for mctlhq/.github#428 (refs only, not closing), under parent #427. Proposed verdict:
**proposed only, no GO/PIVOT/STOP decided (D8)**. This report records no decision; the manifest
`roadmap/spikes/commercial-f0-first-offer.yaml` stays `lifecycle: proposed`. Approval happens only on the DevLoop decide page.

## D0 Non-claims, evidence tags, ladder

Research only: a report, a stdlib scoring model with fixture and tests, and a manifest. It publishes no price,
contacts no prospect, charges no money, collects no personal data, builds no SKU and changes nothing in
production, gitops or the #616 x402 testnet pilot (which stays testnet commerce proof). It claims no competitive
uniqueness and no customer demand. Prices below are hypotheses.

Evidence tags: `[CODE]` source at a pinned revision; `[CONFIG]` GitOps configuration, not the effective runtime;
`[LIVE]` authenticated MCTL read; `[DOC]` issue, plan or prior report; `[PRIMARY]` external primary source with
an access date; `[MODEL]` result of the scoring model or a judgment recorded in its fixture.
`unknown (not observed)` is never read as "absent", "off", "passed" or "zero".

| Level | Meaning | Status |
| --- | --- | --- |
| L0 | pinned source, configuration and document inspection | done (D1-D3) |
| L1 | offline scoring model over L0 inputs | done (D4, D5) |
| L2 | owner-run conversations (D6) | `not-run` |
| L3 | live competitor reverification, bounded comparison run | `not-run`, deferred until owner GO (D8) |
| L4 | paid pilot, charging | `not-run`, out of scope |

## D1 Evidence pins

| Repository | Pin (40-hex `main` head, 2026-11-28) | Used for |
| --- | --- | --- |
| mctlhq/.github | `233dc60548ae628b3a9a6804d15fd85dd90adf48` | spike conventions, schemas, plans, #349 epic `[CODE]` |
| mctlhq/mctl-telegram | `13fd2333a041c3a0a2634db29879bfa116250bf6` | head only; deployed values read via gitops `[CONFIG]` |
| mctlhq/mctl-academy | `bcf8302c90f98476e90df1cf4a520554825f39ca` | head only; source not read |
| mctlhq/mctl-api | `8e3b9b723b6be7cfb2e72748759d0ad489c8416a` | head only; source not read |
| mctlhq/mctl-gitops | `3eacf2ae4e969b208940c0c969285ff21c5c8465` | `services/labs/mctl-academy`, `services/labs/mctl-telegram` values `[CONFIG]` |

Gitops reads: mctl-academy image tag `0.1.101`, hosts `academy.mctl.ai` and `labs-mctl-academy.mctl.ai`, a database
secret, no payment or billing env keys. mctl-telegram tag `b773df01`, `MCP_APPS_ENABLED`, `AGENT_ENABLED` and
`ASSISTANT_REGISTRY_ENABLED` set to "true", an OAuth implicit-host allowlist (claude.ai, chatgpt.com, cursor.com,
town.com hosts), no billing or pricing keys. These are `[CONFIG]`; the tags at the pins above were not compared, and live
service health is `unknown (not observed)` (no MCTL live tool was called). The #349 baseline
(`roadmap/epics/organic-discovery-growth.yaml`, `lifecycle: proposed`, items unbound) and the mctl-telegram#1379
meetup interviews are inputs by reference only; their figures are `unknown (not observed)`.

## D2 Candidate inventory and readiness

All nine candidates share the blocker "merchant of record not set up" (who invoices, which jurisdiction is stated
nowhere `[DOC]`). Manual consultancy through a merchant of record is excluded unless the owner approves it.

| Candidate | Owner repo | State | Gates (unresolved) |
| --- | --- | --- | --- |
| Academy | mctl-academy | deployed, no payment keys `[CONFIG]`; license and content-sale rights unknown (not observed) | merchant of record, content-sale rights |
| Managed MCP/hosting | mctl-gitops | platform tenancy exists; no paid plan observed `[DOC]` | merchant of record, #429 eligibility |
| Telegram MCP (paid tier) | mctl-telegram | deployed, MCP Apps on, no billing keys `[CONFIG]` | merchant of record, #429 |
| Fixed-scope MCP diagnostic/audit | .github | no artifact; manual `[MODEL]` | merchant of record, manual-consultancy owner approval |
| Manual paid MCP compatibility report | .github | reuses OAuth host matrix and MCP Apps config `[CONFIG]` | merchant of record, manual-consultancy owner approval |
| Automated diagnostic pack | .github | not built; basic checks commoditized `[DOC]` | merchant of record |
| MCP Assurance report or monitoring | .github | not built; reuses host matrix `[CONFIG]` | merchant of record, #1197 marketplace gates |
| One-time MCP App export | mctl-telegram | not built `[DOC]` | merchant of record |
| Managed MCP App overlay (#430) | mctl-telegram | not built `[DOC]` | merchant of record, #429 |

The `commerce-proof` tenant exists in gitops (`tenants/`), consistent with the #616 testnet proof; its values were not read.
#616 stays testnet: no real money, merchant onboarding or payouts.

## D3 Competitors

Access date for this table: 2026-11-28. No primary source was fetched in this run, so every offering, fee and license
is `unknown (not observed)`. The issue names them; nothing below is stated from memory.

| Alternative | Offering | Published fee | License | Source |
| --- | --- | --- | --- | --- |
| MCPJam | unknown (not observed) | unknown (not observed) | unknown (not observed) | none `[PRIMARY]` not read |
| CheckMCP | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| MCPTest.io | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| MCPComp | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| MCPServerStatus | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| Supercompatible | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| AgentStatus | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| Agent Check | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| x402 Doctor | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| ext-apps add-app-to-server skill (official) | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |
| MCPG | unknown (not observed) | unknown (not observed) | unknown (not observed) | none |

Basic connectivity, `initialize` and `tools/list` checks are treated as commoditized (per the issue `[DOC]`) and are a
free-tier candidate, not a paid differentiator. Live reverification is deferred to D8.

## D4 Ranked matrix (from `score.py`)

Command: `python3 -I docs/spikes/commercial-f0-first-offer/score.py docs/spikes/commercial-f0-first-offer/fixtures/scoring.json`.
Scores are 0-5 `[MODEL]` judgments in the fixture over the L0 evidence above; per-cell tags are in the fixture.
Unknown cells count 0 in the lower bound and 5 in the upper bound. Candidates are ordered by lower bound.
Starting weights (hypothesis, unchanged): readiness 25, value 25, time to first revenue 20, margin 15, distribution 10, legal 5.
No weight was revised, so there is no old/new weight record.

| Rank | Candidate | Lower | Upper | Unknown inputs | Launch status |
| --- | --- | --- | --- | --- | --- |
| 1 | Manual paid MCP compatibility report | 33.0 | 78.0 | value, margin, legal | BLOCKED (merchant of record, manual-consultancy approval) |
| 2 | MCP Assurance report or monitoring | 31.0 | 76.0 | value, margin, legal | BLOCKED (merchant of record, #1197) |
| 3 | Fixed-scope MCP diagnostic/audit | 28.0 | 73.0 | value, margin, legal | BLOCKED (merchant of record, manual-consultancy approval) |
| 4 | Academy | 27.0 | 72.0 | value, margin, legal | BLOCKED (merchant of record, content-sale rights) |
| 5 | Telegram MCP (paid tier) | 27.0 | 72.0 | value, margin, legal | BLOCKED (merchant of record, #429) |
| 6 | Automated diagnostic pack | 22.0 | 42.0 | margin, legal | BLOCKED (merchant of record) |
| 7 | Managed MCP/hosting | 16.0 | 61.0 | value, margin, legal | BLOCKED (merchant of record, #429) |
| 8 | One-time MCP App export | 11.0 | 56.0 | value, margin, legal | BLOCKED (merchant of record) |
| 9 | Managed MCP App overlay (#430) | 11.0 | 56.0 | value, margin, legal | BLOCKED (merchant of record, #429) |

**The ranking is incomplete.** Customer value, margin and legal are unknown for almost every candidate, so ranges overlap
heavily and the order could change once those are observed. Ranks 1-2 are only 2 points apart on the lower bound.

Sensitivity: each weight shifted by +/-5 points (others renormalized), 12 cases. The top candidate by lower bound stays
"Manual paid MCP compatibility report" in all 12 (`top_stable: True`). This stability covers weights only, not the unknown inputs.

Hard blockers: every candidate has an unresolved mandatory gate, so every candidate is blocked for launch regardless of score.

## D5 Unit economics

No actual fulfillment, infra, LLM or support cost has been observed for any candidate, so no source-dated cost exists.
Every margin is `not computable` (never zero). Hypothesis prices exist only for the candidates the issue priced
($9-29 export, $9-29/month overlay, $19 assurance); they are inputs, not demand.

| Candidate | Hypothesis price | Cost per fulfillment | Contribution margin |
| --- | --- | --- | --- |
| Manual compatibility report | $19 one-time | unknown (not observed) | not computable |
| Assurance report | $19 (monitoring upsell $19/month not built) | unknown (not observed) | not computable |
| App export | $19 one-time (range $9-29) | unknown (not observed) | not computable |
| App overlay | $9/month (range $9-29) | unknown (not observed) | not computable |
| Others | none | unknown (not observed) | not computable |

Hard cost ceiling proposed for the SKU in D7: total incremental infra, LLM and support cost at or below 50% of price per sale
(a hypothesis for the owner to adjust). No demand figure is inferred anywhere.

## D6 Conversation protocol (owner-run, all records `not-run`)

The owner runs every conversation. Nothing is sent automatically, and this spike authorizes no contact or data collection.
Participation is voluntary and the owner needs a separate authorization before any outreach.

- Screening rubric: the person runs or maintains at least one MCP server used from at least one AI client; has hit a
  compatibility, OAuth or rendering problem in the last 90 days; is not a MCTL contractor or relative. Need 5 qualified.
- Consent statement: "This is a voluntary research conversation. I will record only anonymized notes, no name, email or handle.
  Nothing is being sold today and you can stop at any time."
- Script: (1) what MCP server and clients do you work with; (2) what did you do the last time it broke in a client;
  (3) what do you use today for checking; (4) what did that cost in time or money; (5) what would a one-time fixed-scope report
  at the hypothesis price need to contain for you to pay for it; (6) would you pay that price for it; (7) would you request a
  paid pilot now; (8) objections.
- Record template (anonymized, no personal fields):

| Field | Value |
| --- | --- |
| record id | R1..R5 |
| segment | not-run |
| current workaround | not-run |
| stated interest (yes/no/unclear) | not-run |
| willingness to pay at the hypothesis price (yes/no/unclear) | not-run |
| observable commercial intent (concrete request for a paid pilot) | not-run |
| objections | not-run |

- App Builder demand probe (separate, one-time MCP App export and managed overlay): same template, record id `A1..A5`, all `not-run`
  until owner-led interviews are separately authorized.

## D7 Proposed SKU and decision criteria

**Proposed SKU (one): "MCP compatibility report", manual or semi-automated, for one MCP server**, the top candidate by lower
bound in D4 `[MODEL]`. Because the ranking is incomplete and the Assurance report is within 2 points, this is a hypothesis for
the owner, not an established winner.

- Price hypothesis: $19 one-time per server (range $19-29). Monitoring upsell ($19/month) is evaluated later and not built.
- Scope: host-specific compatibility (Claude, ChatGPT, Cursor) from the existing OAuth host matrix, OAuth flow check, MCP Apps
  rendering check, security evidence summary and a CI release-gate recommendation. Excludes fixes, monitoring and consultancy.
- Refund policy: full refund if the report is not delivered within the stated turnaround or the server cannot be reached.
- Cost ceiling: at or below 50% of price per sale; monthly fixed cost zero for the pilot.
- Compared against direct alternatives on total cost and time saved: unknown (not observed) until D3 is verified (D8).
- Launch status: BLOCKED until a merchant of record is set up and the owner approves manual consultancy.

GO / PIVOT / STOP criteria:
- GO: at least 2 of 5 conversations state willingness to pay at the hypothesis price AND at least 1 makes a concrete request for
  a paid pilot; fulfillment cost at or below the ceiling; no unresolved hard blocker.
- PIVOT: demand present but for another candidate or price (for example the App Builder probe), or a blocker removes this SKU.
- STOP: fewer than 2 of 5 state willingness to pay, or no paid-pilot request.
Five interviews are a preliminary qualitative validation, not statistically significant evidence.

Owner gates, each separate: pricing publication, outreach, charging, building.

## D8 Proposed verdict and follow-ups

Proposed (not decided): the evidence is L0/L1 only and demand is unknown, so the honest recommendation is to hold at
"proposed" until the conversations run. Follow-ups after an owner decision: live competitor reverification (D3), a bounded
comparison run, owner-led conversations (D6), and a separate pricing and outreach decision. No follow-up is started here.
