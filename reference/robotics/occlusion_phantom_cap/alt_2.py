from bisect import bisect_left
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
    original = [i for i,x in enumerate(ranges) if math.isfinite(x) and x >= 0]
    filled = []
    for i in range(n):
        pos = bisect_left(original, i)
        near = original[max(0,pos-1):pos+1]
        filled.append(min((ranges[j] for j in near if abs(i-j)<=params["nan_window"]), default=0.)
                      if i not in near else ranges[i])
    wrap = abs(angle_increment*n-math.tau) < 1e-6+angle_increment/2
    selected = set()
    for i in range(n):
        for j in {i-1,i+1}:
            if not wrap and not 0 <= j < n:
                continue
            j %= n
            if ((filled[i],i) <= (filled[j],j)
                    and abs(filled[i]-filled[j]) >= params["jump_min"]):
                selected.add(i)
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