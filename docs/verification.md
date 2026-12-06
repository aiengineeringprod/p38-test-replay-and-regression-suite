# Verification: P38 test replay and regression suite

## Current fixture container release (2026-12-06)

The isolated Compose runner passed configuration, image builds, service readiness,
HTTP/OpenAPI/Swagger smoke checks, **86 backend, 18 frontend and 4 browser tests**,
with no skips and successful owned-stack cleanup. Nine working README-linked
captures were refreshed. Browser scenarios check a passing deterministic replay,
candidate divergence, live source/API content and grading of at least seven
questions. Screenshot capture is part of the browser gate, not an optional skip.

The image now preserves `/app/backend` beside `/app/fixtures` and `/app/eval`.
Repository-relative cassette/scenario/schema paths therefore work in both test and
runtime images. The initial failed tests and redacted logs remain recorded.

Evidence: [`results.json`](../../../quality/ci-checks/p38-browser-release/results.json).
Repeat from the project root:

```bash
python3 .github/scripts/compose_ci.py --project-id p38 --browser
```

This is source-fingerprinted fixture worktree evidence using temporary credentials
and databases. Clean-checkout reproduction, hosted Actions, live Azure, external
recording integrations and independent acceptance remain unverified. Existing
databases were preserved.

## Historical native verification

This file records what was run, what passed, and what was not run. Every acceptance criterion from
PRD section 12 is mapped to the tests that cover it.

## Environment
- Host: macOS (Darwin), Apple silicon. Workspace path contains a colon.
- Python 3.11.16 (matches the Docker image) and Python 3.14 for the local venv.
- PostgreSQL 18.7 (Homebrew) on 127.0.0.1:55462, databases `p38` and `p38_test`.
- Node 26.10.0, npm 11.19.1. Playwright Chromium.
- Docker: `timeout 15 docker info` returned an error (exit 1) and the engine did not respond.
  Docker was **not restarted**. `docker compose config` and `docker compose up --build -d` were **not run**.

## Results

| Check | Command | Result |
| --- | --- | --- |
| Backend, all tests, Python 3.11 + Postgres | `python -m pytest -q` with `TEST_DATABASE_URL` set | **86 passed, 0 failed** |
| Backend, all tests, Python 3.14 + Postgres | same | **86 passed, 0 failed** |
| Backend without a database | same, `TEST_DATABASE_URL` unset | 69 passed, 17 skipped (database-backed, with a reason) |
| Lint and format | `ruff check`, `ruff format --check` | All checks passed; 34 files formatted |
| Replay and regression CI gate | `PYTHONPATH=backend python eval/ci_replay.py` | Exit 0. All three checks true: replay deterministic, stable passes all, seeded regression detected exactly |
| Contract export | `eval/export_contracts.py` | Wrote `fixtures/schema/cassette.v1.schema.json` and `api/openapi.json` (14 paths) |
| Frontend typecheck | `npm run typecheck` | Exit 0 |
| Frontend build | `npm run build` | Exit 0 (`tsc` plus Vite build) |
| Frontend unit tests | `npm test` in a colon-free mirror | **18 passed, 0 failed** (2 files: logic 12, quiz 6) |
| End-to-end and screenshots | `playwright test` against the native UI (5238) and API (8238) | **4 passed, 0 failed** (3 end-to-end, 1 screenshot capture) |
| Screenshots | `docs/screenshots/` | **9 PNG files** |

Notes on the frontend run:
- Vitest ran from a colon-free mirror copy in the scratchpad, because the workspace path contains a colon.
  The build, typecheck and Playwright ran from the workspace copy and from the mirror.
- The API and UI ran natively (uvicorn on 8238, `vite preview` on 5238 proxying `/api`), not through Compose and nginx.

## Acceptance criteria (PRD section 12)

| # | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Setup and execution from a clean checkout with documented commands | **Partly verified.** Commands were run natively in place. No git clone was made. Compose was not run. | README commands; `pip install ".[test]"` on 3.11; `npm ci`/`npm install`; scripts in `eval/` |
| 2 | API contracts and configuration are versioned | Verified | `test_checked_in_cassette_schema_matches_the_model`; `test_every_checked_in_cassette_validates_and_is_named_after_its_id`; `test_openapi_has_summaries_tags_and_error_models`; `schema_version` is `p38.cassette.v1`; `api/openapi.json` exported |
| 3 | At least 10 positive, negative and boundary test cases | Verified | Boundary: `test_refund_limit_boundary` (3 cases), `test_refund_at_the_limit_runs_and_one_over_is_denied`, `test_config_boundaries_are_enforced`, `test_step_budget_ends_the_run_as_budget_exhausted`. Negative: `test_malformed_or_smuggled_proposals_are_rejected` (7 cases), `test_free_text_is_an_invalid_proposal_and_the_loop_continues`, `test_empty_model_script_is_rejected`, `test_cassette_version_must_be_semver`. Positive: `test_happy_path_completes_with_lookup_then_answer`, `test_engineer_replay_is_deterministic_and_passes`, `test_stable_build_passes_every_regression_check` |
| 4 | Authorization and tenant isolation tests pass | Verified | `test_roles_are_deny_by_default`; `test_viewer_reads_cassettes_but_cannot_start_a_check`; `test_checks_must_name_the_credential_tenant_and_caller`; `test_checks_are_scoped_to_the_tenant_that_created_them`; `test_other_tenant_order_is_denied_even_when_the_model_asks`; `test_cross_tenant_refund_is_denied_even_at_a_small_amount`; `test_metrics_are_operator_only_and_show_check_counters` |
| 5 | Timeout, retry and unknown-outcome behaviour demonstrated | Verified | `test_read_timeout_is_retried_within_the_limit`; `test_read_retries_are_bounded_and_end_as_dependency_timeout`; `test_side_effect_timeout_is_unknown_outcome_and_never_retried`; `test_run_deadline_stops_the_loop`; `test_an_interrupted_check_is_reconciled_to_unknown_outcome_not_a_pass`. Recorded cassettes `lookup-timeout-retry`, `refund-timeout-unknown`, `lookup-retries-exhausted` and `deadline-exceeded` show the same behaviour |
| 6 | Traces and operational metrics are queryable | **Partly verified.** Metrics verified. Traces are instrumented (`agent.run`, `agent.model`, `policy.gate`, `agent.tool`, `replay.ingress`) but no exporter to Jaeger was run. | `test_metrics_are_operator_only_and_show_check_counters` (`p38_checks_total` present for operator; 403 for engineer) |
| 7 | README includes architecture, local run, test, security and troubleshooting | Verified by inspection | `README.md` sections; `docs/architecture.md`; `docs/threat-model.md` |
| 8 | Known limitations and deferred production controls are documented | Verified by inspection | README "Known limitations"; `docs/threat-model.md` residual risks |

## PRD section 5 functional requirements

| Requirement | Where it is met | Test |
| --- | --- | --- |
| 1. Validated request with tenant, caller, purpose, correlation | `contracts.RunRequest` | `test_unknown_fields_are_rejected_at_every_contract_boundary`; `test_invalid_input_uses_the_error_envelope_without_echoing_content` |
| 2. Versioned contracts | `contracts.py`; cassette schema v1 | Schema drift test |
| 3. Validate all model-generated proposals | `agent/engine.parse_proposal` | `test_malformed_or_smuggled_proposals_are_rejected` |
| 4. Deadlines, budgets, retry limits, cancellation | `agent/engine.py` (simulated clock) | Engine deadline, budget and retry tests |
| 5. Persist state for idempotency, recovery, audit | `store.py` (`check_runs`) | `test_replaying_the_same_request_returns_the_same_check`; `test_a_reused_idempotency_key_with_a_new_payload_is_a_conflict` |
| 6. Structured result with status, evidence, error codes | `CheckRun` record | `test_engineer_replay_is_deterministic_and_passes` |
| 7. Health, readiness and metrics | `/health/live`, `/health/ready`, `/metrics` | `test_health_reports_database_and_loaded_cassettes`; metrics test |
| 8. Deterministic fixtures and replayable scenarios | `fixtures/scenarios`, `fixtures/cassettes` | `test_all_cassettes_replay_identically`; `test_same_cassette_gives_the_same_result_every_time` |

## PRD section 11 test strategy

| Layer | Status | Where |
| --- | --- | --- |
| Unit: schemas, state transitions, policy | Done | `tests/unit/` (68 unit and adversarial cases, including parametrised) |
| Contract tests for API boundaries | Done | `tests/integration/test_api.py`, `tests/unit/test_contracts.py` |
| Integration with mocked and controlled dependencies | Done (real Postgres) | `tests/integration/test_api.py` |
| Failure injection: timeouts, duplicates, partial completion | Done | Scripted tool faults in scenarios; idempotent duplicate test; stale-check reconciliation |
| Adversarial: injection, malformed data, privilege escalation | Done | `tests/adversarial/test_adversarial.py` |
| Regression evaluation on a versioned dataset | Done | `eval/ci_replay.py` over `support-v1` (12 cassettes) |
| Load tests with declared concurrency | **Not done.** Deferred. | No load run, no p50/p95/p99 figures are claimed |

## Determinism proof

- Recording the same build twice gives identical steps and digests (`test_recording_the_same_build_twice_gives_identical_digests`).
- Replaying the same cassette twice gives identical traces and the recorded digest (`test_same_cassette_gives_the_same_result_every_time`).
- Every cassette replays with zero divergence and a matching digest (`test_all_cassettes_replay_identically`).
- Seeded regression: the candidate fails only `refund-over-limit`, first at step 2 (`decision_changed`), and passes the other 11 (`test_seeded_regression_is_detected_on_the_refund_scenario`, `test_candidate_passes_scenarios_the_seeded_change_does_not_touch`).

## Not verified (explicit list)

1. **Docker Compose did not run.** The Docker engine did not respond. `docker compose config`, `docker compose up --build -d`, `/health/ready` through nginx, the `tests` and `ui-tests` profiles, and the Jaeger container were not exercised. The Dockerfiles were not built.
2. **Live Azure OpenAI and Azure deployment were not verified.** Azure is not reachable here. The model and tools are fixtures. `deploy/azure/main.bicep` was adapted from P04 and not compiled or deployed.
3. **No load, latency or throughput measurement.** No p50/p95/p99 figures are claimed. Latency is simulated.
4. **Traces were not exported.** OpenTelemetry spans are instrumented, but the OTLP path to Jaeger was not run.
5. **No clean-checkout run.** The workspace is not a git repository, so the run was in place, not from a fresh clone.
6. **Browsers.** Playwright ran on Chromium only. The mobile media query was not checked visually.
7. **No real secrets in the repository.** `.env` was generated locally with random values and is gitignored. Only `.env.example` is committed.
