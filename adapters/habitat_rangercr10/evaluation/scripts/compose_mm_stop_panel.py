#!/usr/bin/env python3
# ################################
# VLN adapt: compose STOP evidence panel for MM-SR review (no pose re-aim)
# ################################
"""Build a 2x2 panel from frozen STOP artifacts under run_dir/evidence/.

Inputs (must already exist from the true STOP step):
  evidence/stop_rgb.png
  evidence/stop_rgb_vis.png
  evidence/stop_third.png (optional)
  maps/ or demo frame for traj (optional)
  summary.json / evidence/stop_meta.json / stop_gt_score.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _load(p: Path, size=None):
    if not p.is_file():
        img = Image.new("RGB", size or (640, 480), (32, 32, 32))
        return img
    im = Image.open(p).convert("RGB")
    if size:
        im = im.resize(size, Image.BILINEAR)
    return im


def _font(size=18):
    try:
        return ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size
        )
    except Exception:
        return ImageFont.load_default()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run_dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    run = args.run_dir
    ev = run / "evidence"
    summary = {}
    if (run / "summary.json").is_file():
        summary = json.loads((run / "summary.json").read_text())
    meta = {}
    if (ev / "stop_meta.json").is_file():
        meta = json.loads((ev / "stop_meta.json").read_text())
    gt = {}
    if (ev / "stop_gt_score.json").is_file():
        gt_doc = json.loads((ev / "stop_gt_score.json").read_text())
        gt = gt_doc.get("score") or gt_doc

    pred = meta.get("pred_metrics") or summary.get("pred_observation_metrics_final") or {}
    mm = summary.get("mm_eval") or {}

    tile = (640, 480)
    rgb = _load(ev / "stop_rgb.png", tile)
    vis = _load(ev / "stop_rgb_vis.png", tile)
    third = _load(ev / "stop_third.png", tile)
    # map: prefer evidence/stop_compose crop or maps/last
    map_p = ev / "stop_compose.png"
    if not map_p.is_file():
        cands = sorted((run / "maps").glob("*.png")) if (run / "maps").is_dir() else []
        map_p = cands[-1] if cands else Path("/dev/null")
    traj = _load(map_p, tile)

    canvas = Image.new("RGB", (tile[0] * 2, tile[1] * 2 + 110), (16, 16, 16))
    canvas.paste(rgb, (0, 0))
    canvas.paste(vis, (tile[0], 0))
    canvas.paste(third, (0, tile[1]))
    canvas.paste(traj, (tile[0], tile[1]))
    draw = ImageDraw.Draw(canvas)
    font = _font(16)
    lines = [
        f"id={summary.get('run_id') or run.name}  cat={summary.get('object_category') or ''}  "
        f"term={summary.get('termination') or meta.get('termination')}",
        f"mm_success={mm.get('mm_success')}  steps={summary.get('n_steps')}  "
        f"online_confirmed={summary.get('online_target_confirmed')}",
        f"pred_vis={pred.get('visible_ratio')}  pred_dist_m={pred.get('median_distance_m')}  "
        f"gt_vis={gt.get('visible_ratio')}  gt_dist_m={gt.get('median_distance_m')}",
        f"det_conf(best) see stop_rgb_vis; reason={mm.get('reason')}",
    ]
    y = tile[1] * 2 + 8
    for ln in lines:
        draw.text((12, y), ln, fill=(240, 240, 240), font=font)
        y += 24
    # labels on tiles
    for text, xy in (
        ("EE RGB (raw)", (8, 8)),
        ("EE + det/mask", (tile[0] + 8, 8)),
        ("third-person", (8, tile[1] + 8)),
        ("map / traj", (tile[0] + 8, tile[1] + 8)),
    ):
        draw.rectangle([xy[0] - 4, xy[1] - 2, xy[0] + 140, xy[1] + 18], fill=(0, 0, 0))
        draw.text(xy, text, fill=(255, 220, 80), font=font)

    out = args.out or (ev / "stop_panel.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    # also keep raw rgb copy next to panel
    raw_out = out.with_name(out.stem + "_raw_rgb.png")
    if (ev / "stop_rgb.png").is_file():
        Image.open(ev / "stop_rgb.png").convert("RGB").save(raw_out)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
