import { useEffect, useMemo, useState } from "react";
import { FastForward, GitCompare } from "lucide-react";
import { alignRows, categoryLabel, determinismLabel, divergencesUpTo, headline, nextReveal, revealedRows, stepDetail, stepLabel } from "./logic";
import type { CheckRun } from "./types";

const TICK_MS = 260;

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// The animated replay. Recorded and live steps are revealed one row at a time, and each row's divergences
// appear in the diff column as the row arrives. Mount with a key per check so the animation restarts.
export function ReplayStage({ run }: { run: CheckRun }) {
  const rows = useMemo(() => alignRows(run.recorded_steps, run.live_steps, run.diff?.divergences ?? []), [run]);
  const total = rows.length;
  const [revealed, setRevealed] = useState(() => (prefersReducedMotion() ? total : 0));

  useEffect(() => {
    if (prefersReducedMotion() || revealed >= total) return undefined;
    const timer = window.setTimeout(() => setRevealed((current) => nextReveal(current, total)), TICK_MS);
    return () => window.clearTimeout(timer);
  }, [revealed, total]);

  const visible = revealedRows(rows, revealed);
  const shownDivergences = divergencesUpTo(run.diff?.divergences ?? [], revealed);
  const percentDone = total === 0 ? 100 : Math.round((revealed / total) * 100);

  return <section className="card replay-stage" aria-label="Animated replay">
    <div className="card-heading">
      <div><span className="eyebrow">03 / REPLAY AND DIFF</span><h2>Recorded, live and diverged</h2></div>
      <GitCompare size={20} className="teal" />
    </div>
    <div className="stage-progress">
      <div className="progress-track" role="progressbar" aria-label="Replay progress" aria-valuemin={0}
        aria-valuemax={total} aria-valuenow={revealed}><span style={{ width: `${percentDone}%` }} /></div>
      <span className="muted small">Step {revealed} of {total}</span>
      {revealed < total && <button className="secondary small-button" onClick={() => setRevealed(total)}>
        <FastForward size={14} /> Skip animation</button>}
    </div>
    <div className="replay-head" aria-hidden="true"><span>Recorded (cassette)</span><span>Live (this check)</span><span>Diff</span></div>
    <ol className="replay-rows" aria-label="Step by step comparison">
      {visible.map((row) => <li key={row.index} className={`replay-row state-${row.state}`}
        aria-label={`Step ${row.index + 1}: ${row.state.replace("-", " ")}`} data-state={row.state}>
        <div className="replay-cell">
          <strong>{stepLabel(row.recorded)}</strong><small>{stepDetail(row.recorded)}</small>
        </div>
        <div className="replay-cell">
          <strong>{stepLabel(row.live)}</strong><small>{stepDetail(row.live)}</small>
        </div>
        <div className="replay-cell diff-cell">
          {row.divergences.length === 0
            ? <span className="match-mark">{row.state === "match" ? "match" : row.state.replace("-", " ")}</span>
            : row.divergences.map((item) => <span className={`divergence sev-${item.severity}`} key={`${item.index}-${item.path}`}>
              <b>{categoryLabel(item.category)}</b> <code>{item.path}</code>
              <small>{JSON.stringify(item.expected)} to {JSON.stringify(item.actual)}</small>
            </span>)}
        </div>
      </li>)}
    </ol>
    {run.diff && <div className="diff-summary" aria-label="Regression diff">
      <strong>{headline(run.diff)}</strong>
      <div className="chip-row">{Object.entries(run.diff.categories).map(([category, count]) =>
        <span className="chip" key={category}>{categoryLabel(category)}: {count}</span>)}
        {run.diff.identical && <span className="chip ok">no divergence</span>}
        {run.diff.truncated && <span className="chip">list truncated</span>}</div>
      {shownDivergences.length > 0 && <p className="muted small">{shownDivergences.length} divergence(s) shown so far.</p>}
    </div>}
    {run.determinism && <div className="determinism" aria-label="Determinism check">
      <span className={`status ${run.determinism.match ? "status-completed" : "status-unknown_outcome"}`}><span />{determinismLabel(run)}</span>
      <code>recorded {run.determinism.recorded_digest.slice(0, 16)}</code>
      <code>replayed {run.determinism.replayed_digest.slice(0, 16)}</code>
    </div>}
  </section>;
}
