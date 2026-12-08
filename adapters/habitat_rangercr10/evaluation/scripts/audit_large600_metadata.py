#!/usr/bin/env python3
# ################################
# VLN adapt: lightweight metadata audit for mm_objectnav_1000_v1_large600_final.
# No navigation; no full spawn regeneration. Flags illegal / incomplete tasks.
# ################################
"""Audit large600 list: ids, categories, scene files, spawn files, raise pin."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List


def _host_spawn(p: str) -> Path:
    s = str(p or "")
    s = s.replace(
        "/workspace/VLN_Mobilemanipulator",
        "/home/ubuntu/locomani/VLN_Mobilemanipulator",
    )
    return Path(s)


def _scene_path(scene_id: str, hm3d_root: Path) -> Path:
    rel = scene_id
    if "hm3d_v0.2/" in scene_id:
        rel = scene_id.split("hm3d_v0.2/", 1)[1]
    return hm3d_root / rel


def audit(list_path: Path, hm3d_root: Path) -> Dict[str, Any]:
    data = json.loads(list_path.read_text())
    eps: List[Dict[str, Any]] = list(data.get("episodes") or [])
    ids = Counter(e.get("id") for e in eps)
    cats = Counter(e.get("object_category") or e.get("category") for e in eps)
    missing_spawn: List[str] = []
    missing_scene: List[str] = []
    raise_pins: Counter = Counter()
    stage410: List[str] = []
    confirmed_illegal: List[Dict[str, Any]] = []

    # Known stage416 init-penetration fails (smoke12 evidence).
    known_bad = {
        "large_sofa_009": "stage416_z030_init_penetration_base_box",
        "large_plant_013": "stage416_z030_init_penetration_multi_link",
    }

    for e in eps:
        eid = str(e.get("id"))
        sp = _host_spawn(e.get("force_spawn_json") or "")
        if not sp.is_file():
            missing_spawn.append(eid)
        else:
            sj = json.loads(sp.read_text())
            rj = str(sj.get("raise_json") or "")
            if "stage416" in rj:
                raise_pins["stage416"] += 1
            elif "stage410" in rj:
                raise_pins["stage410d"] += 1
                stage410.append(eid)
            else:
                raise_pins[Path(rj).name if rj else "none"] += 1
            if eid in known_bad:
                confirmed_illegal.append(
                    {
                        "id": eid,
                        "reason": known_bad[eid],
                        "force_spawn_json": str(sp),
                        "raise_json": rj,
                        "spawn_claimed_penetration": (sj.get("spawn") or {}).get(
                            "initial_penetration"
                        ),
                        "note": (
                            "Spawn JSON validated under stage410d z040; formal "
                            "PPO_RAISE is stage416 z030 — claim initial_penetration=false "
                            "is stale."
                        ),
                    }
                )
        sc = _scene_path(str(e.get("scene_id") or ""), hm3d_root)
        if not sc.is_file():
            missing_scene.append(eid)

    return {
        "list": str(list_path),
        "n_episodes": len(eps),
        "n_unique_ids": len(ids),
        "duplicate_ids": sorted([k for k, v in ids.items() if v > 1]),
        "category_counts": dict(cats),
        "missing_spawn_host": missing_spawn,
        "missing_scene": missing_scene,
        "raise_json_pins": dict(raise_pins),
        "n_stage410d_raise_pin": len(stage410),
        "stage410d_note": (
            "raise_json pin is metadata from spawn generation; runtime uses "
            "PPO_RAISE_JSON=stage416. Only confirmed init-penetration fails are "
            "illegal_spawn — do not mass-invalidate all stage410d pins."
        ),
        "confirmed_illegal_under_stage416": confirmed_illegal,
        "ok_six_cats_100": all(cats.get(c) == 100 for c in (
            "chair", "bed", "sofa", "plant", "toilet", "tv_monitor"
        )),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--list",
        type=Path,
        default=Path(
            "/home/ubuntu/locomani/VLN_Mobilemanipulator/adapters/"
            "habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json"
        ),
    )
    ap.add_argument(
        "--hm3d-root",
        type=Path,
        default=Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d"),
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=Path(
            "/home/ubuntu/locomani/VLN_Mobilemanipulator/reports/"
            "mm_objectnav_1000_v1/nav_term_fix_v1/large600_metadata_audit.json"
        ),
    )
    args = ap.parse_args()
    rep = audit(args.list, args.hm3d_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rep, indent=2))
    print(json.dumps({k: rep[k] for k in rep if k != "confirmed_illegal_under_stage416"}, indent=2))
    print("confirmed_illegal", json.dumps(rep["confirmed_illegal_under_stage416"], indent=2))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
# ################################
