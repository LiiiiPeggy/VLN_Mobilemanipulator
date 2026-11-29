#!/usr/bin/env python3
# ################################
# VLN adapt: offline small-object start candidates (ObjectNav starts + instance centers)
# No Habitat sim / no sim lock. Habitat validation (penetration, first-frame invisibility,
# reachable obs pose) is deferred to validate_mm_small_starts.py when lock is free.
# ################################
"""Fill start_position for mm_objectnav_1000_v1 small episodes.

Pipeline (offline):
  1) Load frozen list small episodes + instance_catalog centers.
  2) Load all HM3D ObjectNav-v2 val starts (any category) as pose pool.
  3) Same scene; floor via |Δy| ≤ FLOOR_Y_TOL_M; horizontal dist to nearest
     same-class catalog center ≥ MIN_DIST_M.
  4) Round-robin across instances for diversity; dedupe exact
     (scene, cat, start_xyz_4dp, start_quat_4dp).
  5) Write patched list + stats; mark validation_status=pending_habitat.

GT / centers are construction-only — never fed to the online navigator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[4]
SEED = 20261129
MIN_DIST_M = 2.0
FLOOR_Y_TOL_M = 1.5
PER_CAT = 100
SMALL_CATS = ("cup", "bowl", "remote", "bottle")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _horiz(a: List[float], b: List[float]) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[2]) - float(b[2]))


def _start_key(scene: str, cat: str, pos: List[float], rot: List[float]) -> Tuple:
    return (
        scene,
        cat,
        tuple(round(float(x), 4) for x in pos),
        tuple(round(float(x), 4) for x in rot),
    )


def _load_objectnav_starts(content_dir: Path) -> Dict[str, List[dict]]:
    """scene_filter -> list of {start_position, start_rotation, source_episode_id, source_cat}."""
    by_scene: Dict[str, List[dict]] = defaultdict(list)
    for fp in sorted(content_dir.glob("*.json")):
        data = json.loads(fp.read_text())
        scene = fp.stem
        for ep in data.get("episodes") or []:
            pos = ep.get("start_position")
            rot = ep.get("start_rotation")
            if not pos or not rot or len(pos) < 3:
                continue
            by_scene[scene].append(
                {
                    "start_position": [float(pos[0]), float(pos[1]), float(pos[2])],
                    "start_rotation": [float(r) for r in rot],
                    "source_episode_id": str(ep.get("episode_id")),
                    "source_category": ep.get("object_category"),
                    "dataset_source": "hm3d_objectnav_v2_start",
                }
            )
    return by_scene


def _load_catalog(path: Path) -> Dict[str, List[dict]]:
    """canonical -> instances with center_hab."""
    doc = json.loads(path.read_text())
    by_cat: Dict[str, List[dict]] = defaultdict(list)
    for inst in doc.get("instances") or []:
        cat = inst.get("canonical")
        if cat not in SMALL_CATS:
            continue
        c = inst.get("center_hab")
        if not c or len(c) < 3:
            continue
        by_cat[cat].append(
            {
                "scene_id": inst["scene_id"],
                "semantic_id": int(inst["semantic_id"]),
                "center_hab": [float(c[0]), float(c[1]), float(c[2])],
                "label": inst.get("label"),
                "instance_key": inst.get("instance_key"),
            }
        )
    return by_cat


def _nearest_same_class(
    pos: List[float], instances: List[dict], floor_tol: float
) -> Tuple[Optional[dict], float]:
    best = None
    best_d = float("inf")
    for inst in instances:
        c = inst["center_hab"]
        if abs(float(c[1]) - float(pos[1])) > floor_tol:
            continue
        d = _horiz(pos, c)
        if d < best_d:
            best_d = d
            best = inst
    return best, best_d


def _obs_proxy_ok(pos: List[float], center: List[float], dist_max: float = 1.0) -> bool:
    """Offline proxy: some ring point at ~0.7–1.0 m horizontal is 'reachable-ish'.

    Full navmesh / collision check deferred to Habitat validation.
    Here we only require the instance center exists and start is ≥2 m away
    (obs pose itself validated later).
    """
    d = _horiz(pos, center)
    return d >= MIN_DIST_M and math.isfinite(d)


def build_for_category(
    cat: str,
    list_eps: List[dict],
    catalog_by_cat: Dict[str, List[dict]],
    starts_by_scene: Dict[str, List[dict]],
    rng: random.Random,
    min_dist: float,
    floor_tol: float,
) -> Tuple[List[dict], Dict[str, Any]]:
    """Assign starts to placeholder small episodes for one category."""
    # Index catalog by scene
    cat_inst = catalog_by_cat.get(cat) or []
    inst_by_scene: Dict[str, List[dict]] = defaultdict(list)
    for inst in cat_inst:
        inst_by_scene[inst["scene_id"]].append(inst)

    # Candidate pool: (start, nearest_inst, dist) per scene with instances
    candidates: List[dict] = []
    reject = Counter()
    for scene, starts in starts_by_scene.items():
        insts = inst_by_scene.get(scene) or []
        if not insts:
            continue
        for st in starts:
            pos = st["start_position"]
            nearest, d = _nearest_same_class(pos, insts, floor_tol)
            if nearest is None:
                reject["no_same_floor_instance"] += 1
                continue
            if d < min_dist:
                reject["too_close"] += 1
                continue
            if not _obs_proxy_ok(pos, nearest["center_hab"]):
                reject["obs_proxy_fail"] += 1
                continue
            candidates.append(
                {
                    **st,
                    "scene_filter": scene,
                    "nearest_instance": nearest,
                    "horiz_dist_m": d,
                }
            )

    # Group candidates by instance for balance
    by_inst: Dict[Tuple[str, int], List[dict]] = defaultdict(list)
    for c in candidates:
        ni = c["nearest_instance"]
        by_inst[(ni["scene_id"], int(ni["semantic_id"]))].append(c)
    for k in by_inst:
        rng.shuffle(by_inst[k])

    inst_keys = list(by_inst.keys())
    rng.shuffle(inst_keys)
    if not inst_keys:
        stats = {
            "category": cat,
            "n_list_eps": len(list_eps),
            "n_catalog_instances": len(cat_inst),
            "n_scenes_with_catalog": len(inst_by_scene),
            "n_offline_candidates": 0,
            "n_filled": 0,
            "shortfall": len(list_eps),
            "reject_reasons": dict(reject),
            "eps_per_instance": {},
        }
        return list_eps, stats

    filled: List[dict] = []
    used_starts = set()
    inst_counts: Counter = Counter()
    # Round-robin over instances
    ptr = {k: 0 for k in inst_keys}
    guard = 0
    max_guard = len(list_eps) * max(8, len(inst_keys) * 4)
    while len(filled) < len(list_eps) and guard < max_guard:
        guard += 1
        progressed = False
        for ik in inst_keys:
            if len(filled) >= len(list_eps):
                break
            pool = by_inst[ik]
            i = ptr[ik]
            while i < len(pool):
                c = pool[i]
                i += 1
                sk = _start_key(
                    c["scene_filter"],
                    cat,
                    c["start_position"],
                    c["start_rotation"],
                )
                if sk in used_starts:
                    continue
                used_starts.add(sk)
                ptr[ik] = i
                base = dict(list_eps[len(filled)])
                ni = c["nearest_instance"]
                base.update(
                    {
                        "scene_id": c["scene_filter"],
                        "scene_filter": c["scene_filter"],
                        "start_position": c["start_position"],
                        "start_rotation": c["start_rotation"],
                        "semantic_id_hint_eval_only": int(ni["semantic_id"]),
                        "label_name": ni.get("label") or base.get("label_name"),
                        "start_source": "objectnav_v2_start",
                        "start_source_episode_id": c.get("source_episode_id"),
                        "horiz_dist_to_hint_m": round(float(c["horiz_dist_m"]), 4),
                        "min_start_dist_m": min_dist,
                        "validation_status": "pending_habitat",
                        "validation_pending": [
                            "ranger_cr10_pose_legal",
                            "first_frame_invisible_after_raise",
                            "reachable_mm_obs_pose",
                        ],
                        "shortfall_note": None,
                    }
                )
                filled.append(base)
                inst_counts[f"{ik[0]}:{ik[1]}"] += 1
                progressed = True
                break
            else:
                ptr[ik] = i
        if not progressed:
            break

    shortfall = max(0, len(list_eps) - len(filled))
    # Keep unfilled slots as null (do not lower standards)
    out = filled[:]
    for j in range(len(filled), len(list_eps)):
        base = dict(list_eps[j])
        base["start_position"] = None
        base["start_rotation"] = None
        base["validation_status"] = "unfilled_offline_shortfall"
        base["shortfall_note"] = (
            f"offline ObjectNav-start pool exhausted for {cat}; "
            "navmesh supplement requires Habitat (queued)"
        )
        out.append(base)

    stats = {
        "category": cat,
        "n_list_eps": len(list_eps),
        "n_catalog_instances": len(cat_inst),
        "n_scenes_with_catalog": len(inst_by_scene),
        "n_offline_candidates": len(candidates),
        "n_instances_with_ge2m_start": len(by_inst),
        "n_filled": len(filled),
        "shortfall": shortfall,
        "reject_reasons": dict(reject),
        "eps_per_instance": dict(inst_counts),
        "n_unique_instances_used": len(inst_counts),
        "max_eps_on_one_instance": max(inst_counts.values()) if inst_counts else 0,
    }
    return out, stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1.json",
    )
    ap.add_argument(
        "--catalog",
        type=Path,
        default=ROOT / "reports/tabletop_views_pilot/capture/instance_catalog.json",
    )
    ap.add_argument(
        "--objectnav_content",
        type=Path,
        default=Path(
            "/media/ubuntu/D/VLN_shared/datasets/objectnav/hm3d/v2/val/content_json"
        ),
    )
    ap.add_argument(
        "--out_list",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1.json",
    )
    ap.add_argument(
        "--out_small",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_small400.json",
    )
    ap.add_argument(
        "--stats_out",
        type=Path,
        default=ROOT / "reports/mm_objectnav_1000_v1/small_starts_offline_stats.json",
    )
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--min_dist_m", type=float, default=MIN_DIST_M)
    ap.add_argument("--floor_y_tol_m", type=float, default=FLOOR_Y_TOL_M)
    args = ap.parse_args()

    rng = random.Random(int(args.seed))
    doc = json.loads(args.list.read_text())
    episodes = doc["episodes"]
    large = [e for e in episodes if e.get("task_group") == "large"]
    small = [e for e in episodes if e.get("task_group") == "small"]

    catalog = _load_catalog(args.catalog)
    starts = _load_objectnav_starts(args.objectnav_content)
    print(
        f"[pool] objectnav_scenes={len(starts)} total_starts="
        f"{sum(len(v) for v in starts.values())}"
    )
    print(
        "[catalog]",
        {c: len(catalog.get(c) or []) for c in SMALL_CATS},
    )

    new_small: List[dict] = []
    all_stats: Dict[str, Any] = {
        "seed": int(args.seed),
        "min_dist_m": float(args.min_dist_m),
        "floor_y_tol_m": float(args.floor_y_tol_m),
        "catalog_path": str(args.catalog),
        "catalog_sha256": _sha256_file(args.catalog),
        "objectnav_content": str(args.objectnav_content),
        "note": (
            "Offline filter only. Habitat checks (pose legal, first-frame "
            "invisible, reachable MM obs) still pending under sim lock."
        ),
        "per_category": {},
    }
    for cat in SMALL_CATS:
        cat_eps = [e for e in small if e.get("object_category") == cat]
        # Preserve list order / ids; rebuild assignment from placeholders
        filled, stats = build_for_category(
            cat,
            cat_eps,
            catalog,
            starts,
            rng,
            float(args.min_dist_m),
            float(args.floor_y_tol_m),
        )
        # Re-stamp ids in original order
        for i, e in enumerate(filled):
            e["id"] = f"small_{cat}_{i:03d}"
            e["episode_id"] = e["id"]
            e["random_seed"] = int(args.seed) + i
        new_small.extend(filled)
        all_stats["per_category"][cat] = stats
        print(
            f"[{cat}] filled={stats['n_filled']}/{stats['n_list_eps']} "
            f"cand={stats['n_offline_candidates']} "
            f"inst_used={stats['n_unique_instances_used']} "
            f"shortfall={stats['shortfall']} reject={stats['reject_reasons']}"
        )

    out_doc = dict(doc)
    out_doc["episodes"] = large + new_small
    out_doc["small_starts_status"] = "offline_objectnav_pending_habitat"
    args.out_list.parent.mkdir(parents=True, exist_ok=True)
    args.out_list.write_text(json.dumps(out_doc, indent=2) + "\n")

    small_doc = {
        "name": "mm_objectnav_1000_v1_small400",
        "metric_version": "mm_v1",
        "random_seed": int(args.seed),
        "n_small": len(new_small),
        "n_filled_offline": sum(
            1 for e in new_small if e.get("start_position") is not None
        ),
        "episodes": new_small,
    }
    args.out_small.write_text(json.dumps(small_doc, indent=2) + "\n")

    digest = {
        "list_path": str(args.out_list),
        "list_sha256": _sha256_file(args.out_list),
        "small_path": str(args.out_small),
        "small_sha256": _sha256_file(args.out_small),
        "n_total": len(out_doc["episodes"]),
        "n_large": len(large),
        "n_small": len(new_small),
        "n_small_filled_offline": small_doc["n_filled_offline"],
    }
    (args.out_list.parent / "mm_objectnav_1000_v1.sha256.json").write_text(
        json.dumps(digest, indent=2) + "\n"
    )
    all_stats["digest"] = digest
    args.stats_out.parent.mkdir(parents=True, exist_ok=True)
    args.stats_out.write_text(json.dumps(all_stats, indent=2) + "\n")
    print(json.dumps(digest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
