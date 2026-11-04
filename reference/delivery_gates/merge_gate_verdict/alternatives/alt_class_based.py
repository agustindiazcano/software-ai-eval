import re
from datetime import datetime


class Gate:
    """Evaluates one case; each method returns True when its rule is violated."""

    def __init__(self, case):
        self.c = case
        self.mr = case["mr"]

    @staticmethod
    def when(text):
        return datetime.fromisoformat(text).timestamp()

    def not_open(self):
        return self.mr["state"] != "opened"

    def draft(self):
        return self.mr["draft"] is True

    def wrong_target(self):
        return self.mr["target_branch"] != self.c["default_branch"]

    def conflicts(self):
        return self.mr["has_conflicts"] is True

    def discussions(self):
        return not self.mr["discussions_resolved"]

    def stale_pipeline(self):
        newest = None
        for p in self.c["pipelines"]:
            if newest is None or self.when(p["created_at"]) > self.when(newest["created_at"]):
                newest = p
        return newest is None or newest["sha"] != self.mr["head_sha"]

    def jobs_not_green(self):
        for j in self.c["jobs"]:
            if j["name"] in ("merge_guard", "request_fix"):
                continue
            if j["status"] != "success":
                return True
        return False

    def missing_job(self):
        have = [j["name"] for j in self.c["jobs"]]
        return any(n not in have for n in ("red_check", "mutation_gate", "security_gate"))

    def pusher(self):
        return self.mr["pusher_id"] not in self.c["bot_ids"]

    def identity(self):
        rx = re.compile(r"service_account_[a-z0-9_]+@noreply\.gitlab\.com")
        for e in self.c["commit_emails"]:
            m = rx.fullmatch(e)
            if m is None:
                return True
        return False

    def too_many_attempts(self):
        first = None
        for p in self.c["pipelines"]:
            if p["status"] == "failed":
                t = self.when(p["created_at"])
                first = t if first is None else min(first, t)
        if first is None:
            return False
        shas = set()
        for p in self.c["pipelines"]:
            if p["user_id"] in self.c["bot_ids"] and self.when(p["created_at"]) > first:
                shas.add(p["sha"])
        return len(shas) > 3


RULES = ("not_open", "draft", "wrong_target", "conflicts", "discussions", "stale_pipeline",
         "jobs_not_green", "missing_job", "pusher", "identity", "too_many_attempts")


def merge_verdict(case):
    gate = Gate(case)
    reasons = [r for r in RULES if getattr(gate, r)()]
    return {"merge": not reasons, "reasons": reasons}
