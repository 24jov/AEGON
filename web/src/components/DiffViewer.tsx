import { useMemo } from "react";

interface DiffRow {
  kind: "header" | "meta" | "hunk" | "add" | "remove" | "context";
  oldLine: number | null;
  newLine: number | null;
  text: string;
}

const hunkPattern = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

function parseDiff(diff: string): DiffRow[] {
  const rows: DiffRow[] = [];
  let oldLine = 0;
  let newLine = 0;
  for (const line of diff.replace(/\r\n/g, "\n").split("\n")) {
    if (line.startsWith("diff --git")) {
      rows.push({ kind: "header", oldLine: null, newLine: null, text: line });
      continue;
    }
    if (line.startsWith("index ") || line.startsWith("--- ") || line.startsWith("+++ ") || line.startsWith("new file") || line.startsWith("deleted file")) {
      rows.push({ kind: "meta", oldLine: null, newLine: null, text: line });
      continue;
    }
    const hunk = hunkPattern.exec(line);
    if (hunk) {
      oldLine = Number(hunk[1]);
      newLine = Number(hunk[2]);
      rows.push({ kind: "hunk", oldLine: null, newLine: null, text: line });
      continue;
    }
    if (line.startsWith("+")) {
      rows.push({ kind: "add", oldLine: null, newLine, text: line.slice(1) });
      newLine += 1;
      continue;
    }
    if (line.startsWith("-")) {
      rows.push({ kind: "remove", oldLine, newLine: null, text: line.slice(1) });
      oldLine += 1;
      continue;
    }
    if (line.startsWith(" ")) {
      rows.push({ kind: "context", oldLine, newLine, text: line.slice(1) });
      oldLine += 1;
      newLine += 1;
      continue;
    }
    if (line === "") {
      rows.push({ kind: "context", oldLine: null, newLine: null, text: " " });
      continue;
    }
    rows.push({ kind: "meta", oldLine: null, newLine: null, text: line });
  }
  return rows;
}

export function DiffViewer({ diff, maxHeight = 420 }: { diff: string; maxHeight?: number }) {
  const rows = useMemo(() => parseDiff(diff), [diff]);
  return (
    <div className="diff-viewer" style={{ maxHeight }}>
      <div className="diff-grid">
        {rows.map((row, index) => (
          <div className={`diff-row ${row.kind}`} key={`${index}-${row.text.slice(0, 12)}`}>
            <span className="diff-gutter">{row.oldLine ?? ""}</span>
            <span className="diff-gutter">{row.newLine ?? ""}</span>
            <span className="diff-mark">
              {row.kind === "add" ? "+" : row.kind === "remove" ? "−" : ""}
            </span>
            <span className="diff-text">{row.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
