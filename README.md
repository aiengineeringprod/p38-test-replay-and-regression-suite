# P38 | Test Replay and Regression Suite

Agent runs are recorded as **versioned cassettes** (inputs, model outputs, tool calls, decisions and
a digest). A replay re-drives the same engine from those recordings and must reproduce the same
digest. A regression check runs a build over the same recorded inputs and reports every step that
changed. This project is Chapter 29 of the Engineering Agentic AI volume.

## Run with Docker Compose (primary path)

```bash
cp .env.example .env
# Replace the four placeholder values in .env with random secrets, for example: openssl rand -hex 32
docker compose up --build -d
curl -fsS http://127.0.0.1:5238/api/v1/session -H "X-API-Key: $(grep ^P38_API_KEY .env | cut -d= -f2)"
```

Then open **http://127.0.0.1:5238**, connect with `P38_API_KEY` from `.env`, and start with
**Replay Studio**. Readiness is `GET /health/ready` on the API (internal to Compose). Jaeger is at
http://127.0.0.1:16638. The `.env` file is local only and is never committed.

Run the test profile with `docker compose --profile test run --rm tests` (backend) and
`docker compose --profile test run --rm ui-tests` (frontend unit tests).

The image preserves the project layout: backend code and tests live in
`/app/backend`, while cassettes, scenarios and their schema live in `/app/fixtures`.
This keeps repository-relative fixture paths identical in runtime and test images.

> **Verification status:** current fixture container evidence and its limits are in
> [docs/verification.md](docs/verification.md). The earlier native run remains historical evidence.

## Screenshots

| Replay Studio: regression check, candidate fails | Animated replay: deterministic |
| --- | --- |
| ![Replay Studio regression check](docs/screenshots/replay-studio-regression.png) | ![Deterministic replay animation](docs/screenshots/replay-animation-deterministic.png) |
| Check History | Check My Understanding |
| ![Check history](docs/screenshots/check-history.png) | ![Check My Understanding](docs/screenshots/check-my-understanding.png) |
| About this Project | Tools & Frameworks |
| ![About](docs/screenshots/knowledge-about.png) | ![Tools and frameworks](docs/screenshots/knowledge-tools.png) |
| Term Glossary | Code Explained |
| ![Glossary](docs/screenshots/knowledge-glossary.png) | ![Code explained](docs/screenshots/knowledge-code.png) |
| API Explorer | |
| ![API explorer](docs/screenshots/api-explorer.png) | |

## What it does

1. **Record.** `eval/record_cassettes.py` runs each scenario against the stable build and writes
   `fixtures/cassettes/<id>.json`. The recording is validated against `fixtures/schema/cassette.v1.schema.json`.
2. **Replay.** `POST /api/v1/checks/replay` re-runs the engine with the recorded model outputs and
   tool results. Each call is checked against the recording. A different prompt or tool call is
   reported as **input drift** and stops the replay. The digest must match.
3. **Regression check.** `POST /api/v1/checks/regression` runs the stable or candidate build over the
   cassette's recorded inputs and diffs every step. Each divergence has a path, a category
   (input drift, decision changed, output changed, outcome changed, structure) and a severity.
4. **Seeded regression.** The candidate raises the refund limit from 10,000 to 50,000 cents. Only
   `refund-over-limit` changes: the stable build denies the refund and the candidate executes it.
5. **Animate.** The UI reveals recorded and live steps one row at a time, highlights each diverged
   row, and shows the diff and the digest check.

The agent under test is a bounded order-support loop with a scripted model, fixture tools and a
deterministic gate. Twelve scenarios cover functional, boundary, negative, safety, tenant and resilience cases.

## Architecture

See `docs/architecture.md` (components, lifecycle, engine rules) and `docs/ADR/`.

```text
UI (React, Replay Studio) -> nginx /api -> FastAPI
  auth (X-API-Key) -> role gate -> library (cassettes, dataset)
  replayer | regression -> engine (bounded loop) -> gate -> fixture model and tools
  differ (step by step) -> verdict, diff and digest -> PostgreSQL check_runs
  OpenTelemetry spans -> Jaeger; Prometheus counters at /metrics (operator)
```

## API

- Swagger UI: `/docs`. Raw spec: `/openapi.json`. The UI's **API Explorer** loads the live spec.
- Main routes: `GET /api/v1/cassettes`, `GET /api/v1/cassettes/{id}`, `GET /api/v1/dataset`,
  `GET /api/v1/builds`, `POST /api/v1/checks/replay`, `POST /api/v1/checks/regression`,
  `GET /api/v1/checks`, `GET /api/v1/checks/{id}`, `GET /api/v1/taxonomy`, `GET /api/v1/code/{module}`,
  `GET /metrics`.
- Authentication: `X-API-Key`. Roles: viewer (read), engineer and operator (run checks), operator (metrics).
- POST checks require `Idempotency-Key`. The same key with the same payload returns the stored check
  (200). The same key with a different payload returns 409.
- Errors use `{"error":{"code","message"},"request_id"}`. The taxonomy is at `GET /api/v1/taxonomy`.

## Local run without Docker

```bash
# Backend (Python 3.11+; PostgreSQL 16 on a local port)
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[test]"
export DATABASE_URL=postgresql+asyncpg://p38:<password>@127.0.0.1:5432/p38
export AUTH_KEYS='{"<32+ char key>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"engineer"}}'
uvicorn app.main:app --host 127.0.0.1 --port 8238

# Frontend (separate terminal)
cd frontend && npm ci && P38_API_UPSTREAM=http://127.0.0.1:8238 npm run dev -- --port 5238
```

## Tests

```bash
# Backend: unit, API integration (needs TEST_DATABASE_URL, a p38_test* database) and adversarial
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://p38:<pw>@127.0.0.1:5432/p38_test python -m pytest -q

# CI replay gate: deterministic replay of every cassette, stable passes, seeded regression detected exactly
PYTHONPATH=backend python eval/ci_replay.py

# Contracts: regenerate the cassette schema and the OpenAPI document after a contract change
PYTHONPATH=backend python eval/export_contracts.py

# Frontend: typecheck, unit tests, build, end-to-end (needs the running stack and P38_API_KEY)
cd frontend && npm run typecheck && npm test && npm run build
P38_API_KEY=<engineer key> npm run test:e2e
```

Vitest and Vite tooling can misbehave on paths that contain a colon. If that happens, copy the
`frontend` folder to a colon-free location and run the tests there.

## Security

- Deny by default. Every route checks a role. Viewers cannot start checks; only the operator can read metrics.
- The tenant and caller come from the credential. A request that names another tenant is refused with 403.
- Model output is strict JSON with a known action and no extra keys. Tool results are rendered as
  untrusted data in the prompt. Tenant scope and the refund limit are enforced by the gate, not by the model.
- Cassette lookups use an allowlisted ID pattern, so a crafted ID cannot reach another path.
- Prompts are stored as SHA-256 digests. Secrets are read from the environment. `.env` is never committed.
- The source endpoint serves only an allowlist of modules. Configuration and keys are not in it.
- See `docs/threat-model.md` for STRIDE coverage and the residual risks.

## Troubleshooting

- **`Idempotency-Key` conflict (409).** The same key was used with a different body. Use a new key for a new check.
- **`CAPACITY_EXHAUSTED` (429).** `MAX_CONCURRENT_CHECKS` is reached. Retry later or raise the limit.
- **`CASSETTE_NOT_FOUND` (404).** The ID must match `^[a-z0-9][a-z0-9-]{2,59}$` and exist in `fixtures/cassettes`.
- **Replay reports `input_drift`.** The engine, the prompt or the catalogue changed since the recording.
  Read the first divergence. Re-record only if the change is intended (`eval/record_cassettes.py`).
- **Digest mismatch with identical steps.** The cassette file was edited by hand or its `final` block was changed.
- **`unknown_outcome` on a refund.** A side effect timed out. Do not retry; reconcile the refund first.
- **Compose `P38_API_KEY` error.** `.env` is missing or a value is empty. Copy `.env.example` and fill it.

## Known limitations and deferred controls

- The model and the tools are fixtures. Live Azure OpenAI was **not** called and was not verified.
- Latency and deadlines are simulated. The suite does not produce benchmark numbers or load-test results.
- The cassette schema is v1. There is no migration tool between schema versions yet.
- Authentication uses static API keys. Entra ID, key rotation and per-caller quotas are deferred.
- A single API replica. No distributed lock or queue for checks; the capacity limit is per process.
- Retention and deletion of old checks are not implemented. Cassettes are fixture data only.
- No cloud deployment was made. `deploy/azure/main.bicep` is a template, not a verified deployment.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p38 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
