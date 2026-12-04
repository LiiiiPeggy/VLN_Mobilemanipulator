# ################################
# VLN adapt: online visual target confirmation (2-of-3 independent frames)
# ################################
"""Online STOP confirmation from predicted masks + depth.

Does NOT use Habitat semantic_id / GT.

################################
v1 (legacy): 2-of-3 on raw YOLO/DINO+SAM masks with camera-frame association.
  Problem: ApexNav ObjectMap may still be EXPLORATION (no reliable cluster) while
  Python latches /habitat/target_confirmed on edge false positives
  (e.g. large_chair_fill_086 cabinet edge, chair@0.69, vis≈2.1%).

v2: Keep 2-of-3, but align with ApexNav search modes + world-frame identity:
  - Prefer EXPL_RESULT in {SEARCH_BEST, OVER_DEPTH, SUSPICIOUS} (ObjectMap path).
  - SEARCH_EXTREME alone is not enough (low-conf ObjectMap path).
  - During pure EXPLORATION, only accept geometrically complete observations
    (higher visible_ratio) so real large chairs can still confirm without SEARCH.
  - Incomplete image-boundary crops need more evidence (not a hard edge ban).
  - Associate on world-frame XY when available (same physical instance).
################################
"""

from __future__ import annotations

from collections import deque
from typing import Any, Deque, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .observation_metrics import (
    DEFAULT_DISTANCE_MAX_M,
    DEFAULT_VISIBLE_RATIO_MIN,
    best_primary_mask,
    observation_metrics,
)

DEFAULT_WINDOW = 3
DEFAULT_NEED = 2
DEFAULT_ASSOC_DIST_M = 0.75
# ################################
# ApexNav EXPL_RESULT (exploration_manager.h):
#   0 EXPLORATION
#   1 SEARCH_BEST_OBJECT
#   2 SEARCH_OVER_DEPTH_OBJECT
#   3 SEARCH_SUSPICIOUS_OBJECT
#   4 NO_PASSABLE_FRONTIER
#   5 NO_COVERABLE_FRONTIER
#   6 SEARCH_EXTREME
# ################################
EXPL_SEARCH_BEST = 1
EXPL_SEARCH_OVER_DEPTH = 2
EXPL_SEARCH_SUSPICIOUS = 3
EXPL_SEARCH_EXTREME = 6
# ObjectMap-driven reliable search (not EXTREME).
APEXNAV_RELIABLE_SEARCH = frozenset(
    {EXPL_SEARCH_BEST, EXPL_SEARCH_OVER_DEPTH, EXPL_SEARCH_SUSPICIOUS}
)
# Explore-mode confirm needs a clearly filled object (not a 2% edge scrap).
# Does NOT change MM-SR DEFAULT_VISIBLE_RATIO_MIN (still 0.1% for distance/vis ok).
DEFAULT_EXPLORE_CONFIRM_VISIBLE_MIN = 0.05
# Boundary-cropped masks below this are "incomplete" even in SEARCH — defer STOP.
DEFAULT_BOUNDARY_INCOMPLETE_VISIBLE_MIN = 0.05
DEFAULT_BOUNDARY_MARGIN_PX = 2


def mask_bbox_xyxy(mask: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
    m = np.asarray(mask)
    if m.ndim == 3:
        m = m[..., 0]
    ys, xs = np.where(m.astype(bool))
    if ys.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def bbox_touches_image_boundary(
    bbox_xyxy: Optional[Sequence[float]],
    image_hw: Optional[Sequence[int]],
    *,
    margin_px: int = DEFAULT_BOUNDARY_MARGIN_PX,
) -> bool:
    if bbox_xyxy is None or image_hw is None:
        return False
    h, w = int(image_hw[0]), int(image_hw[1])
    x1, y1, x2, y2 = [float(v) for v in bbox_xyxy]
    m = int(margin_px)
    return bool(x1 <= m or y1 <= m or x2 >= (w - 1 - m) or y2 >= (h - 1 - m))


def world_centroid_from_mask_depth(
    mask: np.ndarray,
    depth: np.ndarray,
    *,
    intrinsics: Mapping[str, float],
    camera_R_ros: np.ndarray,
    camera_t_ros: np.ndarray,
    depth_min_m: float = 1e-4,
    depth_max_m: float = 5.0,
) -> Optional[np.ndarray]:
    """Median world XYZ (ROS) of mask×depth; None if too few valid points."""
    m = np.asarray(mask)
    if m.ndim == 3:
        m = m[..., 0]
    m = m.astype(bool)
    d = np.asarray(depth, dtype=np.float32)
    if d.ndim == 3:
        d = d[..., 0]
    ys, xs = np.where(m)
    if ys.size == 0:
        return None
    z = d[ys, xs]
    valid = np.isfinite(z) & (z > float(depth_min_m)) & (z <= float(depth_max_m))
    if int(valid.sum()) < 8:
        return None
    fx = float(intrinsics["fx"])
    fy = float(intrinsics.get("fy", intrinsics["fx"]))
    cx = float(intrinsics["cx"])
    cy = float(intrinsics["cy"])
    zv = z[valid].astype(np.float64)
    xv = (xs[valid].astype(np.float64) - cx) * zv / fx
    yv = (ys[valid].astype(np.float64) - cy) * zv / fy
    local = np.stack([xv, yv, zv], axis=1)
    R = np.asarray(camera_R_ros, dtype=np.float64).reshape(3, 3)
    t = np.asarray(camera_t_ros, dtype=np.float64).reshape(3)
    world = (R @ local.T).T + t[None, :]
    return np.median(world, axis=0).astype(np.float64)


class TargetConfirmTracker:
    def __init__(
        self,
        *,
        window: int = DEFAULT_WINDOW,
        need: int = DEFAULT_NEED,
        visible_ratio_min: float = DEFAULT_VISIBLE_RATIO_MIN,
        distance_max_m: float = DEFAULT_DISTANCE_MAX_M,
        assoc_dist_m: float = DEFAULT_ASSOC_DIST_M,
        explore_confirm_visible_min: float = DEFAULT_EXPLORE_CONFIRM_VISIBLE_MIN,
        boundary_incomplete_visible_min: float = DEFAULT_BOUNDARY_INCOMPLETE_VISIBLE_MIN,
        require_apexnav_search: bool = True,
    ) -> None:
        self.window = int(window)
        self.need = int(need)
        self.visible_ratio_min = float(visible_ratio_min)
        self.distance_max_m = float(distance_max_m)
        self.assoc_dist_m = float(assoc_dist_m)
        self.explore_confirm_visible_min = float(explore_confirm_visible_min)
        self.boundary_incomplete_visible_min = float(boundary_incomplete_visible_min)
        self.require_apexnav_search = bool(require_apexnav_search)
        self._hist: Deque[Dict[str, Any]] = deque(maxlen=self.window)
        self._last_centroid: Optional[np.ndarray] = None  # camera (u,v,z) fallback
        self._last_world_centroid: Optional[np.ndarray] = None
        self.confirmed = False
        self.last_metrics: Optional[Dict[str, Any]] = None
        self.last_diag: Optional[Dict[str, Any]] = None

    def reset(self) -> None:
        self._hist.clear()
        self._last_centroid = None
        self._last_world_centroid = None
        self.confirmed = False
        self.last_metrics = None
        self.last_diag = None

    def _centroid_cam(
        self, mask: np.ndarray, depth: np.ndarray, metrics: Mapping[str, Any]
    ) -> Optional[np.ndarray]:
        """Rough camera-frame centroid from mask+depth (Z along optical)."""
        if not metrics.get("depth_valid_ok"):
            return None
        m = np.asarray(mask).astype(bool)
        if m.ndim == 3:
            m = m[..., 0]
        d = np.asarray(depth, dtype=np.float32)
        if d.ndim == 3:
            d = d[..., 0]
        ys, xs = np.where(m)
        if ys.size == 0:
            return None
        z = d[ys, xs]
        valid = np.isfinite(z) & (z > 1e-4) & (z <= 5.0)
        if int(valid.sum()) < 8:
            return None
        return np.array(
            [float(np.median(xs[valid])), float(np.median(ys[valid])), float(np.median(z[valid]))],
            dtype=np.float64,
        )

    def _apexnav_search_ok(self, expl_result: Optional[int]) -> bool:
        if expl_result is None:
            return False
        return int(expl_result) in APEXNAV_RELIABLE_SEARCH

    def update(
        self,
        *,
        step: int,
        depth: np.ndarray,
        masks: Sequence[np.ndarray],
        label_list: Sequence[int],
        score_list: Sequence[float],
        intrinsics: Optional[Mapping[str, float]] = None,
        observation_id: Optional[str] = None,
        expl_result: Optional[int] = None,
        world_centroid: Optional[Sequence[float]] = None,
        bbox_xyxy: Optional[Sequence[float]] = None,
        image_hw: Optional[Sequence[int]] = None,
        detector_source: Optional[str] = None,
        detected_class: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Ingest one independent observation. Same observation_id twice is ignored."""
        if observation_id is not None and self._hist:
            if self._hist[-1].get("observation_id") == observation_id:
                out = {
                    "accepted": False,
                    "reason": "duplicate_observation_id",
                    "confirmed": self.confirmed,
                    "metrics": self.last_metrics,
                    "n_ok_in_window": sum(1 for h in self._hist if h.get("ok")),
                    "diag": {
                        "observation_id": observation_id,
                        "observation_independent": False,
                        "stop_decision": "hold_duplicate",
                    },
                }
                self.last_diag = out["diag"]
                return out

        mask, idx, score = best_primary_mask(list(masks), list(label_list), list(score_list))
        if mask is None:
            entry = {
                "step": step,
                "ok": False,
                "reason": "no_primary_detection",
                "observation_id": observation_id,
                "score": None,
                "centroid": None,
                "world_centroid": None,
            }
            self._hist.append(entry)
            self.confirmed = False
            self.last_metrics = None
            diag = {
                "observation_id": observation_id,
                "observation_independent": True,
                "detector_source": detector_source,
                "detected_class": detected_class,
                "expl_result": expl_result,
                "apexnav_search_ok": self._apexnav_search_ok(expl_result),
                "confirmation_count": 0,
                "confirmation_reason": "no_primary_detection",
                "stop_decision": "no_detection",
            }
            self.last_diag = diag
            return {
                "accepted": True,
                "reason": "no_primary_detection",
                "confirmed": False,
                "metrics": None,
                "n_ok_in_window": sum(1 for h in self._hist if h.get("ok")),
                "diag": diag,
            }

        metrics = observation_metrics(
            mask,
            depth,
            intrinsics,
            visible_ratio_min=self.visible_ratio_min,
            distance_max_m=self.distance_max_m,
        )
        self.last_metrics = metrics
        centroid = self._centroid_cam(mask, depth, metrics)
        if world_centroid is not None:
            wc = np.asarray(world_centroid, dtype=np.float64).reshape(-1)
            world_c = wc[:3] if wc.size >= 3 else None
        else:
            world_c = None

        if bbox_xyxy is None:
            bbox_xyxy = mask_bbox_xyxy(mask)
        if image_hw is None:
            d_hw = np.asarray(depth)
            image_hw = (int(d_hw.shape[0]), int(d_hw.shape[1]))
        touches_boundary = bbox_touches_image_boundary(bbox_xyxy, image_hw)
        vis = float(metrics.get("visible_ratio") or 0.0)
        search_ok = self._apexnav_search_ok(expl_result)

        # ################################
        # Gate A: incomplete boundary crop (cabinet edge / heavy truncation).
        # Real chairs may sit on the border if they still fill enough of the frame.
        # ################################
        incomplete_boundary = bool(
            touches_boundary and vis < self.boundary_incomplete_visible_min
        )

        # ################################
        # Gate B: ApexNav ObjectMap search vs explore-mode completeness.
        # ################################
        apexnav_gate_ok = True
        apexnav_gate_reason = "ok"
        if self.require_apexnav_search:
            if search_ok:
                apexnav_gate_ok = True
                apexnav_gate_reason = "apexnav_reliable_search"
            elif vis >= self.explore_confirm_visible_min:
                apexnav_gate_ok = True
                apexnav_gate_reason = "explore_complete_observation"
            else:
                apexnav_gate_ok = False
                apexnav_gate_reason = "apexnav_not_in_search_and_incomplete"

        # Association: prefer world XY; fall back to camera (u,v,z).
        assoc_ok = True
        assoc_mode = "none"
        if metrics.get("ok") and world_c is not None and self._last_world_centroid is not None:
            assoc_mode = "world_xy"
            dxy = float(
                np.hypot(
                    world_c[0] - self._last_world_centroid[0],
                    world_c[1] - self._last_world_centroid[1],
                )
            )
            if dxy > self.assoc_dist_m:
                assoc_ok = False
        elif metrics.get("ok") and centroid is not None and self._last_centroid is not None:
            assoc_mode = "camera_uvz"
            dz = abs(float(centroid[2]) - float(self._last_centroid[2]))
            dpx = float(
                np.hypot(
                    centroid[0] - self._last_centroid[0],
                    centroid[1] - self._last_centroid[1],
                )
            )
            if dz > self.assoc_dist_m and dpx > 80.0:
                assoc_ok = False

        # ################################
        # New instance → clear window so oks do not merge across targets.
        # ################################
        if metrics.get("ok") and not assoc_ok:
            self._hist.clear()
            if world_c is not None:
                self._last_world_centroid = world_c
            if centroid is not None:
                self._last_centroid = centroid
            assoc_ok = True
            assoc_mode = assoc_mode + "_reset"

        geom_ok = bool(metrics.get("ok"))
        frame_ok = bool(
            geom_ok and assoc_ok and apexnav_gate_ok and (not incomplete_boundary)
        )
        reason = "ok"
        if not geom_ok:
            reason = str(metrics.get("reason") or "geometry_fail")
        elif incomplete_boundary:
            reason = "incomplete_boundary_observation"
        elif not apexnav_gate_ok:
            reason = apexnav_gate_reason
        elif not assoc_ok:
            reason = "assoc_fail"

        if frame_ok:
            if world_c is not None:
                self._last_world_centroid = world_c
            if centroid is not None:
                self._last_centroid = centroid

        entry = {
            "step": step,
            "ok": frame_ok,
            "reason": reason,
            "assoc_ok": assoc_ok,
            "assoc_mode": assoc_mode,
            "observation_id": observation_id,
            "score": score,
            "mask_index": idx,
            "centroid": centroid.tolist() if centroid is not None else None,
            "world_centroid": world_c.tolist() if world_c is not None else None,
            "bbox_xyxy": [float(x) for x in bbox_xyxy] if bbox_xyxy is not None else None,
            "bbox_touches_image_boundary": bool(touches_boundary),
            "incomplete_boundary": bool(incomplete_boundary),
            "expl_result": expl_result,
            "apexnav_search_ok": bool(search_ok),
            "apexnav_gate_reason": apexnav_gate_reason,
            "detector_source": detector_source,
            "detected_class": detected_class,
            "metrics": {
                "visible_ratio": metrics.get("visible_ratio"),
                "median_distance_m": metrics.get("median_distance_m"),
                "ok": metrics.get("ok"),
            },
        }
        self._hist.append(entry)
        n_ok = sum(1 for h in self._hist if h.get("ok"))
        self.confirmed = bool(frame_ok and n_ok >= self.need)
        diag = {
            "observation_id": observation_id,
            "timestamp_step": step,
            "observation_independent": True,
            "detector_source": detector_source,
            "detected_class": detected_class,
            "raw_detection_confidence": score,
            "bbox": [float(x) for x in bbox_xyxy] if bbox_xyxy is not None else None,
            "bbox_touches_image_boundary": bool(touches_boundary),
            "mask_area_ratio": metrics.get("visible_ratio"),
            "mask_depth_valid_ratio": metrics.get("depth_cover"),
            "median_depth": metrics.get("median_distance_m"),
            "world_points_valid": world_c is not None,
            "world_centroid": world_c.tolist() if world_c is not None else None,
            "object_cluster_id": None,  # ObjectMap id not exposed over ROS; SEARCH proxy used
            "associated_class": detected_class,
            "fused_class_confidence": None,
            "expl_result": expl_result,
            "apexnav_search_ok": bool(search_ok),
            "apexnav_gate_reason": apexnav_gate_reason,
            "assoc_mode": assoc_mode,
            "confirmation_count": n_ok,
            "confirmation_reason": reason,
            "stop_decision": "confirm" if self.confirmed else "continue",
        }
        self.last_diag = diag
        return {
            "accepted": True,
            "reason": "updated",
            "confirmed": self.confirmed,
            "metrics": metrics,
            "n_ok_in_window": n_ok,
            "window": list(self._hist),
            "frame_ok": frame_ok,
            "frame_reason": reason,
            "diag": diag,
        }

    def snapshot(self) -> Dict[str, Any]:
        return {
            "confirmed": self.confirmed,
            "n_ok_in_window": sum(1 for h in self._hist if h.get("ok")),
            "window_len": len(self._hist),
            "last_metrics": self.last_metrics,
            "last_diag": self.last_diag,
        }
