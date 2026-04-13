#!/usr/bin/env python3
"""
main.py — Entry point for the log anomaly detection PoC.

Usage:
    python main.py                     # run with sample_input.json
    python main.py path/to/input.json  # run with custom input
    python main.py --no-feedback       # skip interactive feedback loop
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import config
import normalizer
import baseline
import reasoner
import rules
import feedback


# ── Helpers ────────────────────────────────────────────────────────────

def load_input(path: Path) -> dict:
    """Load and validate the input JSON."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    # Flatten: accept both { window: {…}, errors: [] } and flat
    if "window" in data:
        window = data["window"]
        window["errors"] = data["errors"]
    else:
        window = data

    required = ["day_of_week", "time_slot", "current_rps", "baseline_rps", "errors"]
    for key in required:
        if key not in window:
            raise ValueError(f"Input JSON missing required key: '{key}'")

    return window


def run(input_path: Path, interactive: bool = True) -> dict:
    """
    Full analysis pipeline:
      1. Load input
      2. Ensure anomaly_detection.md exists
      3. Build baseline comparisons
      4. Send to Gemini for analysis
      5. Print results
      6. (Optional) interactive feedback loop
    """
    # 1 — Load
    print(f"\n📂  Loading input from {input_path} …")
    window = load_input(input_path)
    print(f"    Day: {window['day_of_week']}  Slot: {window['time_slot']}  "
          f"RPS: {window['current_rps']} (baseline {window['baseline_rps']})")
    print(f"    {len(window['errors'])} error templates in this window.\n")

    # 2 — Ensure rules file
    rules.load()
    print(f"📋  Rules loaded from {config.ANOMALY_RULES_PATH}")

    # 3 — Baseline comparison
    comparisons = baseline.compare(window)
    print(f"📊  Baseline comparisons computed for {len(comparisons)} templates.\n")

    # Peek at the comparisons
    for c in comparisons:
        flag = "🆕" if c.is_new else ("🔺" if c.spike_ratio >= 2.0 else "  ")
        print(f"  {flag}  spike={c.spike_ratio:>6.1f}x  rps_adj={c.rps_adjusted_ratio:>6.1f}x  "
              f"cnt={c.current_count:>4}/{c.baseline_count:<4}  "
              f"{c.normalized_template[:80]}")
    print()

    # 4 — LLM analysis
    window_meta = {
        "timestamp": window.get("timestamp", ""),
        "day_of_week": window["day_of_week"],
        "time_slot": window["time_slot"],
        "current_rps": window["current_rps"],
        "baseline_rps": window["baseline_rps"],
        "notes": window.get("notes", ""),
    }

    print("🤖  Sending to Gemini for analysis …")
    result = reasoner.analyse(comparisons, window_meta)

    # 5 — Display
    feedback.print_results(result)

    # Also dump JSON result
    print(f"\n{json.dumps(result, indent=2)}\n")

    # 6 — Auto-apply any rule_updates Gemini suggested
    auto_updates = result.get("rule_updates", [])
    if auto_updates:
        print(f"📝  Gemini suggested {len(auto_updates)} rule update(s) — applying …")
        rules.apply_gemini_updates(auto_updates)
        print("    ✅  anomaly_detection.md updated with Gemini suggestions.\n")

    # 7 — Interactive feedback
    if interactive:
        feedback.feedback_loop(result)

    return result


# ── CLI ────────────────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]
    interactive = True
    input_path = config.SAMPLE_INPUT_PATH

    for arg in args:
        if arg in ("--no-feedback", "--no-interactive", "-n"):
            interactive = False
        elif not arg.startswith("-"):
            input_path = Path(arg)

    if not input_path.exists():
        print(f"❌  Input file not found: {input_path}")
        sys.exit(1)

    try:
        run(input_path, interactive=interactive)
    except RuntimeError as exc:
        print(f"\n❌  {exc}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n👋  Interrupted.")
        sys.exit(0)


if __name__ == "__main__":
    main()
