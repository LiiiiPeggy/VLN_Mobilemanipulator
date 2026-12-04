#!/usr/bin/env python3
# ################################
# VLN adapt: target confirm gates (ApexNav SEARCH + boundary + explore completeness)
# ################################
"""Unit tests — no Habitat/ROS."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.target_confirm import (  # noqa: E402
    EXPL_SEARCH_EXTREME,
    EXPL_SEARCH_SUSPICIOUS,
    TargetConfirmTracker,
    bbox_touches_image_boundary,
)


def _mask_blob(h, w, x1, y1, x2, y2):
    m = np.zeros((h, w), dtype=np.uint8)
    m[y1:y2, x1:x2] = 1
    return m


def _depth_const(h, w, z=0.55):
    return np.full((h, w), float(z), dtype=np.float32)


def test_fill086_cabinet_edge_no_confirm():
    """Replay wrong_confirm_chair_fill_086 pattern: explore + tiny edge mask."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    # Edge strip ~2.1% of frame (≈6465 px)
    # 6465 / (480*640) ≈ 0.021
    edge_w = max(1, int(0.021 * h * w / h))  # width of full-height strip
    # better: height strip on left
    n_pix = int(0.021 * h * w)
    strip_w = max(1, n_pix // h)
    m = _mask_blob(h, w, 0, 0, strip_w, h)
    d = _depth_const(h, w, 0.52)
    assert bbox_touches_image_boundary((0, 0, strip_w - 1, h - 1), (h, w))
    for step, oid in [(50, "step_50"), (52, "step_52")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.69],
            observation_id=oid,
            expl_result=0,  # EXPLORATION
            world_centroid=[8.2, -0.9, 0.5],
            bbox_xyxy=(0, 0, strip_w - 1, h - 1),
            image_hw=(h, w),
            detected_class="chair",
        )
        assert out["accepted"]
        assert out.get("frame_ok") is False
        assert out["confirmed"] is False
    assert tr.confirmed is False


def test_chair083_search_suspicious_confirms():
    """Large chair under SEARCH_SUSPICIOUS with ~12% mask → 2-of-3 confirm."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    # ~12.5% of frame
    side = int((0.125 * h * w) ** 0.5)
    m = _mask_blob(h, w, 200, 150, 200 + side, 150 + side)
    d = _depth_const(h, w, 0.78)
    outs = []
    for step, oid, wc in [
        (142, "step_142", [1.0, 2.0, 0.4]),
        (144, "step_144", [1.05, 2.02, 0.41]),
    ]:
        outs.append(
            tr.update(
                step=step,
                depth=d,
                masks=[m],
                label_list=[0],
                score_list=[0.8],
                observation_id=oid,
                expl_result=EXPL_SEARCH_SUSPICIOUS,
                world_centroid=wc,
                bbox_xyxy=(200, 150, 200 + side, 150 + side),
                image_hw=(h, w),
                detected_class="chair",
            )
        )
    assert outs[-1]["confirmed"] is True
    assert outs[-1]["diag"]["apexnav_search_ok"] is True


def test_explore_complete_observation_still_confirms():
    """Preserve explore-mode successes with large filled masks (chair_072-like)."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    side = int((0.35 * h * w) ** 0.5)
    m = _mask_blob(h, w, 100, 80, 100 + side, 80 + side)
    d = _depth_const(h, w, 0.7)
    for step, oid in [(10, "a"), (11, "b")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.85],
            observation_id=oid,
            expl_result=0,
            world_centroid=[0.0, 0.0, 0.5],
            image_hw=(h, w),
            detected_class="chair",
        )
    assert out["confirmed"] is True
    assert out["diag"]["apexnav_gate_reason"] == "explore_complete_observation"


def test_search_extreme_alone_incomplete_rejected():
    tr = TargetConfirmTracker(window=3, need=2)
    h, w = 480, 640
    n_pix = int(0.02 * h * w)
    strip_w = max(1, n_pix // h)
    m = _mask_blob(h, w, 0, 0, strip_w, h)
    d = _depth_const(h, w, 0.5)
    for step, oid in [(1, "s1"), (2, "s2")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.7],
            observation_id=oid,
            expl_result=EXPL_SEARCH_EXTREME,
            world_centroid=[1.0, 1.0, 0.4],
            bbox_xyxy=(0, 0, strip_w - 1, h - 1),
            image_hw=(h, w),
        )
        assert out["confirmed"] is False


def test_duplicate_observation_id_ignored():
    tr = TargetConfirmTracker(window=3, need=2)
    h, w = 120, 160
    m = _mask_blob(h, w, 20, 20, 100, 100)
    d = _depth_const(h, w, 0.6)
    a = tr.update(
        step=1,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.9],
        observation_id="same",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        world_centroid=[0, 0, 0],
        image_hw=(h, w),
    )
    b = tr.update(
        step=1,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.9],
        observation_id="same",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        world_centroid=[0, 0, 0],
        image_hw=(h, w),
    )
    assert a["accepted"] is True
    assert b["accepted"] is False
    assert b["reason"] == "duplicate_observation_id"


if __name__ == "__main__":
    test_fill086_cabinet_edge_no_confirm()
    test_chair083_search_suspicious_confirms()
    test_explore_complete_observation_still_confirms()
    test_search_extreme_alone_incomplete_rejected()
    test_duplicate_observation_id_ignored()
    print("ok")
