from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from functools import reduce
from typing import Any

RANK: dict[str, int] = {
    "killed": 5,
    "timeout": 4,
    "error": 3,
    "survived": 2,
    "not_run": 1,
}


def _merge_single_mutant(
    state: dict[str, Any],
    event: tuple[float, dict[str, Any]],
) -> dict[str, Any]:
    if state["invalid_status"]:
        return state

    shard_ts, m = event
    status = m.get("status")
    if status not in RANK:
        return {**state, "invalid_status": True}

    fp = str(m["fingerprint"])
    qualname = str(m["qualname"])
    operator = str(m["operator"])
    runtime_s = float(m["runtime_s"])
    killing_test = m.get("killing_test") if status == "killed" else None

    records = state["records"]
    conflicts = state["conflicts"]

    if fp not in records:
        new_rec = {
            "fingerprint": fp,
            "qualname": qualname,
            "operator": operator,
            "status": status,
            "runtime_s": runtime_s,
            "killing_test": killing_test,
            "ts": shard_ts,
            "conflicted": False,
        }
        return {**state, "records": {**records, fp: new_rec}}

    prev = records[fp]
    if prev["qualname"] != qualname or prev["operator"] != operator:
        updated_rec = {
            **prev,
            "status": "error" if not state["strict"] else prev["status"],
            "killing_test": None if not state["strict"] else prev["killing_test"],
            "runtime_s": min(prev["runtime_s"], runtime_s),
            "conflicted": True,
        }
        return {
            **state,
            "records": {**records, fp: updated_rec},
            "conflicts": conflicts | {fp},
        }

    if prev["conflicted"]:
        updated_rec = {**prev, "runtime_s": min(prev["runtime_s"], runtime_s)}
        return {**state, "records": {**records, fp: updated_rec}}

    prev_rank = RANK[prev["status"]]
    curr_rank = RANK[status]

    if curr_rank > prev_rank:
        updated_rec = {
            **prev,
            "status": status,
            "runtime_s": runtime_s,
            "killing_test": killing_test,
            "ts": shard_ts,
        }
    elif curr_rank == prev_rank:
        best_kt = prev["killing_test"]
        if status == "killed":
            if best_kt is None and killing_test is not None:
                best_kt = killing_test
            elif killing_test is not None and shard_ts > prev["ts"]:
                best_kt = killing_test
        updated_rec = {
            **prev,
            "runtime_s": min(prev["runtime_s"], runtime_s),
            "killing_test": best_kt,
            "ts": max(prev["ts"], shard_ts),
        }
    else:
        updated_rec = prev

    return {**state, "records": {**records, fp: updated_rec}}


def join_mutant_reports(
    report_shards: list[dict[str, Any]],
    strict_consistency: bool = True,
) -> dict[str, Any]:
    base_empty = {
        "verdict": "EMPTY",
        "total_mutants": 0,
        "killed": 0,
        "survived": 0,
        "timeout": 0,
        "error": 0,
        "not_run": 0,
        "mutation_score": 0.0,
        "consolidated_mutants": [],
        "conflicts": [],
    }
    if not report_shards:
        return base_empty

    events: list[tuple[float, dict[str, Any]]] = [
        (float(shard.get("timestamp", 0.0)), mutant)
        for shard in report_shards
        for mutant in shard.get("mutants", [])
    ]

    initial_state: dict[str, Any] = {
        "records": {},
        "conflicts": frozenset(),
        "invalid_status": False,
        "strict": strict_consistency,
    }

    final_state = reduce(_merge_single_mutant, events, initial_state)

    if final_state["invalid_status"]:
        return {**base_empty, "verdict": "REJECT", "reason": "invalid_mutant_status"}

    sorted_conflicts = sorted(final_state["conflicts"])
    if sorted_conflicts and strict_consistency:
        return {
            **base_empty,
            "verdict": "REJECT",
            "reason": "conflicting_fingerprint_metadata",
            "conflicts": sorted_conflicts,
        }

    records = final_state["records"]
    sorted_fps = sorted(records.keys())

    consolidated = [
        {
            "fingerprint": records[fp]["fingerprint"],
            "qualname": records[fp]["qualname"],
            "operator": records[fp]["operator"],
            "status": records[fp]["status"],
            "runtime_s": records[fp]["runtime_s"],
            "killing_test": (
                records[fp]["killing_test"]
                if records[fp]["status"] == "killed"
                else None
            ),
        }
        for fp in sorted_fps
    ]

    counts = {k: 0 for k in RANK}
    for m in consolidated:
        counts[m["status"]] += 1

    eff_total = counts["killed"] + counts["timeout"] + counts["error"] + counts["survived"]
    if eff_total == 0:
        score = 0.0
    else:
        num = Decimal(counts["killed"] + counts["timeout"]) * Decimal(100)
        score = float(
            (num / Decimal(eff_total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )

    return {
        "verdict": "ACCEPTED",
        "total_mutants": len(consolidated),
        "killed": counts["killed"],
        "survived": counts["survived"],
        "timeout": counts["timeout"],
        "error": counts["error"],
        "not_run": counts["not_run"],
        "mutation_score": score,
        "consolidated_mutants": consolidated,
        "conflicts": sorted_conflicts,
    }
