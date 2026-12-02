#!/usr/bin/env bash
# ################################
# VLN adapt: after smoke batches finish, if ≥3 mm_success → fill 47 → formal 600.
# ################################
set -euo pipefail
ROOT="/home/ubuntu/locomani/VLN_Mobilemanipulator"
REPORT="$ROOT/reports/mm_objectnav_1000_v1"
LOG="$REPORT/watch_gates_then_formal.log"
exec >>"$LOG" 2>&1
echo "[start] $(date -Iseconds)"

need_mm=3
while pgrep -f 'run_mm_objectnav_batch.sh' >/dev/null 2>&1; do
  echo "[wait] batch still running $(date -Iseconds)"
  sleep 120
done

# Count mm_success across smoke fix + supp
python3 - <<'PY' > /tmp/mm_success_count.txt
import json
from pathlib import Path
hits=[]
for root in Path('/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1_smoke6').glob('*'):
  if not root.is_dir():
    continue
  if not any(x in root.name for x in ('fix_', 'supp_', 'round3_', 'round4_')):
    continue
  for s in root.glob('*/summary.json'):
    d=json.loads(s.read_text())
    if d.get('mm_success') is True:
      hits.append(str(s))
print(len(hits))
for h in hits:
  print(h)
PY
N=$(head -1 /tmp/mm_success_count.txt)
echo "[gate] mm_success_count=$N"

echo "[fill] launching fill_mm_large_starts_gap.py (independent of mm_success gate)"
rm -f /home/ubuntu/locomani/_sim_host_run.lock
docker exec -e CUDA_VISIBLE_DEVICES=0 vln-rangercr10-integrate bash -lc '
  source /opt/ros/noetic/setup.bash 2>/dev/null || true
  source /workspace/ApexNav/devel/setup.bash 2>/dev/null || true
  export PYTHONPATH=/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10:${PYTHONPATH}
  cd /workspace/VLN_Mobilemanipulator
  python3 adapters/habitat_rangercr10/evaluation/scripts/fill_mm_large_starts_gap.py --gpu 0 --owner mm_large_starts_fill
'
FILL_RC=$?
echo "[fill] rc=$FILL_RC"
FINAL="$ROOT/adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json"
if [[ ! -f "$FINAL" ]]; then
  echo "[STOP] missing final list"
  exit 3
fi
N_FINAL=$(python3 -c "import json;print(len(json.load(open('$FINAL'))['episodes']))")
echo "[fill] n_final=$N_FINAL"
if [[ "$N_FINAL" -lt 600 ]]; then
  echo "[STOP] final list short $N_FINAL/600"
  exit 4
fi

if [[ "${N:-0}" -lt 3 ]]; then
  echo "[STOP] need ≥3 mm_success before formal; have $N (fill done)"
  exit 2
fi

echo "[formal] starting mm_large600_final_v1"
TS=$(date +%Y%m%d_%H%M%S)
OUT="/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/mm_large600_final_v1_${TS}"
mkdir -p "$OUT"
rm -f /home/ubuntu/locomani/_sim_host_run.lock
source "$ROOT/adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env"
export LIST_JSON="$FINAL"
export OUT_DIR="$OUT"
export REPORT_DIR="$REPORT"
export BATCH_ID="mm_large600_final_v1_${TS}"
export MAX_STEPS=500
export MAX_EXPLORE_ACTIONS=474
export SAVE_DEMO_FRAMES=0
export SAVE_STOP_EVIDENCE=1
export SKIP_DEMO=1
export GPU=0
bash "$ROOT/adapters/habitat_rangercr10/evaluation/scripts/run_mm_objectnav_batch.sh"
echo "[done] $(date -Iseconds)"
