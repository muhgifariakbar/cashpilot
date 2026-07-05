# CashPilot — Database Design

**Phase:** 4 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md), [TDD.md](./TDD.md), [ARCHITECTURE.md](./ARCHITECTURE.md)
**Last updated:** 2026-07-05

Full PostgreSQL schema for every entity named in the original spec, plus the
TDD-derived sync/outbox tables. Two deliberate deviations from a literal reading of
the spec are called out up front since they affect how you read the rest of this
doc — flag either one if you'd rather I redo it the literal way.

---

## 0. Two Design Decisions Worth Confirming

**Decision A — one `transactions` table, not separate `Expenses`/`Income`/`Transfers`
tables.**
A `transaction_type` enum (`expense | income | transfer | refund`) discriminates
instead. Reasoning: the Google Sheets schema you specified already has a single
`transaction_type` column across one flat structure, the sync/outbox pattern (TDD §7)
becomes uniform (one entity type to map instead of three), "show me everything above
Rp500k" doesn't need a `UNION`, and editing (`change this expense to USD`) doesn't
need to know which of three tables a row lives in before it can mutate it. The
trade-off: if you later want strict double-entry bookkeeping (every transfer as a
linked debit+credit pair, formal ledger invariants), a single flat table is a weaker
foundation than three normalized ones. Given the PRD's MVP scope (chat-first personal
finance, not accounting-software rigor), I'm recommending the unified table — but this
is the more consequential of the two decisions here, so say the word if you want
three separate tables instead.

**Decision B — `category_mappings` is an audit/redirect log, not a live join table.**
`transactions.category_id` is a direct foreign key. Renaming a category just updates
its `name` (transactions automatically show the new name — nothing to migrate).
Merging (`merge Coffee into Food`) bulk-updates every affected transaction's
`category_id` to the surviving category, soft-deletes the merged-away category, and
writes one row to `category_mappings` recording the redirect — so "what used to be
called Coffee" stays answerable without keeping a dead category floating around as a
selectable option. This satisfies "editable without breaking historical integrity" as
*referential correctness + an audit trail*, not literal immutability of past labels.

**Decision C (post-Phase-7 correction) — `transactions` has no `deleted_at`; `status`
is the only removal flag, and every mutation updates in place.** An earlier draft of
this schema gave `transactions` both a `status` enum (`active`/`voided`) *and* a
`deleted_at` timestamp, while the TDD separately described undo as writing a new
"offsetting row" — two competing soft-delete mechanisms plus a contradiction with how
Sheets sync actually works (ARCHITECTURE.md Flow C updates the existing mapped row,
it doesn't append one). This revision removes `deleted_at` from `transactions`
entirely: `status` (`active`/`voided`) is the single source of truth for whether a
transaction counts, every mutation (create, edit, delete, undo) applies to the same
row, and `audit_logs` — not a second transaction row — is what stays append-only. See
TDD §7 and ARCHITECTURE.md §4 for the full mutation model. (`deleted_at` is kept on
`categories`, `users`, and `google_connections`, where "soft-deleted/archived" is a
genuinely different concept from "voided" and there's no competing status enum.)

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ TRANSACTIONS : owns
    USERS ||--o{ MERCHANT_MAPPINGS : "personalizes"
    USERS ||--o{ CATEGORIES : "defines (or uses system defaults)"
    USERS ||--o{ CATEGORY_MAPPINGS : owns
    USERS ||--o{ OAUTH_TOKENS : authorizes
    USERS ||--|| GOOGLE_CONNECTIONS : provisions
    USERS ||--o{ SUBSCRIPTIONS : subscribes
    USERS ||--o{ USAGE : accrues
    USERS ||--o{ AUDIT_LOGS : generates
    USERS ||--o{ CONVERSATION_HISTORY : sends
    USERS ||--o{ OCR_RESULTS : uploads
    USERS ||--o{ AI_REQUESTS : triggers
    USERS ||--o{ SYNC_OUTBOX : queues
    USERS ||--o{ SHEET_ROW_MAP : maps
    USERS ||--o{ API_KEYS : "issues (Business tier)"
    USERS }o--|| ORGANIZATIONS : "belongs to (nullable, future)"
    USERS }o--|| PLANS : "current plan"

    ORGANIZATIONS ||--o{ SUBSCRIPTIONS : "billed via (future)"
    ORGANIZATIONS ||--o{ API_KEYS : "issues (Business tier)"

    TRANSACTIONS }o--|| CATEGORIES : "categorized as"
    TRANSACTIONS }o--o| MERCHANTS : "matched to"
    TRANSACTIONS }o--o| OCR_RESULTS : "sourced from"
    TRANSACTIONS }o--o| TRANSACTIONS : "related (transfer pair / refund of)"

    MERCHANTS ||--o{ MERCHANT_MAPPINGS : "mapped per user"
    MERCHANT_MAPPINGS }o--|| CATEGORIES : "default category"

    CATEGORIES ||--o{ CATEGORIES : "parent / subcategory"
    CATEGORIES ||--o{ CATEGORY_MAPPINGS : "redirected by"

    PLANS ||--o{ SUBSCRIPTIONS : "subscribed to"

    SUBSCRIPTIONS ||--o{ USAGE : "tracked against"

    OCR_RESULTS }o--o{ AI_REQUESTS : "validated via"

    SYNC_OUTBOX }o--|| SHEET_ROW_MAP : "resolves to"
```

Peripheral tables not shown above to keep the diagram legible: `exchange_rates`
(referenced by value — `currency_original`/`base_currency` — not by FK, since rates
are looked up by `(currency, date)` not owned by any one row) and `webhook_events`
(keyed by channel + external update ID, referenced by nothing).

---

## 2. Table Definitions

### `users`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| telegram_user_id | bigint, unique, nullable | one of telegram/whatsapp id required |
| whatsapp_phone_number | text, unique, nullable | E.164 format |
| email | citext, unique, nullable | from Google OAuth |
| display_name | text | |
| base_currency | char(3) | ISO-4217, default at onboarding per TDD §0 |
| locale | text | e.g. `id-ID`, used only to seed the base_currency guess |
| timezone | text | IANA tz, for "yesterday"/date parsing |
| plan_id | uuid FK → plans | |
| organization_id | uuid FK → organizations, nullable | Future — Business tier |
| created_at / updated_at / deleted_at | timestamptz | soft delete |

### `organizations` *(minimal — Future/Business tier scaffolding, not built out)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| name | text | |
| owner_user_id | uuid FK → users | |
| created_at | timestamptz | |

### `oauth_tokens`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| provider | text | `google` for now |
| access_token_encrypted | bytea | Fernet-encrypted at rest (AUTHENTICATION.md §5) |
| refresh_token_encrypted | bytea | |
| scope | text | |
| expires_at | timestamptz | |
| created_at / updated_at | timestamptz | |

### `api_keys` *(Phase 8 addendum — additive, doesn't touch anything above)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users, nullable | individual Business-tier key |
| organization_id | uuid FK → organizations, nullable | org-scoped key |
| key_hash | text | SHA-256 of the actual key; plaintext shown once at creation, never stored |
| key_prefix | text | e.g. `cp_live_a1b2c3d4`, for display in a key-management list |
| name | text | user-given label |
| status | enum(`active`,`revoked`) | |
| last_used_at | timestamptz, nullable | |
| created_at / revoked_at | timestamptz | |

### `google_connections`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users, unique | one connection per user |
| google_account_email | citext | |
| spreadsheet_id | text | the ONLY spreadsheet identifier the app stores, per PRD §"Google Authentication" |
| drive_folder_id | text, nullable | |
| status | text | `active \| revoked` |
| created_at / updated_at | timestamptz | |

### `transactions` *(see Decision A)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| transaction_type | enum(`expense`,`income`,`transfer`,`refund`) | |
| amount_original | numeric(18,4) | |
| currency_original | char(3) | ISO-4217 |
| fx_rate | numeric(20,10) | rate at transaction_date, snapshot (TDD §8) |
| base_currency | char(3) | user's base *at the time* — immutable after write |
| amount_base | numeric(18,4) | computed at write time, not a view — avoids recompute drift if the FX table is later corrected |
| merchant_id | uuid FK → merchants, nullable | also used as "counterparty" for transfers (e.g. "John") |
| category_id | uuid FK → categories, nullable | |
| subcategory | text, nullable | |
| payment_method | text, nullable | |
| account | text, nullable | free-text account/wallet label |
| transaction_date | date | |
| transaction_time | time, nullable | |
| notes | text, nullable | |
| receipt_url | text, nullable | object storage reference |
| ocr_result_id | uuid FK → ocr_results, nullable | |
| source | enum(`text`,`receipt_image`,`receipt_pdf`,`voice`,`manual`) | |
| location / country / city | text, nullable | |
| is_split_bill | boolean, default false | |
| original_bill_total | numeric(18,4), nullable | the full receipt total, when `is_split_bill` — for audit ("why is this $12.40 not $60") |
| related_transaction_id | uuid FK → transactions, nullable | links a refund to its original expense |
| status | enum(`pending_confirmation`,`active`,`voided`) | the only removal/lifecycle flag (see Decision C, extended in EXPENSE_PROCESSING.md §1) — written as `pending_confirmation` at extraction time so a Redis TTL expiry is never data loss; delete/undo update this in place on the same row, never a second row and never a separate `deleted_at` |
| confidence | numeric(4,3), nullable | blended extraction confidence (EXPENSE_PROCESSING.md §1); populated for extractions that went through confidence scoring |
| created_at / updated_at | timestamptz | |

Indexes: `(user_id, transaction_date desc)`, `(user_id, merchant_id)`,
`(user_id, category_id)`, partial index `WHERE status = 'active'`.

### `merchants` *(global normalization dictionary — no category here, see below)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| normalized_name | text, unique | e.g. `Starbucks` — the upsert target for merchant resolution (EXPENSE_PROCESSING.md §3), which is what makes the `ON CONFLICT` insert-or-append-alias pattern race-safe across concurrent users |
| aliases | text[] | e.g. `{STARBUCKS #4521, Starbucks Coffee}` |
| created_at | timestamptz | |

### `merchant_mappings` *(per-user — this is where merchant learning lives, PRD §8)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| merchant_id | uuid FK → merchants | |
| category_id | uuid FK → categories | |
| subcategory | text, nullable | |
| source | enum(`user_correction`,`ai_suggested`) | user corrections always win (PRD §8) |
| created_at / updated_at | timestamptz | |
| | | unique `(user_id, merchant_id)` |

### `categories`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users, nullable | null = system default, available to all users |
| name | text | |
| parent_category_id | uuid FK → categories, nullable | subcategory support |
| is_system_default | boolean | |
| created_at / updated_at / deleted_at | timestamptz | soft delete on merge/delete |

### `category_mappings` *(see Decision B — audit/redirect log)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| old_category_id | uuid FK → categories | soft-deleted after this write |
| new_category_id | uuid FK → categories | |
| mapping_type | enum(`merge`) | |
| created_at | timestamptz | |

### `exchange_rates`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| base_currency | char(3) | |
| quote_currency | char(3) | |
| rate_date | date | |
| rate | numeric(20,10) | |
| provider | text | e.g. `frankfurter` |
| created_at | timestamptz | |
| | | unique `(base_currency, quote_currency, rate_date)` |

### `sync_outbox` *(TDD §7)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| entity_type | enum(`transaction`,`category`,`merchant_mapping`) | |
| entity_id | uuid | |
| operation | enum(`insert`,`update`,`delete`) | |
| payload | jsonb | denormalized snapshot for the Sheets writer |
| status | enum(`pending`,`processing`,`done`,`failed`,`dead_letter`) | |
| attempts | int, default 0 | |
| last_error | text, nullable | |
| created_at / updated_at | timestamptz | |
| | | index on `(status, created_at)` for worker polling |

### `sheet_row_map` *(TDD §7 — a verified cache, not an authoritative source)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| entity_type | enum(`transaction`,`category`,`merchant_mapping`) | |
| entity_id | uuid | |
| spreadsheet_id | text | |
| sheet_tab_name | text | |
| row_number | int | a **hint** — verified against the sheet's own ID column before every write (TDD §7 "Sheet row identity"), corrected on mismatch, never trusted blindly |
| last_verified_at | timestamptz | when the hint was last confirmed correct against the live sheet — a stale value here is the signal that reconciliation is running hot for a user |
| created_at / updated_at | timestamptz | |
| | | unique `(user_id, entity_type, entity_id)` |

This table exists because the user owns and can freely edit their own spreadsheet
(sort, insert, delete rows) — `row_number` alone would go stale the moment they do.
Every row CashPilot writes carries its own `entity_id` in a fixed column, which is
what makes the row still findable after the user rearranges things around it.

### `ocr_results`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| receipt_url | text | |
| provider | text | e.g. `azure_document_intelligence` |
| raw_response | jsonb | |
| structured_fields | jsonb | merchant, subtotal, tax, service_charge, total, line_items[] |
| confidence | numeric(4,3) | blended score (TDD §6) |
| status | enum(`pending_confirmation`,`confirmed`,`rejected`) | |
| created_at / updated_at | timestamptz | |

### `ai_requests` *(cost/observability tracking, also feeds Usage metering)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| provider | text | e.g. `kimi`, `claude`, `gemini` |
| task_type | enum(`intent_classification`,`extraction`,`ocr_validation`,`analytics_answer`) | |
| input_tokens / output_tokens | int | |
| cost_usd | numeric(10,6) | |
| latency_ms | int | |
| confidence | numeric(4,3), nullable | |
| created_at | timestamptz | |

### `conversation_history`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| chat_id | text | |
| channel | enum(`telegram`,`whatsapp`) | |
| direction | enum(`inbound`,`outbound`) | |
| message_text | text | |
| intent | text, nullable | classified intent, for debugging/undo resolution |
| related_transaction_id | uuid FK → transactions, nullable | |
| created_at | timestamptz | |

### `webhook_events` *(durable dedup, backs the Redis fast-path in ARCHITECTURE §2)*
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| channel | enum(`telegram`,`whatsapp`) | |
| external_update_id | text | |
| payload | jsonb | |
| status | enum(`received`,`processed`,`duplicate`,`failed`) | |
| received_at / processed_at | timestamptz | |
| | | unique `(channel, external_update_id)` |

### `audit_logs`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users | |
| entity_type | text | |
| entity_id | uuid | |
| action | text | e.g. `edit`, `undo`, `delete` |
| previous_value | jsonb | |
| new_value | jsonb | |
| source | enum(`user_command`,`system`,`undo`) | |
| created_at | timestamptz | append-only, never updated/deleted |

### `plans` / `subscriptions` / `usage` *(design only — no payment processing, per PRD §12)*
| Table | Key columns |
|---|---|
| `plans` | id, code(`free`,`pro`,`business`), name, monthly_transaction_limit (nullable = unlimited), features jsonb, price_usd_cents, created_at |
| `subscriptions` | id, user_id or organization_id, plan_id FK, status(`active`,`canceled`,`past_due`), current_period_start/end, created_at, updated_at |
| `usage` | id, user_id, period_start, period_end, transaction_count, ocr_count, ai_request_count, created_at, updated_at |

`usage` is what a Free-tier 100-transactions/month cap checks against — incremented
by the same transaction-write path that populates `sync_outbox`, so enforcement never
needs a separate counting query.

---

## 3. What This Schema Deliberately Does Not Include Yet

Per the PRD's Future scope: no `debts`/`settlements` ledger (split-bill is
self-tracking only, TDD §0 assumption 5), no bank-account/Open-Banking tables, no
`family_members`/shared-workspace tables beyond the minimal nullable
`organization_id`. Adding these later is additive (new tables + nullable FKs), not a
migration that touches existing data — which is the point of naming them here instead
of guessing their shape now.

---

## Next Phase

**Phase 5 — API Design.** Will define the FastAPI route surface: webhook endpoints,
OAuth callback, and the (future, Business-tier) public API — request/response
contracts for each of the flows in ARCHITECTURE.md, validation rules, and error
response conventions.

Waiting for your approval (or a call on Decision A / Decision B) before proceeding.
