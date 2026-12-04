"""Path-guided reverse (scheme B) and PPO-primitive Hybrid A* (scheme C).

################################
Adapter-only. Does not change ApexNav A*/Frontier/STOP definitions.
Scheme A = off. Planning collision uses online /grid_map clouds only;
Habitat probe may gate execution candidates (scheme B/C commit).
KinoAstar in-tree uses Dubins + non-negative arcs (car model) — unsuitable
for Ranger in-place turn + PPO primitives; scheme C is a small state lattice.
################################
"""

from __future__ import annotations

import heapq
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .navigation_goal import (
    DEFAULT_GOAL_YAW_TOL_RAD,
    NavigationGoal,
    navigation_goal_from_path_hab,
    wrap_pi as ng_wrap_pi,
)
from .ranger_footprint import CHASSIS_HALF_L, CHASSIS_HALF_W, oriented_rect_corners
from .robot_scale import footprint_at_scale

# ################################
# Modes (env / CLI). Default A preserves formal nav config.
# ################################
MODE_A = "A"
MODE_B = "B"
MODE_C = "C"
MODES = (MODE_A, MODE_B, MODE_C)

ACTION_STOP = 0
ACTION_MOVE_FORWARD = 1
ACTION_TURN_LEFT = 2
ACTION_TURN_RIGHT = 3
ACTION_TURN_DOWN = 4  # LOOK down (ApexNav)
ACTION_TURN_UP = 5  # LOOK up (ApexNav)
ACTION_MOVE_BACKWARD = 6  # adapter-only; never published by ApexNav FSM

ACTION_NAME = {
    ACTION_STOP: "STOP",
    ACTION_MOVE_FORWARD: "MOVE_FORWARD",
    ACTION_TURN_LEFT: "TURN_LEFT",
    ACTION_TURN_RIGHT: "TURN_RIGHT",
    ACTION_TURN_DOWN: "TURN_DOWN",
    ACTION_TURN_UP: "TURN_UP",
    ACTION_MOVE_BACKWARD: "MOVE_BACKWARD",
}
LOOK_ACTIONS = frozenset({ACTION_TURN_DOWN, ACTION_TURN_UP})

SEG_BY_ACTION = {
    ACTION_MOVE_FORWARD: "move_forward",
    ACTION_TURN_LEFT: "turn_left",
    ACTION_TURN_RIGHT: "turn_right",
    ACTION_MOVE_BACKWARD: "move_backward",
}


def wrap_pi(a: float) -> float:
    return (float(a) + math.pi) % (2.0 * math.pi) - math.pi


def hab_to_ros(hx: float, hz: float) -> Tuple[float, float]:
    return (-float(hz), -float(hx))


def ros_to_hab(rx: float, ry: float) -> Tuple[float, float]:
    return (-float(ry), -float(rx))


def body_rel_hab(
    hx: float, hz: float, yaw: float, px: float, pz: float
) -> Tuple[float, float, float]:
    """Body-frame (forward, left, bearing) of Habitat (px,pz) vs pose."""
    dx, dz = float(px) - float(hx), float(pz) - float(hz)
    s, c = math.sin(yaw), math.cos(yaw)
    df = dx * s + dz * c
    dl = -dx * c + dz * s
    return df, dl, math.atan2(dl, df)


def apply_body_delta(
    x: float, z: float, yaw: float, d_forward: float, d_left: float, d_yaw: float
) -> Tuple[float, float, float]:
    nx = float(x + d_forward * math.sin(yaw) - d_left * math.cos(yaw))
    nz = float(z + d_forward * math.cos(yaw) + d_left * math.sin(yaw))
    nyaw = float(yaw + d_yaw)
    return nx, nz, nyaw


def path_geometry(
    hx: float,
    hz: float,
    yaw: float,
    selected_path_ros: Sequence[Sequence[float]],
    selected_goal_ros: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """Analyze native A* path relative to current Habitat pose."""
    path_hab = [ros_to_hab(float(p[0]), float(p[1])) for p in selected_path_ros if len(p) >= 2]
    look = None
    if len(path_hab) >= 2:
        look = path_hab[1]
    elif path_hab:
        look = path_hab[0]
    goal = None
    if selected_goal_ros is not None and len(selected_goal_ros) >= 2:
        goal = ros_to_hab(float(selected_goal_ros[0]), float(selected_goal_ros[1]))
    elif path_hab:
        goal = path_hab[-1]

    behind = 0
    for ph in path_hab:
        df, _, _ = body_rel_hab(hx, hz, yaw, ph[0], ph[1])
        if df < -0.05:
            behind += 1
    n = max(len(path_hab), 1)
    look_df = look_dl = look_br = None
    if look is not None:
        look_df, look_dl, look_br = body_rel_hab(hx, hz, yaw, look[0], look[1])
    goal_df = goal_dl = goal_br = None
    if goal is not None:
        goal_df, goal_dl, goal_br = body_rel_hab(hx, hz, yaw, goal[0], goal[1])

    path_behind = (behind / float(n)) >= 0.5 or (
        look_df is not None and look_df < 0.05 and abs(look_br or 0.0) > math.radians(70)
    )
    # ################################
    # VLN adapt: NavigationGoal with ApexNav-like *reference* yaw
    # (face best_step / path[1] from current). Ordinary path: yaw_required=False
    # so Hybrid does not force terminal heading on every goal.
    # ################################
    nav_goal = None
    if path_hab:
        ref_yaw = None
        if look is not None:
            ref_yaw = math.atan2(float(look[0]) - float(hx), float(look[1]) - float(hz))
        nav_goal = navigation_goal_from_path_hab(
            path_hab,
            goal_type="path",
            yaw_required=False,
            goal_tol_m=0.45,
            reference_yaw_hab=ref_yaw,
        )
        if goal is not None and nav_goal is not None:
            nav_goal.position_hab = (float(goal[0]), float(goal[1]))
        if nav_goal is not None and ref_yaw is not None:
            nav_goal.yaw_hab = float(ref_yaw)
            nav_goal.yaw_required = False
    return {
        "n_path": len(path_hab),
        "behind_count": behind,
        "behind_frac": behind / float(n),
        "path_behind": bool(path_behind),
        "look_hab": look,
        "goal_hab": goal,
        "look_df": look_df,
        "look_dl": look_dl,
        "look_bearing_rad": look_br,
        "goal_df": goal_df,
        "goal_dl": goal_dl,
        "goal_bearing_rad": goal_br,
        "nav_goal": nav_goal.to_dict() if nav_goal is not None else None,
        "nav_goal_obj": nav_goal,
    }


@dataclass
class OnlineOccMap:
    """Occupancy samples from ApexNav /grid_map PointCloud2 (ROS planar)."""

    occ_ros: np.ndarray  # (N,2)
    inflate_ros: np.ndarray
    free_ros: np.ndarray
    robot_scale: float = 0.7
    clearance_m: float = 0.05

    @classmethod
    def from_map_listener(cls, map_listener: Any, robot_scale: float = 0.7) -> "OnlineOccMap":
        from .map_listener import _cloud_xy

        clouds = getattr(map_listener, "clouds", {}) or {}

        def _xy(key: str) -> np.ndarray:
            msg = clouds.get(key)
            if msg is None:
                return np.zeros((0, 2), dtype=np.float64)
            try:
                arr = _cloud_xy(msg)
            except Exception:
                return np.zeros((0, 2), dtype=np.float64)
            if arr is None or len(arr) == 0:
                return np.zeros((0, 2), dtype=np.float64)
            return np.asarray(arr[:, :2], dtype=np.float64)

        return cls(
            occ_ros=_xy("occupied"),
            inflate_ros=_xy("occupied_inflate"),
            free_ros=_xy("free"),
            robot_scale=float(robot_scale),
        )

    def has_data(self) -> bool:
        return int(self.occ_ros.shape[0]) + int(self.inflate_ros.shape[0]) > 0

    def _half(self) -> Tuple[float, float]:
        fp = footprint_at_scale(self.robot_scale)
        return float(fp["chassis_half_length_m"]), float(fp["chassis_half_width_m"])

    def footprint_clear_hab(self, x: float, z: float, yaw: float) -> bool:
        """True if oriented chassis corners are away from online occupied(+inflate)."""
        if not self.has_data():
            # ################################
            # No online map yet: do not invent free space; defer to exec probe.
            # ################################
            return True
        half_l, half_w = self._half()
        corners = oriented_rect_corners(x, z, yaw, half_l=half_l, half_w=half_w)
        # also center + rear/front mid
        samples = [hab_to_ros(float(x), float(z))]
        for cx, cz in corners:
            samples.append(hab_to_ros(float(cx), float(cz)))
        obs = self.inflate_ros if self.inflate_ros.shape[0] else self.occ_ros
        if obs.shape[0] == 0:
            return True
        pts = np.asarray(samples, dtype=np.float64)
        # brute min dist (N small)
        d2 = ((pts[:, None, :] - obs[None, :, :]) ** 2).sum(axis=2)
        min_d = float(np.sqrt(d2.min()))
        return min_d >= float(self.clearance_m)


@dataclass
class ReversePlannerState:
    mode: str = MODE_A
    n_reverse_actions: int = 0
    sum_reverse_m: float = 0.0
    n_gear_switches: int = 0
    n_hybrid_calls: int = 0
    n_hybrid_fail: int = 0
    n_path_guided_reverse: int = 0
    n_recovery_oscillation: int = 0
    last_gear: str = "forward"  # forward|reverse
    consec_reverse: int = 0
    max_reverse_actions: int = 8
    max_sum_reverse_m: float = 1.6
    max_consec_reverse: int = 3
    blocked_turn_streak: int = 0
    last_turn_blocked: bool = False
    pending_hybrid_actions: List[int] = field(default_factory=list)
    # ################################
    # VLN adapt: bind hybrid queue to NavigationGoal identity / pose.
    # ################################
    pending_goal_id: Optional[str] = None
    pending_goal_xy: Optional[Tuple[float, float]] = None
    pending_goal_yaw: Optional[float] = None
    planner_paths_log: List[Dict[str, Any]] = field(default_factory=list)

    def can_reverse(self) -> bool:
        return (
            self.n_reverse_actions < self.max_reverse_actions
            and self.sum_reverse_m < self.max_sum_reverse_m
            and self.consec_reverse < self.max_consec_reverse
        )


def segment_delta(seg: Optional[dict]) -> Tuple[float, float, float]:
    if not seg:
        return 0.0, 0.0, 0.0
    d = seg.get("delta_final") or {}
    return (
        float(d.get("d_forward", 0.0)),
        float(d.get("d_left", 0.0)),
        float(d.get("d_yaw", 0.0)),
    )


def predict_pose_after(
    x: float, z: float, yaw: float, action: int, segments: Dict[str, dict]
) -> Tuple[float, float, float]:
    name = SEG_BY_ACTION.get(action)
    df, dl, dy = segment_delta(segments.get(name or "", {}))
    if name == "move_backward" and abs(df) < 1e-6:
        # missing calibrated reverse — refuse prediction
        return x, z, yaw
    return apply_body_delta(x, z, yaw, df, dl, dy)


# ################################
# Scheme B: path-guided reverse decision
# ################################


def scheme_b_should_reverse(
    *,
    state: ReversePlannerState,
    requested_action: int,
    path_geom: Dict[str, Any],
    blocked_turn_streak: int,
    min_blocked_turns: int = 2,
) -> Tuple[bool, str]:
    if state.mode != MODE_B:
        return False, "mode_not_B"
    if not state.can_reverse():
        return False, "reverse_budget_exhausted"
    if ACTION_MOVE_BACKWARD not in (
        ACTION_MOVE_BACKWARD,
    ):
        pass
    turn = requested_action in (ACTION_TURN_LEFT, ACTION_TURN_RIGHT)
    behind = bool(path_geom.get("path_behind"))
    look_df = path_geom.get("look_df")
    if turn and blocked_turn_streak >= min_blocked_turns and behind:
        return True, "blocked_turn_and_path_behind"
    if turn and blocked_turn_streak >= (min_blocked_turns + 1):
        # even without clear behind flag, repeated unexecutable turns near wall
        if look_df is not None and look_df < 0.15:
            return True, "repeated_blocked_turn_near_side_target"
    if behind and requested_action == ACTION_MOVE_FORWARD and blocked_turn_streak >= 1:
        return True, "forward_while_path_behind_after_block"
    return False, "no_trigger"


def scheme_b_decide(
    *,
    state: ReversePlannerState,
    x: float,
    z: float,
    yaw: float,
    requested_action: int,
    path_geom: Dict[str, Any],
    segments: Dict[str, dict],
    occ: Optional[OnlineOccMap],
    blocked_turn_streak: int,
) -> Optional[Dict[str, Any]]:
    # ################################
    # VLN adapt: never override planner STOP.
    # ################################
    if int(requested_action) == ACTION_STOP:
        return {
            "override_action": None,
            "accepted": False,
            "reason": "respect_planner_stop",
        }
    ok, reason = scheme_b_should_reverse(
        state=state,
        requested_action=requested_action,
        path_geom=path_geom,
        blocked_turn_streak=blocked_turn_streak,
    )
    if not ok:
        return None
    if "move_backward" not in segments:
        return {
            "override_action": None,
            "accepted": False,
            "reason": "missing_move_backward_segment",
            "trigger": reason,
        }
    nx, nz, nyaw = predict_pose_after(x, z, yaw, ACTION_MOVE_BACKWARD, segments)
    # progress: after reverse, local look should become less extreme or goal closer in body-x
    look = path_geom.get("look_hab")
    progress = True
    if look is not None:
        df0 = path_geom.get("look_df") or 0.0
        df1, _, _ = body_rel_hab(nx, nz, nyaw, look[0], look[1])
        # backing away from wall toward path usually increases |path alignment| or reduces
        # absolute side bearing magnitude — accept if look_df increases (less behind)
        # or distance to look decreases.
        dist0 = math.hypot((look[0] - x), (look[1] - z))
        dist1 = math.hypot((look[0] - nx), (look[1] - nz))
        progress = (df1 > df0 - 0.02) or (dist1 + 0.02 < dist0)
    map_ok = True
    if occ is not None and occ.has_data():
        map_ok = occ.footprint_clear_hab(nx, nz, nyaw)
    if not map_ok or not progress:
        return {
            "override_action": None,
            "accepted": False,
            "reason": "unsafe_or_no_progress",
            "trigger": reason,
            "map_ok": map_ok,
            "progress": progress,
            "pred_pose": {"x": nx, "z": nz, "yaw": nyaw},
        }
    return {
        "override_action": ACTION_MOVE_BACKWARD,
        "accepted": True,
        "reason": "path_guided_reverse",
        "trigger": reason,
        "pred_pose": {"x": nx, "z": nz, "yaw": nyaw},
        "path_geom": {
            k: path_geom[k]
            for k in (
                "path_behind",
                "behind_frac",
                "look_df",
                "look_dl",
                "goal_df",
            )
            if k in path_geom
        },
    }


# ################################
# Scheme C: PPO-primitive Hybrid A* / state lattice
# ################################


@dataclass(order=True)
class _HQ:
    f: float
    idx: int


def hybrid_astar_ppo(
    *,
    start: Tuple[float, float, float],
    goal_xy: Tuple[float, float],
    segments: Dict[str, dict],
    occ: Optional[OnlineOccMap],
    max_expansions: int = 400,
    xy_res: float = 0.15,
    yaw_res: float = math.radians(30),
    reverse_cost: float = 1.15,
    switch_cost: float = 0.40,
    goal_tol_m: float = 0.35,
    turn_penalty: float = 0.0,
    prefer_reverse_first: bool = False,
    goal_yaw: Optional[float] = None,
    yaw_required: bool = False,
    goal_yaw_tol_rad: float = DEFAULT_GOAL_YAW_TOL_RAD,
    yaw_heuristic_weight: float = 0.55,
) -> Dict[str, Any]:
    """Search SE(2) with discrete PPO MOVE/TURN/BACK primitives.

    When yaw_required, terminal success needs position AND yaw tolerances.
    Returns action sequence (ints); empty + goal_reached if already there.
    """
    t0 = time.time()
    sx, sz, syaw = start
    gx, gz = goal_xy

    def key(x: float, z: float, yaw: float, gear: int) -> Tuple[int, int, int, int]:
        return (
            int(round(x / xy_res)),
            int(round(z / xy_res)),
            int(round(wrap_pi(yaw) / yaw_res)),
            int(gear),
        )

    def goal_cost_xy_yaw(x: float, z: float, yaw: float) -> Tuple[float, float, bool, bool]:
        dist = math.hypot(x - gx, z - gz)
        pos_ok = dist <= float(goal_tol_m)
        yaw_err = 0.0
        yaw_ok = True
        if yaw_required and goal_yaw is not None:
            yaw_err = abs(wrap_pi(yaw - float(goal_yaw)))
            yaw_ok = yaw_err <= float(goal_yaw_tol_rad)
        return dist, yaw_err, pos_ok, yaw_ok

    def heuristic(x: float, z: float, yaw: float) -> float:
        dist, yaw_err, _, _ = goal_cost_xy_yaw(x, z, yaw)
        h = dist
        if yaw_required and goal_yaw is not None:
            h += float(yaw_heuristic_weight) * yaw_err
        return h

    actions = [
        ACTION_MOVE_FORWARD,
        ACTION_MOVE_BACKWARD,
        ACTION_TURN_LEFT,
        ACTION_TURN_RIGHT,
    ]
    # require segments
    for a in actions:
        if SEG_BY_ACTION[a] not in segments and a != ACTION_MOVE_BACKWARD:
            return {
                "ok": False,
                "reason": f"missing_segment_{SEG_BY_ACTION[a]}",
                "actions": [],
                "path": [],
                "goal_reached": False,
                "planning_time_s": time.time() - t0,
            }
    if ACTION_MOVE_BACKWARD in actions and "move_backward" not in segments:
        actions = [a for a in actions if a != ACTION_MOVE_BACKWARD]
    # ################################
    # When turns are known-blocked near wall, expand reverse first.
    # ################################
    if prefer_reverse_first and ACTION_MOVE_BACKWARD in actions:
        actions = [ACTION_MOVE_BACKWARD] + [
            a for a in actions if a != ACTION_MOVE_BACKWARD
        ]

    # ################################
    # Already at observation pose → no forced motion.
    # ################################
    _, _, start_pos_ok, start_yaw_ok = goal_cost_xy_yaw(sx, sz, syaw)
    if start_pos_ok and start_yaw_ok:
        return {
            "ok": True,
            "reason": "already_at_goal_pose",
            "actions": [],
            "path": [],
            "goal_reached": True,
            "position_reached": True,
            "orientation_reached": True,
            "planning_time_s": time.time() - t0,
            "expansions": 0,
        }

    open_h: List[_HQ] = []
    idx = 0
    start_k = key(sx, sz, syaw, 1)
    g_score = {start_k: 0.0}
    parent: Dict[
        Tuple[int, int, int, int],
        Tuple[Tuple[int, int, int, int], int, Tuple[float, float, float]],
    ] = {}
    pose_of = {start_k: (sx, sz, syaw)}
    heapq.heappush(open_h, _HQ(heuristic(sx, sz, syaw), idx))
    open_keys = {start_k: idx}
    key_by_idx = {idx: start_k}
    idx += 1
    expansions = 0
    best_goal_key = None
    goal_reached = False

    while open_h and expansions < max_expansions:
        item = heapq.heappop(open_h)
        k = key_by_idx.get(item.idx)
        if k is None:
            continue
        if open_keys.get(k) != item.idx:
            continue
        x, z, yaw = pose_of[k]
        gear = k[3]
        dist_g, yaw_err, pos_ok, yaw_ok = goal_cost_xy_yaw(x, z, yaw)
        if pos_ok and yaw_ok and k != start_k:
            best_goal_key = k
            goal_reached = True
            break
        # Position ok but yaw missing: keep expanding (turns / adjust).
        expansions += 1
        for a in actions:
            nx, nz, nyaw = predict_pose_after(x, z, yaw, a, segments)
            if occ is not None and occ.has_data():
                if not occ.footprint_clear_hab(nx, nz, nyaw):
                    continue
            new_gear = -1 if a == ACTION_MOVE_BACKWARD else 1
            if a in (ACTION_TURN_LEFT, ACTION_TURN_RIGHT):
                new_gear = gear
            nk = key(nx, nz, nyaw, new_gear)
            df, dl, dy = segment_delta(segments.get(SEG_BY_ACTION[a], {}))
            step_cost = max(0.05, math.hypot(df, dl) + 0.15 * abs(dy))
            if a == ACTION_MOVE_BACKWARD:
                step_cost *= reverse_cost
            if a in (ACTION_TURN_LEFT, ACTION_TURN_RIGHT) and turn_penalty > 0:
                step_cost += float(turn_penalty)
            if new_gear != gear and a in (ACTION_MOVE_FORWARD, ACTION_MOVE_BACKWARD):
                step_cost += switch_cost
            tentative = g_score[k] + step_cost
            if nk not in g_score or tentative < g_score[nk] - 1e-9:
                g_score[nk] = tentative
                parent[nk] = (k, a, (nx, nz, nyaw))
                pose_of[nk] = (nx, nz, nyaw)
                f = tentative + heuristic(nx, nz, nyaw)
                open_keys[nk] = idx
                key_by_idx[idx] = nk
                heapq.heappush(open_h, _HQ(f, idx))
                idx += 1

    planning_time = time.time() - t0
    if best_goal_key is None:
        if not pose_of:
            return {
                "ok": False,
                "reason": "no_expansion",
                "actions": [],
                "path": [],
                "goal_reached": False,
                "planning_time_s": planning_time,
                "expansions": expansions,
            }
        # ################################
        # Partial: minimize pose residual (xy + yaw if required). Never claim reached.
        # ################################
        def residual(kk: Tuple[int, int, int, int]) -> float:
            px, pz, pyaw = pose_of[kk]
            d, ye, _, _ = goal_cost_xy_yaw(px, pz, pyaw)
            return d + (float(yaw_heuristic_weight) * ye if yaw_required else 0.0)

        best_goal_key = min(pose_of.keys(), key=residual)
        px, pz, pyaw = pose_of[best_goal_key]
        d, ye, pos_ok, yaw_ok = goal_cost_xy_yaw(px, pz, pyaw)
        if d > 2.5 and not pos_ok:
            return {
                "ok": False,
                "reason": "no_path",
                "actions": [],
                "path": [],
                "goal_reached": False,
                "planning_time_s": planning_time,
                "expansions": expansions,
            }
        goal_reached = False

    # reconstruct
    acts: List[int] = []
    path: List[Tuple[float, float, float]] = []
    cur = best_goal_key
    while cur in parent:
        pk, a, pose = parent[cur]
        acts.append(a)
        path.append(pose)
        cur = pk
    acts.reverse()
    path.reverse()
    end_pose = pose_of[best_goal_key]
    _, _, pos_ok, yaw_ok = goal_cost_xy_yaw(*end_pose)
    return {
        "ok": bool(acts) or goal_reached,
        "reason": (
            "ok"
            if goal_reached and acts
            else ("already_at_goal_pose" if goal_reached else ("partial_path" if acts else "empty"))
        ),
        "actions": acts[:12],
        "path": [{"x": p[0], "z": p[1], "yaw": p[2]} for p in path[:12]],
        "goal_reached": bool(goal_reached),
        "position_reached": bool(pos_ok),
        "orientation_reached": bool(yaw_ok),
        "planning_time_s": planning_time,
        "expansions": expansions,
        "note": "PPO state-lattice Hybrid A* with optional terminal yaw; not Reeds-Shepp",
    }


def scheme_c_decide(
    *,
    state: ReversePlannerState,
    x: float,
    z: float,
    yaw: float,
    requested_action: int,
    path_geom: Dict[str, Any],
    segments: Dict[str, dict],
    occ: Optional[OnlineOccMap],
    blocked_turn_streak: int,
    force: bool = False,
    nav_goal: Optional[NavigationGoal] = None,
) -> Optional[Dict[str, Any]]:
    if state.mode != MODE_C:
        return None
    # ################################
    # VLN adapt: never override STOP / LOOK; clear stale hybrid queue.
    # ################################
    req = int(requested_action)
    if req == ACTION_STOP or req in LOOK_ACTIONS:
        if state.pending_hybrid_actions:
            state.pending_hybrid_actions.clear()
        state.pending_goal_id = None
        state.pending_goal_xy = None
        state.pending_goal_yaw = None
        return {
            "override_action": None,
            "accepted": False,
            "reason": (
                "respect_planner_stop" if req == ACTION_STOP else "respect_planner_look"
            ),
        }

    # ################################
    # Resolve NavigationGoal. Default: reference yaw only (yaw_required=False).
    # ################################
    ng = nav_goal or path_geom.get("nav_goal_obj")
    if ng is None and path_geom.get("nav_goal"):
        d = path_geom["nav_goal"]
        try:
            ng = NavigationGoal(
                goal_id=str(d.get("goal_id") or "anon"),
                goal_type=str(d.get("goal_type") or "path"),
                position_hab=(
                    float(d["position_hab"][0]),
                    float(d["position_hab"][1]),
                ),
                yaw_hab=(
                    None
                    if d.get("yaw_hab") is None
                    else float(d.get("yaw_hab"))
                ),
                yaw_required=bool(d.get("yaw_required")),
                look_at_hab=(
                    None
                    if not d.get("look_at_hab")
                    else (float(d["look_at_hab"][0]), float(d["look_at_hab"][1]))
                ),
                goal_tol_m=float(d.get("goal_tol_m") or 0.45),
                goal_yaw_tol_rad=float(
                    d.get("goal_yaw_tol_rad") or DEFAULT_GOAL_YAW_TOL_RAD
                ),
            )
        except Exception:
            ng = None
    goal = path_geom.get("goal_hab") or path_geom.get("look_hab")
    if ng is not None:
        goal = ng.position_hab
    if goal is None:
        state.n_hybrid_fail += 1
        return {
            "override_action": None,
            "accepted": False,
            "reason": "no_goal_for_hybrid",
        }

    goal_id = ng.goal_id if ng is not None else f"xy:{goal[0]:.2f},{goal[1]:.2f}"
    goal_yaw = ng.yaw_hab if ng is not None else None
    # Hard yaw only when explicitly required (not ordinary ApexNav path goals).
    yaw_required = bool(ng.yaw_required) if ng is not None else False
    # Bounded post-reverse face-best_step: near look after path_behind, soft align once.
    look_df = path_geom.get("look_df")
    soft_align = bool(
        path_geom.get("path_behind")
        and look_df is not None
        and float(look_df) < 0.35
        and goal_yaw is not None
        and abs(wrap_pi(float(yaw) - float(goal_yaw))) > math.radians(35)
        and blocked_turn_streak < 4
    )
    if soft_align and not yaw_required:
        yaw_required = True

    # ################################
    # Invalidate stale pending when goal id / XY change (not float noise).
    # ################################
    def _goal_changed() -> bool:
        if state.pending_goal_id is None:
            return False
        if state.pending_goal_id != goal_id:
            return True
        if state.pending_goal_xy is not None:
            if math.hypot(
                state.pending_goal_xy[0] - float(goal[0]),
                state.pending_goal_xy[1] - float(goal[1]),
            ) > 0.35:
                return True
        return False

    if _goal_changed():
        state.pending_hybrid_actions.clear()
        state.pending_goal_id = None
        state.pending_goal_xy = None
        state.pending_goal_yaw = None

    pose_err = (
        ng.pose_errors(x, z, yaw)
        if ng is not None
        else {
            "position_error_m": math.hypot(x - float(goal[0]), z - float(goal[1])),
            "yaw_error_deg": None,
            "position_reached": math.hypot(x - float(goal[0]), z - float(goal[1]))
            <= 0.45,
            "orientation_reached": True,
            "observation_pose_reached": math.hypot(x - float(goal[0]), z - float(goal[1]))
            <= 0.45,
        }
    )

    # Consume pending only if still bound to this goal.
    if state.pending_hybrid_actions and state.pending_goal_id == goal_id:
        a = int(state.pending_hybrid_actions.pop(0))
        return {
            "override_action": a,
            "accepted": True,
            "reason": "hybrid_pending",
            "hybrid_queue_left": len(state.pending_hybrid_actions),
            "nav_goal": ng.to_dict() if ng is not None else None,
            "pose_errors": pose_err,
        }

    # ################################
    # VLN adapt: Hybrid is escape-only. Do NOT take over on path_behind alone —
    # that caused ~38% explore-step overrides in budget400_v3 (299 eps) and
    # starved native ApexNav decideNextAction. Require real turn-block evidence.
    # ################################
    path_behind = bool(path_geom.get("path_behind"))
    need = force or (
        blocked_turn_streak >= 3
        or (path_behind and blocked_turn_streak >= 2)
        or soft_align
        or (
            requested_action in (ACTION_TURN_LEFT, ACTION_TURN_RIGHT)
            and blocked_turn_streak >= 2
            and (look_df is not None and float(look_df) < 0.1)
        )
    )
    if not need:
        return None

    state.n_hybrid_calls += 1
    turn_pen = 0.0
    prefer_rev = False
    if blocked_turn_streak >= 3 or (path_behind and blocked_turn_streak >= 2):
        turn_pen = 1.25 + 0.35 * float(blocked_turn_streak)
        prefer_rev = True
    if soft_align:
        prefer_rev = False
        turn_pen = 0.0

    # Soft align: goal_xy = current (turn in place / short adjust), yaw hard.
    plan_goal_xy = (float(goal[0]), float(goal[1]))
    if soft_align and pose_err.get("position_error_m", 1.0) < 0.6:
        plan_goal_xy = (float(x), float(z))

    res = hybrid_astar_ppo(
        start=(x, z, yaw),
        goal_xy=plan_goal_xy,
        segments=segments,
        occ=occ,
        goal_tol_m=float(ng.goal_tol_m) if ng is not None else 0.45,
        turn_penalty=turn_pen,
        prefer_reverse_first=prefer_rev,
        goal_yaw=goal_yaw if yaw_required else None,
        yaw_required=yaw_required,
        goal_yaw_tol_rad=(
            float(ng.goal_yaw_tol_rad) if ng is not None else DEFAULT_GOAL_YAW_TOL_RAD
        ),
        max_expansions=80 if soft_align else 250,
    )
    # ################################
    # Escape seed: one reverse then replan next step (no blind prepend onto plan).
    # Also replace turn-first "successful" hybrid plans while turns keep failing —
    # otherwise scheme C loops the same blocked TURN_* (e2e chair_073: 0 reverse).
    # ################################
    hybrid_acts = [int(a) for a in (res.get("actions") or [])]
    hybrid_turn_first = bool(
        hybrid_acts and hybrid_acts[0] in (ACTION_TURN_LEFT, ACTION_TURN_RIGHT)
    )
    # Escape when hybrid fails, OR when it keeps proposing TURN_* while turns fail.
    # Allow escape even if XY already near goal — blocked in-place turns still need reverse room.
    need_reverse_escape = bool(
        state.can_reverse()
        and "move_backward" in segments
        and (path_geom.get("path_behind") or blocked_turn_streak >= 2)
        and not soft_align
        and (
            (
                (not res.get("ok") or (not hybrid_acts and not res.get("goal_reached")))
                and not pose_err.get("position_reached")
            )
            or (prefer_rev and hybrid_turn_first and blocked_turn_streak >= 2)
            or (
                blocked_turn_streak >= 3
                and requested_action in (ACTION_TURN_LEFT, ACTION_TURN_RIGHT)
                and hybrid_turn_first
            )
        )
    )
    if need_reverse_escape:
        res = {
            "ok": True,
            "reason": "seed_reverse_escape",
            "actions": [ACTION_MOVE_BACKWARD],
            "path": [],
            "goal_reached": False,
            "planning_time_s": float(res.get("planning_time_s") or 0.0),
            "expansions": int(res.get("expansions") or 0),
            "note": (
                "single reverse then replan; refuse repeating blocked turn-first hybrid"
            ),
        }
    # ################################
    # Near waypoint with empty hybrid + blocked turns: do not idle as
    # already_at_goal_pose while ApexNav keeps requesting the same turn.
    # ################################
    if (
        res.get("goal_reached")
        and not res.get("actions")
        and blocked_turn_streak >= 2
        and state.can_reverse()
        and "move_backward" in segments
        and not soft_align
    ):
        res = {
            "ok": True,
            "reason": "seed_reverse_escape",
            "actions": [ACTION_MOVE_BACKWARD],
            "path": [],
            "goal_reached": False,
            "planning_time_s": float(res.get("planning_time_s") or 0.0),
            "expansions": int(res.get("expansions") or 0),
            "note": "near goal but turns blocked — reverse then replan",
        }
    entry = {
        "stamp": time.time(),
        "kind": "hybrid_astar_ppo",
        "ok": res.get("ok"),
        "reason": res.get("reason"),
        "n_actions": len(res.get("actions") or []),
        "planning_time_s": res.get("planning_time_s"),
        "expansions": res.get("expansions"),
        "path": res.get("path"),
        "actions": [ACTION_NAME.get(a, str(a)) for a in (res.get("actions") or [])],
        "start": {"x": x, "z": z, "yaw": yaw},
        "goal_hab": {
            "x": float(goal[0]),
            "z": float(goal[1]),
            "yaw": goal_yaw,
            "yaw_required": yaw_required,
            "goal_id": goal_id,
        },
        "goal_reached": res.get("goal_reached"),
        "pose_errors": pose_err,
    }
    state.planner_paths_log.append(entry)

    if res.get("goal_reached") and not res.get("actions"):
        return {
            "override_action": None,
            "accepted": False,
            "reason": "already_at_goal_pose",
            "nav_goal": ng.to_dict() if ng is not None else None,
            "pose_errors": pose_err,
            "goal_reached": True,
        }

    if not res.get("ok") or not res.get("actions"):
        state.n_hybrid_fail += 1
        return {
            "override_action": None,
            "accepted": False,
            "reason": res.get("reason") or "hybrid_fail",
            "planning_time_s": res.get("planning_time_s"),
            "nav_goal": ng.to_dict() if ng is not None else None,
            "pose_errors": pose_err,
            "goal_reached": bool(res.get("goal_reached")),
        }

    acts = [int(a) for a in res["actions"]]
    first = acts[0]
    # ################################
    # If Hybrid merely rediscovers the same ApexNav action, do not override —
    # keep native FSM ownership unless we are seeding a reverse escape.
    # ################################
    if (
        res.get("reason") != "seed_reverse_escape"
        and int(first) == int(requested_action)
        and not prefer_rev
    ):
        state.pending_hybrid_actions = []
        state.pending_goal_id = None
        return {
            "override_action": None,
            "accepted": False,
            "reason": "hybrid_matches_native_keep_apexnav",
            "planning_time_s": res.get("planning_time_s"),
            "nav_goal": ng.to_dict() if ng is not None else None,
            "pose_errors": pose_err,
        }
    # Do not queue a long hybrid after an escape reverse — replan from new pose.
    if res.get("reason") == "seed_reverse_escape":
        state.pending_hybrid_actions = []
    else:
        state.pending_hybrid_actions = acts[1:]
    state.pending_goal_id = goal_id
    state.pending_goal_xy = (float(goal[0]), float(goal[1]))
    state.pending_goal_yaw = float(goal_yaw) if goal_yaw is not None else None
    return {
        "override_action": first,
        "accepted": True,
        "reason": str(res.get("reason") or "hybrid_astar_ppo"),
        "planning_time_s": res.get("planning_time_s"),
        "hybrid_path": res.get("path"),
        "hybrid_actions": [ACTION_NAME.get(a, str(a)) for a in acts],
        "note": res.get("note"),
        "nav_goal": ng.to_dict() if ng is not None else None,
        "pose_errors": pose_err,
        "goal_reached": bool(res.get("goal_reached")),
        "position_reached": res.get("position_reached"),
        "orientation_reached": res.get("orientation_reached"),
    }


def update_after_exec(
    state: ReversePlannerState,
    *,
    actual_action: str,
    moved_m: Optional[float],
    ppo_delta: Optional[Dict[str, Any]],
    blocked: bool = False,
) -> None:
    # ################################
    # VLN adapt: rejected/truncated hybrid step invalidates remaining queue.
    # ################################
    if blocked and state.pending_hybrid_actions:
        state.pending_hybrid_actions.clear()
        state.pending_goal_id = None
        state.pending_goal_xy = None
        state.pending_goal_yaw = None
    name = (actual_action or "").upper()
    is_rev = "BACKWARD" in name or (
        ppo_delta is not None and float(ppo_delta.get("d_forward") or 0.0) < -0.05
    )
    is_fwd = name.startswith("MOVE_FORWARD") or (
        ppo_delta is not None and float(ppo_delta.get("d_forward") or 0.0) > 0.05
    )
    if is_rev:
        df = abs(float((ppo_delta or {}).get("d_forward") or moved_m or 0.0))
        state.n_reverse_actions += 1
        state.sum_reverse_m += df
        state.consec_reverse += 1
        state.n_path_guided_reverse += 1
        if state.last_gear == "forward":
            state.n_gear_switches += 1
        state.last_gear = "reverse"
    else:
        state.consec_reverse = 0
        if is_fwd:
            if state.last_gear == "reverse":
                state.n_gear_switches += 1
            state.last_gear = "forward"

    # oscillation: reverse then immediate opposite reverse request patterns tracked externally


def write_planner_paths_jsonl(path: Path, state: ReversePlannerState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for row in state.planner_paths_log:
            f.write(json.dumps(row) + "\n")
    state.planner_paths_log.clear()
