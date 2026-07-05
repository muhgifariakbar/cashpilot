# CashPilot — API Design

**Phase:** 5 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md), [TDD.md](./TDD.md), [ARCHITECTURE.md](./ARCHITECTURE.md), [DATABASE.md](./DATABASE.md)
**Last updated:** 2026-07-05

---

## 1. Three Distinct API Surfaces

This service is not "a REST API with a chat bot bolted on" — chat is the primary
product surface, and that shapes the route inventory:

| Surface | Who calls it | Auth | Shape |
|---|---|---|---|
| **Channel webhooks** | Telegram / WhatsApp platforms | Provider-issued secret token / signature | Minimal contract — ack fast, do nothing else synchronously (ARCHITECTURE §1) |
| **Browser auth flow** | The user's browser, once, during onboarding | A short-lived link token, not a session | Redirect-based OAuth dance, not JSON |
| **Public API** (`/api/v1/*`) | Future web dashboard, Business-tier integrations | API key or JWT | Conventional REST, versioned, only built when a Business-tier customer or dashboard actually needs it |

The full mechanics of account linking (Phase 8) and Google provisioning (Phase 9) are
intentionally not finalized here — this phase only fixes the **route shapes and
contracts** everything else will implement against.

---

## 2. Route Inventory

| Method | Path | Surface | Purpose |
|---|---|---|---|
| `POST` | `/webhooks/telegram/{secret_path_token}` | Channel | Telegram update ingress |
| `GET` | `/webhooks/whatsapp` | Channel | Meta webhook verification handshake (`hub.challenge`) — v1.1 |
| `POST` | `/webhooks/whatsapp` | Channel | WhatsApp Cloud API message ingress — v1.1 |
| `GET` | `/auth/google/login` | Browser | Starts OAuth, requires a valid `link_token` query param |
| `GET` | `/auth/google/callback` | Browser | Google OAuth redirect target |
| `GET` | `/healthz` | Ops | Liveness/readiness probe |
| `GET` | `/metrics` | Ops | Prometheus scrape endpoint |
| `GET` | `/api/v1/transactions` | Public (future) | List/filter transactions |
| `POST` | `/api/v1/transactions` | Public (future) | Create a transaction programmatically |
| `GET` | `/api/v1/transactions/{id}` | Public (future) | Fetch one |
| `PATCH` | `/api/v1/transactions/{id}` | Public (future) | Edit |
| `DELETE` | `/api/v1/transactions/{id}` | Public (future) | Void (soft delete, mirrors chat "delete") |
| `GET`/`POST`/`PATCH` | `/api/v1/categories` | Public (future) | Category CRUD + merge |
| `GET` | `/api/v1/merchants` | Public (future) | List merchant mappings |
| `GET` | `/api/v1/analytics/summary` | Public (future) | Structured aggregate query (by period/category/merchant) |
| `POST` | `/api/v1/analytics/ask` | Public (future) | Conversational analytics over the API — same engine as chat |
| `GET` | `/api/v1/usage` | Public (future) | Current plan usage vs. limit |

Everything under `/api/v1/*` is **designed now, built in Phase 16/17 territory** (per
PRD §12 — architecture-ready, not implemented in the MVP). It exists in this document
so the internal domain services (Phase 14) are written against a contract that will
still make sense once a real caller shows up, instead of being retrofitted later.

---

## 3. Channel Webhook Contracts

These are intentionally thin — heavy lifting happens in workers (ARCHITECTURE §2-4).

**`POST /webhooks/telegram/{secret_path_token}`**
- Validates `secret_path_token` against the configured value (Telegram's
  recommended secret-in-URL pattern) and the `X-Telegram-Bot-Api-Secret-Token` header.
- Body: raw Telegram `Update` object, passed through unmodified.
- Response: `200 {}` immediately after enqueueing — Telegram doesn't care about the
  body, only the status code (non-2xx triggers Telegram's retry behavior).
- Failure mode: if the update fails signature/token validation → `401`, nothing
  enqueued, nothing logged to `webhook_events` (don't dignify unverified traffic with
  storage).

**`GET /webhooks/whatsapp`** *(v1.1)*
- Meta's one-time verification handshake: validates `hub.verify_token` against
  config, echoes back `hub.challenge` as plain text.

**`POST /webhooks/whatsapp`** *(v1.1)*
- Validates `X-Hub-Signature-256` (HMAC over the raw body using the app secret).
- Same enqueue-and-ack-fast shape as Telegram.

---

## 4. Browser Auth Flow Contracts

**`GET /auth/google/login?token={link_token}`**
- `link_token` was issued by the bot during chat onboarding (mechanics: Phase 8) and
  is single-use, short-TTL.
- Invalid/expired token → renders a plain error page telling the user to type
  `/connect` again in the bot, not a raw 4xx.
- Valid token → 302 redirect to Google's OAuth consent screen (`drive.file` +
  Sheets scope), carrying `link_token` forward as the OAuth `state` param.

**`GET /auth/google/callback?code={code}&state={link_token}`**
- Exchanges `code` for tokens, resolves `state` back to the original chat identity,
  creates/updates the `users` row, stores encrypted tokens, kicks off spreadsheet
  provisioning (Phase 9), and fires a `notifications` task confirming success back in
  the chat itself.
- Renders a minimal static success/failure HTML page in the browser — there is no web
  app to redirect into yet, so the browser's job ends here and the user goes back to
  Telegram/WhatsApp for everything else.

---

## 5. Public API (`/api/v1`) — Representative Contracts

Two endpoints shown in full to fix the conventions; the rest (§2 inventory) follow
the same shape.

**`POST /api/v1/transactions`**

Request:
```json
{
  "transaction_type": "expense",
  "amount_original": 245000,
  "currency_original": "IDR",
  "merchant": "Sushi Tei",
  "category": "Restaurant",
  "transaction_date": "2026-07-05",
  "notes": "Dinner",
  "idempotency_key": "b3f1c8a2-..."
}
```

Response `201`:
```json
{
  "id": "b7e5...",
  "transaction_type": "expense",
  "amount_original": 245000,
  "currency_original": "IDR",
  "fx_rate": 1,
  "base_currency": "IDR",
  "amount_base": 245000,
  "merchant": "Sushi Tei",
  "category": "Restaurant",
  "status": "active",
  "confidence": null,
  "requires_confirmation": false,
  "created_at": "2026-07-05T13:04:00Z"
}
```

`idempotency_key` (also honored via an `Idempotency-Key` header, same semantics) is
required on all mutating public-API calls — a programmatic caller retrying a timed-out
request must not create a duplicate transaction the way a chat message never could
(chat mutations are naturally deduplicated by `update_id`, per ARCHITECTURE §2; the
public API needs its own equivalent). Server stores recent idempotency keys per user
(short TTL in Redis, backed by a unique constraint) and returns the original response
on replay instead of creating a second row.

`requires_confirmation` / `confidence` surface the same confidence-threshold mechanic
from TDD §6 — an API caller submitting an ambiguous free-text `notes` field for AI
parsing (a future convenience, not MVP) would get back `requires_confirmation: true`
rather than the request silently failing or silently guessing.

**`POST /api/v1/analytics/ask`**

Request:
```json
{ "question": "How much did I spend on coffee this month?" }
```

Response `200`:
```json
{
  "answer": "You've spent Rp 412,000 on Coffee this month across 14 transactions.",
  "data": { "category": "Coffee", "period": "2026-07", "total_base": 412000, "transaction_count": 14 },
  "base_currency": "IDR"
}
```

This is the same conversational-analytics engine used in chat (PRD §5 use case 7) —
the public endpoint is a thin wrapper, not a separate implementation, so answers stay
consistent whether the question comes from Telegram or the API.

---

## 6. Common Conventions

**Error envelope** (all `4xx`/`5xx` on `/api/v1/*`):
```json
{ "error": { "code": "validation_error", "message": "amount_original must be positive", "field": "amount_original" } }
```

**Pagination** (list endpoints): cursor-based, not offset — `?limit=50&cursor=...`,
response includes `next_cursor: string | null`. Cursor-based avoids the classic
"page 2 skips/duplicates rows because new transactions were inserted" bug under
concurrent writes, which matters once a user is also actively chatting while their
dashboard (future) is open.

**Versioning:** URI-versioned (`/api/v1`), additive-only changes don't bump the
version (new optional fields, new endpoints); breaking changes get `/api/v2` with the
prior version kept alive for a deprecation window — decided in full only once there's
an actual external consumer to break.

**Rate limiting:** per-API-key token bucket, limits scaled by plan tier (ties into
`usage`/`plans` from Phase 4), returned via standard `X-RateLimit-Limit` /
`X-RateLimit-Remaining` / `X-RateLimit-Reset` headers.

**Auth for `/api/v1/*`:** API keys for server-to-server (Business tier integrations)
and JWT bearer tokens for a future first-party web dashboard — both resolve to the
same internal `user_id`/`organization_id` principal via one shared auth dependency, so
domain services never need to know which auth method was used.

---

## Next Phase

**Phase 6 — Folder Structure.** Will lay out the actual repository structure (Clean
Architecture per your spec: `api/`, `services/`, `domain/`, `repositories/`,
`workers/`, `models/`, `integrations/`, etc.) and map every component/table/endpoint
from Phases 3-5 onto a concrete file location, so Phase 7 (Infrastructure) and Phase
20 (code generation) have an unambiguous place to put things.

Waiting for your approval before proceeding.
