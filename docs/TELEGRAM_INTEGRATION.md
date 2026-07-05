# CashPilot — Telegram Integration

**Phase:** 10 of 20
**Status:** Draft for approval
**Depends on:** [ARCHITECTURE.md](./ARCHITECTURE.md), [TDD.md](./TDD.md), [AUTHENTICATION.md](./AUTHENTICATION.md)
**Last updated:** 2026-07-06

Fills in the Telegram-specific plumbing that ARCHITECTURE.md's flows referenced but
didn't detail: webhook registration, command set, file downloads, and — the one
genuinely Telegram-specific design problem — inline keyboards for the split-bill
checklist.

---

## 1. Bot Setup

One-time, manual, via @BotFather: create the bot, get `TELEGRAM_BOT_TOKEN`, set a
description/about text and a bot profile photo. Two things worth deciding now:

- **Privacy mode: off**, via `/setprivacy` with BotFather. Default privacy mode only
  delivers messages that start with `/` or mention the bot in group chats — since
  CashPilot's whole premise is free-text ("Lunch 55k"), and the primary use is 1:1
  chat anyway (group/shared expenses are Future scope per PRD), privacy mode is
  irrelevant for DMs but must be off if group use is ever added later.
- **Command menu** registered via `setMyCommands` (§4) so commands are discoverable
  in the Telegram client's `/` autocomplete — this is a UI nicety, not how the bot
  actually understands input (free text never needs a `/` prefix).

---

## 2. Webhook Registration

A one-time (or redeploy-triggered, if the URL/secret changes) idempotent call, not
something that runs per-request:

```
POST https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setWebhook
  url: https://api.cashpilot.app/webhooks/telegram/{TELEGRAM_WEBHOOK_SECRET_PATH_TOKEN}
  secret_token: {TELEGRAM_WEBHOOK_SECRET_HEADER}
  allowed_updates: ["message", "callback_query"]
```

`allowed_updates` is deliberately narrow — excluding `edited_message`,
`channel_post`, `poll`, etc. means Telegram never sends update types the bot has no
handler for, rather than the webhook silently ignoring them. **`edited_message` is
excluded on purpose**: if a user edits a previously sent "Lunch 55k" message,
CashPilot does not treat that as a mutation trigger — the explicit chat commands
(`change yesterday's coffee to 45k`, `undo`) are the supported correction path, and
inferring intent from a silently-edited message would need its own confidence/
confirmation model for very little product value.

This registration call lives in `scripts/` (per FOLDER_STRUCTURE.md) and is run as
part of the Phase 18 deploy step whenever the webhook URL or secret changes — not
baked into `api/main.py` startup, since re-registering on every process boot is
unnecessary API traffic against Telegram for a value that essentially never changes.

---

## 3. Update Types Handled

| Update type | Handling |
|---|---|
| `message.text` | → `ai_extraction` (Flow A / edit / undo / analytics, per intent classification) |
| `message.photo` | highest-resolution `PhotoSize` (last array element) → `ocr_processing` (Flow B) |
| `message.document` (PDF) | v1.1, per PRD §6 — same `ocr_processing` path, same `prebuilt-receipt` call, passing the PDF directly (OCR_PIPELINE.md §1 — Document Intelligence accepts PDF input natively, no separate PDF→image/text conversion step) |
| `callback_query` | inline-keyboard button tap → split-bill item toggle (§6) or confirmation yes/no |
| everything else | not in `allowed_updates` — never delivered |

---

## 4. Command Set

Registered via `setMyCommands`, but every one of these is a thin trigger into logic
that also works from plain text — commands exist for discoverability, not because
the bot requires them:

| Command | Behavior |
|---|---|
| `/start` | First contact. If not yet linked (AUTHENTICATION.md §2), immediately runs the same flow as `/connect`. |
| `/connect` | (Re)generates a `link_token`, sends the Google OAuth link. |
| `/help` | Short usage examples (a few from PRD §5), not a full manual — matches the product's "no manual needed" premise. |
| `/undo` | Equivalent to typing "undo" — a discoverable shortcut for the one command users most want fast access to. |

Nothing else is registered as a slash command. Category management, currency
changes, edits — all PRD §7 commands — are deliberately plain text only, since
turning every capability into a `/command` would contradict the product's core bet
that natural language is the primary interface.

---

## 5. File Handling (Receipt Photos/PDFs)

```
1. message.photo[-1].file_id  (or message.document.file_id for a PDF)
2. GET https://api.telegram.org/bot{token}/getFile?file_id={file_id}
     → returns file_path
3. Download from https://api.telegram.org/file/bot{token}/{file_path}
4. Upload the bytes to object storage (ARCHITECTURE.md §1) → receipt_url
```

Telegram file links are short-lived and require the bot token in the URL itself —
downloaded once into CashPilot's own object storage immediately (step 4), never
re-fetched from Telegram later or referenced by a Telegram URL in `receipt_url`.

---

## 6. Inline Keyboards for Split-Bill (the one Telegram-specific design problem)

Triggered only per TDD §6's explicit-signal fix — not on every itemized receipt.

**Callback data:** `split:{ocr_result_id}:{item_index}` per item button, plus
`split:{ocr_result_id}:done` and `split:{ocr_result_id}:all` ("this was all mine" —
a one-tap shortcut for the common case of a 2-item receipt split 50/50 or similar).
`ocr_result_id` (uuid, 36 chars) comfortably fits Telegram's 64-byte `callback_data`
limit alongside the short prefix/suffix — no separate short-code lookup table
needed.

**Toggle rendering:** each button label is prefixed `✅` (selected) or `⬜`
(unselected) — e.g. `⬜ Salmon — Rp 120,000`. A tap:
1. API Service receives the `callback_query`, calls `answerCallbackQuery`
   **synchronously, immediately** (empty ack) — this is a Telegram-specific
   requirement distinct from the rest of the architecture's enqueue-and-ack pattern:
   `answerCallbackQuery` only stops the tapping button's loading spinner in the
   client, it carries no business meaning, so it's cheap and safe to do inline
   rather than enqueueing it.
2. The actual toggle (flip that item's selected state in the Redis conversation
   state from TDD §10) and the resulting `editMessageReplyMarkup` call (re-rendering
   the keyboard with updated ✅/⬜ prefixes) happen in the enqueued `ai_extraction`
   task, same as any other split-bill interaction step.

**Finalization:** tapping `done` (or sending a free-text item list instead of
tapping at all — both paths are always available, per TDD §0 assumption 6) triggers
`SplitBillService` exactly as described in TDD §6/ARCHITECTURE.md Flow B.

**Size guard:** if OCR detects more line items than fit a usable inline keyboard
(cap at 20 buttons), skip the checklist entirely and fall back to free-text-only
selection for that receipt — a 25-button grid in a chat client is unusable, and
typing "I had the salmon and the second beer" scales fine regardless of receipt
size.

---

## 7. Message Formatting Conventions

- **`parse_mode: HTML`**, not MarkdownV2 — MarkdownV2 requires escaping `.`, `-`,
  `(`, `)` and more, all of which appear constantly in currency amounts and dates;
  HTML only needs `<`, `>`, `&` escaped, which is simpler and less error-prone when
  every message is templated with dynamic amounts/merchant names.
- **Length**: replies stay to 1-2 short lines for the core loop (PRD use case 1:
  "no reply spam beyond a short confirmation") — e.g. `✅ <b>Rp 245,000</b> —
  <i>Sushi Tei</i> (Restaurant)`. Longer content (analytics summaries, `/help`) is
  the deliberate exception, not the default.
- **Confidence-gated confirmations** (TDD §6) are visually distinct from success
  acks — a leading `❓` and an explicit "yes/no"-style inline keyboard, vs. a
  leading `✅` and no keyboard at all for a silently-committed transaction.
- **Errors/ambiguity** (e.g. "which coffee did you mean?" disambiguation from
  ARCHITECTURE.md Flow C) use a leading `⚠️` and, where the ambiguity is a short
  list (a handful of candidate transactions), an inline keyboard to pick one rather
  than asking the user to retype something more specific.
- **Money formatting** is one shared function (`domain/value_objects/money.py`,
  FOLDER_STRUCTURE.md) used by every template — thousands separators and currency
  symbol/code placement follow the transaction's own currency, not the user's
  locale, so `amount_original` and `amount_base` are never inconsistently formatted
  against each other in the same message.

---

## 8. Rate Limits

Telegram enforces roughly 1 message/second per chat and ~30/second bot-wide. The
`notifications` worker (TDD §9) respects per-chat pacing with a small per-`chat_id`
token bucket in Redis, and on a `429` response reads Telegram's own `retry_after`
value from the response body rather than guessing a backoff — this matters most
during the AUTHENTICATION.md §3 backlog-flush-triggered burst of Sheets syncs, though
note that flush only generates Sheets API calls, not additional chat messages, so
per-chat message bursts stay rare in practice; the pacing exists as a guardrail, not
because it's expected to trigger often.

---

## Next Phase

**Phase 11 — WhatsApp Integration.** Will compare WhatsApp Cloud API vs. Twilio in
full (pricing, verification, rate limits, production readiness — as originally
asked), confirm the Cloud API recommendation from ARCHITECTURE.md/PRD.md, and detail
the template-message constraints that don't exist on Telegram (24-hour session
window, pre-approved templates for anything outside it).

Waiting for your approval before proceeding.
