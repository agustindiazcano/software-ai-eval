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
    """Alternative 2: Vectorized world-frame circle-vs-segment intersection across the 4 robot edges."""
    if not isinstance(reverse, bool):
        raise ValueError("reverse must be a bool")
    for val in (half_length, half_width, lateral_margin, radius):
        if isinstance(val, bool) or not isinstance(val, (int, float, np.number)):
            raise ValueError("numeric parameters must be real numbers")
    if (
        not math.isfinite(half_length)
        or half_length <= 0.0
        or not math.isfinite(half_width)
        or half_width <= 0.0
        or not math.isfinite(lateral_margin)
        or lateral_margin < 0.0
        or math.isnan(radius)
        or radius == 0.0
    ):
        raise ValueError("invalid parameters")

    pts = np.asarray(points, dtype=np.float64)
    if pts.size == 0:
        return math.inf
    pts = pts.reshape(-1, 2)
    if not np.all(np.isfinite(pts)):
        return 0.0

    L = float(half_length)
    W0 = float(half_width)
    w = W0 + float(lateral_margin)
    R = float(radius)
    sigma = -1.0 if reverse else 1.0

    px = pts[:, 0]
    py = pts[:, 1]

    if np.any((np.abs(px) <= L) & (np.abs(py) <= W0)):
        return 0.0

    in_buf = (np.abs(px) <= L) & (np.abs(py) > W0) & (np.abs(py) <= w)
    min_allowed_gamma = np.full(len(px), -1.0, dtype=np.float64)
    if np.any(in_buf):
        if abs(R) > 1e6:
            return 0.0
        sgn_phi = sigma if R > 0.0 else -sigma
        for idx in np.nonzero(in_buf)[0]:
            xi = float(px[idx])
            yi = float(py[idx])
            if -(sigma * xi * yi) / R <= 0.0:
                return 0.0
            y_target = math.copysign(w, yi)
            dy0 = yi - R
            dy_t = y_target - R
            rho2 = xi * xi + dy0 * dy0
            rem = rho2 - dy_t * dy_t
            if rem <= 1e-15 or rem > L * L + 1e-12:
                return 0.0
            if dy0 * dy_t < 0.0 and rho2 > L * L + 1e-12:
                return 0.0
            if abs(yi) >= w - 1e-15:
                min_allowed_gamma[idx] = 1e-7
            else:
                x_exit = math.copysign(math.sqrt(max(0.0, rem)), xi)
                a0 = math.atan2(dy0, xi)
                a_ex = math.atan2(dy_t, x_exit)
                g_ex = (sgn_phi * (a0 - a_ex)) % (2.0 * math.pi)
                min_allowed_gamma[idx] = g_ex + 1e-7

    if abs(R) > 1e6:
        dx = sigma * px
        valid = (np.abs(py) <= w) & (dx > L)
        return float(np.min(dx[valid] - L)) if np.any(valid) else math.inf

    dy = py - R
    D2 = px * px + dy * dy
    sgn_phi = sigma if R > 0.0 else -sigma
    two_pi = 2.0 * math.pi

    best_gamma = np.full(len(px), math.inf, dtype=np.float64)

    rem_x = D2 - L * L
    mask_x = (rem_x >= 0.0) & (D2 > 0.0)
    if np.any(mask_x):
        idx = np.nonzero(mask_x)[0]
        root = np.sqrt(rem_x[idx])
        for bx in (L, -L):
            for sgn_root in (1.0, -1.0):
                by_minus_R = sgn_root * root
                by = by_minus_R + R
                in_edge = np.abs(by) <= w + 1e-12
                if np.any(in_edge):
                    sub = idx[in_edge]
                    bmr = by_minus_R[in_edge]
                    d2_sub = D2[sub]
                    c_phi = (px[sub] * bx + dy[sub] * bmr) / d2_sub
                    s_phi = (dy[sub] * bx - px[sub] * bmr) / d2_sub
                    phi = np.arctan2(s_phi, c_phi)
                    gamma = np.mod(sgn_phi * phi, two_pi)
                    gamma = np.where(gamma > min_allowed_gamma[sub], gamma, math.inf)
                    best_gamma[sub] = np.minimum(best_gamma[sub], gamma)

    for by in (w, -w):
        bmr = by - R
        rem_y = D2 - bmr * bmr
        mask_y = (rem_y >= 0.0) & (D2 > 0.0)
        if np.any(mask_y):
            idx = np.nonzero(mask_y)[0]
            root = np.sqrt(rem_y[idx])
            in_edge = root <= L + 1e-12
            if np.any(in_edge):
                sub = idx[in_edge]
                rt = root[in_edge]
                d2_sub = D2[sub]
                for sgn_bx in (1.0, -1.0):
                    bx = sgn_bx * rt
                    c_phi = (px[sub] * bx + dy[sub] * bmr) / d2_sub
                    s_phi = (dy[sub] * bx - px[sub] * bmr) / d2_sub
                    phi = np.arctan2(s_phi, c_phi)
                    gamma = np.mod(sgn_phi * phi, two_pi)
                    gamma = np.where(gamma > min_allowed_gamma[sub], gamma, math.inf)
                    best_gamma[sub] = np.minimum(best_gamma[sub], gamma)

    min_g = float(np.min(best_gamma))
    if math.isinf(min_g):
        return math.inf
    return float(min_g * abs(R))
