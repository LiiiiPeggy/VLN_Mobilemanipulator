# PAUSE — mm_large600_20261129_221053 systemic spawn failure

## Decision

**Paused** after early-episode evidence that ObjectNav-v2 starts are systematically illegal for RangerBox-CR10 (0.7×) and produce **zero chassis motion**.

Continuing the remaining ~598 episodes would burn GPU/time without valid MM ObjectNav measurements.

## Evidence

| Episode | spawn_status | sum_moved_m / truncated | notes |
|---------|--------------|-------------------------|-------|
| `large_chair_000` | `invalid_initial_penetration` | 0 / 0 of 105 | all exec blocked; `planner_action_timeout`; malloc abort rc134 |
| `large_chair_001` | `initial_penetration=true` (in-progress) | 0 truncated in first 42 steps | every step `blocked=True`, `moved_m=0` |

Config itself is healthy on both runs:
- `max_steps=500`, `max_explore_actions=474`
- `inf020_soft030`, `REVERSE_PLANNING_MODE=C`, `vis_confirm=true`, `cam_off=0.65`
- `SAVE_DEMO_FRAMES=0` (demo/third file count 0 on ep0)
- `metric_version=mm_v1`, `mm_eval` written (`no_confirmed_stop` when no STOP)

## Root cause (working)

Large600 list reused HM3D ObjectNav-v2 **agent** starts without Ranger+CR10 clearance filtering. Scaled footprint + arm init penetrate mesh → executor never commits motion.

This is a **task construction** defect for the large suite, not an online STOP/MM-SR logic bug. **Do not “fix” by relaxing contact tolerances.**

## What was NOT changed

Shared navigation code / `exploration_node` binary untouched after batch start (sources mtime ≤ 21:59 / binary 22:02).

## Next (requires user / follow-up)

1. Filter or re-sample large starts with `probe_pose_clearance` + `report_initial_penetration` (same bar as small Habitat validator).
2. Re-freeze large600 list hash; restart formal large batch from a clean legal list.
3. Meanwhile small offline 400 candidates remain `pending_habitat` under sim lock release.
