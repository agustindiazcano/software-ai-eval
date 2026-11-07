from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConflictTracker:
    locked_files: set[str] = field(default_factory=set)
    accepted_lanes: list[str] = field(default_factory=list)
    staged_patches: list[dict[str, Any]] = field(default_factory=list)

    def first_collision(self, candidate_files: list[str]) -> str | None:
        for f in candidate_files:
            if f in self.locked_files:
                return f
        return None

    def commit_lane(
        self,
        lane_id: str,
        files: list[str],
        patches: list[dict[str, Any]],
    ) -> None:
        self.locked_files.update(files)
        self.accepted_lanes.append(lane_id)
        self.staged_patches.extend(dict(p) for p in patches)

    def rollback_all(self) -> None:
        self.locked_files.clear()
        self.accepted_lanes.clear()
        self.staged_patches.clear()


def evaluate_lane_fanin(
    base_snapshot_sha256: str,
    lanes_payload: list[dict[str, Any]],
    require_all_pass: bool = True,
) -> dict[str, Any]:
    tracker = ConflictTracker()
    rejected_lanes: list[str] = []
    rejection_reasons: list[str] = []

    by_id = sorted(lanes_payload, key=lambda l: str(l["lane_id"]))
    by_priority = sorted(by_id, key=lambda l: int(l["priority"]), reverse=True)

    for lane in by_priority:
        lid = str(lane["lane_id"])
        files = list(lane.get("modified_files", []))

        if lane.get("snapshot_sha256") != base_snapshot_sha256:
            rejected_lanes.append(lid)
            rejection_reasons.append(f"{lid}:STALE_SNAPSHOT")
        elif lane.get("baseline_passed") is not True:
            rejected_lanes.append(lid)
            rejection_reasons.append(f"{lid}:RED_BASELINE")
        elif float(lane.get("coverage_pct", 0.0)) < 60.0:
            rejected_lanes.append(lid)
            rejection_reasons.append(f"{lid}:INSUFFICIENT_COVERAGE")
        elif (conflict := tracker.first_collision(files)) is not None:
            rejected_lanes.append(lid)
            rejection_reasons.append(f"{lid}:FILE_CONFLICT:{conflict}")
        else:
            tracker.commit_lane(lid, files, lane.get("patches", []))

    if require_all_pass and rejected_lanes:
        tracker.rollback_all()

    verdict = "ACCEPT" if tracker.accepted_lanes else "REJECT"

    return {
        "verdict": verdict,
        "rejection_reasons": sorted(rejection_reasons),
        "accepted_lanes": tracker.accepted_lanes,
        "rejected_lanes": sorted(rejected_lanes),
        "merged_patches": tracker.staged_patches,
    }
