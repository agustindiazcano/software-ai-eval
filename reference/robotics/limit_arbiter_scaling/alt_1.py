"""Alternative implementation 1: Functional and immutable architecture."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

PRIORITY = [
    "ESTOP",
    "INPUT_MISSING",
    "SCAN_INVALID",
    "WATCHDOG",
    "GEOFENCE",
    "ENVELOPE",
    "OCCLUSION",
    "CPA",
    "ADVISOR",
    "CLASS_MAX",
    "REQUEST",
]

PRIORITY_MAP = {name: index for index, name in enumerate(PRIORITY)}


@dataclass(frozen=True)
class RobotConfig:
    kinematics: str
    max_speed: float
    max_angular_speed: float | None = None
    max_steer: float | None = None


@dataclass(frozen=True)
class LimitEntry:
    cap: float
    reason: str


def _validate_robot(robot: dict[str, Any]) -> RobotConfig:
    if not isinstance(robot, dict):
        raise ValueError("robot must be a dictionary")

    kinematics = robot.get("kinematics")
    if kinematics not in ("differential", "bicycle"):
        raise ValueError(f"Unsupported kinematics: {kinematics}")

    max_speed = robot.get("max_speed")
    if (
        max_speed is None
        or isinstance(max_speed, bool)
        or not isinstance(max_speed, (int, float))
        or not math.isfinite(max_speed)
        or max_speed <= 0.0
    ):
        raise ValueError("Invalid max_speed")

    if kinematics == "differential":
        max_omega = robot.get("max_angular_speed")
        if (
            max_omega is None
            or isinstance(max_omega, bool)
            or not isinstance(max_omega, (int, float))
            or not math.isfinite(max_omega)
            or max_omega <= 0.0
        ):
            raise ValueError("Invalid max_angular_speed")
        return RobotConfig(
            kinematics=kinematics,
            max_speed=float(max_speed),
            max_angular_speed=float(max_omega),
        )

    max_steer = robot.get("max_steer")
    if (
        max_steer is None
        or isinstance(max_steer, bool)
        or not isinstance(max_steer, (int, float))
        or not math.isfinite(max_steer)
        or max_steer <= 0.0
    ):
        raise ValueError("Invalid max_steer")
    return RobotConfig(
        kinematics=kinematics,
        max_speed=float(max_speed),
        max_steer=float(max_steer),
    )


def _sanitize_limit(entry: tuple[float, str]) -> LimitEntry:
    cap, reason = entry
    if isinstance(cap, bool) or not isinstance(cap, (int, float)):
        raise ValueError("cap must be numeric, not bool")
    if reason not in PRIORITY_MAP:
        raise ValueError(f"Unknown reason: {reason}")
    if not math.isfinite(cap) or cap < 0.0:
        return LimitEntry(cap=0.0, reason="INPUT_MISSING")
    return LimitEntry(cap=float(cap), reason=reason)


def arbitrate(
    speed: float,
    turn: float,
    robot: dict[str, Any],
    limits: list[tuple[float, str]],
) -> dict[str, Any]:
    """Execute functional arbitration."""
    cfg = _validate_robot(robot)
    if isinstance(speed, bool) or not isinstance(speed, (int, float)):
        raise ValueError("speed must be numeric, not bool")
    if isinstance(turn, bool) or not isinstance(turn, (int, float)):
        raise ValueError("turn must be numeric, not bool")
    checked_limits = tuple(_sanitize_limit(item) for item in limits)

    if not math.isfinite(speed) or not math.isfinite(turn):
        return {
            "speed": 0.0,
            "turn": 0.0,
            "binding": "INPUT_MISSING",
            "reasons": ["INPUT_MISSING"],
        }

    speed_val = float(speed)
    turn_val = float(turn)
    mag = abs(speed_val)

    class_hits: list[LimitEntry] = []
    omega_factor = 1.0

    if mag > cfg.max_speed:
        class_hits.append(LimitEntry(cap=cfg.max_speed, reason="CLASS_MAX"))

    if cfg.kinematics == "differential":
        assert cfg.max_angular_speed is not None
        abs_turn = abs(turn_val)
        if abs_turn > cfg.max_angular_speed:
            omega_factor = cfg.max_angular_speed / abs_turn
            class_hits.append(LimitEntry(cap=mag * omega_factor, reason="CLASS_MAX"))
    else:
        assert cfg.max_steer is not None
        abs_turn = abs(turn_val)
        if abs_turn > cfg.max_steer:
            class_hits.append(LimitEntry(cap=mag, reason="CLASS_MAX"))

    allowed = min([cfg.max_speed] + [lim.cap for lim in checked_limits])

    if mag > 0.0:
        scale = min(1.0, allowed / mag)
    else:
        scale = 0.0 if (allowed <= 0.0 and turn_val != 0.0) else 1.0

    binding_entries: list[LimitEntry] = [
        lim
        for lim in checked_limits
        if (lim.cap < mag) or (mag == 0.0 and lim.cap <= 0.0 and turn_val != 0.0)
    ]
    binding_entries.extend(class_hits)

    if cfg.kinematics == "differential":
        factor = min(scale, omega_factor)
        out_speed = speed_val * factor
        out_turn = turn_val * factor
    else:
        assert cfg.max_steer is not None
        out_speed = speed_val * scale
        out_turn = max(-cfg.max_steer, min(turn_val, cfg.max_steer))

    if not binding_entries:
        binding_reason = "REQUEST"
        reasons_list: list[str] = []
    else:
        min_cap = min(item.cap for item in binding_entries)
        best = min(
            (item for item in binding_entries if item.cap <= min_cap + 1e-12),
            key=lambda item: PRIORITY_MAP[item.reason],
        )
        binding_reason = best.reason
        distinct = {item.reason for item in binding_entries}
        reasons_list = sorted(distinct, key=lambda r: PRIORITY_MAP[r])

    return {
        "speed": out_speed,
        "turn": out_turn,
        "binding": binding_reason,
        "reasons": reasons_list,
    }
