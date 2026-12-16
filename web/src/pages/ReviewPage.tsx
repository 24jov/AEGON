import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUpRight, Braces, LoaderCircle, Play, RotateCcw } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { Finding, PRReviewRequest, ReviewResponse, Severity } from "../api/types";
import { CodeBlock } from "../components/CodeBlock";
import { EmptyState } from "../components/EmptyState";
import { FindingCard } from "../components/FindingCard";
import { RiskMeter } from "../components/RiskMeter";
import { useApp } from "../state/AppContext";
import { formatNumber, titleCase, verdictLabel } from "../lib/format";
import { sampleDiff, sampleReview } from "../lib/samples";

const severityFilters: Array<Severity | "all"> = ["all", "critical", "high", "medium", "low", "info"];

export function ReviewPage() {
  const { settings, addHistory, pushToast } = useApp();
  const [owner, setOwner] = useState(sampleReview.repository.owner);
  const [repo, setRepo] = useState(sampleReview.repository.name);
  const [number, setNumber] = useState(String(sampleReview.pull_request.number ?? ""));
  const [title, setTitle] = useState(sampleReview.pull_request.title);
  const [description, setDescription] = useState(sampleReview.pull_request.description ?? "");
  const [diff, setDiff] = useState(sampleDiff);
  const [policy, setPolicy] = useState("default");
  const [thinking, setThinking] = useState(true);
  const [effort, setEffort] = useState<"low" | "high" | "max">("high");
  const [patches, setPatches] = useState(true);
  const [minSeverity, setMinSeverity] = useState<"info" | "low" | "medium" | "high" | "critical">("info");
  const [zdr, setZdr] = useState(false);

  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ReviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"findings" | "json">("findings");
  const [severityFilter, setSeverityFilter] = useState<Severity | "all">("all");
  const [query, setQuery] = useState("");
  const gutterRef = useRef<HTMLDivElement>(null);

  const run = async () => {
    if (running) return;
    if (!diff.trim()) {
      setError("Add a diff to review.");
      return;
    }
    setRunning(true);
    setError(null);
    setResult(null);
    setView("findings");
    const payload: PRReviewRequest = {
      repository: { provider: "github", owner: owner.trim() || "unknown", name: repo.trim() || "unknown", default_branch: "main" },
      pull_request: {
        number: number ? Number(number) : null,
        title: title.trim() || "Untitled pull request",
        description,
        author: "console@aegon.local",
        source_branch: "feature/review",
        target_branch: "main",
      },
      diff,
      policy_profile: policy,
      options: {
        thinking: thinking ? "enabled" : "disabled",
        reasoning_effort: effort,
        include_patches: patches,
        min_severity: minSeverity,
        max_findings: 50,
        zdr,
      },
    };
    try {
      const response = await api.review(settings, payload);
      setResult(response);
      addHistory({
        kind: "review",
        title: title.trim() || "Untitled pull request",
        subtitle: `${owner || "unknown"}/${repo || "unknown"}`,
        verdict: response.verdict,
        risk: response.risk_score,
        findings: response.findings.length,
        mode: response.runtime.mode,
      });
      pushToast({
        tone: response.verdict === "block" ? "error" : "success",
        title: response.verdict === "block" ? "Merge blocked" : response.verdict === "warn" ? "Review ready" : "No issues found",
      });
    } catch (requestError) {
      const message = requestError instanceof ApiError ? requestError.message : "The review could not be completed.";
      setError(message);
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
        event.preventDefault();
        void run();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const loadSample = () => {
    setOwner(sampleReview.repository.owner);
    setRepo(sampleReview.repository.name);
    setNumber(String(sampleReview.pull_request.number ?? ""));
    setTitle(sampleReview.pull_request.title);
    setDescription(sampleReview.pull_request.description ?? "");
    setDiff(sampleDiff);
    setResult(null);
    setError(null);
  };

  const clear = () => {
    setDiff("");
    setResult(null);
    setError(null);
  };

  const filteredFindings = useMemo(() => {
    if (!result) return [];
    const needle = query.trim().toLowerCase();
    return result.findings.filter((finding) => {
      if (severityFilter !== "all" && finding.severity !== severityFilter) return false;
      if (!needle) return true;
      return `${finding.title} ${finding.description} ${finding.category} ${finding.location.file}`.toLowerCase().includes(needle);
    });
  }, [result, severityFilter, query]);

  const diffLines = diff.split("\n").length;

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Review a pull request</h1>
          <p>Paste a diff. Get the issues that matter, why they matter, and how to fix them.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn secondary" onClick={loadSample}><RotateCcw size={15} /> Load sample</button>
          <button type="button" className="btn primary" onClick={() => void run()} disabled={running}>
            {running ? <LoaderCircle size={15} className="spin" /> : <Play size={15} />}
            {running ? "Reviewing" : "Run review"}
          </button>
        </div>
      </header>

      <div className="workbench">
        <div className="workbench-input">
          <section className="card">
            <h2>Pull request</h2>
            <div className="form-grid">
              <label className="field">
                <span>Owner</span>
                <input className="input" value={owner} onChange={(event) => setOwner(event.target.value)} placeholder="acme" />
              </label>
              <label className="field">
                <span>Repository</span>
                <input className="input" value={repo} onChange={(event) => setRepo(event.target.value)} placeholder="app" />
              </label>
              <label className="field">
                <span>Pull request</span>
                <input className="input" value={number} onChange={(event) => setNumber(event.target.value)} placeholder="42" />
              </label>
              <label className="field">
                <span>Title</span>
                <input className="input" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="What changed?" />
              </label>
              <label className="field span-2">
                <span>Description <small>optional</small></span>
                <textarea className="input" rows={2} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Anything the reviewer should know?" />
              </label>
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <div>
                <h2>Diff</h2>
                <p>{formatNumber(diffLines)} lines</p>
              </div>
              <button type="button" className="text-button" onClick={clear}>Clear</button>
            </div>
            <div className="editor">
              <div className="editor-gutter" aria-hidden="true" ref={gutterRef}>
                {Array.from({ length: Math.max(1, diffLines) }).map((_, index) => <span key={index}>{index + 1}</span>)}
              </div>
              <textarea
                className="code-input"
                value={diff}
                onChange={(event) => setDiff(event.target.value)}
                onScroll={(event) => {
                  if (gutterRef.current) gutterRef.current.scrollTop = event.currentTarget.scrollTop;
                }}
                spellCheck={false}
                aria-label="Unified diff"
              />
            </div>
          </section>

          <details className="card options">
            <summary>Options</summary>
            <div className="options-grid">
              <label className="field">
                <span>Policy</span>
                <select className="input" value={policy} onChange={(event) => setPolicy(event.target.value)}>
                  <option value="default">Default</option>
                  <option value="strict">Strict</option>
                  <option value="fast">Fast</option>
                </select>
              </label>
              <label className="field">
                <span>Minimum severity</span>
                <select className="input" value={minSeverity} onChange={(event) => setMinSeverity(event.target.value as typeof minSeverity)}>
                  {(["info", "low", "medium", "high", "critical"] as const).map((value) => (
                    <option key={value} value={value}>{titleCase(value)}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Reasoning effort</span>
                <select className="input" value={effort} onChange={(event) => setEffort(event.target.value as typeof effort)}>
                  <option value="low">Low</option>
                  <option value="high">High</option>
                  <option value="max">Max</option>
                </select>
              </label>
              <label className="check-field">
                <input type="checkbox" checked={thinking} onChange={(event) => setThinking(event.target.checked)} />
                <span>Deeper reasoning</span>
              </label>
              <label className="check-field">
                <input type="checkbox" checked={patches} onChange={(event) => setPatches(event.target.checked)} />
                <span>Suggest patches</span>
              </label>
              <label className="check-field">
                <input type="checkbox" checked={zdr} onChange={(event) => setZdr(event.target.checked)} />
                <span>Zero data retention</span>
              </label>
            </div>
          </details>
        </div>

        <div className="workbench-output">
          {error ? <div className="error-box"><strong>Review interrupted</strong><p>{error}</p></div> : null}

          {running ? (
            <div className="card loading-card">
              <LoaderCircle size={20} className="spin" />
              <div><strong>Reviewing your diff…</strong><span>This usually takes a few seconds.</span></div>
            </div>
          ) : result ? (
            <ReviewResult result={result} view={view} onView={setView} severityFilter={severityFilter} onSeverityFilter={setSeverityFilter} query={query} onQuery={setQuery} findings={filteredFindings} />
          ) : (
            <div className="card empty-card">
              <EmptyState icon={Play} title="Your review will appear here." description="Run the sample to see findings, evidence, and a suggested patch.">
                <button type="button" className="btn primary" onClick={() => void run()}><Play size={14} /> Run sample</button>
              </EmptyState>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ReviewResult({
  result,
  view,
  onView,
  severityFilter,
  onSeverityFilter,
  query,
  onQuery,
  findings,
}: {
  result: ReviewResponse;
  view: "findings" | "json";
  onView: (value: "findings" | "json") => void;
  severityFilter: Severity | "all";
  onSeverityFilter: (value: Severity | "all") => void;
  query: string;
  onQuery: (value: string) => void;
  findings: Finding[];
}) {
  return (
    <div className="result">
      <div className={`verdict-card ${result.verdict}`}>
        <div>
          <span className="verdict-label">{verdictLabel(result.verdict)}</span>
          <p>{result.summary}</p>
        </div>
        <RiskMeter score={result.risk_score} />
      </div>

      <div className="result-meta">
        <span>{result.stats.files_analyzed} files</span>
        <span>{result.stats.hunks_analyzed} hunks</span>
        <span>{result.data_handling.redactions.total} redactions</span>
        <span>{formatNumber(result.usage.total_tokens)} tokens</span>
        <span>{formatNumber(result.runtime.latency_ms)} ms</span>
        <span>{result.runtime.mode === "live" ? "Live" : "Demo"}</span>
      </div>

      <div className="result-toolbar">
        <div className="filter-row">
          {severityFilters.map((severity) => {
            const count = severity === "all" ? result.findings.length : result.counts[severity];
            return (
              <button
                type="button"
                key={severity}
                className={`filter ${severityFilter === severity ? "is-active" : ""}`}
                onClick={() => onSeverityFilter(severity)}
              >
                {severity === "all" ? "All" : titleCase(severity)} {count}
              </button>
            );
          })}
        </div>
        <div className="toolbar-right">
          <input className="input search" value={query} onChange={(event) => onQuery(event.target.value)} placeholder="Search findings" aria-label="Search findings" />
          <div className="view-switch">
            <button type="button" className={view === "findings" ? "is-active" : ""} onClick={() => onView("findings")}>Findings</button>
            <button type="button" className={view === "json" ? "is-active" : ""} onClick={() => onView("json")}><Braces size={13} /> JSON</button>
          </div>
        </div>
      </div>

      {view === "json" ? (
        <div className="card"><CodeBlock code={JSON.stringify(result, null, 2)} language="json" title="Raw response" maxHeight={760} /></div>
      ) : findings.length ? (
        <div className="finding-list">{findings.map((finding) => <FindingCard key={finding.id} finding={finding} />)}</div>
      ) : (
        <div className="card empty-result">
          <strong>{result.findings.length ? "No findings match this filter." : "No issues found."}</strong>
          <p>{result.findings.length ? "Try another severity or clear the search." : "Nothing in this diff crossed the risk threshold."}</p>
        </div>
      )}

      {result.review_notes.length ? (
        <details className="card notes">
          <summary>Notes from the review</summary>
          <ul>{result.review_notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </details>
      ) : null}

      <div className="result-foot">
        <span>Policy: {result.policy.name}</span>
        <span>Request: {result.request_id.slice(0, 12)}</span>
        <a href="/docs" target="_blank" rel="noreferrer" className="text-link">API docs <ArrowUpRight size={12} /></a>
      </div>
    </div>
  );
}
