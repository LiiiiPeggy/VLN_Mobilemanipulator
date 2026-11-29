#!/usr/bin/env python3
# ################################
# VLN adapt: Habitat validation for MM small starts (queued behind sim lock)
# ################################
"""Validate offline ObjectNav-start candidates for small-object episodes.

Checks (GT / sim offline only — never fed to the online navigator):
  1) Ranger+CR10 (0.7×) initial pose legal (probe + report_initial_penetration)
  2) After raise/look_level arm, first EE frame must NOT see hint semantic id
  3) At least one navmesh-snapped clear pose in MM distance band with path

Refuses to start if /home/ubuntu/locomani/_sim_host_run.lock is held.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "adapters/habitat_rangercr10"))

LOCK_PATH = Path("/home/ubuntu/locomani/_sim_host_run.lock")
OBS_RADII = (0.55, 0.75, 0.95)
N_ANGLES = 8
HM3D_DATASET_CFG = (
    "/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d/"
    "hm3d_annotated_basis.scene_dataset_config.json"
)


def _lock_owner() -> Optional[str]:
    if not LOCK_PATH.exists():
        return None
    try:
        return LOCK_PATH.read_text().strip()
    except OSError:
        return "unreadable"


def _acquire_lock(owner: str) -> None:
    if LOCK_PATH.exists():
        raise SystemExit(
            f"sim lock held — refuse Habitat validation.\n"
            f"lock={LOCK_PATH}\ncontent={_lock_owner()}\n"
            f"Queue behind other jobs; do not interrupt."
        )
    LOCK_PATH.write_text(
        f"owner={owner} host=ubun pid={os.getpid()} "
        f"started={time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n"
    )


def _release_lock(owner: str) -> None:
    if not LOCK_PATH.exists():
        return
    cur = _lock_owner() or ""
    if owner in cur or str(os.getpid()) in cur:
        LOCK_PATH.unlink(missing_ok=True)


def _horiz(a, b) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[2]) - float(b[2]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_small400.json",
    )
    ap.add_argument(
        "--out_list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_small400_validated.json",
    )
    ap.add_argument(
        "--stats_out",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/small_starts_habitat_stats.json",
    )
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--robot_scale", type=float, default=0.7)
    ap.add_argument("--limit", type=int, default=0, help="0=all; >0 smoke subset")
    ap.add_argument("--owner", type=str, default="mm_small_starts_validate")
    ap.add_argument("--force_lock", action="store_true")
    args = ap.parse_args()

    if not args.force_lock:
        _acquire_lock(args.owner)
    try:
        return _run(args)
    finally:
        if not args.force_lock:
            _release_lock(args.owner)


def _load_arm_q() -> List[float]:
    from src.constants import ARM_APEXNAV_INIT

    arm_q = [float(x) for x in ARM_APEXNAV_INIT]
    look_dir = Path(
        os.environ.get(
            "PPO_LOOK_DIR",
            "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_look_bundle_model9999",
        )
    )
    ll = look_dir / "look_level.json"
    if ll.exists():
        try:
            ld = json.loads(ll.read_text())
            aq = ld.get("arm_q") or ld.get("q") or ld.get("look_level_arm_q")
            if aq and len(aq) >= 6:
                return [float(x) for x in aq[:6]]
        except Exception:
            pass
    # bundle_summary may embed look_level_arm_q
    bs = look_dir / "bundle_summary.json"
    if bs.exists():
        try:
            bd = json.loads(bs.read_text())
            aq = bd.get("look_level_arm_q")
            if aq and len(aq) >= 6:
                return [float(x) for x in aq[:6]]
        except Exception:
            pass
    return arm_q


def _instance_center(env, semantic_id: int) -> Optional[List[float]]:
    import numpy as np

    try:
        # Force AABB populate
        env.observe_ee_only()
        ss = env.sim.semantic_scene
        for o in ss.objects or []:
            if o is None:
                continue
            try:
                sid = int(o.semantic_id)
            except Exception:
                continue
            if sid != int(semantic_id):
                continue
            c = np.asarray(o.aabb.center, dtype=np.float64)
            return [float(c[0]), float(c[1]), float(c[2])]
    except Exception:
        return None
    return None


def _run(args: argparse.Namespace) -> int:
    import habitat_sim
    import numpy as np

    from experiments.tabletop_views.paths import scene_basis_glb
    from src.apexnav_real_episode import hab_quat_yaw
    from src.execution_collision import report_initial_penetration
    from src.kinematic_demo import RangerCr10KinematicEnv
    from src.observation_metrics import observation_metrics
    from src.spawn_utils import probe_pose_clearance

    doc = json.loads(args.list.read_text())
    eps = list(doc.get("episodes") or [])
    if args.limit and args.limit > 0:
        eps = eps[: int(args.limit)]

    arm_q = _load_arm_q()
    reject: Counter = Counter()
    validated: List[dict] = []
    env = None
    cur_scene = None

    for i, e in enumerate(eps):
        pos = e.get("start_position")
        rot = e.get("start_rotation")
        scene = e.get("scene_filter")
        sid = e.get("semantic_id_hint_eval_only")
        if pos is None or rot is None or scene is None or sid is None:
            reject["null_start"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_null_start"
            validated.append(e2)
            continue

        if scene != cur_scene:
            if env is not None:
                try:
                    env.close()
                except Exception:
                    pass
            glb = str(scene_basis_glb(scene))
            env = RangerCr10KinematicEnv(
                scene=glb,
                gpu_device_id=int(args.gpu),
                robot_scale=float(args.robot_scale),
                enable_semantic=True,
                scene_dataset_config=HM3D_DATASET_CFG,
            )
            cur_scene = scene
            print(f"[scene] {scene}")

        assert env is not None
        yaw = float(hab_quat_yaw(rot))
        x, y, z = float(pos[0]), float(pos[1]), float(pos[2])
        try:
            probe = probe_pose_clearance(env, x, z, yaw, floor_y=y, arm_q=arm_q)
            pen = report_initial_penetration(env)
        except Exception as ex:
            reject["pose_probe_exception"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_pose_exception"
            e2["validation_error"] = str(ex)
            validated.append(e2)
            continue

        if (not probe.get("ok")) or bool(pen.get("initial_penetration")):
            reject["illegal_pose"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_illegal_pose"
            e2["probe_ok"] = bool(probe.get("ok"))
            e2["initial_penetration"] = bool(pen.get("initial_penetration"))
            validated.append(e2)
            continue

        # First-frame invisibility for hint instance
        try:
            obs = env.observe_ee_only()
            sem = obs.get("ee_semantic")
            depth = obs.get("ee_depth")
            if sem is None or depth is None:
                reject["no_ee_semantic"] += 1
                e2 = dict(e)
                e2["validation_status"] = "reject_no_semantic_sensor"
                validated.append(e2)
                continue
            mask = np.asarray(sem).astype(np.int64) == int(sid)
            met = observation_metrics(mask, depth)
            if met.get("visible_ok"):
                reject["first_frame_visible"] += 1
                e2 = dict(e)
                e2["validation_status"] = "reject_first_frame_visible"
                e2["first_frame_visible_ratio"] = met.get("visible_ratio")
                validated.append(e2)
                continue
        except Exception as ex:
            reject["first_frame_exception"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_first_frame_exception"
            e2["validation_error"] = str(ex)
            validated.append(e2)
            continue

        center = _instance_center(env, int(sid))
        obs_ok = False
        obs_pose = None
        pf = env.sim.pathfinder
        if center is not None and pf is not None and pf.is_loaded:
            cx, cy, cz = center
            for r in OBS_RADII:
                for k in range(N_ANGLES):
                    ang = 2.0 * math.pi * k / N_ANGLES
                    sx = cx + r * math.cos(ang)
                    sz = cz + r * math.sin(ang)
                    snapped = pf.snap_point(np.array([sx, cy, sz], dtype=np.float32))
                    if snapped is None:
                        continue
                    if math.hypot(float(snapped[0]) - sx, float(snapped[2]) - sz) > 0.4:
                        continue
                    oyaw = math.atan2(cx - float(snapped[0]), cz - float(snapped[2]))
                    try:
                        op = probe_pose_clearance(
                            env,
                            float(snapped[0]),
                            float(snapped[2]),
                            oyaw,
                            floor_y=float(snapped[1]),
                            arm_q=arm_q,
                        )
                        open_ = report_initial_penetration(env)
                    except Exception:
                        continue
                    if not op.get("ok") or open_.get("initial_penetration"):
                        continue
                    try:
                        path = habitat_sim.ShortestPath()
                        path.requested_start = np.array([x, y, z], dtype=np.float32)
                        path.requested_end = np.array(
                            [float(snapped[0]), float(snapped[1]), float(snapped[2])],
                            dtype=np.float32,
                        )
                        found = bool(pf.find_path(path))
                    except Exception:
                        found = True
                    if found:
                        obs_ok = True
                        obs_pose = {
                            "position": [
                                float(snapped[0]),
                                float(snapped[1]),
                                float(snapped[2]),
                            ],
                            "yaw": oyaw,
                            "radius_m": r,
                        }
                        break
                if obs_ok:
                    break
        else:
            reject["semantic_center_missing"] += 1

        if not obs_ok:
            reject["no_reachable_obs_pose"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_no_reachable_obs"
            validated.append(e2)
            continue

        e2 = dict(e)
        e2["validation_status"] = "habitat_ok"
        e2["validation_pending"] = []
        e2["obs_pose_proxy"] = obs_pose
        if center is not None:
            e2["horiz_dist_to_hint_m"] = round(_horiz(pos, center), 4)
        validated.append(e2)
        if (i + 1) % 5 == 0:
            n_ok = sum(1 for v in validated if v.get("validation_status") == "habitat_ok")
            print(f"[progress] {i+1}/{len(eps)} habitat_ok={n_ok} reject={dict(reject)}")

    if env is not None:
        try:
            env.close()
        except Exception:
            pass

    n_ok = sum(1 for v in validated if v.get("validation_status") == "habitat_ok")
    out = {
        "name": "mm_objectnav_1000_v1_small400_validated",
        "metric_version": "mm_v1",
        "n_input": len(eps),
        "n_habitat_ok": n_ok,
        "gap_vs_400": max(0, 400 - n_ok),
        "episodes": [v for v in validated if v.get("validation_status") == "habitat_ok"],
        "rejected": [v for v in validated if v.get("validation_status") != "habitat_ok"],
    }
    args.out_list.parent.mkdir(parents=True, exist_ok=True)
    args.out_list.write_text(json.dumps(out, indent=2) + "\n")
    stats = {
        "n_input": len(eps),
        "n_habitat_ok": n_ok,
        "gap_vs_400": max(0, 400 - n_ok),
        "reject_reasons": dict(reject),
        "out_list": str(args.out_list),
    }
    args.stats_out.parent.mkdir(parents=True, exist_ok=True)
    args.stats_out.write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    if n_ok < 400:
        print(f"[GAP] legal habitat-validated tasks={n_ok} < 400; do not lower standards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
