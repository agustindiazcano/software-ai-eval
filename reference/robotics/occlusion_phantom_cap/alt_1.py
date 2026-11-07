import math
import numpy as np


def occlusion_phantom_cap(ranges, angle_min, angle_increment, max_range, speed, turn,
                          robot, params, path_gap):
    if (not isinstance(ranges, list) or np.ndim(ranges) != 1 or not len(ranges) or not angle_increment > 0
            or any(not isinstance(x, (int, float, np.integer, np.floating)) for x in ranges)
            or not math.isfinite(angle_increment) or not max_range > 0):
        raise ValueError("invalid scan")
    maximum = float(robot["max_speed"])
    if not math.isfinite(speed) or abs(speed) <= 1e-9:
        return maximum
    n = len(ranges)
    raw = np.asarray(ranges, dtype=np.float64)
    ids = np.arange(n)
    valid = np.isfinite(raw) & (raw >= 0)
    left = np.maximum.accumulate(np.where(valid, ids, -n-1))
    right = np.minimum.accumulate(np.where(valid, ids, 2*n+1)[::-1])[::-1]
    window = params["nan_window"]
    l = np.where((left >= 0) & (ids-left <= window), raw[left.clip(0,n-1)], np.inf)
    r = np.where((right < n) & (right-ids <= window), raw[right.clip(0,n-1)], np.inf)
    filled = np.minimum(l, r)
    filled[~np.isfinite(filled)] = 0.0
    wrap = abs(angle_increment*n-math.tau) < 1e-6+angle_increment/2
    i = ids if wrap else ids[:-1]
    j = (i+1) % n
    keep = np.abs(filled[i]-filled[j]) >= params["jump_min"]
    near = np.where(filled[i]==filled[j], np.minimum(i,j), np.where(filled[i]<filled[j],i,j))
    selected = near[keep]
    t, a = robot["actuation_delay"], robot["decel"]
    h, k = params["human_speed_bound"], params["interp_k"]
    margin = float(params["lateral_margin"])
    length, width = float(robot["length"]), float(robot["width"])

    def reach(v):
        return h*(t+v/a)

    def required(v):
        return k*(reach(v)+(v*t+v*v/(2*a))+params["human_margin"])

    horizon = required(maximum)+reach(maximum)+length+width+margin
    points = []
    for i in sorted(set(selected)):
        angle = angle_min+angle_increment*i
        p = (filled[i]*math.cos(angle), filled[i]*math.sin(angle))
        if math.hypot(*p) <= horizon:
            points.append(p)
    if not points:
        return maximum
    points = np.asarray(points, dtype=np.float64)
    effective = math.copysign(max(abs(speed), params["speed_floor"]), speed)
    radius = math.inf if abs(turn) < 1e-9 else float(effective/turn)

    def feasible(v):
        gap = path_gap(points, length/2, width/2, float(margin+reach(v)), radius, speed < 0)
        return required(v) <= gap

    if not feasible(0.0):
        return 0.0
    if feasible(maximum):
        return maximum
    low, high = 0.0, maximum
    for _ in range(40):
        mid = (low+high)/2
        if feasible(mid):
            low = mid
        else:
            high = mid
    return low