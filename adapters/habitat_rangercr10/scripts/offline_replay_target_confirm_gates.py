#!/usr/bin/env python3
"""Offline replay of confirm gates from steps.jsonl (no Habitat).

################################
Reconstructs TargetConfirmTracker decisions using logged
pred_observation_metrics + expl_result + n_detections. Synthetic masks match
visible_ratio / distance so geometry gates match online metrics.
################################
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.target_confirm import TargetConfirmTracker  # noqa: E402


def _synth_mask_depth(vis: float, dist_m: float, h: int = 480, w: int = 640, edge: bool = False):
    n = max(1, int(float(vis) * h * w))
    m = np.zeros((h, w), dtype=np.uint8)
    d = np.full((h, w), float(dist_m), dtype=np.float32)
    if edge:
        strip = max(1, n // h)
        m[:, :strip] = 1
        bbox = (0, 0, strip - 1, h - 1)
    else:
        side = max(1, int(n**0.5))
        x1, y1 = max(0, (w - side) // 2), max(0, (h - side) // 2)
        m[y1 : y1 + side, x1 : x1 + side] = 1
        bbox = (x1, y1, min(w - 1, x1 + side - 1), min(h - 1, y1 + side - 1))
    return m, d, bbox


def replay(steps_path: Path) -> dict:
    steps = [json.loads(l) for l in steps_path.read_text().splitlines() if l.strip()]
    tr = TargetConfirmTracker(window=3, need=2)
    events = []
    confirmed_step = None
    for s in steps:
        nd = int(s.get("n_detections") or 0)
        metrics = s.get("pred_observation_metrics")
        if nd <= 0 or not metrics:
            continue
        vis = float(metrics.get("visible_ratio") or 0.0)
        dist = float(metrics.get("median_distance_m") or 0.8)
        # Heuristic: historical wrong edge cases had vis < 0.05; treat as edge.
        edge = vis < 0.05
        m, d, bbox = _synth_mask_depth(vis, dist, edge=edge)
        # ################################
        # Prefer logged ObjectMap fields; else SEARCH→pending(None), explore→False.
        # ################################
        er = s.get("expl_result")
        if "objectmap_reliable" in s:
            om_rel = s.get("objectmap_reliable")
            # Hist binary publish used 0 for both "pending" and "none". Under SEARCH,
            # treat logged False as pending so offline matches three-way online flag.
            if om_rel is False and er in (1, 2, 3):
                om_rel = None
        else:
            om_rel = None if er in (1, 2, 3) else (False if er == 0 else None)
        cid = s.get("objectmap_cluster_id")
        fused = s.get("objectmap_fused_conf")
        om_xy = s.get("objectmap_world_xy")
        wc = [0.0, float(s["step"]) * 0.01, 0.4]
        if om_xy is not None and len(om_xy) >= 2:
            wc = [float(om_xy[0]), float(om_xy[1]), 0.4]
        out = tr.update(
            step=int(s["step"]),
            depth=d,
            masks=[m],
            label_list=[0],
            score_list=[0.7],
            observation_id=f"step_{s['step']}",
            expl_result=er,
            world_centroid=wc,
            bbox_xyxy=bbox,
            image_hw=(480, 640),
            detected_class="target",
            objectmap_reliable=om_rel,
            object_cluster_id=cid if cid is not None else (0 if om_rel is not False else None),
            fused_class_confidence=fused if fused is not None else (0.7 if om_rel else 0.2),
            object_world_xy=(
                [float(om_xy[0]), float(om_xy[1])]
                if om_xy is not None and len(om_xy) >= 2
                else ([wc[0], wc[1]] if om_rel is not False else None)
            ),
        )
        # ################################
        events.append(
            {
                "step": s["step"],
                "expl_result": s.get("expl_result"),
                "vis": vis,
                "hist_online_confirmed": s.get("online_target_confirmed"),
                "frame_ok": out.get("frame_ok"),
                "frame_reason": out.get("frame_reason"),
                "confirmed": out.get("confirmed"),
                "n_ok": out.get("n_ok_in_window"),
            }
        )
        if out.get("confirmed") and confirmed_step is None:
            confirmed_step = int(s["step"])
    return {
        "steps_path": str(steps_path),
        "n_detection_frames": len(events),
        "would_confirm": confirmed_step is not None,
        "confirm_step": confirmed_step,
        "events_tail": events[-12:],
        "final_snapshot": tr.snapshot(),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--neg", required=True, help="wrong_confirm steps.jsonl")
    ap.add_argument("--pos", required=True, help="success_ref steps.jsonl")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    neg = replay(Path(args.neg))
    pos = replay(Path(args.pos))
    ok = (not neg["would_confirm"]) and bool(pos["would_confirm"])
    report = {"negative": neg, "positive": pos, "acceptance": ok}
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)
    print(
        f"[summary] neg_confirm={neg['would_confirm']} pos_confirm={pos['would_confirm']} ok={ok}",
        file=sys.stderr,
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
