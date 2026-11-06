from __future__ import annotations

from functools import reduce
from typing import Any, NamedTuple


class GateState(NamedTuple):
    accepted_lanes: tuple[str, ...]
    rejected_lanes: tuple[str, ...]
    rejection_reasons: tuple[str, ...]
    merged_patches: tuple[dict[str, Any], ...]
    claimed_files: frozenset[str]


def _validate_single_lane(
    lane: dict[str, Any],
    base_sha: str,
    claimed_files: frozenset[str],
) -> str | None:
    lane_id = str(lane["lane_id"])
    if lane.get("snapshot_sha256") != base_sha:
        return f"{lane_id}:STALE_SNAPSHOT"
    if lane.get("baseline_passed") is not True:
        return f"{lane_id}:RED_BASELINE"
    if float(lane.get("coverage_pct", 0.0)) < 60.0:
        return f"{lane_id}:INSUFFICIENT_COVERAGE"

    for filepath in lane.get("modified_files", []):
        if filepath in claimed_files:
            return f"{lane_id}:FILE_CONFLICT:{filepath}"
    return None


def _step_accumulator(
    state: GateState,
    item: tuple[dict[str, Any], str],
) -> GateState:
    lane, base_sha = item
    lane_id = str(lane["lane_id"])
    error = _validate_single_lane(lane, base_sha, state.claimed_files)

    if error is not None:
        return GateState(
            accepted_lanes=state.accepted_lanes,
            rejected_lanes=state.rejected_lanes + (lane_id,),
            rejection_reasons=state.rejection_reasons + (error,),
            merged_patches=state.merged_patches,
            claimed_files=state.claimed_files,
        )

    new_patches = tuple(dict(p) for p in lane.get("patches", []))
    new_files = state.claimed_files.union(lane.get("modified_files", []))
    return GateState(
        accepted_lanes=state.accepted_lanes + (lane_id,),
        rejected_lanes=state.rejected_lanes,
        rejection_reasons=state.rejection_reasons,
        merged_patches=state.merged_patches + new_patches,
        claimed_files=new_files,
    )


def evaluate_lane_fanin(
    base_snapshot_sha256: str,
    lanes_payload: list[dict[str, Any]],
    require_all_pass: bool = True,
) -> dict[str, Any]:
    ordered_lanes = sorted(
        lanes_payload,
        key=lambda x: (-int(x["priority"]), str(x["lane_id"])),
    )

    initial_state = GateState((), (), (), (), frozenset())
    final_state = reduce(
        _step_accumulator,
        ((lane, base_snapshot_sha256) for lane in ordered_lanes),
        initial_state,
    )

    has_rejections = len(final_state.rejected_lanes) > 0
    rollback = require_all_pass and has_rejections

    accepted = [] if rollback else list(final_state.accepted_lanes)
    patches = [] if rollback else list(final_state.merged_patches)
    verdict = "ACCEPT" if accepted else "REJECT"

    return {
        "verdict": verdict,
        "rejection_reasons": sorted(final_state.rejection_reasons),
        "accepted_lanes": accepted,
        "rejected_lanes": sorted(final_state.rejected_lanes),
        "merged_patches": patches,
    }
