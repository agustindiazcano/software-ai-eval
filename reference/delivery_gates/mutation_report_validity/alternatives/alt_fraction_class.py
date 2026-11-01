from fractions import Fraction


class Report:
    def __init__(self, data):
        self.data = data
        seen = {}
        for rec in data["mutants"]:
            seen[rec["id"]] = rec["outcome"]
        self.outcomes = [v for v in seen.values() if v != "not_run"]

    def reason(self):
        b = self.data["baseline"]
        if b["in_place"]["exit_code"] != 0:
            return "red_baseline"
        if b["copy"] is not None and b["copy"]["exit_code"] != 0:
            return "copy_only_failure"
        if not self.outcomes:
            return "no_mutants"
        return "ok"

    def score(self):
        killed = len([o for o in self.outcomes if o != "survived"])
        total = len(self.outcomes)
        cents = Fraction(killed * 10000, total)
        whole = cents.numerator // cents.denominator
        if (cents - whole) >= Fraction(1, 2):
            whole += 1
        return killed, total, whole / 100


def validate_run(report):
    r = Report(report)
    why = r.reason()
    if why != "ok":
        return dict(valid=False, reason=why, score_pct=None, killed=None, total=None)
    killed, total, pct = r.score()
    return dict(valid=True, reason="ok", score_pct=pct, killed=killed, total=total)
