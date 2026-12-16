from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from re import Pattern
from typing import Any


@dataclass(frozen=True)
class Redaction:
    kind: str
    placeholder: str
    value: str


@dataclass
class SanitizationResult:
    text: str
    redactions: list[Redaction] = field(default_factory=list)
    counts: Counter[str] = field(default_factory=Counter)
    _by_placeholder: dict[str, str] = field(default_factory=dict, repr=False)
    _seen_values: dict[tuple[str, str], str] = field(default_factory=dict, repr=False)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def by_type(self) -> dict[str, int]:
        return dict(sorted(self.counts.items()))

    def restore(self, text: str) -> str:
        restored = text
        for placeholder, value in sorted(self._by_placeholder.items(), key=lambda item: -len(item[0])):
            restored = restored.replace(placeholder, value)
        return restored

    def restore_obj(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.restore(value)
        if isinstance(value, list):
            return [self.restore_obj(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.restore_obj(item) for item in value)
        if isinstance(value, dict):
            return {key: self.restore_obj(item) for key, item in value.items()}
        return value


@dataclass(frozen=True)
class PatternRule:
    kind: str
    pattern: Pattern[str]
    group: str | None = None
    validator: Callable[[str], bool] | None = None


def _luhn(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _not_reference(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) < 6:
        return False
    if stripped.lower() in {"true", "false", "none", "null", "changeme", "password", "secret"}:
        return False
    return not stripped.startswith(("$", "{{", "[[", "<%", "%("))


_QUOTED_VALUE = r"""(?P<value>["'])(?P<secret>[^"'\r\n]{6,})["']"""
_SECRET_NAME = (
    r"(?:api[_-]?key|apikey|secret(?:[_-]?key)?|access[_-]?token|auth[_-]?token|"
    r"client[_-]?secret|password|passwd|pwd|private[_-]?key|deepseek[_-]?api[_-]?key)"
)

RULES: tuple[PatternRule, ...] = (
    PatternRule(
        "PRIVATE_KEY",
        re.compile(
            r"-----BEGIN (?:[A-Z0-9 ]*?)PRIVATE KEY-----.*?-----END (?:[A-Z0-9 ]*?)PRIVATE KEY-----",
            re.DOTALL,
        ),
    ),
    PatternRule(
        "AWS_ACCESS_KEY",
        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ),
    PatternRule(
        "GITHUB_TOKEN",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,255}|github_pat_[A-Za-z0-9_]{50,255})\b"),
    ),
    PatternRule(
        "GITLAB_TOKEN",
        re.compile(r"\bglpat-[A-Za-z0-9_-]{20,255}\b"),
    ),
    PatternRule(
        "SLACK_TOKEN",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,255}\b"),
    ),
    PatternRule(
        "STRIPE_KEY",
        re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,255}\b"),
    ),
    PatternRule(
        "DEEPSEEK_KEY",
        re.compile(r"\bsk-(?![A-Za-z0-9]*_(?:live|test)_)[A-Za-z0-9]{24,255}\b"),
    ),
    PatternRule(
        "JWT",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    ),
    PatternRule(
        "BEARER_TOKEN",
        re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]{16,}=*"),
    ),
    PatternRule(
        "QUOTED_SECRET",
        re.compile(
            rf"(?i)\b{_SECRET_NAME}\b\s*[:=]\s*{_QUOTED_VALUE}",
        ),
        group="secret",
        validator=_not_reference,
    ),
    PatternRule(
        "ENV_SECRET",
        re.compile(
            rf"(?im)^\s*(?:export\s+)?{_SECRET_NAME}\s*=\s*(?P<value>[^\s#\"']{{8,}})\s*$",
        ),
        group="value",
        validator=_not_reference,
    ),
    PatternRule(
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,63}\b"),
    ),
    PatternRule(
        "PRIVATE_IPV4",
        re.compile(
            r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|"
            r"172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}|"
            r"127(?:\.\d{1,3}){3}|169\.254(?:\.\d{1,3}){2}|"
            r"100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])(?:\.\d{1,3}){2})\b"
        ),
    ),
    PatternRule(
        "PRIVATE_IPV6",
        re.compile(r"(?i)\b(?:fc|fd)[0-9a-f]{2}:[0-9a-f:]{2,}\b|\bfe80:[0-9a-f:]{2,}\b|::1\b"),
    ),
    PatternRule(
        "SSN",
        re.compile(r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"),
    ),
    PatternRule(
        "CARD_PAN",
        re.compile(r"\b(?:\d[ -]?){12,18}\d\b"),
        validator=_luhn,
    ),
)


class Sanitizer:
    """Mask sensitive values before they leave the trust boundary.

    Placeholders are stable within a request: the same IP/email/secret always
    maps to the same token. That preserves correlation and code semantics upstream,
    and lets the service restore exact values in its response without ever
    persisting the mapping.
    """

    def __init__(self, rules: tuple[PatternRule, ...] = RULES) -> None:
        self._rules = rules

    def sanitize(self, text: str) -> SanitizationResult:
        result = SanitizationResult(text=text)
        if not text:
            return result
        current = text
        for rule in self._rules:
            current = self._apply_rule(current, rule, result)
        result.text = current
        return result

    def _apply_rule(self, text: str, rule: PatternRule, result: SanitizationResult) -> str:
        def replace(match: re.Match[str]) -> str:
            if rule.group:
                raw = match.group(rule.group)
                start, end = match.span(rule.group)
            else:
                raw, start, end = match.group(0), match.start(), match.end()
            if not raw or (rule.validator and not rule.validator(raw)):
                return match.group(0)

            key = (rule.kind, raw)
            existing = result._seen_values.get(key)
            if existing:
                return match.group(0)[: start - match.start()] + existing + match.group(0)[end - match.start() :]

            index = result.counts[rule.kind] + 1
            placeholder = f"[[{rule.kind}_{index}]]"
            while placeholder in text or placeholder in result._by_placeholder:
                index += 1
                placeholder = f"[[{rule.kind}_{index}]]"
            result._by_placeholder[placeholder] = raw
            result._seen_values[key] = placeholder
            result.redactions.append(Redaction(kind=rule.kind, placeholder=placeholder, value=raw))
            result.counts[rule.kind] += 1
            # Replace within the original match, preserving any prefix/suffix
            # (for example the quotes around a secret value).
            return match.group(0)[: start - match.start()] + placeholder + match.group(0)[end - match.start() :]

        return rule.pattern.sub(replace, text)
