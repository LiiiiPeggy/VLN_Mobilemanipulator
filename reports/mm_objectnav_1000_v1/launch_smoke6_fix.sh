#!/usr/bin/env bash
set -euo pipefail
ROOT="/home/ubuntu/locomani/VLN_Mobilemanipulator"
TS="$(cat /tmp/smoke6_ts.txt)"; OUT_DIR="$(cat /tmp/smoke6_out.txt)"
BATCH_ID="mm_large_smoke10_round4_${TS}"
REPORT_DIR="$ROOT/reports/mm_objectnav_1000_v1"
LOG="$REPORT_DIR/smoke10_round4_${TS}_host.log"
rm -f /home/ubuntu/locomani/_sim_host_run.lock
source "$ROOT/adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env"
export LIST_JSON="$ROOT/adapters/habitat_rangercr10/evaluation/lists/mm_large_smoke10_round4.json"
export OUT_DIR REPORT_DIR BATCH_ID
export MAX_STEPS=500 MAX_EXPLORE_ACTIONS=474 SAVE_DEMO_FRAMES=1 SAVE_STOP_EVIDENCE=1 SKIP_DEMO=0 GPU=0
echo "BATCH_ID=$BATCH_ID" | tee "$LOG"
bash "$ROOT/adapters/habitat_rangercr10/evaluation/scripts/run_mm_objectnav_batch.sh" >>"$LOG" 2>&1
