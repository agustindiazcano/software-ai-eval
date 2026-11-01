import math


def build_wake_qubo(coords, D, rose, p0):
    n = len(coords)
    earth = 6371000.0
    lat0 = sum(lat for lat, _ in coords) / n
    lon0 = sum(lon for _, lon in coords) / n
    east = [(lon - lon0) * math.radians(1) * earth * math.cos(math.radians(lat0)) / D for _, lon in coords]
    north = [(lat - lat0) * math.radians(1) * earth / D for lat, _ in coords]
    J = [[0.0 for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            total = 0.0
            for src, dst in ((i, j), (j, i)):
                for s in rose:
                    a = math.radians(s["direction_deg"])
                    toward = (-math.sin(a), -math.cos(a))  # compass: wind from a blows toward this (east, north) vector
                    vx, vy = east[dst] - east[src], north[dst] - north[src]
                    along = vx * toward[0] + vy * toward[1]
                    across = abs(vx * toward[1] - vy * toward[0])
                    if along > 0 and across <= 0.5 + 0.075 * along:
                        deficit = (1 - math.sqrt(0.2)) / (1 + 0.15 * along) ** 2
                        total += s["frequency"] * p0[dst] * (1 - (1 - deficit) ** 3)
            J[i][j] = total
    return {"h": [-p for p in p0], "J": J}
