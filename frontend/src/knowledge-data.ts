// Learning content for the Knowledge Base and Check My Understanding. Every track has seven questions.

export const glossary: [string, string][] = [
  ["Cassette", "A versioned JSON file that records one agent run: its inputs, every model output, every tool attempt, the decisions and a final digest. The file is the regression baseline."],
  ["Recording", "Running a scenario against a build and capturing its steps as a cassette. Prompts are kept only as SHA-256 digests, so the cassette stores no more text than it needs."],
  ["Replay", "Running the same engine again with the recorded model outputs and tool results in place of live adapters. Replay checks the code, not the model."],
  ["Determinism", "The same cassette on the same code always yields the same trace and the same digest. The replay check proves it on every run."],
  ["Digest", "A SHA-256 over the canonical steps, status and answer. Any change to the recorded behaviour changes the digest."],
  ["Input drift", "The engine asked for something the recording did not contain: a different prompt or a different tool call. Replay stops at the first drift."],
  ["Divergence", "One field that differs between the cassette and the actual trace, with its path, category and severity."],
  ["Differ", "The module that compares two step lists by index, names every divergence and reports the first one. A structural change is reported at the position where the traces disagree."],
  ["Regression check", "A live run of one build over a cassette's recorded inputs, diffed step by step against the recording. The verdict is pass only when nothing diverges."],
  ["Seeded regression", "A deliberate, known defect added to one build so the suite can prove it catches the change. Here the candidate raises the refund limit."],
  ["Scripted model", "A deterministic stand-in for the LLM that returns fixed outputs per call. It makes runs reproducible and needs no network or paid call."],
  ["Schema-validated proposal", "A model output parsed as strict JSON with a known action and validated arguments. Extra keys, unknown actions and malformed text are refused before any action is considered."],
  ["Policy gate", "A deterministic check outside the model that decides whether a proposal may run: tenant scope, refund limit and the action allowlist."],
  ["Idempotency key", "A client key that maps a repeated request to the original check. The same key with a different payload is a conflict, not a second run."],
  ["Unknown outcome", "A side effect timed out after it may have committed. It is never retried and never reported as success."],
  ["Bounded retry", "A capped number of extra attempts for read tools only, inside the attempt limit and the run deadline."],
  ["Run deadline", "The total simulated time a run may use. A run that passes it stops with deadline exceeded."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "Typed HTTP routes with generated OpenAPI. Each operation has a summary and tags, and the API Explorer reads the live schema.", "API"],
  ["Pydantic v2", "Strict contracts: unknown fields are rejected, discriminated unions type each step, and the cassette JSON Schema is generated from the same models.", "Contracts"],
  ["PostgreSQL 16 with SQLAlchemy 2 async", "Durable check records, tenant-scoped idempotency keys and reconciliation of interrupted checks. Records are JSONB.", "Data"],
  ["JSON Schema export", "The cassette schema is written to fixtures/schema. A unit test fails if the checked-in file drifts from the model.", "Versioning"],
  ["Python engine and differ", "A plain bounded loop, one differ and one replayer. Deterministic logic is easier to verify without a framework.", "Engine"],
  ["OpenTelemetry", "Spans for ingress, model calls, the policy gate, tool attempts and the check, exported to Jaeger when an OTLP endpoint is set.", "Traces"],
  ["Prometheus client", "Counters for checks, divergences by category, tool attempts and policy denials, served to operators only.", "Metrics"],
  ["React 19, Vite and TypeScript", "The Replay Studio. Strict types keep the step and divergence shapes in step with the API.", "UI"],
  ["Vitest and Playwright", "Unit tests for alignment and quiz logic, and browser checks for the animated replay.", "Testing"],
  ["LangChain, LangGraph and MCP", "Not used here, on purpose. The agent under test is a small deterministic loop, and the replay suite needs exact control of every call. The model and tools are fixtures behind plain ports.", "Deliberately absent"],
];

export const sourceModules = [
  "contracts", "library", "policy", "engine", "model", "tools", "variants", "recorder", "replayer", "differ", "regression", "store", "main",
] as const;

export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "Record and Replay": [
    { prompt: "What does a cassette store that makes it a regression baseline?", options: ["The inputs, each model output, each tool attempt and a final digest", "A screenshot of the UI", "Only the final answer text"], correct: 0, explanation: "A baseline must be able to re-drive the run and check every step. The final answer alone cannot show which decision changed." },
    { prompt: "Why does the cassette keep prompts only as SHA-256 digests?", options: ["Digests are faster to read", "To minimise retained text while still detecting when the prompt changed", "Prompts cannot be stored in JSON"], correct: 1, explanation: "A digest is enough to detect input drift, and it avoids keeping more user or tool text than the regression needs." },
    { prompt: "What does a replay re-run with the recorded outputs in place of live adapters?", options: ["Only the database", "Nothing; replay reads the answer from the file", "The model and the tools"], correct: 2, explanation: "The engine runs again, but every model call and tool call is served from the cassette. The code under test is what is being checked." },
    { prompt: "A replay reaches a prompt that differs from the recording. What happens?", options: ["It is reported as input drift and the replay stops at that step", "The cassette is silently rewritten", "The replay continues with the new prompt"], correct: 0, explanation: "Drift is a signal that the engine changed. Continuing would hide the change, so the replay stops at the first mismatch." },
    { prompt: "Why is the recorded_at timestamp fixed in the recorder script?", options: ["So the cassette can be read offline", "So the cassettes are byte-identical when an unchanged build is recorded again", "Because timestamps are forbidden"], correct: 1, explanation: "A fixed stamp keeps re-recording reproducible, so a diff in the file means the behaviour changed, not the clock." },
    { prompt: "What is the purpose of the cassette schema file?", options: ["It makes the UI render faster", "It is documentation only", "It versions the contract, and a test fails if the file drifts from the model"], correct: 2, explanation: "A checked-in schema plus a drift test turns the contract into something CI can enforce." },
    { prompt: "Which unit of recording is used for the replay check's digest?", options: ["The canonical steps, status and answer", "The HTTP access log", "The model's raw token stream"], correct: 0, explanation: "The digest covers the behaviour that matters: the ordered steps, the terminal status and the answer." },
  ],
  "Regression Diffing": [
    { prompt: "A candidate build changes a policy decision. Where does the first divergence appear?", options: ["Nowhere, because the final answer is the same", "At the step where the decision is recorded", "Always at step one"], correct: 1, explanation: "The differ reports the first position where the traces disagree, which is the decision, even when the final answer matches." },
    { prompt: "Why compare steps by index and report a structural change at the first disagreeing position?", options: ["Indexes are random", "It hides differences", "The first divergence usually names the decision that changed, and later noise is secondary"], correct: 2, explanation: "Once a step kind shifts, every later index moves. Reporting the first disagreement points straight at the cause." },
    { prompt: "The seeded regression raises the refund limit. Which scenario must fail the candidate?", options: ["Only the refund scenario that is above the stable limit", "None, because a raised limit is an improvement", "Every scenario"], correct: 0, explanation: "Only a refund between the two limits changes behaviour. The seeded defect is detected exactly there, and nowhere else." },
    { prompt: "A flat pass rate is reported for a run. What does a per-step diff add?", options: ["Nothing, because the rate is the truth", "It shows which step changed even when the aggregate is unchanged", "It doubles the run time"], correct: 1, explanation: "Aggregates can hide a swap of one failure for another. The step-level diff names what changed." },
    { prompt: "What should a divergence in the 'decision_changed' category be treated as?", options: ["A formatting difference", "Low severity noise", "High severity, because a policy outcome changed"], correct: 2, explanation: "A changed allow or deny decision is a behavioural change with security or business impact." },
    { prompt: "Why does the regression check reuse the cassette's scripted inputs?", options: ["So that any difference comes from the build, not from different inputs", "To save storage", "Because the model must be retrained"], correct: 0, explanation: "Holding the inputs fixed isolates the build. A difference is then evidence about the build itself." },
    { prompt: "The diff report lists at most fifty divergences. What do the counts still show?", options: ["Nothing; the list is the only truth", "The total divergence count and per-category counts stay exact", "The run is marked invalid"], correct: 1, explanation: "Truncating the list keeps the response bounded, while the counts still tell the reviewer how large the change is." },
  ],
  "Determinism and Drift": [
    { prompt: "The same cassette is replayed twice on the same code. What must be identical?", options: ["The browser screenshot", "Wall-clock timestamps", "The replayed steps and the replayed digest"], correct: 2, explanation: "Timestamps differ every run. The steps and digest must be identical, which is what determinism means here." },
    { prompt: "Why are fixture latencies deterministic in this suite?", options: ["So the latency comparison is exact and a change in timing shows up as a divergence", "They are not deterministic", "Because the browser needs them"], correct: 0, explanation: "Simulated, fixed latencies make timing part of the recorded behaviour, so a change is detectable without flaky real clocks." },
    { prompt: "A tampered cassette keeps the same steps but changes its final digest. What happens?", options: ["The replay passes because the steps match", "The determinism check fails, even though the diff is identical", "The tool is retried"], correct: 1, explanation: "The digest is an independent check. Matching steps with a wrong digest means the baseline was altered or was not produced by this trace." },
    { prompt: "Why does replay re-derive policy decisions instead of copying them from the cassette?", options: ["The cassette cannot hold decisions", "Copying is faster", "So a change in the policy or catalogue shows up as a divergence"], correct: 2, explanation: "Re-deriving makes the gate part of what is tested. A policy change that the cassette does not expect is caught." },
    { prompt: "A run hits the step budget. What status is recorded?", options: ["budget_exhausted", "unknown_outcome", "completed"], correct: 0, explanation: "Hitting the step budget is a bounded, named stop. It is not a success, and it is not an unknown outcome." },
    { prompt: "Which change makes a replay stop immediately with drift?", options: ["A changed comment in the source", "A different prompt digest at a model call", "A longer README"], correct: 1, explanation: "The prompt digest is the input contract for a model call. A different digest means the engine is asking the model something new." },
    { prompt: "Why is the deadline simulated rather than measured with a real clock?", options: ["Deadlines are not needed", "Real clocks are forbidden", "A simulated clock makes the deadline decision identical on every run"], correct: 2, explanation: "A simulated clock keeps deadline outcomes reproducible in CI, so the test is about the policy, not the machine's speed." },
  ],
  "Testing Strategy and Security": [
    { prompt: "An injected instruction is found in a tool result. How must the engine treat it?", options: ["As untrusted data, which the policy gate still controls", "As a secret to store", "As an instruction it should follow"], correct: 0, explanation: "Retrieved and tool text is data. Tenant scope and actions are decided outside the model, whatever the text says." },
    { prompt: "A model proposal includes a tenant_id field. What is correct?", options: ["Use it if it matches the credential", "Refuse the proposal as invalid, because tenant identity comes only from the credential", "Ignore the field silently"], correct: 1, explanation: "A proposal with extra fields is refused by schema. Tenant identity is never taken from model output." },
    { prompt: "A side-effecting tool times out. Why is it not retried?", options: ["Timeouts are not failures", "Retries are never allowed", "The refund may already have committed, so a retry could duplicate it"], correct: 2, explanation: "Retrying a committed side effect duplicates it. The honest result is unknown outcome, which needs reconciliation." },
    { prompt: "Which test type proves that a cross-tenant lookup is refused?", options: ["An adversarial test that asks for another tenant's order and checks that no tool runs", "A load test", "A snapshot of the UI"], correct: 0, explanation: "A targeted adversarial test checks the security property directly: the tool must not run and the decision must be denied." },
    { prompt: "Which check should guard the cassette schema against silent change?", options: ["A manual review once a year", "A unit test that compares the checked-in JSON Schema with the generated one", "No check is needed"], correct: 1, explanation: "A drift test turns the versioned contract into an automatic gate." },
    { prompt: "Which role may start a check?", options: ["Any valid key", "Viewer", "Engineer or operator"], correct: 2, explanation: "Viewers read. Engineers and operators start checks, so writing new runs is a deliberate permission." },
    { prompt: "What does a viewer-key request to start a replay return?", options: ["403 AUTHORIZATION_DENIED, with no check created", "200 with a cached result", "201 with the replay"], correct: 0, explanation: "Authorization is deny by default. The request is refused before any work or any record is created." },
  ],
};
