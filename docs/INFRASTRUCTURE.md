# CashPilot — Infrastructure

**Phase:** 7 of 20
**Status:** Draft for approval
**Depends on:** [ARCHITECTURE.md](./ARCHITECTURE.md), [FOLDER_STRUCTURE.md](./FOLDER_STRUCTURE.md)
**Last updated:** 2026-07-06

First phase producing runnable files rather than design docs:
[requirements.txt](../requirements.txt), [.env.example](../.env.example),
[.dockerignore](../.dockerignore), [docker/Dockerfile.api](../docker/Dockerfile.api),
[docker/Dockerfile.worker](../docker/Dockerfile.worker),
[docker/docker-compose.yml](../docker/docker-compose.yml).

---

## 1. What's here and why

- **One dependency file (`requirements.txt`), two Dockerfiles.** The API and worker
  images share the exact same Python dependencies — the only difference is the
  container's `CMD` (`uvicorn` vs `celery worker`). Splitting into two Dockerfiles
  instead of one lets each scale and deploy independently (ARCHITECTURE.md §6)
  without duplicating the dependency list.
- **`docker-compose.yml` combines all Celery queues into a single `worker` container**
  for local dev, via `-Q ai_extraction,ocr_processing,sheets_sync,fx_rate_refresh,
  pending_confirmation_sweep,notifications` on one process (the
  `pending_confirmation_sweep` queue, added by EXPENSE_PROCESSING.md §1 to fix a
  Redis-TTL data-loss gap, runs the nudge/auto-expiry sweep for unconfirmed
  transactions). This deliberately does not mirror production: Phase 18 (Render)
  will run one worker **service** per queue, because queue depth — not CPU — is
  each queue's actual scaling signal, and `ocr_processing` (slow, vision calls) has
  a very different load profile than `sheets_sync` (frequent, fast). Local compose
  optimizes for "run the whole stack with one command," not for representative
  scaling behavior.
- **`beat` is a separate service**, matching the design decision in TDD §9 that
  `fx_rate_refresh` is a cron-style job — Celery Beat must be a single instance
  (never scaled to N replicas) or the same schedule fires N times.
- **`.env.example` is grouped by the architectural section that introduced each
  variable** (Telegram, WhatsApp, Google OAuth, AI providers, OCR, FX, object
  storage, security) rather than alphabetically — so it doubles as a checklist
  against the TDD/ARCHITECTURE decisions instead of just being a flat list.
- **`requirements.txt` pins one library per external dependency named in the TDD**:
  `azure-ai-documentintelligence` (primary OCR), `openai`/`anthropic`/
  `google-generativeai` (AI tiers — Kimi is OpenAI-API-compatible, so it's called via
  `openai`'s client pointed at Moonshot's base URL rather than a separate SDK),
  `google-api-python-client`+`google-auth-oauthlib` (Sheets/Drive), `boto3` (S3-
  compatible object storage, e.g. Cloudflare R2), `cryptography` (encrypting
  `oauth_tokens` at rest per TDD §11), `structlog`+`prometheus-client` (TDD §11
  observability).

## 2. Expected state right now

**Updated as of Phase 20's first commits:** `backend/main.py` now exists and boots —
the domain layer, SQLAlchemy models (verified to compile cleanly against the
PostgreSQL dialect), config, structured logging, and a minimal FastAPI app with
`/healthz` are in place, so `api` should build and serve traffic. What's still
missing: Alembic migrations (the models exist but nothing has created the actual
tables yet), the `worker` image's Celery app/tasks, and every route beyond
`/healthz` — those land in subsequent Phase 20 commits. `postgres` and `redis` come
up healthy standalone. This phase exists so that infra, dependency versions, and
environment variables are
already decided and reviewable before any application code is written — not to be
runnable standalone yet.

## 3. Deliberately deferred to Phase 18 (Deployment)

- Render/Railway service definitions (one worker service per queue in production, per
  ARCHITECTURE.md §5's hosting recommendation)
- CI/CD pipeline (GitHub Actions: lint + test on PR, build+push image on merge to
  main) — not written yet since there's no test suite or app code to run against
  today
- Secrets management in the hosting platform (vs. this local `.env` file)
- Backup/disaster-recovery configuration for the managed Postgres instance

---

## Next Phase

**Phase 8 — Authentication.** Will design the actual account-linking mechanics this
phase's `.env.example` and Phase 5's `/auth/google/login` route assumed but deferred:
how a chat-only user (no prior account) gets a `link_token`, how JWT/API-key auth
resolves to a principal for the future public API, and the token encryption scheme
referenced by `OAUTH_TOKEN_ENCRYPTION_KEY`.

Waiting for your approval before proceeding.
