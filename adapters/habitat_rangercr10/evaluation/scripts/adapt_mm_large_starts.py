#!/usr/bin/env python3
# ################################
# VLN adapt: validate/adapt large600 ObjectNav starts for Ranger+CR10 (0.7×)
# ################################
"""Prefer legal original ObjectNav starts; else find_adapted_start neighborhood.

Hard gate: report_initial_penetration after PPO raise z040 arm_q_final.
Does not lower contact standards. Writes adapted list + per-ep spawn JSON.
Requires sim lock (refuses if held).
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
        import magnum as mn
        import numpy as np

        pf = env.sim.pathfinder
        if pf is None or not pf.is_loaded:
            return 0.0
        p = mn.Vector3(float(x), float(floor_y) + 0.1, float(z))
        if not pf.is_navigable(p):
            p = pf.snap_point(p)
            if p is None:
                return -1.0
        return float(pf.distance_to_closest_obstacle(p))
    except Exception:
        return 0.0


def _fast_adapt(
    env,
    ox: float,
    oz: float,
    yaw: float,
    floor_y: float,
    arm_q: List[float],
) -> Optional[dict]:
    """Navmesh-prefilter then contact/pen gate. First legal pose wins."""
    import numpy as np

    from src.spawn_utils import probe_pose_clearance

    radii = (0.4, 0.8, 1.2, 1.6, 2.0, 2.5, 3.0, 3.5, 4.0)
    n_ring = 8
    cands = [(ox, oz)]
    for r in radii:
        for k in range(n_ring):
            ang = 2.0 * math.pi * k / n_ring
            cands.append((ox + r * math.cos(ang), oz + r * math.sin(ang)))

    pf = env.sim.pathfinder
    for x, z in cands:
        clr = 0.0
        try:
            if pf is not None and pf.is_loaded:
                snapped = pf.snap_point(
                    np.array([x, floor_y + 0.1, z], dtype=np.float32)
                )
                if snapped is None:
                    continue
                if math.hypot(float(snapped[0]) - x, float(snapped[2]) - z) > 0.35:
                    continue
                if abs(float(snapped[1]) - floor_y) > 0.35:
                    continue
                x, z = float(snapped[0]), float(snapped[2])
                clr = _nav_clearance(env, x, z, floor_y)
                if clr < 0.25:
                    continue
        except Exception:
            continue
        probe = probe_pose_clearance(env, x, z, yaw, floor_y=floor_y, arm_q=arm_q)
        if not probe.get("ok"):
            continue
        ok, _pen = _pen_ok(env)
        if not ok:
            continue
        return {
            "x": float(probe["x"]),
            "z": float(probe["z"]),
            "yaw": float(yaw),
            "floor_y": floor_y,
            "base_y": float(probe.get("base_y") or env.base_xyz[1]),
            "adapted_episode": math.hypot(x - ox, z - oz) > 0.05,
            "ok": True,
            "offset_from_episode_m": float(math.hypot(x - ox, z - oz)),
            "arm_q_used": list(arm_q),
            "spawn_source": "navmesh_neighborhood",
            "initial_penetration": False,
            "nav_clearance_m": float(clr),
            "contacts": probe.get("contacts"),
        }
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600.json",
    )
    ap.add_argument(
        "--out_list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_adapted.json",
    )
    ap.add_argument(
        "--spawn_dir",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/spawns_large_adapted",
    )
    ap.add_argument(
        "--stats_out",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/large_starts_adapt_stats.json",
    )
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--robot_scale", type=float, default=0.7)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--owner", type=str, default="mm_large_starts_adapt")
    ap.add_argument("--raise_json", type=Path, default=RAISE_JSON)
    args = ap.parse_args()

    _acquire(args.owner)
    try:
        return _run(args)
    finally:
        _release(args.owner)


def _run(args: argparse.Namespace) -> int:
    from experiments.tabletop_views.paths import scene_basis_glb
    from src.constants import ARM_APEXNAV_INIT
    from src.kinematic_demo import RangerCr10KinematicEnv
    from src.spawn_utils import probe_pose_clearance

    raise_arm = list(ARM_APEXNAV_INIT)
    if args.raise_json.is_file():
        rq = json.loads(args.raise_json.read_text()).get("arm_q_final")
        if rq and len(rq) >= 6:
            raise_arm = [float(x) for x in rq[:6]]

    doc = json.loads(args.list.read_text())
    eps = list(doc.get("episodes") or [])
    if args.limit and args.limit > 0:
        eps = eps[: int(args.limit)]

    by_scene: Dict[str, List[dict]] = defaultdict(list)
    for e in eps:
        by_scene[e["scene_filter"]].append(e)

    args.spawn_dir.mkdir(parents=True, exist_ok=True)
    reasons = Counter()
    out_eps: List[dict] = []
    n_orig = n_adapt = n_fail = 0

    for si, (scene, rows) in enumerate(sorted(by_scene.items())):
        glb = str(scene_basis_glb(scene))
        print(f"[scene {si+1}/{len(by_scene)}] {scene} n={len(rows)}")
        env = RangerCr10KinematicEnv(
            scene=glb,
            gpu_device_id=int(args.gpu),
            robot_scale=float(args.robot_scale),
            enable_semantic=False,
        )
        try:
            for e in rows:
                e2 = dict(e)
                pos = e["start_position"]
                rot = e["start_rotation"]
                yaw = _yaw_from_quat(rot)
                floor_y = float(pos[1])
                ox, oz = float(pos[0]), float(pos[2])
                e2["original_start_position"] = list(pos)
                e2["original_start_rotation"] = list(rot)

                # 1) Prefer original ObjectNav start with raise arm
                _place(env, ox, oz, yaw, floor_y, raise_arm)
                probe = probe_pose_clearance(
                    env, ox, oz, yaw, floor_y=floor_y, arm_q=raise_arm
                )
                ok, pen = _pen_ok(env)
                source = "original_objectnav"
                spawn = {
                    "x": float(env.base_xyz[0]),
                    "z": float(env.base_xyz[2]),
                    "yaw": float(yaw),
                    "floor_y": floor_y,
                    "base_y": float(env.base_xyz[1]),
                    "adapted_episode": False,
                    "ok": bool(probe.get("ok") and ok),
                    "offset_from_episode_m": 0.0,
                    "arm_q_used": list(raise_arm),
                    "spawn_source": source,
                    "initial_penetration": bool(pen.get("initial_penetration")),
                }

                if not (probe.get("ok") and ok):
                    # 2) Fast navmesh-neighborhood adapt (reuses probe + pen gate)
                    adapted = _fast_adapt(env, ox, oz, yaw, floor_y, raise_arm)
                    if adapted is not None:
                        source = str(adapted.get("spawn_source") or "navmesh_neighborhood")
                        spawn = adapted
                        n_adapt += 1
                        reasons["adapted_ok"] += 1
                    else:
                        n_fail += 1
                        reasons["adapt_failed_penetration_or_probe"] += 1
                        e2["validation_status"] = "invalid_spawn"
                        e2["start_position"] = list(pos)
                        e2["start_rotation"] = list(rot)
                        e2["adapted_spawn"] = None
                        e2["force_spawn_json"] = None
                        e2["spawn_reject"] = {
                            "original_pen": bool(pen.get("initial_penetration")),
                            "original_probe_ok": bool(probe.get("ok")),
                        }
                        out_eps.append(e2)
                        print(f"  [{e['id']}] FAIL", flush=True)
                        continue
                else:
                    n_orig += 1
                    reasons["original_ok"] += 1

                # Write spawn file + update episode fields used by batch
                sp_path = args.spawn_dir / f"{e['id']}.json"
                sp_path.write_text(
                    json.dumps(
                        {
                            "spawn": spawn,
                            "original_start_position": list(pos),
                            "original_start_rotation": list(rot),
                            "episode_id": e.get("episode_id"),
                            "scene_filter": scene,
                            "object_category": e.get("object_category"),
                            "raise_json": str(args.raise_json),
                        },
                        indent=2,
                    )
                    + "\n"
                )
                # Formal start = validated pose (quaternion kept; yaw from original)
                e2["start_position"] = [
                    float(spawn["x"]),
                    float(spawn["floor_y"]),
                    float(spawn["z"]),
                ]
                e2["start_rotation"] = list(rot)
                e2["adapted_spawn"] = spawn
                e2["force_spawn_json"] = str(sp_path)
                e2["validation_status"] = "habitat_ok"
                e2["spawn_source"] = source
                out_eps.append(e2)
                print(
                    f"  [{e['id']}] {source} offset={spawn.get('offset_from_episode_m'):.2f} "
                    f"ok_so_far={n_orig + n_adapt} fail={n_fail}",
                    flush=True,
                )
        finally:
            try:
                env.close()
            except Exception:
                pass

    # Preserve original category order from input list ids
    by_id = {e["id"]: e for e in out_eps}
    ordered = [by_id[e["id"]] for e in eps if e["id"] in by_id]

    out_doc = dict(doc)
    out_doc["name"] = "mm_objectnav_1000_v1_large600_adapted"
    out_doc["episodes"] = ordered
    out_doc["n_total"] = len(ordered)
    out_doc["adapt_note"] = (
        "original preferred; else find_adapted_start; gate=report_initial_penetration "
        "after PPO raise z040 arm_q_final; robot_scale=0.7"
    )
    args.out_list.parent.mkdir(parents=True, exist_ok=True)
    args.out_list.write_text(json.dumps(out_doc, indent=2) + "\n")

    n_ok = sum(1 for e in ordered if e.get("validation_status") == "habitat_ok")
    stats = {
        "n_input": len(eps),
        "n_habitat_ok": n_ok,
        "n_original_ok": n_orig,
        "n_adapted_ok": n_adapt,
        "n_failed": n_fail,
        "gap_vs_600": max(0, 600 - n_ok),
        "reject_or_status": dict(reasons),
        "out_list": str(args.out_list),
        "out_list_sha256": _sha(args.out_list),
        "raise_json": str(args.raise_json),
        "raise_json_sha256": _sha(args.raise_json) if args.raise_json.is_file() else None,
        "robot_scale": float(args.robot_scale),
    }
    args.stats_out.parent.mkdir(parents=True, exist_ok=True)
    args.stats_out.write_text(json.dumps(stats, indent=2) + "\n")
    # also write only-ok list for formal batch
    ok_only = [e for e in ordered if e.get("validation_status") == "habitat_ok"]
    ok_path = args.out_list.with_name(args.out_list.stem + "_ok_only.json")
    ok_doc = dict(out_doc)
    ok_doc["episodes"] = ok_only
    ok_doc["n_total"] = len(ok_only)
    ok_doc["name"] = "mm_objectnav_1000_v1_large600_adapted_ok"
    ok_path.write_text(json.dumps(ok_doc, indent=2) + "\n")
    stats["ok_only_path"] = str(ok_path)
    stats["ok_only_sha256"] = _sha(ok_path)
    args.stats_out.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    if n_ok < 600:
        print(f"[GAP] legal large tasks={n_ok}/600; do not lower standards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
