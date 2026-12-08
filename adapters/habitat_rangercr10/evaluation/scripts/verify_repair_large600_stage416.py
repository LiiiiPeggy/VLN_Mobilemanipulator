#!/usr/bin/env python3
# ################################
# VLN adapt: full large600 init legality under stage416 z030 (scene-grouped).
# Scheme A repair: yaw-first, then small neighborhood XY (reuse adapt radii).
# No detectors / ApexNav node. Requires sim lock holder.
# ################################
"""Verify+repair FORCE_SPAWN poses for formal stage416 raise."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path("/home/ubuntu/locomani/VLN_Mobilemanipulator")
WS = Path("/workspace/VLN_Mobilemanipulator")
if not (ROOT / "adapters").is_dir() and (WS / "adapters").is_dir():
    ROOT = WS

sys.path.insert(0, str(ROOT / "adapters/habitat_rangercr10"))

RAISE_DEFAULT = Path(
    "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage416_m18000_z030.json"
)
LIST_DEFAULT = (
    ROOT
    / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json"
)


def _host(p: str) -> Path:
    s = str(p or "")
    s = s.replace("/workspace/VLN_Mobilemanipulator", str(ROOT))
    return Path(s)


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


def _pen(env) -> Tuple[bool, dict]:
    from src.execution_collision import report_initial_penetration

    pen = report_initial_penetration(env)
    return (not bool(pen.get("initial_penetration"))), pen


def _resolve_scene(scene_id: str, scene_filter: str) -> Optional[str]:
    try:
        from experiments.tabletop_views.paths import scene_basis_glb

        if scene_filter:
            return str(scene_basis_glb(scene_filter))
    except Exception:
        pass
    for base in (
        Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets"),
        Path("/media/ubuntu/D/VLN_shared/datasets"),
    ):
        if scene_id:
            for cand in (
                base / scene_id,
                base / str(scene_id).replace("hm3d_v0.2/", "hm3d/"),
                base / "hm3d" / str(scene_id).split("hm3d_v0.2/")[-1],
            ):
                if cand.is_file():
                    return str(cand)
        if scene_filter:
            hits = list(
                Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d/val").glob(
                    f"*/{scene_filter}/{scene_filter}.basis.glb"
                )
            )
            if hits:
                return str(hits[0])
    return None


def _goal_xy(ep: dict) -> Optional[Tuple[float, float]]:
    # Prefer object centroid if present; else None (distance delta skipped).
    for key in ("object_position", "goal_position", "view_points"):
        v = ep.get(key)
        if isinstance(v, (list, tuple)) and len(v) >= 3 and key != "view_points":
            return float(v[0]), float(v[2])
        if key == "view_points" and isinstance(v, list) and v:
            p = v[0]
            if isinstance(p, (list, tuple)) and len(p) >= 3:
                return float(p[0]), float(p[2])
            if isinstance(p, dict) and "position" in p:
                pp = p["position"]
                return float(pp[0]), float(pp[2])
    return None


def _dist(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    return float(math.hypot(a[0] - b[0], a[1] - b[1]))


def _yaw_wrap(yaw: float) -> float:
    while yaw > math.pi:
        yaw -= 2 * math.pi
    while yaw < -math.pi:
        yaw += 2 * math.pi
    return float(yaw)


def _probe_and_pen(env, x, z, yaw, floor_y, arm_q) -> Tuple[bool, dict]:
    """Cheap probe first; full pen gate only if probe passes."""
    from src.spawn_utils import probe_pose_clearance

    probe = probe_pose_clearance(env, x, z, yaw, floor_y=floor_y, arm_q=arm_q)
    if not probe.get("ok"):
        return False, {"initial_penetration": True, "contacts": {"note": "probe_fail"}}
    return _pen(env)


def _try_yaw_fix(
    env, x, z, yaw0, floor_y, arm_q
) -> Optional[Tuple[float, dict]]:
    # Prefer original yaw already failed; try ±30/60/90/180 only (bounded).
    deltas = [math.radians(d) for d in (30, -30, 60, -60, 90, -90, 180)]
    for d in deltas:
        yaw = _yaw_wrap(yaw0 + d)
        ok, pen = _probe_and_pen(env, x, z, yaw, floor_y, arm_q)
        if ok:
            return yaw, pen
    return None


def _try_xy_fix(
    env, ox, oz, yaw, floor_y, arm_q, max_offset_m: float = 2.0
) -> Optional[dict]:
    """Navmesh-prefilter (fast) then ≤12 contact gates. Prefer small offset."""
    import numpy as np

    radii = [r for r in (0.3, 0.6, 1.0, 1.5, 2.0) if r <= max_offset_m + 1e-6]
    n_ring = 8
    yaw_deltas = [0.0] + [math.radians(d) for d in (45, -45, 90, -90, 180)]
    pf = env.sim.pathfinder
    nav_cands: List[Tuple[float, float, float, float]] = []  # x,z,off,clr
    for r in radii:
        for k in range(n_ring):
            ang = 2.0 * math.pi * k / n_ring
            x, z = ox + r * math.cos(ang), oz + r * math.sin(ang)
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
                    # ################################
                    # Nav clearance only — avoid contact_count (~10s on deep pen).
                    # ################################
                    import magnum as mn

                    p = mn.Vector3(float(x), float(floor_y) + 0.1, float(z))
                    if not pf.is_navigable(p):
                        continue
                    clr = float(pf.distance_to_closest_obstacle(p))
                    if clr < 0.25:
                        continue
            except Exception:
                continue
            off = float(math.hypot(x - ox, z - oz))
            if off <= max_offset_m + 0.05:
                nav_cands.append((x, z, off, clr))
    # Prefer open clearance, then small offset
    nav_cands.sort(key=lambda t: (-t[3], t[2]))
    nav_cands = nav_cands[:12]
    print(f"  nav_prefilter n={len(nav_cands)}", flush=True)
    n_checks = 0
    for x, z, off, clr in nav_cands:
        for yd in yaw_deltas:
            n_checks += 1
            if n_checks > 12:
                print(f"  repair_budget_exhausted checks={n_checks}", flush=True)
                return None
            used_yaw = _yaw_wrap(yaw + yd)
            ok, pen = _probe_and_pen(env, x, z, used_yaw, floor_y, arm_q)
            if not ok:
                continue
            print(
                f"  repaired_xy offset={off:.2f} clr={clr:.2f} yaw_d={yd:.2f} checks={n_checks}",
                flush=True,
            )
            return {
                "x": float(x),
                "z": float(z),
                "yaw": float(used_yaw),
                "offset_from_original_m": off,
                "yaw_delta_rad": float(used_yaw - yaw),
                "pen": pen,
            }
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", type=Path, default=LIST_DEFAULT)
    ap.add_argument(
        "--out_list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/"
        "mm_objectnav_1000_v1_large600_stage416_final.json",
    )
    ap.add_argument(
        "--spawn_dir",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/spawns_large_stage416",
    )
    ap.add_argument(
        "--report",
        type=Path,
        default=ROOT
        / "reports/mm_objectnav_1000_v1/formal_freeze_v1/spawn_verify_repair_report.json",
    )
    ap.add_argument("--raise_json", type=Path, default=RAISE_DEFAULT)
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--robot_scale", type=float, default=0.7)
    ap.add_argument("--max_offset_m", type=float, default=2.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--repair", action="store_true", default=True)
    ap.add_argument("--no_repair", action="store_true")
    ap.add_argument("--resume", action="store_true", default=True)
    args = ap.parse_args()
    if args.no_repair:
        args.repair = False

    from src.constants import ARM_APEXNAV_INIT
    from src.kinematic_demo import RangerCr10KinematicEnv

    raise_rep = json.loads(args.raise_json.read_text())
    arm_q = [float(x) for x in raise_rep["arm_q_final"][:6]]
    model_note = {
        "raise_json": str(args.raise_json),
        "raise_sha256": __import__("hashlib")
        .sha256(args.raise_json.read_bytes())
        .hexdigest(),
        "ppo_home_profile": "stage416",
        "z_hold": "z030",
        "robot_scale": float(args.robot_scale),
        "executor": "kinematic_collision_v1.2.2",
    }

    doc = json.loads(args.list.read_text())
    eps = list(doc.get("episodes") or [])
    if args.limit > 0:
        eps = eps[: args.limit]

    by_scene: Dict[str, List[dict]] = defaultdict(list)
    for e in eps:
        by_scene[str(e.get("scene_filter") or e.get("scene_id") or "unk")].append(e)

    args.spawn_dir.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.out_list.parent.mkdir(parents=True, exist_ok=True)

    rows_out: List[dict] = []
    out_eps: List[dict] = []
    stats = Counter()
    t_all = time.time()

    for si, (scene_key, rows) in enumerate(sorted(by_scene.items())):
        scene_id = rows[0].get("scene_id") or ""
        scene_filter = rows[0].get("scene_filter") or scene_key
        glb = _resolve_scene(str(scene_id), str(scene_filter))
        print(
            f"[scene {si+1}/{len(by_scene)}] {scene_filter} n={len(rows)} glb={glb}",
            flush=True,
        )
        if not glb:
            for e in rows:
                stats["scene_missing"] += 1
                rows_out.append(
                    {
                        "id": e.get("id"),
                        "ok": False,
                        "error": "scene_missing",
                        "scene_filter": scene_filter,
                    }
                )
                e2 = dict(e)
                e2["validation_status"] = "scene_missing"
                out_eps.append(e2)
            continue
        env = RangerCr10KinematicEnv(
            scene=glb,
            gpu_device_id=int(args.gpu),
            robot_scale=float(args.robot_scale),
            enable_semantic=False,
        )
        try:
            for e in rows:
                t0 = time.time()
                eid = str(e.get("id"))
                sp_out_existing = args.spawn_dir / f"{eid}.json"
                if args.resume and sp_out_existing.is_file():
                    try:
                        prev_out = json.loads(sp_out_existing.read_text())
                        vok = bool((prev_out.get("spawn") or {}).get("ok"))
                        if vok and not bool(
                            (prev_out.get("spawn") or {}).get("initial_penetration")
                        ):
                            stats["resumed_ok"] += 1
                            e2 = dict(e)
                            e2["force_spawn_json"] = str(sp_out_existing).replace(
                                str(ROOT),
                                "/home/ubuntu/locomani/VLN_Mobilemanipulator",
                            )
                            e2["validation_status"] = "ok_stage416_z030"
                            e2["spawn_validation"] = {
                                "repair_mode": "resumed",
                                "ok": True,
                                **model_note,
                            }
                            out_eps.append(e2)
                            rows_out.append(
                                {
                                    "id": eid,
                                    "ok": True,
                                    "repair_mode": "resumed",
                                    "scene_filter": scene_filter,
                                }
                            )
                            continue
                    except Exception:
                        pass
                sp_path = _host(e.get("force_spawn_json") or "")
                if not sp_path.is_file():
                    # try fill dir / adapted
                    for alt_root in (
                        ROOT / "reports/mm_objectnav_1000_v1/spawns_large_adapted",
                        ROOT / "reports/mm_objectnav_1000_v1/spawns_large_final_fill",
                    ):
                        cand = alt_root / f"{eid}.json"
                        if cand.is_file():
                            sp_path = cand
                            break
                row: Dict[str, Any] = {
                    "id": eid,
                    "category": e.get("object_category") or e.get("category"),
                    "scene_filter": scene_filter,
                    "spawn_src": str(sp_path),
                }
                if not sp_path.is_file():
                    row.update({"ok": False, "error": "spawn_missing"})
                    stats["spawn_missing"] += 1
                    rows_out.append(row)
                    e2 = dict(e)
                    e2["validation_status"] = "spawn_missing"
                    out_eps.append(e2)
                    print(json.dumps(row), flush=True)
                    continue

                prev = json.loads(sp_path.read_text())
                prev_sp = prev.get("spawn") or prev
                x0 = float(prev_sp["x"])
                z0 = float(prev_sp["z"])
                yaw0 = float(prev_sp.get("yaw", 0.0))
                floor_y = float(prev_sp.get("floor_y", e.get("start_position", [0, 0, 0])[1]))
                goal = _goal_xy(e)
                d0 = _dist((x0, z0), goal) if goal else None

                _place(env, x0, z0, yaw0, floor_y, arm_q)
                ok, pen = _pen(env)
                repair_mode = "original_ok"
                x, z, yaw = x0, z0, yaw0
                if ok:
                    stats["original_ok"] += 1
                elif args.repair:
                    stats["original_illegal"] += 1
                    mind = ((pen or {}).get("contacts") or {}).get(
                        "min_robot_env_distance"
                    )
                    print(
                        f"  ILLEGAL {eid} min_d={mind} "
                        f"links={((pen or {}).get('contacts') or {}).get('robot_env_links')}",
                        flush=True,
                    )
                    # Deep penetration: yaw alone almost never helps — skip to XY.
                    yfix = None
                    if mind is None or float(mind) > -0.05:
                        yfix = _try_yaw_fix(env, x0, z0, yaw0, floor_y, arm_q)
                    if yfix is not None:
                        yaw, pen = yfix
                        ok = True
                        repair_mode = "yaw_only"
                        stats["repaired_yaw"] += 1
                        print(f"  repaired_yaw {eid}", flush=True)
                    else:
                        print(f"  trying_xy_repair {eid}", flush=True)
                        xyfix = _try_xy_fix(
                            env, x0, z0, yaw0, floor_y, arm_q, args.max_offset_m
                        )
                        if xyfix is not None:
                            x = float(xyfix["x"])
                            z = float(xyfix["z"])
                            yaw = float(xyfix["yaw"])
                            pen = xyfix["pen"]
                            ok = True
                            repair_mode = "xy_yaw"
                            stats["repaired_xy"] += 1
                        else:
                            repair_mode = "unrepaired"
                            stats["unrepaired"] += 1
                            print(f"  UNREPAIRED {eid}", flush=True)
                else:
                    stats["original_illegal"] += 1
                    repair_mode = "illegal_no_repair"

                d1 = _dist((x, z), goal) if goal else None
                contacts = (pen or {}).get("contacts") or {}
                row.update(
                    {
                        "ok": bool(ok),
                        "repair_mode": repair_mode,
                        "initial_penetration": bool((pen or {}).get("initial_penetration")),
                        "robot_env_links": contacts.get("robot_env_links"),
                        "min_robot_env_distance": contacts.get("min_robot_env_distance"),
                        "pose0": {"x": x0, "z": z0, "yaw": yaw0, "floor_y": floor_y},
                        "pose1": {"x": x, "z": z, "yaw": yaw, "floor_y": floor_y},
                        "offset_m": float(math.hypot(x - x0, z - z0)),
                        "yaw_delta_rad": float(yaw - yaw0),
                        "goal_dist0_m": d0,
                        "goal_dist1_m": d1,
                        "goal_dist_delta_m": (
                            None if d0 is None or d1 is None else float(d1 - d0)
                        ),
                        "elapsed_sec": time.time() - t0,
                    }
                )

                # write spawn json + episode
                out_spawn = {
                    "spawn": {
                        "x": x,
                        "z": z,
                        "yaw": yaw,
                        "floor_y": floor_y,
                        "base_y": float(floor_y) + float(env.default_base_y),
                        "adapted_episode": bool(
                            abs(x - x0) > 1e-4 or abs(z - z0) > 1e-4
                        )
                        or bool(prev_sp.get("adapted_episode")),
                        "ok": bool(ok),
                        "offset_from_episode_m": float(
                            prev_sp.get("offset_from_episode_m") or 0.0
                        )
                        + float(math.hypot(x - x0, z - z0)),
                        "arm_q_used": list(arm_q),
                        "spawn_source": repair_mode,
                        "initial_penetration": not bool(ok),
                        "validation": {
                            **model_note,
                            "repair_mode": repair_mode,
                            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                        },
                    },
                    "original_start_position": e.get("original_start_position")
                    or e.get("start_position"),
                    "original_start_rotation": e.get("original_start_rotation")
                    or e.get("start_rotation"),
                    "pose_before_stage416_check": {"x": x0, "z": z0, "yaw": yaw0},
                    "episode_id": e.get("episode_id"),
                    "list_id": eid,
                    "scene_filter": scene_filter,
                    "object_category": e.get("object_category") or e.get("category"),
                    "raise_json": str(args.raise_json),
                }
                sp_out = args.spawn_dir / f"{eid}.json"
                sp_out.write_text(json.dumps(out_spawn, indent=2) + "\n")

                e2 = dict(e)
                e2["force_spawn_json"] = str(sp_out).replace(
                    str(ROOT), "/home/ubuntu/locomani/VLN_Mobilemanipulator"
                )
                e2["validation_status"] = (
                    "ok_stage416_z030" if ok else "illegal_unrepaired_stage416"
                )
                e2["spawn_validation"] = {
                    "repair_mode": repair_mode,
                    "ok": bool(ok),
                    **model_note,
                }
                out_eps.append(e2)
                rows_out.append(row)
                print(json.dumps({k: row[k] for k in row if k != "pose0"}), flush=True)
        finally:
            env.close()

    summary = {
        "n": len(rows_out),
        "stats": dict(stats),
        "n_ok": sum(1 for r in rows_out if r.get("ok")),
        "n_fail": sum(1 for r in rows_out if not r.get("ok")),
        "model": model_note,
        "elapsed_sec": time.time() - t_all,
        "max_offset_m": float(args.max_offset_m),
        "list_in": str(args.list),
        "list_out": str(args.out_list),
        "spawn_dir": str(args.spawn_dir),
        "illegal_rows": [r for r in rows_out if not r.get("ok")],
        "repaired_rows": [
            r
            for r in rows_out
            if r.get("repair_mode") in ("yaw_only", "xy_yaw")
        ],
    }
    args.report.write_text(json.dumps({"summary": summary, "rows": rows_out}, indent=2) + "\n")

    out_doc = dict(doc)
    out_doc["episodes"] = out_eps
    out_doc["formal_spawn_validation"] = {
        **model_note,
        "source_list": str(args.list),
        "stats": dict(stats),
        "n_ok": summary["n_ok"],
        "n_fail": summary["n_fail"],
        "report": str(args.report),
    }
    # keep audit_notes trail
    notes = list(out_doc.get("audit_notes") or [])
    notes.append(
        {
            "date": time.strftime("%Y-%m-%d"),
            "event": "stage416_z030_verify_repair",
            "stats": dict(stats),
        }
    )
    out_doc["audit_notes"] = notes
    args.out_list.write_text(json.dumps(out_doc, indent=2) + "\n")
    print("SUMMARY", json.dumps(summary["stats"]), "ok", summary["n_ok"], "/", summary["n"])
    print("WROTE", args.report)
    print("WROTE", args.out_list)
    return 0 if summary["n_fail"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
# ################################
