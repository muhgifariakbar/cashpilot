# CashPilot — Technical Design Document (TDD)

**Phase:** 2 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md)
**Last updated:** 2026-07-05

This document makes the cross-cutting technical decisions that every later phase
(System Architecture, DB Design, API Design, integration phases) will build on top of.
It is decisions-and-trade-offs, not full schemas or diagrams — those come in Phase 3+.

---

## 0. Assumptions Carried From PRD Open Questions

The PRD (§15) left six questions open. Proceeding with these defaults — flag any of
them and I'll adjust before Phase 3:

| # | Question | Assumed default | Reversible? |
|---|---|---|---|
| 1 | Base currency default | Ask once at onboarding, pre-filled with a guess from the user's Telegram locale (e.g. `id-ID` → IDR). User can change anytime via `change my base currency to X`. | Yes, no schema impact |
| 2 | Confirmation UX | Simple yes/no confirm for MVP ("Sushi Tei, Rp 245,000, Restaurant — correct?"). Multi-candidate picker is a v1.1 UX layer on the same backend logic. | Yes, additive |
| 3 | Undo depth | Single-level undo (last mutation only), as proposed. | Extending to N-level undo is additive (see §7) |
| 4 | Multi-user household | Not in MVP or v1.1; Future/Business tier. | N/A |
| 5 | Split-bill debt ledger | MVP does **self-tracking only** — logs your pro-rated share, does not track "who owes you." No `debts`/`settlements` table now. | Additive later (see §6) |
| 6 | Split-bill item-selection UX | Support **both**: Telegram inline-keyboard checklist (cheap to build, better UX) and free-text naming (required anyway, since it's the only option that will also work on WhatsApp later). | N/A, both are MVP |

**Post-Phase-7 correction:** split-bill was promoted from v1.1 to MVP (PRD §11) after
a review caught the scope inconsistent across docs. At the same time, the trigger
condition is now explicit: the item-selection flow only starts when the user signals
a split (a caption/command on the receipt), never automatically just because a
receipt has multiple line items — §6 below reflects this, correcting an earlier draft
that would have triggered it on every itemized receipt.

---

## 1. Language, Framework & Core Infra

Confirmed from your original spec — no live trade-off here, just recording the
decision: **Python + FastAPI**, **PostgreSQL** (source of truth), **Redis** (cache +
Celery broker), **Celery** (background workers), **SQLAlchemy** (ORM, async engine),
**Docker** for packaging. Rationale: FastAPI's async support matters because nearly
every request in this system (chat message in) fans out to at least one slow I/O call
(LLM, OCR, Sheets API) — a sync WSGI stack would need far more worker processes to hit
the same concurrency.

---

## 2. AI Provider Abstraction

**Decision: a `LLMProvider` interface with two capability tiers, not one flat list of
providers.**

```
LLMProvider (interface)
  .extract(text, schema) -> structured JSON      # cheap, high-volume
  .classify_intent(text) -> Intent                # cheap, high-volume
  .validate_ocr(raw_ocr, image) -> structured JSON # needs vision + more reasoning
  .answer_analytics(question, data) -> str        # needs stronger reasoning
```

| Tier | Used for | Candidate providers | Cost profile |
|---|---|---|---|
| **Fast/cheap** | Text-message parsing, intent classification, merchant/category suggestion | Kimi (Moonshot K2), Gemini Flash, GPT-4o-mini | Sub-cent per call; this is >90% of call volume |
| **Frontier/vision** | Receipt OCR validation, ambiguous analytics questions, low-confidence fallback | Claude, GPT-4o, Gemini Pro | More expensive; reserved for the ~10% of calls that need it |

Every provider implements the same interface (`services/ai/providers/{openai,
anthropic, gemini, kimi}.py`), selected via config per task type — not hardcoded — so
a provider can be swapped or a new one (e.g. Kimi) added without touching any calling
code. This directly satisfies your "pluggable AI providers" requirement while also
answering the cost question you raised: cheap models handle the volume, expensive ones
are reserved for where accuracy actually matters.

**Recommendation:** launch with Gemini Flash or Kimi for the fast tier (both are
priced for high-volume, low-latency use) and Claude or GPT-4o for the vision/validation
tier. Final provider pick is a Phase 13 implementation detail, not a Phase 2 lock-in —
the abstraction is the important decision here, not the vendor.

---

## 3. OCR Provider Abstraction

| Provider | Structured extraction quality | Cost (approx.) | Notes |
|---|---|---|---|
| Google Vision API | Good raw text extraction, no built-in structuring | ~$1.50/1,000 images | Needs an LLM pass on top to structure fields |
| OpenAI Vision (GPT-4o) | Can do raw OCR + structuring in one call | Higher per-call cost | Fewer pipeline stages — one call instead of two |
| AWS Textract | Purpose-built for receipts/invoices, has native key-value extraction | Comparable to Vision | Best for structured docs (PDFs), stronger AWS lock-in |
| Azure Document Intelligence | Has a prebuilt "receipt" model (merchant, total, tax, line items) | Comparable | Closest out-of-the-box fit to your exact field list |

**Recommendation:** start with **Azure Document Intelligence's prebuilt receipt
model** as the primary OCR provider — it already extracts merchant, date, subtotal,
tax, total, and line items natively, which minimizes custom LLM-side extraction logic
and gets you to accurate structured data fastest. Use **OpenAI/Claude Vision** as a
fallback for receipts the prebuilt model scores low-confidence on (handwritten
receipts, non-standard layouts, thermal-paper glare) — cheap-primary/expensive-fallback
is the same pattern as §2.

Interface: `OCRProvider.extract(image_bytes) -> RawOCRResult`, followed by a shared
`ReceiptStructuringService` that normalizes any provider's raw output into the common
schema from the PRD, so swapping OCR vendors never touches business logic.

---

## 4. FX Rate Provider Abstraction

| Provider | Coverage | Historical rates | Cost |
|---|---|---|---|
| Frankfurter (ECB-based) | Major currencies, ECB reference rates | Yes, free | Free, open source |
| Open Exchange Rates | Broad, incl. crypto | Yes (paid tier) | Free tier limited; paid for historical |
| CurrencyAPI | Broad | Yes | Similar to OXR |
| ECB direct | EUR-based only | Yes | Free but EUR-pivoted, awkward for IDR base |

**Recommendation:** **Frankfurter** as the default provider (free, ECB-backed, has
historical rates — important since a receipt from last Tuesday must use last
Tuesday's rate, not today's). Interface: `FXProvider.get_rate(base, quote, date) ->
Decimal`. Rates are cached in Redis (and persisted to an `exchange_rates` Postgres
table) keyed by `(date, base, quote)` so the same day's rate is never fetched twice
and historical lookups don't depend on the provider's uptime after the fact.

---

## 5. Messaging Channel: Webhook vs. Polling

**Decision: webhooks, not polling, for Telegram (and WhatsApp Cloud API, which is
webhook-only anyway).**

| | Polling (`getUpdates`) | Webhook |
|---|---|---|
| Infra | Simplest to run locally, no public endpoint needed | Needs a public HTTPS endpoint (Cloud Run/Railway/Render all provide this trivially) |
| Latency | Adds polling-interval delay | Near-instant |
| Scaling | A single poller becomes a bottleneck/coordination problem across multiple instances | Stateless — any instance behind a load balancer can receive the webhook |
| Production fit | Fine for a prototype, awkward past one process | This is what "designed for 10,000 users, stateless, horizontally scalable" requires |

Webhook endpoint: `POST /webhooks/telegram/{secret_path_token}`, verified via
Telegram's secret token header. Each incoming `update_id` is deduplicated (Telegram
can redeliver) before being handed to the intent-classification pipeline — this also
covers the idempotency requirement from your scalability list.

---

## 6. Conversational Pipeline: Intent Classification & Command Routing

Every inbound message (text, or caption on an image) goes through:

```
Message In
  → Update Dedup (update_id check)
  → Intent Classification (cheap-tier LLM): {new_transaction, edit, delete, undo,
     settings_change, category_management, analytics_question, split_bill_response,
     clarification_reply}
  → Route to the matching domain service
```

**Why a classification step instead of one giant prompt that does everything:**
destructive intents (`delete`, `undo`) and mutating intents (`edit`,
`settings_change`) are routed to **deterministic domain services** with their own
validation — they are never allowed to be "creatively interpreted" by an LLM in the
same call that also does free-form extraction. This is a direct mitigation against a
model hallucinating a destructive action. Only `new_transaction` and
`analytics_question` involve open-ended LLM extraction/reasoning.

**Split-bill flow (from PRD §5/§6):**
1. Receipt image arrives → OCR + structuring → line items detected.
2. **Trigger check:** the split flow only starts if the message carries an explicit
   split signal (a caption or accompanying command like "split this" / "split with
   friends"). No signal → skip straight to the normal single-total confidence-gated
   confirmation (§ this section, "Confidence-threshold mechanics" below), identical to
   any other receipt. This is a deliberate correction from an earlier draft that
   triggered the item checklist any time OCR detected multiple line items — which
   would have interrupted a solo diner's receipt with an unwanted "which items were
   yours?" prompt purely because a menu had more than one item on it.
3. When triggered: bot replies with an inline-keyboard item checklist **and** accepts
   a free-text reply in the same turn (conversation state records "awaiting
   split-bill selection" for this receipt).
4. On selection (either path), `SplitBillService` computes:
   `user_share = Σ(selected item prices)`
   `prorated_tax = user_share / bill_subtotal × bill_tax`
   `prorated_service = user_share / bill_subtotal × bill_service_charge`
   `final_amount = user_share + prorated_tax + prorated_service`
5. Only `final_amount` is written as the user's expense, tagged with a reference to
   the original OCR/receipt record (for audit — "why is this $12.40 and not the
   receipt's $60 total") but **no separate rows are created for the friends** (per
   §0 assumption 5).

**Confidence-threshold mechanics:** every extraction (text-parse or OCR-structuring)
returns a numeric confidence alongside the structured data. Below a configurable
threshold (start at 0.75, tune from real data), the bot asks the yes/no confirmation
from §0 assumption 2 instead of silently committing. Confidence is a blend of (a) the
OCR provider's native field-level confidence where available, and (b) the LLM's
self-reported certainty — never just one signal alone, since LLM self-reported
confidence is not well-calibrated on its own.

---

## 7. Postgres ↔ Google Sheets Sync Architecture

**Decision: outbox pattern + queued worker, Postgres always writes first.**

```
User mutation → single DB transaction:
   1. Write/update the row in Postgres (transactions/categories/merchant_mappings/...)
   2. Write a row to `sync_outbox` (entity_type, entity_id, operation, payload, status=pending)
   → commit
Celery worker (separate process, polls/consumes `sync_outbox`):
   3. Look up `sheet_row_map` (postgres_id → sheet_tab + row_number) — a CACHED HINT,
      not authoritative (see "Sheet row identity" below)
   4. Verify the hint, correcting it first if the user has edited their own sheet
   5. If a row is confirmed/found → Sheets API update (batchUpdate) at that row
      If genuinely not found anywhere → append, then record the new mapping
   6. Mark outbox row `status=done`; on failure, exponential-backoff retry, then dead-letter after N attempts
```

This gives:
- **No duplicate rows** — insert-vs-update is decided by the verified lookup in step
  4, never assumed from a stale cache.
- **Idempotency** — retries re-run the same outbox row against the same resolved
  location; replays are safe.
- **Postgres-first guarantee** — if Sheets API is down, the user's data is already
  durably saved; sync just catches up later. This matches your requirement that
  Postgres is always the source of truth and Sheets is reporting-only.
- **One mutation model for edit/delete/undo** — corrected from an earlier draft that
  described undo as writing a second "offsetting row," which directly contradicted
  the actual sync mechanics below. There is exactly one mechanism: every mutation
  (create, field edit, delete, undo) is applied as an **update in place** to the same
  Postgres row and the same Sheet row for that transaction's entire lifetime.
  - `transactions.status` (`active`/`voided`) is the only "is this counted" flag —
    "delete my last expense" sets `status=voided` in place, it does not remove the
    Postgres row or the Sheet row (the Sheet row's status column just changes to
    reflect it, so a user auditing their own sheet can still see it happened).
  - Every mutation also writes one `audit_logs` row (`previous_value`/`new_value`).
  - "undo" reads the single most recent `audit_logs` entry for the user and applies
    its inverse as another in-place update (undoing a delete → `status` back to
    `active`; undoing a field edit → restore `previous_value`; undoing a create →
    `status = voided`), and writes its own `audit_logs` row so the trail stays
    append-only. Nothing is ever hard-deleted, and nothing ever creates a second row
    for the same logical transaction.

**Sheet row identity — the real fix, not just a caveat.** The PRD's trust model is
"it's the user's own spreadsheet," which means they *will* sort, insert, or delete
rows in it directly. A cached `row_number` alone goes stale the instant that happens,
and blindly trusting it would silently overwrite the wrong row. The fix: every row
CashPilot writes includes the Postgres `transaction_id` in a fixed column (already
in the PRD's Sheets schema as `transaction_id` — this is exactly what it's for).
Before every update, the worker reads that one cell at the cached `(sheet_tab,
row_number)` and compares it to the expected `entity_id`:
- **Match** (the common case) → proceed with the update at that row. One cheap read,
  no scan, no behavior change from a naive implementation on the happy path.
- **Mismatch** (user reordered/inserted rows) → fall back to scanning the ID column
  for `entity_id`, update `sheet_row_map` with the corrected `row_number`, then
  proceed.
- **Not found anywhere** (user deleted the row manually) → treat it as gone, append a
  fresh row, and repoint the mapping — self-healing instead of erroring forever or,
  worse, silently writing into whatever row now happens to sit at the old number.

`sheet_row_map` gains a `last_verified_at` column (Phase 4 schema, revise before
Phase 20) to track how often drift actually happens in practice — useful both for
debugging a user's "my sheet looks wrong" report and as a signal for whether a
periodic full-reconciliation sweep is worth building later.

Batch efficiency: Sheets API calls are batched per worker tick (e.g. every few
seconds or N pending rows) using `spreadsheets.values.batchUpdate`, not one API call
per single-cell change — this matters once a user has hundreds of transactions/month,
and matters a lot at 10,000-user scale where per-call quota is a real constraint.

**The row-identity verification reads (above) are batched too, not per-row.** A
worker tick touching several rows in the same tab reads that tab's entire ID column
**once** (`values.get` on the single column range) and checks every touched row
against that one result, rather than issuing one verification read per row. This
matters precisely because it's a per-project quota (300 read + 300 write/min,
GOOGLE_INTEGRATION.md §4) shared across every user — a naive per-row verification
read would double the API-call volume of every sync tick and become the actual
bottleneck at 10,000 users, not the writes themselves.

---

## 8. Multi-Currency Storage

Every transaction persists, immutably at creation time: `amount_original`,
`currency_original`, `fx_rate` (rate on that transaction's date), `base_currency` (the
user's base *at the time*), `amount_base`. Changing base currency later (assumption 1)
never rewrites historical rows — it only affects the default used for new
transactions and how conversational analytics choose a reporting currency going
forward. This is what makes "how much did I spend on my Japan trip" answerable
correctly regardless of how many times the user has changed their base currency
since.

---

## 9. Background Jobs & Queues

Celery + Redis, with separate named queues so a slow OCR job never blocks a fast
Sheets sync or vice versa:

- `ai_extraction` — text/intent parsing (fast tier)
- `ocr_processing` — receipt image/PDF pipeline (slower, vision-tier)
- `sheets_sync` — outbox consumer (§7)
- `fx_rate_refresh` — scheduled daily job to pre-warm Redis/`exchange_rates` cache
- `pending_confirmation_sweep` — scheduled job (every ~10 min is enough; the work
  itself is timestamp-driven, not time-critical) that finds `transactions` still
  `pending_confirmation` past 30 minutes and sends one nudge, and past 24 hours and
  auto-voids them (EXPENSE_PROCESSING.md §1) — this queue didn't exist when that
  fix was first written and is named here so it isn't scheduling-homeless
- `notifications` — outbound bot replies, decoupled from the above so a Sheets API
  hiccup never delays the user's confirmation message

---

## 10. Caching Strategy (Redis)

- FX rates: `(date, base, quote) → rate`, effectively permanent once written (past
  rates don't change).
- Merchant→category mappings: per-user cache, invalidated on correction, to avoid a
  DB round-trip on every single "lunch 55k"-style message.
- Conversation state: short-TTL keys for multi-turn flows (split-bill selection
  pending, low-confidence confirmation pending) — keyed by `(user_id, chat_id)`.

---

## 11. Observability & Security (carried into architecture, detailed later)

- Structured JSON logs with a `request_id`/`trace_id` that follows a message from
  webhook → intent classification → domain service → outbox → Sheets sync, so a
  single user complaint ("my coffee didn't show up in Sheets") is traceable end to
  end.
- Prometheus metrics: message volume, per-provider LLM/OCR latency and error rate,
  outbox lag (pending rows over time — the key indicator of Sheets sync health),
  confidence-threshold trigger rate.
- OAuth tokens (Google) and any provider API keys encrypted at rest; webhook
  endpoints verified via provider-issued secrets; per-user rate limiting on the
  webhook path to contain abuse or runaway retry loops.

Full schema and endpoint-level detail for these are Phase 4/5/7 topics — flagged here
only so the architecture in Phase 3 accounts for them from the start.

---

## Next Phase

**Phase 3 — System Architecture.** Will turn these decisions into a concrete service
diagram (what runs where — API service, Celery workers, scheduler, webhook ingress),
request/data flow diagrams for the three main flows (text message, receipt image +
split-bill, chat-based edit/undo), and how these deploy across the hosting options
(Railway/Render/Cloud Run) with trade-offs for each.

Waiting for your approval (or corrections to the §0 assumptions) before proceeding.
