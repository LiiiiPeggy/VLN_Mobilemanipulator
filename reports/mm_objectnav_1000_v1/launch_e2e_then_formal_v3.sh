#!/usr/bin/env bash
# ################################
# VLN adapt: e2e8 (yaw-fix) then formal mm_large600_budget400_v3.
# Unique entry: sources run_mm_formal_defaults.env; does NOT rm lock unless free.
# ################################
set -euo pipefail
ROOT="/home/ubuntu/locomani/VLN_Mobilemanipulator"
cd "$ROOT"
# shellcheck disable=SC1091
source adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env

REPORT_DIR="${REPORT_DIR:-$ROOT/reports/mm_objectnav_1000_v1}"
# ################################
# VLN adapt: force canonical OUT on D; ignore inherited/sandbox OUT overrides.
# ################################
OUT_DIR="/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1"

# Avoid git "dubious ownership" when launched via host nsenter/root without mutating git config.
SHA="$(git -c safe.directory="$ROOT" rev-parse HEAD)"
TS="$(date +%Y%m%d_%H%M%S)"
E2E_ID="mm_large_e2e8_yawfix_v3_${TS}"
FORMAL_ID="mm_large600_budget400_v3_${TS}"
LIST600="$ROOT/adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_final.json"
LIST_E2E="$ROOT/adapters/habitat_rangercr10/evaluation/lists/mm_large_e2e8_yawfix_v3.json"
LIST_SHA="$(sha256sum "$LIST600" | awk '{print $1}')"

case "$OUT_DIR" in
  */reports/*/runs_out*|*/runs_out) echo "ERROR: refusing non-canonical OUT_DIR=$OUT_DIR" >&2; exit 2 ;;
esac

mkdir -p "$REPORT_DIR" "$OUT_DIR"
# Prefer canonical host lock; fall back to workspace lock if host path not writable.
LOCK="${SIM_LOCK_PATH:-/home/ubuntu/locomani/_sim_host_run.lock}"
if ! ( : >"$LOCK.write_test" && rm -f "$LOCK.write_test" ) 2>/dev/null; then
  LOCK="$REPORT_DIR/_sim_host_run.lock"
fi
export SIM_LOCK_PATH="$LOCK"
if [[ -e "$LOCK" ]]; then
  echo "ERROR: sim lock held: $LOCK" >&2
  cat "$LOCK" >&2 || true
  exit 3
fi

# Preflight: docker must be usable before marking any episode complete.
if ! docker ps --format '{{.Names}}' | grep -qx 'vln-rangercr10-integrate'; then
  echo "ERROR: container vln-rangercr10-integrate not visible via docker" >&2
  exit 4
fi

rm -f "$OUT_DIR/progress.json"
export REPORT_DIR OUT_DIR GPU="${GPU:-0}"
export MAX_STEPS=400 MAX_EXPLORE_ACTIONS=374
export SKIP_DEMO=1 SAVE_DEMO_FRAMES=0 SAVE_STEP_FRAMES=0 SAVE_INIT_DIAG=0 SAVE_STOP_EVIDENCE=1

python3 - <<PY
import json
from pathlib import Path
Path("$REPORT_DIR/${FORMAL_ID}_manifest.json").write_text(json.dumps({
  "batch_id": "$FORMAL_ID",
  "git_sha": "$SHA",
  "list": "$LIST600",
  "list_sha256": "$LIST_SHA",
  "max_steps": 400,
  "max_explore_actions": 374,
  "inflation_profile": "inf020_soft030",
  "reverse_planning_mode": "C",
  "camera_forward_offset_m": 0.65,
  "executor_version": "kinematic_collision_v1.2.1",
  "support_normal_y_min": 0.25,
  "yaw_required_default_path": False,
  "metric_version": "mm_v1",
  "save_step_frames": 0,
  "save_demo_frames": 0,
  "save_stop_evidence": 1,
  "out_dir": "$OUT_DIR",
  "e2e_batch_id": "$E2E_ID",
  "note": "formal v3 after path yaw_required=False fix",
}, indent=2) + "\n")
PY
printf '%s\n' "$SHA" >"$REPORT_DIR/${FORMAL_ID}_git_sha.txt"
printf '%s\n' "$LIST_SHA" >"$REPORT_DIR/${FORMAL_ID}_list_sha.txt"
printf '%s\n' "$FORMAL_ID" >"$REPORT_DIR/latest_formal_batch_id.txt"

echo "[e2e] START $E2E_ID OUT=$OUT_DIR $(date -Iseconds)"
export LIST_JSON="$LIST_E2E" BATCH_ID="$E2E_ID"
bash adapters/habitat_rangercr10/evaluation/scripts/run_mm_objectnav_batch.sh
echo "[e2e] DONE $(date -Iseconds)"

python3 - <<PY
import json
from pathlib import Path
p = Path("$REPORT_DIR/batch_${E2E_ID}.jsonl")
rows = [json.loads(l) for l in p.open() if l.strip()] if p.exists() else []
def _shell_rc(r):
    v = r.get("shell_rc")
    return 1 if v is None else int(v)

ok = [
  r for r in rows
  if _shell_rc(r) == 0
  and r.get("run_status") not in (None, "missing_summary")
  and r.get("fail_bucket") != "run_missing_summary"
]
print("e2e_n", len(rows), "e2e_ok", len(ok))
# Gate: real Habitat runs completed (not infra-empty). Do NOT require MM success count.
if len(ok) < 4:
    raise SystemExit(f"e2e gate fail: only {len(ok)} real completions — skip formal")
# Systemic stuck guard (exclude 0-step spawn failures).
ratios = []
for r in ok:
    steps = float(r.get("n_steps_observed") or 0)
    blocked = float(r.get("n_blocked_exec") or 0)
    if steps > 0:
        ratios.append(blocked / steps)
if ratios:
    import statistics
    med = statistics.median(ratios)
    print("e2e_blocked_ratio_median", round(med, 3))
    # After reverse-escape fix, still elevated vs hist(~0.2); block only extreme >0.90.
    if med > 0.90:
        raise SystemExit(
            f"e2e gate fail: median blocked/steps={med:.3f} > 0.90 — skip formal"
        )
# Require at least one online confirm STOP path exercised (MM may still be false).
n_confirm = sum(1 for r in ok if r.get("termination") == "target_confirmed_stop")
print("e2e_target_confirmed_stop", n_confirm)
if n_confirm < 1:
    raise SystemExit("e2e gate fail: no target_confirmed_stop — skip formal")
print("e2e gate pass")
PY

rm -f "$OUT_DIR/progress.json"
# batch script creates lock; ensure free between phases
if [[ -e "$LOCK" ]]; then
  echo "WARN: lock still present after e2e; contents:" >&2
  cat "$LOCK" >&2 || true
  # Only remove if owned by our finished e2e batch id
  if grep -q "$E2E_ID" "$LOCK" 2>/dev/null; then
    rm -f "$LOCK"
  else
    echo "ERROR: foreign lock; abort formal" >&2
    exit 3
  fi
fi

echo "[formal] START $FORMAL_ID $(date -Iseconds) sha=$SHA"
export LIST_JSON="$LIST600" BATCH_ID="$FORMAL_ID"
bash adapters/habitat_rangercr10/evaluation/scripts/run_mm_objectnav_batch.sh
echo "[formal] DONE_RC=$? $(date -Iseconds)"
