#!/usr/bin/env python3
# ################################
# VLN adapt: summarize MM-SR v1 from batch jsonl (no sr_proxy fallback)
# ################################
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from wilson_ci import wilson_ci

LARGE = {"chair", "bed", "sofa", "plant", "toilet", "tv_monitor"}
SMALL = {"cup", "bowl", "remote", "bottle"}


def _mean(xs: List[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def summarize(rows: List[dict]) -> Dict[str, Any]:
    by_cat: Dict[str, List[dict]] = defaultdict(list)
    for r in rows:
        cat = r.get("category") or "unknown"
        by_cat[str(cat)].append(r)

    def pack(subset: List[dict], name: str) -> Dict[str, Any]:
        n_plan = len(subset)
        scored = [r for r in subset if r.get("mm_success") is True or r.get("mm_success") is False]
        n_scored = len(scored)
        n_success = sum(1 for r in scored if r.get("mm_success") is True)
        n_null = sum(1 for r in subset if r.get("mm_success") is None)
        n_infra = sum(
            1
            for r in subset
            if r.get("fail_bucket") == "infrastructure_or_unscorable"
            or r.get("run_status") in ("missing_summary", "empty_run", "crash", "timeout")
        )
        sr = (n_success / n_scored) if n_scored else None
        sr_cons = n_success / n_plan if n_plan else None
        ci = wilson_ci(n_success, n_scored) if n_scored else None
        steps = [float(r["n_steps_observed"]) for r in scored if r.get("n_steps_observed") is not None]
        moved = [float(r["sum_moved_m"]) for r in scored if r.get("sum_moved_m") is not None]
        elapsed = [float(r["elapsed_sec"]) for r in scored if r.get("elapsed_sec") is not None]
        obs = sum(1 for r in scored if r.get("observation_success") is True)
        stops = [r for r in scored if r.get("termination") in ("target_confirmed_stop", "planner_stop")]
        corr = [
            r
            for r in stops
            if r.get("correct_confirmation") is True
            or (isinstance(r.get("mm_eval"), dict) and r["mm_eval"].get("correct_confirmation") is True)
        ]
        fail_counts: Dict[str, int] = defaultdict(int)
        for r in scored:
            if r.get("mm_success") is True:
                continue
            fail_counts[str(r.get("fail_bucket") or "other_fail")] += 1
        return {
            "name": name,
            "n_planned": n_plan,
            "n_scored": n_scored,
            "n_success": n_success,
            "n_null_unscorable": n_null,
            "n_infra": n_infra,
            "coverage": n_scored / n_plan if n_plan else 0.0,
            "mm_sr_scored": sr,
            "mm_sr_conservative_over_planned": sr_cons,
            "wilson95": ci,
            "observation_success_rate": (obs / n_scored) if n_scored else None,
            "correct_confirmation_rate": (len(corr) / len(stops)) if stops else None,
            "n_task_complete_stops": len(stops),
            "mean_steps": _mean(steps),
            "mean_path_m": _mean(moved),
            "mean_elapsed_sec": _mean(elapsed),
            "fail_buckets": dict(fail_counts),
        }

    categories = {c: pack(rs, c) for c, rs in sorted(by_cat.items())}
    large_rows = [r for r in rows if (r.get("category") in LARGE) or r.get("task_group") == "large"]
    small_rows = [r for r in rows if (r.get("category") in SMALL) or r.get("task_group") == "small"]
    return {
        "metric_version": "mm_v1",
        "n_rows": len(rows),
        "overall": pack(rows, "overall"),
        "large": pack(large_rows, "large"),
        "small": pack(small_rows, "small"),
        "categories": categories,
        "note": "mm_success from summary.metric_version=mm_v1 only; sr_proxy not used",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("jsonl", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    rows = []
    for line in args.jsonl.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    doc = summarize(rows)
    text = json.dumps(doc, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
