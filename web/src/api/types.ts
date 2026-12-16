export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Verdict = "pass" | "warn" | "block";
export type Priority = "P0" | "P1" | "P2" | "P3" | "P4";
export type ThinkingMode = "auto" | "enabled" | "disabled";
export type ReasoningEffort = "low" | "high" | "max";
export type Plan = "developer" | "team" | "enterprise" | "government";

export interface TenantSummary {
  tenant_id: string;
  plan: Plan;
}

export interface MeResponse {
  tenant: TenantSummary;
  provider: "deepseek";
  model: string;
  mode: "live" | "mock";
  base_url: string;
  zdr_default: boolean;
  rate_limit_rpm: number;
  policy_profiles: string[];
}

export interface DeepSeekKeyStatus {
  valid: boolean;
  model: string;
}

export interface ReadyResponse {
  status: "ready" | "not_ready";
  llm_mode: "live" | "mock";
  model: string;
  base_url: string;
  problems: string[];
}

export interface PricingRateCard {
  currency: "USD";
  period: "peak" | "offpeak";
  cache_hit_usd_per_mtok: number;
  cache_miss_usd_per_mtok: number;
  output_usd_per_mtok: number;
}

export interface Usage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cache_hit_tokens: number;
  cache_miss_tokens: number;
  reasoning_tokens: number;
  credits: number;
  upstream_cost_usd: number;
  rate_card?: PricingRateCard | null;
}

export interface RuntimeInfo {
  provider: "deepseek";
  base_url: string;
  model: string;
  mode: "live" | "mock";
  thinking: boolean;
  reasoning_effort: ReasoningEffort | null;
  latency_ms: number;
  prompt_version: string;
  upstream_request_id: string | null;
}

export interface RedactionSummary {
  total: number;
  by_type: Record<string, number>;
  restored_in_response: boolean;
}

export interface DataHandling {
  zdr: boolean;
  payload_persisted: boolean;
  sanitized_before_upstream: boolean;
  upstream_cache_isolation: "tenant" | "per_request";
  redactions: RedactionSummary;
}

export interface SeverityCounts {
  critical: number;
  high: number;
  medium: number;
  low: number;
  info: number;
}

export interface PolicySummary {
  name: string;
  block_on: Severity[];
  warn_on: Severity[];
  min_confidence: number;
  ignored_categories: string[];
}

export interface FindingLocation {
  file: string;
  start_line: number;
  end_line: number | null;
  hunk: string | null;
  verified_against_diff: boolean;
}

export interface SuggestedPatch {
  format: "unified_diff";
  diff: string;
  applies_to: "head";
}

export interface FindingReference {
  kind: "cwe" | "owasp" | "cve" | "advisory" | "url";
  id: string;
  url: string | null;
}

export interface Finding {
  id: string;
  category: string;
  severity: Severity;
  confidence: number;
  title: string;
  description: string;
  impact: string;
  evidence: string;
  location: FindingLocation;
  remediation: {
    summary: string;
    steps: string[];
    verification: string | null;
    patch: SuggestedPatch | null;
  };
  references: FindingReference[];
  tags: string[];
}

export interface ReviewStats {
  files_changed: number;
  files_analyzed: number;
  files_omitted: number;
  hunks_analyzed: number;
  diff_chars_sent: number;
  diff_truncated: boolean;
  findings_before_filter: number;
  findings_suppressed: number;
  invalid_locations_dropped: number;
}

export interface ReviewResponse {
  request_id: string;
  status: "completed";
  tenant: TenantSummary;
  verdict: Verdict;
  risk_score: number;
  summary: string;
  findings: Finding[];
  counts: SeverityCounts;
  blocking_finding_ids: string[];
  policy: PolicySummary;
  stats: ReviewStats;
  data_handling: DataHandling;
  usage: Usage;
  runtime: RuntimeInfo;
  review_notes: string[];
  created_at: string;
}

export interface TriageResponse {
  request_id: string;
  status: "completed";
  tenant: TenantSummary;
  finding_id: string;
  scanner: string;
  scanner_rule_id: string;
  assessment: {
    outcome: "true_positive" | "false_positive" | "needs_investigation";
    confidence: number;
    summary: string;
    false_positive_reason: string | null;
    severity: Severity;
    priority: Priority;
    risk_score: number;
    exploitability: {
      score: number;
      reachability: "reachable" | "conditional" | "unreachable" | "unknown";
      attack_vector: "network" | "adjacent" | "local" | "physical" | "unknown";
      privileges_required: "none" | "low" | "high" | "unknown";
      user_interaction: boolean | null;
      factors: string[];
    };
    business_impact: {
      score: number;
      data_sensitivity: "public" | "internal" | "confidential" | "regulated" | "unknown";
      blast_radius: "single_asset" | "service" | "tenant" | "organization" | "unknown";
      rationale: string;
    };
  };
  evidence: string[];
  remediation: {
    summary: string;
    steps: string[];
    verification: string | null;
    patch: SuggestedPatch | null;
  } | null;
  investigation_steps: string[];
  references: string[];
  policy: PolicySummary;
  data_handling: DataHandling;
  usage: Usage;
  runtime: RuntimeInfo;
  triage_notes: string[];
  created_at: string;
}

export interface AlertResponse {
  request_id: string;
  status: "completed";
  tenant: TenantSummary;
  incident_id: string;
  assessment: {
    title: string;
    summary: string;
    severity: Severity;
    confidence: number;
    risk_score: number;
    attack_stage: string;
  };
  signal_count: number;
  window_start: string | null;
  window_end: string | null;
  clusters: Array<{
    id: string;
    label: string;
    alert_ids: string[];
    rationale: string;
  }>;
  timeline: Array<{
    timestamp: string;
    event: string;
    alert_ids: string[];
    significance: Severity;
  }>;
  indicators: Array<{
    type: string;
    value: string;
    role: "malicious" | "suspicious" | "benign" | "unknown";
    context: string | null;
  }>;
  impacted_assets: Array<{
    type: string;
    name: string;
    impact: string;
  }>;
  mitre_techniques: Array<{ id: string; name: string }>;
  containment_actions: Array<{
    priority: number;
    action: string;
    rationale: string;
    reversible: boolean;
  }>;
  investigation_steps: string[];
  false_positive_likelihood: number;
  analyst_notes: string[];
  data_handling: DataHandling;
  usage: Usage;
  runtime: RuntimeInfo;
  created_at: string;
}

export interface AuditEvent {
  request_id: string;
  timestamp: string;
  tenant_id: string;
  plan: Plan;
  endpoint: string;
  status: string;
  verdict: Verdict | null;
  findings_total: number;
  findings_blocking: number;
  redactions_total: number;
  prompt_tokens: number;
  completion_tokens: number;
  cache_hit_tokens: number;
  upstream_cost_usd: number;
  zdr: boolean;
  llm_mode: string;
  latency_ms: number;
}

export interface AuditResponse {
  events: AuditEvent[];
  count: number;
}

export interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
    request_id?: string | null;
    details?: {
      errors?: Array<{ path: string; type: string; message: string }>;
      [key: string]: unknown;
    } | null;
  };
}

export interface PRReviewRequest {
  repository: {
    provider: "github" | "gitlab" | "bitbucket" | "azure_devops" | "local";
    owner: string;
    name: string;
    url?: string | null;
    default_branch?: string;
  };
  pull_request: {
    number?: number | null;
    title: string;
    description?: string;
    author?: string | null;
    base_sha?: string | null;
    head_sha?: string | null;
    source_branch?: string | null;
    target_branch?: string | null;
  };
  diff: string;
  changed_files?: Array<{
    path: string;
    status: "added" | "modified" | "removed" | "renamed" | "copied" | "unknown";
    additions?: number | null;
    deletions?: number | null;
    language?: string | null;
  }>;
  dependency_changes?: Array<{
    ecosystem: string;
    name: string;
    from_version?: string | null;
    to_version?: string | null;
    change_type?: "added" | "removed" | "updated" | "unknown";
    manifest?: string | null;
    advisory_ids?: string[];
  }>;
  context_snippets?: Array<{
    path: string;
    content: string;
    start_line?: number;
    language?: string | null;
  }>;
  policy_profile?: string | null;
  options: {
    thinking: ThinkingMode;
    reasoning_effort: ReasoningEffort;
    include_patches: boolean;
    min_severity: Severity;
    max_findings?: number | null;
    zdr?: boolean | null;
  };
}

export interface TriageRequest {
  repository?: {
    provider: "github" | "gitlab" | "bitbucket" | "azure_devops" | "local";
    owner: string;
    name: string;
    default_branch?: string;
  };
  revision?: string | null;
  finding: {
    scanner: string;
    rule_id: string;
    title: string;
    message: string;
    severity: Severity;
    file: string;
    start_line: number;
    end_line?: number | null;
    snippet?: string | null;
    cwe?: string | null;
    properties?: Record<string, unknown>;
  };
  code_context: Array<{
    file: string;
    content: string;
    start_line?: number;
    language?: string | null;
  }>;
  policy_profile?: string | null;
  options: {
    thinking: ThinkingMode;
    reasoning_effort: ReasoningEffort;
    include_patch: boolean;
    zdr?: boolean | null;
  };
}

export interface AlertsRequest {
  alerts: Array<Record<string, unknown>>;
  window_start?: string | null;
  window_end?: string | null;
  environment?: string | null;
  context?: Record<string, unknown>;
  policy_profile?: string | null;
  options: {
    thinking: ThinkingMode;
    reasoning_effort: ReasoningEffort;
    zdr?: boolean | null;
    max_alerts: number;
    include_raw: boolean;
  };
}
