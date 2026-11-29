# Version disclosure — mm_large600_20261129_221053

## Batch identity

- `BATCH_ID`: `mm_large600_20261129_221053`
- Started: `2026-11-29T22:10:53+08:00` (host lock)
- List: `adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600.json`
- Config source: `adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env`
- Planner binary: `/workspace/ApexNav/devel/lib/exploration_manager/exploration_node` (built 2026-11-29 ~22:02, before this batch)

## Code state at batch start

Working tree was **dirty / uncommitted** relative to `317054684842540ddb26b5f2a6670317a0a45e60`.  
Navigation / MM-SR / visual-confirm / camera-offset code was already on disk and loaded from the bind mount.

**Do not claim the entire 600-ep batch ran at a single pre-existing Git SHA.**  
Freeze commit (this delivery) records the tree intended for the suite; see `freeze_manifest.json` after push.

## Changes after batch start (disclose)

| Change | Affects in-flight 600? |
|--------|-------------------------|
| `run_mm_objectnav_batch.sh` empty-spawn TSV/`-` fix | Shell next-episode launch only; first ep of this batch already used fixed `-` column |
| `PROGRESS.md` / `AGENTS.md` / memory docs | No |
| Small-object list builders (this phase) | No (offline; no nav code) |
| C++ / `apexnav_real_episode.py` after 22:10:53 | **Must remain frozen** — no further edits while batch runs |

## Per-episode load

Each episode re-executes `python -m src.apexnav_real_episode` and relaunches `exploration_node` from the compiled devel tree.  
As long as shared nav sources and the exploration_node binary are not modified, episode N≥2 matches the freeze tree after commit.
