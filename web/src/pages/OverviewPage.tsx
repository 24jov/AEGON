import { ArrowRight, GitPullRequest, Radar, ScanSearch } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useApp } from "../state/AppContext";
import { relativeTime, verdictLabel } from "../lib/format";

export function OverviewPage() {
  const { settings, connection, history, openKeyModal } = useApp();
  const navigate = useNavigate();
  const hasKey = Boolean(settings.deepseekApiKey);
  const serverLive = connection.ready?.llm_mode === "live";
  const live = hasKey || serverLive;
  const offline = connection.status === "offline";

  const status = offline
    ? "AEGON API is offline"
    : hasKey
      ? "Using your DeepSeek key"
      : serverLive
        ? "DeepSeek connected"
        : "Demo mode";

  return (
    <div className="page home-page">
      <section className="home-hero">
        <p className="home-status"><span className={`status-dot ${live && !offline ? "on" : ""}`} />{status}</p>
        <h1>Review the risk before it ships.</h1>
        <p className="home-lede">
          A clear second opinion on code changes, scanner findings, and security alerts — with the next step included.
        </p>
        {!hasKey && !serverLive ? (
          <div className="home-callout">
            <p>Add your DeepSeek API key to run live analyses.</p>
            <button type="button" className="btn secondary" onClick={openKeyModal}>
              Add your DeepSeek API key
            </button>
          </div>
        ) : null}
      </section>

      <section className="action-grid" aria-label="Start an analysis">
        <Link to="/review" className="action-card">
          <span className="action-icon"><GitPullRequest size={20} strokeWidth={1.6} /></span>
          <h2>Review a pull request</h2>
          <p>Check a diff for security problems and get a suggested fix.</p>
          <span className="action-link">Open review <ArrowRight size={14} /></span>
        </Link>
        <Link to="/triage" className="action-card">
          <span className="action-icon"><ScanSearch size={20} strokeWidth={1.6} /></span>
          <h2>Check a finding</h2>
          <p>Decide if a scanner finding is real, and how urgent it is.</p>
          <span className="action-link">Open triage <ArrowRight size={14} /></span>
        </Link>
        <Link to="/alerts" className="action-card">
          <span className="action-icon"><Radar size={20} strokeWidth={1.6} /></span>
          <h2>Understand an alert batch</h2>
          <p>Turn related alerts into a timeline and a next step.</p>
          <span className="action-link">Open alert review <ArrowRight size={14} /></span>
        </Link>
      </section>

      <section className="home-section">
        <div className="section-head">
          <h2>Recent</h2>
          <Link to="/audit" className="section-link">View history</Link>
        </div>
        {history.length ? (
          <div className="recent-list">
            {history.slice(0, 6).map((item) => (
              <button
                type="button"
                key={item.id}
                className="recent-row"
                onClick={() => navigate(item.kind === "review" ? "/review" : item.kind === "triage" ? "/triage" : "/alerts")}
              >
                <span className="recent-title">
                  <strong>{item.title}</strong>
                  <span>{item.subtitle}</span>
                </span>
                <span className="recent-meta">
                  {item.verdict ? <span className={`recent-verdict ${item.verdict}`}>{verdictLabel(item.verdict)}</span> : null}
                  <span className={`mode-tag ${item.mode === "live" ? "live" : ""}`}>{item.mode === "live" ? "Live" : "Demo"}</span>
                  <span>{relativeTime(item.createdAt)}</span>
                </span>
                <ArrowRight size={15} className="recent-arrow" />
              </button>
            ))}
          </div>
        ) : (
          <div className="recent-empty">
            <p>Nothing here yet. Run a sample from any workflow to see it appear.</p>
            <Link to="/review" className="text-link">Try a review</Link>
          </div>
        )}
      </section>
    </div>
  );
}
