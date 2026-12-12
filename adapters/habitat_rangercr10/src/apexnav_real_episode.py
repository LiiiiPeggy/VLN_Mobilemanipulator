"""Real ApexNav planner-driven ObjectNav attempt with Ranger+CR10 in Habitat.

Control mode: kinematic_state_set (constrained). Does NOT fall back to scripted_policy.
Does NOT modify baselines/ApexNav defaults.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
import time
import traceback
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

# ROS / ApexNav imports expected after sourcing noetic + ApexNav devel
import rospy
from geometry_msgs.msg import PoseStamped
from plan_env.msg import MultipleMasksWithConfidence
from std_msgs.msg import Bool, Float32MultiArray, Float64, Int32, Int32MultiArray

from .camera_modes import (
    CAMERA_MODE_FIXED_BASE,
    CAMERA_MODE_FIXED_BASE_GIMBAL,
    CAMERA_MODE_LEGACY_ARM_LOOK,
    activate_camera_mode,
    apply_gimbal_look,
    camera_mode_summary,
)
from .constants import (
    ARM_APEXNAV_INIT,
    ARM_DEFAULT,
    DEFAULT_OUT_DIR,
    DEFAULT_SCENE,
    LOCOMANIP_COMMIT,
    MODE_KINEMATIC,
    URDF_HABITAT,
)
from .coord_habitat_ros import hab_optical_rot_to_ros, hab_pos_to_ros
from .demo_compose import compose_frame
from .execution_collision import (
    EXECUTOR_VERSION,
    probe_arm_motion,
    probe_base_motion,
    report_initial_penetration,
)
from .initial_camera_pose import apply_and_record_initial_camera, verify_arm_config
from .kinematic_demo import DEFAULT_BASE_Y, RangerCr10KinematicEnv
from .map_listener import ApexNavMapListener
from .planner_first_call_diag import analyze_map_listener
# ################################
from . import reverse_planning as revplan
# ################################
from .pointcloud_dynamic import object_clouds_from_masks
# ################################
# VLN adapt: MM-SR observation metrics + online visual confirm.
# ################################
from .camera_model import pinhole_from_hfov
from .episode_loader import detect_label_for_category
from .mm_evaluator import evaluate_episode_mm, score_frame_gt
from .observation_metrics import METRIC_VERSION as MM_METRIC_VERSION
from .target_confirm import (  # noqa: E402
    TargetConfirmTracker,
    mask_bbox_xyxy,
    world_centroid_from_mask_depth,
)
# ################################
from .ppo_mujoco_raise import (
    LOOK_PITCH_STEP_RAD,
    apply_raise_to_habitat,
    habitat_tcp_and_camera_metrics,
    look_offset_rpy,
    replay_raise_on_habitat,
)
from .ros_dynamic_publisher import DynamicROSPublisher
from .spawn_utils import find_adapted_start
from .traj_utils import save_depth_mm

# ################################
# LOOK backends: gimbal (legacy ApexNav optical) | ppo_ee_rpy (trained teleop-PPO EE).
# ################################
LOOK_BACKEND_GIMBAL = "gimbal"
LOOK_BACKEND_PPO_EE_RPY = "ppo_ee_rpy"
LOOK_BACKENDS = (LOOK_BACKEND_GIMBAL, LOOK_BACKEND_PPO_EE_RPY)
# ################################
# Chassis exec: kinematic (legacy SE2 teleport) | ppo_chassis (MuJoCo unit-segment replay).
# ################################
EXEC_BACKEND_KINEMATIC = "kinematic"
EXEC_BACKEND_PPO_CHASSIS = "ppo_chassis"
EXEC_BACKENDS = (EXEC_BACKEND_KINEMATIC, EXEC_BACKEND_PPO_CHASSIS)
DEFAULT_PPO_CHASSIS_DIR = (
    "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_chassis_bundle_model9999"
)

# ApexNav exploration_fsm.cpp: 1 TURN_DOWN + 12 TURN_LEFT + 1 TURN_UP + 12 TURN_LEFT
APEXNAV_INIT_LOOKAROUND_ACTIONS = 26

# Mirror params.py without importing habitat_evaluation side effects
class HABITAT_STATE:
    READY = 0
    ACTION_EXEC = 1
    ACTION_FINISH = 2
    EPISODE_FINISH = 3


class ROS_STATE:
    INIT = 0
    WAIT_TRIGGER = 1
    PLAN_ACTION = 2
    WAIT_ACTION_FINISH = 3
    PUB_ACTION = 4
    FINISH = 5


class ACTION:
    STOP = 0
    MOVE_FORWARD = 1
    TURN_LEFT = 2
    TURN_RIGHT = 3
    TURN_DOWN = 4
    TURN_UP = 5
    # ################################
    # Adapter-only reverse (scheme B/C). Never published by ApexNav FSM.
    # ################################
    MOVE_BACKWARD = 6


ACTION_NAME = {
    0: "STOP",
    1: "MOVE_FORWARD",
    2: "TURN_LEFT",
    3: "TURN_RIGHT",
    4: "TURN_DOWN",
    5: "TURN_UP",
    6: "MOVE_BACKWARD",
}

FORWARD_M = 0.25
TURN_RAD = math.radians(30)
LOOK_PITCH_RAD = math.pi / 6.0  # original ApexNav ±30°
DEPTH_MIN, DEPTH_MAX = 0.0, 5.0


def _pub_int(pub, v: int) -> None:
    m = Int32()
    m.data = int(v)
    pub.publish(m)


def _pub_f64(pub, v: float) -> None:
    m = Float64()
    m.data = float(v)
    pub.publish(m)


def _goals_for_episode(data: dict, ep: dict, same_floor_tol: float = 1.2) -> List[dict]:
    """HM3D-v2 stores goals in goals_by_category, not episode.goals.

    Prefer same-floor goals vs start_position[1] (ApexNav skips cross-floor).
    """
    goals = list(ep.get("goals") or [])
    if not goals:
        gbc = data.get("goals_by_category") or {}
        scene_id = Path(ep.get("scene_id", "")).name  # TEEsavR23oF.basis.glb
        cat = ep.get("object_category", "")
        key = f"{scene_id}_{cat}"
        goals = list(gbc.get(key) or [])
        if not goals:
            stem = scene_id.replace(".basis.glb", "").replace(".glb", "")
            for k, v in gbc.items():
                if stem in k and k.endswith(f"_{cat}") and v:
                    goals = list(v)
                    break
    sy = float(ep.get("start_position", [0, 0, 0])[1])
    same = [g for g in goals if abs(float(g.get("position", [0, 0, 0])[1]) - sy) <= same_floor_tol]
    return same if same else goals


def load_episode(
    dataset_root: Path,
    scene_filter: Optional[str] = None,
    category_filter: Optional[str] = None,
    episode_id: Optional[str] = None,
) -> dict:
    """Load one ObjectNav-HM3D-v2 val episode (content json)."""
    content = dataset_root / "val" / "content"
    files = sorted(content.glob("*.json.gz"))
    if not files:
        raise FileNotFoundError(f"no episodes under {content}")
    for fp in files:
        with gzip.open(fp, "rt") as f:
            data = json.load(f)
        eps = data.get("episodes", [])
        if not eps:
            continue
        for ep in eps:
            sid = ep.get("scene_id", "")
            if scene_filter and scene_filter not in sid:
                continue
            if category_filter and ep.get("object_category") != category_filter:
                continue
            # ################################
            # Optional explicit episode_id (string compare) for open-floor starts.
            # ################################
            if episode_id is not None and str(ep.get("episode_id")) != str(episode_id):
                continue
            goals = _goals_for_episode(data, ep)
            if not goals:
                continue
            return {
                "file": str(fp),
                "episode_id": ep.get("episode_id"),
                "scene_id": sid,
                "object_category": ep.get("object_category"),
                "start_position": ep.get("start_position"),
                "start_rotation": ep.get("start_rotation"),
                "goals": goals,
            }
    raise FileNotFoundError(
        f"no episode matched scene_filter={scene_filter!r} "
        f"category={category_filter!r} episode_id={episode_id!r}"
    )


def scene_glb_from_episode(scene_id: str, hm3d_root: Path) -> str:
    """Resolve ObjectNav scene_id to an absolute .basis.glb under shared HM3D."""
    sid = Path(scene_id)
    candidates = [
        hm3d_root / sid.name,
        hm3d_root / sid.parent.name / sid.name if sid.parent != Path(".") else None,
        Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets") / scene_id,
        Path("/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d")
        / scene_id.replace("hm3d_v0.2/", ""),
    ]
    stem = sid.name.replace(".basis.glb", "").replace(".glb", "")
    matches = list(Path(hm3d_root).glob(f"**/{stem}.basis.glb"))
    candidates.extend(matches)
    for c in candidates:
        if c is not None and Path(c).is_file():
            return str(c)
    raise FileNotFoundError(f"cannot resolve scene glb for {scene_id}")


def load_detector_cfg():
    """Reuse ApexNav hydra detector config without changing baseline defaults on disk."""
    try:
        from hydra import compose, initialize_config_dir
        from hydra.core.global_hydra import GlobalHydra

        cfg_dir = "/workspace/VLN_Mobilemanipulator/baselines/ApexNav/config"
        if not Path(cfg_dir).is_dir():
            cfg_dir = str(
                Path(__file__).resolve().parents[3] / "baselines/ApexNav/config"
            )
        GlobalHydra.instance().clear()
        with initialize_config_dir(config_dir=cfg_dir, version_base=None):
            cfg = compose(config_name="habitat_eval_hm3dv2")
        return cfg.detector
    except Exception as e:
        # Minimal structural fallback matching get_object attribute access
        class _Y:
            agnostic_nms = True
            confidence_threshold_yolo = 0.4
            iou_threshold_yolo = 0.5

        class _G:
            confidence_threshold_dino = 0.35
            text_threshold = 0.25

        class _D:
            yolo = _Y()
            groundingDINO = _G()

        _D._load_error = str(e)  # type: ignore
        return _D()


def hab_quat_yaw(rotation_xyzw_or_wxyz) -> float:
    """Episode start_rotation is typically habitat quaternion [x,y,z,w] or list."""
    q = np.asarray(rotation_xyzw_or_wxyz, dtype=np.float64).reshape(-1)
    if q.shape[0] != 4:
        return 0.0
    # Habitat uses xyzw in many datasets
    x, y, z, w = q
    # yaw about Y
    return float(math.atan2(2 * (w * y + x * z), 1 - 2 * (y * y + z * z)))


def _horizontal_goal_distance(xyz: np.ndarray, positions: List) -> float:
    """Min horizontal (xz) distance from a Habitat xyz to a list of positions."""
    best = 1e9
    for p in positions:
        if p is None or len(p) < 3:
            continue
        d = math.hypot(float(xyz[0]) - float(p[0]), float(xyz[2]) - float(p[2]))
        best = min(best, d)
    return best


def _euclidean_3d_goal_distance(xyz: np.ndarray, positions: List) -> float:
    """Min Euclidean 3D distance from a Habitat xyz to a list of positions."""
    best = 1e9
    for p in positions:
        if p is None or len(p) < 3:
            continue
        dx = float(xyz[0]) - float(p[0])
        dy = float(xyz[1]) - float(p[1])
        dz = float(xyz[2]) - float(p[2])
        best = min(best, math.sqrt(dx * dx + dy * dy + dz * dz))
    return best


def goal_object_center_distance(xyz: np.ndarray, goals: List[dict]) -> float:
    """Eval-only diagnostic: horizontal distance to object-center positions."""
    return _horizontal_goal_distance(
        xyz, [g.get("position") for g in goals if isinstance(g, dict)]
    )


def goal_viewpoint_positions(goals: List[dict]) -> List:
    """Collect ObjectNav goal view_points agent positions (Habitat DistanceToGoal)."""
    pts = []
    for g in goals:
        if not isinstance(g, dict):
            continue
        for vp in g.get("view_points") or []:
            p = None
            if isinstance(vp, dict):
                p = (vp.get("agent_state") or {}).get("position") or vp.get("position")
            elif isinstance(vp, (list, tuple)) and vp:
                # rare alternate encodings: (position, rotation) or bare xyz
                if isinstance(vp[0], (list, tuple)) and len(vp[0]) >= 3:
                    p = vp[0]
                elif len(vp) >= 3 and not isinstance(vp[0], (list, tuple, dict)):
                    p = vp
            if p is not None:
                pts.append(p)
    return pts


# ################################
# Ranger eval distance (default): camera optical → nearest VIEW_POINT, 3D.
# Official Habitat ObjectNav still uses agent→VIEW_POINTS (usually geodesic /
# planar); we keep chassis-horizontal as a diagnostic only.
# Eval-only; never fed to planner / object selection / STOP.
# Modes:
#   CAMERA_VIEW_POINTS_3D — primary (camera xyz ↔ nearest view_point, 3D)
#   CHASSIS_VIEW_POINTS_HORIZONTAL — legacy diagnostic (base xz ↔ view_points)
#   POINT — object-center horizontal diagnostic
# ################################
DIST_CAMERA_VIEW_POINTS_3D = "CAMERA_VIEW_POINTS_3D"
DIST_CHASSIS_VIEW_POINTS_HORIZONTAL = "CHASSIS_VIEW_POINTS_HORIZONTAL"
DIST_POINT = "POINT"


def goal_distance(
    query_xyz: np.ndarray,
    goals: List[dict],
    *,
    distance_to: str = DIST_CAMERA_VIEW_POINTS_3D,
) -> float:
    """Eval-only goal distance. Default = camera→nearest VIEW_POINT (3D)."""
    # ################################
    # CAMERA_VIEW_POINTS_3D (default): 3D Euclidean, query=camera optical.
    # "VIEW_POINTS" kept as alias → same 3D path (callers must pass camera xyz).
    # CHASSIS_VIEW_POINTS_HORIZONTAL: legacy base xz diagnostic.
    # ################################
    if distance_to in (DIST_CAMERA_VIEW_POINTS_3D, "VIEW_POINTS"):
        vps = goal_viewpoint_positions(goals)
        if vps:
            return _euclidean_3d_goal_distance(query_xyz, vps)
        distance_to = DIST_POINT
    if distance_to == DIST_CHASSIS_VIEW_POINTS_HORIZONTAL:
        vps = goal_viewpoint_positions(goals)
        if vps:
            return _horizontal_goal_distance(query_xyz, vps)
        distance_to = DIST_POINT
    if distance_to == DIST_POINT:
        return goal_object_center_distance(query_xyz, goals)
    raise ValueError(f"Unsupported distance_to={distance_to!r}")
# ################################


class ApexNavRangerBridge:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.run_id = args.run_id or time.strftime("%Y%m%d_%H%M%S")
        self.out = Path(args.out_dir) / self.run_id
        self.out.mkdir(parents=True, exist_ok=True)
        for sub in ("rgb_ee", "depth_ee", "third", "detections", "maps", "demo"):
            (self.out / sub).mkdir(exist_ok=True)
        # ################################
        # VLN adapt (perf): gate per-step rgb/depth disk IO (ROS publish always on).
        # ################################
        self._save_step_frames = bool(int(getattr(args, "save_step_frames", 0)))
        # ################################

        self.global_action: Optional[int] = None
        self.ros_state = ROS_STATE.INIT
        self.final_state = None
        self.expl_result = None
        # ################################
        # VLN adapt: latest ObjectMap reliable target (/object/reliable_target).
        # Layout: [id, conf, obs_n, reliable, avg_x, avg_y, best_label, stamp]
        # ################################
        self._objectmap_reliable: Optional[bool] = None
        self._objectmap_cluster_id: Optional[int] = None
        self._objectmap_fused_conf: Optional[float] = None
        self._objectmap_obs_n: Optional[int] = None
        self._objectmap_world_xy: Optional[List[float]] = None
        self._objectmap_stamp: Optional[float] = None
        # ################################
        self.last_action_stamp = 0.0
        self.seen_action_ids = 0

        self.env: Optional[RangerCr10KinematicEnv] = None
        self.ros_pub: Optional[DynamicROSPublisher] = None
        self.map_listener: Optional[ApexNavMapListener] = None
        self.traj_ros: List[Tuple[float, float]] = []
        # ################################
        # Latest native A* selected_path (ROS XY) for demo map overlay.
        # ################################
        self.plan_ros: List[Tuple[float, float]] = []
        # ################################
        # VLN adapt: latest NavigationGoal (for demo yaw arrow + ROS publish).
        # ################################
        self._nav_goal: Optional[Any] = None
        self._nav_goal_pub = None
        self._last_nav_pose_errors: Optional[Dict[str, Any]] = None
        self.n_init_actions = 0
        self.n_explore_actions = 0
        self.spawn_info: Optional[dict] = None
        self.log: List[dict] = []
        self.termination = "not_finished"
        self.planner_alive = False
        # ################################
        # Habitat navigable floor Y → ROS Z = AGL for ApexNav height filter.
        # ################################
        self.floor_y = 0.0
        self._first_plan_diag_done = False
        # ################################
        # Precomputed teleop-PPO LOOK joint targets (Habitat sync only).
        # Keys: look_up / look_down / look_level → arm_q list[6].
        # ################################
        self._ppo_look_targets: Dict[str, List[float]] = {}
        # ################################
        # Default LOOK backend is ppo_ee_rpy (trained EE pitch).
        # ################################
        self._look_backend = str(
            getattr(args, "look_backend", LOOK_BACKEND_PPO_EE_RPY) or LOOK_BACKEND_PPO_EE_RPY
        )
        # ################################
        # Chassis low-level: default ppo_chassis (trained vel_cmd unit segments).
        # ################################
        self._exec_backend = str(
            getattr(args, "exec_backend", EXEC_BACKEND_PPO_CHASSIS) or EXEC_BACKEND_PPO_CHASSIS
        )
        self._ppo_chassis_segments: Dict[str, dict] = {}
        self.first_plan_diag: Optional[dict] = None
        # ################################
        # VLN adapt: bounded exec failure feedback (no native ApexNav blocked topic).
        # Consecutive identical fully-blocked base actions → force LOOK / opposite
        # turn so planner gets a new observation. Extra recovery counts as this step.
        # ################################
        self._consec_blocked_same = 0
        self._last_blocked_action: Optional[int] = None
        self.n_blocked_recovery = 0
        # ################################
        # VLN adapt: escalate chassis recovery after repeated turn blocks (B V2).
        # Mode selected by --blocked_recovery_mode {legacy,v2}.
        # 0 → opposite turn; 1 → forced MOVE_FORWARD (gimbal look cannot yaw).
        # ################################
        self._turn_recovery_stage = 0
        self.sum_moved_m = 0.0
        self.sum_abs_yaw_delta = 0.0
        self.n_blocked_exec = 0
        self.n_truncated_exec = 0
        # ################################
        # Reverse planning: default C (PPO Hybrid A*). Historical A|B via CLI/env.
        # ################################
        _rpm = str(
            getattr(args, "reverse_planning_mode", revplan.MODE_C) or revplan.MODE_C
        ).upper()
        if _rpm not in revplan.MODES:
            _rpm = revplan.MODE_C
        self._rev_state = revplan.ReversePlannerState(mode=_rpm)
        self._blocked_turn_streak = 0
        self._last_path_geom: Dict[str, Any] = {}
        self._last_rev_decision: Optional[Dict[str, Any]] = None

    def _callbacks(self):
        def on_action(msg):
            self.global_action = int(msg.data)
            self.last_action_stamp = time.time()
            self.seen_action_ids += 1

        def on_state(msg):
            self.ros_state = int(msg.data)

        def on_final(msg):
            self.final_state = int(msg.data)

        def on_expl(msg):
            self.expl_result = int(msg.data)

        # ################################
        # VLN adapt: ObjectMap reliable target for STOP (native fusion, not Python).
        # ################################
        def on_reliable_target(msg):
            # ################################
            # Layout: [id, conf, obs_n, reliable_flag, avg_x, avg_y, best_label, stamp]
            # reliable_flag: 1=reliable, -1=pending (tracked not confident), 0=unavailable
            # ################################
            data = list(msg.data) if msg.data is not None else []
            if len(data) < 4:
                return
            cid = int(round(float(data[0])))
            self._objectmap_cluster_id = cid if cid >= 0 else None
            self._objectmap_fused_conf = float(data[1])
            self._objectmap_obs_n = int(round(float(data[2])))
            flag = float(data[3])
            if flag >= 0.5:
                self._objectmap_reliable = True
            elif flag <= -0.5:
                # Pending ObjectMap cluster — not an explicit false judgment.
                self._objectmap_reliable = None
            else:
                self._objectmap_reliable = False
            if len(data) >= 6:
                self._objectmap_world_xy = [float(data[4]), float(data[5])]
            if len(data) >= 8:
                self._objectmap_stamp = float(data[7])
            # ################################

        # ################################
        rospy.Subscriber("/habitat/plan_action", Int32, on_action, queue_size=1, buff_size=2**20)
        rospy.Subscriber("/ros/state", Int32, on_state, queue_size=10)
        rospy.Subscriber("/ros/expl_state", Int32, on_final, queue_size=10)
        rospy.Subscriber("/ros/expl_result", Int32, on_expl, queue_size=10)
        rospy.Subscriber(
            "/object/reliable_target", Float32MultiArray, on_reliable_target, queue_size=10
        )

    def _require_planner(self) -> None:
        import subprocess

        master = rospy.get_master()
        try:
            # XML-RPC getSystemState: [pubs, subs, services]
            _code, _msg, state = master.getSystemState()
            nodes = set()
            for group in state:
                for _topic, node_list in group:
                    nodes.update(node_list)
        except Exception:
            nodes = set()
        r = subprocess.run(
            [
                "bash",
                "-lc",
                "source /opt/ros/noetic/setup.bash; "
                "export ROS_MASTER_URI=${ROS_MASTER_URI:-http://127.0.0.1:11312}; "
                "rosnode list",
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "ROS_MASTER_URI": os.environ.get("ROS_MASTER_URI", "http://127.0.0.1:11312")},
        )
        nodes.update(x for x in r.stdout.split() if x.startswith("/"))
        if "/exploration_node" not in nodes:
            raise RuntimeError(
                "REAL_PLANNER_MISSING: /exploration_node not in rosnode list "
                f"(have={sorted(nodes)[:20]}). "
                "Start ApexNav exploration.launch before this episode. "
                "Will NOT fall back to scripted_policy."
            )
        self.planner_alive = True

    # ################################
    # VLN adapt: GT semantic-id set for offline MM-SR (never used online).
    # ################################
    def _collect_gt_semantic_ids(self, category: str) -> List[int]:
        # ################################
        # VLN adapt: prefer ObjectNav goal object_id → semantic_id, then name match.
        # formal600 plant/tv often failed name-only match → empty IDs → false MM fail.
        # ################################
        try:
            from experiments.tabletop_views.category_rules import classify_label  # type: ignore
        except Exception:
            classify_label = None  # type: ignore
        ids: List[int] = []
        unmatched_names: List[str] = []
        try:
            assert self.env is not None
            scene = self.env.sim.semantic_scene
            want = str(category).strip().lower()
            # Goal object_id (HM3D ObjectNav) → match scene object id / semantic_id.
            goal_oids: List[int] = []
            for g in list(getattr(self, "_episode_goals", None) or []):
                if not isinstance(g, dict):
                    continue
                for key in ("object_id", "object_name_id", "semantic_id"):
                    if g.get(key) is None:
                        continue
                    try:
                        goal_oids.append(int(g[key]))
                    except Exception:
                        pass
            goal_oids = sorted(set(goal_oids))
            by_id = {}
            for obj in scene.objects:
                if obj is None:
                    continue
                try:
                    sid = int(obj.semantic_id)
                except Exception:
                    continue
                by_id[sid] = obj
                try:
                    oid = int(getattr(obj, "id", -1))
                except Exception:
                    oid = -1
                if oid >= 0:
                    by_id[oid] = obj
            for oid in goal_oids:
                obj = by_id.get(int(oid))
                if obj is None:
                    # Some HM3D exports use object_id as semantic_id directly.
                    ids.append(int(oid))
                    continue
                try:
                    ids.append(int(obj.semantic_id))
                except Exception:
                    ids.append(int(oid))
            # Name / alias fallback (also when goals missing).
            large_aliases = {
                "chair": ("chair",),
                "bed": ("bed",),
                "sofa": ("sofa", "couch"),
                "plant": (
                    "plant",
                    "potted plant",
                    "houseplant",
                    "house plant",
                    "flower",
                    "flowerpot",
                    "flower pot",
                    "flower vase",
                    "vase",
                    "pottedplant",
                ),
                "toilet": ("toilet",),
                "tv_monitor": (
                    "tv",
                    "television",
                    "monitor",
                    "tv_monitor",
                    "tv monitor",
                    "screen",
                ),
            }
            if not ids:
                for obj in scene.objects:
                    if obj is None:
                        continue
                    name = ""
                    try:
                        name = obj.category.name() if obj.category is not None else ""
                    except Exception:
                        name = str(getattr(obj, "id", "") or "")
                    canon = None
                    if classify_label is not None:
                        try:
                            canon = classify_label(name)
                        except Exception:
                            canon = None
                    ok = False
                    if canon is not None and str(canon).strip().lower() == want:
                        ok = True
                    elif want in large_aliases:
                        nl = str(name).strip().lower()
                        ok = any(a in nl for a in large_aliases[want])
                    if ok:
                        ids.append(int(obj.semantic_id))
                    elif name:
                        unmatched_names.append(str(name))
            if not ids and unmatched_names:
                (self.out / "gt_semantic_unmatched_names.txt").write_text(
                    "\n".join(sorted(set(unmatched_names))[:200]) + "\n"
                )
            (self.out / "gt_semantic_ids.json").write_text(
                json.dumps(
                    {
                        "category": want,
                        "goal_object_ids": goal_oids,
                        "semantic_ids": sorted(set(ids)),
                        "n_unmatched_names": len(set(unmatched_names)),
                    },
                    indent=2,
                )
                + "\n"
            )
        except Exception:
            (self.out / "gt_semantic_id_error.txt").write_text(traceback.format_exc())
        return sorted(set(ids))
        # ################################

    def _save_stop_evidence(
        self,
        *,
        step: int,
        rgb,
        depth,
        rgb_vis,
        masks,
        label_list,
        score_list,
        br=None,
        meta=None,
        label: str = "",
        cosine: float = -1.0,
        action_name: str = "STOP",
        phase: str = "",
    ) -> None:
        # ################################
        # VLN adapt: freeze STOP evidence at the true stop pose (no remotion).
        # Writes evidence/EVIDENCE_DONE after successful IO.
        # ################################
        ev = self.out / "evidence"
        ev.mkdir(parents=True, exist_ok=True)
        try:
            Image.fromarray(np.asarray(rgb)[..., :3]).save(ev / "stop_rgb.png")
            Image.fromarray(np.asarray(rgb_vis)[..., :3]).save(ev / "stop_rgb_vis.png")
            save_depth_mm(ev / "stop_depth_mm.png", depth)
            if masks:
                from .observation_metrics import best_primary_mask

                m, _, _ = best_primary_mask(list(masks), list(label_list), list(score_list))
                if m is not None:
                    np.save(ev / "stop_pred_mask.npy", np.asarray(m).astype(np.uint8))
            if getattr(self, "_latest_gt_frame", None) is not None:
                (ev / "stop_gt_score.json").write_text(
                    json.dumps(self._latest_gt_frame, indent=2, default=str) + "\n"
                )
            ee = self.env.observe_ee_only() if self.env is not None else {}
            if ee.get("ee_semantic") is not None:
                np.save(ev / "stop_ee_semantic.npy", np.asarray(ee["ee_semantic"]))
                # ################################
                # VLN adapt: always materialize stop_gt_score.json when semantic
                # exists. Empty ID set → observation_ok=false (scorable fail),
                # never leave mm_eval as evidence_missing.
                # ################################
                if getattr(self, "_stop_frame_gt", None) is None and ee.get("ee_depth") is not None:
                    try:
                        ids = list(getattr(self, "_gt_semantic_ids", None) or [])
                        if not ids:
                            cat = str(
                                getattr(self, "_hm3d_object_category", None)
                                or getattr(self, "_object_category", None)
                                or ""
                            )
                            if cat:
                                ids = self._collect_gt_semantic_ids(cat)
                                self._gt_semantic_ids = ids
                        _d = np.asarray(ee.get("ee_depth", depth))
                        _h, _w = _d.shape[:2]
                        _K = pinhole_from_hfov(_w, _h, 79.0)
                        if ids:
                            gt_sc = score_frame_gt(
                                ee["ee_semantic"],
                                _d,
                                list(ids),
                                intrinsics=_K,
                                visible_ratio_min=0.001,
                                distance_max_m=1.0,
                            )
                        else:
                            gt_sc = {
                                "metric_version": MM_METRIC_VERSION,
                                "observation_ok": False,
                                "best_instance": None,
                                "per_instance": [],
                                "n_visible_instances": 0,
                                "reason": "no_gt_semantic_ids_for_category",
                            }
                        self._stop_frame_gt = gt_sc
                        self._latest_gt_frame = {"step": step, "score": gt_sc}
                        (ev / "stop_gt_score.json").write_text(
                            json.dumps(self._latest_gt_frame, indent=2, default=str)
                            + "\n"
                        )
                    except Exception:
                        (ev / "stop_gt_rescore_error.txt").write_text(
                            traceback.format_exc()
                        )
                        # Still mark a failed GT frame so evaluator can score.
                        gt_sc = {
                            "metric_version": MM_METRIC_VERSION,
                            "observation_ok": False,
                            "reason": "gt_rescore_exception",
                        }
                        self._stop_frame_gt = gt_sc
                        (ev / "stop_gt_score.json").write_text(
                            json.dumps({"step": step, "score": gt_sc}, indent=2)
                            + "\n"
                        )
            third = None
            map_rgb = np.full((240, 320, 3), 255, dtype=np.uint8)
            try:
                if self.env is not None:
                    third = self.env.observe_third_only()
                    Image.fromarray(third[..., :3]).save(ev / "stop_third.png")
            except Exception as e:
                (ev / "stop_third_error.txt").write_text(traceback.format_exc())
                third = np.zeros((720, 1280, 3), dtype=np.uint8)
            try:
                if self.map_listener is not None and br is not None:
                    yaw_ros = float(
                        (meta or {}).get("base_yaw_ros", self.env.base_yaw)
                    )
                    plan_xy = self._refresh_astar_plan_ros()
                    gyaw = None
                    if self._nav_goal is not None:
                        gyaw = getattr(self._nav_goal, "yaw_ros", None)
                    map_rgb = self.map_listener.render_panel(
                        size=(320, 240),
                        robot_xy=(float(br[0]), float(br[1])),
                        robot_yaw=yaw_ros,
                        traj_xy=list(self.traj_ros),
                        plan_xy=list(plan_xy),
                        goal_yaw_ros=gyaw,
                        target_label=str(label),
                        value_score=float(cosine) if cosine >= 0.0 else None,
                        show_legend=True,
                    )
                    Image.fromarray(map_rgb).save(ev / "stop_map.png")
            except Exception:
                (ev / "stop_map_error.txt").write_text(traceback.format_exc())
            try:
                # ################################
                # VLN adapt: STOP evidence HUD includes last SE2 pose errors.
                # ################################
                _pe = getattr(self, "_last_nav_pose_errors", None) or {}
                _extra = ""
                if _pe:
                    _extra = (
                        f"pos_err={_pe.get('position_error_m')}m "
                        f"yaw_err={_pe.get('yaw_error_deg')}deg "
                        f"pos_ok={_pe.get('position_reached')} "
                        f"yaw_ok={_pe.get('orientation_reached')} "
                        f"obs_ok={_pe.get('observation_pose_reached')}"
                    )
                demo = compose_frame(
                    third[..., :3]
                    if third is not None
                    else np.zeros((720, 1280, 3), dtype=np.uint8),
                    np.asarray(rgb_vis)[..., :3],
                    map_rgb,
                    goal=str(label),
                    step=step,
                    action=str(action_name),
                    phase=str(phase),
                    control_mode=MODE_KINEMATIC,
                    status=str(self.termination),
                    extra_banner=_extra,
                )
                Image.fromarray(demo).save(ev / "stop_compose.png")
                (self.out / "demo").mkdir(parents=True, exist_ok=True)
                Image.fromarray(demo).save(self.out / "demo" / "last_compose.png")
            except Exception:
                (ev / "stop_compose_error.txt").write_text(traceback.format_exc())
            (ev / "stop_meta.json").write_text(
                json.dumps(
                    {
                        "step": step,
                        "termination": self.termination,
                        "online_confirmed": bool(
                            getattr(self, "_online_confirmed", False)
                        ),
                        "pred_metrics": getattr(self, "_last_pred_metrics", None),
                        "metric_version": MM_METRIC_VERSION,
                        "base": {
                            "x": float(self.env.base_xyz[0]) if self.env else None,
                            "y": float(self.env.base_xyz[1]) if self.env else None,
                            "z": float(self.env.base_xyz[2]) if self.env else None,
                            "yaw": float(self.env.base_yaw) if self.env else None,
                        },
                        "arm": self.env.arm_q.tolist() if self.env else None,
                    },
                    indent=2,
                )
                + "\n"
            )
            (ev / "EVIDENCE_DONE").write_text("ok\n")
        except Exception:
            (ev / "save_error.txt").write_text(traceback.format_exc())

    def _refresh_astar_plan_ros(self) -> List[Tuple[float, float]]:
        """Read latest native A* selected_path from plan_diag jsonl (ROS planar)."""
        # ################################
        # C++ ExplorationManager flushPlanDiag → native_diag/native_plan_diag.jsonl
        # Demo overlay (purple path + red goal at path tail). Requires
        # plan_diag_enable=true (default). Hold last non-empty path so the
        # map panel does not blank between plan flushes.
        # ################################
        path = self.out / "native_diag" / "native_plan_diag.jsonl"
        if not path.is_file():
            return list(self.plan_ros)
        last = None
        try:
            for line in path.read_text().splitlines():
                line = line.strip()
                if line:
                    last = json.loads(line)
        except Exception:
            return list(self.plan_ros)
        if not last:
            return list(self.plan_ros)
        pts = last.get("selected_path") or []
        out: List[Tuple[float, float]] = []
        for p in pts:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append((float(p[0]), float(p[1])))
        if len(out) >= 2:
            self.plan_ros = out
        return list(self.plan_ros)

    def _publish_obs_bundle(
        self, rgb, depth, step_i: int, *, save_frames: Optional[bool] = None
    ) -> dict:
        assert self.env and self.ros_pub
        # ################################
        # camera_world_matrix = URDF optical. Habitat RGB-D render uses optical@Rx(π)
        # inside observe_ee_only; ROS sensor_pose / map_ros need OPTICAL (not render).
        # ################################
        cam_T = self.env.camera_world_matrix()
        meta = self.ros_pub.publish(
            rgb=rgb[..., :3],
            depth_m=depth,
            base_pos_hab=self.env.base_xyz,
            base_yaw_hab=self.env.base_yaw,
            camera_T_hab=cam_T,
            raw_camera_T_hab=cam_T,
        )
        # ################################
        # VLN adapt (perf): ROS publish ≠ disk IO. Formal SAVE_STEP_FRAMES=0 skips
        # per-step rgb_ee/depth_ee; STOP evidence still saved separately.
        # ################################
        do_save = (
            bool(self._save_step_frames)
            if save_frames is None
            else bool(save_frames)
        )
        if do_save:
            Image.fromarray(rgb[..., :3]).save(
                self.out / "rgb_ee" / f"frame_{step_i:04d}.png"
            )
            save_depth_mm(self.out / "depth_ee" / f"frame_{step_i:04d}.png", depth)
            # ################################
            # Depth validity dumps at lookaround checkpoints (radial-artifact audit).
            # ################################
            if step_i in (0, 8, 17, 25) or step_i in (1, 9, 18, 26):
                try:
                    from .depth_validity import prepare_depth_for_apexnav

                    prep, st = prepare_depth_for_apexnav(
                        depth,
                        env=self.env,
                        camera_T_hab=cam_T,
                        robot_scale=float(self.env.robot_scale),
                        camera_frame="optical",
                    )
                    ddir = self.out / "depth_validity"
                    ddir.mkdir(exist_ok=True)
                    np.save(
                        ddir / f"raw_m_{step_i:04d}.npy",
                        np.asarray(depth, dtype=np.float32),
                    )
                    np.save(ddir / f"prep_m_{step_i:04d}.npy", prep)
                    (ddir / f"stats_{step_i:04d}.json").write_text(
                        json.dumps(st, indent=2)
                    )
                except Exception:
                    (self.out / "depth_validity_error.txt").write_text(
                        traceback.format_exc()
                    )
        # ################################
        return meta

    def _habitat_pose_from_body_delta(
        self, x: float, z: float, yaw: float, d_forward: float, d_left: float, d_yaw: float
    ) -> Tuple[float, float, float]:
        """Apply MuJoCo body-frame chassis delta in Habitat SE2 (Y-up)."""
        # ################################
        # Hab forward=(sin,cos), left=(-cos,sin); see ppo_mujoco_raise frame note.
        # ################################
        nx = float(x + d_forward * math.sin(yaw) - d_left * math.cos(yaw))
        nz = float(z + d_forward * math.cos(yaw) + d_left * math.sin(yaw))
        nyaw = float(yaw + d_yaw)
        return nx, nz, nyaw

    def _apply_ppo_chassis_segment(self, seg_name: str, action_hint: str) -> Dict[str, Any]:
        """Replay precomputed PPO chassis ΔSE2 with Habitat collision probe."""
        assert self.env
        x, y, z = map(float, self.env.base_xyz)
        yaw = float(self.env.base_yaw)
        seg = self._ppo_chassis_segments.get(seg_name) or {}
        delta = seg.get("delta_final") or {}
        if not delta:
            # ################################
            # Missing segment → caller falls back to kinematic constants.
            # ################################
            return {"ok": False, "missing_segment": True, "seg_name": seg_name}

        df = float(delta.get("d_forward", 0.0))
        dl = float(delta.get("d_left", 0.0))
        dy = float(delta.get("d_yaw", 0.0))
        nx, nz, nyaw = self._habitat_pose_from_body_delta(x, z, yaw, df, dl, dy)
        res = probe_base_motion(self.env, nx, nz, nyaw, action_hint=action_hint)
        res["exec_backend"] = EXEC_BACKEND_PPO_CHASSIS
        res["ppo_chassis_segment"] = seg_name
        res["ppo_delta"] = {"d_forward": df, "d_left": dl, "d_yaw": dy}
        # ################################
        # Sync arm/wheel joints from PPO segment when motion committed.
        # ################################
        if res.get("executed"):
            aq = seg.get("arm_q_final")
            if aq and len(aq) == 6:
                try:
                    self.env.set_arm_joints([float(v) for v in aq])
                except Exception:
                    pass
            sq = seg.get("steer_q_final")
            wq = seg.get("wheel_q_final")
            if sq and len(sq) == 4:
                self.env.steer_q = np.array(sq, dtype=np.float64)
            if wq and len(wq) == 4:
                self.env.wheel_q = np.array(wq, dtype=np.float64)
            try:
                self.env._apply_state()
            except Exception:
                pass
        return res

    def _execute_action(self, action: int) -> dict:
        """Kinematic / PPO-chassis execution: probe/commit collision gate + LOOK."""
        assert self.env
        before = {
            "base": self.env.base_xyz.copy(),
            "yaw": float(self.env.base_yaw),
            "arm": self.env.arm_q.copy(),
            "forward": self.env.camera_forward_hab(),
            "cam_mode": getattr(self.env, "camera_mode", CAMERA_MODE_LEGACY_ARM_LOOK),
            "gimbal_pitch": float(getattr(self.env, "gimbal_pitch", 0.0)),
        }
        info: Dict[str, Any] = {
            "raw_action": int(action),
            "requested_action": ACTION_NAME.get(int(action), str(action)),
            "action_name": ACTION_NAME.get(int(action), str(action)),
            "look_equivalence": "base_discrete",
            "exec_backend": self._exec_backend,
            "executed": False,
            "blocked": False,
            "truncated": False,
            "pitch_delta_rad": None,
            "executor_version": EXECUTOR_VERSION,
            "camera_mode": before["cam_mode"],
            "robot_scale": float(self.env.robot_scale),
            "scale_tag": getattr(self.env, "scale_tag", None),
        }
        x, y, z = self.env.base_xyz
        yaw = self.env.base_yaw

        if action == ACTION.STOP:
            info["executed"] = True
            info["actual_action"] = "STOP"
            return info

        # ################################
        # Base SE(2): PPO chassis unit-segment replay or kinematic constants.
        # ################################
        def _pack_base_res(res: dict, name: str) -> None:
            info.update(
                {
                    "executed": bool(res.get("executed")),
                    "blocked": bool(res.get("blocked")),
                    "truncated": bool(res.get("truncated")),
                    "block_reason": res.get("block_reason"),
                    "moved_m": res.get("moved_m"),
                    "yaw_delta": res.get("yaw_delta"),
                    "collision": res.get("contacts"),
                    "start_contacts": res.get("start_contacts"),
                    "first_blocking_contacts": res.get("first_blocking_contacts"),
                    "committed_contacts": res.get("committed_contacts"),
                    "blocking_evidence": res.get("blocking_evidence"),
                    "exec_backend": res.get("exec_backend", self._exec_backend),
                    "ppo_chassis_segment": res.get("ppo_chassis_segment"),
                    "ppo_delta": res.get("ppo_delta"),
                    "motion_probe": {
                        k: res.get(k)
                        for k in (
                            "n_samples",
                            "trans_step_m",
                            "yaw_step_rad",
                            "blocked_sample",
                            "samples_preview",
                        )
                    },
                    "actual_action": name
                    if res.get("executed") and not res.get("truncated")
                    else (
                        f"{name}_TRUNCATED"
                        if res.get("truncated")
                        else f"{name}_BLOCKED"
                    ),
                }
            )
            info["upright"] = self.env.upright_diagnostics()

        if action == ACTION.MOVE_FORWARD:
            res = None
            if self._exec_backend == EXEC_BACKEND_PPO_CHASSIS:
                res = self._apply_ppo_chassis_segment("move_forward", "MOVE_FORWARD")
                if res.get("missing_segment"):
                    res = None
            if res is None:
                nx = x + FORWARD_M * math.sin(yaw)
                nz = z + FORWARD_M * math.cos(yaw)
                res = probe_base_motion(
                    self.env, nx, nz, yaw, action_hint="MOVE_FORWARD"
                )
                res["exec_backend"] = EXEC_BACKEND_KINEMATIC
            _pack_base_res(res, "MOVE_FORWARD")
        # ################################
        # Real PPO reverse segment (negative vx calibrated). Not negated forward.
        # ################################
        elif action == ACTION.MOVE_BACKWARD:
            res = None
            if self._exec_backend == EXEC_BACKEND_PPO_CHASSIS:
                res = self._apply_ppo_chassis_segment(
                    "move_backward", "MOVE_BACKWARD"
                )
                if res.get("missing_segment"):
                    res = None
            if res is None:
                # kinematic fallback: step back along body -forward
                nx = x - FORWARD_M * math.sin(yaw)
                nz = z - FORWARD_M * math.cos(yaw)
                res = probe_base_motion(
                    self.env, nx, nz, yaw, action_hint="MOVE_BACKWARD"
                )
                res["exec_backend"] = EXEC_BACKEND_KINEMATIC
            _pack_base_res(res, "MOVE_BACKWARD")
        elif action == ACTION.TURN_LEFT:
            res = None
            if self._exec_backend == EXEC_BACKEND_PPO_CHASSIS:
                res = self._apply_ppo_chassis_segment("turn_left", "TURN_LEFT")
                if res.get("missing_segment"):
                    res = None
            if res is None:
                res = probe_base_motion(
                    self.env, x, z, yaw + TURN_RAD, action_hint="TURN_LEFT"
                )
                res["exec_backend"] = EXEC_BACKEND_KINEMATIC
            _pack_base_res(res, "TURN_LEFT")
        elif action == ACTION.TURN_RIGHT:
            res = None
            if self._exec_backend == EXEC_BACKEND_PPO_CHASSIS:
                res = self._apply_ppo_chassis_segment("turn_right", "TURN_RIGHT")
                if res.get("missing_segment"):
                    res = None
            if res is None:
                res = probe_base_motion(
                    self.env, x, z, yaw - TURN_RAD, action_hint="TURN_RIGHT"
                )
                res["exec_backend"] = EXEC_BACKEND_KINEMATIC
            _pack_base_res(res, "TURN_RIGHT")
        elif action in (ACTION.TURN_UP, ACTION.TURN_DOWN):
            cam_mode = before["cam_mode"]
            direction = "up" if action == ACTION.TURN_UP else "down"
            look_backend = self._look_backend
            # ################################
            # Prefer trained teleop-PPO EE orientation when LOOK_BACKEND=ppo_ee_rpy.
            # Habitat only applies precomputed arm_q (MuJoCo ran on host).
            # ################################
            if look_backend == LOOK_BACKEND_PPO_EE_RPY:
                key = "look_up" if direction == "up" else "look_down"
                q_tgt = self._ppo_look_targets.get(key)
                if not q_tgt:
                    info.update(
                        {
                            "executed": False,
                            "blocked": True,
                            "block_reason": "ppo_look_targets_missing",
                            "look_equivalence": "ppo_ee_rpy_missing_json",
                            "look_backend": look_backend,
                            "actual_action": "LOOK_BLOCKED_PPO_TARGETS",
                        }
                    )
                else:
                    q_before = self.env.arm_q.copy()
                    # ################################
                    res = probe_arm_motion(
                        self.env,
                        q_tgt,
                        action_hint=f"LOOK_{direction.upper()}_PPO_EE",
                    )
                    # ################################
                    after_f = self.env.camera_forward_hab()
                    cosang = float(np.clip(np.dot(before["forward"], after_f), -1, 1))
                    cam_met = habitat_tcp_and_camera_metrics(self.env)
                    info.update(
                        {
                            "executed": bool(res.get("executed")),
                            "blocked": bool(res.get("blocked")),
                            "truncated": bool(res.get("truncated")),
                            "block_reason": res.get("block_reason"),
                            "collision": res.get("contacts"),
                            "start_contacts": res.get("start_contacts"),
                            "first_blocking_contacts": res.get("first_blocking_contacts"),
                            "committed_contacts": res.get("committed_contacts"),
                            "blocking_evidence": res.get("blocking_evidence"),
                            "pitch_delta_rad": float(math.acos(cosang)),
                            "look_equivalence": "teleop_ppo_ee_offset_rpy",
                            "look_backend": look_backend,
                            "ee_offset_rpy": list(
                                look_offset_rpy(direction, LOOK_PITCH_STEP_RAD)
                            ),
                            "d455_optical_agl_m": cam_met.get("d455_optical_agl_m"),
                            "d455_pitch_deg": cam_met.get("d455_pitch_deg"),
                            "arm_q_before": q_before.astype(float).tolist(),
                            "arm_q_target": [float(x) for x in q_tgt],
                            "actual_action": (
                                "LOOK_UP_PPO_EE"
                                if direction == "up"
                                else "LOOK_DOWN_PPO_EE"
                            ),
                        }
                    )
                    info["pitch_verify"] = (
                        "ok"
                        if info["pitch_delta_rad"] >= math.radians(5)
                        else "weak_change"
                    )
                    if info["blocked"] and not info["executed"]:
                        info["actual_action"] = "LOOK_BLOCKED_PPO_EE_COLLISION"
                        self.env.set_arm_joints(q_before)
            elif cam_mode == CAMERA_MODE_FIXED_BASE:
                info.update(
                    {
                        "executed": False,
                        "blocked": True,
                        "block_reason": "fixed_base_look_disabled",
                        "look_equivalence": "fixed_base_no_pitch",
                        "actual_action": "LOOK_BLOCKED_FIXED_BASE",
                    }
                )
            elif cam_mode == CAMERA_MODE_FIXED_BASE_GIMBAL:
                # ################################
                # Simulated gimbal: pitch only; optical center fixed in base.
                # Arm joints unchanged. Not a physical pan-tilt unit.
                # ################################
                g = apply_gimbal_look(self.env, direction)
                after_f = self.env.camera_forward_hab()
                cosang = float(np.clip(np.dot(before["forward"], after_f), -1, 1))
                info.update(g)
                info["pitch_delta_rad"] = float(math.acos(cosang))
                info["pitch_verify"] = (
                    "ok" if info["pitch_delta_rad"] >= math.radians(5) else "weak_change"
                )
                info["actual_action"] = (
                    "LOOK_UP_GIMBAL" if direction == "up" else "LOOK_DOWN_GIMBAL"
                )
                if not info.get("executed"):
                    info["actual_action"] = "LOOK_BLOCKED_GIMBAL_LIMIT"
            else:
                # ################################
                # legacy_arm_look: joint3 ±0.60 with arm collision probe.
                # ################################
                q = self.env.arm_q.copy()
                delta = 0.60 if action == ACTION.TURN_UP else -0.60
                q[2] = float(np.clip(q[2] + delta, -2.86, 2.86))
                # ################################
                res = probe_arm_motion(self.env, q, action_hint=f"LOOK_{direction.upper()}_ARM")
                # ################################
                after_f = self.env.camera_forward_hab()
                cosang = float(np.clip(np.dot(before["forward"], after_f), -1, 1))
                info.update(
                    {
                        "executed": bool(res.get("executed")),
                        "blocked": bool(res.get("blocked")),
                        "truncated": bool(res.get("truncated")),
                        "block_reason": res.get("block_reason"),
                        "collision": res.get("contacts"),
                        "start_contacts": res.get("start_contacts"),
                        "first_blocking_contacts": res.get("first_blocking_contacts"),
                        "committed_contacts": res.get("committed_contacts"),
                        "blocking_evidence": res.get("blocking_evidence"),
                        "pitch_delta_rad": float(math.acos(cosang)),
                        "look_equivalence": "arm_joint3_adapted_not_habitat_look",
                        "look_joint": "cr10_joint3",
                        "actual_action": (
                            "LOOK_UP_ARM" if direction == "up" else "LOOK_DOWN_ARM"
                        ),
                    }
                )
                if info["pitch_delta_rad"] < math.radians(5):
                    info["pitch_verify"] = "weak_change"
                else:
                    info["pitch_verify"] = "ok"
                if info["blocked"] and not info["executed"]:
                    info["actual_action"] = "LOOK_BLOCKED_ARM_COLLISION"
        else:
            info["blocked"] = True
            info["block_reason"] = f"unknown_action_{action}"
            info["actual_action"] = "UNKNOWN"

        # Post-state for Cursor B / audits (committed state only)
        info["base_xyz_after"] = self.env.base_xyz.tolist()
        info["base_yaw_after"] = float(self.env.base_yaw)
        info["arm_q_after"] = self.env.arm_q.tolist()
        cam_T = self.env.camera_world_matrix()
        info["camera_pos_after"] = [
            float(cam_T.translation.x),
            float(cam_T.translation.y),
            float(cam_T.translation.z),
        ]
        info["gimbal_pitch_after"] = float(getattr(self.env, "gimbal_pitch", 0.0))
        info["joint_limits"] = self.env.joint_limits_report()
        return info

    def run(self) -> dict:
        args = self.args
        t0 = time.time()
        error = None
        status = "ok"
        try:
            rospy.init_node("apexnav_ranger_bridge", anonymous=True)
            self._callbacks()
            self.map_listener = ApexNavMapListener()
            self._require_planner()

            ep = load_episode(
                Path(args.objectnav_root),
                scene_filter=args.scene_filter or None,
                category_filter=args.category_filter or None,
                episode_id=args.episode_id or None,
            )
            scene = scene_glb_from_episode(ep["scene_id"], Path(args.hm3d_root))
            (self.out / "episode.json").write_text(json.dumps(ep, indent=2))

            # ################################
            # robot_scale: 1.0 = real Ranger; 0.7 = scaled_robot_proxy_070 (adapter only).
            # ################################
            # ################################
            # VLN adapt: semantic sensor for offline MM-SR only (never online STOP).
            # ################################
            enable_sem = bool(int(getattr(args, "enable_semantic_eval", 1)))
            sem_cfg = None
            if enable_sem:
                cand = Path(
                    "/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d/"
                    "hm3d_annotated_basis.scene_dataset_config.json"
                )
                if cand.is_file():
                    sem_cfg = str(cand)
                else:
                    enable_sem = False
            self.env = RangerCr10KinematicEnv(
                scene=scene,
                urdf=args.urdf,
                gpu_device_id=args.gpu,
                robot_scale=float(getattr(args, "robot_scale", 1.0)),
                enable_semantic=enable_sem,
                scene_dataset_config=sem_cfg,
            )
            self._enable_semantic_eval = enable_sem
            # place at episode start (habitat y-up)
            sp = ep["start_position"]
            yaw = hab_quat_yaw(ep["start_rotation"])
            # Habitat ObjectNav start_position y ≈ navmesh floor
            floor_y = float(sp[1])
            # ################################
            # VLN adapt: adapt/search with PPO raise final arm (formal z040), not
            # ARM_APEXNAV_INIT alone — raise is what runs before explore.
            # ################################
            spawn_arm_q = list(ARM_APEXNAV_INIT)
            _raise_path = getattr(args, "ppo_raise_json", "") or ""
            if _raise_path and Path(_raise_path).is_file():
                try:
                    _rq = json.loads(Path(_raise_path).read_text()).get("arm_q_final")
                    if _rq and len(_rq) >= 6:
                        spawn_arm_q = [float(x) for x in _rq[:6]]
                except Exception:
                    pass
            force_spawn = getattr(args, "force_spawn_json", "") or ""
            # ################################
            # VLN adapt (perf/correctness): host checkout path is not mounted in
            # integrate container; rewrite to /workspace bind mount.
            # ################################
            if force_spawn:
                _host_root = "/home/ubuntu/locomani/VLN_Mobilemanipulator"
                _ws_root = "/workspace/VLN_Mobilemanipulator"
                if force_spawn.startswith(_host_root):
                    force_spawn = _ws_root + force_spawn[len(_host_root) :]
                # ################################
                # VLN adapt (correctness): never silent-fallback when FORCE_SPAWN set.
                # ################################
                if not Path(force_spawn).is_file():
                    raise FileNotFoundError(
                        f"FORCE_SPAWN_JSON missing after container remap: {force_spawn}"
                    )
                # ################################
            # ################################
            if force_spawn:
                # ################################
                # Fair 1.0× vs 0.7× compare: reuse recorded adapted start (same episode).
                # ################################
                prev = json.loads(Path(force_spawn).read_text())
                prev_sp = prev.get("spawn") or prev
                fy = float(prev_sp.get("floor_y", floor_y))
                self.env.set_base_pose(
                    float(prev_sp["x"]),
                    float(prev_sp["z"]),
                    float(prev_sp.get("yaw", yaw)),
                    # ################################
                    # Keep XY/yaw from 1.0× run; re-snap base_y for current scale.
                    # ################################
                    y=fy + float(self.env.default_base_y),
                    floor_y=fy,
                    snap_wheels=True,
                    update_wheel_joints=False,
                )
                if hasattr(self.env, "steer_q"):
                    self.env.steer_q[:] = 0.0
                    self.env.wheel_q[:] = 0.0
                    self.env._prev_base_xz_yaw = (
                        float(prev_sp["x"]),
                        float(prev_sp["z"]),
                        float(prev_sp.get("yaw", yaw)),
                    )
                    self.env._apply_state()
                spawn = dict(prev_sp)
                spawn["x"] = float(self.env.base_xyz[0])
                spawn["z"] = float(self.env.base_xyz[2])
                spawn["base_y"] = float(self.env.base_xyz[1])
                spawn["floor_y"] = fy
                spawn["yaw"] = float(prev_sp.get("yaw", yaw))
                spawn["forced_from"] = str(force_spawn)
                spawn["adapted_episode"] = bool(prev_sp.get("adapted_episode", True))
                spawn["robot_scale"] = float(self.env.robot_scale)
                spawn["scale_tag"] = self.env.scale_tag
                spawn["upright"] = self.env.upright_diagnostics()
                spawn["wheels"] = self.env.wheel_link_heights()
            else:
                spawn = find_adapted_start(
                    self.env,
                    (float(sp[0]), float(sp[2])),
                    yaw,
                    floor_y=floor_y,
                    arm_q=spawn_arm_q,
                )
                spawn["robot_scale"] = float(self.env.robot_scale)
                spawn["scale_tag"] = self.env.scale_tag
            self.spawn_info = spawn
            (self.out / "start_pose.json").write_text(
                json.dumps(
                    {
                        "episode_start_position": sp,
                        "episode_start_rotation": ep["start_rotation"],
                        "spawn": spawn,
                        "robot_scale": float(self.env.robot_scale),
                        "scale_tag": self.env.scale_tag,
                        "urdf": self.env.urdf,
                        "footprint": self.env.footprint,
                        "urdf_to_habitat": "Ry(-90)*Rx(-90) Z-up→Y-up",
                        "note": "adapted_episode if start offset >5cm; not raw benchmark; "
                        "scaled_robot_proxy_* is NOT real Ranger safety",
                    },
                    indent=2,
                )
            )
            # ################################
            # Floor-relative ROS Z (AGL) for map_ros height filter alignment.
            # ################################
            # ################################
            # Record floor_y now; DynamicROSPublisher is constructed after camera init.
            # ################################
            self.floor_y = float(spawn.get("floor_y", getattr(self.env, "floor_y", 0.0)))
            # seed trajectory for map panel
            br0 = hab_pos_to_ros(self.env.base_xyz, floor_y=self.floor_y)
            self.traj_ros = [(float(br0[0]), float(br0[1]))]
            # ################################
            # VLN adapt (perf): skip third/side/top init renders unless SAVE_INIT_DIAG=1.
            # Still write upright.json (cheap; collision audit).
            # ################################
            save_init_diag = bool(int(getattr(args, "save_init_diag", 0)))
            diag = self.out / "pose_diag"
            diag.mkdir(exist_ok=True)
            try:
                (diag / "upright.json").write_text(
                    json.dumps(self.env.upright_diagnostics(), indent=2)
                )
                if save_init_diag:
                    import magnum as mn

                    Image.fromarray(self.env.observe_third_only()[..., :3]).save(
                        diag / "third.png"
                    )
                    b = self.env.base_xyz
                    eye = mn.Vector3(b[0] + 3.2, b[1] + 1.3, b[2])
                    tgt = mn.Vector3(b[0], b[1] + 0.5, b[2])
                    self.env._set_agent_pose(
                        mn.Matrix4.look_at(eye, tgt, mn.Vector3(0, 1, 0))
                    )
                    Image.fromarray(
                        self.env.sim.get_sensor_observations()["third_rgb"][..., :3]
                    ).save(diag / "side.png")
                    eye = mn.Vector3(b[0], b[1] + 4.8, b[2] + 0.05)
                    tgt = mn.Vector3(b[0], b[1], b[2])
                    self.env._set_agent_pose(
                        mn.Matrix4.look_at(eye, tgt, mn.Vector3(0, 0, -1))
                    )
                    Image.fromarray(
                        self.env.sim.get_sensor_observations()["third_rgb"][..., :3]
                    ).save(diag / "top.png")
            except Exception as e:
                (diag / "diag_error.txt").write_text(str(e))
            # ################################
            # ################################
            # Init camera / arm: optional MuJoCo teleop-PPO raise → Habitat joint sync.
            # PPO owns arm until handover; ApexNav must not fight the same joints.
            # ################################
            ppo_raise_json = getattr(args, "ppo_raise_json", "") or ""
            cam_init: Dict[str, Any]
            if ppo_raise_json and Path(ppo_raise_json).is_file():
                raise_rep = json.loads(Path(ppo_raise_json).read_text())
                jsonl = Path(ppo_raise_json).with_suffix(".jsonl")
                raise_dir = self.out / "ppo_raise"
                raise_dir.mkdir(exist_ok=True)
                # ################################
                # Start from raise JSON home (stage416) when provided; else Stage4.10d.
                # ################################
                _home_q = raise_rep.get("arm_default") or list(ARM_DEFAULT)
                self.env.set_arm_joints(_home_q)
                # ################################
                # ################################
                # VLN adapt (perf): formal skips raise traj PNG + uses arm_q_final
                # directly; collision gate still runs on final raised pose.
                # ################################
                if save_init_diag and jsonl.is_file():
                    replay = replay_raise_on_habitat(
                        self.env, jsonl, stride=2, out_dir=raise_dir / "frames"
                    )
                else:
                    replay = {
                        "final": apply_raise_to_habitat(
                            self.env, raise_rep["arm_q_final"]
                        ),
                        "n_replay_frames": 0,
                        "raise_traj_skipped": (not save_init_diag),
                    }
                # ################################
                final_met = replay["final"]
                # Freeze raised joints for ApexNav lookaround / explore.
                self.env.set_arm_joints(final_met["arm_q"])
                # ################################
                # After raise, ApexNav-facing height target is 0.88 m optical (not ×0.7).
                # ################################
                self.env.cam_height_target_m = 0.88
                v = verify_arm_config(self.env, final_met["arm_q"], label="PPO_RAISE_HANDOVER")
                cam_init = {
                    "selected": "PPO_MUJOCO_TELEOP_RAISE",
                    "ppo_raise_json": str(ppo_raise_json),
                    "ppo_mujoco": {
                        "tcp_agl_mujoco_m": raise_rep.get("tcp_agl_mujoco_m"),
                        "ee_pos_err_final": raise_rep.get("ee_pos_err_final"),
                        "ee_ori_err_deg_final": raise_rep.get("ee_ori_err_deg_final"),
                        "base_drift_m": raise_rep.get("base_drift_m"),
                        "control": raise_rep.get("control"),
                        "n_policy_steps": raise_rep.get("n_policy_steps"),
                        "elapsed_wall_s": raise_rep.get("elapsed_wall_s"),
                    },
                    "habitat_handover": final_met,
                    "replay": {
                        "n_replay_frames": replay.get("n_replay_frames"),
                        "tcp_agl_max_m": replay.get("tcp_agl_max_m"),
                        "d455_agl_max_m": replay.get("d455_agl_max_m"),
                    },
                    "final": v,
                    "note": (
                        "MuJoCo teleop-PPO raise (ee_cmd +Z); joints synced to Habitat. "
                        "Not IK. scaled_robot_proxy_070."
                    ),
                }
                (raise_dir / "handover.json").write_text(json.dumps(cam_init, indent=2))
                (self.out / "camera_init_summary.json").write_text(
                    json.dumps(cam_init, indent=2)
                )
                if not final_met.get("tcp_target_ok", False):
                    (self.out / "ppo_raise_TCP_SHORT.txt").write_text(
                        f"tcp_agl={final_met.get('tcp_agl_m')} "
                        f"target=0.88±0.02; best-effort under teleop Z+ box; no IK fallback\n"
                    )
            else:
                cam_init = apply_and_record_initial_camera(self.env, self.out / "camera_init")
                (self.out / "camera_init_summary.json").write_text(
                    json.dumps(
                        {
                            "selected": cam_init.get("selected"),
                            "final": cam_init.get("final"),
                            "ARM_DEFAULT_ok": cam_init.get("ARM_DEFAULT", {})
                            .get("tolerances", {})
                            .get("all_ok"),
                            "note": "ARM_DEFAULT kept for teleop; episode uses ARM_APEXNAV_INIT FK",
                            "arm_default": list(ARM_DEFAULT),
                            "arm_apexnav_init": list(ARM_APEXNAV_INIT),
                        },
                        indent=2,
                    )
                )
                if not cam_init.get("final", {}).get("tolerances", {}).get("all_ok", False):
                    (self.out / "camera_init_OUT_OF_TOL.txt").write_text(
                        cam_init.get("warning", "out of tolerance")
                    )

            # ################################
            # Camera mode baseline.
            # - gimbal LOOK: fixed_base_gimbal (legacy ApexNav optical).
            # - ppo_ee_rpy LOOK: FK optical (legacy_arm_look) so EE pitch moves the cam.
            # ################################
            cam_mode = str(getattr(args, "camera_mode", CAMERA_MODE_FIXED_BASE_GIMBAL))
            if self._look_backend == LOOK_BACKEND_PPO_EE_RPY:
                cam_mode = CAMERA_MODE_LEGACY_ARM_LOOK
            if cam_mode in (CAMERA_MODE_FIXED_BASE, CAMERA_MODE_FIXED_BASE_GIMBAL):
                # Ensure baseline arm for ApexNav primary (skip if PPO handover kept joints).
                if not (ppo_raise_json and Path(ppo_raise_json).is_file()):
                    self.env.set_arm_joints(ARM_APEXNAV_INIT)
            cam_mode_meta = activate_camera_mode(
                self.env,
                cam_mode,
                freeze_arm=(cam_mode != CAMERA_MODE_LEGACY_ARM_LOOK),
            )
            cam_mode_meta["look_backend"] = self._look_backend
            # ################################
            # Load host-precomputed teleop-PPO LOOK joint bundles (optional).
            # ################################
            look_dir = str(getattr(args, "ppo_look_dir", "") or "")
            if self._look_backend == LOOK_BACKEND_PPO_EE_RPY:
                loaded = {}
                if look_dir and Path(look_dir).is_dir():
                    for name in ("look_up", "look_down", "look_level"):
                        jp = Path(look_dir) / f"{name}.json"
                        if not jp.is_file():
                            continue
                        rep = json.loads(jp.read_text())
                        aq = rep.get("arm_q_final")
                        if aq and len(aq) == 6:
                            loaded[name] = [float(x) for x in aq]
                self._ppo_look_targets = loaded
                cam_mode_meta["ppo_look_dir"] = look_dir
                cam_mode_meta["ppo_look_targets_loaded"] = sorted(loaded.keys())
                if "look_up" not in loaded or "look_down" not in loaded:
                    (self.out / "ppo_look_TARGETS_MISSING.txt").write_text(
                        "LOOK_BACKEND=ppo_ee_rpy requires look_up.json + look_down.json "
                        f"under --ppo_look_dir (got {look_dir!r}, loaded={sorted(loaded.keys())})\n"
                    )
            # ################################
            # Load host-precomputed teleop-PPO chassis unit segments (MOVE/TURN).
            # ################################
            chassis_dir = str(getattr(args, "ppo_chassis_dir", "") or "")
            cam_mode_meta["exec_backend"] = self._exec_backend
            if self._exec_backend == EXEC_BACKEND_PPO_CHASSIS:
                loaded_c: Dict[str, dict] = {}
                if chassis_dir and Path(chassis_dir).is_dir():
                    # ################################
                    # move_backward optional — required only for reverse modes B/C.
                    # ################################
                    for name in (
                        "move_forward",
                        "turn_left",
                        "turn_right",
                        "move_backward",
                    ):
                        jp = Path(chassis_dir) / f"{name}.json"
                        if not jp.is_file():
                            continue
                        rep = json.loads(jp.read_text())
                        if isinstance(rep.get("delta_final"), dict):
                            loaded_c[name] = rep
                self._ppo_chassis_segments = loaded_c
                cam_mode_meta["ppo_chassis_dir"] = chassis_dir
                cam_mode_meta["ppo_chassis_segments_loaded"] = sorted(loaded_c.keys())
                cam_mode_meta["reverse_planning_mode"] = self._rev_state.mode
                need = ("move_forward", "turn_left", "turn_right")
                if any(n not in loaded_c for n in need):
                    (self.out / "ppo_chassis_TARGETS_MISSING.txt").write_text(
                        "EXEC_BACKEND=ppo_chassis requires move_forward/turn_left/turn_right.json "
                        f"under --ppo_chassis_dir (got {chassis_dir!r}, "
                        f"loaded={sorted(loaded_c.keys())}); MOVE/TURN fall back to kinematic.\n"
                    )
                if self._rev_state.mode in (revplan.MODE_B, revplan.MODE_C) and (
                    "move_backward" not in loaded_c
                ):
                    (self.out / "ppo_chassis_REVERSE_MISSING.txt").write_text(
                        f"reverse_planning_mode={self._rev_state.mode} needs move_backward.json "
                        f"under --ppo_chassis_dir (got {chassis_dir!r}).\n"
                    )
            (self.out / "camera_mode.json").write_text(json.dumps(cam_mode_meta, indent=2))
            init_pen = report_initial_penetration(self.env)
            (self.out / "initial_penetration.json").write_text(json.dumps(init_pen, indent=2))
            self._camera_mode_meta = cam_mode_meta
            self._initial_penetration = init_pen
            # ################################
            # VLN adapt: illegal full-robot spawn → abort immediately (no blocked burn).
            # Do not enlarge contact tolerance to clear invalid starts.
            # ################################
            if bool(init_pen.get("initial_penetration")):
                self.termination = "invalid_initial_penetration"
                (self.out / "SPAWN_ABORT.txt").write_text(
                    "initial_penetration=true after PPO raise / camera init; "
                    "abort before explore (no full-block action burn).\n"
                )
                raise RuntimeError(
                    "INVALID_INITIAL_PENETRATION: abort before explore"
                )

            # ################################
            # Pass episode floor_y so ROS Z = AGL for ApexNav map_ros height filter.
            # Attach env for geometric self-hit masking (invalid→NaN, not max-range).
            # ################################
            self.ros_pub = DynamicROSPublisher(
                DEPTH_MIN,
                DEPTH_MAX,
                floor_y=float(self.floor_y),
                robot_scale=float(self.env.robot_scale),
            )
            self.ros_pub.set_env(self.env, robot_scale=float(self.env.robot_scale))
            state_pub = rospy.Publisher("/habitat/state", Int32, queue_size=10)
            trigger_pub = rospy.Publisher("/move_base_simple/goal", PoseStamped, queue_size=10)
            itm_score_pub = rospy.Publisher("/blip2/cosine_score", Float64, queue_size=10)
            confidence_threshold_pub = rospy.Publisher(
                "/detector/confidence_threshold", Float64, queue_size=10
            )
            cld_pub = rospy.Publisher(
                "/detector/clouds_with_scores", MultipleMasksWithConfidence, queue_size=10
            )
            progress_pub = rospy.Publisher("/habitat/progress", Int32MultiArray, queue_size=10)
            # ################################
            # VLN adapt: latch visual confirm for C++ FINISH→STOP.
            # ################################
            target_confirmed_pub = rospy.Publisher(
                "/habitat/target_confirmed", Bool, queue_size=10, latch=True
            )
            # ################################
            # VLN adapt: publish selected nav goal pose (map frame, ROS yaw).
            # ################################
            nav_goal_pub = rospy.Publisher(
                "/habitat/nav_goal", PoseStamped, queue_size=1, latch=True
            )
            self._nav_goal_pub = nav_goal_pub
            rospy.sleep(1.0)
            _b = Bool()
            _b.data = False
            target_confirmed_pub.publish(_b)

            label = ep["object_category"]
            # ################################
            # HM3D ObjectNav category → ApexNav detector / LLM label (COCO-style).
            # Upstream habitat_evaluation maps via dataset category_to_mp3d_category_id
            # + MP3D_ID_TO_NAME / HM3D_ID_TO_NAME. Labels.py only exports HM3D_ID_TO_NAME
            # (no category_to_coco / id_to_name); the previous import was always
            # ImportError-swallowed, so plant/sofa/tv_monitor stayed unmapped:
            # YOLO never matched COCO classes, llm_answer_hm3d.txt key miss →
            # n_detections=0 for the whole episode → never SEARCH.
            # ################################
            hm3d_object_category = str(label)
            # ################################
            # VLN adapt: stash for STOP evidence GT rescoring.
            # ################################
            self._hm3d_object_category = hm3d_object_category
            self._episode_goals = list(ep.get("goals") or [])
            # ################################
            # VLN adapt: unified large/small detect_label (cup/bowl/remote/bottle).
            # ################################
            _lab = detect_label_for_category(hm3d_object_category)
            label = str(_lab["label"])
            detect_label = str(_lab["detect_label"])
            label_mapped = label != hm3d_object_category
            _hm3d_to_apex = {hm3d_object_category: label}
            empty_similar = bool(_lab.get("empty_similar_answer"))
            # ################################

            fusion_threshold = 0.35
            # LLM answer optional
            llm_answer, room = None, ""
            if empty_similar:
                # Small objects: no LLM synonym expansion (tabletop pilot protocol).
                llm_answer = []
                room = ""
            else:
                try:
                    from llm.answer_reader.answer_reader import read_answer  # type: ignore

                    llm_answer, room, fusion_threshold = read_answer(
                        args.llm_answer_path, args.llm_response_path, label, None
                    )
                except Exception as e:
                    (self.out / "llm_warn.txt").write_text(str(e))
                    llm_answer = [label] if not isinstance(label, list) else label
            if isinstance(llm_answer, str):
                llm_answer = [llm_answer]

            detector_cfg = load_detector_cfg()
            (self.out / "target_label.json").write_text(
                json.dumps(
                    {
                        "object_category": ep["object_category"],
                        "hm3d_object_category": hm3d_object_category,
                        "label": label,
                        "detect_label": detect_label,
                        "label_mapped": label_mapped,
                        "hm3d_to_apex": _hm3d_to_apex,
                        "room": room,
                        "llm_answer": llm_answer,
                        "fusion_threshold": fusion_threshold,
                    },
                    indent=2,
                )
            )

            # Initial observation + wait for planner handshake
            ee = self.env.observe_ee_only()
            # ################################
            # Seed ITM before first depth so value_map fuses from step 0.
            # ################################
            try:
                from vlm.utils.get_itm_message import get_itm_message_cosine  # type: ignore

                cos0 = float(get_itm_message_cosine(ee["ee_rgb"][..., :3], label, room))
                _pub_f64(itm_score_pub, cos0)
                rospy.sleep(0.02)
            except Exception:
                (self.out / "itm_seed_warn.txt").write_text(traceback.format_exc())
            meta = self._publish_obs_bundle(ee["ee_rgb"], ee["ee_depth"], 0)
            (self.out / "pre_plan_obs_meta.json").write_text(json.dumps(meta, indent=2))
            # ################################
            # Experimental chassis-look pre-burst (off by default).
            # CHASSIS_LOOK_MODE=none|budget_match|chassis_ground
            # B=budget_match: same extra pubs/wait at raised forward pose.
            # C=chassis_ground: LOOK_DOWN (joint3 −0.60) to see floor toward
            #   chassis–camera segment (not through body), then restore arm.
            # Does not change ApexNav 26-step / 30° / ground / inflation / A*.
            # ################################
            look_mode = (os.environ.get("CHASSIS_LOOK_MODE") or "none").strip()
            extra_pubs = int(os.environ.get("CHASSIS_LOOK_EXTRA_PUBS") or "40")
            extra_hz = float(os.environ.get("CHASSIS_LOOK_EXTRA_HZ") or "4")
            look_meta: Dict[str, Any] = {
                "mode": look_mode,
                "extra_pubs": extra_pubs,
                "extra_hz": extra_hz,
                "applied": False,
            }
            if look_mode in ("budget_match", "chassis_ground") and extra_pubs > 0:
                raised_q = list(self.env.arm_q)
                gimbal_before = float(getattr(self.env, "gimbal_pitch", 0.0))
                if look_mode == "chassis_ground":
                    # ################################
                    # Prefer simulated gimbal LOOK_DOWN when camera_mode allows;
                    # legacy_arm_look keeps joint3 for experimental A/B only.
                    # ################################
                    if getattr(self.env, "camera_mode", "") == CAMERA_MODE_FIXED_BASE_GIMBAL:
                        apply_gimbal_look(self.env, "down")
                        look_meta["look"] = "simulated_gimbal_down"
                        look_meta["pose"] = "LOOK_DOWN_gimbal_toward_chassis_side_ground"
                    else:
                        q = list(raised_q)
                        q[2] = float(q[2]) - 0.60
                        self.env.set_arm_joints(q)
                        look_meta["look_joint3_delta"] = -0.60
                        look_meta["pose"] = "LOOK_DOWN_toward_chassis_side_ground"
                else:
                    look_meta["pose"] = "raised_forward_unchanged"
                dt = 1.0 / max(extra_hz, 1e-3)
                t_burst0 = time.time()
                for k in range(extra_pubs):
                    ee_b = self.env.observe_ee_only()
                    self._publish_obs_bundle(ee_b["ee_rgb"], ee_b["ee_depth"], 0)
                    rospy.sleep(dt)
                look_meta["applied"] = True
                look_meta["elapsed_s"] = float(time.time() - t_burst0)
                if look_mode == "chassis_ground":
                    if getattr(self.env, "camera_mode", "") == CAMERA_MODE_FIXED_BASE_GIMBAL:
                        self.env.gimbal_pitch = gimbal_before
                    else:
                        self.env.set_arm_joints(raised_q)
                    ee = self.env.observe_ee_only()
                    self._publish_obs_bundle(ee["ee_rgb"], ee["ee_depth"], 0)
                (self.out / "chassis_look_burst.json").write_text(
                    json.dumps(look_meta, indent=2)
                )
            else:
                (self.out / "chassis_look_burst.json").write_text(
                    json.dumps(look_meta, indent=2)
                )
            _pub_f64(confidence_threshold_pub, fusion_threshold)
            trigger_pub.publish(PoseStamped())
            _pub_int(state_pub, HABITAT_STATE.READY)

            # Cache EE obs; republish at ~4 Hz like habitat_evaluation timer (avoid GPU thrash)
            cached_ee = ee
            rate = rospy.Rate(4)
            wait_t0 = time.time()
            last_reobs = time.time()
            while self.ros_state in (ROS_STATE.INIT, ROS_STATE.WAIT_TRIGGER):
                if time.time() - last_reobs > 1.0:
                    cached_ee = self.env.observe_ee_only()
                    last_reobs = time.time()
                # ################################
                # VLN adapt (perf): handshake republish must not rewrite frame_0000 PNG.
                # ################################
                self._publish_obs_bundle(
                    cached_ee["ee_rgb"],
                    cached_ee["ee_depth"],
                    0,
                    save_frames=False,
                )
                # ################################
                trigger_pub.publish(PoseStamped())
                _pub_f64(confidence_threshold_pub, fusion_threshold)
                if time.time() - wait_t0 > args.handshake_timeout_s:
                    raise RuntimeError(
                        f"PLANNER_HANDSHAKE_TIMEOUT: ros_state stuck at {self.ros_state} "
                        f"for {args.handshake_timeout_s}s"
                    )
                rate.sleep()

            # If planner already advanced to WAIT_ACTION_FINISH (missed first action),
            # ACK finish once so FSM can publish the next plan_action.
            if (
                self.ros_state == ROS_STATE.WAIT_ACTION_FINISH
                and self.global_action is None
            ):
                _pub_int(state_pub, HABITAT_STATE.ACTION_FINISH)
                rospy.sleep(0.3)

            step = 0
            success_distance = args.success_distance
            # ################################
            # VLN adapt: online visual confirm (2-of-3) + MM evidence flags.
            # ################################
            self._confirm = TargetConfirmTracker(
                window=int(getattr(args, "mm_confirm_window", 3)),
                need=int(getattr(args, "mm_confirm_need", 2)),
                visible_ratio_min=float(getattr(args, "mm_visible_ratio_min", 0.001)),
                distance_max_m=float(getattr(args, "mm_distance_max_m", 1.0)),
            )
            self._online_confirmed = False
            self._force_confirmed_stop = False
            self._confirm_settle_looks_left = 0
            self._any_gt_observation_ok = False
            self._stop_frame_gt = None
            self._last_pred_metrics = None
            save_demo_frames = bool(int(getattr(args, "save_demo_frames", 0)))
            # ################################
            # VLN adapt: STOP evidence independent of full Demo video frames.
            # ################################
            save_stop_evidence = bool(int(getattr(args, "save_stop_evidence", 1)))
            save_det_frames = bool(int(getattr(args, "save_detection_frames", 0)))
            # ################################
            # VLN adapt (perf): refresh step-frame gate from args (formal default 0).
            # ################################
            self._save_step_frames = bool(int(getattr(args, "save_step_frames", 0)))
            # ################################
            while step < args.max_steps and not rospy.is_shutdown():
                # ################################
                # VLN adapt: after visual confirm, force STOP without waiting for
                # another Hybrid A* commit (plant_011 handshake fix).
                # ################################
                if self._force_confirmed_stop:
                    action = ACTION.STOP
                    self.global_action = None
                    planner_requested_action = ACTION.STOP
                    path_geom = dict(self._last_path_geom or {})
                    rev_decision = {
                        "override_action": None,
                        "accepted": False,
                        "reason": "online_confirmed_force_stop",
                    }
                    self._last_rev_decision = rev_decision
                    try:
                        self._rev_state.pending_hybrid_actions.clear()
                    except Exception:
                        pass
                else:
                    # wait for action from real planner
                    wait_a0 = time.time()
                    while self.global_action is None:
                        if time.time() - wait_a0 > args.action_timeout_s:
                            # ################################
                            # Confirmed but C++ already FINISH → no more actions:
                            # still emit target_confirmed_stop (not infra timeout).
                            # ################################
                            if self._online_confirmed:
                                self._force_confirmed_stop = True
                                action = ACTION.STOP
                                planner_requested_action = ACTION.STOP
                                rev_decision = {
                                    "override_action": None,
                                    "accepted": False,
                                    "reason": "confirmed_stop_on_action_timeout",
                                }
                                self._last_rev_decision = rev_decision
                                path_geom = dict(self._last_path_geom or {})
                                try:
                                    self._rev_state.pending_hybrid_actions.clear()
                                except Exception:
                                    pass
                                break
                            self.termination = "planner_action_timeout"
                            raise RuntimeError(
                                f"PLANNER_ACTION_TIMEOUT at step {step}: no /habitat/plan_action "
                                f"within {args.action_timeout_s}s (ros_state={self.ros_state})"
                            )
                        # Unstick planner waiting on our ACTION_FINISH
                        if self.ros_state == ROS_STATE.WAIT_ACTION_FINISH:
                            _pub_int(state_pub, HABITAT_STATE.ACTION_FINISH)
                        if time.time() - last_reobs > 1.0:
                            cached_ee = self.env.observe_ee_only()
                            last_reobs = time.time()
                        self._publish_obs_bundle(
                            cached_ee["ee_rgb"], cached_ee["ee_depth"], step
                        )
                        _pub_f64(confidence_threshold_pub, fusion_threshold)
                        rate.sleep()
                    else:
                        action = int(self.global_action)
                        self.global_action = None
                        planner_requested_action = int(action)
                        # ################################
                        # Path geometry from latest native A* (ROS) for reverse modes B/C.
                        # ################################
                        path_xy = self._refresh_astar_plan_ros()
                        path_geom = {}
                        if path_xy:
                            hx, hz = float(self.env.base_xyz[0]), float(self.env.base_xyz[2])
                            hyaw = float(self.env.base_yaw)
                            # selected_goal unknown here; use path tail
                            path_geom = revplan.path_geometry(
                                hx, hz, hyaw, path_xy, selected_goal_ros=path_xy[-1]
                            )
                            self._last_path_geom = {
                                k: v
                                for k, v in path_geom.items()
                                if k != "nav_goal_obj"
                            }
                            # ################################
                            # VLN adapt: bind / publish NavigationGoal (ROS PoseStamped).
                            # ################################
                            ng = path_geom.get("nav_goal_obj")
                            self._nav_goal = ng
                            if ng is not None and self._nav_goal_pub is not None:
                                try:
                                    msg = PoseStamped()
                                    msg.header.stamp = rospy.Time.now()
                                    msg.header.frame_id = "map"
                                    rx, ry = ng.position_ros
                                    msg.pose.position.x = float(rx)
                                    msg.pose.position.y = float(ry)
                                    msg.pose.position.z = 0.0
                                    yw = float(ng.yaw_ros or 0.0)
                                    # yaw-only quaternion (ROS about Z)
                                    msg.pose.orientation.z = float(math.sin(yw * 0.5))
                                    msg.pose.orientation.w = float(math.cos(yw * 0.5))
                                    self._nav_goal_pub.publish(msg)
                                except Exception:
                                    pass
                        rev_decision = None
                        # ################################
                        # After online confirm: honor STOP / force STOP; never let
                        # Hybrid A* replace the terminal action (plant_011).
                        # ################################
                        if self._online_confirmed:
                            try:
                                self._rev_state.pending_hybrid_actions.clear()
                            except Exception:
                                pass
                            action = ACTION.STOP
                            planner_requested_action = ACTION.STOP
                            rev_decision = {
                                "override_action": None,
                                "accepted": False,
                                "reason": "online_confirmed_force_stop",
                            }
                            self._last_rev_decision = rev_decision
                            self._force_confirmed_stop = True

                # ################################
                # Scheme B/C overrides (explore only). Mode A never enters.
                # Reverse / hybrid actions count against the same explore budget.
                # ################################
                phase_pre = (
                    "init_lookaround"
                    if step < APEXNAV_INIT_LOOKAROUND_ACTIONS
                    else "explore_planner"
                )
                if (
                    not self._online_confirmed
                    and int(planner_requested_action) != ACTION.STOP
                    and phase_pre == "explore_planner"
                    and self._rev_state.mode in (revplan.MODE_B, revplan.MODE_C)
                ):
                    occ = None
                    if self.map_listener is not None:
                        occ = revplan.OnlineOccMap.from_map_listener(
                            self.map_listener,
                            robot_scale=float(self.env.robot_scale),
                        )
                    if self._rev_state.mode == revplan.MODE_B:
                        rev_decision = revplan.scheme_b_decide(
                            state=self._rev_state,
                            x=float(self.env.base_xyz[0]),
                            z=float(self.env.base_xyz[2]),
                            yaw=float(self.env.base_yaw),
                            requested_action=planner_requested_action,
                            path_geom=path_geom or {"path_behind": False},
                            segments=self._ppo_chassis_segments,
                            occ=occ,
                            blocked_turn_streak=self._blocked_turn_streak,
                        )
                    else:
                        # ################################
                        # VLN adapt: expose arm_q to Hybrid freeze re-eval gate.
                        # ################################
                        _pg = dict(path_geom or {"path_behind": False})
                        try:
                            _pg["arm_q"] = self.env.arm_q.tolist()
                        except Exception:
                            pass
                        # ################################
                        rev_decision = revplan.scheme_c_decide(
                            state=self._rev_state,
                            x=float(self.env.base_xyz[0]),
                            z=float(self.env.base_xyz[2]),
                            yaw=float(self.env.base_yaw),
                            requested_action=planner_requested_action,
                            path_geom=_pg,
                            segments=self._ppo_chassis_segments,
                            occ=occ,
                            blocked_turn_streak=self._blocked_turn_streak,
                            nav_goal=getattr(self, "_nav_goal", None),
                        )
                    self._last_rev_decision = rev_decision
                    if (
                        rev_decision
                        and rev_decision.get("accepted")
                        and rev_decision.get("override_action") is not None
                    ):
                        action = int(rev_decision["override_action"])
                        # clear legacy blocked streak — reverse changes pose/obs
                        self._consec_blocked_same = 0
                        self._last_blocked_action = None
                # ################################
                # VLN adapt: after one near-ok (≤1 m) in SEARCH, spend up to two
                # MOVE_FORWARD steps as LOOK to collect the second 2-of-3 vote
                # (chair_083: ok@86 then FORWARD left the view before 2nd det).
                # ################################
                if (
                    not self._online_confirmed
                    and int(action) == ACTION.MOVE_FORWARD
                    and int(self._confirm_settle_looks_left) > 0
                    and int(self.expl_result or -1)
                    in (
                        1,
                        2,
                        3,
                    )  # SEARCH_BEST / OVER_DEPTH / SUSPICIOUS
                ):
                    action = ACTION.TURN_DOWN
                    self._confirm_settle_looks_left -= 1
                    if rev_decision is None:
                        rev_decision = {}
                    if isinstance(rev_decision, dict):
                        rev_decision = dict(rev_decision)
                        rev_decision["confirm_settle_look"] = True
                        self._last_rev_decision = rev_decision
                # ################################
                # VLN adapt: bounded failure feedback — if planner re-requests the
                # same fully-blocked base action ≥3 times, spend this step on a
                # recovery that can change observation / chassis pose.
                # legacy: gimbal LOOK / opposite turn (pre-B-V2).
                # v2: turn blocks escalate opposite_turn → forced MOVE_FORWARD;
                #     MOVE_FORWARD blocks still use gimbal look / forced turn.
                # Counts against max_steps / max_explore like any other action.
                # Skipped when B/C already overrode to reverse/hybrid action.
                # ################################
                recovery_meta: Optional[Dict[str, Any]] = None
                BASE_ACTS = {ACTION.MOVE_FORWARD, ACTION.TURN_LEFT, ACTION.TURN_RIGHT}
                recovery_mode = str(
                    getattr(args, "blocked_recovery_mode", "legacy") or "legacy"
                ).lower()
                if (
                    rev_decision
                    and rev_decision.get("accepted")
                    and rev_decision.get("override_action") is not None
                ):
                    pass  # B/C already chose action
                elif (
                    action in BASE_ACTS
                    and self._last_blocked_action == action
                    and self._consec_blocked_same >= 3
                ):
                    requested = int(action)
                    gimbal = (
                        getattr(self.env, "camera_mode", "")
                        == CAMERA_MODE_FIXED_BASE_GIMBAL
                    )
                    if recovery_mode == "v2":
                        if requested in (ACTION.TURN_LEFT, ACTION.TURN_RIGHT):
                            if self._turn_recovery_stage == 0:
                                action = (
                                    ACTION.TURN_RIGHT
                                    if requested == ACTION.TURN_LEFT
                                    else ACTION.TURN_LEFT
                                )
                                recovery_kind = "opposite_turn"
                                self._turn_recovery_stage = 1
                            else:
                                action = ACTION.MOVE_FORWARD
                                recovery_kind = "forced_forward_after_turn_block"
                                self._turn_recovery_stage = 0
                        elif gimbal:
                            action = ACTION.TURN_DOWN
                            recovery_kind = "gimbal_look_down"
                            self._turn_recovery_stage = 0
                        else:
                            action = ACTION.TURN_LEFT
                            recovery_kind = "forced_turn_left"
                            self._turn_recovery_stage = 0
                    else:
                        if gimbal:
                            action = ACTION.TURN_DOWN
                            recovery_kind = "gimbal_look_down"
                        elif requested == ACTION.TURN_LEFT:
                            action = ACTION.TURN_RIGHT
                            recovery_kind = "opposite_turn"
                        elif requested == ACTION.TURN_RIGHT:
                            action = ACTION.TURN_LEFT
                            recovery_kind = "opposite_turn"
                        else:
                            action = ACTION.TURN_LEFT
                            recovery_kind = "forced_turn_left"
                    recovery_meta = {
                        "blocked_recovery": True,
                        "blocked_recovery_mode": recovery_mode,
                        "requested_action": ACTION_NAME.get(requested, str(requested)),
                        "recovery_action": ACTION_NAME.get(action, str(action)),
                        "recovery_kind": recovery_kind,
                        "consec_blocked_before": int(self._consec_blocked_same),
                        "turn_recovery_stage_after": int(self._turn_recovery_stage),
                    }
                    self.n_blocked_recovery += 1
                    self._consec_blocked_same = 0
                    self._last_blocked_action = None
                # ################################
                # ApexNav exploration_fsm: first 26 plan actions = init lookaround;
                # subsequent actions come from callActionPlanner() (real explore).
                # Phase label is FSM bookkeeping only — STOP detection must NOT
                # require phase==explore_planner (see batch/ingest).
                # ################################
                phase = (
                    "init_lookaround"
                    if step < APEXNAV_INIT_LOOKAROUND_ACTIONS
                    else "explore_planner"
                )
                # ################################
                # Bound formal explore decisions (lookaround excluded).
                # ################################
                max_explore = int(getattr(args, "max_explore_actions", 0) or 0)
                if phase == "init_lookaround":
                    self.n_init_actions += 1
                else:
                    if max_explore > 0 and self.n_explore_actions >= max_explore:
                        self.termination = "explore_budget_exhausted"
                        break
                    self.n_explore_actions += 1

                (self.out / "actions.jsonl").open("a").write(
                    json.dumps(
                        {
                            "step": step,
                            "action": action,
                            "name": ACTION_NAME.get(action, str(action)),
                            "planner_requested": ACTION_NAME.get(
                                planner_requested_action, str(planner_requested_action)
                            ),
                            "phase": phase,
                            "ros_state": self.ros_state,
                            "t": time.time(),
                            "reverse_planning_mode": self._rev_state.mode,
                            "rev_decision": rev_decision,
                            "path_geom": {
                                k: path_geom.get(k)
                                for k in (
                                    "path_behind",
                                    "behind_frac",
                                    "look_df",
                                    "look_dl",
                                    "goal_df",
                                    "nav_goal",
                                )
                            }
                            if path_geom
                            else None,
                            "nav_pose_errors": (rev_decision or {}).get("pose_errors"),
                            "nav_goal_id": (
                                (rev_decision or {}).get("nav_goal") or {}
                            ).get("goal_id")
                            or (
                                getattr(self._nav_goal, "goal_id", None)
                                if self._nav_goal is not None
                                else None
                            ),
                        }
                    )
                    + "\n"
                )
                # ################################
                # Persist hybrid / reverse planner path snapshots for ablation.
                # ################################
                if self._rev_state.planner_paths_log:
                    revplan.write_planner_paths_jsonl(
                        self.out / "planner_paths.jsonl", self._rev_state
                    )

                _pub_int(state_pub, HABITAT_STATE.ACTION_EXEC)
                exec_info = self._execute_action(action)
                if recovery_meta is not None:
                    exec_info["blocked_recovery"] = recovery_meta
                    exec_info["requested_action"] = recovery_meta["requested_action"]
                    exec_info["action_name"] = recovery_meta["recovery_action"]
                if rev_decision and rev_decision.get("accepted"):
                    exec_info["reverse_planning"] = rev_decision
                    exec_info["planner_requested_action"] = ACTION_NAME.get(
                        planner_requested_action, str(planner_requested_action)
                    )
                    if int(action) == ACTION.MOVE_BACKWARD:
                        exec_info["requested_action"] = "MOVE_BACKWARD"
                # ################################
                # Track consecutive full rejects (no motion). Truncation resets
                # the streak because the committed pose did change.
                # ACTION_FINISH only means the handler finished — not that the
                # requested yaw/translation completed.
                # ################################
                fully_blocked = bool(
                    exec_info.get("blocked")
                    and not exec_info.get("executed")
                    and not exec_info.get("truncated")
                )
                # ################################
                # Block streak for Hybrid escape (planner intent).
                # - TURN: full reject or truncate (unchanged vs hybrid_block era).
                # - FORWARD: only zero-motion full reject. Counting weak truncates
                #   armed Hybrid too early on chair_083 and lost z030 MM success;
                #   full FORWARD walls still arm Hybrid for fill_086.
                # Truncated motion with real progress still clears the streak.
                # ################################
                moved_now = float(exec_info.get("moved_m") or 0.0)
                yaw_now = abs(float(exec_info.get("yaw_delta") or 0.0))
                planner_was_turn = planner_requested_action in (
                    ACTION.TURN_LEFT,
                    ACTION.TURN_RIGHT,
                )
                planner_was_forward = int(planner_requested_action) == int(
                    ACTION.MOVE_FORWARD
                )
                turn_failed = planner_was_turn and (
                    fully_blocked or bool(exec_info.get("truncated"))
                )
                forward_failed = planner_was_forward and fully_blocked
                if (turn_failed or forward_failed) and not (
                    rev_decision
                    and rev_decision.get("accepted")
                    and int(action) == ACTION.MOVE_BACKWARD
                ):
                    self._blocked_turn_streak += 1
                elif exec_info.get("executed") and not fully_blocked:
                    if moved_now > 0.05 or yaw_now > math.radians(10):
                        self._blocked_turn_streak = 0
                # ################################
                revplan.update_after_exec(
                    self._rev_state,
                    actual_action=str(
                        exec_info.get("actual_action")
                        or exec_info.get("action_name")
                        or ""
                    ),
                    moved_m=exec_info.get("moved_m"),
                    ppo_delta=exec_info.get("ppo_delta"),
                    blocked=bool(fully_blocked or exec_info.get("blocked")),
                    x=float(self.env.base_xyz[0]),
                    z=float(self.env.base_xyz[2]),
                    yaw=float(self.env.base_yaw),
                    action_id=int(action),
                )
                # ################################
                if fully_blocked and action in BASE_ACTS and recovery_meta is None:
                    if self._last_blocked_action == action:
                        self._consec_blocked_same += 1
                    else:
                        self._consec_blocked_same = 1
                        self._last_blocked_action = action
                else:
                    self._consec_blocked_same = 0
                    self._last_blocked_action = None
                if exec_info.get("blocked"):
                    self.n_blocked_exec += 1
                if exec_info.get("truncated"):
                    self.n_truncated_exec += 1
                moved_m = float(exec_info.get("moved_m") or 0.0)
                yaw_delta = abs(float(exec_info.get("yaw_delta") or 0.0))
                self.sum_moved_m += moved_m
                self.sum_abs_yaw_delta += yaw_delta
                # ################################
                # Only translation clears escalate stage (v2). Yaw-only opposite
                # turns must NOT reset — otherwise we never reach forced MOVE_FORWARD
                # while oscillating in place (post-look / narrow-gap stuck).
                # ################################
                if moved_m > 1e-3:
                    self._turn_recovery_stage = 0
                # ################################

                # new observation after motion
                ee = self.env.observe_ee_only()
                rgb, depth = ee["ee_rgb"], ee["ee_depth"]

                # ################################
                # Same-timestep ITM ↔ RGB-D: publish /blip2/cosine_score BEFORE depth
                # so map_ros value_map update uses this frame's BLIP-2 cosine (not stale).
                # Does not reimplement value_map; only fixes publish order.
                # ################################
                cosine = -1.0
                score_list, masks, label_list = [], [], []
                rgb_vis = rgb[..., :3].copy()
                try:
                    from vlm.utils.get_itm_message import get_itm_message_cosine  # type: ignore
                    from vlm.utils.get_object_utils import get_object  # type: ignore

                    cosine = float(get_itm_message_cosine(rgb[..., :3], label, room))
                    _pub_f64(itm_score_pub, cosine)
                    rospy.sleep(0.02)
                    # ################################
                    # Use detect_label (primary + DINO synonyms) for get_object only.
                    # ################################
                    rgb_vis, score_list, masks, label_list = get_object(
                        detect_label, rgb[..., :3].copy(), detector_cfg, llm_answer
                    )
                    # ################################
                    if save_det_frames:
                        Image.fromarray(rgb_vis).save(
                            self.out / "detections" / f"frame_{step:04d}.png"
                        )
                except Exception as e:
                    (self.out / f"vlm_step_{step}_error.txt").write_text(traceback.format_exc())
                    # Perception failure is a real failure mode for this episode goal
                    self.termination = "perception_error"
                    raise RuntimeError(f"VLM/perception failed at step {step}: {e}") from e

                meta = self._publish_obs_bundle(rgb, depth, step)
                # ################################
                # VLN adapt: value_map updates inside map_ros depthPoseCallback
                # (sync with depth). vis_timer 0.25s only republishes RViz clouds —
                # waiting 0.28s/step was unnecessary (~40s+/ep). Short settle for
                # ROS callback scheduling; override with MAP_SYNC_WAIT_S.
                # ################################
                _map_wait = float(os.environ.get("MAP_SYNC_WAIT_S", "0.05"))
                if _map_wait > 0.0:
                    rospy.sleep(_map_wait)
                # ################################
                # Trajectory / diag start: published odom (default = real chassis XY).
                # Also log chassis vs camera for audits.
                # ################################
                br = meta.get("base_ros") or hab_pos_to_ros(
                    self.env.base_xyz, floor_y=self.floor_y
                ).tolist()
                self.traj_ros.append((float(br[0]), float(br[1])))

                clouds = object_clouds_from_masks(
                    depth,
                    masks,
                    self.env.camera_world_matrix(),  # optical, not render ee_T
                    hfov_deg=79.0,
                    min_depth=DEPTH_MIN,
                    max_depth=DEPTH_MAX,
                    floor_y=self.floor_y,
                )

                # ################################
                # VLN adapt: online visual confirm (pred mask+depth); publish latch.
                # ################################
                _depth_hw = np.asarray(depth)
                _h, _w = _depth_hw.shape[:2]
                K = pinhole_from_hfov(_w, _h, 79.0)
                try:
                    # ################################
                    # VLN adapt: confirm gates on ApexNav EXPL_RESULT + world XY
                    # identity (ObjectMap SEARCH preferred; no GT). Chair is COCO
                    # → YOLO primary; detector_source is informational only.
                    # ################################
                    _world_c = None
                    _bbox = None
                    _primary_mask, _pi, _ = None, None, None
                    try:
                        from .observation_metrics import best_primary_mask as _bpm

                        _primary_mask, _pi, _ = _bpm(
                            list(masks), list(label_list), list(score_list)
                        )
                    except Exception:
                        _primary_mask = None
                    if _primary_mask is not None:
                        _bbox = mask_bbox_xyxy(_primary_mask)
                        try:
                            _T = self.env.camera_world_matrix()
                            if hasattr(_T, "rotation"):
                                _R_hab = np.array(_T.rotation(), dtype=np.float64).reshape(3, 3)
                                _p_hab = np.array(
                                    [
                                        _T.translation.x,
                                        _T.translation.y,
                                        _T.translation.z,
                                    ],
                                    dtype=np.float64,
                                )
                            else:
                                _M = np.asarray(_T, dtype=np.float64).reshape(4, 4)
                                _R_hab, _p_hab = _M[:3, :3], _M[:3, 3]
                            _world_c = world_centroid_from_mask_depth(
                                _primary_mask,
                                depth,
                                intrinsics=K,
                                camera_R_ros=hab_optical_rot_to_ros(_R_hab),
                                camera_t_ros=hab_pos_to_ros(_p_hab, floor_y=self.floor_y),
                            )
                        except Exception:
                            _world_c = None
                    # ################################
                    # VLN adapt: pass ObjectMap reliable target into confirm.
                    # ################################
                    conf_out = self._confirm.update(
                        step=step,
                        depth=depth,
                        masks=masks,
                        label_list=label_list,
                        score_list=score_list,
                        intrinsics=K,
                        observation_id=f"step_{step}",
                        expl_result=self.expl_result,
                        world_centroid=_world_c,
                        bbox_xyxy=_bbox,
                        image_hw=(_h, _w),
                        detector_source="yolo_or_dino_via_get_object",
                        detected_class=str(label),
                        objectmap_reliable=self._objectmap_reliable,
                        object_cluster_id=self._objectmap_cluster_id,
                        fused_class_confidence=self._objectmap_fused_conf,
                        object_world_xy=self._objectmap_world_xy,
                        objectmap_observation_num=self._objectmap_obs_n,
                    )
                    # ################################
                    self._last_pred_metrics = conf_out.get("metrics")
                    self._last_confirm_diag = conf_out.get("diag")
                    # ################################
                    # Arm settle LOOKs after first near-ok for 2-of-3.
                    # ################################
                    _m = conf_out.get("metrics") or {}
                    if (
                        conf_out.get("frame_ok")
                        and _m.get("ok")
                        and float(_m.get("median_distance_m") or 99.0) <= 1.0
                        and int(conf_out.get("n_ok_in_window") or 0) == 1
                        and not self._online_confirmed
                    ):
                        self._confirm_settle_looks_left = max(
                            int(self._confirm_settle_looks_left), 2
                        )
                    # ################################
                    if conf_out.get("confirmed") and not self._online_confirmed:
                        self._online_confirmed = True
                        # ################################
                        # VLN adapt: latch force-STOP for next loop (idempotent).
                        # Clears Hybrid A* so plant_011-style override cannot run.
                        # ################################
                        self._force_confirmed_stop = True
                        try:
                            self._rev_state.pending_hybrid_actions.clear()
                        except Exception:
                            pass
                        _cb = Bool()
                        _cb.data = True
                        target_confirmed_pub.publish(_cb)
                        (self.out / "target_confirmed.json").write_text(
                            json.dumps(
                                {
                                    "step": step,
                                    "metrics": conf_out.get("metrics"),
                                    "n_ok_in_window": conf_out.get("n_ok_in_window"),
                                    "frame_reason": conf_out.get("frame_reason"),
                                    "expl_result": self.expl_result,
                                    "objectmap_reliable": self._objectmap_reliable,
                                    "objectmap_cluster_id": self._objectmap_cluster_id,
                                    "objectmap_fused_conf": self._objectmap_fused_conf,
                                    "diag": conf_out.get("diag"),
                                },
                                indent=2,
                            )
                        )
                except Exception:
                    (self.out / f"confirm_step_{step}_error.txt").write_text(
                        traceback.format_exc()
                    )

                # Offline GT observation (eval-only; never feeds STOP)
                if getattr(self, "_enable_semantic_eval", False):
                    try:
                        ee_full = ee
                        if "ee_semantic" not in ee_full:
                            ee_full = self.env.observe_ee_only()
                        sem = ee_full.get("ee_semantic")
                        if sem is not None:
                            if not hasattr(self, "_gt_semantic_ids"):
                                self._gt_semantic_ids = self._collect_gt_semantic_ids(
                                    hm3d_object_category
                                )
                            if self._gt_semantic_ids:
                                gt_sc = score_frame_gt(
                                    sem,
                                    depth,
                                    list(self._gt_semantic_ids),
                                    intrinsics=K,
                                    visible_ratio_min=float(
                                        getattr(args, "mm_visible_ratio_min", 0.001)
                                    ),
                                    distance_max_m=float(
                                        getattr(args, "mm_distance_max_m", 1.0)
                                    ),
                                )
                                if gt_sc.get("observation_ok"):
                                    self._any_gt_observation_ok = True
                                self._latest_gt_frame = {
                                    "step": step,
                                    "score": gt_sc,
                                }
                    except Exception:
                        (self.out / f"gt_eval_step_{step}_error.txt").write_text(
                            traceback.format_exc()
                        )

                # ################################
                # First explore planner step: dump map / frontier / A* diagnostics.
                # ################################
                if phase == "explore_planner" and not self._first_plan_diag_done:
                    try:
                        assert self.map_listener is not None
                        chassis = meta.get("base_ros_chassis") or br
                        self.first_plan_diag = analyze_map_listener(
                            self.map_listener,
                            base_ros_xy=(float(br[0]), float(br[1])),
                            base_yaw_ros=float(meta.get("base_yaw_ros", 0.0)),
                            out_dir=self.out / "planner_first_call_diag",
                        )
                        self.first_plan_diag["diag_kind"] = (
                            "python_approx_frontier_astar_NOT_native_cpp_planner"
                        )
                        self.first_plan_diag["odom_xy_source"] = meta.get("odom_xy_source")
                        self.first_plan_diag["chassis_ros_xy"] = [
                            float(chassis[0]),
                            float(chassis[1]),
                        ]
                        self.first_plan_diag["published_odom_xy"] = [
                            float(br[0]),
                            float(br[1]),
                        ]
                        self.first_plan_diag["publish_meta"] = meta
                        self.first_plan_diag["expl_result"] = self.expl_result
                        self.first_plan_diag["final_state"] = self.final_state
                        self.first_plan_diag["planner_action"] = ACTION_NAME.get(
                            action, str(action)
                        )
                        self.first_plan_diag["floor_y_hab"] = float(self.floor_y)
                        self.first_plan_diag["camera_ros_z_agl"] = (
                            float(meta["camera_ros"][2]) if meta.get("camera_ros") else None
                        )
                        (self.out / "planner_first_call_diag" / "first_plan_diag.json").write_text(
                            json.dumps(self.first_plan_diag, indent=2)
                        )
                    except Exception:
                        (self.out / "planner_first_call_diag_error.txt").write_text(
                            traceback.format_exc()
                        )
                    self._first_plan_diag_done = True
                msg = MultipleMasksWithConfidence()
                msg.point_clouds = clouds
                msg.confidence_scores = [float(s) for s in score_list]
                msg.label_indices = [int(x) for x in label_list]
                cld_pub.publish(msg)

                # ################################
                # Demo / third / map frames: only when SAVE_DEMO_FRAMES=1.
                # Formal 1000-ep keeps these off (SKIP_DEMO alone was insufficient).
                # ################################
                third = None
                map_stats = {}
                map_rgb = np.full((240, 320, 3), 255, dtype=np.uint8)
                if save_demo_frames:
                    try:
                        third = self.env.observe_third_only()
                        Image.fromarray(third[..., :3]).save(
                            self.out / "third" / f"frame_{step:04d}.png"
                        )
                    except Exception:
                        third = np.zeros((720, 1280, 3), dtype=np.uint8)
                    try:
                        assert self.map_listener is not None
                        yaw_ros = float(meta.get("base_yaw_ros", self.env.base_yaw))
                        plan_xy = self._refresh_astar_plan_ros()
                        gyaw = None
                        if self._nav_goal is not None:
                            gyaw = getattr(self._nav_goal, "yaw_ros", None)
                        map_rgb = self.map_listener.render_panel(
                            size=(320, 240),
                            robot_xy=(float(br[0]), float(br[1])),
                            robot_yaw=yaw_ros,
                            traj_xy=list(self.traj_ros),
                            plan_xy=list(plan_xy),
                            goal_yaw_ros=gyaw,
                            target_label=str(label),
                            value_score=float(cosine) if cosine >= 0.0 else None,
                            show_legend=True,
                        )
                        map_stats = self.map_listener.stats()
                        Image.fromarray(map_rgb).save(
                            self.out / "maps" / f"frame_{step:04d}.png"
                        )
                    except Exception:
                        map_rgb = np.full((240, 320, 3), 255, dtype=np.uint8)
                        (self.out / f"map_step_{step}_error.txt").write_text(
                            traceback.format_exc()
                        )
                    try:
                        # ################################
                        # VLN adapt: Demo HUD — position/yaw reach vs action.
                        # ################################
                        _pe = (rev_decision or {}).get("pose_errors") or {}
                        self._last_nav_pose_errors = _pe
                        _act = ACTION_NAME.get(action, str(action))
                        _extra = (
                            f"pos_err={_pe.get('position_error_m')}m "
                            f"yaw_err={_pe.get('yaw_error_deg')}deg "
                            f"pos_ok={_pe.get('position_reached')} "
                            f"yaw_ok={_pe.get('orientation_reached')} "
                            f"act={_act}"
                            if _pe
                            else f"act={_act}"
                        )
                        demo = compose_frame(
                            third[..., :3]
                            if third is not None
                            else np.zeros((720, 1280, 3), dtype=np.uint8),
                            np.asarray(rgb_vis)[..., :3],
                            map_rgb,
                            goal=str(ep.get("object_category", label)),
                            step=step,
                            action=_act,
                            phase=phase,
                            control_mode=MODE_KINEMATIC,
                            status=self.termination
                            if self.termination != "not_finished"
                            else "running",
                            extra_banner=_extra,
                        )
                        Image.fromarray(demo).save(
                            self.out / "demo" / f"frame_{step:04d}.png"
                        )
                        Image.fromarray(demo).save(
                            self.out / "demo" / "last_compose.png"
                        )
                    except Exception:
                        (self.out / f"demo_step_{step}_error.txt").write_text(
                            traceback.format_exc()
                        )
                else:
                    # Still refresh A* plan for steps.jsonl audit without rendering.
                    try:
                        self._refresh_astar_plan_ros()
                        if self.map_listener is not None:
                            map_stats = self.map_listener.stats()
                    except Exception:
                        pass

                # ################################
                # Eval-only distances (do not feed planner / STOP):
                # primary = camera optical → nearest VIEW_POINT (3D);
                # chassis-horizontal VIEW_POINTS + object-center kept as diagnostics.
                # ################################
                cam_T_eval = self.env.camera_world_matrix()
                cam_xyz_eval = np.array(
                    [
                        float(cam_T_eval.translation.x),
                        float(cam_T_eval.translation.y),
                        float(cam_T_eval.translation.z),
                    ],
                    dtype=np.float64,
                )
                dtg = goal_distance(
                    cam_xyz_eval,
                    ep["goals"],
                    distance_to=DIST_CAMERA_VIEW_POINTS_3D,
                )
                dtg_chassis_h = goal_distance(
                    self.env.base_xyz,
                    ep["goals"],
                    distance_to=DIST_CHASSIS_VIEW_POINTS_HORIZONTAL,
                )
                dtg_point = goal_distance(
                    self.env.base_xyz, ep["goals"], distance_to=DIST_POINT
                )
                # ################################
                rec = {
                    "step": step,
                    "planner_action": action,
                    "planner_action_name": ACTION_NAME.get(action, str(action)),
                    # ################################
                    "planner_requested_action": ACTION_NAME.get(
                        planner_requested_action, str(planner_requested_action)
                    ),
                    "reverse_planning_mode": self._rev_state.mode,
                    "path_geom": self._last_path_geom or None,
                    "rev_decision": rev_decision,
                    "blocked_turn_streak": int(self._blocked_turn_streak),
                    # ################################
                    "phase": phase,
                    "action_source": (
                        "reverse_planning_override"
                        if (
                            rev_decision
                            and rev_decision.get("accepted")
                            and rev_decision.get("override_action") is not None
                        )
                        else "apexnav_/habitat/plan_action"
                    ),
                    "ros_state": self.ros_state,
                    "final_state": self.final_state,
                    "expl_result": self.expl_result,
                    "exec": exec_info,
                    "publish_meta": meta,
                    "itm_cosine": cosine,
                    "n_detections": len(score_list),
                    "distance_to_goal_eval_only": dtg,
                    "distance_to_goal_camera_viewpoints_3d_eval_only": dtg,
                    "distance_to_goal_chassis_viewpoints_horizontal_eval_only": dtg_chassis_h,
                    "distance_to_goal_point_eval_only": dtg_point,
                    "distance_to_goal_mode": DIST_CAMERA_VIEW_POINTS_3D,
                    "camera_xyz_hab_eval": [
                        float(cam_xyz_eval[0]),
                        float(cam_xyz_eval[1]),
                        float(cam_xyz_eval[2]),
                    ],
                    "map_stats": map_stats,
                    # ################################
                    # Demo overlay audit: latest A* path used on map panel.
                    # ################################
                    "astar_plan_ros": [[float(x), float(y)] for x, y in self.plan_ros],
                    "base": {
                        "x": float(self.env.base_xyz[0]),
                        "y": float(self.env.base_xyz[1]),
                        "z": float(self.env.base_xyz[2]),
                        "yaw": float(self.env.base_yaw),
                    },
                    "arm": self.env.arm_q.tolist(),
                    "control_mode": MODE_KINEMATIC,
                    # ################################
                    # VLN adapt: MM online confirm fields (pred-only).
                    # ################################
                    "online_target_confirmed": bool(self._online_confirmed),
                    "pred_observation_metrics": self._last_pred_metrics,
                    "confirm_diag": getattr(self, "_last_confirm_diag", None),
                    # ################################
                    # VLN adapt: ObjectMap reliable target snapshot (STOP alignment).
                    # ################################
                    "objectmap_reliable": self._objectmap_reliable,
                    "objectmap_cluster_id": self._objectmap_cluster_id,
                    "objectmap_fused_conf": self._objectmap_fused_conf,
                    "objectmap_obs_n": self._objectmap_obs_n,
                    "objectmap_world_xy": self._objectmap_world_xy,
                    # ################################
                    "metric_version": MM_METRIC_VERSION,
                }
                self.log.append(rec)
                (self.out / "steps.jsonl").write_text(
                    "\n".join(json.dumps(x) for x in self.log) + "\n"
                )

                _pub_int(state_pub, HABITAT_STATE.ACTION_FINISH)

                # ################################
                # Blocked/truncated actions are reported upward; do NOT abort the
                # episode. Planner receives ACTION_FINISH and may replan.
                # Only a fully rejected action with no motion sets blocked=True
                # without executed; truncated still advances the committed pose.
                # ################################
                if action == ACTION.STOP:
                    # Clear stale Hybrid A* queue on terminal STOP.
                    try:
                        self._rev_state.pending_hybrid_actions.clear()
                    except Exception:
                        pass
                    if self._online_confirmed:
                        self.termination = "target_confirmed_stop"
                    else:
                        self.termination = "planner_stop"
                    # ################################
                    # VLN adapt: always freeze STOP evidence (not gated on GT
                    # cache). SAVE_STOP_EVIDENCE independent of SAVE_DEMO_FRAMES.
                    # ################################
                    if getattr(self, "_latest_gt_frame", None) is not None:
                        self._stop_frame_gt = self._latest_gt_frame.get("score")
                    if save_stop_evidence or save_demo_frames:
                        self._save_stop_evidence(
                            step=step,
                            rgb=rgb,
                            depth=depth,
                            rgb_vis=rgb_vis,
                            masks=masks,
                            label_list=label_list,
                            score_list=score_list,
                            br=br,
                            meta=meta,
                            label=label,
                            cosine=cosine,
                            action_name=ACTION_NAME.get(action, str(action)),
                            phase=phase,
                        )
                    break
                if dtg is not None and dtg <= success_distance and len(score_list) > 0:
                    # Legacy diagnostic only — not MM success / not online STOP.
                    rec["near_goal_and_detection"] = True
                step += 1
                if step >= args.max_steps:
                    self.termination = "step_budget_exhausted"
                    # ################################
                    # VLN adapt: freeze evidence on budget exhaust too (sofa/toilet).
                    # ################################
                    if save_stop_evidence or save_demo_frames:
                        try:
                            if getattr(self, "_latest_gt_frame", None) is not None:
                                self._stop_frame_gt = self._latest_gt_frame.get("score")
                            self._save_stop_evidence(
                                step=step,
                                rgb=rgb,
                                depth=depth,
                                rgb_vis=rgb_vis,
                                masks=masks,
                                label_list=label_list,
                                score_list=score_list,
                                br=br,
                                meta=meta,
                                label=label,
                                cosine=cosine,
                                action_name=ACTION_NAME.get(action, str(action)),
                                phase=phase,
                            )
                        except Exception:
                            (self.out / "budget_evidence_error.txt").write_text(
                                traceback.format_exc()
                            )
                    break
                rate.sleep()

            _pub_int(state_pub, HABITAT_STATE.EPISODE_FINISH)
            if self.termination == "not_finished":
                self.termination = "completed_without_stop"

        except Exception as e:
            status = "failed"
            error = f"{type(e).__name__}: {e}"
            (self.out / "error.log").write_text(traceback.format_exc())
            if self.termination == "not_finished":
                self.termination = "exception"
        finally:
            if self.env is not None:
                try:
                    self.env.close()
                except Exception:
                    pass

        elapsed = time.time() - t0
        # Evaluate (GT only for metrics; VIEW_POINTS matches Habitat ObjectNav)
        final_dtg = None
        final_dtg_point = None
        if self.log:
            final_dtg = self.log[-1].get("distance_to_goal_eval_only")
            final_dtg_point = self.log[-1].get("distance_to_goal_point_eval_only")
        map_ok = False
        map_final = {}
        if self.map_listener is not None:
            map_ok = bool(self.map_listener.has_map())
            map_final = self.map_listener.stats()
        entered_explore = self.n_explore_actions > 0
        # ################################
        # VLN adapt: budget + motion + spawn fields for Cursor B ingest.
        # ################################
        init_pen = getattr(self, "_initial_penetration", None) or {}
        spawn_status = (
            "invalid_initial_penetration"
            if bool(init_pen.get("initial_penetration"))
            else ("ok" if init_pen else None)
        )
        summary = {
            "status": status,
            "run_id": self.run_id,
            "control_mode": MODE_KINEMATIC,
            "apexnav_planner": "exploration_node_real",
            "scripted_policy_used": False,
            "termination": self.termination,
            "error": error,
            "elapsed_sec": elapsed,
            "n_steps": len(self.log),
            "seen_plan_actions": self.seen_action_ids,
            "n_init_lookaround_actions": self.n_init_actions,
            "n_explore_planner_actions": self.n_explore_actions,
            "entered_callActionPlanner": entered_explore,
            "apexnav_init_lookaround_budget": APEXNAV_INIT_LOOKAROUND_ACTIONS,
            "max_steps": int(getattr(args, "max_steps", 0) or 0),
            "max_explore_actions": int(getattr(args, "max_explore_actions", 0) or 0),
            "effective_budget": {
                "max_steps": int(getattr(args, "max_steps", 0) or 0),
                "max_explore_actions": int(getattr(args, "max_explore_actions", 0) or 0),
                "n_init_lookaround_actions": self.n_init_actions,
                "n_explore_planner_actions": self.n_explore_actions,
                "n_blocked_recovery": self.n_blocked_recovery,
                "termination": self.termination,
            },
            "sum_moved_m": float(self.sum_moved_m),
            "sum_abs_yaw_delta": float(self.sum_abs_yaw_delta),
            "n_blocked_exec": int(self.n_blocked_exec),
            "n_truncated_exec": int(self.n_truncated_exec),
            "n_blocked_recovery": int(self.n_blocked_recovery),
            "blocked_recovery_mode": str(
                getattr(args, "blocked_recovery_mode", "legacy") or "legacy"
            ),
            "spawn_status": spawn_status,
            "spawn": self.spawn_info,
            "adapted_episode": bool(
                self.spawn_info.get("adapted_episode") if self.spawn_info else False
            ),
            "robot_scale": float(getattr(self.env, "robot_scale", 1.0)) if self.env else float(getattr(args, "robot_scale", 1.0)),
            "scale_tag": getattr(self.env, "scale_tag", "robot_scale_1x_real") if self.env else "robot_scale_1x_real",
            "urdf": getattr(self.env, "urdf", args.urdf) if self.env else args.urdf,
            "footprint": getattr(self.env, "footprint", None) if self.env else None,
            # ################################
            # Default planning: inf020_soft030; soft010/legacy018 only if explicitly overridden.
            # ################################
            "planner_inflation_note": (
                "Default INFLATION_PROFILE=inf020_soft030 (hard 0.20 + soft R=0.30/w=2.0 + lock); "
                "inf020_soft010/legacy018 are historical reproduce only. Planner success ≠ scaled footprint safety."
            ),
            "online_grid_map": {
                "has_data": map_ok,
                "has_value_map": bool(
                    self.map_listener.has_value_map() if self.map_listener else False
                ),
                "last_cosine": (
                    self.map_listener.last_cosine if self.map_listener else None
                ),
                "stats": map_final,
                "note": "Demo overlays /grid_map/value_map (ApexNav.rviz yellow→red) on free cells",
            },
            "floor_y_hab": float(self.floor_y),
            "ros_z_mode": "hab_y_minus_floor_y_agl",
            "first_plan_diag": self.first_plan_diag,
            "final_distance_to_goal_eval_only": final_dtg,
            "final_distance_to_goal_point_eval_only": final_dtg_point,
            "final_distance_to_goal_chassis_viewpoints_horizontal_eval_only": (
                self.log[-1].get("distance_to_goal_chassis_viewpoints_horizontal_eval_only")
                if self.log
                else None
            ),
            "distance_to_goal_mode": DIST_CAMERA_VIEW_POINTS_3D,
            "success_claimed": False,  # never claim ObjectNav success without official evaluator
            "near_goal": bool(final_dtg is not None and final_dtg <= args.success_distance),
            # ################################
            # VLN adapt: MM-SR v1 fields (formal). Legacy near_goal/sr_proxy = archive only.
            # ################################
            "metric_version": MM_METRIC_VERSION,
            "online_target_confirmed": bool(getattr(self, "_online_confirmed", False)),
            "pred_observation_metrics_final": getattr(self, "_last_pred_metrics", None),
            "mm_eval": evaluate_episode_mm(
                termination=self.termination,
                online_confirmed=bool(getattr(self, "_online_confirmed", False)),
                stop_safe=True,  # collision gate already blocked unsafe commits
                stop_frame_gt=getattr(self, "_stop_frame_gt", None),
                any_frame_observation_ok=bool(
                    getattr(self, "_any_gt_observation_ok", False)
                ),
                evidence_missing=bool(
                    self.termination
                    in ("target_confirmed_stop", "planner_stop")
                    and getattr(self, "_stop_frame_gt", None) is None
                    and getattr(self, "_enable_semantic_eval", False)
                ),
            ),
            "mm_success": None,  # filled from mm_eval below
            "observation_success": bool(
                getattr(self, "_any_gt_observation_ok", False)
            ),
            "locomanip_commit": LOCOMANIP_COMMIT,
            "out_dir": str(self.out),
            "executor_version": EXECUTOR_VERSION,
            "camera_mode": getattr(self.env, "camera_mode", None) if self.env else getattr(args, "camera_mode", None),
            "look_backend": self._look_backend,
            "exec_backend": self._exec_backend,
            # ################################
            "reverse_planning": {
                "mode": self._rev_state.mode,
                "n_reverse_actions": int(self._rev_state.n_reverse_actions),
                "sum_reverse_m": float(self._rev_state.sum_reverse_m),
                "n_gear_switches": int(self._rev_state.n_gear_switches),
                "n_hybrid_calls": int(self._rev_state.n_hybrid_calls),
                "n_hybrid_fail": int(self._rev_state.n_hybrid_fail),
                "n_path_guided_reverse": int(self._rev_state.n_path_guided_reverse),
                "blocked_turn_streak_final": int(self._blocked_turn_streak),
                "note": (
                    "A=2D A* baseline; B=path-guided PPO reverse; "
                    "C=PPO-primitive Hybrid A* lattice (not KinoAstar/Reeds-Shepp)"
                ),
            },
            # ################################
            "simulated_gimbal": bool(getattr(self.env, "simulated_gimbal", False)) if self.env else False,
            "camera_mode_meta": getattr(self, "_camera_mode_meta", None),
            "initial_penetration": getattr(self, "_initial_penetration", None),
            "camera_runtime": camera_mode_summary(self.env) if self.env else None,
            "notes": [
                # ################################
                # VLN adapt: bump note with floor-support loosen (v1.2.1).
                # ################################
                "Executor kinematic_collision_v1.2.1: probe/commit; start/first_blocking/committed contacts logged.",
                "Wheel support requires upright normal (SUPPORT_NORMAL_Y_MIN=0.25); vs_stage alone does not exempt side hits.",
                "ApexNav primary camera_mode=fixed_base_gimbal (simulated_gimbal); LOOK does not move optical center.",
                "Default LOOK_BACKEND=ppo_ee_rpy; EXEC_BACKEND=ppo_chassis (MuJoCo vel_cmd unit segments + Habitat probe).",
                "legacy_arm_look keeps joint3 LOOK for old-result review only.",
                "F0/expand affect map query only — do not exempt execution collision.",
                "Initial EE uses ARM_APEXNAV_INIT FK (height × robot_scale); runtime sensor_pose is full SE3.",
                "ROS Z = Habitat AGL (hab_y - floor_y) so ApexNav map_ros height filter [0.28,1.18] matches furniture.",
                "Formal metric_version=mm_v1: MM-Success = confirmed STOP ∧ GT obs ∧ safe.",
                "Online STOP uses pred mask+depth only; Habitat semantic is eval-only.",
                "VIEW_POINTS / near_goal / sr_proxy are archive diagnostics — not formal MM-SR.",
                "ACTION_FINISH means handler done, not that requested yaw/translation completed.",
                "Blocked-recovery LOOK/opposite-turn after 3 identical full rejects; counts against budget.",
                "Initial penetration → spawn_status=invalid_initial_penetration; do not enlarge contact tolerance.",
                "URDF Z-up→Habitat Y-up via Ry(-90)*Rx(-90); wheels snapped to floor_y.",
                "Init lookaround ≠ adaptive explore; explore starts after 26 FSM init actions.",
                "SAVE_DEMO_FRAMES=0 skips third/demo/map frame IO (formal 1000-ep).",
                "scaled_robot_proxy_* results are Habitat adapter proxies — NOT real Ranger+CR10 scores.",
            ],
            "initial_camera": {
                "config": "ARM_APEXNAV_INIT",
                "record_dir": str(self.out / "camera_init"),
                "cam_height_target_m": getattr(self.env, "cam_height_target_m", None) if self.env else None,
            },
            "demo": {
                "layout": "16:9 third + EE semantic + /grid_map",
                "frames_dir": str(self.out / "demo"),
                "save_demo_frames": bool(int(getattr(args, "save_demo_frames", 0))),
            },
        }
        summary["mm_success"] = (summary.get("mm_eval") or {}).get("mm_success")
        (self.out / "summary.json").write_text(json.dumps(summary, indent=2))
        # ################################
        # Evidence meta: code version + fixed experiment knobs (repeatability).
        # ################################
        import subprocess

        def _git_sha(cwd: str) -> Optional[str]:
            try:
                r = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                return r.stdout.strip() if r.returncode == 0 else None
            except Exception:
                return None

        repo_root = str(Path(__file__).resolve().parents[2])
        native_diag = self.out / "native_diag"
        pipe_n = 0
        plan_n = 0
        if (native_diag / "map_pipeline_diag.jsonl").is_file():
            pipe_n = sum(
                1
                for l in (native_diag / "map_pipeline_diag.jsonl").read_text().splitlines()
                if l.strip()
            )
        if (native_diag / "native_plan_diag.jsonl").is_file():
            plan_n = sum(
                1
                for l in (native_diag / "native_plan_diag.jsonl").read_text().splitlines()
                if l.strip()
            )
        (self.out / "process_meta.json").write_text(
            json.dumps(
                {
                    "expected_cleanup_abort": "habitat Simulator.close may SIGABRT/134",
                    "task_status_file": "summary.json",
                    "git_sha_vln": _git_sha(repo_root),
                    "locomanip_commit": LOCOMANIP_COMMIT,
                    "robot_scale": float(getattr(args, "robot_scale", 1.0)),
                    "scene_filter": getattr(args, "scene_filter", None),
                    "category_filter": getattr(args, "category_filter", None),
                    "episode_id": getattr(args, "episode_id", None),
                    "force_spawn_json": getattr(args, "force_spawn_json", None),
                    "ppo_raise_json": getattr(args, "ppo_raise_json", None),
                    "look_backend": getattr(args, "look_backend", None),
                    "ppo_look_dir": getattr(args, "ppo_look_dir", None),
                    "exec_backend": getattr(args, "exec_backend", None),
                    "ppo_chassis_dir": getattr(args, "ppo_chassis_dir", None),
                    "max_steps": getattr(args, "max_steps", None),
                    "max_explore_actions": getattr(args, "max_explore_actions", None),
                    "camera_mode": getattr(args, "camera_mode", None),
                    "executor_version": EXECUTOR_VERSION,
                    "code_git_sha": _git_sha(repo_root),
                    "seed_note": "episode+force_spawn pin pose; Habitat RNG seed not separately pinned",
                    "pipeline_depth_frames": pipe_n,
                    "plan_diag_n": plan_n,
                    "yaw_step_deg_expected": 30,
                    "inflation_profile_env": os.environ.get("INFLATION_PROFILE", ""),
                    "n_blocked_recovery": self.n_blocked_recovery,
                    "sum_moved_m": self.sum_moved_m,
                    "sum_abs_yaw_delta": self.sum_abs_yaw_delta,
                },
                indent=2,
            )
        )
        return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out_dir", default=os.path.join(DEFAULT_OUT_DIR, "apexnav_real"))
    p.add_argument("--run_id", default="")
    p.add_argument("--urdf", default=URDF_HABITAT)
    # ################################
    # 1.0 = real Ranger pin; 0.7 = scaled_robot_proxy_070 (adapter URDF only).
    # ################################
    p.add_argument("--robot_scale", type=float, default=1.0)
    # ################################
    # Camera deployment: ApexNav primary = fixed_base_gimbal (simulated_gimbal).
    # fixed_base for VLFM-like; legacy_arm_look for old-result review only.
    # ################################
    p.add_argument(
        "--camera_mode",
        default=CAMERA_MODE_FIXED_BASE_GIMBAL,
        choices=[
            CAMERA_MODE_FIXED_BASE,
            CAMERA_MODE_FIXED_BASE_GIMBAL,
            CAMERA_MODE_LEGACY_ARM_LOOK,
        ],
    )
    p.add_argument(
        "--force_spawn_json",
        default="",
        help="Reuse start_pose.json spawn for fair scale A/B (same episode start).",
    )
    # ################################
    # MuJoCo teleop-PPO raise result JSON (arm_q_final); Habitat only syncs joints.
    # ################################
    # Default: host teleop-PPO Z-raise JSON (z_hold=0.40). Empty disables raise.
    # ################################
    p.add_argument(
        "--ppo_raise_json",
        default="/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage410d_z040.json",
    )
    # ################################
    # Default LOOK = ppo_ee_rpy (trained EE pitch). Use gimbal for legacy optical.
    # ppo_look_dir: host-written look_up.json / look_down.json from look_bundle.
    # ################################
    p.add_argument(
        "--look_backend",
        default=LOOK_BACKEND_PPO_EE_RPY,
        choices=list(LOOK_BACKENDS),
        help="LOOK_UP/DOWN: simulated gimbal vs teleop-PPO EE orientation.",
    )
    p.add_argument(
        "--ppo_look_dir",
        default="/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_look_bundle_model9999",
        help="Directory with look_up.json / look_down.json (arm_q_final) for ppo_ee_rpy.",
    )
    # ################################
    # Chassis low-level: ppo_chassis replays host MuJoCo vel_cmd unit segments.
    # ################################
    p.add_argument(
        "--exec_backend",
        default=EXEC_BACKEND_PPO_CHASSIS,
        choices=list(EXEC_BACKENDS),
        help="MOVE/TURN: kinematic SE2 teleport vs teleop-PPO chassis segments.",
    )
    p.add_argument(
        "--ppo_chassis_dir",
        default=DEFAULT_PPO_CHASSIS_DIR,
        help="Directory with move_forward/turn_left/turn_right.json for ppo_chassis.",
    )
    p.add_argument("--gpu", type=int, default=0)
    # ################################
    # Formal MM defaults: 500 total / 474 explore (26 init). Smoke may override lower.
    # ################################
    p.add_argument("--max_steps", type=int, default=500)
    p.add_argument("--max_explore_actions", type=int, default=474)
    # ################################
    # VLN adapt: MM formal flags (demo cost + semantic eval + confirm thresholds).
    # ################################
    p.add_argument("--save_demo_frames", type=int, default=0)
    # ################################
    # VLN adapt: STOP evidence even when SAVE_DEMO_FRAMES=0 (formal batch).
    # ################################
    p.add_argument("--save_stop_evidence", type=int, default=1)
    p.add_argument("--save_detection_frames", type=int, default=0)
    # ################################
    # VLN adapt (perf): per-step rgb_ee/depth_ee PNG (0=off; ROS publish unchanged).
    # ################################
    p.add_argument("--save_step_frames", type=int, default=0)
    # ################################
    # VLN adapt (perf): init third/side/top + raise traj frames (formal 0).
    # ################################
    p.add_argument("--save_init_diag", type=int, default=0)
    # ################################
    p.add_argument("--enable_semantic_eval", type=int, default=1)
    p.add_argument("--mm_visible_ratio_min", type=float, default=0.001)
    p.add_argument("--mm_distance_max_m", type=float, default=1.0)
    p.add_argument("--mm_confirm_window", type=int, default=3)
    p.add_argument("--mm_confirm_need", type=int, default=2)
    # ################################
    # Blocked-exec recovery: legacy = pre-B-V2 gimbal-first; v2 = opposite→forced_forward.
    # Default stays legacy until joint verification sets the deploy default.
    # ################################
    p.add_argument(
        "--blocked_recovery_mode",
        default="legacy",
        choices=["legacy", "v2"],
        help="Chassis blocked recovery policy after ≥3 identical full rejects.",
    )
    # ################################
    # Default C = PPO Hybrid A* reverse lattice. Historical A|B for reproduce.
    # ################################
    p.add_argument(
        "--reverse_planning_mode",
        default=revplan.MODE_C,
        choices=list(revplan.MODES),
        help="A=baseline 2D A*; B=path-guided reverse; C=PPO Hybrid A* lattice (default).",
    )
    p.add_argument("--success_distance", type=float, default=1.0)
    p.add_argument("--handshake_timeout_s", type=float, default=120.0)
    p.add_argument("--action_timeout_s", type=float, default=90.0)
    p.add_argument(
        "--objectnav_root",
        default="/media/ubuntu/D/VLN_shared/datasets/objectnav/hm3d/v2",
    )
    p.add_argument(
        "--hm3d_root",
        default="/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d/val",
    )
    p.add_argument("--scene_filter", default="TEEsavR23oF")
    p.add_argument("--category_filter", default="chair")
    # ################################
    # Default eid 4: more open TEEsav floor start vs eid 3 bedroom (prior free≈6).
    # ################################
    p.add_argument("--episode_id", default="4")
    p.add_argument("--detector_cfg", default="yolo")
    p.add_argument(
        "--llm_answer_path",
        default="/workspace/VLN_Mobilemanipulator/baselines/ApexNav/llm/answers/llm_answer_hm3d.txt",
    )
    p.add_argument(
        "--llm_response_path",
        default="/workspace/VLN_Mobilemanipulator/baselines/ApexNav/llm/answers/llm_response_list.txt",
    )
    args = p.parse_args(argv)
    # Ensure ApexNav python modules importable (prefer catkin build path symlink)
    for apex in (
        "/workspace/ApexNav",
        "/workspace/VLN_Mobilemanipulator/baselines/ApexNav",
    ):
        if Path(apex).is_dir() and apex not in sys.path:
            sys.path.insert(0, apex)
            break
    try:
        summary = ApexNavRangerBridge(args).run()
        print(json.dumps(summary, indent=2))
        return 0 if summary.get("status") == "ok" else 1
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
