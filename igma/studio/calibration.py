"""Calibration logic: derive active region / dead zone / sensitivity.

Pure functions over fingertip samples gathered while the user traces the
comfortable reach area. No camera needed to test.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CalibrationResult:
    active_left: float
    active_top: float
    active_right: float
    active_bottom: float
    dead_zone_px: float
    sensitivity: float


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("No calibration samples")
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[index]


def calibrate(
    samples: list[tuple[float, float]],
    *,
    jitter_samples: list[tuple[float, float]] | None = None,
    screen_width: int = 1920,
) -> CalibrationResult:
    """Build a calibration from reach samples (+ optional still-hand jitter)."""
    if len(samples) < 10:
        raise ValueError("Collect at least 10 reach samples before calibrating")
    xs = [s[0] for s in samples]
    ys = [s[1] for s in samples]
    left = min(max(_percentile(xs, 2), 0.0), 0.45)
    right = max(min(_percentile(xs, 98), 1.0), 0.55)
    top = min(max(_percentile(ys, 2), 0.0), 0.45)
    bottom = max(min(_percentile(ys, 98), 1.0), 0.55)
    if right - left < 0.2 or bottom - top < 0.2:
        raise ValueError("Reach area too small — trace a wider area and retry")

    dead_zone = 2.0
    if jitter_samples and len(jitter_samples) >= 5:
        jx = [s[0] for s in jitter_samples]
        jy = [s[1] for s in jitter_samples]
        spread = max(max(jx) - min(jx), max(jy) - min(jy))
        dead_zone = min(max(spread * screen_width * 0.6, 1.0), 12.0)

    span = max(right - left, bottom - top)
    sensitivity = min(max(0.7 / span, 0.6), 2.0)
    return CalibrationResult(left, top, right, bottom, round(dead_zone, 2), round(sensitivity, 3))
