# Review Patterns — recurring failure modes (team/repo level)
Read by /code-review-tour Phase 1.5 and /code-review. Conditional: a pattern applies ONLY when its trigger matches the PR's changes. Every triggered pattern must be resolved in the review — a 🔍 flag with the specific concern, or an explicit "checked, clean". Untriggered patterns are never mentioned.
Add entries when a miss or recurring review theme shows up; date them and cite the incident/PR. Tag entries learned from misses with `(miss)`.

## mycase_hal

- **Alembic migration touched** → check: can it be blocked by in-flight data state (NULL rows pending backfill — user_uuid incident, migration 66e24da217b7 had 403 prod threads pending)? NOT NULL/unique constraints on columns still being backfilled? Seed migrations carry `depends_on` to their schema revision? Downgrade path sane? `check-models` clean? (seeded 2026-07-02)
- **New/changed Datadog metrics** → check: tag cardinality bounded? Per-entity values (document_id, page_count) belong in `logger.warning`, not tags. (recurring Vishal pushback; seeded 2026-07-02)
- **Celery task signature changed** → check: in-flight task payloads at deploy time — old payloads hitting the new signature (and new payloads hitting old workers mid-rollout)? kwargs-compatible? RequestContext propagation intact? (seeded 2026-07-02)
- **hal-utils / catalyst-context public surface changed** → check: grep ALL services for consumers — path dependencies mean every service picks the change up on its next build, so a breaking change lands everywhere at once. (seeded 2026-07-02)
- **SQS message / outbox event schema changed** → check: producer/consumer version skew during deploy; Debezium outbox MerchantDocument/ParsingRun event shapes are consumed by the parse_and_summarize rewrite (in flight — coordinate). (seeded 2026-07-02)
- **New env var or config knob** → check: committed default in `.env`, or documented in `.env.dev.tmpl` with a placeholder? Compose `${VAR}` substitution depends on the direnv layering. (seeded 2026-07-02)
- **New SQL query in api** → check: will the sql_audit CI gate flag it? Prefer an index migration over `accept`; `accept` only for genuinely low-volume queries, always with `--reason`. (seeded 2026-07-02)
- **Diff touches generated/copied artifacts** → `services/api/app/docs/*`, `services/authorizer/{lib,config}`, `services/stream_authorizer/{lib,config}`: source of truth is elsewhere (authorizer-core, code annotations) — flag if edited directly. (seeded 2026-07-02)
- **Lockfile changed** → legitimate only with a real dependency change, never from edits to local path libraries. (seeded 2026-07-02)
- **Parser SQS handler changed** → check: per-message memory hygiene — parser-doc/parser-llama RSS growth from glibc arena fragmentation; `malloc_trim` per message was the fix. (seeded 2026-07-02)
- **Shared test setup changed** → check: `setup_environment()` runs before factory imports (factories load `hal_utils.constants`, which reads `DATABASE_URL`). (seeded 2026-07-02)

## General

- **Changed function/method signature** → grep all call sites; any not updated in the diff goes to Blast Radius "callers not updated".
- **New code path with zero test delta** → flag the stop; many coverage targets in this repo enforce 100%.
