from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from aegon.core.config import Settings

_HUNK_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@ ?(?P<section>.*)$"
)

_SECURITY_KEYWORDS = {
    "auth",
    "authorize",
    "authorization",
    "permission",
    "role",
    "admin",
    "token",
    "secret",
    "password",
    "credential",
    "session",
    "cookie",
    "crypto",
    "encrypt",
    "decrypt",
    "sign",
    "verify",
    "sql",
    "query",
    "execute",
    "exec",
    "eval",
    "subprocess",
    "shell",
    "path",
    "file",
    "upload",
    "download",
    "redirect",
    "url",
    "http",
    "xml",
    "yaml",
    "pickle",
    "deserialize",
    "serialize",
    "template",
    "html",
    "sanitize",
    "escape",
    "validate",
    "tenant",
    "policy",
    "billing",
}


def normalize_path(path: str) -> str:
    cleaned = path.strip()
    if cleaned.startswith('"') and cleaned.endswith('"'):
        try:
            cleaned = json.loads(cleaned)
        except json.JSONDecodeError:
            cleaned = cleaned[1:-1]
    if "\t" in cleaned:
        cleaned = cleaned.split("\t", 1)[0]
    if cleaned in {"/dev/null", "dev/null"}:
        return "/dev/null"
    if cleaned.startswith(("a/", "b/")):
        cleaned = cleaned[2:]
    return cleaned[2:] if cleaned.startswith("./") else cleaned


def _safe_posix(path: str) -> str:
    try:
        return str(PurePosixPath(path))
    except ValueError:
        return path


@dataclass(frozen=True)
class DiffLine:
    kind: str  # " " | "+" | "-"
    old_line: int | None
    new_line: int | None
    content: str


@dataclass
class Hunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    section: str
    lines: list[DiffLine] = field(default_factory=list)


@dataclass
class FileDiff:
    old_path: str
    new_path: str
    status: str = "modified"
    hunks: list[Hunk] = field(default_factory=list)
    binary: bool = False
    header_lines: list[str] = field(default_factory=list)

    @property
    def path(self) -> str:
        if self.new_path != "/dev/null":
            return _safe_posix(normalize_path(self.new_path))
        return _safe_posix(normalize_path(self.old_path))

    @property
    def aliases(self) -> set[str]:
        paths = {
            normalize_path(self.old_path),
            normalize_path(self.new_path),
            f"a/{normalize_path(self.old_path)}",
            f"b/{normalize_path(self.new_path)}",
        }
        return {path for path in paths if path and path != "/dev/null"}

    @property
    def added_lines(self) -> int:
        return sum(1 for hunk in self.hunks for line in hunk.lines if line.kind == "+")

    @property
    def removed_lines(self) -> int:
        return sum(1 for hunk in self.hunks for line in hunk.lines if line.kind == "-")

    @property
    def hunk_count(self) -> int:
        return len(self.hunks)


def _diff_git_paths(line: str) -> tuple[str, str] | None:
    try:
        parts = shlex.split(line)
    except ValueError:
        return None
    if len(parts) >= 4 and parts[0] == "diff" and parts[1] == "--git":
        return normalize_path(parts[2]), normalize_path(parts[3])
    return None


def parse_unified_diff(diff: str) -> list[FileDiff]:
    lines = diff.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    files: list[FileDiff] = []
    current: FileDiff | None = None
    i = 0

    def flush() -> None:
        nonlocal current
        if current is not None and (current.hunks or current.binary or current.header_lines):
            if current.old_path == "/dev/null" and current.new_path == "/dev/null":
                current = None
                return
            files.append(current)
        current = None

    while i < len(lines):
        line = lines[i]
        if line.startswith("diff --git "):
            flush()
            paths = _diff_git_paths(line)
            if paths:
                current = FileDiff(old_path=paths[0], new_path=paths[1])
            else:
                current = FileDiff(old_path="/dev/null", new_path="unknown")
            i += 1
            continue

        if current is None and line.startswith("--- "):
            current = FileDiff(old_path="/dev/null", new_path="/dev/null")
            current.old_path = normalize_path(line[4:])
            i += 1
            continue

        if current is None:
            i += 1
            continue

        if line.startswith("new file mode"):
            current.status = "added"
            i += 1
            continue
        if line.startswith("deleted file mode"):
            current.status = "removed"
            i += 1
            continue
        if line.startswith("rename from "):
            current.status = "renamed"
            current.old_path = normalize_path(line[len("rename from ") :])
            i += 1
            continue
        if line.startswith("rename to "):
            current.status = "renamed"
            current.new_path = normalize_path(line[len("rename to ") :])
            i += 1
            continue
        if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            current.binary = True
            current.header_lines.append(line)
            i += 1
            continue
        if line.startswith("--- "):
            if current.hunks:
                # A new file block without a diff --git prefix.
                flush()
                current = FileDiff(old_path=normalize_path(line[4:]), new_path="/dev/null")
            else:
                current.old_path = normalize_path(line[4:])
            i += 1
            continue
        if line.startswith("+++ "):
            current.new_path = normalize_path(line[4:])
            i += 1
            continue

        match = _HUNK_RE.match(line)
        if match:
            hunk = Hunk(
                old_start=int(match.group("old_start")),
                old_count=int(match.group("old_count") or 1),
                new_start=int(match.group("new_start")),
                new_count=int(match.group("new_count") or 1),
                section=match.group("section") or "",
            )
            current.hunks.append(hunk)
            i += 1
            old_no, new_no = hunk.old_start, hunk.new_start
            old_seen = new_seen = 0
            while i < len(lines) and (old_seen < hunk.old_count or new_seen < hunk.new_count):
                raw = lines[i]
                if raw.startswith("\\ No newline"):
                    i += 1
                    continue
                if raw.startswith("+"):
                    hunk.lines.append(DiffLine("+", None, new_no, raw[1:]))
                    new_no += 1
                    new_seen += 1
                elif raw.startswith("-"):
                    hunk.lines.append(DiffLine("-", old_no, None, raw[1:]))
                    old_no += 1
                    old_seen += 1
                elif raw.startswith(" "):
                    hunk.lines.append(DiffLine(" ", old_no, new_no, raw[1:]))
                    old_no += 1
                    new_no += 1
                    old_seen += 1
                    new_seen += 1
                elif raw == "":
                    hunk.lines.append(DiffLine(" ", old_no, new_no, ""))
                    old_no += 1
                    new_no += 1
                    old_seen += 1
                    new_seen += 1
                else:
                    break
                i += 1
            continue

        current.header_lines.append(line)
        i += 1

    flush()
    return files


def _file_priority(file: FileDiff) -> int:
    path = file.path.lower()
    name = PurePosixPath(path).name.lower()
    score = 0
    if any(token in path for token in ("auth", "security", "crypto", "permission", "session")):
        score += 40
    if any(token in path for token in ("middleware", "route", "controller", "handler", "api/", "views/")):
        score += 30
    if name in {
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "requirements.txt",
        "pyproject.toml",
        "package.json",
        "go.mod",
        "cargo.toml",
        "gemfile",
        "pom.xml",
        "build.gradle",
    } or path.endswith((".env", ".yaml", ".yml", ".toml", ".tf", ".tfvars")):
        score += 25
    if any(token in path for token in ("migration", "schema", "model")):
        score += 15
    if any(token in path for token in ("test", "spec", "__tests__")):
        score -= 5
    if path.endswith((".md", ".rst", ".txt")) and name not in {"requirements.txt"}:
        score -= 20
    score += min(file.added_lines + file.removed_lines, 100) // 10
    return score


def _hunk_priority(hunk: Hunk) -> int:
    changed = [line.content.lower() for line in hunk.lines if line.kind in {"+", "-"}]
    score = sum(1 for line in changed for keyword in _SECURITY_KEYWORDS if keyword in line)
    return score * 10 + len(changed)


def _clip_line(content: str, max_line_chars: int = 500) -> str:
    if len(content) <= max_line_chars:
        return content
    return content[:max_line_chars] + " …"


def _render_hunk(hunk: Hunk, width: int) -> str:
    header = (
        f"@@ -{hunk.old_start},{hunk.old_count} "
        f"+{hunk.new_start},{hunk.new_count} @@"
    )
    if hunk.section:
        header += f" {hunk.section}"
    rendered = [header]
    for line in hunk.lines:
        old = f"{line.old_line}" if line.old_line is not None else ""
        new = f"{line.new_line}" if line.new_line is not None else ""
        rendered.append(
            f"{old:>{width}} {new:>{width}} | {line.kind}{_clip_line(line.content)}"
        )
    return "\n".join(rendered)


def render_file(file: FileDiff, max_chars: int) -> str:
    width = 5
    for hunk in file.hunks:
        width = max(width, len(str(hunk.old_start + hunk.old_count)), len(str(hunk.new_start + hunk.new_count)))
    header = (
        f"### FILE: {file.path} | status: {file.status} | "
        f"+{file.added_lines} -{file.removed_lines} | hunks: {file.hunk_count}"
    )
    if file.binary:
        return f"{header}\n[binary content omitted]"
    if not file.hunks:
        return f"{header}\n[no textual hunks]"

    budget = max_chars - len(header) - 40
    rendered_hunks: list[tuple[int, str]] = []
    for index, hunk in enumerate(file.hunks):
        rendered_hunks.append((index, _render_hunk(hunk, width)))

    total = sum(len(item[1]) + 1 for item in rendered_hunks)
    if total > budget:
        ranked = sorted(
            rendered_hunks,
            key=lambda item: (_hunk_priority(file.hunks[item[0]]), -item[0]),
            reverse=True,
        )
        selected: list[tuple[int, str]] = []
        used = 0
        for item in ranked:
            cost = len(item[1]) + 1
            if used + cost <= budget:
                selected.append(item)
                used += cost
        if not selected:
            first = rendered_hunks[0][1]
            selected = [(0, first[: max(100, budget)])]
        selected.sort(key=lambda item: item[0])
        body = "\n".join(item[1] for item in selected)
        body += "\n... [file context truncated]"
        return f"{header}\n{body}"

    return header + "\n" + "\n".join(item[1] for item in rendered_hunks)


@dataclass
class DiffSlice:
    text: str
    files: list[FileDiff]
    omitted_files: list[str]
    context_ranges: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    truncated: bool = False

    @property
    def files_by_path(self) -> dict[str, FileDiff]:
        mapping: dict[str, FileDiff] = {}
        for file in self.files:
            mapping[file.path] = file
            for alias in file.aliases:
                mapping.setdefault(alias, file)
        return mapping

    def resolve_path(self, path: str) -> FileDiff | None:
        normalized = normalize_path(path)
        mapping = self.files_by_path
        if normalized in mapping:
            return mapping[normalized]
        if normalized.startswith(("a/", "b/")):
            return mapping.get(normalized[2:])
        return None

    def line_allowed(self, file: FileDiff, line: int) -> bool:
        for start, end in self.context_ranges.get(file.path, []):
            if start <= line <= end:
                return True
        for hunk in file.hunks:
            if hunk.new_count and hunk.new_start <= line < hunk.new_start + hunk.new_count:
                return True
            if not hunk.new_count and hunk.old_start <= line < hunk.old_start + hunk.old_count:
                return True
        return False


def build_diff_slice(files: list[FileDiff], settings: Settings) -> DiffSlice:
    if not files:
        return DiffSlice(text="", files=[], omitted_files=[])

    ranked = sorted(files, key=lambda item: (-_file_priority(item), item.path))
    selected = ranked[: settings.max_files_per_review]
    omitted = [item.path for item in ranked[settings.max_files_per_review :]]

    if not selected:
        return DiffSlice(text="", files=[], omitted_files=omitted)

    full = [render_file(file, settings.max_file_chars) for file in selected]
    total = sum(len(chunk) + 2 for chunk in full)
    truncated = bool(omitted)
    if total > settings.max_diff_chars:
        truncated = True
        metadata_budget = 500 * len(selected)
        available = max(2_000, settings.max_diff_chars - metadata_budget)
        per_file = min(settings.max_file_chars, max(1_200, available // len(selected)))
        rendered = [render_file(file, per_file) for file in selected]
        total = sum(len(chunk) + 2 for chunk in rendered)
        guard = 0
        while total > settings.max_diff_chars and per_file > 600 and guard < 6:
            per_file = max(600, int(per_file * 0.75))
            rendered = [render_file(file, per_file) for file in selected]
            total = sum(len(chunk) + 2 for chunk in rendered)
            guard += 1
    else:
        rendered = full

    text = "\n\n".join(rendered)
    if omitted:
        omitted_preview = "\n".join(f"- {path}" for path in omitted[:100])
        text += (
            "\n\n### OMITTED FILES (budget cap)\n"
            f"{len(omitted)} changed file(s) were not sent to the model:\n{omitted_preview}"
        )
    if len(text) > settings.max_diff_chars:
        text = text[: settings.max_diff_chars].rsplit("\n", 1)[0]
        text += "\n... [diff output truncated]"
        truncated = True

    context_ranges: dict[str, list[tuple[int, int]]] = {}
    for file in selected:
        ranges: list[tuple[int, int]] = []
        for hunk in file.hunks:
            if hunk.new_count:
                ranges.append((hunk.new_start, hunk.new_start + hunk.new_count - 1))
            elif hunk.old_count:
                ranges.append((hunk.old_start, hunk.old_start + hunk.old_count - 1))
        context_ranges[file.path] = ranges

    return DiffSlice(
        text=text,
        files=selected,
        omitted_files=omitted,
        context_ranges=context_ranges,
        truncated=truncated,
    )


def render_context_snippets(snippets: list, max_chars: int) -> tuple[str, dict[str, list[tuple[int, int]]]]:
    if not snippets or max_chars <= 0:
        return "", {}
    chunks: list[str] = []
    ranges: dict[str, list[tuple[int, int]]] = {}
    used = 0
    for snippet in snippets:
        raw_path = getattr(snippet, "path", None) or getattr(snippet, "file", "")
        path = normalize_path(raw_path)
        content = snippet.content
        line_count = content.count("\n") + 1
        block = (
            f"### CONTEXT FILE: {path} | lines {snippet.start_line}-"
            f"{snippet.start_line + line_count - 1}"
            + (f" | language: {snippet.language}" if snippet.language else "")
            + "\n"
            + "\n".join(
                f"{snippet.start_line + index:>5} | {line}" for index, line in enumerate(content.splitlines())
            )
        )
        if used + len(block) + 2 > max_chars:
            break
        chunks.append(block)
        used += len(block) + 2
        ranges.setdefault(path, []).append(
            (snippet.start_line, snippet.start_line + line_count - 1)
        )
    return "\n\n".join(chunks), ranges
