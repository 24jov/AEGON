from __future__ import annotations

from enum import StrEnum


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


SEVERITY_RANK: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


class FindingCategory(StrEnum):
    INJECTION = "injection"
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    SECRETS = "secrets"
    CRYPTOGRAPHY = "cryptography"
    DESERIALIZATION = "deserialization"
    XSS = "xss"
    SSRF = "ssrf"
    PATH_TRAVERSAL = "path_traversal"
    RACE_CONDITION = "race_condition"
    INSECURE_CONFIG = "insecure_config"
    DEPENDENCY = "dependency"
    PRIVACY = "privacy"
    BUSINESS_LOGIC = "business_logic"
    OTHER = "other"


class Verdict(StrEnum):
    PASS = "pass"
    WARN = "warn"
    BLOCK = "block"


class Priority(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class ThinkingMode(StrEnum):
    AUTO = "auto"
    ENABLED = "enabled"
    DISABLED = "disabled"


class ReasoningEffort(StrEnum):
    LOW = "low"
    HIGH = "high"
    MAX = "max"


class LLMMode(StrEnum):
    LIVE = "live"
    MOCK = "mock"


class Plan(StrEnum):
    DEVELOPER = "developer"
    TEAM = "team"
    ENTERPRISE = "enterprise"
    GOVERNMENT = "government"


class AlertIndicatorType(StrEnum):
    IPV4 = "ipv4"
    IPV6 = "ipv6"
    DOMAIN = "domain"
    URL = "url"
    FILE_HASH = "file_hash"
    PROCESS = "process"
    USER = "user"
    EMAIL = "email"
    OTHER = "other"
