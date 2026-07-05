# CashPilot — Subscription Architecture

**Phase:** 17 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md) §12, [DATABASE.md](./DATABASE.md)
**Last updated:** 2026-07-06

No payment processing, per the PRD — this phase details the metering/gating
mechanics that sit underneath wherever billing eventually plugs in.

---

## 1. Usage Increment vs. `ai_requests` — Two Granularities, Not Redundancy

`usage.transaction_count`/`ocr_count`/`ai_request_count` are **per-period rollups**,
incremented in the same DB transaction as the write they're counting — this is what
a fast limit check reads. `ai_requests` (DATABASE.md) is the **detailed per-call
audit log** (provider, tokens, cost, latency) — what cost analysis and debugging
read. They look similar but serve different callers: one is a cheap counter checked
on every write, the other is a detailed trail checked rarely. Neither substitutes for
the other.

## 2. Enforcement Boundary — Explicit, No Off-by-One Ambiguity

**The check is on confirmation (the transition to `status = 'active'`), not on the
initial extraction-write.** EXPENSE_PROCESSING.md §1 writes every extracted
transaction to Postgres immediately as `pending_confirmation`, before the user has
confirmed anything — gating the cap at that earlier point would mean a user could be
blocked by transactions they never actually confirmed (or that later got rejected/
auto-expired to `voided`), which is exactly the kind of confusing "why am I blocked,
I didn't even confirm that" experience the boundary needs to avoid. So:
`usage.transaction_count` is incremented, and the limit checked, at the moment
`transaction_service.py` flips a row's status to `active` — whether that happens
immediately (a high-confidence extraction that skips confirmation entirely) or later
(the user replies "yes" to a pending one). A `pending_confirmation` row sitting
unconfirmed, or one that gets rejected/auto-voided, **never consumes quota** — only a
transaction that actually became real spending data does.

Concretely: the 100th transaction to become `active` succeeds (count was 99 before
that transition), the 101st attempted confirmation is blocked (count is 100 before
the check) — the row stays `pending_confirmation` rather than being force-voided, so
if the user upgrades before the 24-hour auto-expiry (EXPENSE_PROCESSING.md §1), it
can still be confirmed through instead of being lost. The rejection is a plain chat
message ("You've hit your 100 transactions this month on the Free plan — upgrade to
Pro for unlimited"), never a silent failure — and never a retroactive "which of your
105 transactions actually counts" reconciliation, which would be a far worse user
experience than a clear stop at the boundary.

## 3. "Upgrading" Before Real Billing Exists

With no payment processor integrated yet, moving a user from Free to Pro is a
manual, support-driven action — an admin (or a small internal script) updates
`subscriptions.plan_id` directly. `usage_service.py` only ever reads the current
`subscriptions`/`plans` row; it has no knowledge of *how* that row came to reflect a
given plan. This is deliberate: it means real billing (Stripe or similar) can be
plugged in later purely as "the thing that updates `subscriptions.plan_id`," with
zero change to the enforcement logic itself.

## 4. Business-Tier RBAC — Explicitly Not Modeled Yet

`organizations` exists (DATABASE.md, minimal scaffolding) but there is no
`organization_members`-with-roles table yet — Business-tier role-based permissions
(owner/member, admin dashboard) are Future scope, and this is named as a clear "not
yet" rather than silently absent. The next additive table when Business tier is
actually built is `organization_members(organization_id, user_id, role)` — a small
addition, not a restructure, when that day comes.

## 5. Cost Exposure Is Bounded by Design, Even Unquantified Today

The Free tier's 100-transaction cap bounds its worst-case AI/OCR cost exposure per
user per month (at most ~100 cheap-tier extraction calls + occasional OCR calls) —
the schema and enforcement logic make this calculable the moment real, current
provider pricing is locked in (a Phase 18 exercise, not this one). This doesn't
replace doing that arithmetic — it just means nothing about this design blocks doing
it later with accurate numbers instead of guesses made now.

---

## Next Phase

**Phase 18 — Deployment.** Will produce the concrete Render service topology, CI/CD
pipeline, migration strategy, backup/DR posture, and monitoring setup — the most
operationally concrete phase so far.

Waiting for your approval before proceeding.
