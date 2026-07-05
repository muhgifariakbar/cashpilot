# CashPilot — Google Integration

**Phase:** 9 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md), [DATABASE.md](./DATABASE.md), [AUTHENTICATION.md](./AUTHENTICATION.md)
**Last updated:** 2026-07-06

Covers what happens right after AUTHENTICATION.md §2 step 10 ("provision the
spreadsheet") — the actual Drive/Sheets API calls, the worksheet schema, and where
the OAuth verification submission gets filed.

---

## 1. Provisioning Sequence (triggered once, at first successful OAuth callback)

```
onboarding_service.provision_spreadsheet(user_id, google_credentials):
  1. Drive API: files.create — name "AI Financial Tracker", mimeType
     application/vnd.google-apps.spreadsheet. Created directly at Drive root
     (no dedicated CashPilot folder for MVP — simpler, and the user can move/
     organize it themselves; a folder is easy to add later without a schema change).
  2. Sheets API: spreadsheets.batchUpdate on the new file — add 6 worksheets:
     Expenses, Income, Transfers, Categories, Settings, Merchants.
     (The initial "Sheet1" from step 1 is renamed to "Expenses" rather than left as
     a 7th empty tab.)
  3. For each worksheet, write its header row (§2) via values.update.
  4. Sheets API: apply header formatting (bold, frozen row) via batchUpdate — purely
     cosmetic, does not affect sync logic.
  5. Write google_connections (spreadsheet_id, status=active) + a sheet_row_map
     "watermark" is NOT written here — row_map entries are created lazily, the first
     time each entity actually syncs (§4).
  6. Enqueue the backlog flush from AUTHENTICATION.md §3 — anything logged in chat
     before this moment gets synced now, in original order.
```

Steps 1-4 are three Google API calls (`files.create`, one `batchUpdate` for sheet
creation, repeated `values.update` for headers) — no need for anything more elaborate
than direct calls at this volume (one-time, at signup).

---

## 2. Worksheet Schemas

**`Expenses` / `Income` / `Transfers`** — despite the unified `transactions` table
(DATABASE.md Decision A), the PRD explicitly asked for separate worksheets by type,
and that's a reasonable reporting-layer choice even though storage is unified: a user
building a pivot table wants "my income sources" separate from "my spending
categories" without filtering a `transaction_type` column every time. The sync
worker routes each transaction to the matching tab by `transaction_type`
(`refund` rows go to `Expenses`, negative-signed, since a refund is economically an
expense reversal, not its own report section). All three tabs share one column
schema — the full PRD list:

```
transaction_id | week_start | date | date_id | day_name | week_number | month |
month_name | quarter | year | time | transaction_type | amount_original |
currency_original | exchange_rate | base_currency | amount_base | merchant |
merchant_group | category | subcategory | payment_method | account | location |
country | city | notes | receipt_url | source | created_at | updated_at
```

`transaction_id` is column A specifically because it's what makes the Sheet
row-identity fix in TDD §7 work — it must be present and it must be first, so the
sync worker's ID-column check is a single well-known cell reference
(`{tab}!A{row_number}`), not a lookup into an arbitrary column position.

The date-decomposition columns (`week_start`, `date_id`, `day_name`, `week_number`,
`month_name`, `quarter`, `year`) are written once at insert time from
`transaction_date`, not formulas — computing them in the sync worker keeps the sheet
plain data (safe for a user to sort/filter without breaking a formula reference) and
matches the "Sheets is for pivoting, not for computing" philosophy (PRD §10).

**`Categories`** — one row per category: `category_id | name | parent_category |
is_system_default | created_at`. A rename updates the row in place; a merge
(DATABASE.md Decision B) updates the row's status rather than deleting it, so a
pivot table built against historical data doesn't silently lose a category that's
since been merged away mid-report.

**`Merchants`** — one row per `merchant_mappings` entry (per-user, not the global
`merchants` dictionary): `merchant_name | category | subcategory | source
(user_correction/ai_suggested) | transaction_count | updated_at`. This tab is the
one place a user can *see* what CashPilot has learned about their merchants, and — if
they edit the category cell directly in the sheet — is a natural place to eventually
support "edit the mapping from the sheet" (not MVP; Sheets is one-way sync out for
now, per PRD §10, but naming this because users will try it).

**`Settings`** — single-row (or key/value pairs): `base_currency | timezone |
spreadsheet_created_at | cashpilot_version`. Mostly informational; changing
`base_currency` in the sheet itself does **not** change the user's actual base
currency (that's a chat command, TDD §0) — this tab reflects state, it doesn't
control it, to avoid a second, conflicting source of truth for a setting that's
supposed to live in Postgres.

---

## 3. Sync Routing by Entity Type

`sync_outbox.entity_type` → target worksheet:
- `transaction` → `Expenses`/`Income`/`Transfers` by `transaction_type` (refunds → Expenses)
- `category` → `Categories`
- `merchant_mapping` → `Merchants`

Each gets its own `sheet_row_map` row keyed by `(user_id, entity_type, entity_id)`
(DATABASE.md), so the row-identity verification in TDD §7 applies uniformly across
all three — a category rename is exactly as drift-resistant as a transaction edit.

---

## 4. Rate Limits & Batching

Google Sheets API default quota is 300 read + 300 write requests per minute **per
project**, shared across every user — this is a real constraint at 10,000 users, not
a per-user limit that scales with signups. Mitigations already implied by TDD §7's
batching decision, made concrete here:
- `sheets_sync` workers batch multiple pending outbox rows for the same spreadsheet
  into one `values.batchUpdate` call per tick, rather than one API call per
  transaction.
- Per-spreadsheet (not global) rate limiting/backoff in the worker, since quota
  errors come back per-request and a burst from one very active user shouldn't
  starve everyone else's sync — a token-bucket keyed by `spreadsheet_id` smooths
  this without needing a quota increase request on day one.
- A **Google Cloud quota increase request** is worth filing early (alongside the
  OAuth verification submission, AUTHENTICATION.md §4) once real usage projections
  exist — this is an operational task for Phase 18, named here so it's not a
  surprise at the 10,000-user mark rather than at the 1,000-user mark.

---

## 5. Where the OAuth Verification Submission Gets Filed

Per AUTHENTICATION.md §4: submit the Google Cloud OAuth consent screen for
verification (sensitive scopes: `drive.file`, `spreadsheets`) through the Google
Cloud Console **as soon as this phase's provisioning flow works end-to-end in a dev
environment** — it needs a working privacy policy URL, a demo video of the
consent+provisioning flow, and the scopes justified in the submission form. This
should happen in parallel with Phase 10 (Telegram Integration), not after the whole
MVP is feature-complete, since review turnaround is on the order of days-to-weeks and
gates anything beyond 100 test users.

---

## Next Phase

**Phase 10 — Telegram Integration.** Will detail the actual Bot API usage: webhook
registration, the `/connect`/`/start` command set, inline-keyboard construction for
the split-bill checklist (TDD §6), and message-formatting conventions for
confirmations/replies.

Waiting for your approval before proceeding.
