import type { Severity, Verdict } from "../api/types";

export const severityOrder: Record<Severity, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  info: 4,
};

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function compactNumber(value: number): string {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export function formatCurrency(value: number): string {
  if (value === 0) return "$0.00";
  if (value < 0.01) return `$${value.toFixed(4)}`;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatDate(value: string | null | undefined, options?: Intl.DateTimeFormatOptions): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    ...options,
  }).format(date);
}

export function formatTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(date);
}

export function relativeTime(value: string): string {
  const date = new Date(value);
  const delta = Date.now() - date.getTime();
  if (Number.isNaN(delta)) return "—";
  const seconds = Math.max(0, Math.round(delta / 1000));
  if (seconds < 10) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return `${days}d ago`;
  return formatDate(value, { month: "short", day: "numeric" });
}

export function titleCase(value: string): string {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function endpointLabel(endpoint: string): string {
  if (endpoint.includes("pr-review")) return "Code Guardrail";
  if (endpoint.includes("triage")) return "Vulnerability Triage";
  if (endpoint.includes("alerts")) return "Signal Correlation";
  if (endpoint.includes("audit")) return "Audit";
  return titleCase(endpoint.replace("/v1/", ""));
}

export function verdictLabel(verdict: Verdict): string {
  if (verdict === "block") return "Blocked";
  if (verdict === "warn") return "Review";
  return "Clear";
}

export function riskTone(score: number): "low" | "moderate" | "high" | "critical" {
  if (score >= 85) return "critical";
  if (score >= 60) return "high";
  if (score >= 30) return "moderate";
  return "low";
}

export function riskColor(score: number): string {
  const tone = riskTone(score);
  if (tone === "critical") return "#ff7575";
  if (tone === "high") return "#ffb85c";
  if (tone === "moderate") return "#e8d478";
  return "#65e4b4";
}

export function confidenceLabel(value: number): string {
  if (value >= 0.9) return "High confidence";
  if (value >= 0.7) return "Medium confidence";
  if (value >= 0.5) return "Low confidence";
  return "Speculative";
}

export async function copyText(value: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(value);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = value;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand("copy");
  textarea.remove();
}

export function downloadCsv(filename: string, rows: Array<Array<string | number | boolean | null>>): void {
  const csv = rows
    .map((row) =>
      row
        .map((cell) => {
          const value = cell === null ? "" : String(cell);
          return `"${value.replaceAll('"', '""')}"`;
        })
        .join(","),
    )
    .join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
