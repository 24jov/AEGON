import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, ApiError } from "../api/client";
import type { MeResponse, ReadyResponse } from "../api/types";
import {
  loadHistory,
  loadSettings,
  saveHistory,
  saveSettings as persistSettings,
  type AppSettings,
  type HistoryItem,
} from "../lib/storage";

export type ConnectionStatus = "checking" | "online" | "offline" | "unauthorized";

export interface ConnectionState {
  status: ConnectionStatus;
  ready: ReadyResponse | null;
  me: MeResponse | null;
  error: string | null;
}

export interface Toast {
  id: string;
  tone: "success" | "error" | "info";
  title: string;
  message?: string;
}

interface AppContextValue {
  settings: AppSettings;
  connection: ConnectionState;
  history: HistoryItem[];
  keyModalOpen: boolean;
  toasts: Toast[];
  updateSettings: (settings: AppSettings) => Promise<void>;
  addHistory: (item: Omit<HistoryItem, "id" | "createdAt">) => void;
  openKeyModal: () => void;
  closeKeyModal: () => void;
  pushToast: (toast: Omit<Toast, "id">) => void;
  dismissToast: (id: string) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

const initialConnection: ConnectionState = {
  status: "checking",
  ready: null,
  me: null,
  error: null,
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<AppSettings>(() => loadSettings());
  const [connection, setConnection] = useState<ConnectionState>(initialConnection);
  const [history, setHistory] = useState<HistoryItem[]>(() => loadHistory());
  const [keyModalOpen, setKeyModalOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef<number[]>([]);

  const dismissToast = useCallback((id: string) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<Toast, "id">) => {
      const item = { ...toast, id: crypto.randomUUID() };
      setToasts((current) => [...current.slice(-2), item]);
      const timer = window.setTimeout(() => dismissToast(item.id), 4000);
      timers.current.push(timer);
    },
    [dismissToast],
  );

  useEffect(() => {
    return () => {
      timers.current.forEach((timer) => window.clearTimeout(timer));
    };
  }, []);

  const runConnectionCheck = useCallback(async (candidate: AppSettings) => {
    try {
      const ready = await api.ready(candidate);
      if (ready.status !== "ready") {
        setConnection({
          status: "offline",
          ready,
          me: null,
          error: ready.problems.join(" · ") || "The engine is not ready.",
        });
        return;
      }
      try {
        const me = await api.me(candidate);
        setConnection({ status: "online", ready, me, error: null });
      } catch (error) {
        setConnection({
          status: error instanceof ApiError && error.status === 401 ? "unauthorized" : "offline",
          ready,
          me: null,
          error: error instanceof Error ? error.message : "The API key could not be verified.",
        });
      }
    } catch (error) {
      setConnection({
        status: "offline",
        ready: null,
        me: null,
        error: error instanceof Error ? error.message : "Unable to reach the API.",
      });
    }
  }, []);

  useEffect(() => {
    void runConnectionCheck(settings);
  }, [settings, runConnectionCheck]);

  const updateSettings = useCallback(
    async (next: AppSettings) => {
      const normalized = {
        apiBaseUrl: next.apiBaseUrl.trim().replace(/\/+$/, ""),
        tenantApiKey: next.tenantApiKey.trim(),
        deepseekApiKey: next.deepseekApiKey.trim(),
      };
      setSettings(normalized);
      persistSettings(normalized);
      await runConnectionCheck(normalized);
    },
    [runConnectionCheck],
  );

  const addHistory = useCallback((item: Omit<HistoryItem, "id" | "createdAt">) => {
    setHistory((current) => {
      const next = [
        { ...item, id: crypto.randomUUID(), createdAt: new Date().toISOString() },
        ...current,
      ].slice(0, 40);
      saveHistory(next);
      return next;
    });
  }, []);

  const value = useMemo<AppContextValue>(
    () => ({
      settings,
      connection,
      history,
      keyModalOpen,
      toasts,
      updateSettings,
      addHistory,
      openKeyModal: () => setKeyModalOpen(true),
      closeKeyModal: () => setKeyModalOpen(false),
      pushToast,
      dismissToast,
    }),
    [
      settings,
      connection,
      history,
      keyModalOpen,
      toasts,
      updateSettings,
      addHistory,
      pushToast,
      dismissToast,
    ],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp must be used inside AppProvider");
  return value;
}
