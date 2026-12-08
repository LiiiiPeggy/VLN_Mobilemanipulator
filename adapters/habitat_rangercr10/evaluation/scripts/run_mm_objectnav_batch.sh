#!/usr/bin/env bash
# ################################
# VLN adapt: formal MM ObjectNav 1000-v1 batch (C + soft030 + PPO + visual STOP)
# ################################
# Host entry. Sources run_mm_formal_defaults.env. Supports resume via progress.json.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env"

# Prefer EPISODE_LIST from run_mm_formal_defaults.env (stage416 verified large600).
LIST="${LIST_JSON:-${EPISODE_LIST:-$ROOT/adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_stage416_final.json}}"
REPORT_DIR="${REPORT_DIR:-$ROOT/reports/mm_objectnav_1000_v1}"
OUT_ROOT="${OUT_DIR}"
BATCH_ID="${BATCH_ID:-mm1000_$(date +%Y%m%d_%H%M%S)}"
GPU="${GPU:-0}"
SMOKE_N="${SMOKE_N:-0}"
START_INDEX="${START_INDEX:-0}"
# ################################
# VLN adapt: lock path overridable (default shared host lock per AGENTS.md).
# ################################
LOCK="${SIM_LOCK_PATH:-/home/ubuntu/locomani/_sim_host_run.lock}"
MAX_INFRA_RETRY="${MAX_INFRA_RETRY:-1}"

mkdir -p "$REPORT_DIR" "$OUT_ROOT" "$REPORT_DIR/spawns"
SUMMARY="$REPORT_DIR/batch_${BATCH_ID}.jsonl"
PROGRESS="$OUT_ROOT/progress.json"
: >>"$SUMMARY"

if [[ -e "$LOCK" ]]; then
  echo "ERROR: sim lock held: $LOCK" >&2
  cat "$LOCK" >&2 || true
  exit 3
fi
echo "owner=mm_objectnav_1000_v1 batch=$BATCH_ID host=$(hostname) pid=$$ started=$(date -Iseconds)" >"$LOCK"
trap 'rm -f "$LOCK"' EXIT

python3 - <<PY
import json
from pathlib import Path
doc = json.loads(Path("$LIST").read_text())
rows = list(doc.get("episodes") or [])
smoke = int("$SMOKE_N")
start = int("$START_INDEX")
if start > 0:
    rows = rows[start:]
if smoke > 0:
    rows = rows[:smoke]
jobs = Path("$REPORT_DIR/_jobs_${BATCH_ID}.tsv")
lines = []
for e in rows:
    spawn = e.get("force_spawn_json") or ""
    # Large: use ObjectNav start via FORCE_SPAWN when adapted spawn present
    if not spawn and e.get("adapted_spawn"):
        sp = Path("$REPORT_DIR") / "spawns" / f"{e['id']}.json"
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps({"spawn": e["adapted_spawn"]}, indent=2) + "\n")
        spawn = str(sp)
    # Use "-" for empty spawn so bash `read` keeps column alignment
    if not spawn:
        spawn = "-"
    lines.append("\t".join([
        str(e["id"]),
        str(e.get("scene_filter") or ""),
        str(e.get("object_category") or e.get("category") or ""),
        str(e.get("episode_id") or ""),
        spawn,
        str(e.get("task_group") or ""),
        str(e.get("dataset_source") or ""),
    ]))
jobs.write_text("\n".join(lines) + ("\n" if lines else ""))
Path("$REPORT_DIR/batch_${BATCH_ID}_meta.json").write_text(json.dumps({
    "batch_id": "$BATCH_ID",
    "list": "$LIST",
    "eval_suite": "mm_objectnav_1000_v1",
    "metric_version": "mm_v1",
    "max_steps": int("$MAX_STEPS"),
    "max_explore_actions": int("$MAX_EXPLORE_ACTIONS"),
    "inflation_profile": "$INFLATION_PROFILE",
    "reverse_planning_mode": "$REVERSE_PLANNING_MODE",
    "n_jobs": len(lines),
    "smoke_n": smoke,
    "start_index": start,
}, indent=2) + "\n")
print(f"jobs={len(lines)} -> {jobs}")
PY

done_ids=()
if [[ -f "$PROGRESS" ]]; then
  mapfile -t done_ids < <(python3 - <<PY
import json
from pathlib import Path
p=Path("$PROGRESS")
doc=json.loads(p.read_text()) if p.is_file() else {}
for x in doc.get("completed_ids") or []:
    print(x)
PY
)
fi

is_done() {
  local id="$1"
  for d in "${done_ids[@]:-}"; do
    [[ "$d" == "$id" ]] && return 0
  done
  return 1
}

while IFS=$'\t' read -r EP_ID SCENE CAT EP FORCE GROUP SRC; do
  [[ -z "${EP_ID:-}" ]] && continue
  if is_done "$EP_ID"; then
    echo "[skip] already completed $EP_ID"
    continue
  fi
  RUN_ID="mm1000_${BATCH_ID}_${EP_ID}"
  echo "===== $RUN_ID group=$GROUP cat=$CAT ====="
  attempt=0
  rc=1
  FORCE_ARG="$FORCE"
  if [[ "$FORCE_ARG" == "-" ]]; then
    FORCE_ARG=""
  fi
  while [[ $attempt -le $MAX_INFRA_RETRY ]]; do
    attempt=$((attempt + 1))
    set +e
    SCENE_FILTER="$SCENE" CATEGORY_FILTER="$CAT" EPISODE_ID="$EP" \
      MAX_STEPS="$MAX_STEPS" MAX_EXPLORE_ACTIONS="$MAX_EXPLORE_ACTIONS" GPU="$GPU" \
      RUN_ID="$RUN_ID" ROBOT_SCALE="$ROBOT_SCALE" CAMERA_MODE="$CAMERA_MODE" \
      FORCE_SPAWN_JSON="$FORCE_ARG" \
      STARTUP_PRIOR_MODE="$STARTUP_PRIOR_MODE" \
      STARTUP_PRIOR_EXPAND_M="$STARTUP_PRIOR_EXPAND_M" \
      OBSTACLE_DENOISE="$OBSTACLE_DENOISE" \
      INFLATION_PROFILE="$INFLATION_PROFILE" \
      REVERSE_PLANNING_MODE="$REVERSE_PLANNING_MODE" \
      OBJECT_HOLD_MAX_DIST="$OBJECT_HOLD_MAX_DIST" \
      ENABLE_VISUAL_CONFIRM_STOP="$ENABLE_VISUAL_CONFIRM_STOP" \
      CAMERA_FORWARD_OFFSET_M="$CAMERA_FORWARD_OFFSET_M" \
      SKIP_DEMO="${SKIP_DEMO:-1}" SAVE_DEMO_FRAMES="${SAVE_DEMO_FRAMES:-0}" \
      SAVE_STOP_EVIDENCE="${SAVE_STOP_EVIDENCE:-1}" \
      SAVE_DETECTION_FRAMES="${SAVE_DETECTION_FRAMES:-0}" \
      SAVE_STEP_FRAMES="${SAVE_STEP_FRAMES:-0}" \
      SAVE_INIT_DIAG="${SAVE_INIT_DIAG:-0}" \
      ENABLE_SEMANTIC_EVAL=1 \
      OUT_DIR="$OUT_ROOT" \
      CONTAINER="$CONTAINER" \
      CATKIN_DEVEL_PREFIX="$CATKIN_DEVEL_PREFIX" \
      ROS_PORT="$ROS_PORT" \
      bash "$ROOT/adapters/habitat_rangercr10/scripts/run_apexnav_real_episode.sh" \
      >"$REPORT_DIR/${RUN_ID}_host.log" 2>&1
    rc=$?
    set -e
    # Infra retry only on empty/missing summary
    if [[ -f "$OUT_ROOT/$RUN_ID/summary.json" ]]; then
      break
    fi
    echo "[infra-retry] attempt=$attempt missing summary for $RUN_ID"
  done

  python3 - <<PY >>"$SUMMARY"
import json, sys
from pathlib import Path
sys.path.insert(0, "$ROOT/adapters/habitat_rangercr10/evaluation/scripts")
from ingest_episode_run import ingest_run
run = Path("$OUT_ROOT") / "$RUN_ID"
row = ingest_run(run, episode_list_id="$EP_ID", batch_id="$BATCH_ID")
row["shell_rc"] = int("$rc")
row["scene"] = "$SCENE"
row["category"] = "$CAT"
row["episode_id"] = "$EP"
row["task_group"] = "$GROUP"
row["dataset_source"] = "$SRC"
row["archive_role"] = "mm_objectnav_1000_v1"
print(json.dumps(row))
PY

  python3 - <<PY
import json
from pathlib import Path
p = Path("$PROGRESS")
doc = json.loads(p.read_text()) if p.is_file() else {"completed_ids": [], "batch_ids": []}
ids = set(doc.get("completed_ids") or [])
ids.add("$EP_ID")
doc["completed_ids"] = sorted(ids)
bids = set(doc.get("batch_ids") or [])
bids.add("$BATCH_ID")
doc["batch_ids"] = sorted(bids)
doc["last_run_id"] = "$RUN_ID"
doc["n_completed"] = len(ids)
p.write_text(json.dumps(doc, indent=2) + "\n")
PY
done < "$REPORT_DIR/_jobs_${BATCH_ID}.tsv"

echo "[mm1000] done summary=$SUMMARY"
python3 "$ROOT/adapters/habitat_rangercr10/evaluation/scripts/summarize_mm_metrics.py" \
  "$SUMMARY" --out "$REPORT_DIR/summary_${BATCH_ID}.json" || true
