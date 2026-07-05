# CashPilot — Testing Strategy

**Phase:** 19 of 20
**Status:** Draft for approval
**Depends on:** [FOLDER_STRUCTURE.md](./FOLDER_STRUCTURE.md), [AI_ENGINE.md](./AI_ENGINE.md) §4
**Last updated:** 2026-07-06

Last design phase before Phase 20's incremental code generation — this is what that
code gets written against, not an afterthought bolted on once code exists.

---

## 1. Test Pyramid, Mapped to the Folder Structure

| Layer | Location | What it covers | Speed / cost |
|---|---|---|---|
| Unit | `tests/unit/` | `domain/` + `services/`, every external interface (`AIProvider`, `OCRProvider`, `FXProvider`, `SheetsClient`, repositories) faked | Fastest, no I/O — the bulk of the suite |
| Integration | `tests/integration/` | `repositories/` against a real ephemeral test Postgres (docker-compose test profile) | Slower — verifies actual constraints (e.g. `sheet_row_map`'s unique index), not an ORM mock's assumptions |
| E2E | `tests/e2e/` | A simulated webhook payload through the real FastAPI app + Celery tasks run in eager mode, external providers faked at the interface boundary | Slowest, but the only layer that proves Flows A/B/C (ARCHITECTURE.md) actually produce correct DB state + correct outbound message, with zero real third-party calls in CI |

---

## 2. What Must Have Coverage (not a blanket percentage target)

A coverage percentage target is a weak proxy here — these specific behaviors are
financial-correctness-critical and are named explicitly instead:

- **Split-bill pro-ration math** (TDD §6) — exact-cent correctness across rounding
  edge cases (e.g. tax that doesn't divide evenly across selected items).
- **Currency conversion snapshotting** (TDD §8) — a transaction's stored `fx_rate`/
  `amount_base` must never change when a user's base currency changes later.
- **Undo/edit/delete state transitions** (EXPENSE_PROCESSING.md, ARCHITECTURE.md
  Flow C) — every transition in the `pending_confirmation → active → voided` machine,
  including the 24-hour auto-expiry path.
- **Sync outbox idempotency** — replaying the same outbox row twice must not create
  a duplicate Sheet row (TDD §7's row-identity verification, exercised against a
  faked `SheetsClient` that can simulate a user having reordered rows).
- **Webhook dedup** — a replayed Telegram `update_id` / WhatsApp `messages[].id`
  must be a no-op the second time.
- **Merchant-mapping precedence** (EXPENSE_PROCESSING.md §3) — a user-corrected
  mapping must never be overridden by a subsequent AI suggestion.
- **Usage-limit boundary** (SUBSCRIPTION_ARCHITECTURE.md §2) — the exact 100th/101st
  transaction edge, not just "eventually blocks somewhere."

---

## 3. Golden-Dataset Regression for AI Extraction

A small, curated, version-controlled set of realistic messages ("Lunch 55k", "Paid
2.5m rent", deliberately ambiguous ones like "Coffee SGD 8.5") with expected
structured output, run against the **actual configured AI provider** — not a fake —
on a separate, slower CI job (scheduled/nightly, not on every PR, since it costs real
API calls and has inherent model-output variance). This is what catches a silent
prompt regression (AI_ENGINE.md §4's `schema_version` is what ties a golden example
to the prompt version it was validated against).

---

## 4. CI Gating

Matches DEPLOYMENT.md §3: unit + integration tests block every PR merge. E2E and the
golden-dataset job run on a schedule/on merge-to-main — real but not
every-PR-blocking, an explicit cost/speed trade-off rather than an oversight.

---

## Next Phase

**Phase 20 — Incremental code generation using small logical commits.** All 19
design phases are now complete and internally consistent (verified via the Phase 7
Fable review and its corrections, plus this batch's docs 12-19). This is the natural
point to run a second full-repo evaluation pass before code generation begins,
since Phase 20 will build directly on everything decided here.

Waiting for your approval before proceeding to code generation.
