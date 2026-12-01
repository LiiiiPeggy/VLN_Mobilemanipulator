#!/usr/bin/env python3
# ################################
# VLN adapt: fill large600 legal-start gap without lowering collision gates.
# ################################
"""Keep existing 553 habitat_ok starts; sample new navmesh starts per category.

Rules (unchanged standards):
- Ranger+CR10 0.7× + PPO raise z040 pass report_initial_penetration
- ≥2.0 m from nearest same-category goal position (episode start of donors /
  object center proxy from original episode start of legal peers is NOT used;
  we use donor episode goals when present, else object viewpoint proxy)
- Same scene + same floor band as a donor legal episode
- Pathfinder connectivity to a navigable point near the donor start/goal
- Disclose instance reuse when reusing donor object_id / scene

Does not overwrite historical adapted / ok_only lists.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "adapters/habitat_rangercr10"))

LOCK_PATH = Path("/home/ubuntu/locomani/_sim_host_run.lock")
RAISE_JSON = Path(
    "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage410d_z040.json"
)

TARGET_PER_CAT = {
    "chair": 100,
    "bed": 100,
    "sofa": 100,
    "plant": 100,
    "toilet": 100,
    "tv_monitor": 100,
}
MIN_GOAL_DIST_M = 2.0


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def _lock_owner() -> Optional[str]:
    if not LOCK_PATH.exists():
        return None
    try:
        return LOCK_PATH.read_text().strip()
    except OSError:
        return "unreadable"


def _acquire(owner: str) -> None:
    if LOCK_PATH.exists():
        raise SystemExit(f"sim lock held:\n{_lock_owner()}")
    LOCK_PATH.write_text(
        f"owner={owner} host=ubun pid={os.getpid()} "
        f"started={time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n"
    )


def _release(owner: str) -> None:
    if not LOCK_PATH.exists():
        return
    cur = _lock_owner() or ""
    if owner in cur or str(os.getpid()) in cur:
        LOCK_PATH.unlink(missing_ok=True)


def _yaw_from_quat(q) -> float:
    from src.apexnav_real_episode import hab_quat_yaw

    return float(hab_quat_yaw(q))


def _quat_from_yaw(yaw: float) -> List[float]:
    # Habitat agent quat xyzw with yaw about +Y: (0, sin(y/2), 0, cos(y/2))
    return [0.0, math.sin(yaw / 2.0), 0.0, math.cos(yaw / 2.0)]


def _place(env, x, z, yaw, floor_y, arm_q) -> None:
    env.set_base_pose(
        float(x),
        float(z),
        float(yaw),
        y=float(floor_y) + float(env.default_base_y),
        floor_y=float(floor_y),
        snap_wheels=True,
        update_wheel_joints=False,
    )
    env.set_arm_joints(arm_q)


def _pen_ok(env) -> Tuple[bool, dict]:
    from src.execution_collision import report_initial_penetration

    pen = report_initial_penetration(env)
    return (not bool(pen.get("initial_penetration"))), pen


def _nav_clearance(env, x: float, z: float, floor_y: float) -> float:
    try:
        import numpy as np

        pf = env.sim.pathfinder
        if pf is None or not pf.is_loaded:
            return 0.0
        p = np.array([float(x), float(floor_y) + 0.1, float(z)], dtype=np.float32)
        if not pf.is_navigable(p):
            p = pf.snap_point(p)
            if p is None:
                return -1.0
        return float(pf.distance_to_closest_obstacle(p))
    except Exception:
        return 0.0


def _path_connected(env, x0, z0, x1, z1, floor_y: float) -> bool:
    try:
        import numpy as np
        import habitat_sim

        pf = env.sim.pathfinder
        if pf is None or not pf.is_loaded:
            return False
        a = np.array([float(x0), float(floor_y) + 0.1, float(z0)], dtype=np.float32)
        b = np.array([float(x1), float(floor_y) + 0.1, float(z1)], dtype=np.float32)
        a = pf.snap_point(a)
        b = pf.snap_point(b)
        if a is None or b is None:
            return False
        path = habitat_sim.ShortestPath()
        path.requested_start = a
        path.requested_end = b
        ok = bool(pf.find_path(path))
        return ok and float(getattr(path, "geodesic_distance", 1e9)) < 1e8
    except Exception:
        return False


def _goal_xy(e: dict) -> Optional[Tuple[float, float]]:
    """Best-effort goal xz: adapted goals field or original start of goal episode."""
    goals = e.get("goals") or []
    if goals:
        g0 = goals[0]
        pos = g0.get("position") or g0.get("view_points", [{}])[0].get("agent_state", {}).get(
            "position"
        )
        if pos is not None and len(pos) >= 3:
            return float(pos[0]), float(pos[2])
    # Fallback: use episode start as weak proxy only for distance floor vs peers —
    # for fill we also store object viewpoint from n_view if present.
    vp = e.get("goal_position")
    if vp is not None and len(vp) >= 3:
        return float(vp[0]), float(vp[2])
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--ok_list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_adapted_ok_only.json",
    )
    ap.add_argument(
        "--out_list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json",
    )
    ap.add_argument(
        "--spawn_dir",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/spawns_large_final_fill",
    )
    ap.add_argument(
        "--stats_out",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/large_starts_fill_stats.json",
    )
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--robot_scale", type=float, default=0.7)
    ap.add_argument("--owner", type=str, default="mm_large_starts_fill")
    ap.add_argument("--raise_json", type=Path, default=RAISE_JSON)
    ap.add_argument("--max_tries_per_cat", type=int, default=400)
    args = ap.parse_args()

    _acquire(args.owner)
    try:
        return _run(args)
    finally:
        _release(args.owner)


def _run(args: argparse.Namespace) -> int:
    import numpy as np

    from experiments.tabletop_views.paths import scene_basis_glb
    from src.constants import ARM_APEXNAV_INIT
    from src.kinematic_demo import RangerCr10KinematicEnv
    from src.spawn_utils import probe_pose_clearance

    raise_arm = list(ARM_APEXNAV_INIT)
    if args.raise_json.is_file():
        rq = json.loads(args.raise_json.read_text()).get("arm_q_final")
        if rq and len(rq) >= 6:
            raise_arm = [float(x) for x in rq[:6]]

    doc = json.loads(args.ok_list.read_text())
    base_eps: List[dict] = [dict(e) for e in (doc.get("episodes") or [])]
    by_cat: Dict[str, List[dict]] = defaultdict(list)
    for e in base_eps:
        cat = str(e.get("object_category") or e.get("category"))
        by_cat[cat].append(e)

    need: Dict[str, int] = {}
    for cat, tgt in TARGET_PER_CAT.items():
        have = len(by_cat.get(cat, []))
        need[cat] = max(0, int(tgt) - have)
    print("[need]", need, flush=True)

    args.spawn_dir.mkdir(parents=True, exist_ok=True)
    filled: List[dict] = []
    reasons = Counter()
    reuse_counts: Counter = Counter()

    # Group donors by scene for env reuse
    donors_by_scene: Dict[str, List[dict]] = defaultdict(list)
    for cat, rows in by_cat.items():
        if need.get(cat, 0) <= 0:
            continue
        for e in rows:
            donors_by_scene[e["scene_filter"]].append(e)

    # Also allow sampling in scenes that appear in ok_list for deficit cats
    for scene, donors in sorted(donors_by_scene.items()):
        deficit_cats = {
            str(d.get("object_category") or d.get("category"))
            for d in donors
            if need.get(str(d.get("object_category") or d.get("category")), 0) > 0
        }
        if not deficit_cats:
            continue
        glb = str(scene_basis_glb(scene))
        print(f"[scene] {scene} deficit_cats={sorted(deficit_cats)}", flush=True)
        env = RangerCr10KinematicEnv(
            scene=glb,
            gpu_device_id=int(args.gpu),
            robot_scale=float(args.robot_scale),
            enable_semantic=False,
        )
        try:
            pf = env.sim.pathfinder
            for cat in sorted(deficit_cats):
                if need[cat] <= 0:
                    continue
                cat_donors = [
                    d
                    for d in donors
                    if str(d.get("object_category") or d.get("category")) == cat
                ]
                tries = 0
                while need[cat] > 0 and tries < int(args.max_tries_per_cat):
                    tries += 1
                    donor = cat_donors[tries % len(cat_donors)]
                    dpos = donor["start_position"]
                    floor_y = float(dpos[1])
                    dx, dz = float(dpos[0]), float(dpos[2])
                    yaw0 = _yaw_from_quat(donor["start_rotation"])
                    goal = _goal_xy(donor)
                    # Sample around donor start on same floor
                    r = 1.5 + (tries % 12) * 0.35
                    ang = (tries * 2.399963) % (2.0 * math.pi)  # golden-angle-ish
                    sx = dx + r * math.cos(ang)
                    sz = dz + r * math.sin(ang)
                    yaw = yaw0 + ((tries % 8) - 3.5) * 0.2
                    if pf is not None and pf.is_loaded:
                        snapped = pf.snap_point(
                            np.array([sx, floor_y + 0.1, sz], dtype=np.float32)
                        )
                        if snapped is None:
                            reasons["snap_fail"] += 1
                            continue
                        if abs(float(snapped[1]) - floor_y) > 0.35:
                            reasons["floor_mismatch"] += 1
                            continue
                        if math.hypot(float(snapped[0]) - sx, float(snapped[2]) - sz) > 0.4:
                            reasons["snap_far"] += 1
                            continue
                        sx, sz = float(snapped[0]), float(snapped[2])
                        # Same-floor band vs donor
                        if abs(float(snapped[1]) - floor_y) > 0.35:
                            reasons["floor_band"] += 1
                            continue
                    clr = _nav_clearance(env, sx, sz, floor_y)
                    if clr < 0.25:
                        reasons["nav_clearance"] += 1
                        continue
                    # ≥2 m from nearest same-cat goal (donor goals + all ok goals in scene)
                    g_pts = []
                    for peer in by_cat[cat]:
                        if peer.get("scene_filter") != scene:
                            continue
                        gp = _goal_xy(peer)
                        if gp is not None:
                            g_pts.append(gp)
                    if goal is not None:
                        g_pts.append(goal)
                    # Keep ≥0.75 m from existing same-cat starts in scene
                    too_close_start = False
                    for peer in list(by_cat[cat]) + filled:
                        if peer.get("scene_filter") != scene:
                            continue
                        if str(peer.get("object_category") or peer.get("category")) != cat:
                            continue
                        p = peer["start_position"]
                        if abs(float(p[1]) - floor_y) > 0.4:
                            continue
                        if math.hypot(float(p[0]) - sx, float(p[2]) - sz) < 0.75:
                            too_close_start = True
                            break
                    if too_close_start:
                        reasons["dup_start"] += 1
                        continue
                    min_g = None
                    for gx, gz in g_pts:
                        d = math.hypot(gx - sx, gz - sz)
                        min_g = d if min_g is None else min(min_g, d)
                    if min_g is not None and min_g < MIN_GOAL_DIST_M:
                        reasons["goal_too_close"] += 1
                        continue
                    # Connectivity to donor start (navigable approach)
                    if not _path_connected(env, sx, sz, dx, dz, floor_y):
                        reasons["not_connected"] += 1
                        continue
                    probe = probe_pose_clearance(
                        env, sx, sz, yaw, floor_y=floor_y, arm_q=raise_arm
                    )
                    if not probe.get("ok"):
                        reasons["probe_fail"] += 1
                        continue
                    ok, pen = _pen_ok(env)
                    if not ok:
                        reasons["penetration"] += 1
                        continue
                    # Accept
                    idx = TARGET_PER_CAT[cat] - need[cat]
                    new_id = f"large_{cat}_fill_{idx:03d}"
                    rot = _quat_from_yaw(yaw)
                    spawn = {
                        "x": float(probe["x"]),
                        "z": float(probe["z"]),
                        "yaw": float(yaw),
                        "floor_y": floor_y,
                        "base_y": float(probe.get("base_y") or env.base_xyz[1]),
                        "adapted_episode": True,
                        "ok": True,
                        "offset_from_episode_m": float(math.hypot(sx - dx, sz - dz)),
                        "arm_q_used": list(raise_arm),
                        "spawn_source": "navmesh_fill_gap",
                        "initial_penetration": False,
                        "nav_clearance_m": float(clr),
                        "min_goal_dist_m": float(min_g) if min_g is not None else None,
                        "donor_id": donor.get("id"),
                        "donor_object_id": donor.get("object_id"),
                        "instance_reuse": True,
                    }
                    sp_path = args.spawn_dir / f"{new_id}.json"
                    sp_path.write_text(
                        json.dumps(
                            {
                                "spawn": spawn,
                                "donor_id": donor.get("id"),
                                "scene_filter": scene,
                                "object_category": cat,
                                "raise_json": str(args.raise_json),
                            },
                            indent=2,
                        )
                        + "\n"
                    )
                    e_new = {
                        "id": new_id,
                        "episode_id": str(donor.get("episode_id")),
                        "scene_id": donor.get("scene_id"),
                        "scene_filter": scene,
                        "object_category": cat,
                        "category": cat,
                        "task_group": "large",
                        "dataset_source": donor.get("dataset_source"),
                        "start_position": [
                            float(spawn["x"]),
                            float(floor_y),
                            float(spawn["z"]),
                        ],
                        "start_rotation": rot,
                        "object_id": donor.get("object_id"),
                        "n_view_points": donor.get("n_view_points"),
                        "random_seed": donor.get("random_seed"),
                        "shortfall_note": "navmesh_fill_to_100_per_cat",
                        "original_start_position": list(donor.get("start_position")),
                        "original_start_rotation": list(donor.get("start_rotation")),
                        "adapted_spawn": spawn,
                        "force_spawn_json": str(sp_path),
                        "validation_status": "habitat_ok",
                        "spawn_source": "navmesh_fill_gap",
                        "fill_meta": {
                            "donor_id": donor.get("id"),
                            "instance_reuse": True,
                            "min_goal_dist_m": spawn.get("min_goal_dist_m"),
                        },
                    }
                    filled.append(e_new)
                    by_cat[cat].append(e_new)
                    need[cat] -= 1
                    reuse_counts[f"{scene}:{donor.get('object_id')}"] += 1
                    reasons["filled_ok"] += 1
                    print(
                        f"  [+] {new_id} donor={donor.get('id')} "
                        f"need_left={need[cat]} tries={tries}",
                        flush=True,
                    )
        finally:
            try:
                env.close()
            except Exception:
                pass

    final_eps = list(base_eps) + filled
    # Stable order: by category target order then id
    cat_order = list(TARGET_PER_CAT.keys())

    def _sort_key(e: dict):
        c = str(e.get("object_category") or e.get("category"))
        return (cat_order.index(c) if c in cat_order else 99, str(e.get("id")))

    final_eps = sorted(final_eps, key=_sort_key)
    per_cat = Counter(
        str(e.get("object_category") or e.get("category")) for e in final_eps
    )

    out_doc = dict(doc)
    out_doc["name"] = "mm_objectnav_1000_v1_large600_final"
    out_doc["episodes"] = final_eps
    out_doc["n_total"] = len(final_eps)
    out_doc["per_category"] = {k: int(per_cat.get(k, 0)) for k in TARGET_PER_CAT}
    out_doc["fill_note"] = (
        "Kept 553 habitat_ok; filled via navmesh_fill_gap on same scene/floor; "
        "pen gate + ≥2m goal dist + pathfinder connectivity; instance reuse disclosed."
    )
    out_doc["base_ok_list"] = str(args.ok_list)
    out_doc["base_ok_sha256"] = _sha(args.ok_list)
    args.out_list.parent.mkdir(parents=True, exist_ok=True)
    args.out_list.write_text(json.dumps(out_doc, indent=2) + "\n")
    out_sha = _sha(args.out_list)
    out_doc["list_sha256"] = out_sha
    args.out_list.write_text(json.dumps(out_doc, indent=2) + "\n")
    out_sha = _sha(args.out_list)

    gap = {c: max(0, TARGET_PER_CAT[c] - per_cat.get(c, 0)) for c in TARGET_PER_CAT}
    stats = {
        "n_base_ok": len(base_eps),
        "n_filled": len(filled),
        "n_final": len(final_eps),
        "per_category": dict(per_cat),
        "gap_remaining": gap,
        "reasons": dict(reasons),
        "instance_reuse_counts": dict(reuse_counts),
        "out_list": str(args.out_list),
        "out_list_sha256": out_sha,
        "raise_json_sha256": _sha(args.raise_json) if args.raise_json.is_file() else None,
        "robot_scale": float(args.robot_scale),
        "min_goal_dist_m": MIN_GOAL_DIST_M,
    }
    args.stats_out.parent.mkdir(parents=True, exist_ok=True)
    args.stats_out.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    if sum(gap.values()) > 0:
        print(f"[GAP] still short {gap}; do not fabricate.", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
