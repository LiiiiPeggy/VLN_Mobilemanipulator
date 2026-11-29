# ################################
# VLN adapt: unified large/small ObjectNav episode loading for MM-SR
# ################################
"""Load ObjectNav-v2 episodes or self-built small-object episodes.

Online navigator receives only object_category (+ start pose). GT instance
sets are for offline eval and must not enter the control loop.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

LARGE_CATEGORIES = ("chair", "bed", "sofa", "plant", "toilet", "tv_monitor")
SMALL_CATEGORIES = ("cup", "bowl", "remote", "bottle")
ALL_MM_CATEGORIES = LARGE_CATEGORIES + SMALL_CATEGORIES


def _open_json(path: Path) -> Any:
    p = Path(path)
    if str(p).endswith(".gz"):
        with gzip.open(p, "rt") as f:
            return json.load(f)
    return json.loads(p.read_text())


def load_episode_from_objectnav(
    objectnav_root: Path,
    *,
    scene_filter: Optional[str] = None,
    category_filter: Optional[str] = None,
    episode_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Existing ObjectNav loader path (goals may be empty in raw JSON)."""
    # Reuse historical helper if present.
    try:
        from .apexnav_real_episode import load_episode  # type: ignore

        ep = load_episode(
            Path(objectnav_root),
            scene_filter=scene_filter or None,
            category_filter=category_filter or None,
            episode_id=episode_id or None,
        )
        ep = dict(ep)
        ep.setdefault("dataset_source", "hm3d_objectnav_v2")
        ep.setdefault("task_group", "large" if ep.get("object_category") in LARGE_CATEGORIES else "unknown")
        return ep
    except Exception:
        pass

    root = Path(objectnav_root)
    content = root / "content"
    if not content.is_dir():
        content = root / "content_json"
    files = sorted(content.glob("*.json*"))
    for fp in files:
        data = _open_json(fp)
        for ep in data.get("episodes") or []:
            if scene_filter and scene_filter not in str(ep.get("scene_id", "")):
                continue
            if category_filter and str(ep.get("object_category")) != str(category_filter):
                continue
            if episode_id is not None and str(ep.get("episode_id")) != str(episode_id):
                continue
            out = dict(ep)
            out["dataset_source"] = "hm3d_objectnav_v2"
            out["task_group"] = "large"
            # Attach goals from goals_by_category when episode.goals empty
            if not out.get("goals"):
                gbc = data.get("goals_by_category") or {}
                cat = out.get("object_category")
                scene_key = None
                for k in gbc:
                    if k.endswith(f"_{cat}"):
                        scene_key = k
                        break
                if scene_key:
                    out["goals"] = gbc[scene_key]
            return out
    raise RuntimeError(
        f"episode not found scene={scene_filter} cat={category_filter} id={episode_id}"
    )


def load_episode_from_list_entry(entry: Mapping[str, Any]) -> Dict[str, Any]:
    """Normalize a frozen list row into a runtime episode dict."""
    e = dict(entry)
    cat = str(e.get("object_category") or e.get("category") or "")
    group = e.get("task_group")
    if group is None:
        group = "large" if cat in LARGE_CATEGORIES else ("small" if cat in SMALL_CATEGORIES else "unknown")
    out = {
        "episode_id": e.get("episode_id") or e.get("id"),
        "list_id": e.get("id") or e.get("list_id"),
        "scene_id": e.get("scene_id") or e.get("scene_filter"),
        "object_category": cat,
        "start_position": e.get("start_position") or e.get("adapted_spawn", {}).get("start_position"),
        "start_rotation": e.get("start_rotation") or e.get("adapted_spawn", {}).get("start_rotation"),
        "floor_id": e.get("floor_id"),
        "dataset_source": e.get("dataset_source")
        or ("hm3d_objectnav_v2" if group == "large" else "hm3d_semantic_small_v1"),
        "task_group": group,
        "random_seed": e.get("random_seed"),
        "goals": e.get("goals") or [],  # small: empty; large: may carry view_points for archive only
        "goals_for_nav": False,  # never feed goals into online policy
        "force_spawn_json": e.get("force_spawn_json"),
        "original_spawn": e.get("original_spawn"),
        "adapted_spawn": e.get("adapted_spawn"),
        "eval_gt_ref": e.get("eval_gt_ref"),  # path key into GT map (eval-only)
    }
    return out


def detect_label_for_category(category: str) -> Dict[str, Any]:
    """Map task category → ApexNav detect_label / llm key / similar_answer policy."""
    cat = str(category).strip().lower()
    # Large (HM3D ObjectNav)
    large_map = {
        "chair": ("chair", None, False),
        "bed": ("bed", None, False),
        "plant": ("potted plant", ["plant", "flower", "vase"], False),
        "toilet": ("toilet", None, False),
        "tv_monitor": ("tv", ["television", "monitor", "screen"], False),
        "sofa": ("couch", None, False),
    }
    if cat in large_map:
        label, extras, empty_sim = large_map[cat]
        detect = label if not extras else "|".join([label] + list(extras))
        return {
            "hm3d_object_category": cat,
            "label": label,
            "detect_label": detect,
            "empty_similar_answer": empty_sim,
            "task_group": "large",
        }
    # Small — COCO canonical; similar_answer=[] (no LLM expansion)
    small_map = {
        "cup": "cup",
        "bowl": "bowl",
        "remote": "remote",
        "bottle": "bottle",
        "mug": "cup",
    }
    if cat in small_map:
        label = small_map[cat]
        return {
            "hm3d_object_category": cat if cat != "mug" else "cup",
            "label": label,
            "detect_label": label,
            "empty_similar_answer": True,
            "task_group": "small",
        }
    return {
        "hm3d_object_category": cat,
        "label": cat,
        "detect_label": cat,
        "empty_similar_answer": True,
        "task_group": "unknown",
    }
