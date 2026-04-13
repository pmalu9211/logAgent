"""
Terminal feedback handler.

Presents anomaly results to the operator and collects feedback that
is used to update anomaly_detection.md via LLM-generated suggestions.
"""
from __future__ import annotations

import json
from typing import Any

import rules
import reasoner


# ── Pretty-printing helpers ────────────────────────────────────────────

_BOLD = "\033[1m"
_RED = "\033[91m"
_YELLOW = "\033[93m"
_GREEN = "\033[92m"
_CYAN = "\033[96m"
_DIM = "\033[2m"
_RESET = "\033[0m"


def _confidence_color(conf: float) -> str:
    if conf >= 0.7:
        return _RED
    if conf >= 0.4:
        return _YELLOW
    return _DIM


def print_results(result: dict[str, Any]) -> None:
    """Print the analysis result in a human-readable format."""
    anomalies = result.get("anomalies", [])
    summary = result.get("summary", "")

    print(f"\n{_BOLD}{'='*72}{_RESET}")
    print(f"{_BOLD}  🔍  ANOMALY DETECTION RESULTS{_RESET}")
    print(f"{_BOLD}{'='*72}{_RESET}\n")

    if summary:
        print(f"{_CYAN}Summary:{_RESET} {summary}\n")

    if not anomalies:
        print(f"{_GREEN}  ✅  No anomalies detected in this window.{_RESET}\n")
        return

    # Sort by confidence descending
    anomalies_sorted = sorted(anomalies, key=lambda a: a.get("confidence", 0), reverse=True)

    for i, a in enumerate(anomalies_sorted, 1):
        conf = a.get("confidence", 0)
        color = _confidence_color(conf)
        ack = "⚠️  NEEDS ACK" if a.get("needs_ack") else "ℹ️  informational"
        low = f"  {_DIM}[LOW CONFIDENCE]{_RESET}" if a.get("is_low_confidence") else ""

        print(f"{_BOLD}  [{i}] {color}{a.get('normalized_template', '?')}{_RESET}{low}")
        print(f"      Count: {a.get('current_count', '?')}  (baseline: {a.get('baseline_count', '?')})")
        print(f"      Spike ratio: {a.get('spike_ratio', '?')}x")
        print(f"      Confidence: {color}{conf}{_RESET}")
        print(f"      Status: {ack}")
        print(f"      Reason: {a.get('anomaly_reason', '—')}")
        print()


# ── Interactive feedback loop ──────────────────────────────────────────

_FEEDBACK_HELP = f"""{_BOLD}Feedback options:{_RESET}
  {_CYAN}1{_RESET}-{_CYAN}N{_RESET}           — select an anomaly by number to give feedback
  {_CYAN}p <template>{_RESET} — give feedback on a pattern not in the list
  {_CYAN}s{_RESET}             — skip / finish feedback
  {_CYAN}q{_RESET}             — quit

{_BOLD}When prompted for feedback, examples of valid input:{_RESET}
  • "this was not an important error"
  • "this should have been flagged"
  • "add this as a known critical pattern"
  • "suppress this — it fires every deploy and self-resolves"
  • "this is benign, only happens during batch jobs at night"
"""


def feedback_loop(result: dict[str, Any]) -> None:
    """
    Interactive terminal loop: let the operator give feedback on each
    anomaly and update anomaly_detection.md accordingly.
    """
    anomalies = result.get("anomalies", [])
    anomalies_sorted = sorted(anomalies, key=lambda a: a.get("confidence", 0), reverse=True)

    print(f"\n{_BOLD}{'─'*72}{_RESET}")
    print(f"{_BOLD}  💬  FEEDBACK LOOP{_RESET}")
    print(f"{_BOLD}{'─'*72}{_RESET}")
    print(_FEEDBACK_HELP)

    while True:
        choice = input(f"{_CYAN}feedback>{_RESET} ").strip()
        if not choice or choice.lower() in ("s", "skip"):
            print(f"\n{_GREEN}  ✅  Feedback session complete.{_RESET}\n")
            break
        if choice.lower() in ("q", "quit", "exit"):
            print(f"\n{_DIM}  Exiting.{_RESET}\n")
            break

        # Selecting a pattern not in the list
        if choice.lower().startswith("p "):
            pattern = choice[2:].strip()
            if not pattern:
                print(f"  {_YELLOW}Please provide a pattern after 'p'.{_RESET}")
                continue
            _collect_and_apply(pattern)
            continue

        # Selecting by number
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(anomalies_sorted):
                pattern = anomalies_sorted[idx].get("normalized_template", "")
                _collect_and_apply(pattern)
            else:
                print(f"  {_YELLOW}Invalid number.  Choose 1-{len(anomalies_sorted)}.{_RESET}")
        except ValueError:
            print(f"  {_YELLOW}Invalid input.  Type a number, 'p <pattern>', 's', or 'q'.{_RESET}")


def _collect_and_apply(pattern: str) -> None:
    """Prompt for feedback text, call the LLM, and apply updates."""
    print(f"\n  Pattern: {_BOLD}{pattern}{_RESET}")
    feedback_text = input(f"  {_CYAN}Your feedback:{_RESET} ").strip()
    if not feedback_text:
        print(f"  {_DIM}(skipped){_RESET}\n")
        return

    print(f"\n  {_DIM}Asking Gemini for rule updates…{_RESET}")
    try:
        updates = reasoner.generate_feedback_update(pattern, feedback_text)
    except Exception as exc:
        print(f"  {_RED}Error from Gemini: {exc}{_RESET}\n")
        return

    if not updates:
        print(f"  {_YELLOW}Gemini returned no updates.{_RESET}\n")
        return

    # Show proposed updates
    print(f"\n  {_BOLD}Proposed updates to anomaly_detection.md:{_RESET}")
    for u in updates:
        print(f"    • [{u.get('action','append')}] {u.get('section','?')}: {u.get('content','')[:120]}")

    confirm = input(f"\n  {_CYAN}Apply these updates? [Y/n]:{_RESET} ").strip().lower()
    if confirm in ("", "y", "yes"):
        rules.apply_gemini_updates(updates)
        print(f"  {_GREEN}✅  anomaly_detection.md updated.{_RESET}\n")
    else:
        print(f"  {_DIM}(skipped){_RESET}\n")
