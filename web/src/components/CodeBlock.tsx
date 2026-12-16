import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { copyText } from "../lib/format";
import { useApp } from "../state/AppContext";

export function CodeBlock({
  code,
  language = "text",
  title,
  maxHeight = 280,
}: {
  code: string;
  language?: string;
  title?: string;
  maxHeight?: number;
}) {
  const { pushToast } = useApp();
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await copyText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      pushToast({ tone: "error", title: "Copy failed", message: "Select the text and copy manually." });
    }
  };

  return (
    <div className="code-block">
      <div className="code-block-head">
        <span>{title ?? language}</span>
        <button type="button" className="code-copy" onClick={() => void copy()}>
          {copied ? <Check size={13} /> : <Copy size={13} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre style={{ maxHeight }}><code>{code}</code></pre>
    </div>
  );
}
