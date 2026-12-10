#!/usr/bin/env python3
# ################################
# VLN adapt: target confirm gates (ObjectMap reliable + assoc + dedupe)
# ################################
"""Unit tests — no Habitat/ROS."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.target_confirm import (  # noqa: E402
    EXPL_SEARCH_BEST,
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


def test_fill086_cabinet_edge_no_confirm_without_objectmap():
    """Explore + tiny edge mask + ObjectMap not reliable → no STOP."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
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
            objectmap_reliable=False,
            object_cluster_id=None,
            fused_class_confidence=0.2,
        )
        assert out["accepted"]
        assert out.get("frame_ok") is False
        assert out["confirmed"] is False
        assert out["frame_reason"] == "objectmap_not_reliable"
    assert tr.confirmed is False


def test_fill086_objectmap_reliable_but_far_cluster_rejected():
    """ObjectMap reliable cabinet far from edge detection XY → no STOP."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    n_pix = int(0.021 * h * w)
    strip_w = max(1, n_pix // h)
    m = _mask_blob(h, w, 0, 0, strip_w, h)
    d = _depth_const(h, w, 0.52)
    for step, oid in [(50, "a"), (52, "b")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.69],
            observation_id=oid,
            expl_result=1,
            world_centroid=[8.2, -0.9, 0.5],
            image_hw=(h, w),
            objectmap_reliable=True,
            object_cluster_id=0,
            fused_class_confidence=0.77,
            object_world_xy=[0.0, 0.0],  # far from detection
        )
        assert out["confirmed"] is False
        assert out["frame_reason"] == "detection_far_from_objectmap_cluster"


def test_chair083_objectmap_reliable_confirms():
    """Large chair + ObjectMap reliable + matched XY → 2-of-3 confirm."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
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
                objectmap_reliable=True,
                object_cluster_id=3,
                fused_class_confidence=0.72,
                object_world_xy=[1.02, 2.01],
            )
        )
    assert outs[-1]["confirmed"] is True
    assert outs[-1]["diag"]["reliable_target"] is True
    assert outs[-1]["diag"]["object_cluster_id"] == 3


def test_search_fallback_when_objectmap_pending():
    """Pending ObjectMap (None) + SEARCH_BEST allows confirm."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    side = int((0.12 * h * w) ** 0.5)
    m = _mask_blob(h, w, 180, 140, 180 + side, 140 + side)
    d = _depth_const(h, w, 0.7)
    for step, oid in [(10, "a"), (11, "b")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.85],
            observation_id=oid,
            expl_result=EXPL_SEARCH_BEST,
            world_centroid=[0.0, 0.0, 0.5],
            image_hw=(h, w),
            objectmap_reliable=None,  # pending / topic not ready
        )
    assert out["confirmed"] is True
    assert out["diag"]["apexnav_gate_reason"] == "apexnav_reliable_search_fallback"


def test_search_suspicious_pending_rejected():
    """SUSPICIOUS + pending must NOT bypass ObjectMap for EE STOP."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    side = int((0.12 * h * w) ** 0.5)
    m = _mask_blob(h, w, 180, 140, 180 + side, 140 + side)
    d = _depth_const(h, w, 0.7)
    for step, oid in [(10, "a"), (11, "b")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.85],
            observation_id=oid,
            expl_result=EXPL_SEARCH_SUSPICIOUS,
            world_centroid=[0.0, 0.0, 0.5],
            image_hw=(h, w),
            objectmap_reliable=None,
        )
    assert out["confirmed"] is False
    assert out["frame_reason"] == "no_objectmap_reliable_or_search"


def test_explicit_unreliable_not_bypassed_by_search():
    """SEARCH must not bypass explicit ObjectMap reliable=False."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2)
    side = int((0.24 * h * w) ** 0.5)
    m = _mask_blob(h, w, 160, 120, 160 + side, 120 + side)
    d = _depth_const(h, w, 0.59)
    for step, oid in [(72, "s72"), (78, "s78")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.8],
            observation_id=oid,
            expl_result=EXPL_SEARCH_SUSPICIOUS,
            world_centroid=[1.0, 2.0, 0.4],
            image_hw=(h, w),
            objectmap_reliable=False,
            fused_class_confidence=0.35,
            object_cluster_id=2,
            object_world_xy=[1.05, 2.02],
        )
    assert out["confirmed"] is False
    assert out["frame_reason"] == "objectmap_not_reliable"


def test_search_extreme_alone_rejected():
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
            objectmap_reliable=None,
        )
        assert out["confirmed"] is False


def test_empty_detection_enters_window_as_negative():
    """After grace exhausted, no-target frames count as negatives in 2-of-3."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2, empty_grace_after_ok=0)
    side = int((0.2 * h * w) ** 0.5)
    m = _mask_blob(h, w, 160, 120, 160 + side, 120 + side)
    d = _depth_const(h, w, 0.7)
    empty = np.zeros((h, w), dtype=np.uint8)
    tr.update(
        step=1,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.8],
        observation_id="d1",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        world_centroid=[1.0, 2.0, 0.4],
        image_hw=(h, w),
        objectmap_reliable=True,
        object_cluster_id=1,
        object_world_xy=[1.0, 2.0],
    )
    for i in range(3):
        tr.update(
            step=2 + i,
            depth=d,
            masks=[empty],
            label_list=[],
            score_list=[],
            observation_id=f"e{i}",
            expl_result=EXPL_SEARCH_SUSPICIOUS,
            image_hw=(h, w),
            objectmap_reliable=True,
        )
    assert sum(1 for h in tr._hist if h.get("ok")) == 0
    for step, oid in [(10, "d2"), (11, "d3")]:
        out = tr.update(
            step=step,
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.8],
            observation_id=oid,
            expl_result=EXPL_SEARCH_SUSPICIOUS,
            world_centroid=[1.02, 2.01, 0.4],
            image_hw=(h, w),
            objectmap_reliable=True,
            object_cluster_id=1,
            object_world_xy=[1.0, 2.0],
        )
    assert out["confirmed"] is True


def test_empty_grace_keeps_ok_for_second_look():
    """Short empty grace after ok preserves n_ok until second near LOOK."""
    h, w = 480, 640
    tr = TargetConfirmTracker(window=3, need=2, empty_grace_after_ok=2)
    side = int((0.2 * h * w) ** 0.5)
    m = _mask_blob(h, w, 160, 120, 160 + side, 120 + side)
    d = _depth_const(h, w, 0.7)
    empty = np.zeros((h, w), dtype=np.uint8)
    tr.update(
        step=86,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.8],
        observation_id="ok1",
        expl_result=EXPL_SEARCH_BEST,
        world_centroid=[1.0, 2.0, 0.4],
        image_hw=(h, w),
        objectmap_reliable=None,
        object_cluster_id=1,
        object_world_xy=[1.0, 2.0],
    )
    for i, oid in enumerate(["e0", "e1"]):
        out = tr.update(
            step=87 + i,
            depth=d,
            masks=[empty],
            label_list=[],
            score_list=[],
            observation_id=oid,
            expl_result=EXPL_SEARCH_BEST,
            image_hw=(h, w),
            objectmap_reliable=None,
        )
        assert out["reason"] == "no_primary_detection_grace"
        assert out["n_ok_in_window"] == 1
    out = tr.update(
        step=92,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.8],
        observation_id="ok2",
        expl_result=EXPL_SEARCH_BEST,
        world_centroid=[1.02, 2.01, 0.4],
        image_hw=(h, w),
        objectmap_reliable=None,
        object_cluster_id=1,
        object_world_xy=[1.0, 2.0],
    )
    assert out["confirmed"] is True


def test_stale_ok_not_indefinitely_retained():
    h, w = 120, 160
    tr = TargetConfirmTracker(window=3, need=2, confirm_max_step_gap=5)
    m = _mask_blob(h, w, 20, 20, 100, 100)
    d = _depth_const(h, w, 0.6)
    tr.update(
        step=1,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.9],
        observation_id="old",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        world_centroid=[0, 0, 0],
        image_hw=(h, w),
        objectmap_reliable=True,
        object_cluster_id=1,
        object_world_xy=[0.0, 0.0],
    )
    out = tr.update(
        step=20,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.9],
        observation_id="new",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        world_centroid=[0, 0, 0],
        image_hw=(h, w),
        objectmap_reliable=True,
        object_cluster_id=1,
        object_world_xy=[0.0, 0.0],
    )
    assert out["confirmed"] is False
    assert out["n_ok_in_window"] == 1


def test_perception_invalid_skips_window():
    h, w = 120, 160
    tr = TargetConfirmTracker(window=3, need=2)
    m = _mask_blob(h, w, 20, 20, 100, 100)
    d = _depth_const(h, w, 0.6)
    tr.update(
        step=1,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.9],
        observation_id="a",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        world_centroid=[0, 0, 0],
        image_hw=(h, w),
        objectmap_reliable=True,
        object_cluster_id=1,
        object_world_xy=[0.0, 0.0],
    )
    bad = tr.update(
        step=2,
        depth=d,
        masks=[m],
        label_list=[0],
        score_list=[0.9],
        observation_id="bad",
        expl_result=EXPL_SEARCH_SUSPICIOUS,
        image_hw=(h, w),
        objectmap_reliable=True,
        perception_ok=False,
    )
    assert bad["accepted"] is False
    assert bad["reason"] == "perception_invalid"
    assert len(tr._hist) == 1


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
        objectmap_reliable=True,
        object_cluster_id=1,
        object_world_xy=[0.0, 0.0],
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
        objectmap_reliable=True,
        object_cluster_id=1,
        object_world_xy=[0.0, 0.0],
    )
    assert a["accepted"] is True
    assert b["accepted"] is False
    assert b["reason"] == "duplicate_observation_id"


if __name__ == "__main__":
    test_fill086_cabinet_edge_no_confirm_without_objectmap()
    test_fill086_objectmap_reliable_but_far_cluster_rejected()
    test_chair083_objectmap_reliable_confirms()
    test_search_fallback_when_objectmap_pending()
    test_search_suspicious_pending_rejected()
    test_explicit_unreliable_not_bypassed_by_search()
    test_empty_detection_enters_window_as_negative()
    test_empty_grace_keeps_ok_for_second_look()
    test_stale_ok_not_indefinitely_retained()
    test_perception_invalid_skips_window()
    test_search_extreme_alone_rejected()
    test_duplicate_observation_id_ignored()
    print("ok")
