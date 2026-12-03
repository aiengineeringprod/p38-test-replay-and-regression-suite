import { BookOpen, CheckCircle2, Code2, GitCompare, Layers, RotateCcw, ShieldCheck } from "lucide-react";
import { glossary, sourceModules, tools } from "./knowledge-data";

const moduleCaptions: Record<string, string> = {
  contracts: "Versioned cassette, run and diff contracts. Every model forbids unknown fields, and the cassette JSON Schema is generated from them.",
  library: "Loads the scenario dataset and the cassettes, validates each against the schema, and allowlists identifiers.",
  policy: "Role gate (deny by default) and the deterministic proposal gate: action allowlist, tenant scope and refund limit.",
  engine: "The bounded agent loop: strict proposal parsing, the policy gate, bounded retries, deadlines and unknown-outcome handling.",
  model: "The scripted fixture model. It returns fixed outputs per call, so runs are reproducible with no network call.",
  tools: "Fixture tools over an order catalogue, with scripted timeouts that drive the resilience scenarios.",
  variants: "The stable build and the candidate. The candidate carries the seeded regression: a higher refund limit.",
  recorder: "Runs a scenario against a build and captures the steps, inputs and digest as a cassette.",
  replayer: "Replays a cassette through the same engine with recorded outputs. Reports input drift and checks the digest.",
  differ: "Compares two step lists by index. Names every divergence with its path, category and severity.",
  regression: "A live run of a build over a cassette's recorded inputs, diffed against the recording.",
  store: "Durable check records in PostgreSQL, tenant-scoped idempotency and reconciliation of interrupted checks.",
  main: "FastAPI routes, authentication, role checks, idempotent submission, metrics and the allowlisted source endpoint.",
};

export function ReplayLoop() {
  const steps = ["Record", "Cassette", "Replay", "Differ", "Verdict"];
  return <figure className="retry-flow card eval-loop" aria-label="Record and replay loop">
    <svg viewBox="0 0 860 190" role="img" aria-labelledby="loop-title">
      <title id="loop-title">A scenario is recorded to a cassette, replayed through the same engine, and compared step by step by the differ. A verdict follows.</title>
      <path className="flow-track" d="M70 80 H790" />
      <path className="flow-pulse" d="M70 80 H790" />
      {steps.map((label, index) => {
        const x = 70 + index * 180;
        return <g key={label}>
          <rect x={x - 50} y={57} width={100} height={46} rx={10} className={index === 3 ? "node-back" : "node-step"} />
          <text x={x} y={85} textAnchor="middle" className="svg-label">{label}</text>
        </g>;
      })}
      <path className="flow-return" d="M430 113 C430 165 250 165 250 113" />
      <text x={430} y={176} textAnchor="middle" className="svg-caption">A drift or a divergence sends the check back to the cassette for a named cause</text>
    </svg>
    <figcaption>Recording is done once per build. Replay and the regression check run on every change.</figcaption>
  </figure>;
}

export function Architecture() {
  return <div className="architecture" aria-label="Ingress, engine, gate and differ">
    {[["01", "Ingress", "Credential sets tenant"], ["02", "Engine", "Bounded steps, retries"],
      ["03", "Gate", "Schema, tenant, refund limit"], ["04", "Differ", "Step-by-step verdict"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <span className="flow-arrow" aria-hidden="true">&rarr;</span>}
      </div>,
    )}
  </div>;
}

export function RegressionFlow() {
  return <figure className="card regression-figure">
    <svg viewBox="0 0 760 150" role="img" aria-labelledby="diff-title">
      <title id="diff-title">The recorded cassette and a live candidate run are compared step by step</title>
      <rect x={30} y={40} width={180} height={70} rx={12} className="node-step" />
      <text x={120} y={70} textAnchor="middle" className="svg-label">Cassette</text>
      <text x={120} y={92} textAnchor="middle" className="svg-caption">recorded steps</text>
      <rect x={550} y={40} width={180} height={70} rx={12} className="node-back" />
      <text x={640} y={70} textAnchor="middle" className="svg-label">Live candidate</text>
      <text x={640} y={92} textAnchor="middle" className="svg-caption">same inputs</text>
      <path className="flow-track" d="M215 75 H540" />
      <path className="flow-pulse" d="M215 75 H540" />
      <text x={380} y={60} textAnchor="middle" className="svg-caption">compared by step index</text>
      <text x={380} y={128} textAnchor="middle" className="svg-caption">the first divergence names the decision that changed</text>
    </svg>
    <figcaption>Same inputs, different build. Any difference is evidence about the build itself.</figcaption>
  </figure>;
}

export function DeterminismFlow() {
  return <figure className="card regression-figure determinism-figure">
    <svg viewBox="0 0 760 130" role="img" aria-labelledby="det-title">
      <title id="det-title">Replaying a cassette twice gives the same steps and the same digest</title>
      <rect x={30} y={36} width={150} height={60} rx={12} className="node-step" />
      <text x={105} y={62} textAnchor="middle" className="svg-label">Replay 1</text>
      <text x={105} y={82} textAnchor="middle" className="svg-caption">digest A</text>
      <rect x={300} y={36} width={160} height={60} rx={12} className="node-step" />
      <text x={380} y={62} textAnchor="middle" className="svg-label">Cassette</text>
      <text x={380} y={82} textAnchor="middle" className="svg-caption">recorded digest</text>
      <rect x={580} y={36} width={150} height={60} rx={12} className="node-step" />
      <text x={655} y={62} textAnchor="middle" className="svg-label">Replay 2</text>
      <text x={655} y={82} textAnchor="middle" className="svg-caption">digest A</text>
      <path className="flow-track" d="M185 66 H295" />
      <path className="flow-track" d="M465 66 H575" />
    </svg>
    <figcaption>Equal digests on every run is the determinism proof. A mismatch means the trace or the baseline changed.</figcaption>
  </figure>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P38</span>
      <h1>{page}</h1><p>Replay what the agent did, prove the replay is deterministic, and name the step where a build changed.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">CHAPTER 29 / TESTING</span>
        <h2>Record once.<br />Replay exactly.<br />Diff every step.</h2>
        <p>Agent runs are recorded as versioned cassettes that hold the inputs, every model output, every tool attempt and the decisions. A replay drives the same engine with the recorded outputs and must reproduce the same digest. A regression check runs a new build over the same inputs and reports each step that changed, so a seeded refund-limit regression fails exactly the scenario it touches.</p></div>
        <RotateCcw size={100} strokeWidth={1} /></article>
      <Architecture />
      <ReplayLoop />
      <DeterminismFlow />
      <RegressionFlow />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>Cassettes are contracts</h2>
          <p>Each cassette is validated against a JSON Schema generated from the Python models. A drift test keeps the file and the code in step.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>The gate is not the model</h2>
          <p>Tenant scope and refund limits are decided by deterministic rules. Tool results are rendered as untrusted data.</p></article>
        <article className="card"><Layers className="teal" /><h2>Retries are bounded and honest</h2>
          <p>Read tools retry inside a count and a deadline. A timed-out refund is an unknown outcome and is never retried.</p></article>
        <article className="card"><GitCompare className="teal" /><h2>Regressions are named</h2>
          <p>The diff gives the path, category and severity of each change and the first step where the behaviour moved.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Evidence has limits</h2>
          <p>The model and the tools are fixtures, and time is simulated. The suite proves the harness and the engine, not a live model's quality.</p></article>
      </div></>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend modules, read from the API container. Configuration, keys and environment files are never exposed.</p></div></div>
      <div className="tabs">{sourceModules.map((name) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
      <div className="code-caption">{moduleCaptions[module]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}
