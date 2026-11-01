import base64
import hashlib
import math
from fractions import Fraction


class Gate:
    def __init__(self, results, equivalents, file_bytes):
        self.results = results
        self.digest = {p: hashlib.sha256(base64.b64decode(b)).hexdigest() for p, b in file_bytes.items()}
        self.entries = [(e["file"], e["mutant"], e["file_sha256"].lower()) for e in equivalents]

    def is_current(self, path, digest):
        return self.digest.get(path) == digest

    @staticmethod
    def half_up(ratio):
        return math.floor(ratio * 100 * 100 + Fraction(1, 2)) / 100

    def percent(self, killed, denominator):
        if not denominator:
            return None
        return self.half_up(Fraction(killed, denominator))

    def run(self):
        threshold = Fraction(str(self.results["min_gated_pct"]))
        accepted = {}
        stale = []
        for path, mutant, digest in self.entries:
            if self.is_current(path, digest):
                accepted.setdefault(path, set()).add(mutant)
            else:
                stale.append(f"{path}#{mutant}")
        report = {}
        for path, items in self.results["files"].items():
            live = [i for i in items if i["status"] != "skipped"]
            killed = len([i for i in live if i["status"] in {"killed", "timeout"}])
            skip = {i["id"] for i in live if i["status"] == "survived"} & accepted.get(path, set())
            den = len(live) - len(skip)
            ok = den > 0 and Fraction(100 * killed, den) >= threshold
            report[path] = {"killed": killed, "total": len(live), "equivalent": len(skip),
                            "raw_pct": self.percent(killed, len(live)),
                            "gated_pct": self.percent(killed, den), "passed": ok}
        top = all(p in report and report[p]["passed"] for p in self.results["required"])
        return {"files": report, "expired": sorted(set(stale)), "passed": top}


def score(results, equivalents, file_bytes):
    return Gate(results, equivalents, file_bytes).run()
