# ################################
# VLN adapt: unit tests for MM observation metrics + confirm + evaluator
# ################################
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.camera_model import pinhole_from_hfov  # noqa: E402
from src.mm_evaluator import evaluate_episode_mm, score_frame_gt  # noqa: E402
from src.observation_metrics import observation_metrics  # noqa: E402
from src.target_confirm import TargetConfirmTracker  # noqa: E402


def _synthetic_depth(h=48, w=64, z=0.8):
    return np.full((h, w), float(z), dtype=np.float32)


def _blob_mask(h=48, w=64, cy=24, cx=32, r=8):
    yy, xx = np.mgrid[0:h, 0:w]
    return ((yy - cy) ** 2 + (xx - cx) ** 2) <= r * r


class TestObservationMetrics(unittest.TestCase):
    def test_ok_near_target(self):
        mask = _blob_mask()
        depth = _synthetic_depth(z=0.7)
        K = pinhole_from_hfov(64, 48, 79.0)
        m = observation_metrics(mask, depth, K)
        self.assertTrue(m["visible_ok"])
        self.assertTrue(m["distance_ok"])
        self.assertTrue(m["ok"])
        self.assertLessEqual(m["median_distance_m"], 1.0)

    def test_distance_too_far(self):
        mask = _blob_mask()
        depth = _synthetic_depth(z=2.5)
        m = observation_metrics(mask, depth, pinhole_from_hfov(64, 48, 79.0))
        self.assertTrue(m["visible_ok"])
        self.assertFalse(m["distance_ok"])
        self.assertFalse(m["ok"])

    def test_visible_ratio_too_small(self):
        mask = np.zeros((480, 640), dtype=bool)
        mask[10, 10] = True  # 1 px << 0.1%
        depth = np.full((480, 640), 0.5, dtype=np.float32)
        m = observation_metrics(mask, depth, pinhole_from_hfov(640, 480, 79.0))
        self.assertFalse(m["visible_ok"])
        self.assertFalse(m["ok"])

    def test_invalid_depth(self):
        mask = _blob_mask()
        depth = np.full((48, 64), np.nan, dtype=np.float32)
        m = observation_metrics(mask, depth, pinhole_from_hfov(64, 48, 79.0))
        self.assertFalse(m["depth_valid_ok"])
        self.assertFalse(m["ok"])

    def test_no_viewpoints_needed(self):
        # Scoring works with only mask+depth (small-object case).
        mask = _blob_mask()
        depth = _synthetic_depth(z=0.6)
        m = observation_metrics(mask, depth)
        self.assertIn("median_distance_m", m)


class TestConfirmAndEval(unittest.TestCase):
    def test_two_of_three_confirm(self):
        tr = TargetConfirmTracker(window=3, need=2)
        mask = _blob_mask()
        depth = _synthetic_depth(z=0.6)
        for step in range(3):
            out = tr.update(
                step=step,
                depth=depth,
                masks=[mask],
                label_list=[0],
                score_list=[0.9],
                observation_id=f"obs_{step}",
            )
        self.assertTrue(out["confirmed"])

    def test_duplicate_observation_ignored(self):
        tr = TargetConfirmTracker(window=3, need=2)
        mask = _blob_mask()
        depth = _synthetic_depth(z=0.6)
        tr.update(
            step=0,
            depth=depth,
            masks=[mask],
            label_list=[0],
            score_list=[0.9],
            observation_id="same",
        )
        out = tr.update(
            step=1,
            depth=depth,
            masks=[mask],
            label_list=[0],
            score_list=[0.9],
            observation_id="same",
        )
        self.assertFalse(out["accepted"])
        self.assertEqual(out["reason"], "duplicate_observation_id")

    def test_wrong_label_not_primary(self):
        tr = TargetConfirmTracker(window=3, need=2)
        mask = _blob_mask()
        depth = _synthetic_depth(z=0.6)
        out = tr.update(
            step=0,
            depth=depth,
            masks=[mask],
            label_list=[1],  # aux only
            score_list=[0.99],
            observation_id="a",
        )
        self.assertFalse(out["confirmed"])
        self.assertEqual(out["reason"], "no_primary_detection")

    def test_instances_not_spliced(self):
        # Instance A visible-only far; instance B close but tiny — neither alone ok
        # when scored separately; splicing would wrongly pass.
        h, w = 100, 100
        sem = np.zeros((h, w), dtype=np.int32)
        sem[40:60, 40:60] = 7  # large far blob
        depth = np.full((h, w), 3.0, dtype=np.float32)
        far = score_frame_gt(sem, depth, [7])
        self.assertFalse(far["observation_ok"])

        sem2 = np.zeros((h, w), dtype=np.int32)
        sem2[10, 10] = 8  # 1px close
        depth2 = np.full((h, w), 0.4, dtype=np.float32)
        near_tiny = score_frame_gt(sem2, depth2, [8])
        self.assertFalse(near_tiny["observation_ok"])

        # Same frame two instances: only one that is both visible+near counts
        sem3 = np.zeros((h, w), dtype=np.int32)
        sem3[40:60, 40:60] = 7
        sem3[10, 10] = 8
        depth3 = np.full((h, w), 3.0, dtype=np.float32)
        depth3[10, 10] = 0.4
        both = score_frame_gt(sem3, depth3, [7, 8])
        # neither instance ok alone → observation_ok false (no splicing)
        self.assertFalse(both["observation_ok"])

    def test_mm_success_requires_stop_and_gt(self):
        stop_gt = {"observation_ok": True}
        ok = evaluate_episode_mm(
            termination="target_confirmed_stop",
            online_confirmed=True,
            stop_safe=True,
            stop_frame_gt=stop_gt,
            any_frame_observation_ok=True,
        )
        self.assertTrue(ok["mm_success"])

        no_stop = evaluate_episode_mm(
            termination="step_budget_exhausted",
            online_confirmed=False,
            stop_safe=True,
            stop_frame_gt=None,
            any_frame_observation_ok=True,
        )
        self.assertFalse(no_stop["mm_success"])
        self.assertEqual(no_stop["reason"], "observed_but_no_confirmed_stop")

        wrong = evaluate_episode_mm(
            termination="target_confirmed_stop",
            online_confirmed=True,
            stop_safe=True,
            stop_frame_gt={"observation_ok": False},
            any_frame_observation_ok=False,
        )
        self.assertFalse(wrong["mm_success"])
        self.assertEqual(wrong["correct_confirmation"], False)

        # ################################
        # VLN adapt: illegal spawn must not score as target_not_found.
        # ################################
        from src.mm_evaluator import fail_bucket_mm

        pen = evaluate_episode_mm(
            termination="invalid_initial_penetration",
            online_confirmed=False,
            stop_safe=True,
            stop_frame_gt=None,
            any_frame_observation_ok=False,
        )
        self.assertIsNone(pen["mm_success"])
        self.assertEqual(pen["reason"], "illegal_spawn_penetration")
        self.assertEqual(
            fail_bucket_mm(pen, "invalid_initial_penetration"),
            "illegal_spawn_penetration",
        )
        # ################################


if __name__ == "__main__":
    unittest.main()
