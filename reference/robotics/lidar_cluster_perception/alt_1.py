"""Alternative vectorized numpy-assisted implementation for lidar_cluster_perception."""

from __future__ import annotations

import math
from typing import Any
import numpy as np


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
    """Analyze LiDAR scan utilizing vectorized geometry operations."""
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

    # Vectorized dropped detection
    raw_arr = np.array(ranges, dtype=np.float64)
    dropped = ~np.isfinite(raw_arr) | (raw_arr < 0.0)
    drop_count = int(np.sum(dropped))

    if (drop_count / n) > max_nan_fraction:
        return {"status": "scan_invalid", "clusters": []}

    filled_arr = np.copy(raw_arr)
    valid_indices = np.where(~dropped)[0]

    for i in np.where(dropped)[0]:
        left_candidates = valid_indices[
            (valid_indices < i) & (valid_indices >= max(0, i - nan_window))
        ]
        right_candidates = valid_indices[
            (valid_indices > i) & (valid_indices <= min(n - 1, i + nan_window))
        ]

        left_val = raw_arr[left_candidates[-1]] if len(left_candidates) > 0 else None
        right_val = raw_arr[right_candidates[0]] if len(right_candidates) > 0 else None

        if left_val is not None and right_val is not None:
            filled_arr[i] = min(left_val, right_val)
        elif left_val is not None:
            filled_arr[i] = left_val
        elif right_val is not None:
            filled_arr[i] = right_val
        else:
            filled_arr[i] = 0.0

    angles = angle_min + angle_increment * np.arange(n, dtype=np.float64)
    x_r = filled_arr * np.cos(angles)
    y_r = filled_arr * np.sin(angles)
    robot_pts = np.column_stack((x_r, y_r))

    is_return = filled_arr < (max_range - 1e-6)

    nxt_indices = (np.arange(n) + 1) % n
    dx = robot_pts[nxt_indices, 0] - robot_pts[:, 0]
    dy = robot_pts[nxt_indices, 1] - robot_pts[:, 1]
    dists = np.hypot(dx, dy)
    nears = np.minimum(filled_arr, filled_arr[nxt_indices])
    thresholds = gap_base + gap_per_meter * nears

    linked = is_return & is_return[nxt_indices] & (dists <= thresholds)

    scan_wraps = abs(angle_increment * n - 2.0 * math.pi) < (1e-6 + 0.5 * angle_increment)

    raw_groups: list[list[int]] = []
    current_group: list[int] = []
    for i in range(n):
        if not is_return[i]:
            if current_group:
                raw_groups.append(current_group)
                current_group = []
        else:
            if not current_group:
                current_group.append(i)
            else:
                if not linked[i - 1]:
                    raw_groups.append(current_group)
                    current_group = [i]
                else:
                    current_group.append(i)

    if current_group:
        raw_groups.append(current_group)

    if (
        scan_wraps
        and len(raw_groups) >= 2
        and raw_groups[0][0] == 0
        and raw_groups[-1][-1] == n - 1
        and linked[n - 1]
    ):
        merged = raw_groups[-1] + raw_groups[0]
        groups = [merged] + raw_groups[1:-1]
    else:
        groups = raw_groups

    pose_x, pose_y, pose_theta = float(pose[0]), float(pose[1]), float(pose[2])
    cos_t = math.cos(pose_theta)
    sin_t = math.sin(pose_theta)

    seg_arr = np.array(map_segments, dtype=np.float64) if len(map_segments) > 0 else None

    clusters: list[dict[str, Any]] = []
    for grp in groups:
        k = len(grp)
        pts = robot_pts[grp]
        if k < 2:
            extent = 0.0
        elif k <= 400:
            diff = pts[:, np.newaxis, :] - pts[np.newaxis, :, :]
            dist_matrix = np.hypot(diff[:, :, 0], diff[:, :, 1])
            extent = float(np.max(dist_matrix))
        else:
            min_xy = np.min(pts, axis=0)
            max_xy = np.max(pts, axis=0)
            extent = float(np.hypot(max_xy[0] - min_xy[0], max_xy[1] - min_xy[1]))

        human_candidate = extent <= human_max_extent

        # World points transformation
        xw = pose_x + pts[:, 0] * cos_t - pts[:, 1] * sin_t
        yw = pose_y + pts[:, 0] * sin_t + pts[:, 1] * cos_t
        world_pts_arr = np.column_stack((xw, yw))
        world_pts = world_pts_arr.tolist()

        if (not use_map) or seg_arr is None or k == 0:
            on_map = False
        else:
            x0 = seg_arr[:, 0]
            y0 = seg_arr[:, 1]
            x1 = seg_arr[:, 2]
            y1 = seg_arr[:, 3]
            dx_s = x1 - x0
            dy_s = y1 - y0
            lens_sq = dx_s**2 + dy_s**2

            all_on_map = True
            for wpt in world_pts_arr:
                px, py = wpt[0], wpt[1]
                t = np.where(
                    lens_sq > 0.0,
                    np.clip(((px - x0) * dx_s + (py - y0) * dy_s) / np.maximum(lens_sq, 1e-12), 0.0, 1.0),
                    0.0,
                )
                proj_x = x0 + t * dx_s
                proj_y = y0 + t * dy_s
                dists_to_segs = np.hypot(px - proj_x, py - proj_y)
                if np.min(dists_to_segs) > map_margin:
                    all_on_map = False
                    break
            on_map = all_on_map

        tracked_as_human = human_candidate and not on_map

        clusters.append(
            {
                "indices": grp,
                "extent": extent,
                "human_candidate": human_candidate,
                "on_map": on_map,
                "tracked_as_human": tracked_as_human,
                "world_points": world_pts,
            }
        )

    return {"status": "ok", "clusters": clusters}
