import { useEffect, useMemo, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { AuditEvent, Verdict } from "../api/types";
import { useApp } from "../state/AppContext";
import {
  compactNumber,
  downloadCsv,
  endpointLabel,
  formatCurrency,
  formatDate,
  formatNumber,
  relativeTime,
  verdictLabel,
} from "../lib/format";

type EndpointFilter = "all" | "review" | "triage" | "alerts";
type VerdictFilter = "all" | Verdict;

export function AuditPage() {
  const { settings, connection } = useApp();
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [endpointFilter, setEndpointFilter] = useState<EndpointFilter>("all");
  const [verdictFilter, setVerdictFilter] = useState<VerdictFilter>("all");
  const [query, setQuery] = useState("");

  const load = async () => {
    if (connection.status !== "online") return;
    setLoading(true);
    setError(null);
    try {
      const response = await api.audit(settings, 200);
      setEvents(response.events);
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : "Could not load history.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [connection.status, settings]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return events.filter((event) => {
      if (endpointFilter !== "all" && !event.endpoint.includes(endpointFilter)) return false;
      if (verdictFilter !== "all" && event.verdict !== verdictFilter) return false;
      if (!needle) return true;
      return `${event.endpoint} ${event.request_id} ${event.verdict ?? ""}`.toLowerCase().includes(needle);
    });
  }, [events, endpointFilter, verdictFilter, query]);

  const totals = useMemo(
    () => ({
      tokens: events.reduce((sum, event) => sum + event.prompt_tokens + event.completion_tokens, 0),
      cost: events.reduce((sum, event) => sum + event.upstream_cost_usd, 0),
    }),
    [events],
  );

  const exportCsv = () => {
    downloadCsv("aegon-history.csv", [
      ["timestamp", "request_id", "workflow", "verdict", "findings", "tokens", "cost_usd", "zdr", "mode", "latency_ms"],
      ...filtered.map((event) => [
        event.timestamp,
        event.request_id,
        endpointLabel(event.endpoint),
        event.verdict ?? "",
        event.findings_total,
        event.prompt_tokens + event.completion_tokens,
        event.upstream_cost_usd,
        event.zdr,
        event.llm_mode,
        event.latency_ms,
      ]),
    ]);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>History</h1>
          <p>What has been analyzed, what the engine decided, and what it cost.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn secondary" onClick={exportCsv} disabled={!filtered.length}>
            <Download size={15} /> Export
          </button>
          <button type="button" className="btn secondary" onClick={() => void load()} disabled={loading}>
            <RefreshCw size={15} className={loading ? "spin" : ""} /> Refresh
          </button>
        </div>
      </header>

      <section className="summary-row">
        <div><span>Analyses</span><strong>{formatNumber(events.length)}</strong></div>
        <div><span>Tokens used</span><strong>{compactNumber(totals.tokens)}</strong></div>
        <div><span>Estimated cost</span><strong>{formatCurrency(totals.cost)}</strong></div>
      </section>

      <section className="card history-card">
        <div className="history-head">
          <div className="filter-row">
            <button type="button" className={`filter ${endpointFilter === "all" ? "is-active" : ""}`} onClick={() => setEndpointFilter("all")}>All</button>
            <button type="button" className={`filter ${endpointFilter === "review" ? "is-active" : ""}`} onClick={() => setEndpointFilter("review")}>Reviews</button>
            <button type="button" className={`filter ${endpointFilter === "triage" ? "is-active" : ""}`} onClick={() => setEndpointFilter("triage")}>Triage</button>
            <button type="button" className={`filter ${endpointFilter === "alerts" ? "is-active" : ""}`} onClick={() => setEndpointFilter("alerts")}>Alerts</button>
          </div>
          <div className="toolbar-right">
            <select className="input compact" value={verdictFilter} onChange={(event) => setVerdictFilter(event.target.value as VerdictFilter)} aria-label="Filter by result">
              <option value="all">Any result</option>
              <option value="pass">Clear</option>
              <option value="warn">Review</option>
              <option value="block">Blocked</option>
            </select>
            <input className="input search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search history" aria-label="Search history" />
          </div>
        </div>

        {error ? <div className="form-error">{error}</div> : null}

        {filtered.length ? (
          <div className="table-scroll">
            <table className="history-table">
              <thead>
                <tr><th>When</th><th>Workflow</th><th>Result</th><th>Findings</th><th>Tokens</th><th>Mode</th><th>Cost</th></tr>
              </thead>
              <tbody>
                {filtered.map((event) => (
                  <tr key={event.request_id}>
                    <td><span>{relativeTime(event.timestamp)}</span><small>{formatDate(event.timestamp)}</small></td>
                    <td><span>{endpointLabel(event.endpoint)}</span><small className="mono">{event.request_id.slice(0, 10)}</small></td>
                    <td>{event.verdict ? <span className={`verdict-text ${event.verdict}`}>{verdictLabel(event.verdict)}</span> : <span className="muted">—</span>}</td>
                    <td>{event.findings_total}</td>
                    <td>{compactNumber(event.prompt_tokens + event.completion_tokens)}</td>
                    <td>{event.llm_mode === "live" ? "Live" : "Demo"}{event.zdr ? " · ZDR" : ""}</td>
                    <td>{formatCurrency(event.upstream_cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty-state compact">
            <h3>{loading ? "Loading history…" : "Nothing here yet."}</h3>
            <p>{events.length ? "Try another filter." : "Run a review, triage, or alert check and it will show up here."}</p>
          </div>
        )}
      </section>

      <p className="history-note">History stores metadata only — no code, alert text, or API keys.</p>
    </div>
  );
}
