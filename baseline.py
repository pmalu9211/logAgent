"""
Baseline comparison module.

Compares a current 5-minute window against a historical baseline
(same day-of-week + time slot from the past week) and produces
per-template comparison records consumed by the LLM reasoner.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass
class TemplateComparison:
    """One error template's current-vs-baseline comparison."""
    normalized_template: str
    current_count: int
    baseline_count: int          # 0 → means "new" (never seen in baseline)
    current_rps: float
    baseline_rps: float
    spike_ratio: float           # current / baseline (inf if baseline==0)
    rps_adjusted_ratio: float    # spike normalised for traffic change
    is_new: bool
    day_of_week: str
    time_slot: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "normalized_template": self.normalized_template,
            "current_count": self.current_count,
            "baseline_count": self.baseline_count,
            "current_rps": self.current_rps,
            "baseline_rps": self.baseline_rps,
            "spike_ratio": round(self.spike_ratio, 2),
            "rps_adjusted_ratio": round(self.rps_adjusted_ratio, 2),
            "is_new": self.is_new,
            "day_of_week": self.day_of_week,
            "time_slot": self.time_slot,
        }


def _safe_ratio(a: float, b: float) -> float:
    """a / b, returning inf when b is 0."""
    if b == 0:
        return float("inf") if a > 0 else 0.0
    return a / b


def compare(window: dict[str, Any]) -> list[TemplateComparison]:
    """
    Build per-template comparisons from an input window dict.

    Expected keys in *window*:
        day_of_week   – e.g. "Monday"
        time_slot     – e.g. "10:25"
        current_rps   – float
        baseline_rps  – float
        errors        – list of dicts with:
            normalized_template – str
            current_count       – int
            baseline_count      – int
    """
    day = window["day_of_week"]
    slot = window["time_slot"]
    current_rps = float(window["current_rps"])
    baseline_rps = float(window["baseline_rps"])
    rps_ratio = _safe_ratio(current_rps, baseline_rps)

    results: list[TemplateComparison] = []
    for err in window["errors"]:
        cur = int(err["current_count"])
        base = int(err["baseline_count"])
        spike = _safe_ratio(cur, base)

        # RPS-adjusted: if traffic doubled and errors doubled, that's normal
        rps_adj = _safe_ratio(spike, rps_ratio) if rps_ratio > 0 else spike

        results.append(TemplateComparison(
            normalized_template=err["normalized_template"],
            current_count=cur,
            baseline_count=base,
            current_rps=current_rps,
            baseline_rps=baseline_rps,
            spike_ratio=spike,
            rps_adjusted_ratio=rps_adj,
            is_new=(base == 0),
            day_of_week=day,
            time_slot=slot,
        ))

    return results
