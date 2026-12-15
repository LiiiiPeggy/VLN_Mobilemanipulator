#!/usr/bin/env bash
# Real ApexNav planner → Ranger+CR10 Habitat ObjectNav attempt (kinematic).
# Uses an ISOLATED ROS master on :11312 so host NBV (:11311) and vln-apexnav
# container-local ROS are not disturbed. Does NOT fall back to scripted_policy.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
# ################################
# Formal unique entry: integrate container. Source run_mm_formal_defaults.env first.
# ################################
CONTAINER="${CONTAINER:-vln-rangercr10-integrate}"
CATKIN_DEVEL_PREFIX="${CATKIN_DEVEL_PREFIX:-}"
OUT_ROOT="${OUT_DIR:-/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/apexnav_real}"
RUN_ID="${RUN_ID:-$(date +%Y%m%d_%H%M%S)}"
OUT="$OUT_ROOT/$RUN_ID"
# ################################
# Formal MM default 400 (=26 init + 374 explore); override for smoke/replay.
# ################################
MAX_STEPS="${MAX_STEPS:-400}"
GPU="${GPU:-0}"
ROS_PORT="${ROS_PORT:-11316}"
LOGDIR="$OUT/launch_logs"
mkdir -p "$LOGDIR"

bash "$ROOT/adapters/habitat_rangercr10/scripts/ensure_egl_icd.sh" "$CONTAINER"
# ################################
# Safe ApexNav path mirror (never rm -rf a bind-mounted source tree).
# ################################
bash "$ROOT/adapters/habitat_rangercr10/scripts/ensure_apex_symlink_safe.sh" "$CONTAINER"
APEX_SRC="/workspace/VLN_Mobilemanipulator/baselines/ApexNav"
APEX="/workspace/ApexNav"
if [[ -n "$CATKIN_DEVEL_PREFIX" ]]; then
  DEVEL_SETUP="$CATKIN_DEVEL_PREFIX/setup.bash"
else
  DEVEL_SETUP="$APEX/devel/setup.bash"
fi
SRC_ROS="source /opt/ros/noetic/setup.bash; source $DEVEL_SETUP; export ROS_MASTER_URI=http://127.0.0.1:${ROS_PORT}; export ROS_IP=127.0.0.1; export ROS_HOSTNAME=127.0.0.1; cd $APEX"

echo "[1/4] start isolated roscore :${ROS_PORT}"
docker exec -d "$CONTAINER" bash -lc "$SRC_ROS; roscore -p ${ROS_PORT} >$LOGDIR/roscore.log 2>&1"
sleep 2

# ################################
# Adapter launch: upstream algorithm + Ranger footprint overlay (radius→inflation).
# Does not modify baselines/ApexNav launch files.
# ################################
LAUNCH_FILE="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/launch/exploration_rangercr10.launch"
# INFLATION_PROFILE:
#   legacy018 (P0): 0.18 m hard; soft off.
#   halfwidth (P1): footprint half_w @ scale; lock; soft off.
#   halfwidth_softcost (P2旧): half_w + soft R=0.40/w=2.0.
# ################################
#   inf020_soft030 (默认): hard 0.20 m + soft R=0.30 m / w=2.0; lock=true.
#   inf020_soft010: historical soft R=0.10.
# ################################
#   mid030 / ranger_safe / legacy018: historical sensitivity profiles.
PROFILE="${INFLATION_PROFILE:-inf020_soft030}"
case "$PROFILE" in
  ranger_safe)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay.yaml"
    ;;
  mid030)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay_mid030.yaml"
    ;;
  halfwidth)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay_halfwidth.yaml"
    ;;
  halfwidth_softcost)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay_halfwidth_softcost.yaml"
    ;;
  # ################################
  inf020_soft030)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay_inf020_soft030.yaml"
    ;;
  inf020_soft010)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay_inf020_soft010.yaml"
    ;;
  # ################################
  *)
    OVERLAY="/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10/config/apexnav_rangercr10_overlay_legacy018.yaml"
    ;;
esac
# ################################
# Optional native C++ plan / map pipeline diagnostics (observe-only).
# ################################
PLAN_DIAG_ENABLE="${PLAN_DIAG_ENABLE:-true}"
PIPELINE_DIAG_ENABLE="${PIPELINE_DIAG_ENABLE:-true}"
# ################################
# startup_prior_mode: none (default) | initial_footprint
# half_l/half_w from footprint_at_scale(ROBOT_SCALE); unused when none.
# expand_m: isotropic F0 margin; initial_footprint 默认 0.3 m（可显式覆盖为 0）。
# ################################
STARTUP_PRIOR_MODE="${STARTUP_PRIOR_MODE:-none}"
ROBOT_SCALE="${ROBOT_SCALE:-1.0}"
if [[ "$STARTUP_PRIOR_MODE" == "initial_footprint" ]]; then
  STARTUP_PRIOR_EXPAND_M="${STARTUP_PRIOR_EXPAND_M:-0.3}"
else
  STARTUP_PRIOR_EXPAND_M="${STARTUP_PRIOR_EXPAND_M:-0.0}"
fi
# ################################
# obstacle_denoise: none (default) | median3
# ################################
OBSTACLE_DENOISE="${OBSTACLE_DENOISE:-none}"
read -r STARTUP_PRIOR_HALF_L STARTUP_PRIOR_HALF_W < <(python3 - <<PY
import sys
sys.path.insert(0, "$ROOT/adapters/habitat_rangercr10")
from src.robot_scale import footprint_at_scale
fp = footprint_at_scale(float("${ROBOT_SCALE}"))
print(fp["chassis_half_length_m"], fp["chassis_half_width_m"])
PY
)
# ################################
# Planning inflation / soft-cost launch args (node-private; lock decouples Habitat radius).
# ################################
case "$PROFILE" in
  halfwidth)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-$STARTUP_PRIOR_HALF_W}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-true}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.0}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-0.0}"
    ;;
  halfwidth_softcost)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-$STARTUP_PRIOR_HALF_W}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-true}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.40}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-2.0}"
    ;;
  # ################################
  # Default: 0.20 m hard inflate + soft band 0.30 m (w=2.0).
  # ################################
  inf020_soft030)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-0.20}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-true}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.30}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-2.0}"
    ;;
  inf020_soft010)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-0.20}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-true}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.10}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-2.0}"
    ;;
  mid030)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-0.30}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-false}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.0}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-0.0}"
    ;;
  ranger_safe)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-0.485}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-false}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.0}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-0.0}"
    ;;
  *)
    OBSTACLES_INFLATION="${OBSTACLES_INFLATION:-0.18}"
    LOCK_OBSTACLES_INFLATION="${LOCK_OBSTACLES_INFLATION:-false}"
    SOFT_COST_RANGE_M="${SOFT_COST_RANGE_M:-0.0}"
    SOFT_COST_WEIGHT="${SOFT_COST_WEIGHT:-0.0}"
    ;;
esac
DIAG_DIR="$OUT/native_diag"
mkdir -p "$DIAG_DIR"
# ################################
# Candidate switches (unified entry).
# ENABLE_NO_FRONTIER_LOOK: false=legacy STOP; true=bounded lookaround.
# BLOCKED_RECOVERY_MODE: legacy | v2 (opposite_turn → forced_forward).
# OBJECT_HOLD_MAX_DIST: 3.0=legacy ObjectHold gate; 8.0=fix ON (hy1 g3).
# ################################
ENABLE_NO_FRONTIER_LOOK="${ENABLE_NO_FRONTIER_LOOK:-false}"
BLOCKED_RECOVERY_MODE="${BLOCKED_RECOVERY_MODE:-legacy}"
OBJECT_HOLD_MAX_DIST="${OBJECT_HOLD_MAX_DIST:-3.0}"
SOFT_REACH_ON_ANY_STUCK="${SOFT_REACH_ON_ANY_STUCK:-false}"
# ################################
# VLN adapt: MM visual-confirm STOP + camera-forward approach (formal defaults).
# ################################
ENABLE_VISUAL_CONFIRM_STOP="${ENABLE_VISUAL_CONFIRM_STOP:-true}"
REACH_CONFIRM_LOOK_MAX="${REACH_CONFIRM_LOOK_MAX:-6}"
CAMERA_FORWARD_OFFSET_M="${CAMERA_FORWARD_OFFSET_M:-0.65}"

echo "[2/4] start exploration_rangercr10.launch (container=$CONTAINER profile=$PROFILE overlay=$(basename "$OVERLAY") inflate=$OBSTACLES_INFLATION lock=$LOCK_OBSTACLES_INFLATION soft_R=$SOFT_COST_RANGE_M soft_w=$SOFT_COST_WEIGHT nf_look=$ENABLE_NO_FRONTIER_LOOK recovery=$BLOCKED_RECOVERY_MODE object_hold_max_dist=$OBJECT_HOLD_MAX_DIST soft_reach_any_stuck=$SOFT_REACH_ON_ANY_STUCK vis_confirm=$ENABLE_VISUAL_CONFIRM_STOP cam_off=$CAMERA_FORWARD_OFFSET_M plan_diag=$PLAN_DIAG_ENABLE startup_prior=$STARTUP_PRIOR_MODE half=${STARTUP_PRIOR_HALF_L}x${STARTUP_PRIOR_HALF_W} expand_m=$STARTUP_PRIOR_EXPAND_M denoise=$OBSTACLE_DENOISE)"
docker exec -d "$CONTAINER" bash -lc \
  "$SRC_ROS; roslaunch $LAUNCH_FILE ranger_overlay:=$OVERLAY plan_diag_enable:=$PLAN_DIAG_ENABLE plan_diag_dir:=$DIAG_DIR pipeline_diag_enable:=$PIPELINE_DIAG_ENABLE pipeline_diag_dir:=$DIAG_DIR startup_prior_mode:=$STARTUP_PRIOR_MODE startup_prior_half_length:=$STARTUP_PRIOR_HALF_L startup_prior_half_width:=$STARTUP_PRIOR_HALF_W startup_prior_expand_m:=$STARTUP_PRIOR_EXPAND_M obstacle_denoise:=$OBSTACLE_DENOISE obstacles_inflation:=$OBSTACLES_INFLATION lock_obstacles_inflation:=$LOCK_OBSTACLES_INFLATION soft_cost_range_m:=$SOFT_COST_RANGE_M soft_cost_weight:=$SOFT_COST_WEIGHT enable_no_frontier_look:=$ENABLE_NO_FRONTIER_LOOK object_hold_max_dist:=$OBJECT_HOLD_MAX_DIST soft_reach_on_any_stuck:=$SOFT_REACH_ON_ANY_STUCK enable_visual_confirm_stop:=$ENABLE_VISUAL_CONFIRM_STOP reach_confirm_look_max:=$REACH_CONFIRM_LOOK_MAX camera_forward_offset_m:=$CAMERA_FORWARD_OFFSET_M >$LOGDIR/exploration.log 2>&1"
sleep 4
# Record effective params
docker exec "$CONTAINER" bash -lc \
  "$SRC_ROS; rosparam get /habitat/simulator/agents/main_agent/radius; rosparam get /exploration_node/sdf_map/obstacles_inflation; rosparam get /exploration_node/sdf_map/lock_obstacles_inflation; rosparam get /exploration_node/astar/soft_cost_range_m; rosparam get /exploration_node/astar/soft_cost_weight; rosparam get /exploration_node/sdf_map/optimistic; rosparam get /exploration_node/map_ros/depth_filter_mindist; rosparam get /exploration_node/map_ros/filter_min_height; rosparam get /exploration_node/map_ros/filter_max_height; rosparam get /exploration_node/exploration/startup_prior_mode; rosparam get /exploration_node/exploration/startup_prior_half_length; rosparam get /exploration_node/exploration/startup_prior_half_width; rosparam get /exploration_node/exploration/startup_prior_expand_m; rosparam get /exploration_node/sdf_map/obstacle_denoise; rosparam get /exploration_node/sdf_map/resolution; rosparam get /exploration_node/enable_no_frontier_look; rosparam get /exploration_node/object_hold_max_dist; rosparam get /exploration_node/soft_reach_on_any_stuck" \
  >"$LOGDIR/effective_params.txt" 2>&1 || true

# ################################
# VLN adapt (perf): reuse batch-resident VLM ports; only start missing services.
# Prior bug: every episode re-loaded YOLO/DINO/BLIP2/SAM then hit Address already in use.
# ################################
echo "[3/4] ensure VLM servers (yolo/dino/blip2/sam) on 12181-12184"
docker exec "$CONTAINER" bash -lc 'ln -sfn /media/ubuntu/D/VLN_shared/cache/huggingface/bert-base-uncased /workspace/ApexNav/bert-base-uncased'
HF_ENV="export TORCH_HOME=/media/ubuntu/D/VLN_shared/cache/torch HF_HOME=/media/ubuntu/D/VLN_shared/cache/huggingface TRANSFORMERS_CACHE=/media/ubuntu/D/VLN_shared/cache/huggingface HUGGINGFACE_HUB_CACHE=/media/ubuntu/D/VLN_shared/cache/huggingface/hub TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1"
# ################################
_vlm_port_up() {
  local port="$1"
  docker exec "$CONTAINER" bash -lc "python - <<'PY'
import socket, sys
p=int(sys.argv[1])
s=socket.socket(); s.settimeout(0.5)
try:
  s.connect(('127.0.0.1', p)); s.close(); raise SystemExit(0)
except Exception:
  raise SystemExit(1)
PY
$port"
}
_vlm_need_start=0
for _port in 12181 12182 12183 12184; do
  if ! _vlm_port_up "$_port"; then
    _vlm_need_start=1
    break
  fi
done
if [[ "$_vlm_need_start" == "1" ]]; then
  echo "VLM ports incomplete → starting detectors (batch-resident)"
  docker exec -d "$CONTAINER" bash -lc "$SRC_ROS; $HF_ENV; python -m vlm.detector.yolov7 --port 12184 >$LOGDIR/yolov7.log 2>&1"
  docker exec -d "$CONTAINER" bash -lc "$SRC_ROS; $HF_ENV; python -m vlm.detector.grounding_dino --port 12181 >$LOGDIR/dino.log 2>&1"
  docker exec -d "$CONTAINER" bash -lc "$SRC_ROS; $HF_ENV; python -m vlm.itm.blip2itm --port 12182 >$LOGDIR/blip2.log 2>&1"
  docker exec -d "$CONTAINER" bash -lc "$SRC_ROS; $HF_ENV; python -m vlm.segmentor.sam --port 12183 >$LOGDIR/sam.log 2>&1"
else
  echo "VLM ports 12181-12184 already UP → reuse (skip model reload)"
  echo "REUSED_EXISTING_VLM" >"$LOGDIR/yolov7.log"
  echo "REUSED_EXISTING_VLM" >"$LOGDIR/dino.log"
  echo "REUSED_EXISTING_VLM" >"$LOGDIR/blip2.log"
  echo "REUSED_EXISTING_VLM" >"$LOGDIR/sam.log"
fi
# ################################

# wait for planner node + a VLM port
ok=0
for i in $(seq 1 60); do
  if docker exec "$CONTAINER" bash -lc "$SRC_ROS; rosnode list 2>/dev/null | grep -q exploration_node"; then
    ok=1
    break
  fi
  sleep 2
done
if [[ "$ok" != "1" ]]; then
  echo "ERROR: exploration_node failed to start; see $LOGDIR/exploration.log" >&2
  docker exec "$CONTAINER" bash -lc "tail -80 $LOGDIR/exploration.log" || true
  exit 2
fi
echo "exploration_node OK"

# ################################
# VLN adapt (perf): readiness must fail closed — print WAIT used to exit 0 and skip wait.
# ################################
vlm_ready=0
for i in $(seq 1 90); do
  if docker exec "$CONTAINER" bash -lc 'python - <<"PY"
import socket, sys
ok=True
for p in (12181,12182,12183,12184):
  s=socket.socket(); s.settimeout(0.5)
  try:
    s.connect(("127.0.0.1",p)); s.close()
  except Exception:
    ok=False
print("OK" if ok else "WAIT")
sys.exit(0 if ok else 1)
PY'; then
    echo "VLM readiness OK"
    vlm_ready=1
    break
  fi
  echo "VLM readiness WAIT ($i/90)"
  sleep 2
done
if [[ "$vlm_ready" != "1" ]]; then
  echo "WARNING: VLM ports not all ready after wait; episode may fail on perception" >&2
fi
# ################################

# ################################
# ROBOT_SCALE=1.0 (real) or 0.7 (scaled_robot_proxy_070). Optional FORCE_SPAWN_JSON.
# CAMERA_MODE: fixed_base | fixed_base_gimbal | legacy_arm_look (ppo LOOK forces FK).
# Default LOOK_BACKEND=ppo_ee_rpy + PPO_LOOK_DIR + PPO_RAISE_JSON (trained teleop-PPO).
# Default EXEC_BACKEND=ppo_chassis + PPO_CHASSIS_DIR (MOVE/TURN unit segments).
# Legacy: LOOK_BACKEND=gimbal EXEC_BACKEND=kinematic PPO_RAISE_JSON= .
# ################################
ROBOT_SCALE="${ROBOT_SCALE:-0.7}"
# ################################
# Formal camera/LOOK: legacy_arm_look + ppo_ee_rpy (not fixed_base_gimbal).
# ################################
CAMERA_MODE="${CAMERA_MODE:-legacy_arm_look}"
LOOK_BACKEND="${LOOK_BACKEND:-ppo_ee_rpy}"
# ################################
# Fallbacks match run_mm_formal_defaults.env (stage416 z030); no silent 9999/z040.
# ################################
PPO_LOOK_DIR="${PPO_LOOK_DIR:-/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_look_bundle_stage416_m18000_z030}"
FORCE_SPAWN_JSON="${FORCE_SPAWN_JSON:-}"
# ################################
# VLN adapt (perf/correctness): host path is invisible in container.
# Remap /home/ubuntu/locomani/VLN_Mobilemanipulator → /workspace/VLN_Mobilemanipulator.
# Without this, force_spawn_json is silently ignored and find_adapted_start re-runs.
# ################################
if [[ -n "$FORCE_SPAWN_JSON" ]]; then
  FORCE_SPAWN_JSON="${FORCE_SPAWN_JSON/#\/home\/ubuntu\/locomani\/VLN_Mobilemanipulator//workspace/VLN_Mobilemanipulator}"
  # ################################
  # Hard-fail if remapped spawn is missing inside container (no silent adapt).
  # ################################
  if ! docker exec "$CONTAINER" bash -lc "test -f '$FORCE_SPAWN_JSON'"; then
    echo "ERROR: FORCE_SPAWN_JSON not found in container: $FORCE_SPAWN_JSON" >&2
    exit 3
  fi
  echo "FORCE_SPAWN_JSON OK → $FORCE_SPAWN_JSON"
fi
# ################################
PPO_RAISE_JSON="${PPO_RAISE_JSON:-/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage416_m18000_z030.json}"
EXEC_BACKEND="${EXEC_BACKEND:-ppo_chassis}"
PPO_CHASSIS_DIR="${PPO_CHASSIS_DIR:-/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_chassis_bundle_stage416_m18000_z030}"
SCALE_ARGS="--robot_scale $ROBOT_SCALE --camera_mode $CAMERA_MODE --look_backend $LOOK_BACKEND --exec_backend $EXEC_BACKEND"
if [[ -n "$FORCE_SPAWN_JSON" ]]; then
  SCALE_ARGS="$SCALE_ARGS --force_spawn_json '$FORCE_SPAWN_JSON'"
fi
if [[ -n "$PPO_RAISE_JSON" ]]; then
  SCALE_ARGS="$SCALE_ARGS --ppo_raise_json '$PPO_RAISE_JSON'"
fi
if [[ -n "$PPO_LOOK_DIR" ]]; then
  SCALE_ARGS="$SCALE_ARGS --ppo_look_dir '$PPO_LOOK_DIR'"
fi
if [[ -n "$PPO_CHASSIS_DIR" ]]; then
  SCALE_ARGS="$SCALE_ARGS --ppo_chassis_dir '$PPO_CHASSIS_DIR'"
fi

# ################################
# Formal MM: 474 explore + 26 init ≤ 500. Historical smoke used 20.
# ################################
# ################################
# Formal explore budget 374 (with 26 init lookaround ≤ 400 total).
# ################################
MAX_EXPLORE_ACTIONS="${MAX_EXPLORE_ACTIONS:-374}"
# ################################
# Reverse planning: default C (PPO Hybrid A*). Historical: A|B.
# ################################
REVERSE_PLANNING_MODE="${REVERSE_PLANNING_MODE:-C}"
SCALE_ARGS="$SCALE_ARGS --reverse_planning_mode $REVERSE_PLANNING_MODE"
# ################################
# VLN adapt: demo frame saves off by default when SKIP_DEMO=1 (not just ffmpeg).
# ################################
SKIP_DEMO="${SKIP_DEMO:-1}"
SAVE_DEMO_FRAMES="${SAVE_DEMO_FRAMES:-0}"
if [[ "$SKIP_DEMO" == "1" && -z "${SAVE_DEMO_FRAMES_SET:-}" ]]; then
  SAVE_DEMO_FRAMES="${SAVE_DEMO_FRAMES:-0}"
fi
SAVE_DETECTION_FRAMES="${SAVE_DETECTION_FRAMES:-0}"
# ################################
# VLN adapt: STOP evidence independent of SAVE_DEMO_FRAMES (formal still saves).
# ################################
SAVE_STOP_EVIDENCE="${SAVE_STOP_EVIDENCE:-1}"
# ################################
# VLN adapt (perf): per-step rgb_ee/depth_ee IO off by default; ROS publish unchanged.
# ################################
SAVE_STEP_FRAMES="${SAVE_STEP_FRAMES:-0}"
SAVE_INIT_DIAG="${SAVE_INIT_DIAG:-0}"
ENABLE_SEMANTIC_EVAL="${ENABLE_SEMANTIC_EVAL:-1}"
MM_VISIBLE_RATIO_MIN="${MM_VISIBLE_RATIO_MIN:-0.001}"
MM_DISTANCE_MAX_M="${MM_DISTANCE_MAX_M:-1.0}"
MM_CONFIRM_WINDOW="${MM_CONFIRM_WINDOW:-3}"
MM_CONFIRM_NEED="${MM_CONFIRM_NEED:-2}"
SCALE_ARGS="$SCALE_ARGS --save_demo_frames $SAVE_DEMO_FRAMES --save_stop_evidence $SAVE_STOP_EVIDENCE --save_detection_frames $SAVE_DETECTION_FRAMES --save_step_frames $SAVE_STEP_FRAMES --save_init_diag $SAVE_INIT_DIAG --enable_semantic_eval $ENABLE_SEMANTIC_EVAL --mm_visible_ratio_min $MM_VISIBLE_RATIO_MIN --mm_distance_max_m $MM_DISTANCE_MAX_M --mm_confirm_window $MM_CONFIRM_WINDOW --mm_confirm_need $MM_CONFIRM_NEED"
echo "[4/4] run real ApexNav episode → $OUT (robot_scale=$ROBOT_SCALE camera_mode=$CAMERA_MODE look_backend=$LOOK_BACKEND exec_backend=$EXEC_BACKEND max_steps=$MAX_STEPS max_explore=$MAX_EXPLORE_ACTIONS recovery=$BLOCKED_RECOVERY_MODE reverse=$REVERSE_PLANNING_MODE save_demo_frames=$SAVE_DEMO_FRAMES)"
# ################################
# Forward optional experimental chassis-look burst env (default none).
# ################################
LOOK_MODE="${CHASSIS_LOOK_MODE:-none}"
LOOK_PUBS="${CHASSIS_LOOK_EXTRA_PUBS:-40}"
LOOK_HZ="${CHASSIS_LOOK_EXTRA_HZ:-4}"
set +e
docker exec \
  -e ROS_MASTER_URI="http://127.0.0.1:${ROS_PORT}" \
  -e ROS_IP=127.0.0.1 \
  -e ROS_HOSTNAME=127.0.0.1 \
  -e CHASSIS_LOOK_MODE="$LOOK_MODE" \
  -e CHASSIS_LOOK_EXTRA_PUBS="$LOOK_PUBS" \
  -e CHASSIS_LOOK_EXTRA_HZ="$LOOK_HZ" \
  "$CONTAINER" bash -lc "$SRC_ROS; export PYTHONPATH=/workspace/VLN_Mobilemanipulator/adapters/habitat_rangercr10:\${PYTHONPATH}; python -m src.apexnav_real_episode --out_dir '$OUT_ROOT' --run_id '$RUN_ID' --max_steps $MAX_STEPS --max_explore_actions $MAX_EXPLORE_ACTIONS --blocked_recovery_mode $BLOCKED_RECOVERY_MODE --gpu $GPU --scene_filter '${SCENE_FILTER:-TEEsavR23oF}' --category_filter '${CATEGORY_FILTER:-chair}' --episode_id '${EPISODE_ID:-4}' --llm_answer_path $APEX/llm/answers/llm_answer_hm3d.txt --llm_response_path $APEX/llm/answers/llm_response_list.txt $SCALE_ARGS"
rc=$?
set -e

# stop ONLY our isolated ROS tree (do not touch host :11311 / vln-apexnav)
docker exec "$CONTAINER" bash -lc "$SRC_ROS; rosnode kill -a 2>/dev/null || true; kill \$(pgrep -f 'roscore -p ${ROS_PORT}') 2>/dev/null || true" || true

# ################################
# SKIP_DEMO=1：批评测跳过 ffmpeg，避免拖慢；代表性成功/失败再单独编码。
# ################################
SKIP_DEMO="${SKIP_DEMO:-0}"
if [[ "$SKIP_DEMO" != "1" ]] && docker exec "$CONTAINER" bash -lc "compgen -G '$OUT/demo/frame_*.png' >/dev/null"; then
  echo "[demo] encode apexnav_ranger_paper_demo.mp4"
  docker exec "$CONTAINER" bash -lc \
    "ffmpeg -y -framerate 2 -i '$OUT/demo/frame_%04d.png' -c:v libx264 -pix_fmt yuv420p -crf 23 \
     '$OUT/demo/apexnav_ranger_paper_demo.mp4' >/dev/null 2>&1; chown -R 1000:1000 '$OUT' || true" \
    || true
elif [[ "$SKIP_DEMO" == "1" ]]; then
  echo "[demo] SKIP_DEMO=1 — leave frames unencoded"
  docker exec "$CONTAINER" bash -lc "chown -R 1000:1000 '$OUT' || true" || true
fi
# ################################

SUM="$OUT/summary.json"
if [[ ! -f "$SUM" ]]; then
  echo "ERROR: missing summary (rc=$rc)" >&2
  exit "${rc:-1}"
fi
python3 - <<PY
import json,sys
s=json.load(open("$SUM"))
rc=int("$rc")
# Habitat close() may SIGABRT→134; accept task status from summary
task_ok = s.get("status")=="ok" and s.get("scripted_policy_used") is False
proc_note = "cleanup_abort_ok" if rc in (0,134) else f"rc={rc}"
print("task_status=", s.get("status"), "termination=", s.get("termination"),
      "n_steps=", s.get("n_steps"), "container_rc=", rc, "proc=", proc_note,
      "planner=", s.get("apexnav_planner"), "scripted=", s.get("scripted_policy_used"),
      "init=", s.get("n_init_lookaround_actions"), "explore=", s.get("n_explore_planner_actions"),
      "entered_explore=", s.get("entered_callActionPlanner"),
      "map=", (s.get("online_grid_map") or {}).get("has_data"),
      "adapted=", s.get("adapted_episode"))
# Minimum acceptance: real planner drove ≥2 steps OR planner_stop after ≥1
n=int(s.get("n_steps") or 0)
accept = task_ok and n >= 1 and s.get("seen_plan_actions", n) >= 1
sys.exit(0 if accept else 1)
PY
