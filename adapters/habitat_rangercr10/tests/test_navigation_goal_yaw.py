#!/usr/bin/env python3
# ################################
# VLN adapt: unit tests for NavigationGoal + Hybrid A* yaw terminal.
# ################################
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.navigation_goal import (  # noqa: E402
    NavigationGoal,
    navigation_goal_from_path_hab,
    wrap_pi,
)
from src import reverse_planning as rp  # noqa: E402


class TestNavigationGoalYaw(unittest.TestCase):
    def test_wrap_pi(self):
        self.assertAlmostEqual(wrap_pi(math.pi + 0.1), -math.pi + 0.1, places=5)

    def test_goal_from_path_faces_beyond(self):
        # path along +z in Habitat → yaw ~ 0; look beyond terminal
        path = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
        g = navigation_goal_from_path_hab(path, yaw_required=True)
        assert g is not None
        self.assertTrue(g.yaw_required)
        self.assertIsNotNone(g.yaw_hab)
        self.assertLess(abs(wrap_pi(float(g.yaw_hab) - 0.0)), math.radians(5))
        err = g.pose_errors(0.0, 2.0, 0.0)
        self.assertTrue(err["observation_pose_reached"])
        err_back = g.pose_errors(0.0, 2.0, math.pi)
        self.assertTrue(err_back["position_reached"])
        self.assertFalse(err_back["orientation_reached"])

    def test_hybrid_requires_yaw(self):
        # synthetic segments: turn_left ~ +30deg, move_forward small
        segments = {
            "move_forward": {
                "delta_final": {"d_forward": 0.25, "d_left": 0.0, "d_yaw": 0.0}
            },
            "turn_left": {
                "delta_final": {
                    "d_forward": 0.0,
                    "d_left": 0.0,
                    "d_yaw": math.radians(30),
                }
            },
            "turn_right": {
                "delta_final": {
                    "d_forward": 0.0,
                    "d_left": 0.0,
                    "d_yaw": -math.radians(30),
                }
            },
            "move_backward": {
                "delta_final": {"d_forward": -0.25, "d_left": 0.0, "d_yaw": 0.0}
            },
        }
        # at goal xy, wrong yaw → must turn, not claim reached
        res = rp.hybrid_astar_ppo(
            start=(0.0, 0.0, math.pi),
            goal_xy=(0.0, 0.0),
            segments=segments,
            occ=None,
            goal_tol_m=0.35,
            goal_yaw=0.0,
            yaw_required=True,
            goal_yaw_tol_rad=math.radians(20),
            max_expansions=200,
        )
        self.assertTrue(res.get("ok"))
        self.assertFalse(res.get("goal_reached") and not res.get("actions"))
        self.assertTrue(any(a in (rp.ACTION_TURN_LEFT, rp.ACTION_TURN_RIGHT) for a in res.get("actions") or []))

    def test_already_at_pose(self):
        segments = {
            "move_forward": {
                "delta_final": {"d_forward": 0.25, "d_left": 0.0, "d_yaw": 0.0}
            },
            "turn_left": {
                "delta_final": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": 0.5}
            },
            "turn_right": {
                "delta_final": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": -0.5}
            },
            "move_backward": {
                "delta_final": {"d_forward": -0.25, "d_left": 0.0, "d_yaw": 0.0}
            },
        }
        res = rp.hybrid_astar_ppo(
            start=(1.0, 2.0, 0.1),
            goal_xy=(1.0, 2.0),
            segments=segments,
            occ=None,
            goal_yaw=0.0,
            yaw_required=True,
            goal_yaw_tol_rad=math.radians(20),
        )
        self.assertTrue(res.get("goal_reached"))
        self.assertEqual(res.get("actions"), [])

    def test_pending_clears_on_goal_change(self):
        st = rp.ReversePlannerState(mode=rp.MODE_C)
        st.pending_hybrid_actions = [rp.ACTION_TURN_LEFT, rp.ACTION_MOVE_FORWARD]
        st.pending_goal_id = "old"
        st.pending_goal_xy = (0.0, 0.0)
        segments = {
            "move_forward": {
                "delta_final": {"d_forward": 0.25, "d_left": 0.0, "d_yaw": 0.0}
            },
            "turn_left": {
                "delta_final": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": 0.5}
            },
            "turn_right": {
                "delta_final": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": -0.5}
            },
            "move_backward": {
                "delta_final": {"d_forward": -0.25, "d_left": 0.0, "d_yaw": 0.0}
            },
        }
        ng = NavigationGoal(
            goal_id="new",
            position_hab=(1.0, 0.0),
            yaw_hab=0.0,
            yaw_required=True,
        )
        path_geom = {
            "path_behind": True,
            "goal_hab": (1.0, 0.0),
            "look_df": -0.2,
            "nav_goal_obj": ng,
        }
        d = rp.scheme_c_decide(
            state=st,
            x=0.0,
            z=0.0,
            yaw=math.pi,
            requested_action=rp.ACTION_MOVE_FORWARD,
            path_geom=path_geom,
            segments=segments,
            occ=None,
            blocked_turn_streak=2,
            nav_goal=ng,
        )
        self.assertIsNotNone(d)
        # old pending must not be consumed after goal id change
        self.assertNotEqual(d.get("reason"), "hybrid_pending")


if __name__ == "__main__":
    unittest.main()
