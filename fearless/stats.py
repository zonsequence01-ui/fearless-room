"""Small statistics helpers. Every rate we show carries its sample size."""
from __future__ import annotations

import math


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def rate(successes: int, n: int) -> dict:
    lo, hi = wilson_interval(successes, n)
    return {
        "count": successes,
        "n": n,
        "rate": (successes / n) if n else None,
        "ci_low": lo,
        "ci_high": hi,
        "low_sample": n < 5,
    }
