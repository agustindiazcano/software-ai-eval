"""Alternative implementation 1: Dataclass-based functional immutable representation.

Models zones as frozen dataclass records and converts at boundary.
"""

from dataclasses import dataclass
from typing import Optional, Tuple, Dict, Any, List


@dataclass(frozen=True)
class ZoneRecord:
    holder: Optional[str]
    token: int
    expires: Optional[int]
    observed: int
    direction: Optional[str]
    fault: bool

    def to_dict(self) -> dict:
        return {
            "holder": self.holder,
            "token": self.token,
            "expires": self.expires,
            "observed": self.observed,
            "direction": self.direction,
            "fault": self.fault,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ZoneRecord":
        return cls(
            holder=d["holder"],
            token=d["token"],
            expires=d["expires"],
            observed=d["observed"],
            direction=d["direction"],
            fault=d["fault"],
        )


def _validate_state(state: dict) -> None:
    if not isinstance(state, dict):
        raise ValueError("state must be a dict")
    for rid, z in state.items():
        if not isinstance(rid, str):
            raise ValueError("resource_id must be a string")
        if not isinstance(z, dict):
            raise ValueError(f"zone {rid} must be a dict")
        for key in ("holder", "token", "expires", "observed", "direction", "fault"):
            if key not in z:
                raise ValueError(f"zone {rid} missing key: {key}")
        holder = z["holder"]
        if holder is not None and not isinstance(holder, str):
            raise ValueError(f"zone {rid} invalid holder")
        token = z["token"]
        if isinstance(token, bool) or not isinstance(token, int):
            raise ValueError(f"zone {rid} token must be int, not bool")
        expires = z["expires"]
        if expires is not None and (isinstance(expires, bool) or not isinstance(expires, int)):
            raise ValueError(f"zone {rid} expires must be int or None")
        observed = z["observed"]
        if isinstance(observed, bool) or not isinstance(observed, int):
            raise ValueError(f"zone {rid} observed must be int, not bool")
        direction = z["direction"]
        if direction not in ("forward", "reverse", None):
            raise ValueError(f"zone {rid} invalid direction")
        fault = z["fault"]
        if not isinstance(fault, bool):
            raise ValueError(f"zone {rid} fault must be bool")


def _validate_o2(state: dict, now: int, observations: dict) -> None:
    if isinstance(now, bool) or not isinstance(now, int):
        raise ValueError("now must be an int, not bool")
    for rid, z in state.items():
        if now < z["observed"]:
            raise ValueError(f"now {now} is smaller than zone {rid} observed {z['observed']}")
    if not isinstance(observations, dict):
        raise ValueError("observations must be a dict")
    for obs_id in observations:
        if not isinstance(obs_id, str) or obs_id not in state:
            raise ValueError(f"observation id {obs_id} unknown in state")
    for obs_id, obs in observations.items():
        if not isinstance(obs, dict):
            raise ValueError(f"observation {obs_id} must be a dict")
        if "tick" not in obs:
            raise ValueError(f"observation {obs_id} missing tick")
        tick = obs["tick"]
        if isinstance(tick, bool) or not isinstance(tick, int):
            raise ValueError(f"observation {obs_id} tick must be int, not bool")
        if "occupants" not in obs:
            raise ValueError(f"observation {obs_id} missing occupants")
        occupants = obs["occupants"]
        if occupants is not None:
            if not isinstance(occupants, (list, tuple)):
                raise ValueError(f"observation {obs_id} occupants must be list or None")
            seen_items = set()
            for occ in occupants:
                if not isinstance(occ, str):
                    raise ValueError(f"occupant {occ} must be a string")
                if occ in seen_items:
                    raise ValueError(f"duplicate occupant {occ} in {obs_id}")
                seen_items.add(occ)


def _get_seen(state_keys: set[str], now: int, observations: dict) -> dict[str, Optional[Tuple[str, ...]]]:
    seen: dict[str, Optional[Tuple[str, ...]]] = {}
    for rid in state_keys:
        if rid in observations and observations[rid]["tick"] == now:
            occs = observations[rid]["occupants"]
            seen[rid] = tuple(sorted(occs)) if occs is not None else None
        else:
            seen[rid] = None
    return seen


def _expire_zone(z: ZoneRecord, rid: str, now: int, seen: dict) -> ZoneRecord:
    due = (z.expires is not None and now >= z.expires)
    occ = seen.get(rid)
    if due and occ != ():
        return ZoneRecord(
            holder=z.holder,
            token=z.token,
            expires=z.expires,
            observed=now,
            direction=z.direction,
            fault=True,
        )
    else:
        new_holder = None if (z.holder is not None and z.expires is not None and now >= z.expires) else z.holder
        new_expires = None if (z.holder is not None and z.expires is not None and now >= z.expires) else z.expires
        new_direction = None if (z.holder is not None and z.expires is not None and now >= z.expires) else z.direction
        new_fault = z.fault if new_holder is not None else False
        return ZoneRecord(
            holder=new_holder,
            token=z.token,
            expires=new_expires,
            observed=now,
            direction=new_direction,
            fault=new_fault,
        )


def step(state: dict, op: dict) -> tuple[dict, dict]:
    _validate_state(state)
    if not isinstance(op, dict) or "op" not in op:
        raise ValueError("invalid op")

    op_type = op["op"]
    if op_type == "expire":
        now = op.get("now")
        obs = op.get("observations")
        _validate_o2(state, now, obs)
        seen = _get_seen(set(state.keys()), now, obs)
        records = {rid: ZoneRecord.from_dict(z) for rid, z in state.items()}
        current = {rid: _expire_zone(rec, rid, now, seen) for rid, rec in records.items()}
        return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "expired", "tokens": {}}

    elif op_type == "request":
        for key in ("holder", "resources", "direction", "now", "observations", "lease_ticks"):
            if key not in op:
                raise ValueError(f"missing {key}")
        holder = op["holder"]
        if not isinstance(holder, str):
            raise ValueError("holder must be str")
        lease_ticks = op["lease_ticks"]
        if isinstance(lease_ticks, bool) or not isinstance(lease_ticks, int) or lease_ticks < 1:
            raise ValueError("lease_ticks must be int >= 1, not bool")
        resources = op["resources"]
        if not isinstance(resources, (list, tuple)) or len(resources) == 0:
            raise ValueError("resources must be non-empty sequence")
        if len(resources) != len(set(resources)):
            raise ValueError("resources must be unique")
        for rid in resources:
            if not isinstance(rid, str) or rid not in state:
                raise ValueError(f"resource {rid} invalid")
        direction = op["direction"]
        if direction not in ("forward", "reverse"):
            raise ValueError("invalid direction")
        directions = op.get("directions")
        if directions is not None:
            if not isinstance(directions, dict) or set(directions.keys()) != set(resources):
                raise ValueError("invalid directions")
            for d in directions.values():
                if d not in ("forward", "reverse"):
                    raise ValueError("invalid dir value")

        now = op["now"]
        obs = op["observations"]
        _validate_o2(state, now, obs)

        seen = _get_seen(set(state.keys()), now, obs)
        records = {rid: ZoneRecord.from_dict(z) for rid, z in state.items()}
        current = {rid: _expire_zone(rec, rid, now, seen) for rid, rec in records.items()}

        req_set = set(resources)
        owned = {rid for rid, rec in current.items() if rec.holder == holder}

        if any(current[rid].fault for rid in resources):
            return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "fault_occupied", "tokens": {}}
        if len(owned) > 0 and owned != req_set:
            return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "must_release", "tokens": {}}
        if any(current[rid].holder is not None and current[rid].holder != holder for rid in resources):
            return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "held", "tokens": {}}
        if len(owned) > 0:
            for rid in resources:
                req_dir = directions[rid] if directions else direction
                if current[rid].direction != req_dir:
                    return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "direction_conflict", "tokens": {}}
        for rid in sorted(resources):
            occ = seen.get(rid)
            if occ is None:
                return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "occupancy_unknown", "tokens": {}}
            if len(occ) > 0 and (len(owned) == 0 or occ != (holder,)):
                return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "occupied", "tokens": {}}

        if len(owned) > 0:
            tokens = {rid: current[rid].token for rid in sorted(resources)}
            return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": True, "reason": "already_held", "tokens": tokens}

        new_records = dict(current)
        tokens = {}
        for rid in sorted(resources):
            rec = new_records[rid]
            new_records[rid] = ZoneRecord(
                holder=holder,
                token=rec.token + 1,
                expires=now + lease_ticks,
                observed=now,
                direction=(directions[rid] if directions else direction),
                fault=False,
            )
            tokens[rid] = new_records[rid].token

        return {rid: rec.to_dict() for rid, rec in new_records.items()}, {"granted": True, "reason": "granted", "tokens": tokens}

    elif op_type == "release":
        for key in ("holder", "tokens", "now", "observations"):
            if key not in op:
                raise ValueError(f"missing {key}")
        holder = op["holder"]
        if not isinstance(holder, str):
            raise ValueError("holder must be str")
        tokens = op["tokens"]
        if not isinstance(tokens, dict) or len(tokens) == 0:
            raise ValueError("tokens must be non-empty dict")
        for rid, tok in tokens.items():
            if rid not in state or isinstance(tok, bool) or not isinstance(tok, int):
                raise ValueError("invalid token")

        now = op["now"]
        obs = op["observations"]
        _validate_o2(state, now, obs)

        seen = _get_seen(set(state.keys()), now, obs)
        records = {rid: ZoneRecord.from_dict(z) for rid, z in state.items()}
        current = {rid: _expire_zone(rec, rid, now, seen) for rid, rec in records.items()}

        owned = {rid for rid, rec in current.items() if rec.holder == holder}
        if len(owned) > 0 and set(tokens.keys()) != owned:
            return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "must_release", "tokens": {}}

        for rid, tok in tokens.items():
            rec = current[rid]
            if not (rec.holder == holder and rec.token == tok and rec.expires is not None and now < rec.expires):
                return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "stale", "tokens": {}}

        for rid in sorted(tokens.keys()):
            occ = seen.get(rid)
            if occ is None:
                return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "occupancy_unknown", "tokens": {}}
            if len(occ) > 0:
                return {rid: rec.to_dict() for rid, rec in current.items()}, {"granted": False, "reason": "occupied", "tokens": {}}

        new_records = dict(current)
        for rid in sorted(tokens.keys()):
            rec = new_records[rid]
            new_records[rid] = ZoneRecord(
                holder=None,
                token=rec.token,
                expires=None,
                observed=now,
                direction=None,
                fault=False,
            )

        return {rid: rec.to_dict() for rid, rec in new_records.items()}, {"granted": True, "reason": "released", "tokens": {}}
    else:
        raise ValueError("invalid op")

