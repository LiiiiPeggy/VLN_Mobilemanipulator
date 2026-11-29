# ################################
# VLN adapt: shared observation geometry for online STOP + offline MM-SR
# ################################
"""Visible-ratio and median surface distance from mask + depth.

Online STOP uses predicted masks; offline MM-SR uses Habitat semantic GT masks.
Both call observation_metrics() — only the mask source differs.

Depth convention (verified against pointcloud_dynamic / map_ros):
  Habitat ee_depth is optical-axis Z in meters (float). Invalid → NaN.
  Points: X=(u-cx)*Z/fx, Y=(v-cy)*Z/fy, d=sqrt(X^2+Y^2+Z^2).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Tuple

import numpy as np

from .camera_model import pinhole_from_hfov

METRIC_VERSION = "mm_v1"
DEFAULT_VISIBLE_RATIO_MIN = 0.001  # 0.1%
DEFAULT_DISTANCE_MAX_M = 1.0
DEFAULT_MIN_VALID_DEPTH_PX = 16
DEFAULT_MIN_DEPTH_COVER = 0.50  # valid depth / mask pixels
DEFAULT_DEPTH_MIN_M = 1e-4
DEFAULT_DEPTH_MAX_M = 5.0
DEFAULT_HFOV_DEG = 79.0


def _as_hw_mask(mask: np.ndarray) -> np.ndarray:
    m = np.asarray(mask)
    if m.ndim == 3:
        m = m[..., 0]
    return m.astype(bool)


def _as_hw_depth_m(depth: np.ndarray) -> np.ndarray:
    d = np.asarray(depth, dtype=np.float32)
    if d.ndim == 3:
        d = d[..., 0]
    # uint16 mm (rare export path) → meters
    if d.size and np.issubdtype(np.asarray(depth).dtype, np.integer):
        d = d.astype(np.float32) / 1000.0
    else:
        finite = d[np.isfinite(d)]
        if finite.size and float(np.max(finite)) > 20.0:
            d = d.astype(np.float32) / 1000.0
    return d.astype(np.float32)


def observation_metrics(
    mask: np.ndarray,
    depth: np.ndarray,
    intrinsics: Optional[Mapping[str, float]] = None,
    *,
    hfov_deg: float = DEFAULT_HFOV_DEG,
    depth_min_m: float = DEFAULT_DEPTH_MIN_M,
    depth_max_m: float = DEFAULT_DEPTH_MAX_M,
    min_valid_depth_px: int = DEFAULT_MIN_VALID_DEPTH_PX,
    min_depth_cover: float = DEFAULT_MIN_DEPTH_COVER,
    visible_ratio_min: float = DEFAULT_VISIBLE_RATIO_MIN,
    distance_max_m: float = DEFAULT_DISTANCE_MAX_M,
) -> Dict[str, Any]:
    """Compute visible_ratio and median Euclidean camera→surface distance.

    Returns dict with keys used by STOP and MM-SR; never raises on empty input.
    """
    m = _as_hw_mask(mask)
    d = _as_hw_depth_m(depth)
    if m.shape != d.shape:
        return {
            "metric_version": METRIC_VERSION,
            "ok": False,
            "reason": "mask_depth_shape_mismatch",
            "visible_ratio": 0.0,
            "visible_ok": False,
            "median_distance_m": None,
            "distance_ok": False,
            "n_mask_px": 0,
            "n_valid_depth_px": 0,
            "depth_cover": 0.0,
            "depth_valid_ok": False,
        }

    n_pix = int(m.size)
    n_mask = int(m.sum())
    visible_ratio = float(n_mask) / float(n_pix) if n_pix > 0 else 0.0
    visible_ok = bool(visible_ratio >= float(visible_ratio_min))

    if n_mask == 0:
        return {
            "metric_version": METRIC_VERSION,
            "ok": False,
            "reason": "empty_mask",
            "visible_ratio": visible_ratio,
            "visible_ok": False,
            "median_distance_m": None,
            "distance_ok": False,
            "n_mask_px": 0,
            "n_valid_depth_px": 0,
            "depth_cover": 0.0,
            "depth_valid_ok": False,
        }

    h, w = d.shape
    if intrinsics is None:
        K = pinhole_from_hfov(w, h, float(hfov_deg))
    else:
        K = dict(intrinsics)
    fx = float(K["fx"])
    fy = float(K.get("fy", K["fx"]))
    cx = float(K["cx"])
    cy = float(K["cy"])

    ys, xs = np.where(m)
    z = d[ys, xs]
    valid = np.isfinite(z) & (z > float(depth_min_m)) & (z <= float(depth_max_m))
    n_valid = int(valid.sum())
    depth_cover = float(n_valid) / float(n_mask) if n_mask > 0 else 0.0
    depth_valid_ok = bool(
        n_valid >= int(min_valid_depth_px) and depth_cover >= float(min_depth_cover)
    )

    median_d: Optional[float] = None
    distance_ok = False
    reason = "ok"
    if not depth_valid_ok:
        reason = "insufficient_valid_depth"
    else:
        zv = z[valid].astype(np.float64)
        xv = (xs[valid].astype(np.float64) - cx) * zv / fx
        yv = (ys[valid].astype(np.float64) - cy) * zv / fy
        dist = np.sqrt(xv * xv + yv * yv + zv * zv)
        median_d = float(np.median(dist))
        distance_ok = bool(median_d <= float(distance_max_m))
        if not distance_ok:
            reason = "distance_above_threshold"
        elif not visible_ok:
            reason = "visible_ratio_below_threshold"

    ok = bool(visible_ok and distance_ok and depth_valid_ok)
    if ok:
        reason = "ok"
    elif visible_ok and distance_ok and not depth_valid_ok:
        reason = "insufficient_valid_depth"
    elif not visible_ok and n_mask > 0:
        reason = "visible_ratio_below_threshold"

    return {
        "metric_version": METRIC_VERSION,
        "ok": ok,
        "reason": reason,
        "visible_ratio": visible_ratio,
        "visible_ok": visible_ok,
        "median_distance_m": median_d,
        "distance_ok": distance_ok,
        "n_mask_px": n_mask,
        "n_valid_depth_px": n_valid,
        "depth_cover": depth_cover,
        "depth_valid_ok": depth_valid_ok,
        "visible_ratio_min": float(visible_ratio_min),
        "distance_max_m": float(distance_max_m),
    }


def best_primary_mask(
    masks: list,
    label_list: list,
    score_list: list,
    *,
    primary_label: int = 0,
) -> Tuple[Optional[np.ndarray], Optional[int], Optional[float]]:
    """Pick highest-score mask among primary-target labels (default label==0)."""
    best_i = None
    best_s = -1.0
    for i, (lab, sc) in enumerate(zip(label_list, score_list)):
        if int(lab) != int(primary_label):
            continue
        s = float(sc)
        if s > best_s:
            best_s = s
            best_i = i
    if best_i is None or best_i >= len(masks):
        return None, None, None
    return masks[best_i], int(best_i), float(best_s)
