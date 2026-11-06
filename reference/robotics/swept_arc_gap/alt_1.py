import math
from typing import Sequence
import numpy as np


def swept_arc_gap(
    points: Sequence[tuple[float, float]] | np.ndarray,
    half_length: float,
    half_width: float,
    lateral_margin: float,
    radius: float,
    reverse: bool,
) -> float:
    """Alternative 1: Canonical reflection to (R > 0, reverse = False) + explicit 1D angular interval intersection."""
    if not isinstance(reverse, bool):
        raise ValueError("reverse must be a bool")
    for val in (half_length, half_width, lateral_margin, radius):
        if isinstance(val, bool) or not isinstance(val, (int, float, np.number)):
            raise ValueError("numeric parameters must be real numbers")
    if not (
        math.isfinite(half_length)
        and half_length > 0
        and math.isfinite(half_width)
        and half_width > 0
        and math.isfinite(lateral_margin)
        and lateral_margin >= 0
    ):
        raise ValueError("invalid footprint dimensions")
    if math.isnan(radius) or radius == 0.0:
        raise ValueError("invalid radius")

    pts = np.asarray(points, dtype=np.float64)
    if pts.size == 0:
        return math.inf
    pts = pts.reshape(-1, 2)
    if not np.all(np.isfinite(pts)):
        return 0.0

    L = float(half_length)
    w = float(half_width) + float(lateral_margin)
    R = float(radius)

    # Canonical symmetry transformation:
    # If reverse is True, reflect x -> -x.
    # If R < 0, reflect y -> -y and R -> -R.
    x = -pts[:, 0] if reverse else pts[:, 0].copy()
    y = -pts[:, 1] if R < 0.0 else pts[:, 1].copy()
    R_pos = abs(R)

    if np.any((np.abs(x) <= L) & (np.abs(y) <= w)):
        return 0.0

    if R_pos > 1e6:
        hit = (np.abs(y) <= w) & (x > L)
        if not np.any(hit):
            return math.inf
        return float(np.min(x[hit] - L))

    # Now R_pos in (0, 1e6] and motion is forward counterclockwise (phi = gamma in [0, 2*pi]).
    # For each point, theta(gamma) = alpha - gamma.
    # Express intervals directly in gamma = (alpha - theta) mod 2*pi.
    two_pi = 2.0 * math.pi

    def _cos_intervals(r: float) -> list[tuple[float, float]]:
        # Returns intervals of theta in [-pi, pi] where r * cos(theta) in [-L, L]
        if r <= L:
            return [(-math.pi, math.pi)]
        ac = math.acos(L / r)
        return [(-math.pi + ac, -ac), (ac, math.pi - ac)]

    def _sin_intervals(r: float) -> list[tuple[float, float]]:
        # Returns intervals of theta in [-pi, pi] where r * sin(theta) in [-w - R_pos, w - R_pos]
        lo = max(-1.0, (-w - R_pos) / r)
        hi = min(1.0, (w - R_pos) / r)
        if lo > hi:
            return []
        a_lo = math.asin(lo)
        a_hi = math.asin(hi)
        # On [-pi, pi], sin(theta) in [lo, hi] holds on [a_lo, a_hi] and on pi - [a_lo, a_hi] wrapped to [-pi, pi]
        res = [(a_lo, a_hi)]
        b1 = math.pi - a_hi
        b2 = math.pi - a_lo
        if b1 <= math.pi and b2 <= math.pi:
            res.append((b1, b2))
        elif b1 > math.pi:
            res.append((b1 - two_pi, b2 - two_pi))
        else:
            res.append((b1, math.pi))
            res.append((-math.pi, b2 - two_pi))
        return res

    best_gamma = math.inf
    for i in range(len(x)):
        xi = float(x[i])
        yi = float(y[i])
        dy = yi - R_pos
        r = math.hypot(xi, dy)
        if r == 0.0:
            if R_pos <= w:
                return 0.0
            continue
        if (-w - R_pos) > r or (w - R_pos) < -r:
            continue
        alpha = math.atan2(dy, xi)
        c_ints = _cos_intervals(r)
        s_ints = _sin_intervals(r)
        for c0, c1 in c_ints:
            for s0, s1 in s_ints:
                lo = max(c0, s0)
                hi = min(c1, s1)
                if lo <= hi + 1e-14:
                    if lo > hi:
                        lo = hi = 0.5 * (lo + hi)
                    # As gamma increases from 0, theta = alpha - gamma decreases.
                    # If alpha is not inside [lo, hi] (checked at s=0), the first entry into [lo, hi]
                    # occurs at the upper endpoint hi (unless lo == -pi and hi == pi).
                    gamma = (alpha - hi) % two_pi
                    if gamma < best_gamma:
                        best_gamma = gamma
                    gamma_lo = (alpha - lo) % two_pi
                    if gamma_lo < best_gamma:
                        best_gamma = gamma_lo

    if best_gamma == math.inf:
        return math.inf
    return float(best_gamma * R_pos)
