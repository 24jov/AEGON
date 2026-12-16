import type { Priority, Severity, Verdict } from "../api/types";
import { titleCase, verdictLabel } from "../lib/format";

export function SeverityBadge({ severity, subtle = false }: { severity: Severity; subtle?: boolean }) {
  return (
    <span className={`severity-badge ${severity} ${subtle ? "subtle" : ""}`}>
      <span className="severity-dot" />
      {titleCase(severity)}
    </span>
  );
}

export function VerdictBadge({ verdict, label = true }: { verdict: Verdict; label?: boolean }) {
  return (
    <span className={`verdict-badge ${verdict}`}>
      <span className="verdict-dot" />
      {label ? verdictLabel(verdict) : null}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  return <span className={`priority-badge ${priority.toLowerCase()}`}>{priority}</span>;
}

export function CategoryBadge({ category }: { category: string }) {
  return <span className="category-badge">{titleCase(category)}</span>;
}
