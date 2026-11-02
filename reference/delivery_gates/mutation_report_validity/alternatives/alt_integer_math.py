def validate_run(report):
    in_place = report["baseline"]["in_place"]["exit_code"]
    copy = report["baseline"]["copy"]
    latest = {m["id"]: m["outcome"] for m in report["mutants"]}
    ran = {k: v for k, v in latest.items() if v != "not_run"}

    checks = (
        ("red_baseline", in_place != 0),
        ("copy_only_failure", copy is not None and copy["exit_code"] != 0),
        ("no_mutants", len(ran) == 0),
    )
    for name, hit in checks:
        if hit:
            return {"valid": False, "reason": name, "score_pct": None, "killed": None, "total": None}

    total = len(ran)
    killed = total - sum(1 for v in ran.values() if v == "survived")
    # 100 * killed / total in hundredths, rounded half up with integers only
    hundredths = (killed * 20000 + total) // (2 * total)
    return {"valid": True, "reason": "ok", "score_pct": hundredths / 100.0, "killed": killed, "total": total}
