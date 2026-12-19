#!/usr/bin/env bash
################################
# Inside vln-msgnav: native large600 ObjectNav (MSGNav-adapted protocol).
# Usage: run_native_large600_inner.sh [smoke|full] [stamp]
################################
set -eo pipefail
MODE="${1:-full}"
STAMP="${2:-$(date +%Y%m%d_%H%M%S)}"
ROOT_OUT="/media/ubuntu/D/VLN_shared/runs/MSGNav/native_large600_${STAMP}"
mkdir -p "$ROOT_OUT"
CSV="$ROOT_OUT/metrics.csv"
LOGDRV="$ROOT_OUT/driver.log"
CFG=cfg/eval_hm3d_native_large600.yaml

cd /workspace/MSGNav
export HF_ENDPOINT=https://hf-mirror.com
export HF_HOME=/shared/cache/huggingface
export HUGGINGFACE_HUB_CACHE=/shared/cache/huggingface/hub
export PYTHONUNBUFFERED=1
export MSGNAV_SHUFFLE=0
################################
# Local Ollama qwen3:8b. Host serve must listen on 0.0.0.0:11434.
# This container uses a bridge network, so localhost is not the host daemon.
################################
if command -v ip >/dev/null 2>&1; then
  GW="$(ip route | awk '/default/{print $3; exit}')"
else
  GW="$(python - <<'PY'
import socket, struct
with open("/proc/net/route") as f:
    for line in f.readlines()[1:]:
        fields = line.split()
        if fields[1] == "00000000":
            print(socket.inet_ntoa(struct.pack("<L", int(fields[2], 16))))
            break
PY
)"
fi
export USE_LOCAL_OLLAMA=1
export OLLAMA_STRIP_IMAGES="${OLLAMA_STRIP_IMAGES:-1}"
export API_MODE=gpt
export GPT_MODEL="qwen3:8b"
export GPT_OPENAI_KEY="ollama"
export OPENAI_API_KEY="ollama"
# Override compose/.env model8 endpoint; this run must stay on local Ollama.
export GPT_END_POINT="http://${GW}:11434/v1"
export OPENAI_BASE_URL="$GPT_END_POINT"
export OLLAMA_HOST="http://${GW}:11434"
################################

# Dataset symlink
ln -sfn /media/ubuntu/D/VLN_shared/datasets/objectnav/hm3d/v2_native_large600_msgnav_json \
  /workspace/MSGNav/data/objectnav_native_large600

if [ "$MODE" = "smoke" ]; then
  # Two-episode smoke subset (first two scenes, 1 ep each already filtered files — use specific indices 0 and 1)
  SMOKE_DIR=/workspace/MSGNav/data/objectnav_native_large600_smoke
  mkdir -p "$SMOKE_DIR"
  # take first scene file and keep only first 2 episodes across scenes
  python - <<'PY'
import json, shutil
from pathlib import Path
src=Path('/workspace/MSGNav/data/objectnav_native_large600')
dst=Path('/workspace/MSGNav/data/objectnav_native_large600_smoke')
for p in dst.glob('*.json'):
    p.unlink()
kept=0
for f in sorted(src.glob('*.json')):
    d=json.loads(f.read_text())
    if not d['episodes']:
        continue
    out={'goals_by_category': d['goals_by_category'],
         'episodes': d['episodes'][:1],
         'category_to_task_category_id': d.get('category_to_task_category_id'),
         'category_to_scene_annotation_category_id': d.get('category_to_scene_annotation_category_id')}
    (dst/f.name).write_text(json.dumps(out))
    kept += 1
    if kept >= 2:
        break
print('smoke scenes', kept)
PY
  TEST_DIR=data/objectnav_native_large600_smoke
else
  TEST_DIR=data/objectnav_native_large600
fi

# Write a run-local cfg with test_data_dir / output override via sed copy
RUN_CFG="$ROOT_OUT/eval_cfg.yaml"
cp "$CFG" "$RUN_CFG"
# yq may be missing; use python
python - <<PY
import yaml
from pathlib import Path
p=Path("$RUN_CFG")
cfg=yaml.safe_load(p.read_text())
cfg["test_data_dir"]="$TEST_DIR"
cfg["output_parent_dir"]="$ROOT_OUT"
cfg["exp_name"]="native_large600_${MODE}_${STAMP}"
p.write_text(yaml.safe_dump(cfg, sort_keys=False))
print("cfg", p)
PY

echo "specific_idx,scene_file,status,success_by_distance,spl_by_distance,wall_s,peak_mem_mib,logfile" > "$CSV"
mapfile -t SCENES < <(ls -1 "$TEST_DIR" | sort)
N=${#SCENES[@]}
echo "MODE=$MODE N_SCENES=$N OUT=$ROOT_OUT GPT_MODEL=$GPT_MODEL" | tee -a "$LOGDRV"

for i in $(seq 0 $((N-1))); do
  SCENE="${SCENES[$i]}"
  LOG="$ROOT_OUT/ep_${i}.log"
  MEM="$ROOT_OUT/ep_${i}.mem"
  echo "==== MSGNav native ep/scene $i ($SCENE) $(date -Iseconds) ====" | tee -a "$LOGDRV"
  ( while true; do nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits; sleep 20; done ) >"$MEM" &
  MPID=$!
  START=$(date +%s)
  set +e
  python -u run_hm3d_evaluation.py -cf "$RUN_CFG" --specific "$i" >"$LOG" 2>&1
  EC=$?
  set -e
  END=$(date +%s)
  kill $MPID 2>/dev/null || true
  wait $MPID 2>/dev/null || true
  PEAK=$(awk 'BEGIN{m=0}{if($1+0>m)m=$1+0}END{print m}' "$MEM")
  SR=$(grep -oE 'Success rate by distance:[[:space:]]*[0-9.]+' "$LOG" 2>/dev/null | grep -oE '[0-9.]+$' | tail -1 || true)
  SPL=$(grep -oE 'SPL by distance:[[:space:]]*[0-9.]+' "$LOG" 2>/dev/null | grep -oE '[0-9.]+$' | tail -1 || true)
  if [ "$EC" != 0 ]; then ST=CRASH
  elif [ "${SR:-0}" = "100.00" ] || [ "${SR:-0}" = "100" ]; then ST=TASK_SUCCESS
  else ST=TASK_FAIL
  fi
  echo "$i,$SCENE,$ST,${SR:-},${SPL:-},$((END-START)),$PEAK,$LOG" | tee -a "$CSV" | tee -a "$LOGDRV"
  # early abort smoke on crash
  if [ "$MODE" = "smoke" ] && [ "$EC" != 0 ]; then
    echo "SMOKE_CRASH" | tee -a "$LOGDRV"
    exit $EC
  fi
done

{
  echo "done_mode=$MODE"
  echo "out=$ROOT_OUT"
  echo "scenes=$N"
  python - <<PY
import csv
from pathlib import Path
rows=list(csv.DictReader(Path("$CSV").open()))
ok=sum(1 for r in rows if r["status"]!="CRASH")
succ=sum(1 for r in rows if r["status"]=="TASK_SUCCESS")
print(f"completed_scenes={ok}/{len(rows)}")
print(f"scene_level_success_proxy={succ}/{len(rows)}")
PY
} | tee "$ROOT_OUT/summary.txt" | tee -a "$LOGDRV"
echo "$ROOT_OUT" > /media/ubuntu/D/VLN_shared/runs/MSGNav/LATEST_NATIVE_LARGE600.txt
echo DONE
################################
