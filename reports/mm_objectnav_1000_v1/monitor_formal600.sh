#!/usr/bin/env bash
set -euo pipefail
OUT="/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1_smoke6/formal600_20261201_104108"
REPORT="/home/ubuntu/locomani/VLN_Mobilemanipulator/reports/mm_objectnav_1000_v1"
STATUS="$REPORT/formal600_status.json"
while true; do
  n_dirs=$(find "$OUT" -maxdepth 1 -type d -name 'mm1000_*' 2>/dev/null | wc -l)
  n_sum=$(find "$OUT" -maxdepth 2 -name summary.json 2>/dev/null | wc -l)
  n_ok=$(python3 - <<'PY' 2>/dev/null || echo 0
import json,glob
n=0
for p in glob.glob("$OUT/*/summary.json"):
  try:
    s=json.load(open(p))
    if s.get("mm_success") is True: n+=1
  except Exception: pass
print(n)
PY
)
  alive=$(pgrep -af 'run_mm_objectnav_batch.sh|apexnav_real_episode' | grep -v pgrep | wc -l)
  cur=$(pgrep -af 'apexnav_real_episode' | grep -o 'large_[a-z_]*_[0-9]*' | head -1 || true)
  python3 - <<PY
import json,time
print(json.dumps({
  "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
  "out": "$OUT",
  "episode_dirs": int("$n_dirs"),
  "summaries": int("$n_sum"),
  "mm_success_true": int("$n_ok" or 0),
  "alive_procs": int("$alive"),
  "current": "$cur",
}, indent=2))
PY
  sleep 120
done
