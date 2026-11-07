"""Alternative implementation 2: Pipeline and stage-based architecture."""

from __future__ import annotations

import math
from typing import Any

PRIORITIES = (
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
)

ORDER = {p: i for i, p in enumerate(PRIORITIES)}


class ArbitrationContext:
    def __init__(
        self,
        speed: float,
        turn: float,
        robot: dict[str, Any],
        limits: list[tuple[float, str]],
    ) -> None:
        self.raw_speed = speed
        self.raw_turn = turn
        self.robot = robot
        self.raw_limits = limits

        self.kinematics: str = ""
        self.max_speed: float = 0.0
        self.max_angular: float = 0.0
        self.max_steer: float = 0.0

        self.sanitized_limits: list[tuple[float, str]] = []
        self.class_limits: list[tuple[float, str]] = []
        self.omega_ratio: float = 1.0

        self.speed: float = 0.0
        self.turn: float = 0.0
        self.mag: float = 0.0
        self.allowed: float = 0.0
        self.scale: float = 1.0

        self.bindings: list[tuple[float, str]] = []
        self.out_speed: float = 0.0
        self.out_turn: float = 0.0
        self.binding_name: str = "REQUEST"
        self.reasons: list[str] = []

    def validate_and_prepare(self) -> bool:
        if not isinstance(self.robot, dict):
            raise ValueError("robot configuration missing")

        k = self.robot.get("kinematics")
        if k not in ("differential", "bicycle"):
            raise ValueError(f"Invalid kinematics: {k}")
        self.kinematics = k

        ms = self.robot.get("max_speed")
        if (
            ms is None
            or isinstance(ms, bool)
            or not isinstance(ms, (int, float))
            or not math.isfinite(ms)
            or ms <= 0.0
        ):
            raise ValueError("Invalid max_speed")
        self.max_speed = float(ms)

        if self.kinematics == "differential":
            ma = self.robot.get("max_angular_speed")
            if (
                ma is None
                or isinstance(ma, bool)
                or not isinstance(ma, (int, float))
                or not math.isfinite(ma)
                or ma <= 0.0
            ):
                raise ValueError("Invalid max_angular_speed")
            self.max_angular = float(ma)
        else:
            mst = self.robot.get("max_steer")
            if (
                mst is None
                or isinstance(mst, bool)
                or not isinstance(mst, (int, float))
                or not math.isfinite(mst)
                or mst <= 0.0
            ):
                raise ValueError("Invalid max_steer")
            self.max_steer = float(mst)

        if isinstance(self.raw_speed, bool) or not isinstance(self.raw_speed, (int, float)):
            raise ValueError("Invalid speed type")
        if isinstance(self.raw_turn, bool) or not isinstance(self.raw_turn, (int, float)):
            raise ValueError("Invalid turn type")

        for c, r in self.raw_limits:
            if isinstance(c, bool) or not isinstance(c, (int, float)):
                raise ValueError("Invalid cap type")
            if r not in ORDER:
                raise ValueError(f"Unrecognized priority reason: {r}")

        if not math.isfinite(self.raw_speed) or not math.isfinite(self.raw_turn):
            self.out_speed = 0.0
            self.out_turn = 0.0
            self.binding_name = "INPUT_MISSING"
            self.reasons = ["INPUT_MISSING"]
            return False

        self.speed = float(self.raw_speed)
        self.turn = float(self.raw_turn)
        self.mag = abs(self.speed)
        return True

    def sanitize_caps(self) -> None:
        res: list[tuple[float, str]] = []
        for c, r in self.raw_limits:
            if not math.isfinite(c) or c < 0.0:
                res.append((0.0, "INPUT_MISSING"))
            else:
                res.append((float(c), r))
        self.sanitized_limits = res

    def compute_class_limits(self) -> None:
        if self.mag > self.max_speed:
            self.class_limits.append((self.max_speed, "CLASS_MAX"))

        if self.kinematics == "differential":
            turn_mag = abs(self.turn)
            if turn_mag > self.max_angular:
                self.omega_ratio = self.max_angular / turn_mag
                self.class_limits.append((self.mag * self.omega_ratio, "CLASS_MAX"))
            else:
                self.omega_ratio = 1.0
        else:
            turn_mag = abs(self.turn)
            if turn_mag > self.max_steer:
                self.class_limits.append((self.mag, "CLASS_MAX"))
            self.omega_ratio = 1.0

    def compute_scaling(self) -> None:
        caps = [self.max_speed] + [c for c, _ in self.sanitized_limits]
        self.allowed = min(caps)

        if self.mag > 0.0:
            self.scale = min(1.0, self.allowed / self.mag)
        else:
            self.scale = 0.0 if (self.allowed <= 0.0 and self.turn != 0.0) else 1.0

    def collect_bindings(self) -> None:
        for c, r in self.sanitized_limits:
            if c < self.mag or (self.mag == 0.0 and c <= 0.0 and self.turn != 0.0):
                self.bindings.append((c, r))
        self.bindings.extend(self.class_limits)

    def dispatch_commands(self) -> None:
        if self.kinematics == "differential":
            total_factor = min(self.scale, self.omega_ratio)
            self.out_speed = self.speed * total_factor
            self.out_turn = self.turn * total_factor
        else:
            self.out_speed = self.speed * self.scale
            self.out_turn = max(-self.max_steer, min(self.turn, self.max_steer))

    def resolve_diagnostics(self) -> None:
        if not self.bindings:
            self.binding_name = "REQUEST"
            self.reasons = []
            return

        min_cap = min(pair[0] for pair in self.bindings)
        winner = min(
            (pair for pair in self.bindings if pair[0] <= min_cap + 1e-12),
            key=lambda pair: ORDER[pair[1]],
        )
        self.binding_name = winner[1]
        unique = set(r for _, r in self.bindings)
        self.reasons = sorted(unique, key=lambda r: ORDER[r])


def arbitrate(
    speed: float,
    turn: float,
    robot: dict[str, Any],
    limits: list[tuple[float, str]],
) -> dict[str, Any]:
    """Execute pipeline arbitration."""
    ctx = ArbitrationContext(speed, turn, robot, limits)
    if not ctx.validate_and_prepare():
        return {
            "speed": ctx.out_speed,
            "turn": ctx.out_turn,
            "binding": ctx.binding_name,
            "reasons": ctx.reasons,
        }

    ctx.sanitize_caps()
    ctx.compute_class_limits()
    ctx.compute_scaling()
    ctx.collect_bindings()
    ctx.dispatch_commands()
    ctx.resolve_diagnostics()

    return {
        "speed": ctx.out_speed,
        "turn": ctx.out_turn,
        "binding": ctx.binding_name,
        "reasons": ctx.reasons,
    }
