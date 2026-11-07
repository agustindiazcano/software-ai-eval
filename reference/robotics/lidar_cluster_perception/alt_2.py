"""Alternative implementation structured with explicit functional stages."""

from __future__ import annotations

import math
from typing import Any


def _compute_point_segment_dist(
    px: float, py: float, x0: float, y0: float, x1: float, y1: float
) -> float:
    dx = x1 - x0
    dy = y1 - y0
    lsq = dx * dx + dy * dy
    if lsq == 0.0:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / lsq))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def analyze_scan(
    ranges: list[float],
    angle_min: float,
    angle_increment: float,
    max_range: float,
    pose: tuple[float, float, float],
    map_segments: list[tuple[float, float, float, float]],
    use_map: bool,
    params: dict[str, Any],
) -> dict[str, Any]:
    """Decomposed procedural approach with isolated stage functions."""
    if not isinstance(ranges, list) or len(ranges) == 0:
        return {"status": "scan_invalid", "clusters": []}
    if not (math.isfinite(angle_min) and math.isfinite(angle_increment) and angle_increment > 0.0):
        return {"status": "scan_invalid", "clusters": []}
    if not (math.isfinite(max_range) and max_range > 0.0):
        return {"status": "scan_invalid", "clusters": []}

    n = len(ranges)
    max_nan_fraction = float(params["max_nan_fraction"])
    nan_window = int(params["nan_window"])
    gap_base = float(params["gap_base"])
    gap_per_meter = float(params["gap_per_meter"])
    human_max_extent = float(params["human_max_extent"])
    map_margin = float(params["map_margin"])

    # Stage 1: Validation
    dropped = [False] * n
    bad_count = 0
    for idx in range(n):
        val = ranges[idx]
        if not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0.0:
            dropped[idx] = True
            bad_count += 1

    if bad_count / n > max_nan_fraction:
        return {"status": "scan_invalid", "clusters": []}

    # Stage 2: Fill
    filled = [0.0] * n
    for i in range(n):
        if not dropped[i]:
            filled[i] = float(ranges[i])
            continue

        l_val = None
        for step in range(1, nan_window + 1):
            if i - step >= 0 and not dropped[i - step]:
                l_val = float(ranges[i - step])
                break

        r_val = None
        for step in range(1, nan_window + 1):
            if i + step < n and not dropped[i + step]:
                r_val = float(ranges[i + step])
                break

        if l_val is not None and r_val is not None:
            filled[i] = min(l_val, r_val)
        elif l_val is not None:
            filled[i] = l_val
        elif r_val is not None:
            filled[i] = r_val
        else:
            filled[i] = 0.0

    # Stage 3: Geometry
    robot_pts = [
        (
            filled[i] * math.cos(angle_min + angle_increment * i),
            filled[i] * math.sin(angle_min + angle_increment * i),
        )
        for i in range(n)
    ]
    returns = [filled[i] < (max_range - 1e-6) for i in range(n)]

    # Stage 4: Adjacency
    links = [False] * n
    for i in range(n):
        j = (i + 1) % n
        if returns[i] and returns[j]:
            d = math.hypot(robot_pts[j][0] - robot_pts[i][0], robot_pts[j][1] - robot_pts[i][1])
            thr = gap_base + gap_per_meter * min(filled[i], filled[j])
            links[i] = d <= thr

    # Stage 5: Grouping
    wraps = abs(angle_increment * n - 2.0 * math.pi) < (1e-6 + 0.5 * angle_increment)
    groups: list[list[int]] = []
    curr: list[int] = []

    for i in range(n):
        if not returns[i]:
            if curr:
                groups.append(curr)
                curr = []
        else:
            if not curr:
                curr = [i]
            elif not links[i - 1]:
                groups.append(curr)
                curr = [i]
            else:
                curr.append(i)

    if curr:
        groups.append(curr)

    if wraps and len(groups) >= 2 and groups[0][0] == 0 and groups[-1][-1] == n - 1 and links[n - 1]:
        groups = [groups[-1] + groups[0]] + groups[1:-1]

    # Stage 6: Classifications
    px, py, pth = float(pose[0]), float(pose[1]), float(pose[2])
    c_th = math.cos(pth)
    s_th = math.sin(pth)

    out_clusters = []
    for g in groups:
        k = len(g)
        if k < 2:
            ext = 0.0
        elif k <= 400:
            max_d_sq = 0.0
            pts = [robot_pts[idx] for idx in g]
            for a in range(k):
                xa, ya = pts[a]
                for b in range(a + 1, k):
                    xb, yb = pts[b]
                    d_sq = (xa - xb) ** 2 + (ya - yb) ** 2
                    if d_sq > max_d_sq:
                        max_d_sq = d_sq
            ext = math.sqrt(max_d_sq)
        else:
            x_vals = [robot_pts[idx][0] for idx in g]
            y_vals = [robot_pts[idx][1] for idx in g]
            ext = math.hypot(max(x_vals) - min(x_vals), max(y_vals) - min(y_vals))

        cand = ext <= human_max_extent

        wpts = [
            [
                px + robot_pts[idx][0] * c_th - robot_pts[idx][1] * s_th,
                py + robot_pts[idx][0] * s_th + robot_pts[idx][1] * c_th,
            ]
            for idx in g
        ]

        if not use_map or len(map_segments) == 0 or k == 0:
            mapped = False
        else:
            mapped = all(
                any(_compute_point_segment_dist(wx, wy, s[0], s[1], s[2], s[3]) <= map_margin for s in map_segments)
                for wx, wy in wpts
            )

        out_clusters.append(
            {
                "indices": g,
                "extent": ext,
                "human_candidate": cand,
                "on_map": mapped,
                "tracked_as_human": cand and not mapped,
                "world_points": wpts,
            }
        )

    return {"status": "ok", "clusters": out_clusters}
