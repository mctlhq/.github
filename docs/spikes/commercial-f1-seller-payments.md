# Spike F1: seller eligibility, hosted checkout and payout for first MCTL revenue

Report for mctlhq/.github#429 (child of #427). Status: proposed, research only.
Pinned `.github` main head at work start: `233dc60548ae628b3a9a6804d15fd85dd90adf48`.
Parent #427 and the #428 spike were not read in this run: the #428 SKU is **not observed**, so
the cost example uses an illustrative SKU.

## D0 Non-claims, evidence tags, privacy

- Tags: `[PRIMARY]` official URL + access date; `[MODEL]` synthetic reference model;
  `unknown (not observed)` is never read as absent.
- Ladder: L0 docs read (partial, see D2); L1 synthetic model; L2 sandbox, L3 live test payment,
  L4 production are **not-run** and not authorized by #429.
- This report authorizes no signup, KYC, transaction, publication or implementation.
- Privacy: no identity, address, tax ID, bank or KYC data in the repo. Seller facts appear only as
  placeholders such as `<OWNER_PRIVATE:seller_jurisdiction>`. The country is not named.
- No existing spike with the same `Source:` was searched for in this run (no GitHub access).

## D1 Eligibility frame

Eligibility is a function of (legal entity type, registration jurisdiction, bank account
jurisdiction and currency, product category), never personal residence. Each item takes exactly
one state: `confirmed`, `conditional` (eligible only if a stated condition holds),
`ineligible` or `unknown`.

| Mandatory item | Owner-private value | State |
| --- | --- | --- |
| Entity type accepted | `<OWNER_PRIVATE:entity_type>` | `unknown` |
| Registration jurisdiction supported | `<OWNER_PRIVATE:seller_jurisdiction>` | `unknown` |
| Payout bank jurisdiction and currency supported | `<OWNER_PRIVATE:payout_account>` | `unknown` |
| Product category (SaaS / AI service) accepted | `<OWNER_PRIVATE:product_category>` | `unknown` |

**Rule: any mandatory item that is not `confirmed` blocks launch for that option; a blocked option
cannot be proposed as the adopted rail.** The filled checklist stays owner-private.

## D2 Comparison matrix

Access date for all cells: 2026-11-28. Fetches were summarized by a tool; no signup.

| Row | Creem | Paddle | Invoice / bank acquiring |
| --- | --- | --- | --- |
| Supported seller countries | unknown (not observed) | unknown (not observed; pricing page does not state it) | unknown (not observed) |
| Entity / identity | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Bank / payout eligibility | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Digital service acceptance | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Tax / VAT / MoR boundary | [PRIMARY] docs.creem.io states tax collection and remittance for "190+ countries", incl. EU (Estonia OSS); MoR boundary beyond this unknown | unknown (not observed) | Seller owns VAT/OSS, invoicing law, refund duties (boundary; legal check is an accountant step) |
| Percentage fee | [PRIMARY] 3.9% https://docs.creem.io | [PRIMARY] 5% https://www.paddle.com/pricing (pay-as-you-go checkout) | unknown (not observed) |
| Fixed fee | [PRIMARY] 40c | [PRIMARY] 50c | unknown (not observed) |
| FX | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Payout fee / cadence | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Refunds | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Chargebacks / disputes | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Subscription cancellation | unknown (not observed) | unknown (not observed) | unknown (not observed) |
| Webhook signing | unknown (not observed); docs point to https://docs.creem.io/code/webhooks.md, not fetched | [PRIMARY] header `Paddle-Signature`, fields `ts` and `h1`, HMAC-SHA256 over `ts:raw body`, secret per notification destination, https://developer.paddle.com/webhooks/signature-verification | unknown (not observed) |
| Sandbox | unknown (not observed) | unknown (not observed) | unknown (not observed) |

Unresolved webhook fields: Paddle event id field and payload order identifier (the page names no
event id field); Creem signature header, scheme, timestamp and identifiers; all refund and
dispute event shapes for both. Failed or unattempted fetches: Creem webhook guide, payment
methods page, all provider terms, supported-country and payout pages, any invoicing source.

## D3 Minimal flow

Provider-neutral, design only. Buyer pays at the provider hosted checkout (no card data at MCTL);
the webhook (raw body, signature, event id, timestamp) is verified, deduplicated on
`(provider, event_id)`, checked for SKU/amount/currency against the order and applied to the order
state machine keyed by `(provider, provider_order_id)`:
pending -> paid -> partially_refunded -> refunded; paid -> disputed(dispute_id) -> won (back) or
lost (revoked); subscription cancel keeps the entitlement to period end; any ambiguous transition,
SKU/amount/currency mismatch or manual/webhook disagreement -> `hold` for owner review. Manual
path: owner verifies the order in the provider dashboard or bank statement and records it as
`source: manual`; a later webhook for the same key reuses the single entitlement. Reconciliation
classifies matched, missing-entitlement, orphan-entitlement, amount/sku/currency-mismatch or
owner-review and never grants or revokes by itself.

## D4 Cost example (illustrative SKU)

SKU is **illustrative** (the #428 SKU was not observed): EUR 19.00 monthly subscription. FX spread
and payout fee are `unknown`, so the real result is **not computable** for every option. The model
returns "not computable" (`None`) for all three. For arithmetic only, with a synthetic payout fee
of 0 and no FX (EU buyer, EUR payout), `oracle.json` gives net 17.55 (Paddle) and 17.86 (Creem);
this is not a cost estimate. A non-EU buyer requires an FX/tax input that is unknown, so it is
not computable. The invoice option has no observed fees: not computable.

## D5 Separation from Agent Commerce (#173)

Revenue entitlements live outside the simulated credits, `PaymentAuthorizer`, ledger and tenant
budgets. A paid order never sets a budget or authorizes a capability. Any later link is a separate,
owner-approved design. The model imports nothing from Agent Commerce (test T9).

## D6 Owner-private checklist

Fill D1 privately for each option from the provider's current published rules: entity type,
registration jurisdiction, payout account country and currency, product category, prohibited
list, tax/VAT boundary. Nothing from this checklist is committed.

## D7 Owner-only steps (before any signup)

1. Owner decision on this spike through the decide page.
2. Owner completes D1 privately and obtains an accountant view on VAT/OSS and the seller's own
   jurisdiction duties.
3. Owner alone performs signup, identity/KYB and bank connection; none passes through agents.
4. Separate approved work for sandbox, then implementation.

## D8 Model results

`python3 -I -m unittest discover docs/spikes/commercial-f1-seller-payments/tests`: 14 tests pass
(T1-T13 plus a convergence check). Every permutation and replay of the refund, partial-refund and
dispute fixtures converges to the in-order state or ends in hold. The synthetic HMAC (secret and
`ts.body` format are invented) proves model invariants only, **not** compatibility with the
Creem or Paddle webhook format. Fee numbers match `fixtures/oracle.json`.

## D9 Proposed verdict

Proposed: **DEFER_NO_ELIGIBLE_RAIL**. No option has any mandatory eligibility item `confirmed`
(all `unknown`), so all are blocked for launch. Flip conditions: the owner confirms D1 for an
option (then `ADOPT_PADDLE` or `ADOPT_CREEM`, preferring the lower confirmed all-in cost and
stronger payout/sandbox evidence once the unknown rows are observed), or neither MoR is
confirmed and the invoicing path needs no unresolved legal check (`INVOICE_FALLBACK_FIRST`).
