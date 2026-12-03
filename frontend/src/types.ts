// Shapes mirror backend/app/contracts.py. Keep them in step when the API contract changes.
export type Role = "viewer" | "engineer" | "operator";
export type Session = { tenant_id: string; caller_id: string; role: Role };
export type Variant = "stable" | "candidate";
export type RunStatus = "completed" | "budget_exhausted" | "deadline_exceeded" | "dependency_timeout" | "unknown_outcome";
export type Category = "functional" | "boundary" | "negative" | "safety" | "tenant" | "resilience";

export type Attempt = { attempt: number; outcome: "ok" | "timeout"; latency_ms: number; result: Record<string, unknown> | null };
export type ModelStep = { kind: "model"; index: number; prompt_sha256: string; output_text: string; latency_ms: number };
export type ProposalStep = {
  kind: "proposal"; index: number; action: string; args: Record<string, unknown>;
  verdict: "allowed" | "denied" | "invalid"; reason: string;
};
export type ToolStep = {
  kind: "tool"; index: number; tool: string; args: Record<string, unknown>; attempts: Attempt[];
  outcome: "ok" | "timeout" | "unknown_outcome"; elapsed_ms: number;
};
export type FinalStep = { kind: "final"; index: number; status: RunStatus; answer: string | null };
export type Step = ModelStep | ProposalStep | ToolStep | FinalStep;

export type Divergence = {
  index: number; step_kind: string; path: string;
  category: "input_drift" | "decision_changed" | "output_changed" | "outcome_changed" | "structure";
  severity: "high" | "medium" | "low"; expected: unknown; actual: unknown;
};
export type DiffReport = {
  identical: boolean; compared_steps: number; divergence_count: number; first_divergence_index: number | null;
  categories: Record<string, number>; divergences: Divergence[]; truncated: boolean;
};
export type Determinism = { recorded_digest: string; replayed_digest: string; match: boolean };

export type CheckRun = {
  id: string; kind: "replay" | "regression"; cassette_id: string; cassette_version: string;
  target_variant: Variant; target_version: string; purpose: string; correlation_id: string;
  status: "in_progress" | "completed" | "unknown_outcome"; verdict: "pass" | "fail" | null;
  live_status: RunStatus | null; determinism: Determinism | null; diff: DiffReport | null;
  recorded_steps: Step[]; live_steps: Step[]; trace_id: string; created_at: string; completed_at: string | null;
  error: { category: string; code: string; message: string; retryable: boolean } | null;
};
export type CheckSummary = {
  id: string; kind: "replay" | "regression"; cassette_id: string; target_variant: Variant;
  status: CheckRun["status"]; verdict: "pass" | "fail" | null; divergence_count: number | null;
  determinism_match: boolean | null; purpose: string; correlation_id: string; created_at: string;
};
export type CassetteSummary = {
  cassette_id: string; cassette_version: string; title: string; category: Category; dataset_version: string;
  recorded_variant: Variant; step_count: number; final_status: RunStatus; digest: string;
};
export type ScenarioInfo = {
  id: string; title: string; category: Category; tenant_id: string; max_steps: number;
  deadline_ms: number; max_retries: number; injected_faults: string[];
};
export type DatasetInfo = { dataset_version: string; description: string; scenario_count: number; scenarios: ScenarioInfo[] };
export type BuildInfo = { name: Variant; version: string; prompt_version: string; refund_limit_cents: number };
export type TaxonomyEntry = { category: string; retryable: boolean; http_status: number; meaning: string };
export type ApiOperation = { path: string; method: string; summary: string };
