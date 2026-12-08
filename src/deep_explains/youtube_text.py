"""Make text safe for the YouTube Data API.

The API rejects a description containing an angle bracket with a bare 400
"invalid video description", which is impossible to attribute from the error alone. A single `>` typed
inside a sentence - "कम रकम से शुरू करना > 5 साल बाद शुरू करना" - was enough to fail a whole publish, three
retries, and a day of content.

Brackets are legal to render as text but the API treats anything bracket-shaped as markup, so they are
replaced with their unambiguous prose equivalents rather than silently dropped.
"""
from __future__ import annotations

import re

# What each bracket becomes. `>` and `<` as "greater/less than" prose read naturally in both languages and
# are the two characters the API objects to.
REPLACEMENTS = {
    ">": " की तुलना में ",
    "<": " से कम ",
}

MAX_DESCRIPTION = 5000
MAX_TITLE = 100
MAX_TAG = 60
MAX_TAGS_TOTAL = 500


def clean_description(text: str) -> str:
    """Return a description the API will accept, preserving meaning and length budget."""
    out = text or ""
    for bad, good in REPLACEMENTS.items():
        out = out.replace(bad, good)
    # Collapse the whitespace the replacements can introduce mid-sentence.
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    if len(out) > MAX_DESCRIPTION:
        out = out[: MAX_DESCRIPTION - 1].rstrip() + "…"
    return out


def clean_title(text: str) -> str:
    out = (text or "")
    for bad, good in REPLACEMENTS.items():
        out = out.replace(bad, good)
    out = re.sub(r"\s{2,}", " ", out).strip()
    if len(out) > MAX_TITLE:
        out = out[: MAX_TITLE - 1].rstrip() + "…"
    return out


def clean_tags(tags: list[str]) -> list[str]:
    """Tags: max 60 chars each, 500 chars total, and no brackets for the same reason."""
    seen: list[str] = []
    total = 0
    for tag in tags or []:
        t = (tag or "").strip()
        for bad, good in REPLACEMENTS.items():
            t = t.replace(bad, good)
        t = re.sub(r"\s{2,}", " ", t).strip()
        if not t or len(t) > MAX_TAG or t in seen:
            continue
        total += len(t) + 1  # YouTube counts the separator
        if total > MAX_TAGS_TOTAL:
            break
        seen.append(t)
    return seen


def problems(text: str) -> list[str]:
    """Everything about this string that the API would reject, for a clear error instead of a 400."""
    issues: list[str] = []
    if "<" in (text or ""):
        issues.append("contains '<'")
    if ">" in (text or ""):
        issues.append("contains '>'")
    if len(text or "") > MAX_DESCRIPTION:
        issues.append(f"longer than {MAX_DESCRIPTION} characters")
    return issues
