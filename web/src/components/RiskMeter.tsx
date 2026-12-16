import { riskColor } from "../lib/format";

export function RiskMeter({ score, label = "Risk" }: { score: number; label?: string }) {
  const value = Math.max(0, Math.min(100, score));
  return (
    <div className="risk-meter" aria-label={`${label} score ${value} out of 100`}>
      <div className="risk-meter-top">
        <span>{label}</span>
        <strong style={{ color: riskColor(value) }}>{value}<small>/100</small></strong>
      </div>
      <div className="risk-meter-track">
        <span style={{ width: `${value}%`, background: riskColor(value) }} />
      </div>
    </div>
  );
}
