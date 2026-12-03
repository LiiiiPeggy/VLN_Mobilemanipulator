"""Lightweight NavigationGoal (SE2 chassis + optional future SE3 camera).

################################
VLN adapt: unify observation-oriented goals for Hybrid A* scheme C.
- ROS planar: XY, yaw about Z
- Habitat planar: XZ, yaw about Y (forward = (sin yaw, cos yaw) in xz)
camera_target_pose is reserved; no whole-body SE3 planner in this module.
################################
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional, Sequence, Tuple


def wrap_pi(a: float) -> float:
    return (float(a) + math.pi) % (2.0 * math.pi) - math.pi


def hab_to_ros_xy(hx: float, hz: float) -> Tuple[float, float]:
    return (-float(hz), -float(hx))


def ros_to_hab_xz(rx: float, ry: float) -> Tuple[float, float]:
    return (-float(ry), -float(rx))


def hab_yaw_to_ros_yaw(hab_yaw: float) -> float:
    # ################################
    # Habitat yaw (about Y) → ROS yaw (about Z) under Ry(-90)*Rx(-90) planar map.
    # Consistent with hab_to_ros XY: forward (sin,cos)_xz maps to ROS atan2.
    # ################################
    fx, fz = math.sin(hab_yaw), math.cos(hab_yaw)
    rx, ry = hab_to_ros_xy(fx, fz)
    return math.atan2(ry, rx)


def ros_yaw_to_hab_yaw(ros_yaw: float) -> float:
    fx_ros, fy_ros = math.cos(ros_yaw), math.sin(ros_yaw)
    # inverse of hab_to_ros on a unit forward tip
    hx, hz = ros_to_hab_xz(fx_ros, fy_ros)
    return math.atan2(hx, hz)


def yaw_from_hab_points(
    from_xz: Sequence[float], to_xz: Sequence[float]
) -> Optional[float]:
    dx = float(to_xz[0]) - float(from_xz[0])
    dz = float(to_xz[1]) - float(from_xz[1])
    if math.hypot(dx, dz) < 1e-4:
        return None
    return math.atan2(dx, dz)


def yaw_face_look_at_hab(
    goal_xz: Sequence[float], look_at_xz: Sequence[float]
) -> Optional[float]:
    """Chassis yaw so Habitat forward points from goal toward look_at."""
    return yaw_from_hab_points(goal_xz, look_at_xz)


# ################################
# Default terminal yaw tolerance (~20°); discrete TURN ~30°.
# ################################
DEFAULT_GOAL_YAW_TOL_RAD = math.radians(20.0)


@dataclass
class NavigationGoal:
    goal_id: str
    goal_type: str = "path"  # frontier|object|recovery|path|mid
    frame_id: str = "map"
    # Habitat planar target (x,z) and yaw about Y
    position_hab: Tuple[float, float] = (0.0, 0.0)
    yaw_hab: Optional[float] = None
    yaw_required: bool = False
    look_at_hab: Optional[Tuple[float, float]] = None
    # Reserved future SE3 camera target (Habitat optical), unused online.
    camera_target_pose: Optional[Dict[str, Any]] = None
    goal_tol_m: float = 0.45
    goal_yaw_tol_rad: float = DEFAULT_GOAL_YAW_TOL_RAD
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def position_ros(self) -> Tuple[float, float]:
        return hab_to_ros_xy(self.position_hab[0], self.position_hab[1])

    @property
    def yaw_ros(self) -> Optional[float]:
        if self.yaw_hab is None:
            return None
        return hab_yaw_to_ros_yaw(float(self.yaw_hab))

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["position_ros"] = list(self.position_ros)
        d["yaw_ros"] = self.yaw_ros
        return d

    def pose_errors(
        self, x: float, z: float, yaw: float
    ) -> Dict[str, Any]:
        pos_err = math.hypot(float(x) - self.position_hab[0], float(z) - self.position_hab[1])
        position_ok = pos_err <= float(self.goal_tol_m)
        yaw_err = None
        yaw_ok = True
        if self.yaw_required and self.yaw_hab is not None:
            yaw_err = abs(wrap_pi(float(yaw) - float(self.yaw_hab)))
            yaw_ok = yaw_err <= float(self.goal_yaw_tol_rad)
        elif self.yaw_hab is not None:
            yaw_err = abs(wrap_pi(float(yaw) - float(self.yaw_hab)))
        observation_ok = bool(position_ok and yaw_ok)
        return {
            "position_error_m": pos_err,
            "yaw_error_rad": yaw_err,
            "yaw_error_deg": None if yaw_err is None else math.degrees(yaw_err),
            "position_reached": bool(position_ok),
            "orientation_reached": bool(yaw_ok),
            "observation_pose_reached": observation_ok,
        }


def navigation_goal_from_path_hab(
    path_hab: Sequence[Sequence[float]],
    *,
    goal_type: str = "path",
    goal_id: Optional[str] = None,
    yaw_required: bool = False,
    goal_tol_m: float = 0.45,
    look_extend_m: float = 0.6,
    reference_yaw_hab: Optional[float] = None,
) -> Optional[NavigationGoal]:
    """Build chassis goal from Habitat path samples (xz).

    ################################
    VLN adapt: ordinary path / recovery goals keep a *reference* yaw
    (ApexNav-like face-best_step) but default yaw_required=False so Hybrid
    does not hard-constrain terminal heading on every waypoint.
    ################################
    """
    path = [(float(p[0]), float(p[1])) for p in path_hab if len(p) >= 2]
    if not path:
        return None
    goal_xz = path[-1]
    yaw = reference_yaw_hab
    look_at = None
    if len(path) >= 2:
        # Prefer first segment as local best_step heading (matches ApexNav target_yaw).
        if yaw is None:
            yaw = yaw_from_hab_points(path[0], path[1])
        look_at = (float(path[1][0]), float(path[1][1]))
        if look_at is None and yaw is not None:
            dx = path[-1][0] - path[-2][0]
            dz = path[-1][1] - path[-2][1]
            n = math.hypot(dx, dz) or 1.0
            look_at = (
                goal_xz[0] + look_extend_m * dx / n,
                goal_xz[1] + look_extend_m * dz / n,
            )
    gid = goal_id or f"{goal_type}:{goal_xz[0]:.2f},{goal_xz[1]:.2f},{yaw if yaw is not None else 'ny'}"
    return NavigationGoal(
        goal_id=gid,
        goal_type=goal_type,
        position_hab=(goal_xz[0], goal_xz[1]),
        yaw_hab=yaw,
        yaw_required=bool(yaw_required and yaw is not None),
        look_at_hab=look_at,
        goal_tol_m=float(goal_tol_m),
    )


def navigation_goal_from_ros_path(
    path_ros: Sequence[Sequence[float]],
    *,
    goal_type: str = "path",
    yaw_required: bool = False,
    goal_tol_m: float = 0.45,
) -> Optional[NavigationGoal]:
    path_hab = [ros_to_hab_xz(float(p[0]), float(p[1])) for p in path_ros if len(p) >= 2]
    return navigation_goal_from_path_hab(
        path_hab,
        goal_type=goal_type,
        yaw_required=yaw_required,
        goal_tol_m=goal_tol_m,
    )
