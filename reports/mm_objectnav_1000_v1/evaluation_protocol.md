# MM ObjectNav 1000-v1 Evaluation Protocol

**metric_version**: `mm_v1`  
**Suite**: `mm_objectnav_1000_v1`  
**Git baseline (implementation start)**: `317054684842540ddb26b5f2a6670317a0a45e60`

## Formal config source

`adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env`

- ApexNav + REVERSE_PLANNING_MODE=C + INFLATION_PROFILE=inf020_soft030
- EXEC=`ppo_chassis`, LOOK=`ppo_ee_rpy`, raise z040, scale 0.7
- MAX_STEPS=500, MAX_EXPLORE_ACTIONS=474 (26 init lookaround)
- Visual-confirm STOP ON; camera_forward_offset_m=0.65
- SAVE_DEMO_FRAMES=0 for formal batch

## Success (MM-SR)

Autonomous `target_confirmed_stop` (or planner STOP with online confirm latch) **AND** GT observation at stop (visible_ratio≥0.1% **and** median surface distance≤1.0 m for the **same** instance) **AND** safe stop.

- Online STOP uses predicted YOLO/DINO+SAM masks + depth only.
- Offline MM-SR uses Habitat `ee_semantic` + depth (eval-only).
- Official VIEW_POINTS / Habitat SR / SPL: **N/A** for this suite (archive only).
- `sr_proxy` must not be used for formal aggregation.

## Task list

- List: `adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1.json`
- GT map: `.../mm_objectnav_1000_v1_gt.json`
- Digests: `.../mm_objectnav_1000_v1.sha256.json`
- Large 600: HM3D ObjectNav-v2 val (6×100 episodes; unique starts).
- Small 400: HM3D semantic cup/bowl/remote/bottle (multi-start when unique instances <100).
  - Disclose: cup≈18 / remote≈15 unique instances on val → correlated multi-start samples.

## Entries

- Single: `run_apexnav_real_episode.sh` after `source run_mm_formal_defaults.env`
- Batch: `evaluation/scripts/run_mm_objectnav_batch.sh`
- Ingest: `ingest_episode_run.py` → `mm_success` / `metric_version`
- Summarize: `summarize_mm_metrics.py`

## Explicitly out of scope

Parameter sweeps, PPO retrain, NBV, DWA, Oracle MM-SR, new VIEW_POINTS, 7fps demos, recording all 1000 videos.
