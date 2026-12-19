#!/usr/bin/env bash
################################
# Host: MSGNav native large600 ObjectNav.
# Usage: scripts/run_msgnav_native_large600.sh [smoke|full] [stamp]
################################
set -euo pipefail
ROOT=/home/ubuntu/locomani/VLN_Mobilemanipulator
MODE="${1:-full}"
STAMP="${2:-$(date +%Y%m%d_%H%M%S)}"
LOCK_OWNER="${LOCK_OWNER:-msgnav_native}"
chmod +x "$ROOT/baselines/MSGNav/run_native_large600_inner.sh"
"$ROOT/scripts/host_sim_lock.sh" acquire || exit 1
cleanup() { FORCE=1 LOCK_OWNER="$LOCK_OWNER" "$ROOT/scripts/host_sim_lock.sh" release || true; }
trap cleanup EXIT
docker start vln-msgnav >/dev/null 2>&1 || true
################################
# Local Ollama qwen3:8b (do not mix with previous gpt-5.6-sol large600 runs).
################################
docker exec -w /workspace/MSGNav \
  -e LOCK_OWNER="$LOCK_OWNER" \
  -e USE_LOCAL_OLLAMA=1 \
  -e OLLAMA_STRIP_IMAGES="${OLLAMA_STRIP_IMAGES:-1}" \
  -e GPT_MODEL="${GPT_MODEL:-qwen3:8b}" \
  -e API_MODE=gpt \
  vln-msgnav bash /workspace/MSGNav/run_native_large600_inner.sh "$MODE" "$STAMP"
################################
################################
