# Violates Rule 9: closed_form.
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
    filled = list(ranges)
    valid = [math.isfinite(x) and x >= 0 for x in ranges]
    window = params["nan_window"]
    for i in range(n):
        if valid[i]:
            continue
        neighbors = []
        for step in (-1, 1):
            for d in range(1, min(window, n) + 1):
                j = i + step*d
                if not 0 <= j < n:
                    break
                if valid[j]:
                    neighbors.append(ranges[j])
                    break
        filled[i] = min(neighbors, default=0.0)
    wrap = abs(angle_increment*n - math.tau) < 1e-6 + angle_increment/2
    selected = []
    for i in range(n if wrap else n-1):
        j = (i+1) % n
        if abs(filled[i]-filled[j]) >= params["jump_min"]:
            selected.append(min((i, j), key=lambda u: (filled[u], u)))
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
    gap = path_gap(points, length/2, width/2, float(margin+reach(0)), radius, speed < 0)
    b = t+h/a
    room = gap/k-reach(0)-params["human_margin"]
    return min(maximum, max(0.0, 2*room/(b+math.sqrt(b*b+2*room/a)))) if math.isfinite(room) else maximum