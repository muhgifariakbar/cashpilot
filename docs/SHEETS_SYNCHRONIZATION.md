# CashPilot — Google Sheets Synchronization

**Phase:** 15 of 20
**Status:** Draft for approval
**Depends on:** [TDD.md](./TDD.md) §7, [GOOGLE_INTEGRATION.md](./GOOGLE_INTEGRATION.md)
**Last updated:** 2026-07-06

Goes one level deeper than TDD §7's outbox pattern and GOOGLE_INTEGRATION.md §3-4's
worksheet routing: the actual worker algorithm, batching specifics, and the
reconciliation sweep named as "future hardening" in TDD §7 — specified concretely
here rather than left as a placeholder.

---

## 1. Write Semantics: `USER_ENTERED`, Not `RAW`

Every `values.update`/`values.batchUpdate` call uses `valueInputOption=USER_ENTERED`,
not `RAW`. This makes Sheets auto-parse `245000` as a number and a date string as an
actual date value — not a text string that merely looks like one. This matters
concretely for PRD §10's whole premise: a pivot table or Looker Studio chart built on
top needs real typed values to aggregate/sort correctly, not strings that happen to
look numeric.

---

## 2. Batch Grouping

Pending `sync_outbox` rows are grouped **by spreadsheet_id** (API calls are
per-spreadsheet), then packed into a single `values.batchUpdate` request per user per
worker tick — Sheets' batch API accepts multiple ranges across multiple tabs
**within the same spreadsheet** in one call, so a tick that touches `Expenses`,
`Categories`, and `Merchants` simultaneously for one user is still one HTTP call, not
three.

**Partial-failure handling:** a `batchUpdate` failure is treated as failing every
outbox row in that batch equally at first — the worker retries each row
**individually** before any of them are dead-lettered, so one malformed range (e.g. a
row whose target tab was deleted by the user) doesn't block its batch-siblings from
ever syncing again.

---

## 3. Reconciliation Sweep (concretized from TDD §7's "future hardening")

The per-write verify-then-correct check (TDD §7) handles drift at write time. A
**low-frequency background sweep** (daily, only for users with sync activity in the
last 24h — no need to scan idle accounts) is the safety net for anything that check
could miss: it re-reads each tracked tab's ID column in full, rebuilds
`sheet_row_map` from scratch, and refreshes `last_verified_at` for every row. This is
v1.1/Future hardening, not MVP-blocking — named here with a concrete design so it's
ready to build directly against `sheet_row_map.last_verified_at` (added in the Phase
8 addendum) the moment drift-related support tickets justify it, rather than being
designed from scratch under pressure later.

---

## 4. Spreadsheet/Access Revocation Mid-Sync

A `404`/`403` from the Sheets API (spreadsheet deleted, or Drive access revoked) is
handled identically to an OAuth token revocation (AUTHENTICATION.md §4): mark
`google_connections.status = revoked`, leave affected `sync_outbox` rows at
`pending` (not failed/dead-lettered — there's nothing wrong with the data, just
nowhere to put it right now), and prompt the user to `/connect` again. One
revocation-handling path, not two.

---

## 5. Formatting Is Provisioning-Only

Header formatting/frozen rows (GOOGLE_INTEGRATION.md §1) are applied **once, at
spreadsheet creation**. The sync worker only ever touches data ranges — it never
re-issues a formatting `batchUpdate`. A user who customizes their own sheet's
appearance (column widths, colors, added helper columns to the right of CashPilot's
own) never has that stomped by the next sync tick.

---

## Next Phase

**Phase 16 — Analytics.** Will detail the query-builder template set, why the LLM
maps questions to parameterized templates rather than generating SQL directly, and
how "my Japan trip"-style questions resolve against `location`/`country`/`notes`
fields rather than a first-class "trip" concept that doesn't exist in the schema.

Waiting for your approval before proceeding.
