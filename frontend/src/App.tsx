import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, BookOpen, Braces, ChevronRight, CircleHelp, Code2, ExternalLink, GitCompare, Info, Layers, LogOut, Play, RotateCcw, Send, ShieldCheck, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { QrCode } from "lucide-react";
import { ReplayStage } from "./ReplayStage";
import { categoryLabel, determinismLabel, headline, verdictLabel } from "./logic";
import type { ApiOperation, BuildInfo, CassetteSummary, CheckRun, CheckSummary, DatasetInfo, Session, TaxonomyEntry, Variant } from "./types";

const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const workspacePages = ["Replay Studio", "Check History"];

export function VerdictPill({ verdict, status }: { verdict: CheckRun["verdict"]; status: CheckRun["status"] }) {
  const label = verdictLabel(verdict, status);
  const tone = status === "in_progress" ? "running" : verdict === "pass" ? "completed" : "unknown_outcome";
  return <span className={`status status-${tone}`} role="status"><span />{label}</span>;
}

export default function App() {
  const [page, setPage] = useState("Replay Studio");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dataset, setDataset] = useState<DatasetInfo | null>(null);
  const [cassettes, setCassettes] = useState<CassetteSummary[]>([]);
  const [builds, setBuilds] = useState<BuildInfo[]>([]);
  const [taxonomy, setTaxonomy] = useState<TaxonomyEntry[]>([]);
  const [checks, setChecks] = useState<CheckSummary[]>([]);
  const [activeRun, setActiveRun] = useState<CheckRun | null>(null);
  const [cassetteId, setCassetteId] = useState("refund-over-limit");
  const [variant, setVariant] = useState<Variant>("candidate");
  const [purpose, setPurpose] = useState("Pre-release regression check");
  const [correlation, setCorrelation] = useState("release-candidate");
  const [module, setModule] = useState("engine");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(`${data.error?.code || response.status}: ${data.error?.message || "Request failed"}`);
    return data;
  }, [key]);

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    void Promise.all([
      api<DatasetInfo>("/api/v1/dataset"), api<CassetteSummary[]>("/api/v1/cassettes"),
      api<BuildInfo[]>("/api/v1/builds"), api<TaxonomyEntry[]>("/api/v1/taxonomy"), api<CheckSummary[]>("/api/v1/checks"),
    ]).then(([data, cassetteList, buildList, taxonomyList, history]) => {
      if (disposed) return;
      setDataset(data); setCassettes(cassetteList); setBuilds(buildList); setTaxonomy(taxonomyList); setChecks(history);
      if (cassetteList.length > 0 && !cassetteList.some((item) => item.cassette_id === "refund-over-limit")) setCassetteId(cassetteList[0].cassette_id);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Loading failed");
    });
    return () => { disposed = true; };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => {
      if (!disposed) setSource(result.source);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Source loading failed");
    });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    fetch("/openapi.json").then((response) => response.json()).then((schema: { paths: Record<string, Record<string, { summary?: string }>> }) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "OpenAPI loading failed");
    });
    return () => { disposed = true; };
  }, [page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed"); }
    finally { setBusy(false); }
  };

  const canCheck = session?.role === "engineer" || session?.role === "operator";

  const runCheck = async (kind: "replay" | "regression") => {
    if (!session) return;
    setBusy(true); setError("");
    try {
      const body: Record<string, unknown> = {
        tenant_id: session.tenant_id, caller_id: session.caller_id, purpose, correlation_id: correlation, cassette_id: cassetteId,
      };
      if (kind === "regression") body.target_variant = variant;
      const run = await api<CheckRun>(`/api/v1/checks/${kind}`, {
        method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify(body),
      });
      setActiveRun(run);
      setChecks((previous) => [{
        id: run.id, kind: run.kind, cassette_id: run.cassette_id, target_variant: run.target_variant, status: run.status,
        verdict: run.verdict, divergence_count: run.diff?.divergence_count ?? null,
        determinism_match: run.determinism?.match ?? null, purpose: run.purpose, correlation_id: run.correlation_id,
        created_at: run.created_at,
      }, ...previous.filter((item) => item.id !== run.id)]);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Check failed"); }
    finally { setBusy(false); }
  };

  const openCheck = async (id: string) => {
    setError("");
    try { setActiveRun(await api<CheckRun>(`/api/v1/checks/${id}`)); setPage("Replay Studio"); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not open check"); }
  };

  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;

  const selectedCassette = cassettes.find((item) => item.cassette_id === cassetteId);
  const regressions = checks.filter((item) => item.kind === "regression" && item.verdict === "fail").length;
  const divergenceTotal = checks.reduce((sum, item) => sum + (item.divergence_count ?? 0), 0);

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Layers size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">38</span><div>Replay and Regression<small>Volume 05 / Project 38</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {workspacePages.map((label, index) => nav(label, [GitCompare, QrCode, Activity][index]))}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {knowledgePages.map((label, index) => nav(label, [Info, QrCode, Code2, Layers, BookOpen, Braces][index], true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} / ${session.role}` : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setDataset(null); setCassettes([]); setBuilds([]); setTaxonomy([]); setChecks([]); setActiveRun(null); setSource("");
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P38</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Deny by default</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your replay workspace</strong><p>Use P38_API_KEY from your local .env. The key stays in memory and is cleared on refresh. A viewer key can read cassettes and checks but cannot start one.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {page === "Replay Studio" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">PROJECT 38 / TEST REPLAY AND REGRESSION</span><h1>Replay the cassette. Diff the build.</h1>
            <p>Pick a recorded run. Replay it to prove the engine reproduces the same digest, or run a build over its inputs and see every step that changed.</p></div>
            <span className="chapter-tag"><RotateCcw size={14} /> Chapter 29</span></div>
          <div className="stat-grid">
            {[["CASSETTES", cassettes.length ? String(cassettes.length).padStart(2, "0") : "--", `Dataset ${dataset?.dataset_version ?? "support-v1"}`, Layers],
              ["BUILDS", String(builds.length).padStart(2, "0"), "Stable and candidate", ShieldCheck],
              ["CHECKS", String(checks.length).padStart(2, "0"), "In your tenant, latest first", Activity],
              ["FAILED REGRESSIONS", String(regressions).padStart(2, "0"), `${divergenceTotal} divergence(s) recorded`, GitCompare]].map(([label, value, caption]) =>
                <article className="stat-card" key={String(label)}><span>{String(label)}</span><strong>{String(value)}</strong><small>{String(caption)}</small></article>)}
          </div>
          <div className="lab-grid">
            <article className="card configuration">
              <div className="card-heading"><div><span className="eyebrow">01 / CHOOSE AND CHECK</span><h2>Replay or regression check</h2></div><Send size={20} className="teal" /></div>
              <label className="purpose-label">Cassette<select aria-label="Cassette" value={cassetteId} onChange={(event) => setCassetteId(event.target.value)}>
                {cassettes.map((item) => <option key={item.cassette_id} value={item.cassette_id}>{item.cassette_id} ({categoryLabel(item.category)})</option>)}</select></label>
              {selectedCassette && <p className="muted small">{selectedCassette.title}. {selectedCassette.step_count} recorded steps, final status {selectedCassette.final_status.replace(/_/g, " ")}. Digest {selectedCassette.digest.slice(0, 12)}.</p>}
              <div className="variant-strip" role="radiogroup" aria-label="Target build">
                {(["stable", "candidate"] as Variant[]).map((item) => <button key={item} role="radio" aria-checked={variant === item}
                  className={`provider-card ${variant === item ? "active" : ""}`} onClick={() => setVariant(item)}>
                  <strong>{item === "stable" ? "Stable build" : "Candidate (seeded regression)"}</strong>
                  <small>{builds.find((build) => build.name === item)?.version ?? item}, refund limit {(builds.find((build) => build.name === item)?.refund_limit_cents ?? 0) / 100} USD</small></button>)}
              </div>
              <div className="form-grid">
                <label>Purpose<input aria-label="Purpose" value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
                <label>Correlation ID<input aria-label="Correlation ID" value={correlation} maxLength={64} onChange={(event) => setCorrelation(event.target.value)} /></label>
              </div>
              <p className="muted small">Replay uses the cassette's own build and checks determinism. A regression check runs the chosen build over the same recorded inputs.</p>
              <div className="boundary-note"><ShieldCheck size={15} /><p>Results keep redacted content only. Prompts are stored as digests. The model and tools are fixtures.</p></div>
              <div className="button-row">
                <button className="primary send-button" disabled={!session || !canCheck || busy || !purpose.trim()} onClick={() => { void runCheck("replay"); }}>
                  <Play size={13} /> {busy ? "Working..." : "Replay deterministically"}</button>
                <button className="secondary send-button" aria-label="Run regression check" disabled={!session || !canCheck || busy || !purpose.trim()} onClick={() => { void runCheck("regression"); }}>
                  <GitCompare size={13} /> Run regression check</button>
              </div>
              {session && !canCheck && <p className="muted small">Your role can read checks but not start them.</p>}
            </article>
            <article className="card evidence-panel">
              <div className="card-heading"><div><span className="eyebrow">LATEST CHECK</span><h2>{activeRun ? `${activeRun.kind} / ${activeRun.target_variant}` : "Nothing checked yet"}</h2></div>
                {activeRun && <VerdictPill verdict={activeRun.verdict} status={activeRun.status} />}</div>
              {activeRun ? <div className="mini-metrics">
                <div><strong>{activeRun.diff?.divergence_count ?? 0}</strong><span>divergences</span></div>
                <div><strong>{activeRun.diff?.compared_steps ?? activeRun.recorded_steps.length}</strong><span>steps compared</span></div>
                <div><strong>{activeRun.determinism ? (activeRun.determinism.match ? "yes" : "no") : "n/a"}</strong><span>digest match</span></div>
              </div> : <div className="empty"><RotateCcw size={40} strokeWidth={1.2} /><h3>No check yet.</h3>
                <p>Run a replay to see the recorded and live steps animate side by side, with the digest check.</p></div>}
              {activeRun && <p className="muted small">{headline(activeRun.diff)} {determinismLabel(activeRun)}.</p>}
              {activeRun && activeRun.diff && Object.keys(activeRun.diff.categories).length > 0 && <div className="chip-row">
                {Object.entries(activeRun.diff.categories).map(([category, count]) => <span className="chip" key={category}>{categoryLabel(category)}: {count}</span>)}</div>}
            </article>
          </div>
          {activeRun && <ReplayStage key={activeRun.id} run={activeRun} />}
        </section>}

        {page === "Check History" && <section className="fade-in">
          <div className="section-heading"><span className="eyebrow">OBSERVE / COMPARE / AUDIT</span><h1>Check History</h1>
            <p>Latest checks in your tenant. Open one to replay its animation and read the diff.</p></div>
          <div className="history-layout">
            <div className="card history-table">{checks.length === 0 ? <div className="empty"><Activity /><h3>No checks yet</h3><p>Start one in Replay Studio.</p></div> :
              <table aria-label="Check history"><thead><tr><th>Check</th><th>Cassette</th><th>Build</th><th>Divergences</th><th>Verdict</th></tr></thead><tbody>{checks.map((item) => <tr key={item.id}>
                <td><button className="text-button" onClick={() => { void openCheck(item.id); }}>{item.id.slice(0, 8)}</button><small>{item.kind} / {new Date(item.created_at).toLocaleTimeString()}</small></td>
                <td>{item.cassette_id}<small>{item.purpose}</small></td>
                <td>{item.target_variant}</td>
                <td>{item.divergence_count ?? "n/a"}</td>
                <td><VerdictPill verdict={item.verdict} status={item.status} /></td>
              </tr>)}</tbody></table>}</div>
          </div>
        </section>}

        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every endpoint below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on protected routes. Check POST routes also require Idempotency-Key. Viewers can read but not start checks. Swagger authorization is separate and is not persisted.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger</button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples">
            <article className="card"><h2>Error taxonomy</h2>
              <table className="taxonomy"><thead><tr><th>Category</th><th>Retry</th><th>Meaning</th></tr></thead><tbody>{taxonomy.map((entry) =>
                <tr key={entry.category}><td><code>{entry.category}</code></td><td>{entry.retryable ? "yes" : "no"}</td><td>{entry.meaning}</td></tr>)}</tbody></table></article>
            <article className="card"><h2>Start a regression check</h2><pre>{JSON.stringify({
              tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
              purpose: "Regression check before release", correlation_id: "release-candidate", cassette_id: "refund-over-limit", target_variant: "candidate",
            }, null, 2)}</pre></article>
          </div>
        </section>}

        {knowledgePages.filter((label) => label !== "API Explorer" && label !== "From the Book").includes(page) &&
          <Knowledge page={page} module={module} setModule={setModule} source={source} />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P38 / Test Replay and Regression Suite</span><span>Learning project. Fixture model and tools. No live Azure call.</span></footer>
      </main>
    </div>
  </div>;
}
