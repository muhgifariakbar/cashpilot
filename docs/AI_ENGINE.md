# CashPilot — AI Engine

**Phase:** 13 of 20
**Status:** Draft for approval
**Depends on:** [TDD.md](./TDD.md) §2, [OCR_PIPELINE.md](./OCR_PIPELINE.md)
**Last updated:** 2026-07-06

---

## 1. `AIProvider` Interface — Concrete Contract

Four methods (FOLDER_STRUCTURE.md `domain/interfaces/ai_provider.py`), each using the
provider's **native structured-output/tool-calling mode**, not free-text parsed as
JSON after the fact — every major provider (OpenAI-compatible, Anthropic, Gemini)
supports schema-constrained output, and relying on it means a malformed response is
the provider's problem to avoid, not a regex CashPilot has to write:

```
extract(text, schema) -> StructuredExtraction        # fast tier
classify_intent(text) -> Intent                       # fast tier
validate_ocr(raw_ocr, image) -> StructuredReceipt     # frontier/vision tier
answer_analytics(question, aggregate_data) -> str      # frontier tier
```

Every response is validated against its Pydantic schema before being trusted. **A
schema-validation failure is itself a low-confidence signal**, not a crash — it
routes into the exact same confirmation flow as a genuinely low-confidence
extraction (TDD §6), rather than needing its own error path.

---

## 2. Provider Routing — Config, Not Code

Task type → provider/model is a config table (`core/config.py`), not a hardcoded
branch:

```
intent_classification: kimi
extraction:             kimi
ocr_validation:          claude
analytics_answer:        claude
```

Each entry is env-overridable per task type — if a provider has an outage or a
pricing change makes another option better, the fix is an environment variable
change and a redeploy, not a code change. This is what makes "swap Kimi for Gemini
without touching business logic" (FOLDER_STRUCTURE.md §2) concretely operable, not
just architecturally possible.

---

## 3. Cross-Provider Fallback (not just cross-tier)

TDD §2 already established cheap-tier vs. frontier-tier routing by task. Within a
single task's call, if the configured provider errors or times out: retry once
against the same provider, then escalate to the frontier tier as a second fallback
before giving up. A `kimi` outage degrading a text-parse into a `claude` call
(temporarily more expensive, but correct and available) beats failing the user's
message outright.

---

## 4. Prompt Versioning

Prompt templates live in `integrations/ai/prompts/` as version-controlled files, not
inline strings scattered through provider adapters — a prompt change is a diff like
any other code change, reviewable and revertable. Each structured-output request
embeds a `schema_version` so a future prompt/schema change can be evaluated against
historical golden examples without ambiguity about which version produced which
result (the actual eval harness is TESTING_STRATEGY.md's concern; this just names
where the versioning hook lives).

---

## 5. Cost Governance

Every call — regardless of provider or task — writes one row to `ai_requests`
(DATABASE.md), with token counts and computed cost. Beyond the per-call audit trail,
a **per-user soft daily/monthly cap** (checked against a rolling sum, ties into
`usage`/`plans`) protects against a pathological case unique to a chat product: a
retry loop or a confused back-and-forth generating unbounded AI spend from a single
user. Hitting the soft cap degrades gracefully — the user gets a plain "you're
sending messages faster than I can process them right now, try again in a bit"
rather than a silent failure or an unbounded bill.

---

## 6. Kimi Implementation Note

Kimi (Moonshot AI) exposes an OpenAI-compatible API surface. `KimiProvider` in
`integrations/ai/kimi_provider.py` is a thin subclass of the same OpenAI client
pointed at Moonshot's base URL and API key — not a bespoke SDK integration. This
keeps the fast-tier provider's integration surface small, which matters since it's
the highest-volume call path in the system.

---

## Next Phase

**Phase 14 — Expense Processing.** Will detail the confirmation state machine
(including a concrete fix for the Redis-TTL data-loss gap flagged in the Phase 7
review), validation rules, and the exact ordering between merchant-mapping lookup
and fresh AI classification.

Waiting for your approval before proceeding.
