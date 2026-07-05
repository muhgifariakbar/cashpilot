# CashPilot — Authentication

**Phase:** 8 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md), [TDD.md](./TDD.md), [ARCHITECTURE.md](./ARCHITECTURE.md), [DATABASE.md](./DATABASE.md), [API.md](./API.md)
**Last updated:** 2026-07-06

This fills in the mechanics that API.md's `/auth/google/*` routes and `.env.example`'s
`OAUTH_TOKEN_ENCRYPTION_KEY`/`JWT_SIGNING_KEY` deliberately left open — and directly
answers the security specifics the Phase 7 review flagged as named-but-not-designed
(key management, Google's verification timeline).

---

## 1. Three Identities, One Principal

CashPilot has no traditional "login" for its primary surface — chat. Three different
things resolve to the same internal `user_id`, and each needs its own trust
mechanism:

| Identity | Established by | Trust mechanism |
|---|---|---|
| Chat identity (Telegram/WhatsApp) | First message to the bot | Channel webhook signature verification (ARCHITECTURE.md §1) — there is no per-message user auth, the platform already vouches for who sent it |
| Browser (Google OAuth) | The one-time account-linking flow | A single-use, short-TTL link token (§2 below) |
| API caller (future) | Business-tier integration or web dashboard | JWT bearer token or API key (§6-7 below) |

All three resolve to the same `users.id` and are handled by one `AuthPrincipal`
concept in `backend/auth/` (FOLDER_STRUCTURE.md), so a domain service never needs to
know whether it's being invoked from a chat message, a browser callback, or a
programmatic API call.

---

## 2. Chat-First Onboarding: the Link-Token Handshake

The hard problem: the user's "account" starts life in a chat app, but Google OAuth
needs a browser. The bridge is a short-lived, single-use token.

```
User sends /connect (or first message ever, if not yet linked)
  1. Bot resolves telegram_user_id → users row. If none exists yet, create a minimal
     one now (id, telegram_user_id, no base_currency/google_connection yet) — this
     gives every subsequent message a stable user_id to attach to, even before
     Google is connected (see §3).
  2. Generate `link_token` (32-byte random, url-safe). Store in Redis:
     link_token → {user_id, chat_id, channel}, TTL 10 minutes, single-use.
  3. If a link_token already exists for this chat, invalidate it first — only one
     live link at a time, so an old bot message can't be replayed to restart a stale
     flow.
  4. Bot replies with: https://api.cashpilot.app/auth/google/login?token={link_token}

GET /auth/google/login?token={link_token}
  5. Look up link_token in Redis. Missing/expired → render a plain page: "This link
     expired — type /connect again." (Never a raw 401/404.)
  6. Generate a SEPARATE `oauth_state` (random, distinct from link_token) and store
     oauth_state → {user_id, chat_id, channel} in Redis, TTL 10 minutes. Delete the
     original link_token immediately (single-use, consumed).
  7. 302 redirect to Google's consent screen, `state={oauth_state}`, scopes per §4.

GET /auth/google/callback?code={code}&state={oauth_state}
  8. Look up oauth_state in Redis → resolve {user_id, chat_id, channel}; missing →
     error page (state expired or tampered — CSRF protection, not just plumbing).
  9. Exchange code for tokens (§4), fetch the Google account email.
  10. Update the users row (google-linked), encrypt+store tokens (§5), provision the
      spreadsheet (Phase 9), write google_connections.
  11. Delete oauth_state from Redis. Enqueue `notifications`: confirm success back in
      the ORIGINAL chat (not the browser — the browser tab just shows a static
      success page, since there's no web app to land in yet).
```

Using a distinct `oauth_state` instead of forwarding `link_token` straight through to
Google is deliberate: it keeps "which chat requested this" (`link_token`, consumed the
moment the browser flow starts) separate from "prove this callback matches the
redirect we issued" (`oauth_state`, Google's own CSRF contract) — collapsing them into
one token would work most of the time but makes replay/CSRF reasoning muddier.

---

## 3. Logging Works Before Google Is Connected

A user can log transactions in chat immediately — Postgres writes don't wait on
Google. `sync_outbox` rows for a not-yet-connected user simply stay `status=pending`
(not `failed`) until `google_connections` exists for them; the `sheets_sync` worker
checks connection status before attempting a Sheets API call and skips (rather than
retrying-to-dead-letter) if there's nothing to sync to yet. The moment onboarding
(§2) completes, a backlog flush processes every pending outbox row for that user in
order. This matches the "never need to open the app" promise literally from message
one, rather than gating the entire product behind finishing an OAuth flow first.

---

## 4. Google OAuth Mechanics

**Scopes: `drive.file` + `spreadsheets`, not full Drive access.** `drive.file` grants
access only to files the app itself creates (or the user explicitly opens with it) —
not the user's whole Drive. Combined with `spreadsheets` (read/write to the specific
spreadsheet), this is the least-privilege pair that still lets CashPilot create the
tracker spreadsheet, have it show up in the user's own Drive, and read/write to it
going forward.

**Verification timeline — this needs to start early, not before launch.** Google
classifies `drive.file` and `spreadsheets` as **sensitive** scopes (not the stricter
**restricted** tier, which would require an annual third-party CASA security
assessment). Sensitive-scope verification is a standard OAuth consent screen review —
typically on the order of days to a couple of weeks, but only if the submission is
in Google's queue early. Practically: an unverified app can be used by up to 100 test
users, which is exactly the PRD's initial target — so **submit for verification as
soon as the OAuth consent screen and a working demo exist, in parallel with Phase 9+
development**, not after the 100-user cap is already a blocker. This is a concrete
answer to "isn't on any timeline" — the timeline is: submit at start of Phase 9, not
at the end of Phase 18.

**Token refresh: lazy, not a scheduled job.** Google access tokens expire in ~1 hour.
Rather than a proactive refresh queue for every connected user, refresh happens
on-demand: before a Sheets/Drive call, if `expires_at` is within 5 minutes, refresh
first; if a call still comes back `401`, refresh once and retry. Simpler than a
background refresh scheduler, and correct at any user count since it's per-call, not
per-population.

**Revocation:** a `refresh_token` can die outside the app (user revokes access in
their Google Account settings). The first API call that fails with `invalid_grant`
marks `google_connections.status = revoked`, stops further sync attempts for that
user (outbox rows go back to `pending`, same as §3), and triggers a chat message
asking them to `/connect` again.

---

## 5. Token Encryption at Rest

`oauth_tokens.access_token_encrypted`/`refresh_token_encrypted` use **Fernet**
symmetric encryption (from the `cryptography` package already in `requirements.txt`),
keyed by `OAUTH_TOKEN_ENCRYPTION_KEY` from the environment/hosting platform's secret
store — never hardcoded, never committed.

This is a deliberately simpler answer than full envelope encryption via a cloud KMS
(AWS KMS/GCP KMS), named explicitly so it doesn't read as an oversight: a single
application-level symmetric key is the right amount of machinery for the current
scale, and key rotation is a manual, documented procedure (Phase 18 runbook: decrypt
with the old key, re-encrypt with the new one, in a single maintenance job). **Upgrade
trigger, not "someday":** move to KMS-backed envelope encryption before either (a) a
compliance audit (SOC 2, etc.) requires demonstrable key-management controls, or (b)
the number of users holding real financial-adjacent OAuth grants makes a single
static key an unacceptable blast radius on its own — whichever comes first.

---

## 6. JWT (Future Web Dashboard)

Short-lived access tokens (~15-30 min) + rotating refresh tokens, signed **HS256**
with `JWT_SIGNING_KEY`. HS256 (symmetric) is the right choice while there's one
service verifying its own tokens; if the API is ever split so multiple services need
to verify tokens without holding the signing secret, that's the trigger to move to
RS256 (asymmetric — verify with a public key, sign with a private one). Not needed
now; naming it so the migration path is obvious later.

---

## 7. API Keys (Business Tier, `/api/v1`)

New table, additive to Phase 4's schema (doesn't change anything already approved):

### `api_keys`
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users, nullable | individual Business-tier key |
| organization_id | uuid FK → organizations, nullable | org-scoped key |
| key_hash | text | SHA-256 of the actual key — the plaintext key is shown once at creation and never stored |
| key_prefix | text | e.g. `cp_live_a1b2c3d4` — enough to let a user identify a key in a list without re-exposing the secret |
| name | text | user-given label, e.g. "Zapier integration" |
| status | enum(`active`,`revoked`) | |
| last_used_at | timestamptz, nullable | |
| created_at / revoked_at | timestamptz | |

A request's `Authorization: Bearer cp_live_...` is hashed and looked up by
`key_hash` (never a reverse-decrypt — one-way hash is sufficient since the app never
needs the plaintext back). Rate limits (API.md §6) key off `user_id`/
`organization_id` resolved this way, scaled by `plans`.

---

## 8. What's Deliberately Not Covered Here

- **Conversation-state TTL loss** (a low-confidence confirmation expiring in Redis
  before the user replies, silently dropping the pending transaction) is a real gap,
  but it's a chat-pipeline reliability question, not an authentication one — it
  belongs in Phase 14 (Expense Processing), flagged here so it isn't lost.
- **KMS-based envelope encryption** — named in §5 as the upgrade path, not built now.
- **Full CI/CD-integrated secret rotation** — Phase 18.

---

## Next Phase

**Phase 9 — Google Integration.** Will detail spreadsheet provisioning itself: the
exact Sheets/Drive API calls to create "AI Financial Tracker" with its six worksheets
(Expenses, Income, Transfers, Categories, Settings, Merchants — reconciled against
Decision A's unified `transactions` table), header rows matching the PRD's column
list, and where the OAuth verification submission (§4) actually gets filed.

Waiting for your approval before proceeding.
