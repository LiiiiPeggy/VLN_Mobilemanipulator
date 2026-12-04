#!/usr/bin/env python3
"""Offline replay: kinematic_collision v1.2.1 vs v1.2.2 on logged contacts.

################################
No Habitat / ROS. Reclassifies contact `details` from steps.jsonl using the
same predicates as execution_collision.classify_contacts (wheel ∧ near_floor ∧
upright ∧ shallow), with versioned SUPPORT_MAX_PENETRATION_M.

Primary case: high_block large_chair_001 (budget400_v3).
Optional: other episode steps.jsonl paths for non-regression spot checks.
################################
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WHEEL_LINK_NAMES = frozenset(
    {"fr_wheel_link", "fl_wheel_link", "rl_wheel_link", "rr_wheel_link"}
)
ARMISH = (
    "link_",
    "joint",
    "gripper",
    "ag95",
    "wrist",
    "forearm",
    "upper_arm",
    "shoulder",
    "box_link",
)


def _shallow(dist: float, max_pen: float, eps: float) -> bool:
    return float(dist) >= -(float(max_pen) + float(eps))


def reclass_detail(
    det: Dict[str, Any], *, max_pen: float, eps: float, normal_y_min: float = 0.25
) -> str:
    """Return wheel_support | robot_env for one logged detail dict."""
    link = str(det.get("robot_link") or "")
    is_wheel = bool(det.get("is_wheel", link in WHEEL_LINK_NAMES))
    near_floor = bool(det.get("near_floor"))
    n_y = float(det.get("normal_y_abs") or 0.0)
    upright = bool(det.get("upright")) if "upright" in det else (n_y >= normal_y_min)
    shallow = _shallow(float(det["distance"]), max_pen, eps)
    if is_wheel and near_floor and upright and shallow:
        return "wheel_support"
    return "robot_env"


def bucket_link(link: str) -> str:
    if link in WHEEL_LINK_NAMES:
        return "wheel"
    if link == "base_link":
        return "base_link"
    low = link.lower()
    if any(k in low for k in ARMISH):
        return "arm_or_box"
    return "other_link"


def analyze_episode(
    steps_path: Path, *, max_pen: float, eps: float, label: str
) -> Dict[str, Any]:
    n_steps = 0
    n_blocked = 0
    contact_events = 0
    kinds = Counter()
    re_buckets = Counter()
    false_wheel_support_as_re = 0  # under THIS rule? no — under logged kind vs rule
    wheel_floor_logged_re = 0
    wheel_floor_rescued = 0
    wheel_floor_still_re = 0
    base_re = 0
    arm_re = 0
    wheel_side_re = 0  # wheel but not (near_floor∧upright) → side/deep
    blocked_only_false_wheel = 0
    blocked_with_true_re = 0
    would_block = 0
    would_allow_prev_blocked = 0

    for line in steps_path.read_text().splitlines():
        if not line.strip():
            continue
        s = json.loads(line)
        n_steps += 1
        ex = s.get("exec") or {}
        col = ex.get("collision") or {}
        details: List[Dict[str, Any]] = list(col.get("details") or [])
        contact_events += len(details)
        for det in details:
            logged = str(det.get("kind") or "")
            kinds[logged] += 1
            new_kind = reclass_detail(det, max_pen=max_pen, eps=eps)
            link = str(det.get("robot_link") or "")
            b = bucket_link(link)
            is_wheel_floor_cand = bool(
                det.get("is_wheel", link in WHEEL_LINK_NAMES)
                and det.get("near_floor")
                and (det.get("upright") or float(det.get("normal_y_abs") or 0) >= 0.25)
            )
            if logged == "robot_env" and is_wheel_floor_cand:
                wheel_floor_logged_re += 1
                if new_kind == "wheel_support":
                    wheel_floor_rescued += 1
                else:
                    wheel_floor_still_re += 1
            if new_kind == "robot_env":
                re_buckets[b] += 1
                if b == "base_link":
                    base_re += 1
                elif b == "arm_or_box":
                    arm_re += 1
                elif b == "wheel" and not is_wheel_floor_cand:
                    wheel_side_re += 1

        if not ex.get("blocked"):
            continue
        n_blocked += 1
        # Recompute blocking from details under this rule
        remaining = [
            det
            for det in details
            if reclass_detail(det, max_pen=max_pen, eps=eps) == "robot_env"
        ]
        # If details truncated, fall back to robot_env_links
        if not details:
            links = set(col.get("robot_env_links") or [])
            if links and links <= WHEEL_LINK_NAMES:
                # Ambiguous without distances; treat as potentially rescued
                remaining = []
            elif links:
                remaining = [{"robot_link": x} for x in links]

        if remaining:
            would_block += 1
            blocked_with_true_re += 1
        else:
            would_allow_prev_blocked += 1
            blocked_only_false_wheel += 1

    return {
        "label": label,
        "steps_path": str(steps_path),
        "max_pen_m": max_pen,
        "eps_m": eps,
        "n_steps": n_steps,
        "n_blocked_exec_logged": n_blocked,
        "contact_detail_events": contact_events,
        "logged_kind_counts": dict(kinds),
        "wheel_floor_logged_as_robot_env": wheel_floor_logged_re,
        "wheel_floor_rescued_to_support": wheel_floor_rescued,
        "wheel_floor_still_robot_env": wheel_floor_still_re,
        "reclass_robot_env_by_bucket": dict(re_buckets),
        "base_link_robot_env": base_re,
        "arm_or_box_robot_env": arm_re,
        "wheel_side_or_nonfloor_robot_env": wheel_side_re,
        "prev_blocked_would_still_block": would_block,
        "prev_blocked_would_allow": would_allow_prev_blocked,
        "blocked_only_false_wheel_est": blocked_only_false_wheel,
        "blocked_with_remaining_re_est": blocked_with_true_re,
    }


def synthetic_cases() -> List[Dict[str, Any]]:
    """Hand cases: support vs side vs deep vs base/arm."""
    cases = [
        {
            "name": "rr_wheel_floor_5p003cm",
            "det": {
                "robot_link": "rr_wheel_link",
                "is_wheel": True,
                "near_floor": True,
                "upright": True,
                "normal_y_abs": 0.99,
                # Just past hard 0.05 (logged chair_001 first false block).
                "distance": -0.05003368481993675,
            },
            "expect_v121": "robot_env",
            "expect_v122": "wheel_support",
        },
        {
            "name": "rr_wheel_floor_5p14cm",
            "det": {
                "robot_link": "rr_wheel_link",
                "is_wheel": True,
                "near_floor": True,
                "upright": True,
                "normal_y_abs": 1.0,
                "distance": -0.0514,
            },
            "expect_v121": "robot_env",
            "expect_v122": "wheel_support",
        },
        {
            "name": "rr_wheel_wall_side",
            "det": {
                "robot_link": "rr_wheel_link",
                "is_wheel": True,
                "near_floor": True,
                "upright": False,
                "normal_y_abs": 0.05,
                "distance": -0.02,
            },
            "expect_v121": "robot_env",
            "expect_v122": "robot_env",
        },
        {
            "name": "rr_wheel_furniture_side",
            "det": {
                "robot_link": "rr_wheel_link",
                "is_wheel": True,
                "near_floor": False,
                "upright": False,
                "normal_y_abs": 0.1,
                "distance": -0.01,
            },
            "expect_v121": "robot_env",
            "expect_v122": "robot_env",
        },
        {
            "name": "base_link_wall",
            "det": {
                "robot_link": "base_link",
                "is_wheel": False,
                "near_floor": False,
                "upright": False,
                "normal_y_abs": 0.01,
                "distance": 0.01,
            },
            "expect_v121": "robot_env",
            "expect_v122": "robot_env",
        },
        {
            "name": "arm_env",
            "det": {
                "robot_link": "link_4",
                "is_wheel": False,
                "near_floor": False,
                "upright": False,
                "normal_y_abs": 0.2,
                "distance": -0.02,
            },
            "expect_v121": "robot_env",
            "expect_v122": "robot_env",
        },
        {
            "name": "rr_wheel_deep_7cm",
            "det": {
                "robot_link": "rr_wheel_link",
                "is_wheel": True,
                "near_floor": True,
                "upright": True,
                "normal_y_abs": 1.0,
                "distance": -0.070,
            },
            "expect_v121": "robot_env",
            "expect_v122": "robot_env",
        },
    ]
    rows = []
    ok = True
    for c in cases:
        k121 = reclass_detail(c["det"], max_pen=0.05, eps=0.0)
        k122 = reclass_detail(c["det"], max_pen=0.06, eps=1e-3)
        pass121 = k121 == c["expect_v121"]
        pass122 = k122 == c["expect_v122"]
        ok = ok and pass121 and pass122
        rows.append(
            {
                "name": c["name"],
                "v121": k121,
                "v122": k122,
                "expect_v121": c["expect_v121"],
                "expect_v122": c["expect_v122"],
                "pass": pass121 and pass122,
            }
        )
    return {"pass": ok, "cases": rows}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--chair001_steps",
        default=(
            "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/"
            "mm1000_mm_large600_budget400_v3_20261204_021534_large_chair_001/steps.jsonl"
        ),
    )
    ap.add_argument(
        "--extra_steps",
        action="append",
        default=[],
        help="Optional other steps.jsonl for spot checks (repeatable)",
    )
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    chair = Path(args.chair001_steps)
    if not chair.is_file():
        print(f"ERROR: missing {chair}", file=sys.stderr)
        return 2

    syn = synthetic_cases()
    a121 = analyze_episode(chair, max_pen=0.05, eps=0.0, label="v1.2.1")
    a122 = analyze_episode(chair, max_pen=0.06, eps=1e-3, label="v1.2.2")

    extras = []
    for p in args.extra_steps:
        pp = Path(p)
        if pp.is_file():
            extras.append(
                {
                    "path": str(pp),
                    "v121": analyze_episode(pp, max_pen=0.05, eps=0.0, label="v1.2.1"),
                    "v122": analyze_episode(pp, max_pen=0.06, eps=1e-3, label="v1.2.2"),
                }
            )

    # Acceptance for chair_001 historical: ~89 rescued of ~97 blocked
    rescued_steps = a122["prev_blocked_would_allow"]
    still_block = a122["prev_blocked_would_still_block"]
    chair_ok = (
        a121["wheel_floor_logged_as_robot_env"] >= 80
        and a122["wheel_floor_rescued_to_support"] >= 80
        and rescued_steps >= 80
        and still_block >= 1  # keep some true blocks
        and syn["pass"]
    )

    report = {
        "synthetic": syn,
        "chair_001": {
            "v1.2.1": a121,
            "v1.2.2": a122,
            "delta_blocked_steps_allowed": rescued_steps,
            "delta_blocked_steps_still": still_block,
            "historical_claim_89_of_97": {
                "logged_blocked": a121["n_blocked_exec_logged"],
                "v122_would_allow": rescued_steps,
                "v122_would_still_block": still_block,
            },
        },
        "extras": extras,
        "acceptance_offline": bool(chair_ok),
    }

    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(text + "\n")
        print(f"wrote {outp}")
    print(text)

    # Human summary
    print(
        f"\n[summary] chair_001 blocked={a121['n_blocked_exec_logged']} "
        f"v122_allow={rescued_steps} v122_still={still_block} "
        f"wheel_floor_rescued={a122['wheel_floor_rescued_to_support']} "
        f"synthetic_pass={syn['pass']} offline_ok={chair_ok}",
        file=sys.stderr,
    )
    return 0 if chair_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
