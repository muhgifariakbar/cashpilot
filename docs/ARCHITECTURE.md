# CashPilot — System Architecture

**Phase:** 3 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md), [TDD.md](./TDD.md)
**Last updated:** 2026-07-05

This turns the Phase 2 decisions into a concrete "what runs where" picture: components,
the three main request flows, and a hosting recommendation. Full DB schema is Phase 4;
full API contract is Phase 5; deploy scripts/configs are Phase 18 — this phase is the
shape everything else hangs off.

---

## 1. Component Diagram

```
                         ┌─────────────────────────┐
                         │   Users (Telegram /      │
                         │   WhatsApp / Browser)    │
                         └───────────┬─────────────┘
                                     │
                    Webhooks · OAuth redirects · (future) public API
                                     │
                         ┌───────────▼─────────────┐
                         │       API Service        │  FastAPI, stateless, N replicas
                         │  /webhooks/telegram       │  behind a load balancer/health check
                         │  /webhooks/whatsapp (v1.1)│
                         │  /auth/google/callback    │
                         │  /api/v1/* (Business tier,│
                         │   future)                 │
                         └───────────┬─────────────┘
                                     │ validate + dedup + enqueue (fast ack, <1s)
                         ┌───────────▼─────────────┐
                         │  Redis — broker + cache   │
                         └───────────┬─────────────┘
                                     │
     ┌───────────────┬──────────────┼──────────────┬───────────────┐
     ▼               ▼              ▼              ▼               ▼
┌───────────┐ ┌─────────────┐ ┌───────────┐ ┌─────────────┐ ┌─────────────┐
│ai_extraction│ │ocr_processing│ │sheets_sync│ │fx_rate_refresh│ │notifications│
│  worker(s)  │ │  worker(s)   │ │ worker(s) │ │ (Celery Beat  │ │  worker(s)  │
│             │ │              │ │           │ │  cron, 1x)    │ │             │
└──────┬──────┘ └──────┬───────┘ └─────┬─────┘ └──────┬────────┘ └──────┬──────┘
       │               │               │              │                 │
       ▼               ▼               ▼              ▼                 ▼
┌──────────────────────────────────────────────────────┐        ┌────────────────┐
│                     PostgreSQL                         │        │ Telegram /      │
│  source of truth: transactions, categories, merchants, │        │ WhatsApp Bot API│
│  outbox, sheet_row_map, users, oauth_tokens, audit_log  │        │  (send reply)   │
└───────────────────────┬────────────────────────────────┘        └────────────────┘
                         │
   ┌─────────────┬───────┼────────────┬───────────────────┐
   ▼             ▼                    ▼                   ▼
┌──────────┐ ┌──────────────┐  ┌───────────────┐   ┌───────────────┐
│Google     │ │AI Providers  │  │OCR Providers  │   │FX Provider    │
│Sheets +   │ │OpenAI /      │  │Azure Doc Intel│   │Frankfurter    │
│Drive API  │ │Anthropic /   │  │(primary) +    │   └───────────────┘
│(per user) │ │Gemini / Kimi │  │Vision fallback│
└──────────┘ └──────────────┘  └───────────────┘
                                       │
                                       ▼
                              ┌────────────────────┐
                              │ Object Storage      │
                              │ (S3-compatible, e.g.│
                              │ Cloudflare R2) for   │
                              │ receipt images/PDFs  │
                              └────────────────────┘
```

**Why one API service, not per-channel microservices:** Telegram and (later)
WhatsApp webhooks are both just "an inbound message arrives" — they normalize into
the same internal message shape almost immediately. Splitting them into separate
services now would be premature; a single stateless API service with channel-specific
routes is simpler to operate and still scales horizontally.

**Why the webhook handler enqueues instead of processing inline:** every non-trivial
message touches at least one slow external call (LLM, OCR, Sheets). If the webhook
handler blocked on those, a slow provider would risk Telegram's delivery retry/timeout
behavior and would make replica autoscaling driven by request latency instead of queue
depth. Enqueue-and-ack-fast keeps the API tier's job trivial (validate, dedup, push to
Redis, return `200`) and pushes all variable-latency work to workers that scale
independently per queue.

**Where receipts are stored:** centralized object storage (S3-compatible — Cloudflare
R2 is the cheap default) rather than each user's own Google Drive. Trade-off worth
naming: storing in the user's Drive would reinforce the "you own your data" story from
the PRD, but adds a per-user upload/permission flow for comparatively little benefit —
the PRD's ownership promise is specifically about the *spreadsheet*, not raw receipt
images. Centralized storage is simpler now; revisit only if user feedback specifically
asks for receipt-level data portability.

---

## 2. Flow A — Free-Text Transaction ("Lunch 55k")

```
User → Telegram → API Service
  1. Verify Telegram secret token; dedup on update_id (seen-set in Redis)
  2. Enqueue `ai_extraction` task with {raw_text, user_id, chat_id}; return 200

ai_extraction worker
  3. Load user's merchant→category cache (Redis; fallback to Postgres on miss)
  4. Cheap-tier LLM call: classify intent=new_transaction + extract structured fields
  5. Compute blended confidence (OCR n/a here; LLM self-report + heuristic checks)
  6. Write the transaction row to Postgres IMMEDIATELY, regardless of confidence
     (EXPENSE_PROCESSING.md §1 — this is what makes a Redis TTL expiry a delayed
     follow-up at worst, never data loss):
       status = 'pending_confirmation', confidence = blended score
       Redis conversation-state key (short TTL) is written too, but only as a
       FAST-PATH POINTER to this row's id — not the only copy of the data
  7a. Confidence ≥ threshold:
        same Postgres transaction also flips status → 'active' and writes the
        sync_outbox(insert) row
        enqueue `notifications` task: "logged"
  7b. Confidence < threshold:
        status stays 'pending_confirmation'; no sync_outbox row yet (nothing
        syncs to Sheets until the user confirms — EXPENSE_PROCESSING.md §1)
        enqueue `notifications` task: "confirm?"
        (user's later reply flips status → active + writes sync_outbox, or → voided
        on rejection; a 30-min silent gap gets one nudge, 24h silence auto-voids —
        both per EXPENSE_PROCESSING.md §1, run by the pending_confirmation_sweep
        service, DEPLOYMENT.md §1)

sheets_sync worker (independent, polls sync_outbox — only ever sees rows for
`active` transactions, since step 7b never writes one)
  8. Look up sheet_row_map for this transaction_id → not found → append row,
     record new mapping; mark outbox row done

notifications worker
  9. Send Telegram reply (confirmation ask, or success ack)
```

The user sees one reply; the sync to Sheets happens fully asynchronously and never
blocks the chat response.

---

## 3. Flow B — Receipt Image + Split-Bill

```
User sends photo → API Service
  1. Enqueue `ocr_processing` task with {telegram_file_id, user_id, chat_id}

ocr_processing worker
  2. Download image via Telegram file API → upload to object storage → receipt_url
  3. Call Azure Document Intelligence (primary) → merchant, date, subtotal, tax,
     service charge, total, line items, provider confidence
  4. If provider confidence low → fallback call to a vision-capable LLM
  5. Merchant normalization + category classification (reuses ai_extraction logic)
  6. Split-bill trigger check — did THIS message carry an explicit split signal
     (a caption/command like "split this" sent along with the photo)?
       NO  → skip straight to the normal confidence-check-then-write (identical to
             Flow A from here), regardless of how many line items were detected.
             This is the default path — most receipts.
       YES → set conversation state "awaiting_split_selection" in Redis (TTL'd),
             payload = parsed receipt; enqueue `notifications`: send item checklist
             (inline keyboard) AND accept free-text reply in the same turn

User responds (taps items, or types "I had the salmon and one beer")
  7. API Service enqueues `ai_extraction` task tagged split_bill_response

ai_extraction worker
  8. SplitBillService:
       user_share      = Σ(selected item prices)
       prorated_tax     = user_share / bill_subtotal × bill_tax
       prorated_service = user_share / bill_subtotal × bill_service_charge
       final_amount     = user_share + prorated_tax + prorated_service
  9. Write transaction (final_amount, tagged with receipt_url + reference to the
     original parsed receipt for audit) + sync_outbox row, in one transaction
  10. Clear the Redis conversation state

sheets_sync + notifications workers proceed exactly as in Flow A.
```

The trigger check at step 6 is a deliberate correction: an earlier draft of this flow
started the item-selection dialogue any time OCR detected more than one line item —
which is nearly every receipt — meaning a solo diner would get an unwanted "which
items were yours?" prompt on an ordinary dinner. Requiring an explicit signal makes
split-bill an opt-in path the user reaches for on purpose, not a tax on every receipt.

---

## 4. Flow C — Chat-Based Edit / Undo

```
User: "change yesterday's coffee to 45k"
  1. API Service enqueues `ai_extraction` task

ai_extraction worker
  2. Intent classification → `edit` (deterministic path, NOT free-form LLM mutation)
  3. Routed to TransactionEditService:
       - resolve "yesterday's coffee" → most recent txn matching
         category=Coffee within [yesterday 00:00, yesterday 23:59] for this user
       - if ambiguous (>1 match) → enqueue `notifications` asking user to disambiguate
       - if resolved → update the row IN PLACE + write sync_outbox(update) + write
         AuditLog (previous_value, new_value) in one Postgres transaction

sheets_sync worker
  4. Look up sheet_row_map (cached hint) → verify against the sheet's own
     transaction_id column (TDD §7 "Sheet row identity") → UPDATE that row in place
     (never append, never delete — same Sheet row for this transaction's whole life)

notifications worker
  5. Confirm the change back to the user
```

```
User: "undo"
  1. UndoService reads the user's most recent AuditLog entry
  2. Applies the inverse as ANOTHER IN-PLACE UPDATE to the same transaction row —
     never a second/offsetting row (TDD §7's one mutation model: undoing a delete
     flips `status` back to `active`, undoing a field edit restores `previous_value`,
     undoing a create sets `status = voided`)
  3. Writes its own sync_outbox(update) row + its own AuditLog entry (marked as an
     undo) — AuditLog itself stays append-only even though the transaction row and
     its Sheet row are both updated in place
  4. sheets_sync updates the same mapped Sheet row again; notifications confirms
```

`transactions.status` (`active`/`voided`) is the only "did this get removed" flag —
there is no separate `deleted_at` on transactions creating a second, competing
mechanism (see DATABASE.md). "Delete my last expense" and "undo" both resolve to the
identical in-place-update path described above; the only difference is which
AuditLog entry each one reads and which direction it flips `status`/fields.

Destructive/mutating intents never touch a free-form LLM call that could hallucinate
an unintended change — classification picks the intent, but the actual mutation logic
is deterministic application code. This is the concrete implementation of the
guardrail named in the TDD.

---

## 5. Deployment / Hosting Comparison

| | Railway | Render | Google Cloud Run |
|---|---|---|---|
| DX / setup speed | Fastest, great for early iteration | Very close to Railway, slightly more "production" feel | More setup (Cloud SQL, Memorystore, VPC connector) |
| Persistent background workers (Celery) | First-class, easy | First-class, easy, plus native cron jobs | **Awkward** — Cloud Run is request-driven; long-lived queue-consuming workers don't fit the model naturally (you'd typically swap Celery/Redis for Cloud Tasks/Pub-Sub, a different architecture) |
| Managed Postgres/Redis | Built-in plugins | Built-in managed services | Cloud SQL + Memorystore — solid but pricier and more ops overhead |
| Autoscaling | Limited on lower tiers | Available on paid plans | True scale-to-zero + horizontal, best-in-class |
| Cost at MVP scale (~100s of users) | Cheapest | Comparable, slightly higher | Higher baseline due to Cloud SQL/Memorystore minimums |
| Cost/fit at 10,000+ users | Would need careful tuning, less battle-tested at this scale | Good, mature enough | Best raw scalability, but only if workers are re-architected off Celery |
| GCP-native synergy | None | None | Some — you're already calling Google OAuth/Sheets/Drive APIs from the same cloud |

**Recommendation: start on Render.** It supports persistent Celery workers and cron
(`fx_rate_refresh`) as first-class primitives with minimal ops burden, has managed
Postgres/Redis, and scales comfortably from 100 users into the low thousands without
architecture changes — matching the "don't over-build before there are paying users"
principle from the PRD. Railway is an equally valid, slightly cheaper alternative for
pure MVP validation if cost during pre-revenue testing matters more than Render's
marginally more mature ops story; either choice is compatible with everything above.

**Do not start on Cloud Run** unless you're prepared to replace the Celery/Redis
worker model with Cloud Tasks/Pub-Sub-triggered Cloud Run services — a real
architectural fork, not a config change. Revisit Cloud Run (or GKE) only if/when
you're pushing well past 10,000 users and need true scale-to-zero economics or deeper
GCP integration; this is a Phase 18 decision to revisit with real usage data, not one
to lock in now.

---

## 6. Scaling & Resilience Posture

- **API tier:** stateless, N replicas behind a load balancer with a `/healthz`
  endpoint; scale on request latency/CPU.
- **Worker tier:** each Celery queue (§ TDD 9) scales independently — e.g.
  `ocr_processing` may run fewer, longer-lived workers while `sheets_sync` runs more,
  short-lived ones; queue depth (not CPU) is the scaling signal for workers.
- **Database:** connection pooling via SQLAlchemy's pool (or PgBouncer once replica
  count grows) to avoid exhausting Postgres connections as API/worker replicas scale
  out; add a read replica only when analytics-query load actually contends with
  write load — not preemptively.
- **Redis:** used for both cache and Celery broker at MVP; call out now that these
  have different reliability needs (cache can tolerate eviction, broker cannot) — plan
  to split into two logical Redis instances once volume justifies it, not before.
- **Idempotency:** Telegram `update_id` dedup (§ TDD 5) + the outbox pattern (§ TDD 7)
  together cover the two places duplication could otherwise happen (double-processing
  a webhook, double-writing a Sheets row).
- **Rate limiting:** per-user token bucket in Redis at the API layer, primarily to cap
  runaway AI/OCR provider cost from a single abusive or malfunctioning client, not
  just for security.

---

## Next Phase

**Phase 4 — Database Design.** Will produce the full PostgreSQL schema and ERD for
every entity named in the PRD/TDD (users, transactions, categories, merchants +
mappings, exchange_rates, sync_outbox, sheet_row_map, audit_log, google_connections,
oauth_tokens, subscriptions/plans/usage, ocr_results, ai_requests,
conversation_history), with the split-bill fields and multi-currency snapshot columns
from Phase 2 designed in from the start.

Waiting for your approval before proceeding.
