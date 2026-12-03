import { describe, expect, test } from "vitest";
import { alignRows, categoryLabel, determinismLabel, divergencesUpTo, headline, nextReveal, revealedRows, stepDetail, stepLabel, verdictLabel } from "./logic";
import type { Divergence, DiffReport, FinalStep, ModelStep, ProposalStep, Step } from "./types";

const model: ModelStep = { kind: "model", index: 0, prompt_sha256: "a".repeat(64), output_text: "{}", latency_ms: 30 };
const proposal: ProposalStep = { kind: "proposal", index: 1, action: "issue_refund", args: {}, verdict: "denied", reason: "REFUND_OVER_LIMIT" };
const final: FinalStep = { kind: "final", index: 2, status: "completed", answer: "needs review" };

const divergence = (index: number, category: Divergence["category"] = "decision_changed"): Divergence => ({
  index, step_kind: "proposal", path: "verdict", category, severity: "high", expected: "denied", actual: "allowed",
});

describe("alignRows", () => {
  test("pairs steps by index and marks the diverged row", () => {
    const live: Step[] = [model, { ...proposal, verdict: "allowed", reason: "OK" }, final];
    const rows = alignRows([model, proposal, final], live, [divergence(1)]);
    expect(rows.map((row) => row.state)).toEqual(["match", "diverged", "match"]);
    expect(rows[1].divergences).toHaveLength(1);
  });

  test("a missing live step is missing-live and an extra live step is extra-live", () => {
    const shorter = alignRows([model, proposal, final], [model], []);
    expect(shorter[1].state).toBe("missing-live");
    expect(shorter[2].state).toBe("missing-live");
    const longer = alignRows([model], [model, proposal], []);
    expect(longer[1].state).toBe("extra-live");
  });

  test("identical traces give only matching rows", () => {
    expect(alignRows([model, final], [model, final], []).every((row) => row.state === "match")).toBe(true);
  });
});

describe("labels", () => {
  test("step labels name the decision and tool", () => {
    expect(stepLabel(model)).toBe("Model call");
    expect(stepLabel(proposal)).toBe("Proposal: issue_refund");
    expect(stepLabel({ ...proposal, verdict: "invalid", reason: "SCHEMA_INVALID" })).toBe("Proposal rejected by schema");
    expect(stepLabel(final)).toBe("Final: completed");
    expect(stepLabel(null)).toBe("No step");
  });

  test("step detail shows the gate reason and the attempt outcomes", () => {
    expect(stepDetail(proposal)).toContain("REFUND_OVER_LIMIT");
    expect(stepDetail({ kind: "tool", index: 3, tool: "lookup_order", args: {}, outcome: "ok", elapsed_ms: 80,
      attempts: [{ attempt: 1, outcome: "timeout", latency_ms: 500, result: null }, { attempt: 2, outcome: "ok", latency_ms: 40, result: {} }] }))
      .toBe("#1 timeout, #2 ok -> ok");
  });

  test("category labels fall back to the raw name", () => {
    expect(categoryLabel("input_drift")).toBe("Input drift");
    expect(categoryLabel("novel")).toBe("novel");
  });

  test("verdict labels cover running and unknown outcomes", () => {
    expect(verdictLabel(null, "in_progress")).toBe("Running");
    expect(verdictLabel(null, "unknown_outcome")).toBe("Unknown outcome");
    expect(verdictLabel("pass", "completed")).toBe("Pass");
    expect(verdictLabel("fail", "completed")).toBe("Fail");
  });

  test("determinism label reports match and mismatch", () => {
    expect(determinismLabel({ determinism: null })).toContain("Not applicable");
    expect(determinismLabel({ determinism: { recorded_digest: "a", replayed_digest: "a", match: true } })).toContain("matches");
    expect(determinismLabel({ determinism: { recorded_digest: "a", replayed_digest: "b", match: false } })).toContain("differs");
  });
});

describe("headline", () => {
  const base: DiffReport = { identical: true, compared_steps: 3, divergence_count: 0, first_divergence_index: null, categories: {}, divergences: [], truncated: false };

  test("identical diffs say so", () => {
    expect(headline(base)).toBe("Identical to the cassette: all 3 steps match.");
    expect(headline(null)).toBe("No diff for this check.");
  });

  test("divergences name the first step, counted from one", () => {
    expect(headline({ ...base, identical: false, divergence_count: 1, first_divergence_index: 1 })).toBe("1 divergence; the first is at step 2.");
    expect(headline({ ...base, identical: false, divergence_count: 6, first_divergence_index: 1 })).toBe("6 divergences; the first is at step 2.");
  });
});

describe("animation state", () => {
  test("nextReveal advances one row at a time and stops at the total", () => {
    expect(nextReveal(0, 3)).toBe(1);
    expect(nextReveal(2, 3)).toBe(3);
    expect(nextReveal(3, 3)).toBe(3);
  });

  test("only revealed rows and divergences are shown", () => {
    expect(revealedRows(["a", "b", "c"], 2)).toEqual(["a", "b"]);
    expect(revealedRows(["a"], -1)).toEqual([]);
    expect(divergencesUpTo([divergence(0), divergence(2)], 2).map((item) => item.index)).toEqual([0]);
  });
});
