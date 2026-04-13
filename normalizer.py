from __future__ import annotations

"""
Log normalizer – deterministic, regex-based.

Replaces variable values with typed placeholders while preserving
the surrounding template text exactly as-is.  No semantic merging.
"""
import re

# ── Compiled patterns (order matters: more specific first) ─────────────

_PATTERNS: list[tuple[re.Pattern, str]] = [
    # ISO-8601 timestamps  (2026-04-13T10:25:57+05:30, 2026-04-13 10:25:57)
    (re.compile(
        r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}"
        r"(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
    ), "<TIMESTAMP>"),

    # Unix-epoch millis (13+ digits)
    (re.compile(r"\b\d{13,}\b"), "<TIMESTAMP>"),

    # applicationId=APP401  or  appId=…
    # Use [^\s,;)}\]] to stop before delimiters like commas
    (re.compile(r"(?i)(?:application_?id|app_?id)\s*[=:]\s*[^\s,;)}\]]+"), "applicationId=<APP_ID>"),

    # transactionId=TX401  or  txnId=…  or  traceId=…
    (re.compile(r"(?i)(?:transaction_?id|txn_?id|trace_?id|request_?id|correlation_?id)\s*[=:]\s*[^\s,;)}\]]+"),
     "transactionId=<TX_ID>"),

    # userId=U401  or  user_id=…  or  uid=…
    (re.compile(r"(?i)(?:user_?id|uid|account_?id)\s*[=:]\s*[^\s,;)}\]]+"), "userId=<USER_ID>"),

    # sessionId=…
    (re.compile(r"(?i)session_?id\s*[=:]\s*[^\s,;)}\]]+"), "sessionId=<SESSION_ID>"),

    # Generic hex UUIDs / request ids  (8-4-4-4-12)
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
     "<UUID>"),

    # Long hex strings (≥16 chars, e.g. hashes, tokens)
    (re.compile(r"\b[0-9a-fA-F]{16,}\b"), "<HEX>"),

    # IP addresses (v4)
    (re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(:\d+)?\b"), "<IP>"),

    # Standalone numbers that look like IDs / counts (≥3 digits)
    # Careful: only when preceded by '=' or ':' context already handled above,
    # so this catches leftover numeric noise.
    (re.compile(r"(?<=[ =:,\(\[])\d{3,}(?=[ ,\)\]\.;]|$)"), "<NUM>"),
]


def normalize(raw: str) -> str:
    """Return a normalized template string from a raw log line."""
    result = raw
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result.strip()


# ── Quick self-test ────────────────────────────────────────────────────
if __name__ == "__main__":
    samples = [
        "Service AuthToken errored for userId=U401, applicationId=APP401, transactionId=TX401 because of invalid signature.",
        "Connection timeout to 10.0.3.42:5432 after 30000ms for request abc12345-dead-beef-cafe-000000000001",
        "Payment failed for userId=U999 transactionId=TX12345 amount=500",
        "NullPointerException at com.app.Service.process(Service.java:142) timestamp=2026-04-13T10:25:57+05:30",
    ]
    for s in samples:
        print(f"  RAW:  {s}")
        print(f"  NORM: {normalize(s)}")
        print()
