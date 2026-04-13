"""
LLM reasoning module — uses Gemini to analyse template comparisons,
rank suspicious errors, and suggest rule-file updates.
"""
from __future__ import annotations

import json
import textwrap
from typing import Any

from google import genai

import config
import rules
from baseline import TemplateComparison


# ── Gemini client (lazy singleton) ─────────────────────────────────────

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise RuntimeError(
                "GEMINI_API_KEY is not set.  Copy .env.example → .env and add your key."
            )
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


# ── Prompt construction ────────────────────────────────────────────────

_SYSTEM_PROMPT = textwrap.dedent("""\
You are a senior SRE anomaly-detection assistant.  You receive:

1. A set of error templates observed in the CURRENT 5-minute monitoring
   window, together with their counts and traffic context.
2. HISTORICAL BASELINE data for the same day-of-week and time slot from
   last week.
3. The full contents of an **anomaly_detection.md** rule file that
   contains suppression rules, escalation rules, known patterns,
   thresholds, and past feedback from operators.

Your job:
- Decide which error templates are TRULY SUSPICIOUS and need human
  acknowledgement.
- Be conservative: false-negatives are better than false-positives.
- Use EXACT string matching on normalized templates.  Do NOT merge or
  rename templates.
- Respect the rules in anomaly_detection.md.

Return a JSON object (no markdown fences) with exactly these keys:

{
  "anomalies": [
    {
      "normalized_template": "<exact template string>",
      "current_count": <int>,
      "baseline_count": <int>,
      "spike_ratio": <float>,
      "anomaly_reason": "<concise explanation>",
      "confidence": <float 0-1>,
      "needs_ack": <bool>,
      "is_low_confidence": <bool>
    }
  ],
  "summary": "<2-3 sentence human-readable summary>",
  "rule_updates": [
    {
      "section": "<section name in anomaly_detection.md>",
      "action": "append",
      "content": "<markdown entry to add>"
    }
  ]
}

Rules for the response:
- Only include templates that genuinely look suspicious.
- Set needs_ack=true only when you are fairly confident the error needs
  attention.
- Set is_low_confidence=true when confidence < the threshold in the
  rule file (default 0.4).
- rule_updates should be empty unless you have a strong suggestion
  (e.g. a clearly benign pattern that should be suppressed).
- Do NOT wrap the JSON in markdown code fences.
""")


def _build_user_prompt(
    comparisons: list[TemplateComparison],
    window_meta: dict[str, Any],
    rules_text: str,
) -> str:
    """Assemble the full user prompt for Gemini."""
    comp_dicts = [c.to_dict() for c in comparisons]

    return textwrap.dedent(f"""\
## Current Window Metadata
```json
{json.dumps(window_meta, indent=2)}
```

## Template Comparisons (current vs baseline)
```json
{json.dumps(comp_dicts, indent=2)}
```

## anomaly_detection.md (current rules)
```markdown
{rules_text}
```

Analyse the above data and return the JSON result described in your
system instructions.
""")


# ── Public API ─────────────────────────────────────────────────────────

def analyse(
    comparisons: list[TemplateComparison],
    window_meta: dict[str, Any],
) -> dict[str, Any]:
    """
    Send comparisons + context to Gemini and return the structured result.

    Returns a dict with keys: anomalies, summary, rule_updates.
    """
    rules_text = rules.load()
    user_prompt = _build_user_prompt(comparisons, window_meta, rules_text)

    client = _get_client()
    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=user_prompt,
        config=genai.types.GenerateContentConfig(
            system_instruction=_SYSTEM_PROMPT,
            temperature=0.2,       # low temp → more deterministic
            top_p=0.9,
        ),
    )

    raw = response.text.strip()
    # Strip markdown fences if Gemini wraps them despite instructions
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
    if raw.endswith("```"):
        raw = raw.rsplit("```", 1)[0]
    raw = raw.strip()

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: wrap the raw text so the caller can still display it
        result = {
            "anomalies": [],
            "summary": raw,
            "rule_updates": [],
            "_raw": raw,
        }

    return result


def generate_feedback_update(
    pattern: str,
    feedback: str,
) -> list[dict[str, str]]:
    """
    Ask Gemini how to update anomaly_detection.md based on user feedback
    about a specific pattern.

    Returns a list of update dicts (section, action, content).
    """
    rules_text = rules.load()

    prompt = textwrap.dedent(f"""\
The operator gave the following feedback about an error pattern:

Pattern: `{pattern}`
Feedback: "{feedback}"

Current anomaly_detection.md:
```markdown
{rules_text}
```

Based on this feedback, return a JSON array (no markdown fences) of
updates to apply to anomaly_detection.md.  Each element:
{{
  "section": "<section name>",
  "action": "append",
  "content": "<markdown entry to add>"
}}

Also add an entry to the "Feedback Examples" section recording this
feedback.  Use today's date.

Be practical and specific.  Do not add vague rules.
Return ONLY the JSON array, nothing else.
""")

    client = _get_client()
    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=prompt,
        config=genai.types.GenerateContentConfig(
            system_instruction="You are an SRE assistant that maintains anomaly detection rules.",
            temperature=0.1,
        ),
    )

    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
    if raw.endswith("```"):
        raw = raw.rsplit("```", 1)[0]
    raw = raw.strip()

    try:
        updates = json.loads(raw)
        if isinstance(updates, dict):
            updates = [updates]
        return updates
    except json.JSONDecodeError:
        return []
