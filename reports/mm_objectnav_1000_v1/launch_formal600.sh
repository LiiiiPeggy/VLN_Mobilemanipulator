#!/usr/bin/env bash
set -euo pipefail
ROOT="/home/ubuntu/locomani/VLN_Mobilemanipulator"
TS="$(cat /tmp/formal_ts.txt)"
OUT_DIR="$(cat /tmp/formal_out.txt)"
source "$ROOT/adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env"
export LIST_JSON="$ROOT/adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json"
export OUT_DIR
export REPORT_DIR="$ROOT/reports/mm_objectnav_1000_v1"
export BATCH_ID="mm_large600_final_v1_${TS}"
export MAX_STEPS=500
export MAX_EXPLORE_ACTIONS=474
export SAVE_DEMO_FRAMES=0
export SAVE_STOP_EVIDENCE=1
export SKIP_DEMO=1
export GPU=0
rm -f /home/ubuntu/locomani/_sim_host_run.lock
LOG="$REPORT_DIR/mm_large600_final_v1_${TS}_host.log"
echo "FORMAL BATCH_ID=$BATCH_ID OUT=$OUT_DIR GIT=$(cat $REPORT_DIR/mm_large600_final_v1_${TS}_git_sha.txt)" | tee "$LOG"
bash "$ROOT/adapters/habitat_rangercr10/evaluation/scripts/run_mm_objectnav_batch.sh" >>"$LOG" 2>&1
