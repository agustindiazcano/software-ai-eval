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
    w = float(half_width) + float(lateral_margin)
    R = float(radius)
    sigma = -1.0 if reverse else 1.0

    x = arr[:, 0]
    y = arr[:, 1]

    # Check if any point is already inside at s = 0
    if np.any((np.abs(x) <= L) & (np.abs(y) <= w)):
        return 0.0

    # Straight-line regime: |R| > 1e6 (including +-inf)
    if abs(R) > 1e6:
        x_dir = sigma * x
        mask = (np.abs(y) <= w) & (x_dir > L)
        if not np.any(mask):
            return math.inf
        return float(np.min(x_dir[mask] - L))

    # Circular-arc regime: 0 < |R| <= 1e6
    # At travel s in [0, 2*pi*|R|], phi = sigma * s / R.
    # Let gamma = s / |R| in [0, 2*pi], and sgn_phi = sigma * sign(R) in {-1, +1}
    # so that phi = sgn_phi * gamma.
    # For each point, x_body(phi) = rho * cos(alpha - phi) and y_body(phi) = R + rho * sin(alpha - phi)
    # where x = rho * cos(alpha), y - R = rho * sin(alpha).
    abs_R = abs(R)
    sgn_phi = sigma if R > 0.0 else -sigma

    dy = y - R
    rho = np.hypot(x, dy)
    alpha = np.arctan2(dy, x)

    # Required intervals for theta = alpha - phi:
    # 1) -L <= rho * cos(theta) <= L
    # 2) -w - R <= rho * sin(theta) <= w - R
    y_low = -w - R
    y_high = w - R

    # Quick radial culling:
    # Minimum possible |rho * cos(theta)| is 0, maximum is rho.
    # For sin(theta) in [-1, 1], the interval [y_low, y_high] must intersect [-rho, rho].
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
        r = float(rho[idx])
        a = float(alpha[idx])
        if r == 0.0:
            # Point is at the center of rotation (0, R): x_body = 0, y_body = R
            if abs(R) <= w:
                return 0.0
            continue

        # Candidate boundary angles theta where cos(theta) = +-L/r or sin(theta) = (y_low or y_high)/r
        # Because at s=0 (theta = a) the point is outside the rectangle, the first entry as
        # theta moves continuously from a by -sgn_phi * gamma (for gamma in [0, 2*pi])
        # must occur at one of the boundary crossings of cos(theta) = +-L/r or sin(theta) = y_bound/r.
        candidates = []

        if L < r:
            c = L / r
            ac = math.acos(c)
            # cos(theta) = +L/r -> theta = +-ac
            # cos(theta) = -L/r -> theta = pi +- ac
            candidates.extend((ac, -ac, math.pi - ac, -math.pi + ac))

        for yb in (y_low, y_high):
            if -r <= yb <= r:
                s_val = yb / r
                asn = math.asin(s_val)
                # sin(theta) = yb/r -> theta = asn or pi - asn
                candidates.extend((asn, math.pi - asn))

        for th in candidates:
            xc = r * math.cos(th)
            ys = R + r * math.sin(th)
            if abs(xc) <= L + eps and abs(ys) <= w + eps:
                # Check that an infinitesimal step inside the interval (or exact tangent) is valid
                # Compute gamma in [0, 2*pi) such that a - sgn_phi * gamma == th (mod 2*pi)
                if sgn_phi > 0.0:
                    gamma = (a - th) % two_pi
                else:
                    gamma = (th - a) % two_pi
                if gamma < min_gamma:
                    min_gamma = gamma

    if min_gamma == math.inf:
        return math.inf
    return float(min_gamma * abs_R)
