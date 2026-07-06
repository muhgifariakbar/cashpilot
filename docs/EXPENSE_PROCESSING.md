# CashPilot — Expense Processing

**Phase:** 14 of 20
**Status:** Draft for approval
**Depends on:** [TDD.md](./TDD.md), [DATABASE.md](./DATABASE.md), [AI_ENGINE.md](./AI_ENGINE.md)
**Last updated:** 2026-07-06

This phase includes one schema change: a fix for the Redis-TTL data-loss gap the
Phase 7 review flagged and AUTHENTICATION.md §8 explicitly deferred to here.

---

## 1. The Confirmation State Machine — and the TTL Fix

**The gap:** as originally designed, a low-confidence extraction lived only in
Redis (a conversation-state key with a TTL) until the user confirmed it. If the TTL
expired before they replied, the candidate transaction was gone with no trace —
silent data loss, exactly the kind of thing a financial product cannot do.

**The fix: the transaction row is written to Postgres immediately at extraction
time, before confirmation, not after.** This adds one value to `transaction_status_enum`:

```
transaction_status_enum: pending_confirmation | active | voided
```

and one column: `transactions.confidence numeric(4,3)` (nullable — only populated
for extractions that went through confidence scoring; both are additive to the
Phase 4 schema, applied to `docs/DATABASE.md`/`schema.sql`/`schema.dbml` alongside
this doc).

```
Extraction (any source: text or receipt) → write transactions row immediately,
  status = pending_confirmation, confidence = blended score
  → Redis conversation-state key (short TTL) is now just a FAST-PATH POINTER to
    that row's id, for quick "which pending thing is this reply about" lookup —
    not the only copy of the data
User confirms (within or after TTL) → status = active, sync_outbox(insert) written
User rejects → status = voided (never synced — it was never active)
No reply within 30 min → one follow-up nudge referencing the still-pending
  Postgres row ("you still have a pending Rp45,000 Coffee entry — confirm or
  discard?"), sent by a light periodic sweep, not a second Redis TTL
No reply within 24h → auto-expire to voided (prevents an unbounded pile of zombie
  pending rows; the user was already nudged once)
```

Redis TTL expiry is now, at worst, a delayed follow-up message — never data loss.
`pending_confirmation` rows are automatically excluded from analytics and Sheets
sync everywhere those already filter to `status = 'active'` (DATABASE.md,
GOOGLE_INTEGRATION.md §3), so a pending, not-yet-real transaction never pollutes a
spend total or shows up in the user's spreadsheet before they've actually confirmed
it.

---

## 2. Validation Rules

- `amount_original` must be positive (a refund is `transaction_type = refund`, not a
  negative expense — DATABASE.md Decision A already established this discriminator).
- `currency_original` must be a valid ISO-4217 code.
- `transaction_date` more than a few days in the future is a confidence-lowering
  signal (not a hard rejection — a scheduled/back-dated entry is legitimate, but
  worth a confirmation nudge rather than silent trust).
- **Possible-duplicate detection**: same user + same amount + same merchant +
  within a short window (e.g. 5 minutes) as an existing `active` transaction lowers
  confidence and surfaces a "this looks like it might be a duplicate of the one you
  just logged — add it anyway?" confirmation, rather than blocking outright. This is
  a heuristic nudge, not a hard constraint — the PRD's own `delete duplicate expense`
  command exists precisely because duplicates do legitimately happen (two people
  ordering coffee at the same place two minutes apart is real), so this only ever
  asks, never refuses.

---

## 3. Merchant Resolution, Then Mapping Precedence

A raw merchant string ("STARBUCKS #4521 JKT") has to become a `merchant_id` before
`merchant_mappings` (§ below) can even be looked up — this step was previously
unspecified. For every new expense-like transaction:

0. **Resolve `merchant_id`** from the raw extracted merchant string:
   - Normalize: uppercase, collapse whitespace, strip trailing store-number/location
     suffixes via a small regex heuristic (`#\d+`, trailing branch codes).
   - Look up `merchants.normalized_name` for an exact match on the normalized form;
     if not found, fuzzy-match against existing `merchants.aliases` (a cheap
     trigram/similarity check, not an AI call — this is a global, cross-user
     dictionary, so it stays deterministic and free to run on every transaction).
   - No match at all → insert a new `merchants` row via `INSERT ... ON CONFLICT
     (normalized_name) DO UPDATE SET aliases = array_append(...)` — a single
     upsert, not a check-then-insert, specifically so two concurrent transactions
     from different users encountering the same new merchant for the first time
     don't race into duplicate `merchants` rows (the `normalized_name` unique
     constraint plus `ON CONFLICT` makes the second writer append an alias instead
     of erroring or duplicating).
   - A fuzzy-matched (not exact) result appends the raw string to
     `merchants.aliases` rather than creating a new row, so `merchants` doesn't
     accumulate near-duplicate entries for trivial formatting differences.
1. Look up `merchant_mappings` for `(user_id, merchant_id)` — if found, its
   `category_id` wins outright, full stop. **AI classification is not even
   consulted** when a user-established mapping exists — this is the literal
   implementation of PRD §8's "user corrections always override AI predictions."
2. No mapping found → ask the AI provider to classify → write a **new**
   `merchant_mappings` row with `source = ai_suggested` (not `user_correction`), so
   a later explicit correction can still freely override it without any special-case
   logic — an AI-suggested mapping is exactly as overridable as no mapping at all.

---

## 4. Split-Bill Enters the Same Pipeline, at a Later Stage

`SplitBillService`'s `final_amount` (TDD §6) goes through this identical
validation-and-write path — it is not a separate write mechanism. It enters at the
post-item-selection stage with `confidence` typically defaulted high (the user just
explicitly chose their items in the last turn; re-confirming a second time would be
the exact kind of redundant friction the PRD's "no reply spam" principle
(PRD §5 use case 1) argues against).

---

## Next Phase

**Phase 15 — Google Sheets Synchronization.** Will detail the sync worker's exact
batching algorithm, partial-failure handling within a batch, and the reconciliation
sweep design (named as future hardening in TDD §7, specified concretely here).

Waiting for your approval before proceeding.
