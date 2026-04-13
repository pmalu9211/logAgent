"""
Markdown rule-file handler for anomaly_detection.md.

Reads, parses, and writes back the rule file that serves as the
system's editable memory.  The file is designed around well-known
sections so Gemini can reference them in prompts and so code can
append entries programmatically.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from config import ANOMALY_RULES_PATH


# ── Section names (keep in sync with the template in seed()) ───────────
SECTIONS = [
    "Suppression Rules",
    "Escalation Rules",
    "Thresholds",
    "Known Benign Patterns",
    "Known Critical Patterns",
    "Feedback Examples",
    "LLM Instructions",
]


def _read() -> str:
    """Return the full markdown text, or empty string if missing."""
    if ANOMALY_RULES_PATH.exists():
        return ANOMALY_RULES_PATH.read_text(encoding="utf-8")
    return ""


def _write(content: str) -> None:
    """Overwrite the rule file."""
    ANOMALY_RULES_PATH.write_text(content, encoding="utf-8")


def load() -> str:
    """Load the rule file content.  Creates a seed file if one does not exist."""
    text = _read()
    if not text.strip():
        seed()
        text = _read()
    return text


def seed() -> None:
    """Write an initial anomaly_detection.md with all sections."""
    template = """# Anomaly Detection Rules

> This file is the system's editable memory.  It is read by the LLM on
> every analysis run and updated when the user provides feedback.

---

## Suppression Rules
<!-- Patterns listed here will NOT be flagged even if they spike. -->
<!-- Format:  - `<normalized template text>` — reason -->

_No suppression rules yet._

---

## Escalation Rules
<!-- Patterns listed here will ALWAYS be flagged regardless of counts. -->
<!-- Format:  - `<normalized template text>` — reason -->

_No escalation rules yet._

---

## Thresholds

| Parameter | Value | Notes |
|-----------|-------|-------|
| spike_multiplier | 2.0 | Flag if count ≥ baseline × this |
| new_error_min_count | 3 | Flag new errors only above this count |
| rps_tolerance | 0.3 | Allow 30% RPS-proportional growth before flagging |
| confidence_low_threshold | 0.4 | Below this → mark as low confidence |

---

## Known Benign Patterns
<!-- Errors that have been confirmed as non-important by operators. -->
<!-- Format:  - `<normalized template text>` — context -->

_No known benign patterns yet._

---

## Known Critical Patterns
<!-- Errors that MUST always be escalated. -->
<!-- Format:  - `<normalized template text>` — context -->

_No known critical patterns yet._

---

## Feedback Examples
<!-- Past user feedback stored for LLM context. -->
<!-- Format:  - **<action>**: `<pattern>` — "<user comment>" (date) -->

_No feedback recorded yet._

---

## LLM Instructions
<!-- Free-form instructions that the LLM should follow during analysis. -->

- Be conservative: only flag errors likely to need human acknowledgement.
- If confidence is below the threshold, still show the item but mark it
  as low confidence.
- Use exact string matching on normalized templates; do NOT merge
  semantically similar phrases.
- When in doubt, prefer false-negative over false-positive.
"""
    _write(template.strip() + "\n")


# ── Section helpers ────────────────────────────────────────────────────

def _section_pattern(name: str) -> re.Pattern:
    """Regex that captures everything under a ## heading until the next ---."""
    return re.compile(
        rf"(## {re.escape(name)}\n)(.*?)(\n---)",
        re.DOTALL,
    )


def get_section(name: str) -> str:
    """Return the body text of a named section."""
    text = load()
    m = _section_pattern(name).search(text)
    return m.group(2).strip() if m else ""


def append_to_section(name: str, entry: str) -> None:
    """Append *entry* to the bottom of a section, removing placeholders."""
    text = load()
    pat = _section_pattern(name)
    m = pat.search(text)
    if not m:
        # Section missing – append at end
        text += f"\n\n## {name}\n{entry}\n\n---\n"
        _write(text)
        return

    body = m.group(2)
    # Remove the "_No … yet._" placeholder if present
    body = re.sub(r"_No .+? yet\._", "", body).strip()
    new_body = f"{body}\n{entry}" if body else entry
    text = pat.sub(rf"\g<1>\n{new_body}\n\n\g<3>", text, count=1)
    _write(text)


def replace_section(name: str, new_body: str) -> None:
    """Replace the entire body of a section."""
    text = load()
    pat = _section_pattern(name)
    text = pat.sub(rf"\g<1>\n{new_body}\n\n\g<3>", text, count=1)
    _write(text)


def apply_gemini_updates(updates: list[dict[str, str]]) -> None:
    """
    Apply a list of updates suggested by Gemini.

    Each dict should have:
        section  – section name (must be in SECTIONS)
        action   – "append" | "replace"
        content  – markdown text
    """
    for u in updates:
        sec = u.get("section", "")
        act = u.get("action", "append")
        content = u.get("content", "").strip()
        if not sec or not content:
            continue
        if act == "replace":
            replace_section(sec, content)
        else:
            append_to_section(sec, content)
