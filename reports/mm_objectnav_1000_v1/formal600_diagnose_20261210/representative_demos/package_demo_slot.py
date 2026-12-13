#!/usr/bin/env python3
################################
# Package one representative demo slot from a finished run (no planner changes).
# Copies mp4 symlink, extracts 3–5 keyframes from demo/frame_*.png, writes note.md
################################
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


def _load_steps(run: Path) -> List[dict]:
    p = run / "steps.jsonl"
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def _pick_steps(steps: List[dict], success: bool) -> List[int]:
    if not steps:
        return [0]
    n = len(steps)
    picks = [0]
    first_search = next(
        (int(s["step"]) for s in steps if s.get("expl_result") in (1, 2, 3, 6)), None
    )
    if first_search is not None:
        picks.append(first_search)
    # mid
    picks.append(int(steps[n // 2]["step"]))
    # first blocked
    fb = next(
        (
            int(s["step"])
            for s in steps
            if (s.get("exec") or {}).get("blocked")
            or str((s.get("exec") or {}).get("actual_action") or "").endswith("BLOCKED")
        ),
        None,
    )
    if fb is not None:
        picks.append(fb)
    picks.append(int(steps[-1]["step"]))
    # unique preserve order
    out: List[int] = []
    for x in picks:
        if x not in out:
            out.append(x)
    return out[:5]


def package(
    slot: str,
    episode_id: str,
    run: Path,
    media_slot: Path,
    report_slot: Path,
    fix30_note: Optional[dict] = None,
) -> Dict[str, Any]:
    media_slot.mkdir(parents=True, exist_ok=True)
    report_slot.mkdir(parents=True, exist_ok=True)
    mp4 = run / "demo" / "apexnav_ranger_paper_demo.mp4"
    dst_mp4 = media_slot / "demo.mp4"
    if mp4.exists():
        if dst_mp4.exists() or dst_mp4.is_symlink():
            dst_mp4.unlink()
        dst_mp4.symlink_to(mp4)

    steps = _load_steps(run)
    summary = json.loads((run / "summary.json").read_text()) if (run / "summary.json").exists() else {}
    mm = summary.get("mm_eval") or {}
    success = bool(mm.get("mm_success"))
    key_steps = _pick_steps(steps, success)
    kf_dir = media_slot / "keyframes"
    kf_dir.mkdir(exist_ok=True)
    keyframes = []
    for st in key_steps:
        # demo compose frames are often denser than steps; prefer exact step index if present
        cand = [
            run / "demo" / f"frame_{st:04d}.png",
            run / "third" / f"frame_{st:04d}.png",
        ]
        src = next((c for c in cand if c.exists()), None)
        if src is None:
            # nearest existing demo frame
            demos = sorted((run / "demo").glob("frame_*.png"))
            if demos:
                src = demos[min(st, len(demos) - 1)]
        if src is None:
            continue
        dst = kf_dir / f"step_{st:04d}_{src.name}"
        shutil.copy2(src, dst)
        keyframes.append({"step": st, "path": str(dst)})

    # also copy stop evidence if any
    ev = run / "evidence"
    if ev.exists():
        ev_out = media_slot / "stop_evidence"
        ev_out.mkdir(exist_ok=True)
        for name in [
            "stop_compose.png",
            "stop_third.png",
            "stop_rgb_vis.png",
            "stop_map.png",
            "stop_gt_score.json",
        ]:
            p = ev / name
            if p.exists():
                shutil.copy2(p, ev_out / name)

    note = {
        "demo_slot": slot,
        "episode_id": episode_id,
        "run_dir": str(run),
        "video": str(dst_mp4) if dst_mp4.exists() else None,
        "termination": summary.get("termination"),
        "n_steps": summary.get("n_steps"),
        "mm_eval": {
            k: mm.get(k)
            for k in [
                "mm_success",
                "observation_success",
                "reason",
                "auto_stop",
                "obs_at_stop",
                "correct_confirmation",
            ]
        },
        "keyframes": keyframes,
        "fix30_compare": fix30_note,
        "rerun_diverged": None,
    }
    if fix30_note:
        old_mm = (fix30_note.get("fix30_row") or {}).get("new_mm")
        note["rerun_diverged"] = bool(old_mm) != bool(success) if old_mm is not None else None

    (media_slot / "package.json").write_text(json.dumps(note, indent=2) + "\n")
    (report_slot / "package.json").write_text(json.dumps(note, indent=2) + "\n")
    link = report_slot / "media"
    if link.exists() or link.is_symlink():
        link.unlink()
    link.symlink_to(media_slot)
    return note


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", required=True)
    ap.add_argument("--episode-id", required=True)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--media-root", type=Path, required=True)
    ap.add_argument("--report-root", type=Path, required=True)
    args = ap.parse_args()
    man = args.report_root / "demo_manifest.json"
    fix = None
    if man.exists():
        doc = json.loads(man.read_text())
        for d in doc.get("demos") or []:
            if d.get("demo_slot") == args.slot:
                fix = d
                break
    note = package(
        args.slot,
        args.episode_id,
        args.run,
        args.media_root / args.slot,
        args.report_root / args.slot,
        fix,
    )
    print(json.dumps(note, indent=2))


if __name__ == "__main__":
    main()
