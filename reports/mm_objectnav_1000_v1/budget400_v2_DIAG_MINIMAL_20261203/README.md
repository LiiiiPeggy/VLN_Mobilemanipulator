# budget400_v2 minimal diagnostic (2026-12-03)

Batch `mm_large600_budget400_v2_20261202_142956` STOPPED: **124/600**, MM-SR **3/124 = 2.42%**.

## Counts
- termination: {'planner_stop': 93, 'invalid_initial_penetration': 14, 'step_budget_exhausted': 4, 'target_confirmed_stop': 13}
- fail_bucket: {'unconfirmed_planner_stop': 78, 'target_not_found': 14, 'observed_but_no_stop': 15, 'budget_exhausted': 4, 'mm_success': 3, 'wrong_target_stop': 10}

## Hypotheses retained for fix
1. `yaw_required=True` on ordinary `goal_type=path` forced Hybrid terminal yaw → blocked median blew up.
2. Wrong-target STOP: online mask OK, GT 0 instances (see `evidence_bed_001/`).
3. Early `planner_stop` without confirm; 400-step budget rarely exhausted.

## Kept attachments
- `episode_summary.jsonl`, `blocked_samples.json`
- `evidence_bed_001/`, `evidence_chair_076/`, `evidence_success_chair_073/`, `evidence_penetration/`
- freeze/sha in `DIAGNOSTIC_REPORT.json`

Full OUT run trees for this batch are safe to delete after this archive.
