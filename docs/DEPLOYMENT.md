# CashPilot — Deployment

**Phase:** 18 of 20
**Status:** Draft for approval
**Depends on:** [ARCHITECTURE.md](./ARCHITECTURE.md) §5, [INFRASTRUCTURE.md](./INFRASTRUCTURE.md)
**Last updated:** 2026-07-06

Confirms and operationalizes the Render recommendation from ARCHITECTURE.md §5. Cost
figures below are order-of-magnitude for planning purposes, not quotes — verify
current Render pricing at build time.

---

## 1. Render Service Topology

Unlike local `docker-compose.yml` (INFRASTRUCTURE.md, one combined worker
container), production runs **one service per queue**, matching ARCHITECTURE.md §6's
scaling rationale (queue depth, not CPU, is each queue's actual signal):

| Render service type | Name | Runs |
|---|---|---|
| Web Service | `cashpilot-api` | `docker/Dockerfile.api` — `uvicorn` |
| Background Worker | `worker-ai-extraction` | `celery -A backend.workers.celery_app worker -Q ai_extraction` |
| Background Worker | `worker-ocr-processing` | same image, `-Q ocr_processing` |
| Background Worker | `worker-sheets-sync` | same image, `-Q sheets_sync` |
| Background Worker | `worker-notifications` | same image, `-Q notifications` |
| Cron Job | `fx-rate-refresh` | Render's **native Cron Job** type, not Celery Beat — runs daily |
| Cron Job | `pending-confirmation-sweep` | Render's native Cron Job — runs every ~10 min (EXPENSE_PROCESSING.md §1's 30-min nudge / 24h auto-expiry are timestamp-driven, not schedule-precision-sensitive, so a coarse cadence is fine) |
| Managed Postgres | `cashpilot-db` | |
| Managed Redis | `cashpilot-redis` | |

**Cron Jobs instead of Celery Beat in production** — a deliberate divergence from
local dev, same pattern as INFRASTRUCTURE.md's worker-combining note. For these two
scheduled tasks, Render's native cron feature (runs a command on a schedule, no
always-on process) is simpler and cheaper than keeping a whole dedicated Celery Beat
service alive 24/7. If a third or fourth scheduled task appears later, revisit
whether Beat's more expressive scheduling is worth the extra always-on service —
two coarse-grained cron entries doesn't meet that bar yet.

---

## 2. Secrets & Environment

Render's environment groups hold the same keys as `.env.example`, scoped per
service (workers don't need `TELEGRAM_WEBHOOK_SECRET_HEADER`, the API doesn't need
worker-only config). `OAUTH_TOKEN_ENCRYPTION_KEY`/`JWT_SIGNING_KEY` are set once,
manually, through Render's secret storage — never committed, never logged. Key
rotation (AUTHENTICATION.md §5) is a documented manual runbook step here, not
automated — appropriate for the current key-management posture named in that phase.

---

## 3. CI/CD Pipeline (GitHub Actions)

```
On PR:            lint (ruff) + type-check (mypy) + unit + integration tests
On merge to main: build Docker images → push to registry → trigger Render deploy
                  (Render's GitHub auto-deploy or an explicit deploy-hook call)
```

Two stages only — nothing fancier is justified before there's a real test suite and
production traffic to protect (Phase 19 builds that suite). E2E and golden-dataset
AI-regression tests (TESTING_STRATEGY.md) run on a schedule/on merge-to-main, not on
every PR, since they cost real API calls and add latency disproportionate to their
per-PR value.

---

## 4. Zero-Downtime Deploys

- **API**: Render's rolling deploy for the web service — new instances pass health
  checks (`/healthz`) before old ones are terminated.
- **Workers**: a mid-deploy restart can otherwise kill an in-flight Celery task.
  Mitigated by `acks_late=True` (a task is only removed from the queue after it
  completes, so an interrupted one is redelivered, not lost) plus graceful `SIGTERM`
  handling (finish the current task, decline new ones, then exit) — this directly
  reuses the idempotency guarantees already established for retries (TDD §7), a
  deploy-triggered interruption is just another kind of retry.

---

## 5. Database Migrations

Alembic migrations run as a Render **pre-deploy command** (or a one-off Job),
completing before the new API version starts serving traffic — never triggered from
inside the API container's own startup code, which would risk N replicas racing to
apply the same migration concurrently. Migrations follow an **expand/contract**
discipline: a deploy that depends on a new column ships *after* a prior deploy that
added it (nullable/additive first), never in the same step as a destructive
`DROP`/`NOT NULL` change — this is what makes Render's one-click rollback (§7) safe
to actually use.

---

## 6. Backup & Disaster Recovery

Render Postgres automated daily backups, with **point-in-time recovery explicitly
enabled** given this is financial data — worth the paid-tier cost even at MVP scale.
A manual restore drill is a named Phase 18 checklist item (verify a backup can
actually be restored, not just that one exists) — not run today, but flagged so it
isn't forgotten once there's real user data worth losing.

**Data retention/deletion is explicitly Not Yet, not silently absent.** Neither
account deletion beyond the existing `deleted_at` soft-delete on `users` (DATABASE.md)
nor a receipt-purge policy for object storage exists today. This becomes a real
requirement the moment CashPilot has EU users or handles a deletion request (GDPR-
style "right to erasure") — named here as a concrete pre-scale requirement rather
than left implicit, the same way Business-tier RBAC was named as "not yet"
(SUBSCRIPTION_ARCHITECTURE.md §4) instead of just being absent from the schema.

---

## 7. Rollback

Render supports one-click rollback to a previous deploy. This is only safe because
of §5's expand/contract migration discipline — rolling back code without a matching
backward-compatible schema state is the classic way a "safe" rollback corrupts data
instead.

---

## 8. Monitoring

No self-hosted Prometheus/Grafana stack for a 100-user MVP — that's infrastructure
to operate for its own sake at this scale. Pragmatic call: a hosted metrics sink
(Grafana Cloud's free tier is a reasonable starting point) scraping the existing
`/metrics` endpoint (TDD §11), revisited only if cost or data-residency needs push
toward self-hosting later.

---

## 9. Cost Shape (order of magnitude, verify at build time)

Postgres (starter/small tier) + Redis (small) + 1 web service + 4 worker services +
2 cron jobs, at MVP scale (~100s of users), lands in the **low-to-mid hundreds of
USD/month** on Render — dominated by the worker-service count, not by data volume at
this stage. This is a planning-level estimate, not a quote; get current Render
pricing before committing a budget.

**This is a real pre-revenue burn-rate decision, not just a footnote** — worth
consciously signing off on before the first deploy, not discovering on the first
invoice. A cheaper pre-revenue variant exists if that number is uncomfortable:
combine the two lowest-traffic queues (`fx_rate_refresh` is already a cron, not a
worker; `pending_confirmation_sweep` could run as a third cron rather than adding
worker count) and merge `ai_extraction`+`notifications` into one worker service
during the pure-testing phase, splitting them apart again once real usage actually
demonstrates the independent-scaling need from ARCHITECTURE.md §6 — that need is
about production load, and a handful of test users don't generate it yet.

---

## Next Phase

**Phase 19 — Testing.** Will detail the test pyramid mapped to `tests/unit`,
`tests/integration`, `tests/e2e`, what specifically must have coverage (split-bill
math, currency snapshotting, undo/edit transitions, sync idempotency), and the
golden-dataset regression approach for AI extraction named in AI_ENGINE.md §4.

Waiting for your approval before proceeding.
