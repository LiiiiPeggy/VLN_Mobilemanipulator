#!/usr/bin/env python3
# ################################
# VLN adapt: verify FORCE_SPAWN poses inside container (hard path + penetration).
# Usage (host): docker exec ... python /workspace/.../verify_force_spawns_container.py --ids ...
# ################################
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HOST_ROOT = "/home/ubuntu/locomani/VLN_Mobilemanipulator"
WS_ROOT = "/workspace/VLN_Mobilemanipulator"


def remap(p: str) -> str:
    if p.startswith(HOST_ROOT):
        return WS_ROOT + p[len(HOST_ROOT) :]
    return p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", nargs="+", required=True, help="e.g. bed_012 chair_009")
    ap.add_argument(
        "--spawn-dir",
        default=f"{WS_ROOT}/reports/mm_objectnav_1000_v1/spawns_large_adapted",
    )
    ap.add_argument(
        "--raise-json",
        default="/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage410d_z040.json",
    )
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    sys.path.insert(0, f"{WS_ROOT}/adapters/habitat_rangercr10")
    from src.constants import ARM_DEFAULT
    from src.execution_collision import report_initial_penetration
    from src.kinematic_demo import RangerCr10KinematicEnv
    from src.ppo_mujoco_raise import apply_raise_to_habitat

    # episode list for scene_id
    list_path = Path(
        f"{WS_ROOT}/adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json"
    )
    list_obj = json.loads(list_path.read_text())
    ep_by_id = {}
    for ep in list_obj.get("episodes") or []:
        eid_full = str(ep.get("id") or "")
        ep_by_id[eid_full] = ep
        if eid_full.startswith("large_"):
            ep_by_id[eid_full[len("large_") :]] = ep

    raise_rep = json.loads(Path(args.raise_json).read_text())
    arm_q = [float(x) for x in raise_rep["arm_q_final"][:6]]
    rows = []
    args.out.parent.mkdir(parents=True, exist_ok=True)

    def resolve_scene(scene_id: str, scene_filter: str) -> str | None:
        if scene_id:
            for base in (
                Path("/media/ubuntu/D/VLN_shared/datasets"),
                Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets"),
                Path("/media/ubuntu/D/VLN_shared/datasets/hm3d-0.2"),
            ):
                p = base / scene_id
                if p.is_file():
                    return str(p)
                # strip hm3d_v0.2/ prefix variants
                alt = base / str(scene_id).replace("hm3d_v0.2/", "hm3d/")
                if alt.is_file():
                    return str(alt)
        if scene_filter:
            for root in (
                Path("/media/ubuntu/D/VLN_shared/datasets/hm3d-0.2/hm3d/val"),
                Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d/val"),
            ):
                cands = list(root.glob(f"*/{scene_filter}/{scene_filter}.basis.glb"))
                if cands:
                    return str(cands[0])
        return None

    for eid in args.ids:
        t0 = time.time()
        sp_path = Path(args.spawn_dir) / f"large_{eid}.json"
        # fill spawns may live elsewhere
        if not sp_path.is_file():
            alt = Path(
                f"{WS_ROOT}/reports/mm_objectnav_1000_v1/spawns_large_final_fill/large_{eid}.json"
            )
            if alt.is_file():
                sp_path = alt
        row = {
            "id": eid,
            "spawn_path": str(sp_path),
            "exists": sp_path.is_file(),
            "ok": False,
            "error": None,
        }
        if not sp_path.is_file():
            row["error"] = "FORCE_SPAWN_MISSING"
            rows.append(row)
            print(json.dumps(row))
            continue
        prev = json.loads(sp_path.read_text())
        prev_sp = prev.get("spawn") or prev
        ep_meta = ep_by_id.get(eid) or ep_by_id.get(f"large_{eid}") or {}
        scene_filter = prev.get("scene_filter") or ep_meta.get("scene_filter")
        scene_id = prev.get("scene_id") or ep_meta.get("scene_id") or ""
        scene = resolve_scene(str(scene_id), str(scene_filter or ""))
        if not scene:
            row["error"] = f"scene_not_found filter={scene_filter} scene_id={scene_id}"
            rows.append(row)
            print(json.dumps(row))
            continue
        try:
            env = RangerCr10KinematicEnv(
                scene=scene,
                gpu_device_id=int(args.gpu),
                robot_scale=0.7,
                enable_semantic=False,
            )
            fy = float(prev_sp.get("floor_y", 0.0))
            env.set_base_pose(
                float(prev_sp["x"]),
                float(prev_sp["z"]),
                float(prev_sp.get("yaw", 0.0)),
                y=fy + float(env.default_base_y),
                floor_y=fy,
                snap_wheels=True,
                update_wheel_joints=False,
            )
            env.set_arm_joints(ARM_DEFAULT)
            apply_raise_to_habitat(env, arm_q)
            pen = report_initial_penetration(env)
            row.update(
                {
                    "ok": not bool(pen.get("initial_penetration")),
                    "initial_penetration": bool(pen.get("initial_penetration")),
                    "robot_env": (pen.get("contacts") or {}).get("robot_env"),
                    "robot_env_links": (pen.get("contacts") or {}).get(
                        "robot_env_links"
                    ),
                    "min_robot_env_distance": (pen.get("contacts") or {}).get(
                        "min_robot_env_distance"
                    ),
                    "forced_xyz": [
                        float(prev_sp["x"]),
                        float(prev_sp.get("base_y", fy + env.default_base_y)),
                        float(prev_sp["z"]),
                    ],
                    "yaw": float(prev_sp.get("yaw", 0.0)),
                    "elapsed_sec": time.time() - t0,
                    "scene": scene,
                }
            )
            env.close()
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {e}"
            row["elapsed_sec"] = time.time() - t0
        rows.append(row)
        print(json.dumps(row))

    summary = {
        "n": len(rows),
        "n_ok": sum(1 for r in rows if r.get("ok")),
        "n_pen": sum(1 for r in rows if r.get("initial_penetration")),
        "n_missing": sum(1 for r in rows if r.get("error") == "FORCE_SPAWN_MISSING"),
        "rows": rows,
    }
    args.out.write_text(json.dumps(summary, indent=2) + "\n")
    print("WROTE", args.out)
    return 0 if summary["n_ok"] == summary["n"] and summary["n_missing"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
