"""Pinned versions and frame/joint constants for RangerBox-CR10 Habitat adapter.

Sources (do not invent numbers):
- LocoManip_Lab branch `rangercr10-teleop`
- URDF / ARM_DEFAULT pin: stage 4.10d commit `ec5fd65` (D455 top mount)
- Default teleop PPO: published `models/ranger_cr10/model_9999.pt`
  (tag `ranger-cr10-model-9999`, commit `6772068`)
"""

from __future__ import annotations

# ---- pinned upstream ----
LOCOMANIP_REPO = "/home/ubuntu/locomani/LocoManip_Lab"
LOCOMANIP_BRANCH = "rangercr10-teleop"
# ################################
# URDF + ARM_DEFAULT pin (stage 4.10d). Do NOT mix with stage45j side-mount URDF.
# Default PPO weight is the published model_9999 (below); historical stage410d /
# stage45j checkpoints remain selectable via POLICY / --policy.
# ################################
LOCOMANIP_COMMIT = "ec5fd6584bd3d562812c12ef2d8e2f87fba98175"
LOCOMANIP_HEAD_READ = "2d6d1f526c32b0f2965fdf624840155cf96ad586"
LOCOMANIP_ARM_SOURCE = (
    "ranger_policy.py ARM_DEFAULT + ranger_cr10_articulation_cfg init_state (stage 4.10)"
)
# ################################
# VLN adapt: default teleop PPO → LocoManip published model_9999 baseline.
# Relative to LOCOMANIP_REPO / --loco_root. Companion params/agent.yaml sits
# next to the checkpoint (used by Isaac OnPolicyRunner loaders; MuJoCo
# deploy load_actor hardcodes the same 117→512-256-128→8 MLP).
# ################################
DEFAULT_TELEOP_CKPT = "models/ranger_cr10/model_9999.pt"
DEFAULT_TELEOP_CKPT_RELEASE_TAG = "ranger-cr10-model-9999"
DEFAULT_TELEOP_CKPT_RELEASE_COMMIT = "677206834f617c14f92b8782eb6247ac522e3df7"
DEFAULT_TELEOP_CKPT_SHA256 = (
    "94ffb7af2f9d0d8864920fb2a38f799938f2b7afffe8c7a75a1050057a5d7ce5"
)
DEFAULT_TELEOP_CKPT_PARAMS = "models/ranger_cr10/params/agent.yaml"
# ################################
# VLN adapt: Stage 4.16 precision home (model_18000). Same 117D/8D/0.25 interface;
# joint/TCP defaults differ from Stage 4.10d — must not mix with model_9999 bundles.
# Source: LocoManip models/ranger_cr10/stage416/manifest.json
# ################################
DEFAULT_TELEOP_CKPT_STAGE416 = "models/ranger_cr10/stage416/model_18000.pt"
DEFAULT_TELEOP_CKPT_STAGE416_SHA256 = (
    "58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc"
)
DEFAULT_TELEOP_CKPT_STAGE416_PARAMS = "models/ranger_cr10/stage416/params/agent.yaml"
ARM_DEFAULT_STAGE416 = (
    0.813893,
    0.896194,
    -2.569049,
    -1.469314,
    -0.757107,
    0.000329,
)
TCP_DEFAULT_POS_B_STAGE416 = (0.6998, -0.065, 0.4727)
TCP_DEFAULT_QUAT_WXYZ_STAGE416 = (0.499873, 0.500027, 0.500173, 0.499927)
# ################################
# Historical stage 4.10d raise default (explicit override / replay only).
DEFAULT_TELEOP_CKPT_LEGACY_STAGE410D = (
    "logs/rsl_rl/ranger_cr10_teleop/2026-11-03_16-30-44_stage410d_ppo/model_5999.pt"
)
DEFAULT_TELEOP_CKPT_LEGACY_STAGE45J = (
    "logs/rsl_rl/ranger_cr10_teleop/2026-10-29_19-12-08_stage45j_ppo/model_5999.pt"
)
# ################################

# ---- Habitat target ----
HABITAT_SIM_VERSION = "0.3.1"
REQUIRES_BULLET = True

# ---- paths on shared disk / mounts ----
# Versioned URDF (absolute mesh paths under D disk); habitat.urdf is a copy of this pin.
URDF_HABITAT = (
    "/media/ubuntu/D/VLN_shared/robots/rangercr10/"
    "rangercr10lidar_habitat_stage410d_ec5fd65.urdf"
)
URDF_HABITAT_PIN = "stage410d_ec5fd65"
DEFAULT_SCENE = (
    "/media/ubuntu/D/VLN_shared/datasets/scene_datasets/hm3d/val/"
    "00800-TEEsavR23oF/TEEsavR23oF.basis.glb"
)
DEFAULT_OUT_DIR = "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10"

# ---- joints / pose (from ranger_policy.py stage 4.10) ----
ARM_JOINT_NAMES = [f"cr10_joint{i}" for i in range(1, 7)]
STEERING_JOINT_NAMES = [
    "fr_steering_joint",
    "fl_steering_wheel_joint",
    "rl_steering_wheel_joint",
    "rr_steering_wheel_joint",
]
WHEEL_JOINT_NAMES = ["fr_wheel_joint", "fl_wheel_joint", "rl_wheel_joint", "rr_wheel_joint"]
# ################################
# Stage 4.10 default: tool along base +X; D455 remounted ON TOP of AG95.
# LocoManip reports D455 centre ~0.88 m AGL with optical along base +X.
# ################################
ARM_DEFAULT_STAGE410 = (0.236, 0.086, -2.398, -0.830, -1.335, 0.0)
# Legacy alias: Stage 4.10d home (model_9999). Formal MM now prefers Stage 4.16
# via PPO_HOME_PROFILE / raise JSON; keep this name for older scripts.
ARM_DEFAULT = ARM_DEFAULT_STAGE410
ARM_APEXNAV_INIT = ARM_DEFAULT
# Pre-4.10 intermediate default (side-mount era); diagnostics only.
ARM_DEFAULT_410_INTERMEDIATE = (0.511, 0.494, -2.449, -1.186, -1.060, 0.0)
# Pre-4.10 teleop home (optical pitch ~−76° with old mount).
ARM_DEFAULT_LEGACY = (0.6, 1.0, -2.4, 0.0, 1.4, 0.0)
# Height-chasing search pose (diagnostics only).
ARM_APEXNAV_INIT_SEARCH = (
    -1.6281021987682385,
    0.9056818874307258,
    0.47897782244727727,
    2.0442570619462734,
    -3.140000104904175,
    0.21061755241064453,
)
APEXNAV_CAM_HEIGHT_M = 0.88
# ################################
# Stage 4.10d: MuJoCo d455_link AGL≈0.880 m; Habitat FK optical AGL≈0.857 m
# (same joints; ~2.3 cm Hab↔MuJoCo floor/base bias). Keep ±2.5 cm so we do NOT
# random-search away from the co-pinned ARM_DEFAULT.
# ################################
APEXNAV_CAM_HEIGHT_TOL_M = 0.025
APEXNAV_CAM_ANGLE_TOL_DEG = 5.0

# Camera / TCP frames
CAMERA_LINK = "d455_depth_optical_frame"
TCP_BODY = "cr10_Link6"
BASE_LINK = "base_link"

# D455 depth optical typically: Habitat camera looks along -Z; optical frame looks along +Z.
EE_RGB_HFOV_DEG = 79.0
EE_RGB_RES = (480, 640)  # H, W
THIRD_RGB_RES = (720, 1280)

# Policy interface (MuJoCo / Isaac teleop) — unchanged dims from stage 4.x
NUM_OBS = 117
NUM_ACTIONS = 8
OBS_HISTORY = 3
POLICY_HZ = 10.0
ACTION_SCALE = 0.25


def resolve_teleop_home(profile: str | None = None, policy: str | None = None):
    """Return (arm_default, tcp_pos_b, tcp_quat_wxyz, profile_name) for MuJoCo/Habitat.

    ################################
    profile: stage410 | stage416 | auto(None)
    auto: stage416 if policy path contains stage416/model_18000, else stage410.
    ################################
    """
    import os

    p = (profile or os.environ.get("PPO_HOME_PROFILE") or "auto").strip().lower()
    pol = (policy or os.environ.get("PPO_LOOK_CKPT") or DEFAULT_TELEOP_CKPT or "").replace(
        "\\", "/"
    )
    if p in ("auto", "", "none"):
        if "stage416" in pol or "model_18000" in pol:
            p = "stage416"
        else:
            p = "stage410"
    if p in ("stage416", "416", "m18000", "model_18000"):
        return (
            ARM_DEFAULT_STAGE416,
            TCP_DEFAULT_POS_B_STAGE416,
            TCP_DEFAULT_QUAT_WXYZ_STAGE416,
            "stage416",
        )
    return (
        ARM_DEFAULT_STAGE410,
        (0.8998, -0.0999, 0.3727),
        (0.499873, 0.500027, 0.500173, 0.499927),
        "stage410",
    )


# Control-mode labels used in reports (do not blur these)
MODE_KINEMATIC = "kinematic_state_set"
MODE_PHYSICS = "bullet_physics_step"
MODE_COLLISION_QUERY = "contact_query_only"
MODE_PPO_MUJOCO = "ppo_mujoco_deploy"
