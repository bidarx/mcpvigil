"""Secret detection and safe value masking for MCP configuration files."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SecretMatch:
    kind: str
    masked_value: str


# Curated high-confidence secret patterns
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI API Key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}\b")),
    ("Anthropic API Key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub Token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("GitHub Fine-Grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("Stripe Secret Key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("Bearer Token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{24,}\b")),
)

ENV_VAR_REF_RE = re.compile(r"^\$\{?[A-Za-z_][A-Za-z0-9_]*\}?$|^%[A-Za-z_][A-Za-z0-9_]*%$")

PLACEHOLDER_VALUES = {
    "",
    "your_api_key",
    "your-api-key",
    "your_token",
    "your-token",
    "replace_me",
    "changeme",
    "todo",
    "xxx",
    "<api_key>",
    "<token>",
    "akiaiosfodnn7example",
}

SENSITIVE_KEY_HINTS = (
    "key",
    "token",
    "secret",
    "password",
    "passwd",
    "auth",
    "credential",
    "bearer",
    "pat",
)


def mask_secret(value: str) -> str:
    """Return a safely masked representation of a secret string."""
    stripped = value.strip()
    if len(stripped) <= 8:
        return "****"
    return f"{stripped[:4]}...{stripped[-4:]}"


def shannon_entropy(text: str) -> float:
    """Compute Shannon entropy (bits per character) for a string."""
    if not text:
        return 0.0
    freq: dict[str, int] = {}
    for ch in text:
        freq[ch] = freq.get(ch, 0) + 1
    length = len(text)
    return -sum((count / length) * math.log2(count / length) for count in freq.values())


def is_env_reference(value: str) -> bool:
    """Return True if value looks like an environment variable interpolation."""
    return bool(ENV_VAR_REF_RE.match(value.strip()))


def is_placeholder(value: str) -> bool:
    """Return True if value looks like an unfilled placeholder."""
    normalized = value.strip().lower()
    if normalized in PLACEHOLDER_VALUES:
        return True
    if normalized.startswith("<your") or normalized.startswith("your_"):
        return True
    return False


def detect_secret(value: str, key_name: str = "") -> SecretMatch | None:
    """Detect whether a string contains a hardcoded secret."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped or is_env_reference(stripped) or is_placeholder(stripped):
        return None

    for kind, pattern in SECRET_PATTERNS:
        match = pattern.search(stripped)
        if match:
            return SecretMatch(kind=kind, masked_value=mask_secret(match.group(0)))

    # Heuristic check for sensitive env/header keys holding high-entropy literals
    lower_key = key_name.lower()
    if (
        lower_key
        and any(hint in lower_key for hint in SENSITIVE_KEY_HINTS)
        and len(stripped) >= 20
        and " " not in stripped
        and not stripped.startswith(("http://", "https://", "/", "\\"))
        and shannon_entropy(stripped) >= 3.6
    ):
        return SecretMatch(
            kind="High-Entropy Credential",
            masked_value=mask_secret(stripped),
        )

    return None
