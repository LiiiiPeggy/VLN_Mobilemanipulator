# ################################
# VLN adapt: offline MM-SR evaluator (GT semantic only; never controls robot)
# ################################
"""MM-Success = autonomous STOP ∧ correct-class visible ∧ distance ≤1m ∧ safe stop.

metric_version = mm_v1
mm_success ∈ {true, false, null}  (null = missing evidence / unscorable)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

import numpy as np

from .observation_metrics import (
    DEFAULT_DISTANCE_MAX_M,
    DEFAULT_VISIBLE_RATIO_MIN,
    METRIC_VERSION,
    observation_metrics,
)

# Termination reasons that count as "autonomous task-complete STOP"
TARGET_STOP_REASONS = frozenset(
    {
        "target_confirmed_stop",
        "planner_stop",  # only counted if online confirmed flag also true
    }
)


def semantic_ids_for_category(
    category: str,
    id_to_canonical: Mapping[int, str],
) -> Set[int]:
    cat = str(category).strip().lower()
    return {int(i) for i, c in id_to_canonical.items() if str(c).strip().lower() == cat}


def gt_masks_by_instance(
    semantic_image: np.ndarray,
    semantic_ids: Iterable[int],
) -> Dict[int, np.ndarray]:
    sem = np.asarray(semantic_image)
    if sem.ndim == 3:
        sem = sem[..., 0]
    out = {}
    for sid in semantic_ids:
        m = sem == int(sid)
        if bool(m.any()):
            out[int(sid)] = m
    return out


def score_frame_gt(
    semantic_image: np.ndarray,
    depth: np.ndarray,
    semantic_ids: Sequence[int],
    *,
    intrinsics: Optional[Mapping[str, float]] = None,
    visible_ratio_min: float = DEFAULT_VISIBLE_RATIO_MIN,
    distance_max_m: float = DEFAULT_DISTANCE_MAX_M,
) -> Dict[str, Any]:
    """Score one frame: any single instance must satisfy BOTH visibility and distance."""
    masks = gt_masks_by_instance(semantic_image, semantic_ids)
    best = None
    per_inst = []
    for sid, mask in masks.items():
        met = observation_metrics(
            mask,
            depth,
            intrinsics,
            visible_ratio_min=visible_ratio_min,
            distance_max_m=distance_max_m,
        )
        row = {"semantic_id": int(sid), **met}
        per_inst.append(row)
        if met.get("ok") and (best is None or (met.get("visible_ratio") or 0) > (best.get("visible_ratio") or 0)):
            best = row
    obs_ok = best is not None and bool(best.get("ok"))
    return {
        "metric_version": METRIC_VERSION,
        "observation_ok": obs_ok,
        "best_instance": best,
        "per_instance": per_inst,
        "n_visible_instances": len(masks),
    }


def evaluate_episode_mm(
    *,
    termination: Optional[str],
    online_confirmed: Optional[bool],
    stop_safe: Optional[bool],
    stop_frame_gt: Optional[Mapping[str, Any]],
    any_frame_observation_ok: bool,
    evidence_missing: bool = False,
) -> Dict[str, Any]:
    """Independent offline MM verdict. Does not mutate robot state."""
    term = str(termination or "")
    # ################################
    # VLN adapt: missing STOP evidence must not be scored as failure/success.
    # ################################
    if evidence_missing or (
        stop_frame_gt is None
        and term in ("target_confirmed_stop", "planner_stop")
        and bool(online_confirmed)
    ):
        return {
            "metric_version": METRIC_VERSION,
            "mm_success": None,
            "reason": "evidence_missing",
            "observation_success": None,
            "correct_confirmation": None,
        }

    # ################################
    # VLN adapt: missing GT semantic IDs ⇒ unscorable (None), not false fail.
    # formal600 plant/tv often hit no_gt_semantic_ids_for_category.
    # ################################
    _gt = stop_frame_gt or {}
    _gt_reason = str(_gt.get("reason") or (_gt.get("score") or {}).get("reason") or "")
    if _gt_reason in (
        "no_gt_semantic_ids_for_category",
        "gt_rescore_exception",
    ):
        return {
            "metric_version": METRIC_VERSION,
            "mm_success": None,
            "reason": _gt_reason,
            "observation_success": None,
            "correct_confirmation": None,
        }
    # ################################

    auto_stop = term == "target_confirmed_stop" or (
        term == "planner_stop" and bool(online_confirmed)
    )
    obs_at_stop = bool((stop_frame_gt or {}).get("observation_ok"))
    # ################################
    # stop_safe=None is NOT assumed safe (was incorrectly True).
    # ################################
    if stop_safe is None and auto_stop:
        return {
            "metric_version": METRIC_VERSION,
            "mm_success": None,
            "reason": "safety_evidence_missing",
            "observation_success": bool(any_frame_observation_ok),
            "correct_confirmation": None,
            "auto_stop": True,
            "obs_at_stop": obs_at_stop,
            "stop_safe": None,
        }
    safe = bool(stop_safe) if stop_safe is not None else False

    # ################################
    # VLN adapt: illegal spawn / init penetration is not a navigation fail —
    # do not score as target_not_found (smoke12 sofa_009 / plant_013).
    # ################################
    if term in (
        "infrastructure_failure",
        "exception",
        "perception_error",
        "invalid_initial_penetration",
    ):
        return {
            "metric_version": METRIC_VERSION,
            "mm_success": None,
            "reason": (
                "illegal_spawn_penetration"
                if term == "invalid_initial_penetration"
                else "infrastructure_or_eval_exception"
            ),
            "observation_success": bool(any_frame_observation_ok),
            "correct_confirmation": None,
        }
    # ################################

    mm_success = bool(auto_stop and obs_at_stop and safe)
    reason = "success" if mm_success else "fail"
    if auto_stop and not obs_at_stop:
        reason = "wrong_or_invalid_observation_at_stop"
    elif auto_stop and not safe:
        reason = "unsafe_stop_configuration"
    elif not auto_stop and any_frame_observation_ok:
        reason = "observed_but_no_confirmed_stop"
    elif not auto_stop:
        reason = "no_confirmed_stop"

    correct_conf = None
    if auto_stop:
        correct_conf = bool(obs_at_stop)

    return {
        "metric_version": METRIC_VERSION,
        "mm_success": mm_success,
        "reason": reason,
        "observation_success": bool(any_frame_observation_ok),
        "correct_confirmation": correct_conf,
        "auto_stop": auto_stop,
        "obs_at_stop": obs_at_stop,
        "stop_safe": safe,
    }


def load_gt_instance_map(path: Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text())


def fail_bucket_mm(mm: Mapping[str, Any], termination: str) -> str:
    """Coarse failure taxonomy for reporting."""
    if mm.get("mm_success") is True:
        return "success"
    reason = str(mm.get("reason") or "")
    term = str(termination or "")
    # ################################
    # VLN adapt: spawn illegality ≠ target_not_found.
    # ################################
    if term == "invalid_initial_penetration" or reason == "illegal_spawn_penetration":
        return "illegal_spawn_penetration"
    if mm.get("mm_success") is None:
        return "infrastructure_or_unscorable"
    if reason == "wrong_or_invalid_observation_at_stop":
        return "wrong_target_stop"
    if reason == "observed_but_no_confirmed_stop":
        return "observed_but_no_stop"
    if term in ("step_budget_exhausted", "explore_budget_exhausted"):
        return "budget_exhausted"
    if term in ("planner_stop",) and not mm.get("auto_stop"):
        return "unconfirmed_planner_stop"
    if "NO_FRONTIER" in term.upper() or term in (
        "planner_stop",
    ):
        # Distinguish via expl if available — default path stuck/unreachable
        return "path_unreachable_or_stuck"
    if reason == "no_confirmed_stop":
        return "target_not_found"
    return "other_fail"
    # ################################
