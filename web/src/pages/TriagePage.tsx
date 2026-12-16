import { useEffect, useState } from "react";
import { Check, LoaderCircle, Play, RotateCcw } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { Severity, TriageRequest, TriageResponse } from "../api/types";
import { PriorityBadge, SeverityBadge } from "../components/Badges";
import { CodeBlock } from "../components/CodeBlock";
import { DiffViewer } from "../components/DiffViewer";
import { EmptyState } from "../components/EmptyState";
import { RiskMeter } from "../components/RiskMeter";
import { useApp } from "../state/AppContext";
import { formatNumber, titleCase } from "../lib/format";
import { sampleTriage } from "../lib/samples";

export function TriagePage() {
  const { settings, addHistory } = useApp();
  const [scanner, setScanner] = useState(sampleTriage.finding.scanner);
  const [ruleId, setRuleId] = useState(sampleTriage.finding.rule_id);
  const [title, setTitle] = useState(sampleTriage.finding.title);
  const [severity, setSeverity] = useState<Severity>(sampleTriage.finding.severity);
  const [file, setFile] = useState(sampleTriage.finding.file);
  const [line, setLine] = useState(String(sampleTriage.finding.start_line));
  const [message, setMessage] = useState(sampleTriage.finding.message);
  const [snippet, setSnippet] = useState(sampleTriage.finding.snippet ?? "");
  const [context, setContext] = useState(sampleTriage.code_context[0]?.content ?? "");
  const [policy, setPolicy] = useState("default");
  const [thinking, setThinking] = useState(false);
  const [includePatch, setIncludePatch] = useState(true);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<TriageResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    if (running) return;
    setRunning(true);
    setError(null);
    setResult(null);
    const payload: TriageRequest = {
      repository: { provider: "github", owner: "acme", name: "app", default_branch: "main" },
      finding: {
        scanner: scanner.trim() || "scanner",
        rule_id: ruleId.trim() || "unknown-rule",
        title: title.trim() || "Untitled finding",
        message: message.trim() || "Scanner finding",
        severity,
        file: file.trim() || "unknown",
        start_line: Math.max(1, Number(line) || 1),
        end_line: Math.max(1, Number(line) || 1),
        snippet: snippet.trim() || null,
        cwe: sampleTriage.finding.cwe,
      },
      code_context: context.trim()
        ? [{ file: file.trim() || "unknown", content: context, start_line: Math.max(1, (Number(line) || 1) - 1), language: "python" }]
        : [],
      policy_profile: policy,
      options: {
        thinking: thinking ? "enabled" : "disabled",
        reasoning_effort: thinking ? "high" : "low",
        include_patch: includePatch,
        zdr: false,
      },
    };
    try {
      const response = await api.triage(settings, payload);
      setResult(response);
      addHistory({
        kind: "triage",
        title: title.trim() || "Untitled finding",
        subtitle: `${response.scanner} · ${titleCase(response.assessment.outcome)}`,
        risk: response.assessment.risk_score,
        findings: 1,
        mode: response.runtime.mode,
      });
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The finding could not be triaged.");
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
    setScanner(sampleTriage.finding.scanner);
    setRuleId(sampleTriage.finding.rule_id);
    setTitle(sampleTriage.finding.title);
    setSeverity(sampleTriage.finding.severity);
    setFile(sampleTriage.finding.file);
    setLine(String(sampleTriage.finding.start_line));
    setMessage(sampleTriage.finding.message);
    setSnippet(sampleTriage.finding.snippet ?? "");
    setContext(sampleTriage.code_context[0]?.content ?? "");
    setResult(null);
    setError(null);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Check a finding</h1>
          <p>Decide if a scanner finding is real, how much it matters, and what to do about it.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn secondary" onClick={loadSample}><RotateCcw size={15} /> Load sample</button>
          <button type="button" className="btn primary" onClick={() => void run()} disabled={running}>
            {running ? <LoaderCircle size={15} className="spin" /> : <Play size={15} />}
            {running ? "Checking" : "Check finding"}
          </button>
        </div>
      </header>

      <div className="workbench">
        <div className="workbench-input">
          <section className="card">
            <h2>Finding</h2>
            <div className="form-grid">
              <label className="field">
                <span>Scanner</span>
                <input className="input" value={scanner} onChange={(event) => setScanner(event.target.value)} />
              </label>
              <label className="field">
                <span>Severity</span>
                <select className="input" value={severity} onChange={(event) => setSeverity(event.target.value as Severity)}>
                  {(["critical", "high", "medium", "low", "info"] as const).map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}
                </select>
              </label>
              <label className="field span-2">
                <span>Rule ID</span>
                <input className="input mono" value={ruleId} onChange={(event) => setRuleId(event.target.value)} />
              </label>
              <label className="field span-2">
                <span>Title</span>
                <input className="input" value={title} onChange={(event) => setTitle(event.target.value)} />
              </label>
              <label className="field span-2">
                <span>Message</span>
                <textarea className="input" rows={2} value={message} onChange={(event) => setMessage(event.target.value)} />
              </label>
              <label className="field">
                <span>File</span>
                <input className="input mono" value={file} onChange={(event) => setFile(event.target.value)} />
              </label>
              <label className="field">
                <span>Line</span>
                <input className="input" value={line} onChange={(event) => setLine(event.target.value)} />
              </label>
            </div>
          </section>

          <section className="card">
            <h2>Code context</h2>
            <label className="field">
              <span>The function or file around the finding</span>
              <textarea className="input code-textarea" rows={7} value={context} onChange={(event) => setContext(event.target.value)} spellCheck={false} />
            </label>
            <label className="field">
              <span>Scanner snippet <small>optional</small></span>
              <textarea className="input code-textarea" rows={3} value={snippet} onChange={(event) => setSnippet(event.target.value)} spellCheck={false} />
            </label>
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
              <label className="check-field">
                <input type="checkbox" checked={thinking} onChange={(event) => setThinking(event.target.checked)} />
                <span>Deeper reasoning</span>
              </label>
              <label className="check-field">
                <input type="checkbox" checked={includePatch} onChange={(event) => setIncludePatch(event.target.checked)} />
                <span>Suggest a patch</span>
              </label>
            </div>
          </details>
        </div>

        <div className="workbench-output">
          {error ? <div className="error-box"><strong>Could not check this finding</strong><p>{error}</p></div> : null}

          {running ? (
            <div className="card loading-card">
              <LoaderCircle size={20} className="spin" />
              <div><strong>Reading the finding…</strong><span>This usually takes a few seconds.</span></div>
            </div>
          ) : result ? (
            <TriageResult result={result} />
          ) : (
            <div className="card empty-card">
              <EmptyState icon={Play} title="Your answer will appear here." description="Run the sample to see a verdict, a priority, and a fix.">
                <button type="button" className="btn primary" onClick={() => void run()}><Play size={14} /> Run sample</button>
              </EmptyState>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function TriageResult({ result }: { result: TriageResponse }) {
  const assessment = result.assessment;
  const outcomeLabel =
    assessment.outcome === "true_positive"
      ? "True positive"
      : assessment.outcome === "false_positive"
        ? "False positive"
        : "Needs a closer look";

  return (
    <div className="result">
      <div className={`verdict-card ${assessment.outcome}`}>
        <div>
          <span className="verdict-label">{outcomeLabel}</span>
          <p>{assessment.summary}</p>
        </div>
        <RiskMeter score={assessment.risk_score} />
      </div>

      <div className="result-meta">
        <PriorityBadge priority={assessment.priority} />
        <SeverityBadge severity={assessment.severity} />
        <span>{Math.round(assessment.confidence * 100)}% confidence</span>
        <span>{formatNumber(result.usage.total_tokens)} tokens</span>
        <span>{result.runtime.mode === "live" ? "Live" : "Demo"}</span>
      </div>

      {assessment.false_positive_reason ? (
        <div className="card note-card"><strong>Why it is not a problem</strong><p>{assessment.false_positive_reason}</p></div>
      ) : null}

      <div className="score-grid">
        <section className="card score-card">
          <div className="score-head"><span>Exploitability</span><strong>{assessment.exploitability.score.toFixed(1)} / 10</strong></div>
          <div className="score-track"><span style={{ width: `${assessment.exploitability.score * 10}%` }} /></div>
          <div className="score-facts">
            <span>Reachability <b>{titleCase(assessment.exploitability.reachability)}</b></span>
            <span>Attack vector <b>{titleCase(assessment.exploitability.attack_vector)}</b></span>
            <span>Privileges <b>{titleCase(assessment.exploitability.privileges_required)}</b></span>
          </div>
          {assessment.exploitability.factors.length ? <ul>{assessment.exploitability.factors.map((factor) => <li key={factor}>{factor}</li>)}</ul> : null}
        </section>
        <section className="card score-card">
          <div className="score-head"><span>Business impact</span><strong>{assessment.business_impact.score.toFixed(1)} / 10</strong></div>
          <div className="score-track"><span style={{ width: `${assessment.business_impact.score * 10}%` }} /></div>
          <div className="score-facts">
            <span>Data <b>{titleCase(assessment.business_impact.data_sensitivity)}</b></span>
            <span>Blast radius <b>{titleCase(assessment.business_impact.blast_radius)}</b></span>
          </div>
          <p className="score-rationale">{assessment.business_impact.rationale}</p>
        </section>
      </div>

      {result.evidence.length ? (
        <section className="card">
          <h2>Evidence</h2>
          <CodeBlock code={result.evidence.join("\n\n")} language="text" title="Quoted context" maxHeight={240} />
        </section>
      ) : null}

      {result.remediation ? (
        <section className="card">
          <h2>How to fix it</h2>
          <p className="remediation-summary">{result.remediation.summary}</p>
          <ol>{result.remediation.steps.map((step) => <li key={step}>{step}</li>)}</ol>
          {result.remediation.verification ? <p className="verification"><Check size={14} /> {result.remediation.verification}</p> : null}
          {result.remediation.patch ? (
            <div className="patch">
              <div className="patch-head"><span>Suggested patch</span></div>
              <DiffViewer diff={result.remediation.patch.diff} maxHeight={320} />
            </div>
          ) : null}
        </section>
      ) : null}

      {result.investigation_steps.length ? (
        <section className="card">
          <h2>What to check next</h2>
          <ol>{result.investigation_steps.map((step) => <li key={step}>{step}</li>)}</ol>
        </section>
      ) : null}

      <div className="result-foot">
        <span>Finding: {result.finding_id}</span>
        <span>Request: {result.request_id.slice(0, 12)}</span>
      </div>
    </div>
  );
}
