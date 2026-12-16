import { Component, type ErrorInfo, type ReactNode } from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";

export class ErrorBoundary extends Component<{ children: ReactNode }, { hasError: boolean }> {
  state = { hasError: false };

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("AEGON render failure", error, info.componentStack);
  }

  render(): ReactNode {
    if (!this.state.hasError) return this.props.children;
    return (
      <div className="fatal-error">
        <span className="fatal-icon"><ShieldAlert size={28} /></span>
        <span className="eyebrow">CONSOLE RECOVERY</span>
        <h1>The command center lost its thread.</h1>
        <p>Reload the console to reconnect to the security engine. No analysis state is lost on the server.</p>
        <button type="button" className="btn primary" onClick={() => window.location.reload()}>
          <RefreshCw size={15} /> Reload console
        </button>
      </div>
    );
  }
}
