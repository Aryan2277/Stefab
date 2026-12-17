"""Scan the built frontend bundle for server secrets or hardcoded tokens.

Only VITE_* values are public by design; anything that looks like a database
URL, JWT secret, private key or provider key must never reach dist/.

    venv\\Scripts\\python.exe scripts\\scan_frontend_bundle.py --dist ../stefab-planning/dist
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PATTERNS = [
    ("database URL", re.compile(r"postgres(?:ql)?(?:\+\w+)?://[^\s\"']+")),
    # A bare variable name in UI copy is fine; a bundled assignment with a value is not.
    (
        "server setting assignment",
        re.compile(
            r"\b(SECRET_KEY|MIGRATION_DATABASE_URL|DATABASE_URL)\b\s*[:=]\s*[\"'`][^\"'`]{4,}"
        ),
    ),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("Stripe live key", re.compile(r"\b(?:sk|pk)_live_[A-Za-z0-9]{10,}\b")),
    ("Supabase service role", re.compile(r"service_role")),
    ("embedded JWT", re.compile(r"\beyJhbGciOi[A-Za-z0-9_-]{10,}\.")),
    ("hardcoded bearer", re.compile(r"Bearer\s+[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}")),
]

SKIP_SUFFIXES = {".map"}


def scan(root: Path) -> tuple[int, list[tuple[Path, str, str]]]:
    findings = []
    files = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix in SKIP_SUFFIXES:
            continue
        files += 1
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for label, pattern in PATTERNS:
            match = pattern.search(text)
            if match:
                findings.append((path, label, match.group(0)[:80]))
    return files, findings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", default="../stefab-planning/dist")
    args = parser.parse_args()

    root = Path(args.dist).resolve()
    if not root.is_dir():
        print(f"Build output not found: {root} (run the frontend build first)", file=sys.stderr)
        return 2

    files, findings = scan(root)
    print(f"Scanned {files} file(s) under {root}")
    if findings:
        for path, label, snippet in findings:
            print(f"  LEAK [{label}] {path.name}: {snippet}")
        print(f"RESULT: {len(findings)} potential secret(s) found in the bundle.")
        return 1
    print("RESULT: no database URLs, private keys, provider keys or embedded tokens found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
