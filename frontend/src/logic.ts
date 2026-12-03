// Pure presentation logic for replays: row alignment, step labels, headlines. Free of React so it can be unit tested.
import type { CheckRun, Divergence, DiffReport, Step } from "./types";

export type RowState = "match" | "diverged" | "missing-live" | "extra-live";
export type AlignedRow = { index: number; recorded: Step | null; live: Step | null; state: RowState; divergences: Divergence[] };

// Rows pair recorded and live steps by index. A row is diverged when the diff names its index.
export function alignRows(recorded: Step[], live: Step[], divergences: Divergence[]): AlignedRow[] {
  const total = Math.max(recorded.length, live.length);
  return Array.from({ length: total }, (_, index) => {
    const left = recorded[index] ?? null;
    const right = live[index] ?? null;
    const own = divergences.filter((item) => item.index === index);
    let state: RowState = "match";
    if (own.length > 0) state = "diverged";
    if (left && !right) state = "missing-live";
    if (!left && right) state = "extra-live";
    return { index, recorded: left, live: right, state, divergences: own };
  });
}

export function stepLabel(step: Step | null): string {
  if (!step) return "No step";
  switch (step.kind) {
    case "model": return "Model call";
    case "proposal": return step.verdict === "invalid" ? "Proposal rejected by schema" : `Proposal: ${step.action}`;
    case "tool": return `Tool: ${step.tool}`;
    case "final": return `Final: ${step.status.replace(/_/g, " ")}`;
  }
}

export function stepDetail(step: Step | null): string {
  if (!step) return "";
  switch (step.kind) {
    case "model": return `prompt ${step.prompt_sha256.slice(0, 12)} | ${step.latency_ms} ms`;
    case "proposal": return step.verdict === "allowed" ? "gate: allowed" : `gate: ${step.verdict} (${step.reason})`;
    case "tool": return step.attempts.map((attempt) => `#${attempt.attempt} ${attempt.outcome}`).join(", ") + ` -> ${step.outcome.replace(/_/g, " ")}`;
    case "final": return step.answer ?? "no answer";
  }
}

export const categoryLabels: Record<string, string> = {
  input_drift: "Input drift",
  decision_changed: "Decision changed",
  output_changed: "Output changed",
  outcome_changed: "Outcome changed",
  structure: "Structure changed",
};

export function categoryLabel(category: string): string {
  return categoryLabels[category] ?? category;
}

export function headline(diff: DiffReport | null): string {
  if (!diff) return "No diff for this check.";
  if (diff.identical) return `Identical to the cassette: all ${diff.compared_steps} steps match.`;
  const first = diff.first_divergence_index ?? 0;
  const plural = diff.divergence_count === 1 ? "" : "s";
  return `${diff.divergence_count} divergence${plural}; the first is at step ${first + 1}.`;
}

export function determinismLabel(run: Pick<CheckRun, "determinism">): string {
  if (!run.determinism) return "Not applicable to a regression check";
  return run.determinism.match ? "Digest matches the cassette" : "Digest differs from the cassette";
}

export function verdictLabel(verdict: CheckRun["verdict"], status: CheckRun["status"]): string {
  if (status === "in_progress") return "Running";
  if (status === "unknown_outcome") return "Unknown outcome";
  return verdict === "pass" ? "Pass" : "Fail";
}

export function nextReveal(current: number, total: number): number {
  return Math.min(total, current + 1);
}

export function revealedRows<T>(rows: T[], revealed: number): T[] {
  return rows.slice(0, Math.max(0, revealed));
}

export function divergencesUpTo(divergences: Divergence[], revealed: number): Divergence[] {
  return divergences.filter((item) => item.index < revealed);
}

export function severityRank(severity: Divergence["severity"]): number {
  return { high: 0, medium: 1, low: 2 }[severity];
}

// Quiz scoring. Only the selected option of each question counts; unanswered questions score zero.
export function scoreQuiz(questions: { correct: number }[], answers: Record<number, number>): number {
  return questions.filter((question, index) => answers[index] === question.correct).length;
}

export function allAnswered(questionCount: number, answers: Record<number, number>): boolean {
  return Object.keys(answers).length === questionCount;
}
