# CashPilot — Folder Structure

**Phase:** 6 of 20
**Status:** Draft for approval
**Depends on:** [ARCHITECTURE.md](./ARCHITECTURE.md), [DATABASE.md](./DATABASE.md), [API.md](./API.md)
**Last updated:** 2026-07-05

Clean Architecture layout, per your original spec. The organizing rule: **dependencies
point inward.** `domain/` knows nothing about FastAPI, Celery, SQLAlchemy, or any
vendor SDK — it only defines entities and interfaces ("ports"). Everything else
(`api/`, `workers/`, `integrations/`, `repositories/`) depends on `domain/`, never the
reverse. This is what makes "swap the OCR/AI/FX provider without touching business
logic" (TDD §2-4) an actual property of the code, not just an aspiration.

---

## 1. Full Tree

```
cashpilot/
├── backend/
│   ├── main.py                          # uvicorn entrypoint (FastAPI app)
│   │
│   ├── api/                             # HTTP layer only — no business logic lives here
│   │   ├── v1/
│   │   │   ├── routes/
│   │   │   │   ├── transactions.py      # /api/v1/transactions/*
│   │   │   │   ├── categories.py        # /api/v1/categories/*
│   │   │   │   ├── merchants.py         # /api/v1/merchants
│   │   │   │   ├── analytics.py         # /api/v1/analytics/*
│   │   │   │   └── usage.py             # /api/v1/usage
│   │   │   └── schemas/                 # Pydantic request/response models (API.md §5)
│   │   │       ├── transaction.py
│   │   │       ├── category.py
│   │   │       └── analytics.py
│   │   ├── webhooks/
│   │   │   ├── telegram.py              # POST /webhooks/telegram/{secret_path_token}
│   │   │   └── whatsapp.py              # GET+POST /webhooks/whatsapp (v1.1)
│   │   ├── auth_routes/
│   │   │   └── google.py                # /auth/google/login, /auth/google/callback
│   │   ├── deps.py                      # shared deps: db session, auth principal resolution
│   │   ├── middleware.py                # rate limiting, request_id/trace_id injection
│   │   ├── errors.py                    # exception handlers -> API.md §6 error envelope
│   │   └── health.py                    # /healthz, /metrics
│   │
│   ├── domain/                          # pure business logic — zero framework imports
│   │   ├── entities/
│   │   │   ├── transaction.py           # dataclass mirroring DATABASE.md `transactions`
│   │   │   ├── category.py
│   │   │   ├── merchant.py
│   │   │   ├── user.py
│   │   │   └── receipt.py
│   │   ├── value_objects/
│   │   │   ├── money.py                 # amount+currency arithmetic, no float drift
│   │   │   └── confidence.py            # TDD §6 blended-confidence logic
│   │   ├── interfaces/                  # ports — ABCs, implemented under integrations/
│   │   │   ├── ai_provider.py           # TDD §2
│   │   │   ├── ocr_provider.py          # TDD §3
│   │   │   ├── fx_provider.py           # TDD §4
│   │   │   ├── sheets_client.py         # TDD §7
│   │   │   ├── messaging_client.py      # Telegram/WhatsApp send-reply, channel-agnostic
│   │   │   └── repositories.py          # repository ABCs
│   │   └── exceptions.py                # domain-level errors (AmbiguousTransactionError, etc.)
│   │
│   ├── services/                        # use-case orchestration (the "application" layer)
│   │   ├── transaction_service.py       # create/edit/delete — Flow A & C (ARCHITECTURE.md)
│   │   ├── split_bill_service.py        # pro-ration math — ARCHITECTURE.md Flow B
│   │   ├── merchant_learning_service.py # PRD §8
│   │   ├── category_service.py         # rename/merge — DATABASE.md Decision B
│   │   ├── currency_service.py          # PRD §9 conversion + base-currency change
│   │   ├── undo_service.py              # TDD §6 / ARCHITECTURE.md Flow C
│   │   ├── intent_classification_service.py
│   │   ├── analytics_service.py         # conversational + /api/v1/analytics
│   │   ├── onboarding_service.py         # link-token issuance, spreadsheet provisioning orchestration
│   │   └── usage_service.py             # Free-tier cap enforcement (Phase 4 `usage` table)
│   │
│   ├── repositories/                     # data-access implementations of domain/interfaces
│   │   ├── transaction_repository.py
│   │   ├── category_repository.py
│   │   ├── merchant_repository.py
│   │   ├── user_repository.py
│   │   ├── outbox_repository.py         # sync_outbox + sheet_row_map
│   │   └── audit_log_repository.py
│   │
│   ├── models/                           # SQLAlchemy ORM — 1:1 with DATABASE.md tables
│   │   ├── base.py
│   │   ├── user.py
│   │   ├── organization.py
│   │   ├── transaction.py
│   │   ├── category.py
│   │   ├── merchant.py
│   │   ├── exchange_rate.py
│   │   ├── sync.py                      # SyncOutbox, SheetRowMap
│   │   ├── ocr.py
│   │   ├── ai.py                        # AIRequest, ConversationHistory
│   │   ├── webhook_event.py
│   │   ├── audit_log.py
│   │   └── billing.py                   # Plan, Subscription, Usage
│   │
│   ├── workers/                          # Celery — one module per queue (TDD §9)
│   │   ├── celery_app.py
│   │   ├── beat_schedule.py             # fx_rate_refresh cron
│   │   └── queues/
│   │       ├── ai_extraction.py
│   │       ├── ocr_processing.py
│   │       ├── sheets_sync.py
│   │       ├── fx_rate_refresh.py
│   │       └── notifications.py
│   │
│   ├── integrations/                     # concrete adapters implementing domain/interfaces
│   │   ├── google/
│   │   │   ├── oauth.py
│   │   │   ├── sheets_client.py         # implements interfaces/sheets_client.py
│   │   │   └── drive_client.py
│   │   ├── telegram/
│   │   │   ├── client.py                # implements interfaces/messaging_client.py
│   │   │   └── update_parser.py
│   │   ├── whatsapp/                    # v1.1
│   │   │   ├── client.py
│   │   │   └── webhook_parser.py
│   │   ├── ocr/
│   │   │   ├── azure_document_intelligence.py   # primary, TDD §3
│   │   │   ├── vision_fallback.py               # low-confidence fallback
│   │   │   └── receipt_structuring.py           # shared normalization, provider-agnostic
│   │   ├── ai/
│   │   │   ├── openai_provider.py
│   │   │   ├── anthropic_provider.py
│   │   │   ├── gemini_provider.py
│   │   │   └── kimi_provider.py                 # cheap-tier, TDD §2
│   │   └── fx/
│   │       └── frankfurter_provider.py          # TDD §4
│   │
│   ├── analytics/
│   │   ├── query_builder.py             # Postgres aggregate queries — never reads Sheets
│   │   └── conversational_answer.py     # formats query_builder output into chat-style prose
│   │
│   ├── auth/
│   │   ├── link_token.py                # chat<->browser onboarding link (Phase 8)
│   │   ├── jwt.py                       # future web dashboard sessions
│   │   └── api_key.py                   # Business-tier /api/v1 auth
│   │
│   ├── database/
│   │   ├── session.py                   # async engine/session factory, pool config
│   │   ├── migrations/                  # Alembic
│   │   │   ├── env.py
│   │   │   └── versions/
│   │   └── seed/
│   │       └── system_categories.py     # PRD §"Category System" default list
│   │
│   └── core/
│       ├── config.py                    # pydantic Settings, env-driven
│       ├── logging.py                   # structured JSON logs, request_id/trace_id (TDD §11)
│       ├── security.py                  # oauth_tokens encryption helpers
│       └── metrics.py                   # Prometheus instrumentation
│
├── tests/
│   ├── unit/                            # domain/ + services/, no I/O, fastest layer
│   ├── integration/                     # repositories/ against a real test Postgres
│   └── e2e/                             # webhook-in -> reply-out, fakes for external providers
│
├── docker/
│   ├── Dockerfile.api
│   ├── Dockerfile.worker
│   └── docker-compose.yml
│
├── scripts/
│   ├── seed_dev_data.py
│   └── migrate.sh
│
└── docs/                                 # PRD, TDD, ARCHITECTURE, DATABASE, API, this file, schema.sql/.dbml
```

---

## 2. Dependency Direction (the actual point of this layout)

```
api/, workers/  ──depends on──>  services/  ──depends on──>  domain/
                                       │
repositories/, integrations/  ──implements──>  domain/interfaces/
```

- `domain/` imports nothing from any other `backend/` package. It's plain Python
  (dataclasses, ABCs) — could be unit-tested with zero infrastructure running.
- `services/` orchestrates use cases using only `domain/` types and `domain/interfaces/`
  (never a concrete `integrations/openai_provider.py` import) — a service asks for
  "an `AIProvider`," not "the Kimi client."
- `repositories/` and `integrations/` are the only packages allowed to import
  third-party SDKs (`google-api-python-client`, `openai`, `azure-ai-formrecognizer`,
  `python-telegram-bot`, SQLAlchemy) and implement the ABCs from `domain/interfaces/`.
- Wiring happens at the edges: `api/deps.py` (for request-scoped FastAPI dependencies)
  and `workers/celery_app.py` (for task-scoped instances) are where a concrete
  `KimiProvider()` actually gets constructed and handed to a service — this is the
  **only** place provider choice is decided, which is what "swap Kimi for Gemini
  without touching business logic" concretely means in this codebase.

---

## 3. Where Each Phase 2-5 Concept Lives

| Concept | Location |
|---|---|
| Two-tier AI provider abstraction (TDD §2) | `domain/interfaces/ai_provider.py` + `integrations/ai/*` |
| OCR primary/fallback (TDD §3) | `domain/interfaces/ocr_provider.py` + `integrations/ocr/*` |
| FX provider + historical rate cache (TDD §4) | `domain/interfaces/fx_provider.py` + `integrations/fx/frankfurter_provider.py` + `services/currency_service.py` |
| Webhook dedup (`update_id`) | `models/webhook_event.py` + `api/webhooks/telegram.py` |
| Intent classification & deterministic routing (TDD §6) | `services/intent_classification_service.py` routes to `services/transaction_service.py` / `undo_service.py` / etc. |
| Split-bill pro-ration | `services/split_bill_service.py` |
| Outbox + row-mapping sync (TDD §7) | `models/sync.py`, `repositories/outbox_repository.py`, `workers/queues/sheets_sync.py` |
| Merchant learning (PRD §8) | `services/merchant_learning_service.py`, `models/merchant.py` (merchants + merchant_mappings) |
| Category rename/merge (DATABASE.md Decision B) | `services/category_service.py`, `models/category.py` |
| Conversational analytics | `analytics/query_builder.py` + `analytics/conversational_answer.py`, exposed via both `services/analytics_service.py` (chat) and `api/v1/routes/analytics.py` (public API) — one engine, two entry points, per API.md §5 |
| Onboarding / spreadsheet provisioning | `services/onboarding_service.py`, `auth/link_token.py`, `integrations/google/*` |
| Usage/plan enforcement (PRD §12) | `services/usage_service.py`, `models/billing.py` |

---

## Next Phase

**Phase 7 — Infrastructure.** Will produce the actual `Dockerfile.api`,
`Dockerfile.worker`, `docker-compose.yml` (Postgres, Redis, API, workers, beat), and
`.env.example` — the first phase that outputs runnable files rather than design docs.

Waiting for your approval before proceeding.
