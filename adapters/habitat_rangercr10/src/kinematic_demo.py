"""Kinematic Ranger+CR10 demo in Habitat HM3D (independent of VLN baselines).

Control mode: **kinematic_state_set** — base SE(2) and arm joints are written directly;
this is NOT whole-body dynamics / swerve physics. Bullet contacts are used by
``execution_collision`` to reject/truncate invalid teleports (robot–env only;
wheel–floor support allowed). Camera modes: see ``camera_modes.py``.

Outputs (to --out_dir):
  - rgb_ee/ frame_XXXX.png
  - depth_ee/ frame_XXXX.png (uint16 mm)
  - third/ frame_XXXX.png
  - traj.jsonl (pose, joints, camera T, contact count)
  - summary.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import magnum as mn
import numpy as np
from PIL import Image

import habitat_sim

from .constants import (
    ARM_DEFAULT,
    ARM_JOINT_NAMES,
    CAMERA_LINK,
    DEFAULT_OUT_DIR,
    DEFAULT_SCENE,
    EE_RGB_HFOV_DEG,
    EE_RGB_RES,
    LOCOMANIP_COMMIT,
    MODE_COLLISION_QUERY,
    MODE_KINEMATIC,
    STEERING_JOINT_NAMES,
    THIRD_RGB_RES,
    URDF_HABITAT,
    WHEEL_JOINT_NAMES,
)
from .ranger_footprint import (
    STEERING_SIGN,
    WHEEL_RADIUS_MESH,
    WHEEL_SIGN,
    WHEEL_XY,
)
from .robot_scale import (
    BASE_Y_1X,
    WHEEL_RADIUS_SNAP_1X,
    footprint_at_scale,
    resolve_urdf,
    scale_tag,
    wheel_xy_at_scale,
)
from .traj_utils import preset_trajectory, save_depth_mm

# ################################
# URDF is ROS Z-up; Habitat is Y-up. Root must apply Ry(-90)*Rx(-90) so that
# ROS +X(fwd)->Hab +Z, ROS +Z(up)->Hab +Y. Without this the chassis appears tipped.
# Floor snap still uses 0.125 m historical radius (DEFAULT_BASE_Y pin); rolling
# visualization uses mesh radius 0.1531 m from LocoManip (kinematic viz only).
# With robot_scale!=1, DEFAULT_BASE_Y / wheel radii scale uniformly from tire plane.
# ################################
DEFAULT_BASE_Y = BASE_Y_1X  # after wheel snap with r=0.125 on flat floor (1.0×)
WHEEL_RADIUS = WHEEL_RADIUS_SNAP_1X
URDF_TO_HABITAT_RX = -math.pi / 2.0
URDF_TO_HABITAT_RY = -math.pi / 2.0
# LocoManip BaseVelocityAction: spinning when |vx|/|wz| < min_turn_radius or |vx|~0
_MIN_TURN_RADIUS = 0.810330349
_MAX_STEER = 0.6981
_MAX_SPIN_STEER = 1.5708


def _ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def _mat4_to_list(m: mn.Matrix4) -> List[float]:
    out = []
    for c in range(4):
        for r in range(4):
            out.append(float(m[c][r]))
    return out


def _mn_quat_to_xyzw(q: mn.Quaternion) -> np.ndarray:
    # magnum: Quaternion(vector, scalar)
    return np.array([q.vector.x, q.vector.y, q.vector.z, q.scalar], dtype=np.float32)


class RangerCr10KinematicEnv:
    """Load HM3D + URDF; drive by kinematic state sets; RGB-D from EE optical frame."""

    def __init__(
        self,
        scene: str = DEFAULT_SCENE,
        urdf: str = URDF_HABITAT,
        enable_physics: bool = True,
        gpu_device_id: int = 0,
        robot_scale: float = 1.0,
        enable_semantic: bool = False,
        scene_dataset_config: Optional[str] = None,
    ):
        if not habitat_sim.built_with_bullet and enable_physics:
            raise RuntimeError(
                "habitat-sim built_with_bullet=False; need vln-rangercr10:bullet "
                "(and restored /usr/share/glvnd/egl_vendor.d/10_nvidia.json)."
            )
        # ################################
        # robot_scale: uniform proxy resize (default 1.0 = real Ranger). When
        # !=1, load adapter-generated scaled URDF and scale snap/viz constants.
        # ################################
        self.robot_scale = float(robot_scale)
        self.scale_tag = scale_tag(self.robot_scale)
        self.footprint = footprint_at_scale(self.robot_scale)
        self.default_base_y = float(self.footprint["default_base_y_m"])
        self.wheel_radius_snap = float(self.footprint["wheel_radius_snap_m"])
        self.wheel_radius_mesh = float(self.footprint["wheel_radius_mesh_m"])
        self.wheel_xy = wheel_xy_at_scale(self.robot_scale)
        self.min_turn_radius = _MIN_TURN_RADIUS * self.robot_scale
        self.cam_height_target_m = float(self.footprint["cam_height_target_m"])
        # ################################
        # Explicit --urdf wins; else 1.0× pin or adapter-generated scaled URDF.
        # ################################
        if urdf and urdf != URDF_HABITAT:
            resolved_urdf = urdf
        else:
            resolved_urdf = resolve_urdf(
                self.robot_scale, None if abs(self.robot_scale - 1.0) >= 1e-9 else URDF_HABITAT
            )

        self.scene = scene
        self.urdf = resolved_urdf
        self.mode = MODE_KINEMATIC
        self.collision_mode = MODE_COLLISION_QUERY
        self.enable_semantic = bool(enable_semantic)
        self.scene_dataset_config = scene_dataset_config

        backend = habitat_sim.SimulatorConfiguration()
        backend.scene_id = scene
        backend.enable_physics = bool(enable_physics)
        backend.gpu_device_id = gpu_device_id
        backend.allow_sliding = True
        # ################################
        # Optional HM3D annotated dataset for SemanticScene / SEMANTIC sensor.
        # Default None preserves prior ObjectNav / kinematic demo behaviour.
        # ################################
        if scene_dataset_config:
            backend.scene_dataset_config_file = str(scene_dataset_config)

        def make_cam(
            uuid: str,
            depth: bool = False,
            semantic: bool = False,
            res=EE_RGB_RES,
            hfov=EE_RGB_HFOV_DEG,
        ):
            s = habitat_sim.CameraSensorSpec()
            s.uuid = uuid
            if semantic:
                s.sensor_type = habitat_sim.SensorType.SEMANTIC
            elif depth:
                s.sensor_type = habitat_sim.SensorType.DEPTH
            else:
                s.sensor_type = habitat_sim.SensorType.COLOR
            s.resolution = list(res)
            s.hfov = float(hfov)
            s.position = [0.0, 0.0, 0.0]
            s.orientation = [0.0, 0.0, 0.0]
            return s

        agent_cfg = habitat_sim.agent.AgentConfiguration()
        agent_cfg.sensor_specifications = [
            make_cam("ee_rgb"),
            make_cam("ee_depth", depth=True),
            make_cam("third_rgb", res=THIRD_RGB_RES, hfov=90.0),
        ]
        if self.enable_semantic:
            agent_cfg.sensor_specifications.append(make_cam("ee_semantic", semantic=True))
        agent_cfg.height = 0.01
        agent_cfg.radius = 0.01

        self.sim = habitat_sim.Simulator(habitat_sim.Configuration(backend, [agent_cfg]))
        self.agent = self.sim.get_agent(0)

        aom = self.sim.get_articulated_object_manager()
        self.ao = aom.add_articulated_object_from_urdf(
            self.urdf, fixed_base=False, maintain_link_order=True
        )
        self.ao.motion_type = habitat_sim.physics.MotionType.KINEMATIC

        self.link_ids: Dict[str, int] = {}
        for lid in self.ao.get_link_ids():
            self.link_ids[self.ao.get_link_name(lid)] = int(lid)
        self.link_ids[self.ao.get_link_name(-1)] = -1
        if CAMERA_LINK not in self.link_ids:
            raise RuntimeError(
                f"Camera link {CAMERA_LINK} missing; have={sorted(self.link_ids)[:25]}"
            )

        self.joint_pos_index: Dict[str, int] = {}
        for lid in self.ao.get_link_ids():
            jn = self.ao.get_link_joint_name(lid)
            npos = self.ao.get_link_num_joint_pos(lid)
            if jn and npos > 0:
                self.joint_pos_index[jn] = int(self.ao.get_link_joint_pos_offset(lid))
        for jn in ARM_JOINT_NAMES:
            if jn not in self.joint_pos_index:
                raise RuntimeError(f"missing arm joint mapping for {jn}")

        self.arm_q = np.array(ARM_DEFAULT, dtype=np.float64)
        self.base_xyz = np.array([1.0, self.default_base_y, 1.0], dtype=np.float64)
        self.base_yaw = 0.0
        self.floor_y = 0.0  # navigable floor height (Habitat Y); used for AGL metrics
        # ################################
        # Kinematic wheel viz (not wheel-ground dynamics). Steering + roll from
        # base SE(2) deltas via LocoManip 4WS formulas + URDF axis signs.
        # ################################
        self.steer_q = np.zeros(4, dtype=np.float64)
        self.wheel_q = np.zeros(4, dtype=np.float64)
        self._prev_base_xz_yaw: Optional[Tuple[float, float, float]] = None
        # ################################
        # Camera mode state (default legacy_arm_look until activate_camera_mode).
        # fixed_base / fixed_base_gimbal freeze optical mount in base frame.
        # ################################
        self.camera_mode = "legacy_arm_look"
        self.simulated_gimbal = False
        self.fixed_cam_pos_base: Optional[np.ndarray] = None
        self.fixed_cam_rot_base: Optional[np.ndarray] = None
        self.gimbal_pitch = 0.0
        self.gimbal_pitch_step = math.pi / 6.0
        self.gimbal_pitch_limit = math.pi / 2.0 - 0.05
        self._apply_state()

    def _urdf_to_habitat(self) -> mn.Matrix4:
        """Fixed Z-up (URDF) → Y-up (Habitat) axes, before yaw about Hab Y."""
        return mn.Matrix4.rotation_y(mn.Rad(URDF_TO_HABITAT_RY)) @ mn.Matrix4.rotation_x(
            mn.Rad(URDF_TO_HABITAT_RX)
        )

    def _base_matrix(self) -> mn.Matrix4:
        # ################################
        # T = Trans * R_yaw(Hab Y) * R_urdf→hab
        # ################################
        yaw_r = mn.Matrix4.rotation_y(mn.Rad(self.base_yaw))
        return (
            mn.Matrix4.from_(mn.Matrix3x3(), mn.Vector3(*self.base_xyz))
            @ yaw_r
            @ self._urdf_to_habitat()
        )

    def _apply_state(self) -> None:
        jp = np.array(self.ao.joint_positions, dtype=np.float64)
        for i, jn in enumerate(ARM_JOINT_NAMES):
            jp[self.joint_pos_index[jn]] = float(self.arm_q[i])
        # ################################
        # Write steering + wheel roll when joints exist in the Habitat articulation.
        # ################################
        for i, jn in enumerate(STEERING_JOINT_NAMES):
            if jn in self.joint_pos_index:
                jp[self.joint_pos_index[jn]] = float(self.steer_q[i])
        for i, jn in enumerate(WHEEL_JOINT_NAMES):
            if jn in self.joint_pos_index:
                jp[self.joint_pos_index[jn]] = float(self.wheel_q[i])
        self.ao.joint_positions = jp.tolist()
        self.ao.transformation = self._base_matrix()
        # kinematic write does not auto-step; nudge collision world
        self.sim.perform_discrete_collision_detection()

    def _update_wheels_from_base_delta(self, x: float, z: float, yaw: float) -> None:
        """Integrate 4WS steering/roll from Habitat base SE(2) change (viz only)."""
        if self._prev_base_xz_yaw is None:
            self._prev_base_xz_yaw = (float(x), float(z), float(yaw))
            return
        x0, z0, yaw0 = self._prev_base_xz_yaw
        dx, dz = float(x) - x0, float(z) - z0
        dyaw = (float(yaw) - yaw0 + math.pi) % (2.0 * math.pi) - math.pi
        # Body-frame planar displacement at previous yaw (forward, left=ROS +Y)
        c, s = math.cos(yaw0), math.sin(yaw0)
        # Hab forward=(sin,cos); Hab right=(cos,-sin); ROS left = -right
        body_vx = dx * s + dz * c
        body_vy = -(dx * c - dz * s)  # left-positive
        vx, vy, wz = body_vx, body_vy, dyaw
        # Ignore tiny crab; ApexNav kinematic steps are fwd/turn only
        if abs(vy) < 1e-4:
            vy = 0.0
        abs_wz = abs(wz)
        radius = abs(vx) / max(abs_wz, 1e-6) if abs_wz > 1e-6 else 1e6
        spinning = abs_wz > 1e-6 and (radius < self.min_turn_radius or abs(vx) < 1e-4)
        if spinning:
            vx = 0.0
        for i, (wx, wy) in enumerate(self.wheel_xy):
            v_x = vx - wz * wy
            v_y = wz * wx + vy  # include residual lateral if any
            steer = math.atan2(v_y, v_x) if (abs(v_x) + abs(v_y)) > 1e-9 else 0.0
            speed = math.hypot(v_x, v_y)
            if abs(steer) > math.pi / 2:
                steer -= math.copysign(math.pi, steer)
                speed = -speed
            lim = _MAX_SPIN_STEER if spinning else _MAX_STEER
            steer = float(np.clip(steer, -lim, lim))
            self.steer_q[i] = STEERING_SIGN * steer
            # roll Δθ = signed arc / radius; per-wheel URDF axis sign
            self.wheel_q[i] += WHEEL_SIGN[i] * (speed / self.wheel_radius_mesh)
        # zero steer when essentially stationary (arm-only / STOP)
        if abs(vx) + abs(vy) + abs(wz) < 1e-6:
            self.steer_q[:] = 0.0
        self._prev_base_xz_yaw = (float(x), float(z), float(yaw))

    def wheel_link_heights(self) -> Dict[str, float]:
        out = {}
        for name in (
            "fr_wheel_link",
            "fl_wheel_link",
            "rl_wheel_link",
            "rr_wheel_link",
        ):
            if name not in self.link_ids:
                continue
            p = self.ao.get_link_scene_node(self.link_ids[name]).absolute_transformation().translation
            out[name] = float(p.y)
        return out

    def upright_diagnostics(self) -> Dict[str, float]:
        """Check base +Z_urdf maps near Hab +Y (robot upright)."""
        T = self.ao.transformation
        # column 1 of rotation after full T is Hab image of robot local +Y... use axes of R_urdf only
        R = self._urdf_to_habitat().rotation()
        # After yaw*urdf: local ROS +Z (up) → Hab +Y
        up = T.transform_vector(mn.Vector3(0.0, 0.0, 1.0))
        fwd = T.transform_vector(mn.Vector3(1.0, 0.0, 0.0))
        return {
            "up_dot_hab_y": float(up.y),
            "fwd_xz_norm": float(math.hypot(fwd.x, fwd.z)),
            "wheel_y_min": min(self.wheel_link_heights().values()) if self.wheel_link_heights() else None,
            "wheel_y_max": max(self.wheel_link_heights().values()) if self.wheel_link_heights() else None,
            "wheel_y_spread": (
                max(self.wheel_link_heights().values()) - min(self.wheel_link_heights().values())
                if self.wheel_link_heights()
                else None
            ),
        }

    def estimate_visual_floor_y(self, hint_y: float, x: Optional[float] = None, z: Optional[float] = None) -> float:
        """Raycast down to visual mesh; HM3D navmesh floor is often below carpet."""
        # ################################
        # Prefer geometry hit over episode_start_y so wheels meet the rendered floor.
        # ################################
        px = float(self.base_xyz[0] if x is None else x)
        pz = float(self.base_xyz[2] if z is None else z)
        origin = mn.Vector3(px, float(hint_y) + 2.5, pz)
        try:
            hit = self.sim.cast_ray(
                habitat_sim.geo.Ray(origin, mn.Vector3(0.0, -1.0, 0.0)),
                max_distance=5.0,
            )
            if getattr(hit, "has_hit", False):
                # habitat RayHitInfo: point / ray.hit_point depending on version
                pt = getattr(hit, "point", None)
                if pt is None and hasattr(hit, "ray"):
                    pt = origin + hit.ray.direction * float(hit.ray.distance)
                if pt is not None:
                    fy = float(pt.y if hasattr(pt, "y") else pt[1])
                    if abs(fy - float(hint_y)) < 0.6:
                        return fy
        except Exception:
            pass
        return float(hint_y)

    def snap_wheels_to_floor(self, floor_y: float, wheel_radius: float = 0.125) -> float:
        """Shift base_y so mean wheel center ≈ floor_y + wheel_radius."""
        hs = self.wheel_link_heights()
        if not hs:
            return float(self.base_xyz[1])
        mean_w = float(np.mean(list(hs.values())))
        target = float(floor_y) + float(wheel_radius)
        delta = target - mean_w
        self.base_xyz[1] = float(self.base_xyz[1] + delta)
        self._apply_state()
        return float(self.base_xyz[1])

    def set_base_pose(
        self,
        x: float,
        z: float,
        yaw: float,
        y: Optional[float] = None,
        floor_y: Optional[float] = None,
        snap_wheels: bool = False,
        update_wheel_joints: bool = True,
    ) -> None:
        if y is None:
            y = float(self.default_base_y)
        if update_wheel_joints:
            self._update_wheels_from_base_delta(float(x), float(z), float(yaw))
        else:
            self._prev_base_xz_yaw = (float(x), float(z), float(yaw))
        self.base_xyz[:] = (x, y, z)
        self.base_yaw = float(yaw)
        if floor_y is not None:
            self.floor_y = float(floor_y)
        self._apply_state()
        if snap_wheels:
            # Refine with visual mesh when possible (navmesh can sit below carpet).
            self.floor_y = self.estimate_visual_floor_y(self.floor_y, x=x, z=z)
            self.snap_wheels_to_floor(self.floor_y, self.wheel_radius_snap)

    def set_arm_joints(self, q: Sequence[float]) -> None:
        q = np.asarray(q, dtype=np.float64)
        assert q.shape == (6,)
        lows, highs = self.ao.joint_position_limits
        for i, jn in enumerate(ARM_JOINT_NAMES):
            idx = self.joint_pos_index[jn]
            lo, hi = float(lows[idx]), float(highs[idx])
            if np.isfinite(lo) and np.isfinite(hi):
                q[i] = float(np.clip(q[i], lo, hi))
        self.arm_q = q.copy()
        self._apply_state()

    def camera_world_matrix_fk(self) -> mn.Matrix4:
        """URDF FK optical frame (ignores simulated gimbal overlay)."""
        lid = self.link_ids[CAMERA_LINK]
        return mn.Matrix4(self.ao.get_link_scene_node(lid).absolute_transformation())

    def camera_world_matrix(self) -> mn.Matrix4:
        """Active optical frame for render / sensor_pose / self-occlusion.

        ################################
        fixed_base[_gimbal]: composed from frozen base-frame mount (+ gimbal pitch).
        legacy_arm_look: raw FK from d455_depth_optical_frame.
        ################################
        """
        mode = getattr(self, "camera_mode", "legacy_arm_look")
        if mode in ("fixed_base", "fixed_base_gimbal") and self.fixed_cam_pos_base is not None:
            from .camera_modes import compose_fixed_camera_world

            return compose_fixed_camera_world(self)
        return self.camera_world_matrix_fk()

    def _set_agent_pose(self, T: mn.Matrix4) -> None:
        st = habitat_sim.AgentState()
        st.position = np.array(
            [T.translation.x, T.translation.y, T.translation.z], dtype=np.float32
        )
        st.rotation = _mn_quat_to_xyzw(mn.Quaternion.from_matrix(mn.Matrix3x3(T.rotation())))
        self.agent.set_state(st, infer_sensor_states=True)

    def sync_agent_sensors(self) -> None:
        """Place EE sensors at optical frame; third cam elevated behind base."""
        cam_T = self.camera_world_matrix()
        # OpenCV optical (+Z fwd, Y down) -> Habitat camera (-Z fwd, Y up): 180° about X
        fix = mn.Matrix4.rotation_x(mn.Rad(math.pi))
        self._ee_T = cam_T @ fix
        self._third_T = self.compute_third_person_T()

    def compute_third_person_T(
        self,
        dist: float = 3.5,
        height: float = 2.2,
        look_height: float = 0.65,
        min_dist: float = 1.4,
        max_dist: float = 5.0,
    ) -> mn.Matrix4:
        """Follow cam behind-above robot; pull in / raise if eye would be in geometry."""
        # ################################
        # Scale look target with robot_scale so 0.7× proxy remains framed.
        # Prefer closer mounts first + line-of-sight so robot stays in Demo frame
        # (distant navmesh-clear eyes often sit in adjacent rooms → robot occluded).
        # ################################
        look_height = float(look_height) * float(self.robot_scale)
        fwd = mn.Vector3(math.sin(self.base_yaw), 0.0, math.cos(self.base_yaw))
        base = mn.Vector3(*self.base_xyz)
        target = base + mn.Vector3(0.0, look_height, 0.0)
        # ################################
        # Demo-only; never used for ApexNav EE / planner inputs.
        # ################################
        pf = None
        try:
            pf = self.sim.pathfinder
        except Exception:
            pf = None

        def _clear(cand: mn.Vector3) -> bool:
            if pf is None or not pf.is_loaded:
                return True
            # Reject if xz far from navigable (inside wall / outside mesh)
            snapped = pf.snap_point(
                np.array([cand.x, float(self.floor_y) + 0.15, cand.z], dtype=np.float32)
            )
            if snapped is None:
                return False
            if math.hypot(float(snapped[0] - cand.x), float(snapped[2] - cand.z)) > 0.55:
                return False
            # Reject eye below local ceiling proxy via short cast if available
            try:
                hit = self.sim.cast_ray(
                    habitat_sim.geo.Ray(cand, mn.Vector3(0.0, 1.0, 0.0)), max_distance=0.35
                )
                if hit.has_hit and hit.ray.direction.y > 0 and hit.distance < 0.3:
                    return False
            except Exception:
                pass
            return True

        def _los_ok(cand: mn.Vector3) -> bool:
            # ################################
            # Require mostly clear eye→target so Ranger+CR10 is not behind a wall.
            # ################################
            try:
                delta = target - cand
                dist_t = float(delta.length())
                if dist_t < 1e-3:
                    return False
                direction = delta.normalized()
                hit = self.sim.cast_ray(
                    habitat_sim.geo.Ray(cand, direction), max_distance=dist_t
                )
                if not getattr(hit, "has_hit", False):
                    return True
                # Allow hits very near the robot (mesh) — reject earlier walls.
                return float(hit.ray.distance) >= dist_t * 0.72
            except Exception:
                return True

        eye = None
        # Closer first: keep robot large and reduce adjacent-room framing.
        trial_dists = (2.2, 2.8, 1.8, dist, min_dist, 4.2)
        for h_off in (height, height + 0.5, height + 0.9, 1.6, 2.8):
            for trial in trial_dists:
                if trial < min_dist or trial > max_dist:
                    continue
                cand = base - fwd * float(trial) + mn.Vector3(0.0, float(h_off), 0.0)
                if _clear(cand) and _los_ok(cand):
                    eye = cand
                    break
            if eye is not None:
                break
        if eye is None:
            # Elevated close fallback even if navmesh snap fails (still look at robot).
            for trial in (1.6, 2.0, 2.5):
                cand = base - fwd * float(trial) + mn.Vector3(0.0, height + 0.8, 0.0)
                if _los_ok(cand):
                    eye = cand
                    break
            if eye is None:
                eye = base - fwd * min_dist + mn.Vector3(0.0, height + 0.6, 0.0)
        return mn.Matrix4.look_at(eye, target, mn.Vector3(0.0, 1.0, 0.0))

    def observe_ee_only(self) -> Dict[str, np.ndarray]:
        """Capture EE RGB-D only (no third-person agent move). Use for planner inputs."""
        self.sync_agent_sensors()
        self._set_agent_pose(self._ee_T)
        obs = self.sim.get_sensor_observations()
        out = {"ee_rgb": obs["ee_rgb"], "ee_depth": obs["ee_depth"], "ee_T": self._ee_T}
        if getattr(self, "enable_semantic", False) and "ee_semantic" in obs:
            out["ee_semantic"] = obs["ee_semantic"]
        return out

    def observe_third_only(self) -> np.ndarray:
        """Third-person snapshot for demo; call AFTER planner publish to avoid pose pollution."""
        self.sync_agent_sensors()
        self._set_agent_pose(self._third_T)
        return self.sim.get_sensor_observations()["third_rgb"]

    def observe(self) -> Dict[str, np.ndarray]:
        ee = self.observe_ee_only()
        third = self.observe_third_only()
        return {
            "ee_rgb": ee["ee_rgb"],
            "ee_depth": ee["ee_depth"],
            "third_rgb": third,
            "ee_T": ee["ee_T"],
        }

    def camera_forward_hab(self) -> np.ndarray:
        """Habitat camera forward (-Z axis of EE camera frame after optical fix)."""
        T = self.camera_world_matrix()
        fix = mn.Matrix4.rotation_x(mn.Rad(math.pi))
        ee_T = T @ fix
        # column 2 of rotation is camera +Z; Habitat camera looks -Z → forward = -col2
        R = np.array(ee_T.rotation(), dtype=np.float64).reshape(3, 3)
        return (-R[:, 2]).astype(np.float64)

    def contact_count(self) -> int:
        """Raw Bullet contact count (includes wheel–floor). Prefer query_blocking()."""
        self.sim.perform_discrete_collision_detection()
        return len(self.sim.get_physics_contact_points())

    def joint_limits_report(self) -> Dict[str, dict]:
        out = {}
        lows, highs = self.ao.joint_position_limits
        jp = self.ao.joint_positions
        for jn in ARM_JOINT_NAMES:
            i = self.joint_pos_index[jn]
            q = float(jp[i])
            lo, hi = float(lows[i]), float(highs[i])
            within = True
            if np.isfinite(lo) and np.isfinite(hi):
                within = bool(lo - 1e-5 <= q <= hi + 1e-5)
            out[jn] = {"q": q, "lower": lo, "upper": hi, "within": within}
        return out

    def close(self) -> None:
        try:
            self.sim.close()
        except Exception:
            # habitat-sim 0.3.1 often SIGABRT/heap noise on close; ignore after work done
            pass


def run_demo(args: argparse.Namespace) -> dict:
    out = _ensure_dir(Path(args.out_dir))
    ee_rgb_dir = _ensure_dir(out / "rgb_ee")
    ee_depth_dir = _ensure_dir(out / "depth_ee")
    third_dir = _ensure_dir(out / "third")
    traj_path = out / "traj.jsonl"
    err_path = out / "error.log"

    t0 = time.time()
    env = None
    records = []
    status = "ok"
    error = None
    try:
        env = RangerCr10KinematicEnv(scene=args.scene, urdf=args.urdf, gpu_device_id=args.gpu)
        frames = preset_trajectory(args.num_frames)
        with traj_path.open("w") as f:
            for i, fr in enumerate(frames):
                env.set_base_pose(fr["x"], fr["z"], fr["yaw"])
                env.set_arm_joints(fr["arm"])
                obs = env.observe()
                rgb = obs["ee_rgb"][..., :3]
                depth = obs["ee_depth"]
                third = obs["third_rgb"][..., :3]
                Image.fromarray(rgb).save(ee_rgb_dir / f"frame_{i:04d}.png")
                save_depth_mm(ee_depth_dir / f"frame_{i:04d}.png", depth)
                Image.fromarray(third).save(third_dir / f"frame_{i:04d}.png")
                cam_T = env.camera_world_matrix()
                rec = {
                    "i": i,
                    "control_mode": env.mode,
                    "base": {
                        "x": fr["x"],
                        "y": float(env.base_xyz[1]),
                        "z": fr["z"],
                        "yaw": fr["yaw"],
                    },
                    "arm": fr["arm"],
                    "joint_limits": env.joint_limits_report(),
                    "camera_link": CAMERA_LINK,
                    "camera_T_flat16": _mat4_to_list(cam_T),
                    "contact_count": env.contact_count(),
                    "collision_semantics": env.collision_mode,
                    "depth_stats": {
                        "min": float(np.min(depth)),
                        "max": float(np.max(depth)),
                        "mean": float(np.mean(depth)),
                    },
                }
                f.write(json.dumps(rec) + "\n")
                records.append(rec)
    except Exception as e:
        status = "failed"
        error = f"{type(e).__name__}: {e}"
        err_path.write_text(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()

    elapsed = time.time() - t0
    summary = {
        "status": status,
        "control_mode": MODE_KINEMATIC,
        "note": "Native Habitat URDF kinematic state set; NOT whole-body swerve dynamics.",
        "robot_mesh_in_habitat": True,
        "locomanip_commit": LOCOMANIP_COMMIT,
        "habitat_sim": habitat_sim.__version__,
        "built_with_bullet": bool(habitat_sim.built_with_bullet),
        "scene": args.scene,
        "urdf": args.urdf,
        "num_frames": len(records),
        "elapsed_sec": elapsed,
        "out_dir": str(out),
        "n_links": len(env.link_ids) if env is not None else None,
        "final_contacts": records[-1]["contact_count"] if records else None,
        "arm_within_limits_final": all(
            v["within"] for v in records[-1]["joint_limits"].values()
        )
        if records
        else None,
        "error": error,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene", default=DEFAULT_SCENE)
    p.add_argument("--urdf", default=URDF_HABITAT)
    p.add_argument("--out_dir", default=os.path.join(DEFAULT_OUT_DIR, "kinematic_demo"))
    p.add_argument("--num_frames", type=int, default=24)
    p.add_argument("--gpu", type=int, default=0)
    args = p.parse_args(argv)
    try:
        summary = run_demo(args)
        print(json.dumps(summary, indent=2))
        return 0 if summary.get("status") == "ok" else 1
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
