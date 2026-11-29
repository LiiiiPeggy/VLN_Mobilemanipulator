#!/usr/bin/env python3
# ################################
# VLN adapt: build frozen mm_objectnav_1000_v1 episode list (600 large + 400 small)
# ################################
"""Large: sample ObjectNav-v2 val (6 cats × 100). Small: HM3D semantic instances.

Does NOT filter by algorithm success. Fixed random seed. Writes list JSON +
separate GT instance map (eval-only).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "adapters/habitat_rangercr10"))

from experiments.tabletop_views.category_rules import (  # noqa: E402
    CANONICAL,
    classify_label,
)
from experiments.tabletop_views.paths import (  # noqa: E402
    HM3D_VAL,
    OBJNAV_CONTENT,
)
from src.episode_loader import LARGE_CATEGORIES, SMALL_CATEGORIES  # noqa: E402

SEED = 20261129
PER_CAT = 100


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _load_objectnav_pool() -> Dict[str, List[dict]]:
    by_cat: Dict[str, List[dict]] = defaultdict(list)
    for fp in sorted(OBJNAV_CONTENT.glob("*.json")):
        data = json.loads(fp.read_text())
        gbc = data.get("goals_by_category") or {}
        scene_stem = fp.stem
        for ep in data.get("episodes") or []:
            cat = ep.get("object_category")
            if cat not in LARGE_CATEGORIES:
                continue
            # Attach goals for archive (not used for MM-SR)
            goals = ep.get("goals") or []
            if not goals:
                for k, v in gbc.items():
                    if k.endswith(f"_{cat}"):
                        goals = v
                        break
            # Pick a representative object_id for diversity
            oid = None
            if goals and isinstance(goals[0], dict):
                oid = goals[0].get("object_id")
            row = {
                "scene_id": ep.get("scene_id"),
                "scene_filter": scene_stem,
                "object_category": cat,
                "episode_id": str(ep.get("episode_id")),
                "start_position": ep.get("start_position"),
                "start_rotation": ep.get("start_rotation"),
                "object_id": oid,
                "n_view_points": sum(len(g.get("view_points") or []) for g in goals if isinstance(g, dict)),
                "goals_archive": True,
                "dataset_source": "hm3d_objectnav_v2",
                "task_group": "large",
            }
            by_cat[cat].append(row)
    return by_cat


def _sample_large(by_cat: Dict[str, List[dict]], rng: random.Random, n: int) -> List[dict]:
    """Sample N ObjectNav episodes/cat.

    Prefer unique (scene, object_id), then unique starts; never duplicate the
    exact (scene, category, start_position) triple.
    """
    out = []
    for cat in LARGE_CATEGORIES:
        pool = list(by_cat.get(cat) or [])
        rng.shuffle(pool)
        picked = []
        seen_inst = set()
        seen_start = set()
        # Pass 1: unique instance
        for r in pool:
            start_key = (
                r["scene_filter"],
                cat,
                tuple(round(float(x), 4) for x in (r.get("start_position") or [0, 0, 0])),
            )
            if start_key in seen_start:
                continue
            key = (r["scene_filter"], r.get("object_id"))
            if key in seen_inst:
                continue
            seen_inst.add(key)
            seen_start.add(start_key)
            picked.append(r)
            if len(picked) >= n:
                break
        # Pass 2: new starts even if instance repeats
        if len(picked) < n:
            for r in pool:
                start_key = (
                    r["scene_filter"],
                    cat,
                    tuple(round(float(x), 4) for x in (r.get("start_position") or [0, 0, 0])),
                )
                if start_key in seen_start:
                    continue
                seen_start.add(start_key)
                picked.append(r)
                if len(picked) >= n:
                    break
        shortfall = max(0, n - len(picked))
        for i, r in enumerate(picked[:n]):
            eid = f"large_{cat}_{i:03d}"
            out.append(
                {
                    "id": eid,
                    "episode_id": r["episode_id"],
                    "scene_id": r["scene_id"],
                    "scene_filter": r["scene_filter"],
                    "object_category": cat,
                    "category": cat,
                    "task_group": "large",
                    "dataset_source": "hm3d_objectnav_v2",
                    "start_position": r["start_position"],
                    "start_rotation": r["start_rotation"],
                    "object_id": r.get("object_id"),
                    "n_view_points": r.get("n_view_points"),
                    "random_seed": SEED,
                    "shortfall_note": shortfall if shortfall else None,
                }
            )
        print(
            f"[large] {cat}: pool={len(pool)} picked={len(picked[:n])} "
            f"unique_inst≈{len(seen_inst)} shortfall={shortfall}"
        )
    return out


def _enumerate_small_instances() -> Dict[str, List[dict]]:
    """Parse semantic.txt for cup/bowl/remote/bottle (no Habitat sim required)."""
    import re

    by_cat: Dict[str, List[dict]] = defaultdict(list)
    # Layout: val/<index>-<sceneId>/<sceneId>.semantic.txt
    files = sorted(HM3D_VAL.glob("*/*.semantic.txt"))
    line_re = re.compile(r'^(\d+),[A-Fa-f0-9]+,"([^"]+)",(\d+)\s*$')
    for sem_txt in files:
        scene_dir = sem_txt.parent.name
        scene_id = scene_dir.split("-", 1)[-1] if "-" in scene_dir else sem_txt.stem
        for line in sem_txt.read_text(errors="ignore").splitlines():
            m = line_re.match(line.strip())
            if not m:
                continue
            sid = int(m.group(1))
            name = m.group(2)
            region = int(m.group(3))
            cat = classify_label(name)
            if cat not in CANONICAL:
                continue
            by_cat[cat].append(
                {
                    "scene_id": scene_id,
                    "scene_filter": scene_id,
                    "semantic_id": sid,
                    "object_category": cat,
                    "label_name": name,
                    "region_id": region,
                    "dataset_source": "hm3d_semantic_small_v1",
                    "task_group": "small",
                }
            )
    print(
        "[small-enum]",
        {c: len(by_cat[c]) for c in CANONICAL},
        "n_semantic_files=",
        len(files),
    )
    return by_cat


def _sample_small(by_cat: Dict[str, List[dict]], rng: random.Random, n: int) -> Tuple[List[dict], Dict[str, Any]]:
    """Build N episodes per small cat with diverse scenes/instances.

    Start poses are placeholders filled later by validate/spawn (navmesh + ≥2m).
    """
    episodes = []
    gt_map: Dict[str, Any] = {"metric_version": "mm_v1", "instances_by_list_id": {}}
    for cat in SMALL_CATEGORIES:
        pool = list(by_cat.get(cat) or [])
        rng.shuffle(pool)
        # Unique (scene, semantic_id)
        uniq = []
        seen = set()
        for r in pool:
            key = (r["scene_filter"], r["semantic_id"])
            if key in seen:
                continue
            seen.add(key)
            uniq.append(r)
        # Sample starts: for each instance create one episode; if short, multi-start later
        # Multi-start variants on same instance to reach n when instances < n
        variants: List[dict] = []
        if uniq:
            k = 0
            while len(variants) < n:
                base = uniq[k % len(uniq)]
                extra = dict(base)
                extra["start_variant"] = len(variants) // max(1, len(uniq))
                variants.append(extra)
                k += 1
        shortfall = max(0, n - len(uniq)) if uniq else n
        for j, r in enumerate(variants[:n]):
            eid = f"small_{cat}_{j:03d}"
            floor_id = r.get("region_id")
            ep = {
                "id": eid,
                "episode_id": eid,
                "scene_id": r["scene_id"],
                "scene_filter": r["scene_filter"],
                "object_category": cat,
                "category": cat,
                "task_group": "small",
                "dataset_source": "hm3d_semantic_small_v1",
                "semantic_id_hint_eval_only": r["semantic_id"],
                "label_name": r.get("label_name"),
                "floor_id": floor_id,
                "start_position": None,  # filled by spawn validator
                "start_rotation": None,
                "random_seed": SEED + j,
                "min_start_dist_m": 2.0,
                "shortfall_note": shortfall if (shortfall and j == 0) else None,
            }
            episodes.append(ep)
            gt_map["instances_by_list_id"][eid] = {
                "scene_filter": r["scene_filter"],
                "object_category": cat,
                "semantic_ids": [int(r["semantic_id"])],
                "note": "category-level success accepts any same-class instance on floor; "
                "hint id is construction seed only",
            }
        print(
            f"[small] {cat}: instances_unique={len(uniq)} episodes={len(variants[:n])} "
            f"shortfall_instances={shortfall}"
        )
    return episodes, gt_map


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per_category", type=int, default=PER_CAT)
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1.json",
    )
    ap.add_argument(
        "--gt_out",
        type=Path,
        default=ROOT
        / "adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_gt.json",
    )
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    rng = random.Random(int(args.seed))

    large_pool = _load_objectnav_pool()
    large_eps = _sample_large(large_pool, rng, int(args.per_category))
    small_pool = _enumerate_small_instances()
    small_eps, gt_map = _sample_small(small_pool, rng, int(args.per_category))

    # Large GT: category-level — empty semantic ids filled at runtime from scene
    for e in large_eps:
        gt_map["instances_by_list_id"][e["id"]] = {
            "scene_filter": e["scene_filter"],
            "object_category": e["object_category"],
            "semantic_ids": None,
            "note": "resolved at eval time from SemanticScene by category",
        }

    doc = {
        "name": "mm_objectnav_1000_v1",
        "metric_version": "mm_v1",
        "random_seed": int(args.seed),
        "per_category": int(args.per_category),
        "n_large": len(large_eps),
        "n_small": len(small_eps),
        "n_total": len(large_eps) + len(small_eps),
        "success_protocol": {
            "mm_success": "STOP∧GT_visible≥0.1%∧median_dist≤1.0∧safe",
            "view_points": "archive_only_not_success",
        },
        "config_defaults": "adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env",
        "episodes": large_eps + small_eps,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=2) + "\n")
    args.gt_out.write_text(json.dumps(gt_map, indent=2) + "\n")
    digest = {
        "list_path": str(args.out),
        "list_sha256": _sha256_file(args.out),
        "gt_path": str(args.gt_out),
        "gt_sha256": _sha256_file(args.gt_out),
        "n_total": doc["n_total"],
        "n_large": doc["n_large"],
        "n_small": doc["n_small"],
    }
    (args.out.parent / "mm_objectnav_1000_v1.sha256.json").write_text(
        json.dumps(digest, indent=2) + "\n"
    )
    print(json.dumps(digest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
