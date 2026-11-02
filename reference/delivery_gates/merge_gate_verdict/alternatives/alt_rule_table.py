import re
from datetime import datetime, timezone

AUX = frozenset(("merge_guard", "request_fix"))
NEED = frozenset(("red_check", "mutation_gate", "security_gate"))
PATTERN = re.compile(r"^service_account_[a-z0-9_]+@noreply\.gitlab\.com$")


def ts(s):
    d = datetime.fromisoformat(s)
    return d.astimezone(timezone.utc)


def attempts(case):
    bots = set(case["bot_ids"])
    fails = sorted(ts(p["created_at"]) for p in case["pipelines"] if p["status"] == "failed")
    if not fails:
        return 0
    seen = set()
    for p in case["pipelines"]:
        if p["user_id"] in bots and ts(p["created_at"]) > fails[0]:
            seen.add(p["sha"])
    return len(seen)


def head_ok(case):
    ps = sorted(case["pipelines"], key=lambda p: ts(p["created_at"]))
    return bool(ps) and ps[-1]["sha"] == case["mr"]["head_sha"]


CHECKS = [
    ("not_open", lambda c: c["mr"]["state"] != "opened"),
    ("draft", lambda c: bool(c["mr"]["draft"])),
    ("wrong_target", lambda c: c["mr"]["target_branch"] != c["default_branch"]),
    ("conflicts", lambda c: bool(c["mr"]["has_conflicts"])),
    ("discussions", lambda c: not c["mr"]["discussions_resolved"]),
    ("stale_pipeline", lambda c: not head_ok(c)),
    ("jobs_not_green", lambda c: any(j["status"] != "success" for j in c["jobs"] if j["name"] not in AUX)),
    ("missing_job", lambda c: not NEED <= {j["name"] for j in c["jobs"]}),
    ("pusher", lambda c: c["mr"]["pusher_id"] not in c["bot_ids"]),
    ("identity", lambda c: any(not PATTERN.match(e) for e in c["commit_emails"])),
    ("too_many_attempts", lambda c: attempts(c) > 3),
]


def merge_verdict(case):
    bad = [name for name, test in CHECKS if test(case)]
    return {"merge": len(bad) == 0, "reasons": bad}
