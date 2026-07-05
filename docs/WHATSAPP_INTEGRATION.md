# CashPilot — WhatsApp Integration

**Phase:** 11 of 20
**Status:** Draft for approval (v1.1 scope — not built in the MVP)
**Depends on:** [ARCHITECTURE.md](./ARCHITECTURE.md), [TDD.md](./TDD.md), [TELEGRAM_INTEGRATION.md](./TELEGRAM_INTEGRATION.md)
**Last updated:** 2026-07-06

Full comparison as originally requested, confirming (not re-litigating) the Cloud API
call already made in ARCHITECTURE.md §1/§5, plus the mechanics that have no Telegram
equivalent: the 24-hour session window and template messages.

---

## 1. WhatsApp Cloud API vs. Twilio — Full Comparison

| | WhatsApp Cloud API (direct, Meta) | Twilio WhatsApp API |
|---|---|---|
| **What it is** | Meta's own Graph API for WhatsApp Business | Twilio as a BSP (Business Solution Provider) reselling access to the same underlying Meta infrastructure |
| **Pricing** | Meta's own per-conversation/per-template rate, no middleman. Replies sent within 24h of a user's last message are free regardless of volume — and that's most of CashPilot's traffic (§3). | Meta's underlying rate **plus Twilio's own per-message markup** on top — strictly more expensive for identical traffic, since Twilio is a paid layer over the same Meta service, not an alternative to it |
| **Setup complexity** | Higher: Meta Business Manager, a verified WhatsApp Business Account (WABA), phone number registration, a System User + permanent access token, manual webhook subscription via the Graph API | Lower: Twilio's console/SDKs streamline WABA setup and offer an instant sandbox number for testing before any approval completes |
| **Rate limits** | Messaging tiers (250 → 1K → 10K → 100K → unlimited unique users/24h) that auto-scale based on **quality rating and volume** — not something you pay to unlock instantly | Same underlying Meta tiers apply (Twilio doesn't bypass them); Twilio's dashboard for monitoring this is more polished |
| **Verification** | Meta Business verification (identity docs, days-to-weeks) + per-template approval | Twilio expedites/streamlines much of this via its existing Meta relationship, but final approval is still Meta's call either way |
| **Production readiness** | Fully supported, no vendor markup, full control — more integration code to own (§4) | Mature, well-documented, but a second vendor in the incident-response path (an issue could originate from Twilio, Meta, or their interaction) |

**Recommendation: WhatsApp Cloud API, direct — confirming ARCHITECTURE.md §1/§5.**
CashPilot's traffic pattern is overwhelmingly *reactive* — a user texts an expense,
the bot replies — which falls inside the free 24-hour service window under Meta's own
pricing regardless of provider. Twilio's markup is a **recurring, volume-scaling
tax** on exactly that traffic, which moves in the wrong direction for a SaaS
targeting 10,000+ active users: the more successful the product is, the larger
Twilio's cut becomes, forever. The Cloud API's harder setup (WABA + Business
verification) is a **one-time integration cost**, not a recurring one — the more
economically sound trade for a product meant to scale, even though Twilio would
undeniably get a demo running faster on day one. Twilio would only be the better call
if there were a near-term need to unify SMS/WhatsApp/Voice under one vendor, or if
getting *something* running this week mattered more than unit economics at scale —
neither applies here, since this phase is explicitly v1.1, not a launch-blocking
demo.

---

## 2. The 24-Hour Session Window & Template Messages (no Telegram equivalent)

Once a user messages the bot, CashPilot can reply freely, in any format, for 24
hours from that user's **last** message. Outside that window, only pre-approved
**template messages** (categorized `Marketing`, `Utility`, or `Authentication`) can
reach the user — free-form text is rejected by the API entirely.

**What this actually constrains for CashPilot:**
- Every reactive flow (log an expense, get a confirmation, ask a clarifying
  question, split-bill selection) happens within the window by construction — the
  user just messaged, so the bot's reply is always inside it. **The core loop needs
  zero templates.**
- What *does* need a template: anything CashPilot might want to say **without** a
  recent inbound message — a "your Google connection was revoked, please reconnect"
  alert (AUTHENTICATION.md §4) if it's been quiet for a day, or Future features like
  monthly summaries/budget alerts. These are all **Utility** category (account/
  service-related), never Marketing — worth being deliberate about the category at
  submission time, since Marketing templates face stricter opt-in rules and higher
  per-message cost under Meta's model, and none of CashPilot's proactive messages are
  promotional.
- **Submit templates early, same timing principle as the Google OAuth verification**
  (AUTHENTICATION.md §4, GOOGLE_INTEGRATION.md §5): file the handful of Utility
  templates this product actually needs (connection-revoked alert, at minimum) as
  soon as the WABA exists, in parallel with building the feature that uses them —
  approval is typically fast (minutes to about a day) but can be rejected on
  wording, and a rejected/resubmitted template shouldn't be the thing blocking a
  proactive-alert feature from shipping.

---

## 3. Split-Bill on WhatsApp — Why It Can't Be a 1:1 Port of Telegram's Checklist

Telegram's inline keyboard supports independently toggleable buttons that get
**re-rendered in place** (`editMessageReplyMarkup`) after each tap — that's what
makes the ✅/⬜ multi-select checklist from TELEGRAM_INTEGRATION.md §6 work. WhatsApp's
interactive components (List Messages, Reply Buttons) don't support this: a button
tap **sends a reply and consumes the interactive message** — there's no equivalent
API to edit a previously sent interactive message's state after the fact, and Reply
Buttons cap out at 3 buttons with a 20-character label, too constrained for an
itemized receipt anyway.

**Consequence, not a gap:** WhatsApp's split-bill flow leans on the free-text
path ("I had the salmon and one beer") as primary, with an optional single-use List
Message showing the item list as a reference the user can glance at while typing —
this is exactly what TDD §0 assumption 6 already flagged when it called free-text
naming "the only option that will also work on WhatsApp later." This phase confirms
that forward-looking note rather than contradicting it; no other doc needs to change.

---

## 4. Integration Mechanics (parallel structure to Telegram, different specifics)

| Concern | Telegram | WhatsApp Cloud API |
|---|---|---|
| Inbound | Webhook, `secret_token` header | Webhook, `X-Hub-Signature-256` HMAC over the raw body (App Secret) — already scoped in API.md §3 |
| Verification handshake | None needed | One-time `GET` echoing `hub.challenge` (API.md §3) |
| Sending a message | `sendMessage` | `POST /{phone_number_id}/messages` |
| Media download | `getFile` → short-lived path → download with bot token | `GET /{media_id}` → short-lived URL → download with Bearer access token — same two-step shape, different auth mechanism |
| Dedup key | `update_id` | `messages[].id` from the webhook payload — same `webhook_events` table already supports this (`channel` enum already includes `whatsapp`, DATABASE.md), no schema change needed |

`integrations/whatsapp/client.py` and `webhook_parser.py` (FOLDER_STRUCTURE.md)
implement the same `messaging_client` domain interface Telegram's integration does —
this is the concrete payoff of that abstraction: `services/` code (intent
classification, transaction creation, split-bill) doesn't change at all when this
channel is added, only the adapter underneath it.

---

## Next Phase

**Phase 12 — OCR Pipeline.** Will detail the actual OCR provider integration code
shape: the Azure Document Intelligence request/response contract, the vision-LLM
fallback trigger logic, and the `ReceiptStructuringService` normalization layer that
makes both providers produce the same structured schema.

Waiting for your approval before proceeding.
