import math
import numpy as np

CHANNELS = ("temperature", "vibration", "current")

class PredictorError(Exception):
    pass

class ReplayKernel:
    def __init__(self, params):
        self.p = dict(params)
        self.machines = {}

    def fit(self, rows):
        p = self.p
        t = np.array([r["temperature"] for r in rows], dtype=float)
        u = np.array([r["load"] for r in rows], dtype=float)
        n = len(t)
        if n < 3:
            raise PredictorError("baseline fit for temperature failed")
        best = None
        for a in np.linspace(p["alpha_min"], p["alpha_max"], p["grid_points"]):
            kernel = (1-a)*a**np.arange(n)
            one = np.concatenate(([0.0], np.convolve(np.ones(n), kernel)[:n-1]))
            fu = np.concatenate(([0.0], np.convolve(u, kernel)[:n-1]))
            x = np.column_stack((a ** np.arange(n), one, fu))
            coef = np.linalg.lstsq(x, t, rcond=None)[0]
            fitted = x @ coef
            sse = float(sum((t-fitted)**2))
            if math.isfinite(sse) and (best is None or sse < best[0]):
                best = (sse, float(a), coef, fitted)
        if best is None:
            raise PredictorError("baseline fit for temperature failed")
        _, a, c, fitted = best
        model = dict(alpha=a, beta=float((1-a)*c[1]),
                     gamma=float((1-a)*c[2]), free=float(fitted[-1]),
                     level=float(t[-1]),
                     sigma=max(math.hypot(float(np.std(t-fitted)),
                                          p["temperature_margin_c"]), p["sigma_floor"]))
        x = np.column_stack((np.ones(n), u))
        model["channels"] = {}
        for name in CHANNELS[1:]:
            y = np.array([r[name] for r in rows], dtype=float)
            theta = np.linalg.lstsq(x, y, rcond=None)[0]
            sigma = max(float(np.std(y-x @ theta)), p["sigma_floor"])
            if not np.isfinite(theta).all() or not math.isfinite(sigma):
                raise PredictorError("baseline fit failed")
            model["channels"][name] = (theta, sigma)
        return model

    def update(self, reading):
        r, p = reading, self.p
        if type(r["machine_id"]) is not int or type(r["tick"]) is not int:
            raise PredictorError("invalid identifier")
        if any(not math.isfinite(r[k]) for k in ("temperature", "load", "vibration", "current")):
            raise PredictorError("non-finite reading")
        mid, tick = r["machine_id"], r["tick"]
        s = self.machines.get(mid)
        if s is not None and tick <= s["last"]:
            raise PredictorError("non-increasing tick")
        if s is None:
            s = dict(last=None, period=None, prev=None, rows=[], warm=False,
                     unfit=False, sums={k:0.0 for k in CHANNELS}, free=None)
            self.machines[mid] = s
        gap = False
        if s["last"] is not None:
            diff = tick-s["last"]
            if s["period"] is None:
                s["period"] = diff
            else:
                gap = diff != s["period"]
        prev = None if gap else s["prev"]
        s["last"], s["prev"] = tick, dict(r)
        if gap and not s["warm"]:
            s["rows"] = []
        if gap or s["unfit"]:
            s["free"] = r["temperature"]
        elif not s["warm"]:
            s["rows"].append(dict(r))
            n = len(s["rows"])
            if n >= p["warmup_samples"]:
                loads = [row["load"] for row in s["rows"]]
                if max(loads)-min(loads) >= p["min_load_span"]:
                    s.update(self.fit(s["rows"]))
                    s["rows"] = []
                    s["warm"] = True
                elif n >= p["max_warmup_samples"]:
                    s["unfit"] = True
                    s["rows"] = []
        else:
            for name in CHANNELS[1:]:
                theta, sigma = s["channels"][name]
                z = (r[name]-(theta[0]+theta[1]*r["load"]))/sigma
                s["sums"][name] = max(0.0, s["sums"][name]+z-p["slack"])
            if prev is not None:
                expected = s["alpha"]*s["free"]+s["beta"]+s["gamma"]*prev["load"]
                z = (r["temperature"]-expected)/s["sigma"]
                s["sums"]["temperature"] = max(0.0, s["sums"]["temperature"]+z-p["slack"])
                s["free"] = expected+p["observer_gain"]*(r["temperature"]-expected)
                miss = r["temperature"]-s["alpha"]*prev["temperature"]-s["gamma"]*prev["load"]
                s["beta"] = p["intercept_memory"]*s["beta"]+(1-p["intercept_memory"])*miss
            s["level"] = p["level_memory"]*s["level"]+(1-p["level_memory"])*r["temperature"]
        scorable = not gap and not s["unfit"]
        flagged = [k for k in CHANNELS if s["sums"][k] > p["threshold"]] if scorable else []
        ttl = None
        if s["warm"] and scorable:
            limit = p["temperature_limit_c"]
            if s["level"] >= limit:
                ttl = 0
            else:
                eq = (s["beta"]+s["gamma"]*r["load"])/(1-s["alpha"])
                if eq > limit and s["period"] is not None:
                    steps = math.log((eq-limit)/(eq-s["level"]))/math.log(s["alpha"])
                    ttl = math.ceil(steps)*s["period"]
        return dict(machine_id=mid, tick=tick, warm=bool(s["warm"]),
                    scorable=bool(scorable), alarm=bool(flagged), flagged=flagged,
                    ticks_to_limit=ttl)

import copy

class Predictor:
    def __init__(self, params):
        self.params = dict(params)
        self.pending = {}
        self.checkpoints = {}

    def update(self, reading):
        mid = reading["machine_id"]
        # Bounded event replay from a checkpoint, committed only after success.
        candidate = copy.deepcopy(self.checkpoints.get(mid, ReplayKernel(self.params)))
        for event in self.pending.get(mid, []):
            candidate.update(event)
        result = candidate.update(reading)
        events = self.pending.get(mid, [])+[dict(reading)]
        if len(events)==8:
            self.checkpoints[mid] = candidate
            events = []
        self.pending[mid] = events
        return result