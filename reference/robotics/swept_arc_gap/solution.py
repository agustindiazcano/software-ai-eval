import math
from typing import Sequence
import numpy as np


def _validate_params(
    half_length: float,
    half_width: float,
    lateral_margin: float,
    radius: float,
    reverse: bool,
) -> None:
    if not isinstance(reverse, bool):
        raise ValueError("reverse must be a bool")
    for name, val in (
        ("half_length", half_length),
        ("half_width", half_width),
        ("lateral_margin", lateral_margin),
        ("radius", radius),
    ):
        if isinstance(val, bool) or not isinstance(val, (int, float, np.number)):
            raise ValueError(f"{name} must be a real number")
    if not math.isfinite(half_length) or half_length <= 0.0:
        raise ValueError("half_length must be finite and > 0")
    if not math.isfinite(half_width) or half_width <= 0.0:
        raise ValueError("half_width must be finite and > 0")
    if not math.isfinite(lateral_margin) or lateral_margin < 0.0:
        raise ValueError("lateral_margin must be finite and >= 0")
    if math.isnan(radius) or radius == 0.0:
        raise ValueError("radius must be non-zero and not NaN")


def _buffer_exit_gamma(
    x: float,
    y: float,
    L: float,
    W0: float,
    w: float,
    R: float,
    sigma: float,
) -> float | None:
    if abs(R) > 1e6:
        return None
    if -(sigma * x * y) / R <= 0.0:
        return None
    y_target = math.copysign(w, y)
    dy0 = y - R
    dy_t = y_target - R
    rho2 = x * x + dy0 * dy0
    rem = rho2 - dy_t * dy_t
    if rem <= 1e-15 or rem > L * L + 1e-12:
        return None
    if dy0 * dy_t < 0.0 and rho2 > L * L + 1e-12:
        return None
    if abs(y) >= w - 1e-15:
        return 0.0
    x_exit = math.copysign(math.sqrt(max(0.0, rem)), x)
    sgn_phi = sigma if R > 0.0 else -sigma
    alpha0 = math.atan2(dy0, x)
    alpha_exit = math.atan2(dy_t, x_exit)
    return float((sgn_phi * (alpha0 - alpha_exit)) % (2.0 * math.pi))


def swept_arc_gap(
    points: Sequence[tuple[float, float]] | np.ndarray,
    half_length: float,
    half_width: float,
    lateral_margin: float,
    radius: float,
    reverse: bool,
) -> float:
    _validate_params(half_length, half_width, lateral_margin, radius, reverse)

    arr = np.asarray(points, dtype=np.float64)
    if arr.size == 0:
        return math.inf
    if arr.ndim != 2 or arr.shape[1] != 2:
        arr = arr.reshape(-1, 2)

    if not np.all(np.isfinite(arr)):
        return 0.0

    L = float(half_length)
    W0 = float(half_width)
    w = W0 + float(lateral_margin)
    R = float(radius)
    sigma = -1.0 if reverse else 1.0

    x = arr[:, 0]
    y = arr[:, 1]

    # Check if any point is inside the hard physical chassis at s = 0
    if np.any((np.abs(x) <= L) & (np.abs(y) <= W0)):
        return 0.0

    # Check points in the lateral clearance band at s = 0
    in_buf = (np.abs(x) <= L) & (np.abs(y) > W0) & (np.abs(y) <= w)
    exit_gammas: dict[int, float] = {}
    if np.any(in_buf):
        for idx in np.nonzero(in_buf)[0]:
            g_exit = _buffer_exit_gamma(float(x[idx]), float(y[idx]), L, W0, w, R, sigma)
            if g_exit is None:
                return 0.0
            exit_gammas[int(idx)] = g_exit

    # Straight-line regime: |R| > 1e6 (including +-inf)
    if abs(R) > 1e6:
        x_dir = sigma * x
        mask = (np.abs(y) <= w) & (x_dir > L)
        if not np.any(mask):
            return math.inf
        return float(np.min(x_dir[mask] - L))

    abs_R = abs(R)
    sgn_phi = sigma if R > 0.0 else -sigma

    dy = y - R
    rho = np.hypot(x, dy)
    alpha = np.arctan2(dy, x)

    y_low = -w - R
    y_high = w - R

    valid_radial = (rho >= max(0.0, y_low, -y_high)) & (
        rho * rho >= (max(0.0, y_low, -y_high) ** 2)
    )
    if not np.any(valid_radial):
        return math.inf

    idxs = np.nonzero(valid_radial)[0]
    min_gamma = math.inf
    two_pi = 2.0 * math.pi
    eps = 1e-7

    for idx in idxs:
        i_int = int(idx)
        r = float(rho[idx])
        a = float(alpha[idx])
        g_min = exit_gammas.get(i_int, -1.0) + (1e-7 if i_int in exit_gammas else 0.0)
        if r == 0.0:
            if abs(R) <= w:
                return 0.0
            continue

        candidates = []

        if L < r:
            c = L / r
            ac = math.acos(c)
            candidates.extend((ac, -ac, math.pi - ac, -math.pi + ac))

        for yb in (y_low, y_high):
            if -r <= yb <= r:
                s_val = yb / r
                asn = math.asin(s_val)
                candidates.extend((asn, math.pi - asn))

        for th in candidates:
            xc = r * math.cos(th)
            ys = R + r * math.sin(th)
            if abs(xc) <= L + eps and abs(ys) <= w + eps:
                if sgn_phi > 0.0:
                    gamma = (a - th) % two_pi
                else:
                    gamma = (th - a) % two_pi
                if gamma > g_min and gamma < min_gamma:
                    min_gamma = gamma

    if min_gamma == math.inf:
        return math.inf
    return float(min_gamma * abs_R)
