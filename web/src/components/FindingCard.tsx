import { useState } from "react";
import { Check, Copy } from "lucide-react";
import type { Finding } from "../api/types";
import { copyText, titleCase } from "../lib/format";
import { useApp } from "../state/AppContext";
import { SeverityBadge } from "./Badges";
import { CodeBlock } from "./CodeBlock";
import { DiffViewer } from "./DiffViewer";

type Detail = "evidence" | "remediation" | "patch" | null;

export function FindingCard({ finding }: { finding: Finding }) {
  const { pushToast } = useApp();
  const [detail, setDetail] = useState<Detail>(null);
  const [copied, setCopied] = useState(false);
  const hasPatch = Boolean(finding.remediation.patch?.diff);

  const copyPatch = async () => {
    if (!finding.remediation.patch) return;
    try {
      await copyText(finding.remediation.patch.diff);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      pushToast({ tone: "error", title: "Could not copy the patch" });
    }
  };

  const toggle = (next: Detail) => setDetail((current) => (current === next ? null : next));

  return (
    <article className={`finding ${finding.severity}`}>
      <div className="finding-head">
        <div className="finding-labels">
          <SeverityBadge severity={finding.severity} />
          <span className="finding-category">{titleCase(finding.category)}</span>
        </div>
        <span className="finding-confidence">{Math.round(finding.confidence * 100)}% confidence</span>
      </div>

      <h3>{finding.title}</h3>

      <div className="finding-meta">
        <code>
          {finding.location.file}:{finding.location.start_line}
          {finding.location.end_line && finding.location.end_line !== finding.location.start_line
            ? `–${finding.location.end_line}`
            : ""}
        </code>
        <span>{finding.location.verified_against_diff ? "Line verified" : "Line needs review"}</span>
      </div>

      <p className="finding-description">{finding.description}</p>

      <p className="finding-impact"><strong>Impact</strong>{finding.impact}</p>

      <div className="finding-actions">
        <button type="button" className={`finding-action ${detail === "evidence" ? "is-active" : ""}`} onClick={() => toggle("evidence")}>
          Evidence
        </button>
        <button type="button" className={`finding-action ${detail === "remediation" ? "is-active" : ""}`} onClick={() => toggle("remediation")}>
          How to fix it
        </button>
        <button
          type="button"
          className={`finding-action ${detail === "patch" ? "is-active" : ""}`}
          onClick={() => hasPatch && toggle("patch")}
          disabled={!hasPatch}
        >
          Suggested patch
        </button>
      </div>

      {detail === "evidence" ? (
        <div className="finding-detail">
          <CodeBlock code={finding.evidence} language="text" title="Changed code" maxHeight={240} />
        </div>
      ) : null}

      {detail === "remediation" ? (
        <div className="finding-detail">
          <p>{finding.remediation.summary}</p>
          <ol>
            {finding.remediation.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          {finding.remediation.verification ? (
            <p className="verification"><Check size={14} /> {finding.remediation.verification}</p>
          ) : null}
        </div>
      ) : null}

      {detail === "patch" && finding.remediation.patch ? (
        <div className="finding-detail">
          <div className="patch-head">
            <span>Patch</span>
            <button type="button" className="text-button" onClick={() => void copyPatch()}>
              {copied ? <Check size={13} /> : <Copy size={13} />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <DiffViewer diff={finding.remediation.patch.diff} maxHeight={320} />
        </div>
      ) : null}

      {finding.references.length ? (
        <footer className="finding-footer">
          {finding.references.map((reference) =>
            reference.url ? (
              <a key={`${reference.kind}-${reference.id}`} href={reference.url} target="_blank" rel="noreferrer">
                {reference.id}
              </a>
            ) : (
              <span key={`${reference.kind}-${reference.id}`}>{reference.id}</span>
            ),
          )}
        </footer>
      ) : null}
    </article>
  );
}
