import math


def build_wake_qubo(coords, D, rose, p0):
    n = len(coords)
    lat0 = sum(c[0] for c in coords) / n
    lon0 = sum(c[1] for c in coords) / n
    scale = 6371000.0 * math.pi / 180 / D
    pos = [((c[1] - lon0) * scale * math.cos(math.radians(lat0)), (c[0] - lat0) * scale) for c in coords]
    J = [[0.0] * n for _ in range(n)]

    def loss_on(victim, source, direction, freq):
        dx, dy = pos[victim][0] - pos[source][0], pos[victim][1] - pos[source][1]
        dist = math.hypot(dx, dy)
        if dist == 0:
            return 0.0
        bearing = math.degrees(math.atan2(dx, dy)) % 360  # compass bearing from source to victim
        travel = (direction + 180) % 360  # compass bearing the wind travels along
        phi = math.radians(bearing - travel)
        x, y = dist * math.cos(phi), abs(dist * math.sin(phi))
        if x <= 0 or y > 0.5 + 0.075 * x:
            return 0.0
        d = (1 - math.sqrt(1 - 0.8)) / (1 + 2 * 0.075 * x) ** 2
        return freq * p0[victim] * (1 - (1 - d) ** 3)

    for s in rose:
        for i in range(n):
            for j in range(i + 1, n):
                J[i][j] += loss_on(j, i, s["direction_deg"], s["frequency"]) + loss_on(i, j, s["direction_deg"], s["frequency"])
    return {"h": [-p for p in p0], "J": J}
