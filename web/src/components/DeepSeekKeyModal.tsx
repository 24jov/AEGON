import { useEffect, useState, type FormEvent } from "react";
import { Check, Eye, EyeOff, LoaderCircle, X } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useApp } from "../state/AppContext";

function friendlyError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "deepseek_auth_failed") {
      return "DeepSeek rejected this key. Check it and try again.";
    }
    if (error.code === "deepseek_connection_error") {
      return "Could not reach DeepSeek. Check your internet connection.";
    }
    if (error.code === "deepseek_timeout") {
      return "DeepSeek took too long to respond. Try again.";
    }
    if (error.status === 0) {
      return "Could not reach the AEGON server.";
    }
    return error.message;
  }
  return error instanceof Error ? error.message : "Could not verify the key.";
}

export function DeepSeekKeyModal() {
  const { settings, keyModalOpen, closeKeyModal, updateSettings, pushToast } = useApp();
  const [key, setKey] = useState("");
  const [apiBaseUrl, setApiBaseUrl] = useState("");
  const [tenantApiKey, setTenantApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!keyModalOpen) return;
    setKey(settings.deepseekApiKey);
    setApiBaseUrl(settings.apiBaseUrl);
    setTenantApiKey(settings.tenantApiKey);
    setError(null);
    setShowKey(false);
  }, [keyModalOpen, settings]);

  useEffect(() => {
    if (!keyModalOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeKeyModal();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [keyModalOpen, closeKeyModal]);

  if (!keyModalOpen) return null;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = key.trim();
    if (!trimmed) {
      setError("Paste your DeepSeek API key first.");
      return;
    }
    setBusy(true);
    setError(null);
    const candidate = {
      apiBaseUrl: apiBaseUrl.trim().replace(/\/+$/, ""),
      tenantApiKey: tenantApiKey.trim() || settings.tenantApiKey,
      deepseekApiKey: trimmed,
    };
    try {
      await api.verifyDeepSeekKey(candidate, trimmed);
      await updateSettings(candidate);
      pushToast({ tone: "success", title: "DeepSeek key added", message: "Live analyses are ready." });
      closeKeyModal();
    } catch (requestError) {
      setError(friendlyError(requestError));
    } finally {
      setBusy(false);
    }
  };

  const removeKey = async () => {
    setBusy(true);
    setError(null);
    try {
      await updateSettings({ ...settings, deepseekApiKey: "" });
      pushToast({ tone: "success", title: "DeepSeek key removed" });
      closeKeyModal();
    } catch (requestError) {
      setError(friendlyError(requestError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) closeKeyModal();
      }}
    >
      <section className="modal key-modal" role="dialog" aria-modal="true" aria-labelledby="key-modal-title">
        <div className="modal-head">
          <div>
            <h2 id="key-modal-title">Add your DeepSeek API key</h2>
            <p>Use your own key for live reviews and analyses. It stays in this browser.</p>
          </div>
          <button type="button" className="icon-button" onClick={closeKeyModal} disabled={busy} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={save}>
          <label className="field">
            <span>DeepSeek API key</span>
            <div className="input-wrap">
              <input
                autoFocus
                className="input mono"
                type={showKey ? "text" : "password"}
                value={key}
                onChange={(event) => setKey(event.target.value)}
                placeholder="sk-..."
                autoComplete="off"
                spellCheck={false}
              />
              <button
                type="button"
                className="input-icon"
                onClick={() => setShowKey((value) => !value)}
                aria-label={showKey ? "Hide key" : "Show key"}
              >
                {showKey ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </label>

          <div className="key-hint-row">
            <span>Sent with each analysis and used only to call DeepSeek. Never stored on the server.</span>
            <a href="https://platform.deepseek.com/api_keys" target="_blank" rel="noreferrer">
              Get a key
            </a>
          </div>

          {error ? <div className="form-error">{error}</div> : null}

          <details className="advanced">
            <summary>Connection details</summary>
            <div className="advanced-grid">
              <label className="field">
                <span>AEGON API URL</span>
                <input
                  className="input"
                  value={apiBaseUrl}
                  onChange={(event) => setApiBaseUrl(event.target.value)}
                  placeholder="Same origin"
                />
              </label>
              <label className="field">
                <span>AEGON API key</span>
                <input
                  className="input mono"
                  type="password"
                  value={tenantApiKey}
                  onChange={(event) => setTenantApiKey(event.target.value)}
                  placeholder="sk-local-dev-change-me"
                  autoComplete="off"
                />
              </label>
            </div>
            <p className="advanced-note">Only change these if you run AEGON somewhere other than this page.</p>
          </details>

          <div className="modal-actions">
            {settings.deepseekApiKey ? (
              <button type="button" className="text-button danger" onClick={() => void removeKey()} disabled={busy}>
                Remove key
              </button>
            ) : (
              <span />
            )}
            <div className="modal-actions-right">
              <button type="button" className="btn secondary" onClick={closeKeyModal} disabled={busy}>
                Cancel
              </button>
              <button type="submit" className="btn primary" disabled={busy}>
                {busy ? <LoaderCircle size={15} className="spin" /> : <Check size={15} />}
                {busy ? "Checking key" : "Save key"}
              </button>
            </div>
          </div>
        </form>
      </section>
    </div>
  );
}
