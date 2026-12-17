"""Defence-in-depth redaction for log output.

Application logs never intentionally include credentials; this catches the
accidental case (a debug line, an exception message echoing a payload).
"""

from __future__ import annotations

import re

_RULES = [
    (
        re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9\-._~+/]+=*"),
        lambda m: "Bearer [redacted]",
    ),
    (
        re.compile(
            r"(?i)\b(password|passwd|secret|token|api[_-]?key)\b\s*[=:]\s*[^\s,;&'\"]+"
        ),
        lambda m: f"{m.group(1)}=[redacted]",
    ),
    (
        re.compile(r"(?i)(postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:)[^@\s]+@"),
        lambda m: f"{m.group(1)}[redacted]@",
    ),
]


def redact_text(text: str) -> str:
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text
