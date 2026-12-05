"""
Robust peak tracking for battery charge/discharge power (pure; no Home Assistant imports).

A plain running max is poisoned forever by one sensor spike (e.g. a W/kW glitch), which then
makes charge_state "max" unreachable and inflates the discharge ceiling. Instead:
- while the peak is not yet established, follow the max freely;
- once established, a sample above peak × ratio is an outlier unless it persists for a few
  consecutive ticks (a real higher plateau);
- an optional slow decay lets a stale/high peak drift back toward observed reality.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..const import (
    BATTERY_PEAK_DECAY_FACTOR,
    BATTERY_PEAK_ESTABLISHED_TICKS,
    BATTERY_PEAK_OUTLIER_CONFIRM_TICKS,
    BATTERY_PEAK_OUTLIER_RATIO,
)


@dataclass
class PeakUpdate:
    peak_kw: float
    outlier_streak: int
    changed: bool
    rejected: bool = False


def update_peak(
    peak_kw: float,
    sample_kw: float,
    *,
    sample_ticks: int,
    outlier_streak: int = 0,
    established_ticks: int = BATTERY_PEAK_ESTABLISHED_TICKS,
    outlier_ratio: float = BATTERY_PEAK_OUTLIER_RATIO,
    confirm_ticks: int = BATTERY_PEAK_OUTLIER_CONFIRM_TICKS,
) -> PeakUpdate:
    """Return the new peak after one non-negative magnitude sample (kW)."""
    s = max(0.0, float(sample_kw))
    p = max(0.0, float(peak_kw))
    if s <= p:
        return PeakUpdate(p, 0, False)
    established = sample_ticks > established_ticks and p > 0.0
    if established and s > p * outlier_ratio:
        streak = outlier_streak + 1
        if streak < confirm_ticks:
            return PeakUpdate(p, streak, False, rejected=True)
        return PeakUpdate(s, 0, True)
    return PeakUpdate(s, 0, True)


def decay_peak(
    peak_kw: float,
    floor_kw: float,
    factor: float = BATTERY_PEAK_DECAY_FACTOR,
) -> float:
    """Multiply peak by factor, never below floor_kw."""
    return max(float(floor_kw), float(peak_kw) * float(factor))
