#!/usr/bin/env python3
"""Security & secret-hygiene scanner for Deep Explains Automation Studio.

Fails with non-zero exit code if any tracked or workspace file looks like a
leaked Google OAuth client secret, refresh token, API key, or `.env` file.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_FILENAME_PATTERNS = [
    re.compile(r"client_secret.*\.json$", re.IGNORECASE),
    re.compile(r"(^|/)credentials\.json$", re.IGNORECASE),
    re.compile(r"(^|/)token(\.[^/]+)?\.json$", re.IGNORECASE),
    re.compile(r"(^|/)\.env(\.[^/]+)?$", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
]

ALLOWED_FILENAMES = {
    ".env.example",
}

SECRET_CONTENT_PATTERNS = [
    ("Google OAuth Client Secret", re.compile(r"GOCSPX-[A-Za-z0-9_\-]{12,}")),
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("OpenAI / Sk Key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("GitHub Personal Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key Block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

SELF_SCRIPT = Path(__file__).resolve()


def get_tracked_and_unignored_files(root: Path) -> list[Path]:
    """Return tracked files plus untracked non-ignored files inside git repo."""
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return [root / line.strip() for line in out.splitlines() if line.strip()]
    except Exception:
        files: list[Path] = []
        for p in root.rglob("*"):
            if p.is_file() and ".git" not in p.parts:
                files.append(p)
        return files


def scan_workspace(root: Path = ROOT) -> list[str]:
    findings: list[str] = []
    for path in get_tracked_and_unignored_files(root):
        if not path.exists() or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if path.name in ALLOWED_FILENAMES:
            continue

        for pat in FORBIDDEN_FILENAME_PATTERNS:
            if pat.search(rel):
                findings.append(f"[FORBIDDEN FILE] {rel} matches secret filename policy")
                break

        if path.resolve() == SELF_SCRIPT:
            continue

        # Skip binary or huge files
        if path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        # Check OAuth JSON structures with non-empty client_secret
        if path.suffix.lower() == ".json":
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    for key in ("installed", "web"):
                        section = parsed.get(key)
                        if isinstance(section, dict) and section.get("client_secret"):
                            findings.append(
                                f"[OAUTH SECRET] {rel} contains a non-empty OAuth '{key}.client_secret'"
                            )
            except json.JSONDecodeError:
                pass

        for label, regex in SECRET_CONTENT_PATTERNS:
            if regex.search(text):
                findings.append(f"[SECRET PATTERN] {rel} matches {label}")

    return findings


def main() -> int:
    findings = scan_workspace(ROOT)
    if findings:
        print("SECURITY CHECK FAILED — potential secrets detected:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("SECURITY CHECK PASSED — 0 secret leaks in tracked/unignored files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
