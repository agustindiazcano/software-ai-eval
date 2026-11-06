from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

DOMINANCE_ORDER: dict[str, int] = {
    "killed": 5,
    "timeout": 4,
    "error": 3,
    "survived": 2,
    "not_run": 1,
}


@dataclass(slots=True)
class MutantEntry:
    fingerprint: str
    qualname: str
    operator: str
    status: str
    runtime_s: float
    killing_test: str | None
    last_timestamp: float
    has_conflict: bool = False

    def merge_with(
        self,
        other_qualname: str,
        other_operator: str,
        other_status: str,
        other_runtime: float,
        other_killing_test: str | None,
        other_ts: float,
        strict_consistency: bool,
    ) -> bool:
        if self.qualname != other_qualname or self.operator != other_operator:
            self.has_conflict = True
            self.runtime_s = min(self.runtime_s, other_runtime)
            if not strict_consistency:
                self.status = "error"
                self.killing_test = None
            return True

        if self.has_conflict:
            self.runtime_s = min(self.runtime_s, other_runtime)
            return False

        my_rank = DOMINANCE_ORDER[self.status]
        other_rank = DOMINANCE_ORDER[other_status]

        if other_rank > my_rank:
            self.status = other_status
            self.runtime_s = other_runtime
            self.killing_test = other_killing_test if other_status == "killed" else None
            self.last_timestamp = other_ts
        elif other_rank == my_rank:
            self.runtime_s = min(self.runtime_s, other_runtime)
            if other_status == "killed":
                if self.killing_test is None and other_killing_test is not None:
                    self.killing_test = other_killing_test
                elif other_killing_test is not None and other_ts > self.last_timestamp:
                    self.killing_test = other_killing_test
            if other_ts > self.last_timestamp:
                self.last_timestamp = other_ts

        return False

    def to_PublicDict(self) -> dict[str, Any]:
        return {
            "fingerprint": self.fingerprint,
            "qualname": self.qualname,
            "operator": self.operator,
            "status": self.status,
            "runtime_s": self.runtime_s,
            "killing_test": self.killing_test if self.status == "killed" else None,
        }


@dataclass(slots=True)
class ReportAggregator:
    strict_consistency: bool = True
    entries: dict[str, MutantEntry] = field(default_factory=dict)
    conflicts: set[str] = field(default_factory=set)
    invalid_status_detected: bool = False

    def ingest_shards(self, shards: list[dict[str, Any]]) -> None:
        for shard in shards:
            for m in shard.get("mutants", []):
                if m.get("status") not in DOMINANCE_ORDER:
                    self.invalid_status_detected = True
                    return

        for shard in shards:
            ts = float(shard.get("timestamp", 0.0))
            for m in shard.get("mutants", []):
                fp = str(m["fingerprint"])
                qname = str(m["qualname"])
                op = str(m["operator"])
                st = str(m["status"])
                rt = float(m["runtime_s"])
                kt = m.get("killing_test") if st == "killed" else None

                if fp not in self.entries:
                    self.entries[fp] = MutantEntry(
                        fingerprint=fp,
                        qualname=qname,
                        operator=op,
                        status=st,
                        runtime_s=rt,
                        killing_test=kt,
                        last_timestamp=ts,
                    )
                else:
                    conflicted = self.entries[fp].merge_with(
                        qname, op, st, rt, kt, ts, self.strict_consistency
                    )
                    if conflicted:
                        self.conflicts.add(fp)

    def build_result(self, is_empty_input: bool) -> dict[str, Any]:
        if is_empty_input:
            return self._empty_payload("EMPTY")

        if self.invalid_status_detected:
            return self._empty_payload("REJECT", reason="invalid_mutant_status")

        sorted_conflicts = sorted(self.conflicts)
        if sorted_conflicts and self.strict_consistency:
            return self._empty_payload(
                "REJECT",
                reason="conflicting_fingerprint_metadata",
                conflicts=sorted_conflicts,
            )

        sorted_entries = [
            self.entries[fp].to_PublicDict() for fp in sorted(self.entries.keys())
        ]
        counts = {"killed": 0, "survived": 0, "timeout": 0, "error": 0, "not_run": 0}
        for item in sorted_entries:
            counts[item["status"]] += 1

        denom = counts["killed"] + counts["timeout"] + counts["error"] + counts["survived"]
        if denom == 0:
            score = 0.0
        else:
            raw = (Decimal(counts["killed"] + counts["timeout"]) * Decimal(100)) / Decimal(denom)
            score = float(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

        return {
            "verdict": "ACCEPTED",
            "total_mutants": len(sorted_entries),
            "killed": counts["killed"],
            "survived": counts["survived"],
            "timeout": counts["timeout"],
            "error": counts["error"],
            "not_run": counts["not_run"],
            "mutation_score": score,
            "consolidated_mutants": sorted_entries,
            "conflicts": sorted_conflicts,
        }

    @staticmethod
    def _empty_payload(
        verdict: str,
        reason: str | None = None,
        conflicts: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "verdict": verdict,
            "total_mutants": 0,
            "killed": 0,
            "survived": 0,
            "timeout": 0,
            "error": 0,
            "not_run": 0,
            "mutation_score": 0.0,
            "consolidated_mutants": [],
            "conflicts": conflicts or [],
        }
        if reason is not None:
            payload["reason"] = reason
        return payload


def join_mutant_reports(
    report_shards: list[dict[str, Any]],
    strict_consistency: bool = True,
) -> dict[str, Any]:
    aggregator = ReportAggregator(strict_consistency=strict_consistency)
    if not report_shards:
        return aggregator.build_result(is_empty_input=True)
    aggregator.ingest_shards(report_shards)
    return aggregator.build_result(is_empty_input=False)
