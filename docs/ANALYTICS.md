# CashPilot — Analytics

**Phase:** 16 of 20
**Status:** Draft for approval
**Depends on:** [PRD.md](./PRD.md) §10, [API.md](./API.md) §5, [DATABASE.md](./DATABASE.md)
**Last updated:** 2026-07-06

---

## 1. Templates, Not LLM-Generated SQL — a Deliberate Safety Stance

The LLM's job in `analytics_service.py` is to map a natural-language question to
**(a) which of a small set of parameterized query templates applies**, and **(b)
extract that template's parameters** (category, date range, merchant, threshold) — it
never generates raw SQL itself. This isn't just a style preference: an
LLM-generated-SQL approach reopens SQL-injection-shaped risk (a cleverly worded
question becoming an unintended query) and is far more likely to silently produce a
plausible-looking but wrong aggregation than a fixed, tested template ever is. A
wrong number in a financial assistant is a worse failure than a "sorry, I couldn't
find a way to answer that" fallback.

## 2. MVP Template Set (mapped to PRD §10's example questions)

| Template | Parameters | Example question |
|---|---|---|
| `spend_by_category` | category, period | "How much did I spend on coffee this month?" |
| `spend_by_merchant` | merchant, period | "How much have I spent at Starbucks?" |
| `spend_comparison` | period_a, period_b | "Compare spending with last month" |
| `transactions_above_threshold` | amount, period | "Show all expenses above Rp500k" |
| `category_trend` | period | "Which category increased the most?" |
| `period_summary` | period | "Summarize June in three bullet points" |

Each template is a fixed, parameterized query against `transactions` filtered to
`status = 'active'` (EXPENSE_PROCESSING.md's `pending_confirmation` rows are
automatically excluded, same as everywhere else) **and, by default,
`transaction_type != 'transfer'`.** A transfer (PRD's "Transferred 500k to John") is
money moving, not consumption — counting it as spend would inflate every
`spend_by_category`/`period_summary` answer by whatever a user moved between their
own accounts or lent to a friend that month. Transfers are still fully recorded and
visible in their own Sheets tab (GOOGLE_INTEGRATION.md §2); they're just excluded
from spend aggregates unless a question explicitly asks about transfers by name
("how much have I transferred this month?" is its own minor template, not covered
above but trivial to add — named here so the exclusion rule is explicit rather than
an accidental side effect of which templates happen to exist).

**Period boundaries use the user's own `timezone`** (already a `users` column,
DATABASE.md), not UTC or server time. "This month" means the calendar month in the
user's local time — a message sent at 11pm local on the 30th must land in that
month's total even if it's already past midnight UTC, since the user's own sense of
"this month" is what conversational analytics is answering to.

A question that doesn't map cleanly to any template gets an honest "I'm not sure how
to answer that yet — try asking about a category, merchant, or time period" rather
than a forced, possibly wrong, best-effort guess.

## 3. "My Japan Trip" — an Honest Limitation, Not a Magic Feature

There is no first-class "trip" entity in the schema. A question like this resolves
by matching `location`/`country`/`city`/`notes` against the mentioned place, over
whatever date range the LLM can infer or the user supplies. **If the underlying
transactions were never tagged with location data** (the user didn't mention "Japan"
in any message, and OCR didn't extract a location from a receipt), the query
legitimately has nothing to match — the honest response is to ask the user for a
date range instead of pretending a trip-detection feature exists. This is named
explicitly so it doesn't read as a promised capability the data can't actually back.

## 4. Answer Generation Sees Aggregates, Not Raw Rows

`conversational_answer.py` takes `query_builder`'s **numeric result** (a total, a
count, a delta) and hands only that to the frontier-tier LLM to phrase into a
sentence — never the underlying transaction line items. This is both a data-
minimization choice (the model doesn't need to see every coffee purchase to report
their sum) and a cost one (a handful of numbers is far cheaper in tokens than
dumping a month of transactions into every analytics answer).

## 5. One Engine, Two Entry Points

Chat's `analytics_question` intent and `POST /api/v1/analytics/ask` (API.md §5) call
the identical `analytics_service`. There is no separate implementation to keep in
sync — a bug fix or new template benefits both surfaces at once.

## 6. Indexing

The templates above are fully served by the indexes already defined in DATABASE.md
(`(user_id, transaction_date desc)`, `(user_id, category_id)`, `(user_id,
merchant_id)`) — no additional indexes anticipated for this query set at MVP scale.

---

## Next Phase

**Phase 17 — Subscription Architecture.** Will detail usage-increment mechanics, the
exact enforcement boundary for the Free tier's 100-transaction cap, and how
"upgrading" works as a manual/support-driven stopgap before real billing exists.

Waiting for your approval before proceeding.
