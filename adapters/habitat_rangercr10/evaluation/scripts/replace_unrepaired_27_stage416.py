#!/usr/bin/env python3
# ################################
# VLN adapt: replace 27 unrepaired stage416 illegal starts (formal freeze).
# Prefer ObjectNav candidate pool (same scene/floor/category); else navmesh
# samples beyond the prior ≤2 m repair ring. Fixed seed; no success bias.
# ################################
"""Keep episode IDs; only swap FORCE_SPAWN when stage416 z030 pen gate passes."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import random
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

from experiments.tabletop_views.paths import OBJNAV_CONTENT, scene_basis_glb  # noqa: E402

SEED = 20261209
MIN_GOAL_DIST_M = 2.0
MIN_START_SEP_M = 0.75
FLOOR_BAND_M = 0.35
NAV_CLR_MIN = 0.25
# Beyond prior Scheme-A repair radius
SAMPLE_RADII_M = (2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 12.0)
YAW_DELTAS = (0.0,) + tuple(math.radians(d) for d in (30, -30, 60, -60, 90, -90, 180))
RAISE_DEFAULT = Path(
    "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage416_m18000_z030.json"
)
LOCK_PATH = Path("/home/ubuntu/locomani/_sim_host_run.lock")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _yaw_from_quat(q) -> float:
    # Habitat agent quat xyzw, yaw about +Y (avoid importing rospy via apexnav_real_episode).
    # q = (x, y, z, w)
    x, y, z, w = [float(v) for v in q]
    # yaw = atan2(2(w y + x z), 1 - 2(y^2 + z^2)) with x≈z≈0 → 2*atan2(y,w)
    return float(math.atan2(2.0 * (w * y + x * z), 1.0 - 2.0 * (y * y + z * z)))


def _quat_from_yaw(yaw: float) -> List[float]:
    return [0.0, math.sin(yaw / 2.0), 0.0, math.cos(yaw / 2.0)]


def _yaw_wrap(yaw: float) -> float:
    while yaw > math.pi:
        yaw -= 2 * math.pi
    while yaw < -math.pi:
        yaw += 2 * math.pi
    return float(yaw)


def _load_objnav(scene: str) -> dict:
    fp = OBJNAV_CONTENT / f"{scene}.json"
    if fp.is_file():
        return json.loads(fp.read_text())
    gz = Path(str(OBJNAV_CONTENT).replace("content_json", "content")) / f"{scene}.json.gz"
    if gz.is_file():
        return json.loads(gzip.open(gz, "rt").read())
    raise FileNotFoundError(scene)


def _goals_for_cat(data: dict, scene: str, cat: str) -> List[dict]:
    gbc = data.get("goals_by_category") or {}
    for k, v in gbc.items():
        if k.endswith(f"_{cat}"):
            return list(v or [])
    return []


def _goal_pos(goals: List[dict], oid: Any) -> Optional[Tuple[float, float, float]]:
    for g in goals:
        if g.get("object_id") == oid or str(g.get("object_id")) == str(oid):
            p = g.get("position")
            if p is not None and len(p) >= 3:
                return float(p[0]), float(p[1]), float(p[2])
    return None


def _euclid_xz(a, b) -> float:
    return float(math.hypot(float(a[0]) - float(b[0]), float(a[2]) - float(b[2])))


def _geodesic(env, x0, z0, x1, z1, floor_y: float) -> Optional[float]:
    try:
        import numpy as np
        import habitat_sim

        pf = env.sim.pathfinder
        if pf is None or not pf.is_loaded:
            return None
        a = pf.snap_point(np.array([float(x0), float(floor_y) + 0.1, float(z0)], dtype=np.float32))
        b = pf.snap_point(np.array([float(x1), float(floor_y) + 0.1, float(z1)], dtype=np.float32))
        if a is None or b is None:
            return None
        path = habitat_sim.ShortestPath()
        path.requested_start = a
        path.requested_end = b
        if not pf.find_path(path):
            return None
        d = float(getattr(path, "geodesic_distance", 1e9))
        return d if d < 1e8 else None
    except Exception:
        return None


def _nav_clr(env, x, z, floor_y) -> float:
    try:
        import magnum as mn

        pf = env.sim.pathfinder
        p = mn.Vector3(float(x), float(floor_y) + 0.1, float(z))
        if not pf.is_navigable(p):
            return -1.0
        return float(pf.distance_to_closest_obstacle(p))
    except Exception:
        return 0.0


def _probe_pen(env, x, z, yaw, floor_y, arm_q) -> Tuple[bool, dict]:
    from src.spawn_utils import probe_pose_clearance
    from src.execution_collision import report_initial_penetration

    probe = probe_pose_clearance(env, x, z, yaw, floor_y=floor_y, arm_q=arm_q)
    if not probe.get("ok"):
        return False, {"initial_penetration": True, "note": "probe_fail"}
    pen = report_initial_penetration(env)
    return (not bool(pen.get("initial_penetration"))), pen


def _used_starts(eps: List[dict]) -> Dict[str, List[Tuple[str, float, float, float, str]]]:
    out: Dict[str, List[Tuple[str, float, float, float, str]]] = defaultdict(list)
    for e in eps:
        if e.get("validation_status") == "illegal_unrepaired_stage416":
            continue
        p = e["start_position"]
        out[str(e["scene_filter"])].append(
            (
                str(e.get("object_category") or e.get("category")),
                float(p[0]),
                float(p[1]),
                float(p[2]),
                str(e["id"]),
            )
        )
    return out


def _is_dup(
    used: Dict[str, List[Tuple[str, float, float, float, str]]],
    scene: str,
    cat: str,
    x: float,
    y: float,
    z: float,
    skip_id: str,
) -> bool:
    for ucat, ux, uy, uz, uid in used.get(scene, []):
        if uid == skip_id:
            continue
        if ucat != cat:
            continue
        if abs(uy - y) > 0.4:
            continue
        if math.hypot(ux - x, uz - z) < MIN_START_SEP_M:
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/"
        "mm_objectnav_1000_v1_large600_stage416_final.json",
    )
    ap.add_argument(
        "--unrepaired_csv",
        type=Path,
        default=ROOT
        / "reports/mm_objectnav_1000_v1/formal_freeze_v1/unrepaired_27.csv",
    )
    ap.add_argument(
        "--spawn_dir",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/spawns_large_stage416",
    )
    ap.add_argument(
        "--out_report",
        type=Path,
        default=ROOT
        / "reports/mm_objectnav_1000_v1/formal_freeze_v1/replace_27_report.json",
    )
    ap.add_argument("--raise_json", type=Path, default=RAISE_DEFAULT)
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--robot_scale", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--owner", type=str, default="formal_freeze_replace27")
    ap.add_argument(
        "--only_ids",
        type=str,
        default="",
        help="Comma-separated episode ids to retry (default: all unrepaired csv).",
    )
    ap.add_argument("--max_cands", type=int, default=80)
    ap.add_argument("--dense", action="store_true", help="Denser same-floor sampling.")
    args = ap.parse_args()

    if LOCK_PATH.exists() and LOCK_PATH.stat().st_size > 0:
        cur = LOCK_PATH.read_text().strip()
        if args.owner not in cur and str(os.getpid()) not in cur:
            # empty or our previous claim ok; non-empty foreign → refuse
            if "pid=" in cur and args.owner not in cur:
                print(f"ERROR sim lock held:\n{cur}", flush=True)
                return 3
    LOCK_PATH.write_text(
        f"owner={args.owner} host=ubun pid={os.getpid()} "
        f"started={time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n"
    )

    try:
        return _run(args)
    finally:
        if LOCK_PATH.exists():
            cur = LOCK_PATH.read_text()
            if args.owner in cur or str(os.getpid()) in cur:
                LOCK_PATH.unlink(missing_ok=True)


def _run(args: argparse.Namespace) -> int:
    import numpy as np
    from src.constants import ARM_APEXNAV_INIT
    from src.kinematic_demo import RangerCr10KinematicEnv

    rng = random.Random(int(args.seed))
    raise_rep = json.loads(args.raise_json.read_text())
    arm_q = [float(x) for x in raise_rep["arm_q_final"][:6]]
    model_note = {
        "raise_json": str(args.raise_json),
        "raise_sha256": _sha(args.raise_json),
        "ppo_home_profile": "stage416",
        "z_hold": "z030",
        "robot_scale": float(args.robot_scale),
        "executor": "kinematic_collision_v1.2.2",
        "seed": int(args.seed),
    }

    doc = json.loads(args.list.read_text())
    eps = [dict(e) for e in (doc.get("episodes") or [])]
    by_id = {e["id"]: e for e in eps}
    illegal_ids = []
    with open(args.unrepaired_csv) as f:
        hdr = f.readline()
        for line in f:
            if not line.strip():
                continue
            illegal_ids.append(line.split(",")[0].strip())
    if args.only_ids.strip():
        want = {x.strip() for x in args.only_ids.split(",") if x.strip()}
        illegal_ids = [i for i in illegal_ids if i in want]
    # Also pick currently illegal from list if csv stale
    if not illegal_ids:
        illegal_ids = [
            e["id"]
            for e in eps
            if e.get("validation_status") == "illegal_unrepaired_stage416"
        ]

    used = _used_starts(eps)
    # group illegals by scene
    by_scene: Dict[str, List[str]] = defaultdict(list)
    for iid in illegal_ids:
        by_scene[by_id[iid]["scene_filter"]].append(iid)

    args.spawn_dir.mkdir(parents=True, exist_ok=True)
    args.out_report.parent.mkdir(parents=True, exist_ok=True)

    replacements: List[dict] = []
    fail_rows: List[dict] = []
    stats = Counter()

    for scene, ids in sorted(by_scene.items()):
        glb = str(scene_basis_glb(scene))
        print(f"[scene] {scene} n_illegal={len(ids)} glb={glb}", flush=True)
        data = _load_objnav(scene)
        env = RangerCr10KinematicEnv(
            scene=glb,
            gpu_device_id=int(args.gpu),
            robot_scale=float(args.robot_scale),
            enable_semantic=False,
        )
        try:
            # legal peers in scene for navmesh donors
            peers = [
                e
                for e in eps
                if e.get("scene_filter") == scene
                and e.get("validation_status") != "illegal_unrepaired_stage416"
            ]
            for iid in ids:
                e = by_id[iid]
                cat = str(e.get("object_category") or e.get("category"))
                oid = e.get("object_id")
                sp0 = e["start_position"]
                floor_y = float(sp0[1])
                yaw0 = _yaw_from_quat(e.get("start_rotation") or [0, 0, 0, 1])
                goals = _goals_for_cat(data, scene, cat)
                gpos = _goal_pos(goals, oid)
                # original distance metrics from ObjectNav matching episode_id if possible
                orig_eu = None
                orig_gd = None
                if gpos is not None:
                    orig_eu = _euclid_xz(sp0, gpos)
                for oep in data.get("episodes") or []:
                    if str(oep.get("episode_id")) == str(e.get("episode_id")) and oep.get(
                        "object_category"
                    ) == cat:
                        info = oep.get("info") or {}
                        orig_gd = info.get("geodesic_distance")
                        if orig_eu is None:
                            orig_eu = info.get("euclidean_distance")
                        break

                # ---------- build candidate pool ----------
                cands: List[dict] = []
                # A) ObjectNav pool same floor+cat, unused
                for oep in data.get("episodes") or []:
                    if oep.get("object_category") != cat:
                        continue
                    osp = oep["start_position"]
                    if abs(float(osp[1]) - floor_y) > FLOOR_BAND_M:
                        continue
                    if _euclid_xz(osp, sp0) < 0.5:
                        continue
                    if _is_dup(
                        used, scene, cat, float(osp[0]), float(osp[1]), float(osp[2]), iid
                    ):
                        continue
                    info = oep.get("info") or {}
                    coid = info.get("closest_goal_object_id")
                    same_oid = coid == oid or str(coid) == str(oid)
                    eu = _euclid_xz(osp, gpos) if gpos is not None else None
                    if eu is not None and eu < MIN_GOAL_DIST_M:
                        continue
                    cands.append(
                        {
                            "source": "objectnav_pool",
                            "same_object_id": bool(same_oid),
                            "x": float(osp[0]),
                            "z": float(osp[2]),
                            "yaw": _yaw_from_quat(oep.get("start_rotation") or [0, 0, 0, 1]),
                            "floor_y": float(osp[1]),
                            "euclid_to_goal": eu,
                            "objnav_geodesic": info.get("geodesic_distance"),
                            "objnav_episode_id": oep.get("episode_id"),
                            "closest_goal_object_id": coid,
                        }
                    )
                # B) navmesh samples beyond 2 m around legal peers (prefer same cat/floor)
                cat_peers = [
                    p
                    for p in peers
                    if str(p.get("object_category") or p.get("category")) == cat
                    and abs(float(p["start_position"][1]) - floor_y) <= FLOOR_BAND_M
                ]
                floor_peers = [
                    p
                    for p in peers
                    if abs(float(p["start_position"][1]) - floor_y) <= FLOOR_BAND_M
                ]
                donor_list = cat_peers[:12] if cat_peers else floor_peers[:16]
                if args.dense and floor_peers:
                    donor_list = floor_peers[:24]
                # Also seed from the illegal pose itself (rings >2 m only)
                donor_list = [
                    {
                        "id": f"{iid}_self",
                        "start_position": list(sp0),
                        "start_rotation": e.get("start_rotation"),
                    }
                ] + list(donor_list)
                pf = env.sim.pathfinder
                n_ring = 16 if args.dense else 10
                for peer in donor_list:
                    dx = float(peer["start_position"][0])
                    dz = float(peer["start_position"][2])
                    dyaw = _yaw_from_quat(peer.get("start_rotation") or [0, 0, 0, 1])
                    for r in SAMPLE_RADII_M:
                        for k in range(n_ring):
                            ang = (2.0 * math.pi * k / n_ring) + (rng.random() * 0.05)
                            sx = dx + r * math.cos(ang)
                            sz = dz + r * math.sin(ang)
                            yaw = _yaw_wrap(dyaw + (rng.random() - 0.5) * 1.2)
                            if pf is not None and pf.is_loaded:
                                snapped = pf.snap_point(
                                    np.array(
                                        [sx, floor_y + 0.1, sz], dtype=np.float32
                                    )
                                )
                                if snapped is None:
                                    continue
                                if abs(float(snapped[1]) - floor_y) > FLOOR_BAND_M:
                                    continue
                                if math.hypot(
                                    float(snapped[0]) - sx, float(snapped[2]) - sz
                                ) > 0.4:
                                    continue
                                sx, sz = float(snapped[0]), float(snapped[2])
                            if math.hypot(sx - float(sp0[0]), sz - float(sp0[2])) <= 2.05:
                                continue  # skip prior ≤2 m ring
                            if _is_dup(used, scene, cat, sx, floor_y, sz, iid):
                                continue
                            eu = (
                                math.hypot(sx - gpos[0], sz - gpos[2])
                                if gpos is not None
                                else None
                            )
                            if eu is not None and eu < MIN_GOAL_DIST_M:
                                continue
                            cands.append(
                                {
                                    "source": "navmesh_beyond_2m",
                                    "same_object_id": True,  # keep task object_id
                                    "x": sx,
                                    "z": sz,
                                    "yaw": yaw,
                                    "floor_y": floor_y,
                                    "euclid_to_goal": eu,
                                    "donor_id": peer.get("id"),
                                    "sample_r": r,
                                }
                            )
                # Rank: prefer same_oid ObjectNav, then distance match, then smaller offset from orig
                def _rank(c: dict) -> Tuple:
                    same = 0 if c.get("same_object_id") else 1
                    src = 0 if c.get("source") == "objectnav_pool" else 1
                    eu = c.get("euclid_to_goal")
                    dmatch = (
                        abs(float(eu) - float(orig_eu))
                        if eu is not None and orig_eu is not None
                        else 99.0
                    )
                    off = math.hypot(c["x"] - float(sp0[0]), c["z"] - float(sp0[2]))
                    return (same, src, dmatch, off)

                # Deterministic shuffle then stable sort
                rng.shuffle(cands)
                cands.sort(key=_rank)
                # Cap attempts
                cands = cands[: max(80, int(args.max_cands))]
                print(
                    f"  {iid} cat={cat} oid={oid} cands={len(cands)} "
                    f"orig_eu={orig_eu} orig_gd={orig_gd}",
                    flush=True,
                )

                accepted = None
                for ci, c in enumerate(cands):
                    clr = _nav_clr(env, c["x"], c["z"], c["floor_y"])
                    if clr < NAV_CLR_MIN:
                        stats["nav_clr"] += 1
                        continue
                    # path to goal if possible
                    gd = None
                    if gpos is not None:
                        gd = _geodesic(
                            env, c["x"], c["z"], gpos[0], gpos[2], c["floor_y"]
                        )
                        if gd is None:
                            stats["no_path_goal"] += 1
                            # still allow ObjectNav pool starts (dataset-validated)
                            if c.get("source") != "objectnav_pool":
                                continue
                    yaw_ok = False
                    pen = {}
                    used_yaw = float(c["yaw"])
                    for yd in YAW_DELTAS:
                        used_yaw = _yaw_wrap(float(c["yaw"]) + yd)
                        ok, pen = _probe_pen(
                            env, c["x"], c["z"], used_yaw, c["floor_y"], arm_q
                        )
                        if ok:
                            yaw_ok = True
                            break
                        stats["pen_fail"] += 1
                    if not yaw_ok:
                        continue
                    accepted = {
                        **c,
                        "yaw": used_yaw,
                        "geodesic_to_goal": gd,
                        "pen": pen,
                        "nav_clr": clr,
                    }
                    print(
                        f"    ACCEPT i={ci} src={c['source']} off="
                        f"{math.hypot(c['x']-float(sp0[0]), c['z']-float(sp0[2])):.2f} "
                        f"eu={c.get('euclid_to_goal')} gd={gd}",
                        flush=True,
                    )
                    break

                if accepted is None:
                    stats["unreplaced"] += 1
                    fail_rows.append(
                        {
                            "id": iid,
                            "scene": scene,
                            "category": cat,
                            "object_id": oid,
                            "n_cands": len(cands),
                            "reason": "no_legal_candidate_same_scene_floor",
                        }
                    )
                    print(f"    FAIL {iid}", flush=True)
                    continue

                # write spawn + update episode
                off = math.hypot(
                    accepted["x"] - float(sp0[0]), accepted["z"] - float(sp0[2])
                )
                yaw_delta = _yaw_wrap(accepted["yaw"] - yaw0)
                spawn = {
                    "x": float(accepted["x"]),
                    "z": float(accepted["z"]),
                    "yaw": float(accepted["yaw"]),
                    "floor_y": float(accepted["floor_y"]),
                    "base_y": float(accepted["floor_y"]) + float(env.default_base_y),
                    "adapted_episode": True,
                    "ok": True,
                    "offset_from_episode_m": float(off),
                    "arm_q_used": list(arm_q),
                    "spawn_source": f"replace27_{accepted['source']}",
                    "initial_penetration": False,
                    "validation": {
                        **model_note,
                        "replace_of": iid,
                        "original_start": list(sp0),
                        "original_yaw": yaw0,
                    },
                }
                sp_path = args.spawn_dir / f"{iid}.json"
                sp_path.write_text(json.dumps({"spawn": spawn}, indent=2) + "\n")

                e2 = dict(e)
                e2["original_start_position"] = list(
                    e.get("original_start_position") or sp0
                )
                e2["original_start_rotation"] = list(
                    e.get("original_start_rotation") or e.get("start_rotation")
                )
                e2["start_position"] = [
                    float(accepted["x"]),
                    float(accepted["floor_y"]),
                    float(accepted["z"]),
                ]
                e2["start_rotation"] = _quat_from_yaw(float(accepted["yaw"]))
                e2["adapted_spawn"] = {
                    "x": spawn["x"],
                    "z": spawn["z"],
                    "yaw": spawn["yaw"],
                    "floor_y": spawn["floor_y"],
                }
                e2["force_spawn_json"] = str(sp_path).replace(
                    str(ROOT), "/home/ubuntu/locomani/VLN_Mobilemanipulator"
                )
                e2["validation_status"] = "ok_stage416_z030_replaced"
                e2["spawn_source"] = spawn["spawn_source"]
                e2["spawn_validation"] = {
                    "ok": True,
                    "repair_mode": "replace27",
                    "source": accepted["source"],
                    "offset_m": off,
                    "yaw_delta_rad": yaw_delta,
                    "euclid_to_goal_before": orig_eu,
                    "euclid_to_goal_after": accepted.get("euclid_to_goal"),
                    "geodesic_to_goal_after": accepted.get("geodesic_to_goal"),
                    "objnav_geodesic_before": orig_gd,
                    **model_note,
                }
                by_id[iid] = e2
                # mark used so later illegals don't collide
                used[scene].append(
                    (cat, spawn["x"], spawn["floor_y"], spawn["z"], iid)
                )
                stats["replaced"] += 1
                replacements.append(
                    {
                        "id": iid,
                        "scene": scene,
                        "category": cat,
                        "object_id": oid,
                        "source": accepted["source"],
                        "same_object_id_pool": accepted.get("same_object_id"),
                        "original_pose": {
                            "x": float(sp0[0]),
                            "z": float(sp0[2]),
                            "yaw": yaw0,
                            "floor_y": floor_y,
                        },
                        "new_pose": {
                            "x": spawn["x"],
                            "z": spawn["z"],
                            "yaw": spawn["yaw"],
                            "floor_y": spawn["floor_y"],
                        },
                        "offset_m": off,
                        "yaw_delta_rad": yaw_delta,
                        "euclid_to_goal_before": orig_eu,
                        "euclid_to_goal_after": accepted.get("euclid_to_goal"),
                        "geodesic_to_goal_after": accepted.get("geodesic_to_goal"),
                        "objnav_geodesic_before": orig_gd,
                        "force_spawn_json": e2["force_spawn_json"],
                    }
                )
        finally:
            try:
                env.close()
            except Exception:
                pass

    # rewrite full list preserving order
    out_eps = [by_id[e["id"]] for e in eps]
    out_doc = dict(doc)
    out_doc["episodes"] = out_eps
    out_doc["meta"] = dict(doc.get("meta") or {})
    out_doc["meta"]["stage416_replace27"] = {
        "seed": int(args.seed),
        "n_replaced": int(stats["replaced"]),
        "n_failed": int(stats["unreplaced"]),
        "model_note": model_note,
    }
    args.list.write_text(json.dumps(out_doc, indent=2) + "\n")

    report = {
        "stats": dict(stats),
        "n_illegal_input": len(illegal_ids),
        "replacements": replacements,
        "failed": fail_rows,
        "list": str(args.list),
        "list_sha256": _sha(args.list),
        "model_note": model_note,
    }
    args.out_report.write_text(json.dumps(report, indent=2) + "\n")
    print("SUMMARY", dict(stats), "failed", len(fail_rows), flush=True)
    print("WROTE", args.out_report, flush=True)
    print("WROTE", args.list, "sha", report["list_sha256"], flush=True)
    return 0 if not fail_rows else 2


if __name__ == "__main__":
    raise SystemExit(main())
