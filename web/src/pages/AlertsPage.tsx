import { useEffect, useState } from "react";
import { LoaderCircle, Play, RotateCcw } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { AlertResponse, AlertsRequest } from "../api/types";
import { EmptyState } from "../components/EmptyState";
import { RiskMeter } from "../components/RiskMeter";
import { useApp } from "../state/AppContext";
import { formatDate, formatNumber, formatTime, titleCase } from "../lib/format";
import { sampleAlertsJson } from "../lib/samples";

function parseAlerts(value: string): Array<Record<string, unknown>> {
  const parsed: unknown = JSON.parse(value);
  if (!Array.isArray(parsed)) throw new Error("The editor must contain a JSON array of alerts.");
  return parsed as Array<Record<string, unknown>>;
}

export function AlertsPage() {
  const { settings, addHistory } = useApp();
  const [raw, setRaw] = useState(sampleAlertsJson);
  const [environment, setEnvironment] = useState("production");
  const [thinking, setThinking] = useState(true);
  const [includeRaw, setIncludeRaw] = useState(true);
  const [parseError, setParseError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<AlertResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  let alertCount = 0;
  try {
    alertCount = parseAlerts(raw).length;
  } catch {
    alertCount = 0;
  }

  const run = async () => {
    if (running) return;
    let alerts: Array<Record<string, unknown>>;
    try {
      alerts = parseAlerts(raw);
      if (!alerts.length) throw new Error("Add at least one alert.");
      setParseError(null);
    } catch (parseFailure) {
      setParseError(parseFailure instanceof Error ? parseFailure.message : "Invalid JSON.");
      return;
    }
    setRunning(true);
    setError(null);
    setResult(null);
    const payload: AlertsRequest = {
      alerts,
      environment,
      context: { critical_assets: ["fin-01"], known_internal_cidrs: ["10.0.0.0/8"] },
      policy_profile: "default",
      options: {
        thinking: thinking ? "enabled" : "disabled",
        reasoning_effort: thinking ? "high" : "low",
        zdr: false,
        max_alerts: 200,
        include_raw: includeRaw,
      },
    };
    try {
      const response = await api.correlate(settings, payload);
      setResult(response);
      addHistory({
        kind: "alerts",
        title: response.assessment.title,
        subtitle: `${response.signal_count} signals`,
        risk: response.assessment.risk_score,
        findings: response.signal_count,
        mode: response.runtime.mode,
      });
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "The alerts could not be correlated.");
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
    setRaw(sampleAlertsJson);
    setResult(null);
    setError(null);
    setParseError(null);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Understand an alert batch</h1>
          <p>Turn related alerts into one story, a timeline, and a sensible next step.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn secondary" onClick={loadSample}><RotateCcw size={15} /> Load sample</button>
          <button type="button" className="btn primary" onClick={() => void run()} disabled={running}>
            {running ? <LoaderCircle size={15} className="spin" /> : <Play size={15} />}
            {running ? "Reading alerts" : "Read alerts"}
          </button>
        </div>
      </header>

      <div className="workbench">
        <div className="workbench-input">
          <section className="card">
            <div className="card-head">
              <div>
                <h2>Alerts</h2>
                <p>{alertCount} alerts</p>
              </div>
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  try {
                    setRaw(JSON.stringify(parseAlerts(raw), null, 2));
                    setParseError(null);
                  } catch (formatError) {
                    setParseError(formatError instanceof Error ? formatError.message : "Invalid JSON.");
                  }
                }}
              >
                Format
              </button>
            </div>
            <textarea
              className="code-input alert-input"
              value={raw}
              onChange={(event) => setRaw(event.target.value)}
              spellCheck={false}
              aria-label="Alert batch JSON"
            />
            {parseError ? <div className="form-error">{parseError}</div> : null}
          </section>

          <details className="card options">
            <summary>Options</summary>
            <div className="options-grid">
              <label className="field">
                <span>Environment</span>
                <select className="input" value={environment} onChange={(event) => setEnvironment(event.target.value)}>
                  <option value="production">Production</option>
                  <option value="staging">Staging</option>
                  <option value="corporate">Corporate</option>
                  <option value="government">Government</option>
                </select>
              </label>
              <label className="check-field">
                <input type="checkbox" checked={thinking} onChange={(event) => setThinking(event.target.checked)} />
                <span>Deeper correlation</span>
              </label>
              <label className="check-field">
                <input type="checkbox" checked={includeRaw} onChange={(event) => setIncludeRaw(event.target.checked)} />
                <span>Include vendor details</span>
              </label>
            </div>
          </details>
        </div>

        <div className="workbench-output">
          {error ? <div className="error-box"><strong>Could not read these alerts</strong><p>{error}</p></div> : null}

          {running ? (
            <div className="card loading-card">
              <LoaderCircle size={20} className="spin" />
              <div><strong>Reading the alert batch…</strong><span>This usually takes a few seconds.</span></div>
            </div>
          ) : result ? (
            <AlertsResult result={result} />
          ) : (
            <div className="card empty-card">
              <EmptyState icon={Play} title="Your incident will appear here." description="Run the sample to see clusters, a timeline, and what to check next.">
                <button type="button" className="btn primary" onClick={() => void run()}><Play size={14} /> Run sample</button>
              </EmptyState>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function AlertsResult({ result }: { result: AlertResponse }) {
  const assessment = result.assessment;
  return (
    <div className="result">
      <div className={`verdict-card ${assessment.severity}`}>
        <div>
          <span className="verdict-label">{titleCase(assessment.severity)} · {titleCase(assessment.attack_stage)}</span>
          <h3>{assessment.title}</h3>
          <p>{assessment.summary}</p>
        </div>
        <RiskMeter score={assessment.risk_score} />
      </div>

      <div className="result-meta">
        <span>{result.signal_count} signals</span>
        <span>{result.clusters.length} groups</span>
        <span>{Math.round(assessment.confidence * 100)}% confidence</span>
        <span>{formatDate(result.window_start)} → {formatDate(result.window_end)}</span>
        <span>{result.runtime.mode === "live" ? "Live" : "Demo"}</span>
      </div>

      <div className="two-col">
        <section className="card">
          <h2>Groups</h2>
          <div className="cluster-list">
            {result.clusters.map((cluster) => (
              <div className="cluster" key={cluster.id}>
                <strong>{cluster.label} <span>{cluster.alert_ids.length}</span></strong>
                <p>{cluster.rationale}</p>
                <div className="id-list">{cluster.alert_ids.map((id) => <code key={id}>{id}</code>)}</div>
              </div>
            ))}
          </div>
        </section>

        <section className="card">
          <h2>Timeline</h2>
          <div className="timeline">
            {result.timeline.map((event) => (
              <div className="timeline-item" key={`${event.timestamp}-${event.event}`}>
                <time>{formatTime(event.timestamp)}</time>
                <div><p>{event.event}</p><code>{event.alert_ids.join(" · ")}</code></div>
              </div>
            ))}
            {!result.timeline.length ? <p className="muted">No timeline entries.</p> : null}
          </div>
        </section>
      </div>

      <section className="card">
        <h2>Indicators</h2>
        <div className="indicator-list">
          {result.indicators.map((indicator, index) => (
            <div className="indicator" key={`${indicator.value}-${index}`}>
              <span>{indicator.type}</span>
              <strong>{indicator.value}</strong>
              <small>{titleCase(indicator.role)}{indicator.context ? ` · ${indicator.context}` : ""}</small>
            </div>
          ))}
          {!result.indicators.length ? <p className="muted">No indicators extracted.</p> : null}
        </div>
      </section>

      <div className="two-col">
        <section className="card">
          <h2>What to do</h2>
          <div className="action-list">
            {result.containment_actions.map((action) => (
              <div className="action-row" key={`${action.priority}-${action.action}`}>
                <span className="action-number">{String(action.priority).padStart(2, "0")}</span>
                <div><strong>{action.action}</strong><p>{action.rationale}</p></div>
              </div>
            ))}
          </div>
        </section>

        <section className="card">
          <h2>What to check next</h2>
          <ol>{result.investigation_steps.map((step) => <li key={step}>{step}</li>)}</ol>
          {result.mitre_techniques.length ? (
            <div className="technique-list">
              {result.mitre_techniques.map((technique) => <span key={technique.id}>{technique.id}</span>)}
            </div>
          ) : null}
        </section>
      </div>

      {result.impacted_assets.length ? (
        <section className="card">
          <h2>Impacted assets</h2>
          <div className="asset-list">
            {result.impacted_assets.map((asset) => (
              <div className="asset" key={`${asset.type}-${asset.name}`}>
                <span>{asset.type}</span><strong>{asset.name}</strong><p>{asset.impact}</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {result.analyst_notes.length ? (
        <details className="card notes">
          <summary>Analyst notes</summary>
          <ul>{result.analyst_notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </details>
      ) : null}

      <div className="result-foot">
        <span>Incident: {result.incident_id}</span>
        <span>{formatNumber(result.usage.total_tokens)} tokens</span>
      </div>
    </div>
  );
}
