# ################################
# VLN adapt: unit tests for visual-confirm → STOP handshake guards.
# ################################
"""Scheme C must never override ApexNav STOP; pending hybrid clears."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.reverse_planning import (  # noqa: E402
    ACTION_STOP,
    ACTION_TURN_RIGHT,
    MODE_B,
    MODE_C,
    ReversePlannerState,
    scheme_b_decide,
    scheme_c_decide,
)


def _segments():
    return {
        "move_forward": {"d_forward": 0.25, "d_left": 0.0, "d_yaw": 0.0},
        "turn_left": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": 0.5},
        "turn_right": {"d_forward": 0.0, "d_left": 0.0, "d_yaw": -0.5},
        "move_backward": {"d_forward": -0.25, "d_left": 0.0, "d_yaw": 0.0},
    }


def test_scheme_c_respects_stop_clears_pending():
    st = ReversePlannerState(mode=MODE_C)
    st.pending_hybrid_actions = [ACTION_TURN_RIGHT, ACTION_TURN_RIGHT]
    out = scheme_c_decide(
        state=st,
        x=0.0,
        z=0.0,
        yaw=0.0,
        requested_action=ACTION_STOP,
        path_geom={"path_behind": True, "look_hab": (1.0, 1.0), "goal_hab": (2.0, 2.0)},
        segments=_segments(),
        occ=None,
        blocked_turn_streak=3,
    )
    assert out is not None
    assert out.get("accepted") is False
    assert out.get("reason") == "respect_planner_stop"
    assert out.get("override_action") is None
    assert st.pending_hybrid_actions == []


def test_scheme_b_respects_stop():
    st = ReversePlannerState(mode=MODE_B)
    out = scheme_b_decide(
        state=st,
        x=0.0,
        z=0.0,
        yaw=0.0,
        requested_action=ACTION_STOP,
        path_geom={"path_behind": True},
        segments=_segments(),
        occ=None,
        blocked_turn_streak=3,
    )
    assert out is not None
    assert out.get("accepted") is False
    assert out.get("reason") == "respect_planner_stop"


if __name__ == "__main__":
    test_scheme_c_respects_stop_clears_pending()
    test_scheme_b_respects_stop()
    print("ok")
