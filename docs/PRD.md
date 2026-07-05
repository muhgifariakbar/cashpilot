# CashPilot — Product Requirement Document (PRD)

**Phase:** 1 of 20
**Status:** Draft for approval
**Owner:** Founding engineering (you + Claude Code)
**Last updated:** 2026-07-05

---

## 1. Executive Summary

CashPilot is a conversational AI financial assistant. Users record, edit, search, and
analyze their income and expenses entirely through chat (Telegram first, WhatsApp
next) — no app to open, no forms to fill. The AI parses free-text messages, receipt
photos, and (later) voice notes into structured financial transactions, stores them in
PostgreSQL as the system of record, and mirrors them into a Google Sheet the user owns,
which serves as their reporting/analytics surface (pivot tables, charts, Looker
Studio).

The product is designed from day one to be a multi-tenant SaaS: stateless services,
queue-based sync, pluggable AI/OCR/FX providers, and a subscription model — while
staying deliberately small in scope for the MVP so it can be validated with real users
before investing in scale-only features.

---

## 2. Problem Statement

Manual expense tracking fails for the same reason every year: the friction of opening
an app and filling a form is higher than most people's willingness to log a $3 coffee.
Existing tools (Mint, YNAB, Money Lover, spreadsheets) all require the user to context-
switch into "accounting mode." Bank-linked auto-trackers (Open Banking apps) solve
friction but fail hard outside markets with mature open banking, fail for cash
transactions, and give users no room to add missing context (who, why, category
correction).

**Insight:** People already live inside chat apps. If recording a transaction is as
easy as texting a friend "lunch 55k," the compliance rate goes up dramatically. If the
AI also does the categorization and merchant learning, upkeep effort trends toward
zero over time.

---

## 3. Goals

1. Let a user fully manage their financial records (create, edit, delete, query) via
   natural-language chat, with no app UI required for the core loop.
2. Achieve high extraction accuracy from unstructured input (text, receipt images,
   PDFs) without forcing rigid syntax.
3. Give users a familiar, ownable reporting surface (their own Google Sheet) instead
   of locking data into a proprietary dashboard.
4. Make the backend a real system of record (PostgreSQL) so analytics, undo, audit,
   and future features (budgets, bank sync) don't depend on spreadsheet fragility.
5. Architect for SaaS from the start: multi-tenant data model, subscription tiers,
   usage metering — without over-building before there are paying users.

### Non-Goals (explicitly out of scope for the product, not just MVP)

- Building a native mobile or web dashboard as the primary interface (chat is
  primary; a web view is a future companion, not a replacement).
- Being a budgeting/coaching app with push notifications and gamification.
- Direct bank account linking / Open Banking in the near term (listed under Future
  Features; not a v1 bet).
- Building our own BI/chart engine — Google Sheets + Looker Studio covers this.

---

## 4. Target Users & Personas

**Primary persona — "Rani," 28, freelance designer, Jakarta.**
Multiple income streams (freelance, occasional dividends), spends across cash, QRIS,
and cards, in IDR with occasional foreign currency (SGD trips, USD subscriptions).
Has tried Notion and spreadsheets and abandoned both within two weeks because logging
is a chore. Lives in WhatsApp/Telegram all day.

**Secondary persona — "Dimas," 34, small business owner.**
Wants to see monthly category trends and doesn't care about a fancy app — he wants a
spreadsheet his bookkeeper can also open. Eventually wants a shared workspace with his
partner (Business tier).

**Tertiary persona — "Early adopter power user."**
Technical, multi-currency (digital nomad or frequent traveler), wants receipt OCR and
merchant learning to work reliably, will tolerate rough edges in exchange for not
having to type anything twice.

---

## 5. Core Use Cases (User Stories)

1. As a user, I message my bot "Lunch 55k" and it silently logs an Rp 55,000 expense
   under Food, no reply spam beyond a short confirmation.
2. As a user, I send a photo of a restaurant receipt and the bot extracts merchant,
   total, date, and category, asking me to confirm only if confidence is low.
3. As a user splitting a bill with friends, I send a photo of the shared receipt and
   the bot lists the items it detected so I can tap/select the ones that were mine —
   or just type it out ("I had the salmon and one beer"). The bot pro-rates PPN/tax,
   service charge, and any other bill-level fee proportionally across my selected
   items, and logs only **my share** as my expense (not the table's full total).
4. As a user on a foreign trip, every amount I enter in a foreign currency (an
   explicit code like SGD/USD/JPY, or a recognizable symbol) is automatically
   converted to my base currency using that day's exchange rate — whether it's one
   coffee or a week of trip expenses — so I never do the math myself, and I can still
   ask "how much did I spend on my Japan trip?" and get an answer in my base currency.
5. As a user, I say "change yesterday's coffee to 45k" and the record updates in both
   Postgres and my Google Sheet, with no duplicate rows.
6. As a user, once I've told the bot "FamilyMart is Grocery," every future FamilyMart
   transaction is auto-categorized as Grocery without me repeating myself.
7. As a user, I ask "how much did I spend on coffee this month?" and get a
   conversational answer computed from Postgres, not from re-reading the sheet.
8. As a user, I open my Google Sheet whenever I want deeper analysis, build a pivot
   table or feed it into Looker Studio — the AI never needs to build me a dashboard.
9. As a user, I connect Google once during onboarding and a spreadsheet is created for
   me automatically, pre-structured with the right tabs.
10. As a new user with no history, I can create/rename/merge categories and the system
    preserves historical integrity (renaming a category doesn't orphan old rows).

---

## 6. Input Methods (Product Requirements)

| Method | MVP? | Requirement |
|---|---|---|
| Free text | Yes | Parse natural language in ID/EN mixed usage ("Grab 78k", "Paid 2.5m rent"), support shorthand (`k`, `m`), implicit currency defaulting to user's base currency. |
| Receipt image | Yes | OCR + LLM structuring; ask for confirmation below a confidence threshold rather than silently guessing. Line-item detection (item name + price) is required, not optional, so the split-bill flow below has something to select from. |
| Receipt PDF | Yes (Phase 2 of MVP, not launch-day-1) | Same OCR pipeline as an image — the OCR provider accepts PDF input directly, no separate conversion step (OCR_PIPELINE.md §1). |
| Voice message | Future | Transcribe via Whisper-class STT, then reuse the text pipeline. Explicitly deferred — see §11. |

Chat-based editing commands (see §7) are a first-class MVP requirement, not a nice-to-have — without them, a wrong OCR read or typo becomes unfixable without touching a database directly, which breaks the "never open the app" promise.

**Split-bill on a shared receipt** (see §5, use case 3): triggers only on an
**explicit split signal** — a caption/command accompanying the receipt (e.g. "split
this", "split with friends") — never automatically just because a receipt happens to
have multiple line items. A receipt sent with no such signal goes through the normal
single-total confidence-gated confirmation (§ use case 2), same as any other receipt;
otherwise every solo dinner with more than one menu item would get interrupted with an
item checklist it doesn't need. Once triggered: OCR extracts line items, subtotal, tax
(PPN), and service charge; the bot presents the item list and lets the user either
(a) select which items were theirs via a quick reply/inline-keyboard list, or (b) name
the items in plain text. The system then:

1. Sums the price of the user's selected items.
2. Pro-rates tax and service charge onto that sum using the same rate the whole bill
   was charged at (`user_subtotal / bill_subtotal × tax`, and same for service charge),
   rather than asking the user to compute their own share.
3. Logs only that pro-rated total as the user's expense — the rest of the receipt is
   not recorded as the user's spending.

This only requires the *paying/scanning* user to have a CashPilot account — their
friends are free-text labels on the receipt, not users of the system. Whether we also
need to track "who owes me how much" (a Splitwise-style debt ledger) is an open scope
question — see §15.

---

## 7. Chat Command Requirements

Minimum command set for MVP:

- Correction: "change yesterday's coffee to 45k", "move Starbucks to Food instead of
  Coffee", "change this expense to USD"
- Deletion: "delete my last expense", "delete duplicate expense"
- Undo: single-step "undo" for the most recent mutation
- Settings: "change my base currency to SGD"
- Category management: "rename Groceries to Household", "merge Coffee into Food"

Every mutation must be reflected in Postgres first (source of truth), then queued for
Google Sheets sync — never the reverse.

---

## 8. Merchant Learning & Categorization

- First occurrence of a merchant: AI proposes a category; if confidence is low, asks
  the user.
- Any user correction creates/updates a **merchant → category mapping** scoped to that
  user (not global — one user's "Starbucks = Food" shouldn't override another's
  "Starbucks = Coffee").
- Mappings always take precedence over fresh AI classification for known merchants.
- Categories are user-editable (create/rename/merge/delete) without breaking
  historical rows — renaming/merging repoints references, it does not delete history.

---

## 9. Multi-Currency Requirements

- Every transaction stores original amount, original currency, exchange rate, base
  currency, and converted (base) amount — never only the converted value.
- Base currency is configurable per user, changeable at any time (does not
  retroactively re-convert historical rows).
- All ISO-4217 currencies supported for input; FX provider is an abstraction (decided
  in the TDD, not this PRD).

---

## 10. Reporting Philosophy

CashPilot intentionally does **not** build in-app dashboards or charts. Google Sheets
is the reporting layer because:

- Users already trust and know how to manipulate spreadsheets.
- Pivot tables / Looker Studio cover 95% of "show me a chart" requests for free.
- It avoids building and maintaining a charting product — a full-time job on its own —
  while the core bet (conversational bookkeeping) is unproven.

The AI still answers analytical questions conversationally (§5, use case 6), but those
answers are computed by querying Postgres directly, not by reading the spreadsheet.

---

## 11. Phased Feature Scope

### MVP (v1 — validate the core loop)
- Telegram bot (see recommendation below)
- Free-text expense/income/transfer parsing
- Receipt image OCR
- Split-bill on shared receipts (item selection/typing + pro-rated tax/service charge)
  — promoted from v1.1 to MVP: it's a small data-model add (`is_split_bill` flag +
  `original_bill_total` reference on the transaction row), not a re-architecture, and
  it's core to the "eating out with friends" scenario this product is meant for. Only
  triggers on an **explicit split signal** from the user (a caption/command on the
  receipt, e.g. "split this") — a solo receipt with no such signal goes through the
  normal single-total confirmation flow, it does not get an item checklist by default.
- Google OAuth + auto-provisioned Google Sheet
- Postgres source of truth + queued Sheets sync
- Merchant learning, editable categories
- Multi-currency with pluggable FX provider
- Core chat commands: edit, delete, undo, category rename/merge, base currency change
- Conversational analytics (spend queries) against Postgres

### v1.1 (fast-follow)
- Receipt PDF support
- WhatsApp channel (via Cloud API — see recommendation below)
- CSV export
- Confidence-based confirmation flow refinements

### Future (architected for, not built now)
- Voice message input (Whisper transcription)
- Budget alerts, recurring expenses/income, savings goals
- Bank/Open Banking sync, credit card sync
- Family/shared workspaces, Business tier admin & RBAC
- Debt/settlement ledger ("who owes whom") if split-bill grows beyond
  self-tracking-only — see open question in §15
- Public API access
- Mobile/web app, offline mode
- Tax reports, accounting exports

**Recommendation on messaging channel order:** build Telegram first, WhatsApp second.
Telegram's Bot API is free, has no business-verification process, supports webhooks
natively, and lets us reach a working MVP in days. WhatsApp (via Cloud API, not
Twilio — cheaper at scale and official) requires Meta Business verification, template-
message approval for anything outside a 24-hour session window, and per-conversation
pricing — worth it once there's a validated user base, not before. This is a product
sequencing call, not a technical one, and it directly affects how fast we can get to
real user feedback.

---

## 12. Subscription Tiers (design now, implement later)

| Tier | Limits / Features |
|---|---|
| Free | 100 transactions/month, core chat recording, 1 Google Sheet |
| Pro | Unlimited transactions, receipt OCR, AI summaries, CSV export, budget alerts |
| Business | Everything in Pro + shared workspace, team roles, admin controls, API access |

No payment processing in v1. The data model (Plans, Subscriptions, Usage) is designed
up front so metering/enforcement can be turned on without a schema migration later.

---

## 13. Success Metrics

**Activation:** % of new users who log ≥1 transaction within 24 hours of connecting
Google.
**Retention/habit:** median transactions logged per active user per week, 4-week
retention of "still messaging the bot."
**Friction:** % of messages requiring a manual correction command (edit/undo) — a
proxy for extraction accuracy; should trend down as merchant learning accumulates.
**OCR quality:** % of receipts requiring user confirmation vs. auto-accepted.
**SaaS readiness:** % of Free-tier users hitting the 100-transaction cap (signals Pro
pricing viability).

---

## 14. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| LLM misparses ambiguous shorthand ("2.5m" = million vs meters) | Confidence scoring + confirmation prompts below threshold; user corrections feed merchant/category learning. |
| Google Sheets sync drift (duplicate/missing rows) | Postgres-authoritative row-ID mapping table; sync is queued, idempotent, and retried — detailed in TDD. |
| WhatsApp Cloud API verification delays | Sequence Telegram first so the product is live and testable regardless of Meta's review timeline. |
| OCR provider cost/quality variance | Provider abstraction layer decided in Phase 12; swappable without business-logic changes. |
| Users distrust an AI touching "their money data" | Google Sheet ownership (their Drive, their spreadsheet ID only) is a deliberate trust mechanism, not just an analytics choice. |

---

## 15. Open Questions for You

1. **Base currency default:** should new users be prompted for base currency at
   onboarding, or default by locale/language of first message?
2. **Confirmation UX:** for low-confidence OCR/parses, should the bot ask a yes/no
   question, or present 2–3 candidate interpretations to pick from?
3. **Undo scope:** single-level undo (MVP) is proposed — is a longer undo history a
   v1 requirement or fine to defer?
4. **Multi-user household (e.g., couples sharing expenses):** is this in v1.1 scope or
   strictly Future/Business-tier?
5. **Split-bill depth:** is logging only *your own* pro-rated share of a shared
   receipt (self-tracking only) sufficient, or do you need CashPilot to also remember
   "who owes me how much" per friend (a debt ledger) — the latter is a meaningfully
   bigger feature (it implies naming/tracking recurring "friends" and settlement
   status) and is proposed as Future rather than v1.1 unless you tell me otherwise.
6. **Split-bill item selection UX:** for the "select which items were yours" flow, is
   a Telegram inline-keyboard checklist (tap to toggle items) acceptable, or do you
   want free-text-only ("I had the salmon and one beer") to keep the bot's first
   version simpler?

---

## Next Phase

**Phase 2 — Technical Design Document (TDD).** Will translate these product
requirements into concrete technical decisions: AI/OCR/FX provider trade-offs and
recommendations, sync architecture, confidence-threshold mechanics, and how the
Postgres ↔ Sheets row-mapping guarantees no duplicates.

Waiting for your approval (or edits) on this PRD before proceeding.
