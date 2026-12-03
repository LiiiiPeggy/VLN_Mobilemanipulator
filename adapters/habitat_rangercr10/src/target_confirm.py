# ################################
# VLN adapt: online visual target confirmation (2-of-3 independent frames)
# ################################
"""Online STOP confirmation from predicted masks + depth.

Does NOT use Habitat semantic_id. Cross-frame association uses predicted
3D centroid (camera frame), category, and score.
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


class TargetConfirmTracker:
    def __init__(
        self,
        *,
        window: int = DEFAULT_WINDOW,
        need: int = DEFAULT_NEED,
        visible_ratio_min: float = DEFAULT_VISIBLE_RATIO_MIN,
        distance_max_m: float = DEFAULT_DISTANCE_MAX_M,
        assoc_dist_m: float = DEFAULT_ASSOC_DIST_M,
    ) -> None:
        self.window = int(window)
        self.need = int(need)
        self.visible_ratio_min = float(visible_ratio_min)
        self.distance_max_m = float(distance_max_m)
        self.assoc_dist_m = float(assoc_dist_m)
        self._hist: Deque[Dict[str, Any]] = deque(maxlen=self.window)
        self._last_centroid: Optional[np.ndarray] = None
        self.confirmed = False
        self.last_metrics: Optional[Dict[str, Any]] = None

    def reset(self) -> None:
        self._hist.clear()
        self._last_centroid = None
        self.confirmed = False
        self.last_metrics = None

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
        # Optical axis median as association key (scale-stable enough for 2/3).
        return np.array(
            [float(np.median(xs[valid])), float(np.median(ys[valid])), float(np.median(z[valid]))],
            dtype=np.float64,
        )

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
    ) -> Dict[str, Any]:
        """Ingest one independent observation. Same observation_id twice is ignored."""
        if observation_id is not None and self._hist:
            if self._hist[-1].get("observation_id") == observation_id:
                return {
                    "accepted": False,
                    "reason": "duplicate_observation_id",
                    "confirmed": self.confirmed,
                    "metrics": self.last_metrics,
                    "n_ok_in_window": sum(1 for h in self._hist if h.get("ok")),
                }

        mask, idx, score = best_primary_mask(list(masks), list(label_list), list(score_list))
        if mask is None:
            entry = {
                "step": step,
                "ok": False,
                "reason": "no_primary_detection",
                "observation_id": observation_id,
                "score": None,
                "centroid": None,
            }
            self._hist.append(entry)
            self.confirmed = False
            self.last_metrics = None
            return {
                "accepted": True,
                "reason": "no_primary_detection",
                "confirmed": False,
                "metrics": None,
                "n_ok_in_window": sum(1 for h in self._hist if h.get("ok")),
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

        assoc_ok = True
        if metrics.get("ok") and centroid is not None and self._last_centroid is not None:
            # Associate mainly on depth (optical Z) + pixel proximity.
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
        # VLN adapt: new instance → clear window so oks do not merge across targets.
        # ################################
        if metrics.get("ok") and centroid is not None and not assoc_ok:
            self._hist.clear()
            self._last_centroid = centroid
            assoc_ok = True

        ok = bool(metrics.get("ok")) and assoc_ok
        if ok and centroid is not None:
            self._last_centroid = centroid

        entry = {
            "step": step,
            "ok": ok,
            "reason": metrics.get("reason") if metrics.get("ok") else metrics.get("reason"),
            "assoc_ok": assoc_ok,
            "observation_id": observation_id,
            "score": score,
            "mask_index": idx,
            "centroid": centroid.tolist() if centroid is not None else None,
            "metrics": {
                "visible_ratio": metrics.get("visible_ratio"),
                "median_distance_m": metrics.get("median_distance_m"),
                "ok": metrics.get("ok"),
            },
        }
        self._hist.append(entry)
        n_ok = sum(1 for h in self._hist if h.get("ok"))
        # Need ≥need oks in window AND current frame ok.
        self.confirmed = bool(ok and n_ok >= self.need)
        return {
            "accepted": True,
            "reason": "updated",
            "confirmed": self.confirmed,
            "metrics": metrics,
            "n_ok_in_window": n_ok,
            "window": list(self._hist),
        }

    def snapshot(self) -> Dict[str, Any]:
        return {
            "confirmed": self.confirmed,
            "n_ok_in_window": sum(1 for h in self._hist if h.get("ok")),
            "window_len": len(self._hist),
            "last_metrics": self.last_metrics,
        }
