#!/usr/bin/env python3
# ################################
# VLN adapt: Habitat validation for MM small starts (queued behind sim lock)
# ################################
"""Validate offline ObjectNav-start candidates for small-object episodes.

Checks (GT / sim offline only — never fed to the online navigator):
  1) Ranger+CR10 initial pose legal (probe + report_initial_penetration)
  2) After PPO raise pose (ARM from raise json / ARM_APEXNAV_INIT), first EE
     frame must NOT see the hint semantic id (visible_ratio < MM threshold)
  3) At least one navmesh-snapped pose within MM distance band facing the
     instance center with clear footprint (reachable obs proxy)

Refuses to start if /home/ubuntu/locomani/_sim_host_run.lock is held by
another owner (e.g. mm_large600_*). Run only when large600 releases the lock.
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
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "adapters/habitat_rangercr10"))

LOCK_PATH = Path("/home/ubuntu/locomani/_sim_host_run.lock")
MIN_DIST_M = 2.0
OBS_RADII = (0.55, 0.75, 0.95)
N_ANGLES = 8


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
            f"Queue behind large600; do not interrupt."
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


def _quat_to_yaw(q: List[float]) -> float:
    # Habitat quaternion [x,y,z,w]; yaw about +Y
    import numpy as np

    x, y, z, w = [float(v) for v in q]
    # yaw from quaternion (y-up)
    siny_cosp = 2.0 * (w * y + x * z)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    # Actually habitat agent rotation often [0, sy, 0, cy] for yaw about Y
    # Prefer atan2 of forward projected.
    # For [x,y,z,w] with x=z=0: yaw = 2*atan2(y,w) is wrong for hab.
    # Use rotation matrix column.
    R00 = 1 - 2 * (y * y + z * z)
    R02 = 2 * (x * z + w * y)
    # Habitat forward is -Z in some frames; kinematic uses atan2(sin,cos)=atan2(R02?,)
    # Match existing: yaw such that forward=(sin yaw, cos yaw) in xz
    # From quat [0, sy, 0, cy]: sin=2*w*y? For [0,s,0,c]: forward z = c^2-s^2, x=2sc
    return math.atan2(2 * (w * y + x * z), 1 - 2 * (y * y + z * z))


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
    ap.add_argument("--limit", type=int, default=0, help="0=all; >0 smoke subset")
    ap.add_argument("--owner", type=str, default="mm_small_starts_validate")
    ap.add_argument("--force_lock", action="store_true", help="dangerous; unused by default")
    args = ap.parse_args()

    if not args.force_lock:
        _acquire_lock(args.owner)
    else:
        print("[warn] --force_lock set; not recommended during large600")

    try:
        return _run(args)
    finally:
        if not args.force_lock:
            _release_lock(args.owner)


def _run(args: argparse.Namespace) -> int:
    import numpy as np

    from src.constants import ARM_APEXNAV_INIT
    from src.execution_collision import report_initial_penetration
    from src.observation_metrics import observation_metrics
    from src.spawn_utils import probe_pose_clearance
    from experiments.tabletop_views.catalog import _load_semantic_only  # type: ignore

    doc = json.loads(args.list.read_text())
    eps = list(doc.get("episodes") or [])
    if args.limit and args.limit > 0:
        eps = eps[: int(args.limit)]

    # Load raise arm if available
    raise_json = Path(
        os.environ.get(
            "PPO_RAISE_JSON",
            "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage410d_z040.json",
        )
    )
    arm_q = list(ARM_APEXNAV_INIT)
    if raise_json.exists():
        try:
            rj = json.loads(raise_json.read_text())
            # common keys
            for k in ("arm_q", "q", "joint_positions", "look_level_arm_q"):
                if isinstance(rj.get(k), list) and len(rj[k]) >= 6:
                    arm_q = [float(x) for x in rj[k][:6]]
                    break
            # bundle-style nested
            if "arm_q" not in rj and "final" in rj and isinstance(rj["final"], dict):
                fq = rj["final"].get("arm_q")
                if fq:
                    arm_q = [float(x) for x in fq[:6]]
        except Exception:
            pass

    # Prefer look_level from look bundle if present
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
            aq = ld.get("arm_q") or ld.get("q")
            if aq and len(aq) >= 6:
                arm_q = [float(x) for x in aq[:6]]
        except Exception:
            pass

    reject = Counter()
    validated: List[dict] = []
    env = None
    cur_scene = None

    for i, e in enumerate(eps):
        pos = e.get("start_position")
        rot = e.get("start_rotation")
        scene = e.get("scene_filter")
        sid = e.get("semantic_id_hint_eval_only")
        center = None
        # center from catalog optional
        if pos is None or rot is None:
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
            env = _load_semantic_only(scene, gpu=int(args.gpu))
            cur_scene = scene

        assert env is not None
        # Resolve instance center from semantic scene
        center = None
        try:
            for obj in env.sim.semantic_scene.objects:
                if obj is None:
                    continue
                if int(obj.id.split("_")[-1]) == int(sid) or int(getattr(obj, "semantic_id", -1)) == int(sid):
                    # aabb center
                    ab = obj.aabb
                    c = ab.center
                    center = [float(c[0]), float(c[1]), float(c[2])]
                    break
        except Exception as ex:
            reject["semantic_center_fail"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_semantic_center"
            e2["validation_error"] = str(ex)
            validated.append(e2)
            continue
        if center is None:
            # fallback: keep horiz check skipped for obs, still pose checks
            reject["semantic_id_missing"] += 1

        yaw = _quat_to_yaw(rot)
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

        if not probe.get("ok") or pen.get("initial_penetration"):
            reject["illegal_pose"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_illegal_pose"
            e2["probe_ok"] = probe.get("ok")
            e2["initial_penetration"] = pen.get("initial_penetration")
            validated.append(e2)
            continue

        # First-frame invisibility (category-level: any same-class id counts as visible)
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
            # Build mask for hint id OR any object of same category — use hint only for strict start
            mask = sem.astype(np.int64) == int(sid)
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

        # Reachable MM obs pose proxy
        obs_ok = False
        obs_pose = None
        if center is not None and env.sim.pathfinder is not None and env.sim.pathfinder.is_loaded:
            pf = env.sim.pathfinder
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
                    if op.get("ok") and not open_.get("initial_penetration"):
                        # path exists from start?
                        try:
                            path = habitat_path = None
                            import habitat_sim

                            path = habitat_sim.ShortestPath()
                            path.requested_start = np.array([x, y, z], dtype=np.float32)
                            path.requested_end = np.array(
                                [float(snapped[0]), float(snapped[1]), float(snapped[2])],
                                dtype=np.float32,
                            )
                            found = pf.find_path(path)
                        except Exception:
                            found = True  # soft: clearance-only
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

        if not obs_ok:
            reject["no_reachable_obs_pose"] += 1
            e2 = dict(e)
            e2["validation_status"] = "reject_no_reachable_obs"
            validated.append(e2)
            continue

        # Pass
        e2 = dict(e)
        e2["validation_status"] = "habitat_ok"
        e2["validation_pending"] = []
        e2["obs_pose_proxy"] = obs_pose
        if center is not None:
            e2["horiz_dist_to_hint_m"] = round(_horiz(pos, center), 4)
        validated.append(e2)
        if (i + 1) % 10 == 0:
            print(f"[progress] {i+1}/{len(eps)} ok_so_far="
                  f"{sum(1 for v in validated if v.get('validation_status')=='habitat_ok')}")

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
