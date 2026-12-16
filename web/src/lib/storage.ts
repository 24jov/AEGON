export interface AppSettings {
  apiBaseUrl: string;
  tenantApiKey: string;
  deepseekApiKey: string;
}

const SETTINGS_KEY = "aegon.settings.v1";
const HISTORY_KEY = "aegon.history.v1";
const LEGACY_SETTINGS_KEY = "aegis.settings.v1";
const LEGACY_HISTORY_KEY = "aegis.history.v1";

export const DEFAULT_SETTINGS: AppSettings = {
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL ?? "",
  tenantApiKey: "sk-local-dev-change-me",
  deepseekApiKey: "",
};

export function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY) ?? localStorage.getItem(LEGACY_SETTINGS_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    const parsed = JSON.parse(raw) as Partial<AppSettings> & { apiKey?: string };
    return {
      apiBaseUrl: typeof parsed.apiBaseUrl === "string" ? parsed.apiBaseUrl : DEFAULT_SETTINGS.apiBaseUrl,
      tenantApiKey:
        typeof parsed.tenantApiKey === "string"
          ? parsed.tenantApiKey
          : typeof parsed.apiKey === "string"
            ? parsed.apiKey
            : DEFAULT_SETTINGS.tenantApiKey,
      deepseekApiKey:
        typeof parsed.deepseekApiKey === "string" ? parsed.deepseekApiKey : DEFAULT_SETTINGS.deepseekApiKey,
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function saveSettings(settings: AppSettings): void {
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  localStorage.removeItem(LEGACY_SETTINGS_KEY);
}

export type HistoryKind = "review" | "triage" | "alerts";

export interface HistoryItem {
  id: string;
  kind: HistoryKind;
  title: string;
  subtitle: string;
  createdAt: string;
  verdict?: "pass" | "warn" | "block";
  risk?: number;
  findings?: number;
  mode?: string;
}

export function loadHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY) ?? localStorage.getItem(LEGACY_HISTORY_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as HistoryItem[];
    return Array.isArray(parsed) ? parsed.slice(0, 40) : [];
  } catch {
    return [];
  }
}

export function saveHistory(history: HistoryItem[]): void {
  localStorage.setItem(HISTORY_KEY, JSON.stringify(history.slice(0, 40)));
  localStorage.removeItem(LEGACY_HISTORY_KEY);
}
