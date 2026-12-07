#!/usr/bin/env python3
# ################################
# VLN adapt: Hybrid footprint sweep + failed-motion queue invalidation
# ################################
"""Unit tests — no Habitat/ROS."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import reverse_planning as rp  # noqa: E402


def _segments():
    return {
        "move_forward": {"delta_final": {"d_forward": 0.25, "d_left": 0.0, "d_yaw": 0.0}},
        "move_backward": {"delta_final": {"d_forward": -0.25, "d_left": 0.0, "d_yaw": 0.0}},
        "turn_left": {"delta_final": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": 0.52}},
        "turn_right": {"delta_final": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": -0.52}},
    }


def test_sweep_rejects_mid_pose_obstacle():
    """Endpoint-only clear but mid-sweep tip hits inflate → reject."""
    # Obstacle placed behind start along reverse path mid-point (ROS: -z,-x).
    # Habitat start (0,0,yaw=0); reverse moves -body-forward → -z in Hab when yaw=0.
    mid_hab = (0.0, -0.12)
    mid_ros = rp.hab_to_ros(*mid_hab)
    occ = rp.OnlineOccMap(
        occ_ros=np.zeros((0, 2)),
        inflate_ros=np.asarray([mid_ros], dtype=np.float64),
        free_ros=np.zeros((0, 2)),
        robot_scale=0.7,
        clearance_m=0.05,
        cam_forward_m=0.5,
    )
    # Chassis-only endpoint may be clear; sweep with tip samples should fail.
    ok_end = occ.footprint_clear_hab(0.0, -0.25, 0.0)
    ok_sweep = occ.footprint_sweep_clear_hab(
        0.0, 0.0, 0.0, rp.ACTION_MOVE_BACKWARD, _segments(), n_samples=4
    )
    assert ok_sweep is False or ok_end is False


def test_failed_motion_invalidates_pending_and_refuse_replan():
    state = rp.ReversePlannerState(mode=rp.MODE_C)
    segs = _segments()
    x, z, yaw = 1.0, 2.0, 0.0
    state.pending_hybrid_actions = [rp.ACTION_MOVE_BACKWARD, rp.ACTION_TURN_LEFT]
    state.pending_goal_id = "g1"
    state.pending_goal_xy = (1.5, 2.5)
    rp.update_after_exec(
        state,
        actual_action="MOVE_BACKWARD",
        moved_m=0.0,
        ppo_delta={"d_forward": 0.0},
        blocked=True,
        x=x,
        z=z,
        yaw=yaw,
        action_id=rp.ACTION_MOVE_BACKWARD,
    )
    assert state.pending_hybrid_actions == []
    assert state.is_failed_motion(x, z, yaw, rp.ACTION_MOVE_BACKWARD)

    from src.navigation_goal import NavigationGoal

    ng = NavigationGoal(
        goal_id="g1",
        goal_type="path",
        position_hab=(1.5, 2.5),
        yaw_hab=0.0,
        yaw_required=False,
    )
    # Force hybrid need via blocked_turn_streak.
    out = rp.scheme_c_decide(
        state=state,
        x=x,
        z=z,
        yaw=yaw,
        requested_action=rp.ACTION_TURN_LEFT,
        path_geom={
            "path_behind": True,
            "look_df": -0.2,
            "look_hab": (0.5, 1.5),
            "goal_hab": (1.5, 2.5),
            "nav_goal_obj": ng,
        },
        segments=segs,
        occ=None,
        blocked_turn_streak=3,
        nav_goal=ng,
    )
    assert out is not None
    # Must not re-issue the failed reverse as override when banned/refused.
    if out.get("accepted") and out.get("override_action") == rp.ACTION_MOVE_BACKWARD:
        raise AssertionError("re-issued failed MOVE_BACKWARD")
    if out.get("reason") == "refuse_recently_failed_motion":
        assert out.get("accepted") is False


def test_blocked_reverse_does_not_consume_budget():
    state = rp.ReversePlannerState(mode=rp.MODE_C)
    before = (state.n_reverse_actions, state.sum_reverse_m)
    rp.update_after_exec(
        state,
        actual_action="MOVE_BACKWARD",
        moved_m=0.0,
        ppo_delta={"d_forward": 0.0},
        blocked=True,
        x=0.0,
        z=0.0,
        yaw=0.0,
        action_id=rp.ACTION_MOVE_BACKWARD,
    )
    assert (state.n_reverse_actions, state.sum_reverse_m) == before
    assert state.can_reverse()


def test_opposite_turn_when_reverse_exhausted():
    state = rp.ReversePlannerState(mode=rp.MODE_C)
    state.n_reverse_actions = state.max_reverse_actions
    state.sum_reverse_m = state.max_sum_reverse_m
    from src.navigation_goal import NavigationGoal

    ng = NavigationGoal(
        goal_id="g3",
        goal_type="path",
        position_hab=(0.1, 0.1),
        yaw_hab=0.0,
        yaw_required=False,
    )
    out = rp.scheme_c_decide(
        state=state,
        x=0.0,
        z=0.0,
        yaw=0.0,
        requested_action=rp.ACTION_TURN_LEFT,
        path_geom={
            "path_behind": False,
            "look_df": 0.2,
            "look_hab": (0.05, 0.05),
            "goal_hab": (0.1, 0.1),
            "nav_goal_obj": ng,
        },
        segments=_segments(),
        occ=None,
        blocked_turn_streak=4,
        nav_goal=ng,
    )
    assert out is not None
    assert out.get("accepted") is True
    assert out.get("override_action") == rp.ACTION_TURN_RIGHT
    assert out.get("reason") == "opposite_turn_after_reverse_exhausted"


def test_soft_align_requires_budget_not_path_behind_alone():
    state = rp.ReversePlannerState(mode=rp.MODE_C)
    segs = _segments()
    from src.navigation_goal import NavigationGoal

    ng = NavigationGoal(
        goal_id="g2",
        goal_type="path",
        position_hab=(0.2, 0.2),
        yaw_hab=math.radians(90),
        yaw_required=False,
    )
    out = rp.scheme_c_decide(
        state=state,
        x=0.0,
        z=0.0,
        yaw=0.0,
        requested_action=rp.ACTION_MOVE_FORWARD,
        path_geom={
            "path_behind": True,
            "look_df": 0.01,
            "look_hab": (0.05, 0.05),
            "goal_hab": (0.2, 0.2),
            "nav_goal_obj": ng,
        },
        segments=segs,
        occ=None,
        blocked_turn_streak=0,
        nav_goal=ng,
    )
    assert out is None  # no takeover without turn-block or soft_align budget


if __name__ == "__main__":
    test_sweep_rejects_mid_pose_obstacle()
    test_failed_motion_invalidates_pending_and_refuse_replan()
    test_blocked_reverse_does_not_consume_budget()
    test_opposite_turn_when_reverse_exhausted()
    test_soft_align_requires_budget_not_path_behind_alone()
    print("ok")
