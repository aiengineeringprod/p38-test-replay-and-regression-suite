# Architecture: P38 test replay and regression suite

## Purpose
An agent run is recorded once as a **cassette**: a versioned JSON file holding the inputs, every
model output, every tool attempt, every policy decision and a SHA-256 digest of the final trace.
Two checks then protect the behaviour:

- **Deterministic replay.** The same engine re-runs with the recorded model outputs and tool
  results. Every call it makes is compared with the recording. The replayed digest must equal the
  cassette digest.
- **Regression check.** A build (stable or candidate) runs over the cassette's recorded inputs and
  its steps are diffed against the recording. Each divergence names a path, a category and a
  severity, and the first divergence points at the decision that changed.

## Components

```mermaid
flowchart LR
  subgraph Fixtures
    D[scenarios/support-v1.json<br/>dataset + order catalogue]
    C[cassettes/*.json<br/>schema: p38.cassette.v1]
  end
  UI[React Replay Studio] -->|X-API-Key| API[FastAPI]
  API --> AUTH[policy.authorize<br/>role gate]
  API --> LIB[library: validate and allowlist]
  API --> REP[replay/replayer.py]
  API --> REG[replay/regression.py]
  API --> STORE[(PostgreSQL<br/>check_runs)]
  REP --> ENG[agent/engine.py<br/>bounded loop]
  REG --> ENG
  REC[replay/recorder.py] --> ENG
  ENG --> GATE[policy.gate_proposal]
  ENG --> MODEL[agent/model.py<br/>scripted fixture]
  ENG --> TOOLS[agent/tools.py<br/>fixture tools]
  REP --> DIFF[replay/differ.py]
  REG --> DIFF
  D --> LIB
  C --> LIB
  REC --> C
  API --> OTEL[OpenTelemetry spans] --> JAEGER[Jaeger]
  API --> PROM[/metrics operator only/]
```

| Module | Responsibility |
| --- | --- |
| `contracts.py` | Strict Pydantic models for cassettes, steps, check requests and records, the error taxonomy, the digest, and the cassette JSON Schema. |
| `library.py` | Loads and validates the dataset and every cassette at start-up. Looks cassettes up by allowlisted ID only. |
| `policy.py` | Deny-by-default role permissions and the deterministic proposal gate (action allowlist, tenant scope, refund limit). |
| `agent/engine.py` | The bounded loop: strict proposal parsing, gate, bounded read retries, deadlines, step budget, unknown outcome for side effects. |
| `agent/model.py`, `agent/tools.py` | Fixture adapters behind the `ModelPort` and `ToolPort` protocols. |
| `agent/variants.py` | The stable build and the candidate with the seeded regression. |
| `replay/recorder.py` | Runs a scenario and captures a cassette. |
| `replay/replayer.py` | Replays a cassette with recorded adapters, reports input drift, checks the digest. |
| `replay/differ.py` | Step-by-step comparison, classification and truncation of the divergence list. |
| `replay/regression.py` | A live run of a build over recorded inputs, diffed against the cassette. |
| `store.py` | Durable check records, tenant-scoped idempotency and reconciliation of interrupted checks. |
| `main.py` | Routes, authentication, role and tenant checks, idempotent submission, metrics and the source allowlist. |

## Check lifecycle

```mermaid
sequenceDiagram
  participant U as Engineer
  participant A as API
  participant S as Store
  participant E as Engine
  U->>A: POST /api/v1/checks/regression (Idempotency-Key)
  A->>A: authorize(check), identity match, cassette lookup
  A->>S: begin (in_progress) or return the stored check
  alt capacity exhausted
    A-->>U: 429 CAPACITY_EXHAUSTED
  else new check
    A->>E: run build over recorded inputs
    E-->>A: trace (steps, status)
    A->>A: differ.diff_steps(cassette, trace)
    A->>S: finish (completed, verdict, diff)
    A-->>U: 201 with verdict and diff
  end
```

## Engine rules
1. Each model output is parsed as strict JSON with a known action, no extra keys and validated arguments. Anything else is an invalid proposal and the loop continues.
2. The tenant comes from the credential, never from the proposal. The gate runs before every tool.
3. Read tools retry up to `max_retries`, within the run deadline. A side-effecting tool is attempted once; a timeout is `unknown_outcome` and the run stops.
4. The run stops with a named status: `completed`, `budget_exhausted`, `deadline_exceeded`, `dependency_timeout` or `unknown_outcome`.
5. Time is simulated from fixed latencies, so deadline outcomes are identical on every run.

## Persistence and retention
`check_runs` stores one JSONB record per check. Prompts are kept as SHA-256 digests only. Tool
results are kept because the cassette must re-drive the run; the fixture catalogue has no real
personal data. See `docs/threat-model.md` for the residual risks.

## Deployment
Docker Compose runs `db`, `api`, `ui` and Jaeger. The `test` profile runs the backend pytest suite
against a tmpfs Postgres and the frontend unit tests. The Azure Bicep template in
`deploy/azure/` describes a Container Apps layout that was not deployed or verified here.
