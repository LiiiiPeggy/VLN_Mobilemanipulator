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

    def test_goal_from_path_reference_yaw_not_required(self):
        # Ordinary path: reference yaw along first segment, yaw_required=False.
        path = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
        g = navigation_goal_from_path_hab(path)
        assert g is not None
        self.assertFalse(g.yaw_required)
        self.assertIsNotNone(g.yaw_hab)
        self.assertLess(abs(wrap_pi(float(g.yaw_hab) - 0.0)), math.radians(5))
        err = g.pose_errors(0.0, 2.0, math.pi)
        self.assertTrue(err["position_reached"])
        # Without yaw_required, orientation is not a hard fail.
        self.assertTrue(err["orientation_reached"])
        self.assertTrue(err["observation_pose_reached"])

    def test_path_geom_does_not_force_yaw(self):
        geom = rp.path_geometry(
            hx=0.0,
            hz=0.0,
            yaw=0.0,
            selected_path_ros=[(0.0, 0.0), (0.0, -1.0), (0.0, -2.0)],
        )
        ng = geom.get("nav_goal_obj")
        self.assertIsNotNone(ng)
        self.assertFalse(bool(ng.yaw_required))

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

    def test_path_behind_alone_does_not_trigger_hybrid(self):
        # ################################
        # VLN adapt: path_behind alone must not override ApexNav.
        # ################################
        st = rp.ReversePlannerState(mode=rp.MODE_C)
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
            goal_id="g",
            position_hab=(1.0, 0.0),
            yaw_hab=0.0,
            yaw_required=False,
        )
        d = rp.scheme_c_decide(
            state=st,
            x=0.0,
            z=0.0,
            yaw=0.0,
            requested_action=rp.ACTION_MOVE_FORWARD,
            path_geom={
                "path_behind": True,
                "look_df": -0.5,
                "goal_hab": (1.0, 0.0),
                "nav_goal_obj": ng,
            },
            segments=segments,
            occ=None,
            blocked_turn_streak=0,
            nav_goal=ng,
        )
        self.assertIsNone(d)

    def test_blocked_turn_forces_reverse_escape(self):
        # ################################
        # VLN adapt: repeated blocked turns must not keep executing turn-first hybrid.
        # Near-goal + large yaw error → hybrid would turn; streak≥2 must seed reverse.
        # ################################
        st = rp.ReversePlannerState(mode=rp.MODE_C)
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
        ng = NavigationGoal(
            goal_id="align:0,0",
            goal_type="path",
            position_hab=(0.0, 0.0),
            yaw_hab=math.pi / 2,
            yaw_required=True,
        )
        path_geom = {
            "path_behind": False,
            "goal_hab": (0.0, 0.0),
            "look_df": 0.25,
            "nav_goal_obj": ng,
        }
        d = rp.scheme_c_decide(
            state=st,
            x=0.0,
            z=0.0,
            yaw=0.0,
            requested_action=rp.ACTION_TURN_RIGHT,
            path_geom=path_geom,
            segments=segments,
            occ=None,
            blocked_turn_streak=3,
            nav_goal=ng,
        )
        self.assertIsNotNone(d)
        self.assertTrue(d.get("accepted"))
        self.assertEqual(int(d.get("override_action")), rp.ACTION_MOVE_BACKWARD)
        self.assertEqual(d.get("reason"), "seed_reverse_escape")
        self.assertEqual(st.pending_hybrid_actions, [])


if __name__ == "__main__":
    unittest.main()
