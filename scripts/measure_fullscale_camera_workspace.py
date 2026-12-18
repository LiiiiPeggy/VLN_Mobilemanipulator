#!/usr/bin/env python3
# Copyright (c) 2026 VLN_Mobilemanipulator contributors.
#
# Offline full-scale RangerBox-CR10 + AG95 + wrist D455 camera workspace
# measurement for Habitat viewpoint design (paper §3.2 / §4.1).
#
# CPU / headless only. Does not touch Habitat containers, sim locks, or GPUs
# used by running baseline evals.
#
################################
# Usage:
#   OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MUJOCO_GL=disabled \
#   /home/ubuntu/miniconda3/envs/env_isaaclab5/bin/python \
#     scripts/measure_fullscale_camera_workspace.py
################################

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

# Limit BLAS fan-out before numpy imports finish heavy work.
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "2")
os.environ.setdefault("MUJOCO_GL", "disabled")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
import mujoco
import xml.etree.ElementTree as ET

VLN_ROOT = Path(__file__).resolve().parents[1]
LOCO_ROOT = Path("/home/ubuntu/locomani/LocoManip_Lab")
sys.path.insert(0, str(LOCO_ROOT / "scripts" / "ranger_cr10"))

import teleop_kinematics as tk  # noqa: E402


# ################################
# Intrinsics (same formula as adapters/.../camera_model.pinhole_from_hfov)
# ################################
def pinhole_from_hfov(width: int = 640, height: int = 480, hfov_deg: float = 79.0) -> Dict[str, float]:
    alpha = math.radians(float(hfov_deg))
    fx = (width / 2.0) / math.tan(alpha / 2.0)
    fy = fx
    vfov = 2.0 * math.atan((height / 2.0) / fy)
    return {
        "fx": float(fx),
        "fy": float(fy),
        "cx": width / 2.0,
        "cy": height / 2.0,
        "width": float(width),
        "height": float(height),
        "hfov_deg": float(hfov_deg),
        "vfov_deg": float(math.degrees(vfov)),
        "pixel_model": "square_pixels_from_hfov",
        "source": "measure_fullscale_camera_workspace.pinhole_from_hfov",
    }


REF_K_640x480_HFOV79 = pinhole_from_hfov(640, 480, 79.0)


# ##############################################################################
# Paths / constants
# ##############################################################################
URDF_PATH = (
    LOCO_ROOT
    / "source/LeggedManip_Lab/LeggedManip_Lab/assets/ranger_cr10/ranger_cr10_converted.urdf"
)
MUJOCO_XML = LOCO_ROOT / "mujoco/robots/ranger_cr10/ranger_cr10_simple_v2.xml"
POLICY_PT = LOCO_ROOT / "models/ranger_cr10/stage416/model_18000.pt"
REPO_REPORT = VLN_ROOT / "reports/fullscale_camera_workspace"
SHARED_REPORT = Path("/media/ubuntu/D/VLN_shared/reports/fullscale_camera_workspace")

JOINT_NAMES = list(tk.JOINT_NAMES)
LIMITS = np.asarray(tk.LIMITS, dtype=np.float64)
Q_STAGE410 = np.array([0.236, 0.086, -2.398, -0.830, -1.335, 0.0], dtype=np.float64)
Q_STAGE416 = np.array(
    [0.813893, 0.896194, -2.569049, -1.469314, -0.757107, 0.000329], dtype=np.float64
)
Q_Z030 = np.array(
    [
        0.11299133284770226,
        0.5839518817836991,
        -1.951606706508803,
        -1.777112081167631,
        -1.5528778184957106,
        0.008087597554592972,
    ],
    dtype=np.float64,
)
Q_Z000 = np.array(
    [
        0.15123650216380735,
        0.4938948730267429,
        -2.4991422723781045,
        -1.139595238912193,
        -1.466723760680537,
        0.0001253852984473062,
    ],
    dtype=np.float64,
)
Q_LOOK_UP = np.array(
    [
        0.1802267059126111,
        0.6476371455079829,
        -2.2210837825401923,
        -1.034412755240478,
        -1.4334740354452955,
        -0.0778458695795019,
    ],
    dtype=np.float64,
)
Q_LOOK_DOWN = np.array(
    [
        0.16504188418697377,
        0.4451532097288627,
        -1.6451260848729754,
        -2.4285280404185383,
        -1.5298812764453114,
        0.07585384068162901,
    ],
    dtype=np.float64,
)

# MuJoCo base_link z with wheels on z=0 ground plane (measured once, recorded).
BASE_LINK_Z_WORLD = 0.4071
WHEEL_RADIUS_M = 0.1531
TARGET_OPTICAL_AGL = 0.88
HEIGHT_BIN = 0.10

# Gripper fixed: fingers held at keyframe / zero (no grasp actuation in this study).
GRIPPER_FIXED_NOTE = (
    "AG95 fingers held at MuJoCo home/keyframe values (no grasp motion); "
    "treated as a fixed collision payload on gripper_base_link."
)


# ##############################################################################
# URDF optical FK (color + depth)
# ##############################################################################
def _rpy_T(xyz: Sequence[float], rpy: Sequence[float]) -> np.ndarray:
    T = np.eye(4)
    T[:3, :3] = tk.rpy_matrix(*[float(v) for v in rpy])
    T[:3, 3] = [float(v) for v in xyz]
    return T


def _build_link_chain(urdf: Path, tip_link: str) -> List[Tuple[str, str, np.ndarray, Optional[np.ndarray]]]:
    root = ET.parse(urdf).getroot()
    child_of = {j.find("child").get("link"): j for j in root.findall("joint")}
    chain: List[Tuple[str, str, np.ndarray, Optional[np.ndarray]]] = []
    cur = tip_link
    while cur in child_of:
        j = child_of[cur]
        o = j.find("origin")
        xyz = [float(v) for v in (o.get("xyz") or "0 0 0").split()] if o is not None else [0, 0, 0]
        rpy = [float(v) for v in (o.get("rpy") or "0 0 0").split()] if o is not None else [0, 0, 0]
        typ = j.get("type") or "fixed"
        axis_el = j.find("axis")
        ax = None
        if typ != "fixed":
            ax = np.array(
                [float(v) for v in ((axis_el.get("xyz") if axis_el is not None else "0 0 1").split())],
                dtype=np.float64,
            )
        chain.append((j.get("name"), typ, _rpy_T(xyz, rpy), ax))
        cur = j.find("parent").get("link")
    chain.reverse()
    return chain


def _fk_chain(q: np.ndarray, chain) -> np.ndarray:
    angles = dict(zip(JOINT_NAMES, np.asarray(q, dtype=np.float64)))
    T = np.eye(4)
    for name, typ, Tf, ax in chain:
        T = T @ Tf
        if name in angles and typ != "fixed" and ax is not None:
            A = np.eye(4)
            A[:3, :3] = tk.axis_matrix(ax, float(angles[name]))
            T = T @ A
    return T


CHAIN_COLOR = _build_link_chain(URDF_PATH, "d455_color_optical_frame")
CHAIN_DEPTH = _build_link_chain(URDF_PATH, "d455_depth_optical_frame")


def fk_tcp(q: np.ndarray) -> np.ndarray:
    return tk.fk(np.asarray(q, dtype=np.float64))


def fk_color(q: np.ndarray) -> np.ndarray:
    return _fk_chain(q, CHAIN_COLOR)


def fk_depth(q: np.ndarray) -> np.ndarray:
    return _fk_chain(q, CHAIN_DEPTH)


def agl_from_base_z(z_b: float) -> float:
    """Wheel-ground contact = world z 0; base_link at BASE_LINK_Z_WORLD."""
    return float(z_b) + BASE_LINK_Z_WORLD


def optical_attitude(T: np.ndarray) -> Dict[str, float]:
    """OpenCV optical: +X right, +Y down, +Z forward."""
    R = T[:3, :3]
    fwd = R[:, 2]
    down = R[:, 1]
    right = R[:, 0]
    up = -down
    # pitch: elevation of optical +Z above horizontal (base XY)
    pitch = math.degrees(math.asin(float(np.clip(fwd[2], -1.0, 1.0))))
    # yaw: heading of horizontal projection of +Z about base +Z (0 = +X)
    yaw = math.degrees(math.atan2(float(fwd[1]), float(fwd[0])))
    # roll: rotation of camera up about look axis; 0 when up aligns with world +Z
    # project world +Z into plane orthogonal to fwd
    z_w = np.array([0.0, 0.0, 1.0])
    z_proj = z_w - np.dot(z_w, fwd) * fwd
    n = np.linalg.norm(z_proj)
    if n < 1e-9:
        roll = 0.0
    else:
        z_proj /= n
        # signed angle from up to z_proj about fwd
        cross = np.cross(up, z_proj)
        sin_a = float(np.dot(cross, fwd))
        cos_a = float(np.dot(up, z_proj))
        roll = math.degrees(math.atan2(sin_a, cos_a))
    return {
        "pitch_deg": float(pitch),
        "yaw_deg": float(yaw),
        "roll_deg": float(roll),
        "fwd": [float(x) for x in fwd],
        "up": [float(x) for x in up],
        "right": [float(x) for x in right],
    }


def joint_slack(q: np.ndarray) -> float:
    q = np.asarray(q, dtype=np.float64)
    return float(np.min(np.minimum(q - LIMITS[:, 0], LIMITS[:, 1] - q)))


def mat_to_list(T: np.ndarray) -> List[List[float]]:
    return np.asarray(T, dtype=float).reshape(4, 4).tolist()


@dataclass
class PoseRecord:
    name: str
    q: List[float]
    tcp_pos_b: List[float]
    tcp_agl_m: float
    optical_pos_b: List[float]
    optical_agl_m: float
    optical_R: List[List[float]]
    pitch_deg: float
    yaw_deg: float
    roll_deg: float
    forward_offset_m: float
    lateral_offset_m: float
    joint_slack_rad: float
    source: str


def pose_record(name: str, q: np.ndarray, source: str) -> PoseRecord:
    q = np.asarray(q, dtype=np.float64)
    Tt = fk_tcp(q)
    Tc = fk_color(q)
    att = optical_attitude(Tc)
    p = Tc[:3, 3]
    return PoseRecord(
        name=name,
        q=[float(x) for x in q],
        tcp_pos_b=[float(x) for x in Tt[:3, 3]],
        tcp_agl_m=agl_from_base_z(Tt[2, 3]),
        optical_pos_b=[float(x) for x in p],
        optical_agl_m=agl_from_base_z(p[2]),
        optical_R=Tc[:3, :3].tolist(),
        pitch_deg=att["pitch_deg"],
        yaw_deg=att["yaw_deg"],
        roll_deg=att["roll_deg"],
        forward_offset_m=float(p[0]),
        lateral_offset_m=float(p[1]),
        joint_slack_rad=joint_slack(q),
        source=source,
    )


# ##############################################################################
# MuJoCo collision probe (CPU, no rendering)
# ##############################################################################
class CollisionProbe:
    def __init__(self, xml_path: Path = MUJOCO_XML):
        self.model = mujoco.MjModel.from_xml_path(str(xml_path))
        self.data = mujoco.MjData(self.model)
        self.arm_qadr = []
        for i in range(1, 7):
            jid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, f"cr10_joint{i}")
            if jid < 0:
                raise RuntimeError(f"missing cr10_joint{i}")
            self.arm_qadr.append(int(self.model.jnt_qposadr[jid]))
        # freeze wheels / steering at keyframe if present
        try:
            mujoco.mj_resetDataKeyframe(self.model, self.data, self.model.key("home").id)
        except Exception:
            mujoco.mj_resetData(self.model, self.data)
        self.floor_names = set()
        for i in range(self.model.ngeom):
            n = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, i) or ""
            b = int(self.model.geom_bodyid[i])
            bn = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, b) or ""
            if "floor" in n.lower() or "ground" in n.lower() or bn in ("world", "floor"):
                self.floor_names.add(n)
        # Excludes already in XML; record them for the report.
        self.excludes = []
        # MuJoCo stores exclude pairs in model.pair / equality? Actually <exclude> → excl_signature
        # We re-parse XML for human-readable pairs.
        txt = xml_path.read_text(errors="ignore")
        import re

        for m in re.finditer(r'<exclude\s+body1="([^"]+)"\s+body2="([^"]+)"\s*/>', txt):
            self.excludes.append((m.group(1), m.group(2)))

    def set_q(self, q: np.ndarray) -> None:
        q = np.asarray(q, dtype=np.float64)
        for adr, v in zip(self.arm_qadr, q):
            self.data.qpos[adr] = float(v)
        mujoco.mj_forward(self.model, self.data)

    def contacts(self, q: np.ndarray, dist_eps: float = 0.0) -> List[Dict]:
        self.set_q(q)
        mujoco.mj_collision(self.model, self.data)
        out = []
        for k in range(self.data.ncon):
            c = self.data.contact[k]
            if c.dist > dist_eps:
                continue
            g1 = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, c.geom1) or str(c.geom1)
            g2 = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, c.geom2) or str(c.geom2)
            b1 = int(self.model.geom_bodyid[c.geom1])
            b2 = int(self.model.geom_bodyid[c.geom2])
            bn1 = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, b1) or str(b1)
            bn2 = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, b2) or str(b2)
            out.append(
                {
                    "geom1": g1,
                    "geom2": g2,
                    "body1": bn1,
                    "body2": bn2,
                    "dist": float(c.dist),
                }
            )
        return out

    def in_collision(self, q: np.ndarray, dist_eps: float = -1e-4) -> bool:
        """True if penetrating (dist < dist_eps). Touching ≈0 is allowed."""
        return len(self.contacts(q, dist_eps=dist_eps)) > 0


# ##############################################################################
# Optical IK / continuous walk
# ##############################################################################
def optical_error(q: np.ndarray, target_p: np.ndarray, target_R: np.ndarray) -> np.ndarray:
    T = fk_color(q)
    return np.concatenate([target_p - T[:3, 3], tk.log_R(target_R @ T[:3, :3].T)])


def optical_jacobian(q: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    J = np.zeros((6, 6))
    for k in range(6):
        dq = np.zeros(6)
        dq[k] = eps
        Tp, Tm = fk_color(q + dq), fk_color(q - dq)
        J[:3, k] = (Tp[:3, 3] - Tm[:3, 3]) / (2 * eps)
        J[3:, k] = tk.log_R(Tp[:3, :3] @ Tm[:3, :3].T) / (2 * eps)
    return J


def local_optical_ik(
    q_start: np.ndarray,
    target_p: np.ndarray,
    target_R: np.ndarray,
    steps: int = 40,
    dls_iters: int = 8,
    lam: float = 0.05,
    step_cap: float = 0.08,
    tol: float = 1e-4,
) -> Tuple[np.ndarray, float, float, float]:
    q = np.asarray(q_start, dtype=np.float64).copy()
    T0 = fk_color(q)
    p0, R0 = T0[:3, 3], T0[:3, :3]
    dR = tk.log_R(target_R @ R0.T)
    dp = np.asarray(target_p, float) - p0
    max_dq = 0.0
    for k in range(1, steps + 1):
        t = k / steps
        p_t = p0 + t * dp
        R_t = tk.exp_so3(t * dR) @ R0
        for _ in range(dls_iters):
            e = optical_error(q, p_t, R_t)
            if np.linalg.norm(e) < tol:
                break
            J = optical_jacobian(q)
            dq = J.T @ np.linalg.solve(J @ J.T + (lam**2) * np.eye(6), e)
            n = float(np.linalg.norm(dq))
            if n > step_cap:
                dq *= step_cap / n
            q = np.clip(q + dq, LIMITS[:, 0], LIMITS[:, 1])
            max_dq = max(max_dq, n)
    T = fk_color(q)
    ep = float(np.linalg.norm(target_p - T[:3, 3]))
    er = float(np.linalg.norm(tk.log_R(target_R @ T[:3, :3].T)))
    return q, ep, er, max_dq


def multi_start_optical_ik(
    target_p: np.ndarray,
    target_R: np.ndarray,
    seeds: Sequence[np.ndarray],
    probe: Optional[CollisionProbe] = None,
    pos_tol: float = 0.01,
    rot_tol: float = math.radians(2.0),
) -> Dict:
    best = None
    attempts = []
    for i, seed in enumerate(seeds):
        q, ep, er, max_dq = local_optical_ik(seed, target_p, target_R)
        coll = bool(probe.in_collision(q)) if probe is not None else None
        att = {
            "seed_index": i,
            "ep": ep,
            "er": er,
            "max_dq": max_dq,
            "collision": coll,
            "slack": joint_slack(q),
            "q": [float(x) for x in q],
        }
        attempts.append(att)
        score = ep + 0.2 * er + (0.5 if coll else 0.0) - 0.02 * joint_slack(q)
        if best is None or score < best["score"]:
            best = {**att, "score": score, "q_arr": q}
    ok = best is not None and best["ep"] < pos_tol and best["er"] < rot_tol and not best["collision"]
    return {"ok": bool(ok), "best": {k: v for k, v in best.items() if k != "q_arr"}, "attempts": attempts, "q": best["q_arr"]}


def continuous_path_ok(
    q0: np.ndarray,
    q1: np.ndarray,
    probe: CollisionProbe,
    n_seg: int = 40,
    dist_eps: float = -1e-4,
) -> Dict:
    """Linear joint-space interpolation collision check (necessary but not sufficient).
    If this fails, also try local optical walk — a single bad linear interp ≠ unreachable.
    """
    q0 = np.asarray(q0, float)
    q1 = np.asarray(q1, float)
    hit = None
    for i in range(n_seg + 1):
        t = i / n_seg
        q = (1 - t) * q0 + t * q1
        q = np.clip(q, LIMITS[:, 0], LIMITS[:, 1])
        cons = probe.contacts(q, dist_eps=dist_eps)
        if cons:
            hit = {"t": t, "contacts": cons[:5]}
            break
    if hit is None:
        return {"ok": True, "method": "joint_linear", "hit": None}
    # retry via local optical IK walk
    T1 = fk_color(q1)
    q_walk, ep, er, max_dq = local_optical_ik(q0, T1[:3, 3], T1[:3, :3], steps=max(n_seg, 50))
    # sample the walk by re-running steps and checking — approximate with denser joint lerp of walk result path
    # Check waypoints along optical walk by progressive targets
    hit2 = None
    T0 = fk_color(q0)
    p0, R0 = T0[:3, 3], T0[:3, :3]
    p1, R1 = T1[:3, 3], T1[:3, :3]
    dR = tk.log_R(R1 @ R0.T)
    q = q0.copy()
    for i in range(1, n_seg + 1):
        t = i / n_seg
        p_t = p0 + t * (p1 - p0)
        R_t = tk.exp_so3(t * dR) @ R0
        q, _, _, _ = local_optical_ik(q, p_t, R_t, steps=1, dls_iters=12)
        cons = probe.contacts(q, dist_eps=dist_eps)
        if cons:
            hit2 = {"t": t, "contacts": cons[:5]}
            break
    if hit2 is None and ep < 0.02 and er < math.radians(3) and not probe.in_collision(q_walk):
        return {
            "ok": True,
            "method": "optical_local_walk",
            "hit_linear": hit,
            "final_ep": ep,
            "final_er": er,
            "max_dq": max_dq,
        }
    return {
        "ok": False,
        "method": "both_failed",
        "hit_linear": hit,
        "hit_walk": hit2,
        "final_ep": ep,
        "final_er": er,
    }


# ##############################################################################
# Workspace sampling
# ##############################################################################
def sample_workspace(
    probe: CollisionProbe,
    n_samples: int,
    seed: int,
    q_ref: np.ndarray,
) -> Dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    qs = rng.uniform(LIMITS[:, 0], LIMITS[:, 1], size=(n_samples, 6))
    # densify near reference and stage poses
    extra = []
    for center, nloc, scale in [
        (q_ref, max(2000, n_samples // 10), 0.35),
        (Q_STAGE416, max(1000, n_samples // 20), 0.35),
        (Q_Z030, max(800, n_samples // 25), 0.30),
        (Q_Z000, max(800, n_samples // 25), 0.30),
    ]:
        loc = center + rng.normal(0.0, scale, size=(nloc, 6))
        loc = np.clip(loc, LIMITS[:, 0], LIMITS[:, 1])
        extra.append(loc)
    qs = np.vstack([qs, *extra])
    n = len(qs)
    opt = np.zeros((n, 3))
    tcp = np.zeros((n, 3))
    pitch = np.zeros(n)
    yaw = np.zeros(n)
    roll = np.zeros(n)
    coll = np.zeros(n, dtype=bool)
    for i, q in enumerate(qs):
        Tc = fk_color(q)
        Tt = fk_tcp(q)
        att = optical_attitude(Tc)
        opt[i] = Tc[:3, 3]
        tcp[i] = Tt[:3, 3]
        pitch[i] = att["pitch_deg"]
        yaw[i] = att["yaw_deg"]
        roll[i] = att["roll_deg"]
        coll[i] = probe.in_collision(q)
        if (i + 1) % 5000 == 0:
            print(f"  sampled {i+1}/{n}", flush=True)
    return {
        "q": qs,
        "optical_pos_b": opt,
        "tcp_pos_b": tcp,
        "pitch_deg": pitch,
        "yaw_deg": yaw,
        "roll_deg": roll,
        "collision": coll,
        "optical_agl": opt[:, 2] + BASE_LINK_Z_WORLD,
        "tcp_agl": tcp[:, 2] + BASE_LINK_Z_WORLD,
    }


def summarize_layers(samples: Dict[str, np.ndarray], mask: np.ndarray, pitch_tol: float = 10.0) -> List[Dict]:
    layers = []
    agl = samples["optical_agl"]
    zmin, zmax = float(np.min(agl[mask])), float(np.max(agl[mask]))
    # include dedicated 0.88 band
    edges = list(np.arange(math.floor(zmin * 10) / 10.0, math.ceil(zmax * 10) / 10.0 + 1e-9, HEIGHT_BIN))
    if 0.88 not in edges and 0.83 not in [round(e, 2) for e in edges]:
        pass
    # build bins; force a bin centered on 0.88 as [0.83, 0.93)
    special = (0.83, 0.93)
    bin_list = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
    if special not in bin_list:
        bin_list.append(special)
    bin_list = sorted(set((round(a, 2), round(b, 2)) for a, b in bin_list))
    for z0, z1 in bin_list:
        m = mask & (agl >= z0) & (agl < z1)
        if not np.any(m):
            layers.append({"z0": z0, "z1": z1, "n": 0})
            continue
        x = samples["optical_pos_b"][m, 0]
        y = samples["optical_pos_b"][m, 1]
        p = samples["pitch_deg"][m]
        yw = samples["yaw_deg"][m]
        r = samples["roll_deg"][m]
        # near-horizontal subset
        mh = m & (np.abs(samples["pitch_deg"]) <= pitch_tol) & (np.abs(samples["roll_deg"]) <= pitch_tol)
        horiz = {}
        if np.any(mh):
            horiz = {
                "n": int(mh.sum()),
                "x_min": float(samples["optical_pos_b"][mh, 0].min()),
                "x_max": float(samples["optical_pos_b"][mh, 0].max()),
                "y_min": float(samples["optical_pos_b"][mh, 1].min()),
                "y_max": float(samples["optical_pos_b"][mh, 1].max()),
            }
        layers.append(
            {
                "z0": z0,
                "z1": z1,
                "n": int(m.sum()),
                "x_min": float(x.min()),
                "x_max": float(x.max()),
                "y_min": float(y.min()),
                "y_max": float(y.max()),
                "pitch_min": float(p.min()),
                "pitch_max": float(p.max()),
                "yaw_min": float(yw.min()),
                "yaw_max": float(yw.max()),
                "roll_min": float(r.min()),
                "roll_max": float(r.max()),
                "horizontal_subset": horiz,
                "note": "per-sample joint solutions; do NOT combine independent extrema into one pose",
            }
        )
    return layers


def ik_boundary_refine(
    probe: CollisionProbe,
    q_ref: np.ndarray,
    samples: Dict[str, np.ndarray],
    mask: np.ndarray,
    n_probe: int = 80,
) -> List[Dict]:
    """IK-check sparse / extreme optical poses from the feasible set."""
    idx = np.where(mask)[0]
    if len(idx) == 0:
        return []
    opt = samples["optical_pos_b"][idx]
    # pick extremes
    picks = []
    for axis in range(3):
        picks.append(idx[int(np.argmin(opt[:, axis]))])
        picks.append(idx[int(np.argmax(opt[:, axis]))])
    # random sparse
    rng = np.random.default_rng(1)
    extra = rng.choice(idx, size=min(n_probe, len(idx)), replace=False)
    picks = list(dict.fromkeys(list(picks) + list(map(int, extra))))
    out = []
    for i in picks:
        q = samples["q"][i]
        T = fk_color(q)
        # re-solve from q_ref continuously
        path = continuous_path_ok(q_ref, q, probe, n_seg=30)
        out.append(
            {
                "sample_index": int(i),
                "optical_pos_b": [float(x) for x in T[:3, 3]],
                "optical_agl": agl_from_base_z(T[2, 3]),
                "path": path,
            }
        )
    return out


# ##############################################################################
# FOV / coverage geometry
# ##############################################################################
def coverage_geometry(default: PoseRecord, K: Dict[str, float]) -> Dict:
    """Analytic coverage for assumed table / shelf / floor targets (base fixed)."""
    # Assumed scene geometry (labeled as assumptions in figures)
    assumptions = {
        "table_height_m": 0.75,
        "table_depth_m": 0.60,
        "table_width_m": 1.20,
        "table_front_x_m": 0.90,
        "shelf_heights_m": [0.40, 0.80, 1.20, 1.60],
        "shelf_depth_m": 0.35,
        "shelf_front_x_m": 1.00,
        "target_cube_m": 0.08,
        "floor_target_xy": [1.20, 0.0],
        "note": "ASSUMED furniture sizes for geometry illustration, not HM3D assets",
    }
    W, H = int(K["width"]), int(K["height"])
    hfov = math.radians(K["hfov_deg"])
    vfov = math.radians(K["vfov_deg"])

    def cam_from_record(rec: PoseRecord):
        p = np.array(rec.optical_pos_b, float)
        R = np.array(rec.optical_R, float)
        return p, R

    def project_point(p_w, p_c, R_c):
        # world (base) → optical
        pw = np.asarray(p_w, float)
        x = R_c.T @ (pw - p_c)
        if x[2] <= 1e-6:
            return None
        u = K["fx"] * (x[0] / x[2]) + K["cx"]
        v = K["fy"] * (x[1] / x[2]) + K["cy"]
        return {"u": float(u), "v": float(v), "z": float(x[2]), "in_frame": (0 <= u < W and 0 <= v < H)}

    def visible_height_band(p_c, R_c, x_plane: float, y0: float = 0.0):
        """At fixed forward plane x=x_plane, y=y0, heights where optical center ray ±VFOV/2 hits."""
        # ray directions in optical for image center and vertical edges
        def ray(u, v):
            x = (u - K["cx"]) / K["fx"]
            y = (v - K["cy"]) / K["fy"]
            d_o = np.array([x, y, 1.0])
            d_o /= np.linalg.norm(d_o)
            return R_c @ d_o

        hits = []
        for v in (0.0, K["cy"], H - 1.0):
            d = ray(K["cx"], v)
            if abs(d[0]) < 1e-9:
                continue
            t = (x_plane - p_c[0]) / d[0]
            if t <= 0:
                continue
            hit = p_c + t * d
            hits.append(float(hit[2] + BASE_LINK_Z_WORLD))
        if not hits:
            return None
        return {"z_agl_min": min(hits), "z_agl_max": max(hits), "hits_agl": hits}

    def occlusion_example():
        # Table edge occlusion: camera looking over table front edge toward a target behind.
        table_h = assumptions["table_height_m"]
        edge = np.array([assumptions["table_front_x_m"], 0.0, table_h - BASE_LINK_Z_WORLD])
        target = np.array(
            [
                assumptions["table_front_x_m"] + 0.35,
                0.0,
                table_h + 0.04 - BASE_LINK_Z_WORLD,
            ]
        )
        p_c = np.array(default.optical_pos_b, float)
        # line of sight cam→target
        los = target - p_c
        # intersect with vertical plane of table front
        if abs(los[0]) < 1e-9:
            blocked = False
            hit_z = None
        else:
            t = (edge[0] - p_c[0]) / los[0]
            hit = p_c + t * los
            hit_z = float(hit[2] + BASE_LINK_Z_WORLD)
            # blocked if LOS crosses front plane below table top before reaching target
            blocked = (0 < t < 1) and (hit[2] + BASE_LINK_Z_WORLD < table_h - 1e-3)
        return {
            "camera_optical_pos_b": default.optical_pos_b,
            "camera_optical_agl": default.optical_agl_m,
            "table_edge_xyz_b": [float(x) for x in edge],
            "table_edge_agl": table_h,
            "target_xyz_b": [float(x) for x in target],
            "target_agl": float(target[2] + BASE_LINK_Z_WORLD),
            "los_hit_front_plane_agl": hit_z,
            "occluded_by_table_edge": bool(blocked),
            "assumptions": assumptions,
        }

    p0, R0 = cam_from_record(default)
    # pitch-only virtual cameras (same position)
    def pitched(pitch_deg: float) -> PoseRecord:
        # rotate optical about base Y (right) through camera: approx Ry on look
        pr = math.radians(pitch_deg)
        # build R: look dir = (cos pr, 0, sin pr) in base, up accordingly, roll=0
        fwd = np.array([math.cos(pr), 0.0, math.sin(pr)])
        right = np.array([0.0, -1.0, 0.0])  # base -Y
        down = np.cross(fwd, right)  # not orthonormalize carefully
        # OpenCV: columns = right, down, fwd
        # For look +X with pitch: right should be ≈ +Y? Wait look +X, level: right=+Y? 
        # From measured stage410 R: right ≈ [0, -1, 0] i.e. -Y. down ≈ [0,0,-1]? 
        # Measured R columns: right=[~0,~-1,~0], down=[~0,~0,~-1] wait:
        # R_opt stage410-like: [[0,-0,1],[-1,0,0],[0,-1,0]] approx → right=+small, down≈-Y? 
        # Actually: row0=[~,~,1] so fwd=+X; row1=[-1,~,~] so right Y component -1 → right=-Y
        # up = -down; down = R[:,1]
        right = np.array([0.0, -1.0, 0.0])
        down = np.cross(fwd, right)
        down /= np.linalg.norm(down) + 1e-12
        right = np.cross(down, fwd)
        right /= np.linalg.norm(right) + 1e-12
        R = np.column_stack([right, down, fwd])
        rec = PoseRecord(
            name=f"virtual_pitch_{pitch_deg}",
            q=default.q,
            tcp_pos_b=default.tcp_pos_b,
            tcp_agl_m=default.tcp_agl_m,
            optical_pos_b=default.optical_pos_b,
            optical_agl_m=default.optical_agl_m,
            optical_R=R.tolist(),
            pitch_deg=float(pitch_deg),
            yaw_deg=0.0,
            roll_deg=0.0,
            forward_offset_m=default.forward_offset_m,
            lateral_offset_m=default.lateral_offset_m,
            joint_slack_rad=default.joint_slack_rad,
            source="virtual_pitch_only",
        )
        return rec

    modes = {
        "default_horizontal": default,
        "pitch_down_30": pitched(-30.0),
        "pitch_up_30": pitched(30.0),
    }

    results = {"assumptions": assumptions, "intrinsics": K, "modes": {}, "occlusion_example": occlusion_example()}
    cube = assumptions["target_cube_m"]
    targets = {
        "floor": [assumptions["floor_target_xy"][0], assumptions["floor_target_xy"][1], 0.04 - BASE_LINK_Z_WORLD],
        "table_inner": [
            assumptions["table_front_x_m"] + 0.25,
            0.0,
            assumptions["table_height_m"] + 0.04 - BASE_LINK_Z_WORLD,
        ],
        "shelf_0p8": [assumptions["shelf_front_x_m"] + 0.10, 0.0, 0.80 + 0.04 - BASE_LINK_Z_WORLD],
        "shelf_1p2": [assumptions["shelf_front_x_m"] + 0.10, 0.0, 1.20 + 0.04 - BASE_LINK_Z_WORLD],
    }
    for mname, rec in modes.items():
        p_c, R_c = cam_from_record(rec)
        entry = {
            "optical_agl": rec.optical_agl_m,
            "pitch_deg": rec.pitch_deg,
            "table_plane_visible_height": visible_height_band(p_c, R_c, assumptions["table_front_x_m"] + 0.25),
            "shelf_plane_visible_height": visible_height_band(p_c, R_c, assumptions["shelf_front_x_m"] + 0.10),
            "targets": {},
            "near_field_blind_m": None,
        }
        # near-field blind: minimum Z along optical for ground intersection of bottom ray
        d_bottom = R_c @ np.array([0.0, (H - 1 - K["cy"]) / K["fy"], 1.0])
        d_bottom = d_bottom / (np.linalg.norm(d_bottom) + 1e-12)
        # intersect z_world=0.02
        if abs(d_bottom[2]) > 1e-9:
            t = (0.02 - BASE_LINK_Z_WORLD - p_c[2]) / d_bottom[2]
            if t > 0:
                hit = p_c + t * d_bottom
                entry["near_field_blind_m"] = float(np.hypot(hit[0], hit[1]))
        for tname, tw in targets.items():
            proj = project_point(tw, p_c, R_c)
            pix = None
            if proj and proj["z"] > 0:
                # approx projected size
                pix = (K["fx"] * cube / proj["z"])
            entry["targets"][tname] = {
                "projection": proj,
                "approx_pixel_width": float(pix) if pix is not None else None,
                "geometric_visible": bool(proj["in_frame"]) if proj else False,
                "detection_success": "not_evaluated_offline",
            }
        results["modes"][mname] = entry

    # Multi-view union: default + pitch ±30 at same position
    union_z = []
    for rec in modes.values():
        p_c, R_c = cam_from_record(rec)
        band = visible_height_band(p_c, R_c, assumptions["shelf_front_x_m"] + 0.10)
        if band:
            union_z.append(band)
    results["multi_view_shelf_union"] = {
        "bands": union_z,
        "z_agl_min": min(b["z_agl_min"] for b in union_z) if union_z else None,
        "z_agl_max": max(b["z_agl_max"] for b in union_z) if union_z else None,
        "note": "same optical position, pitch-only; translation modes reported separately from samples",
    }
    results["vfov_vs_optical_axis"] = {
        "single_frame_hfov_deg": K["hfov_deg"],
        "single_frame_vfov_deg": K["vfov_deg"],
        "optical_axis_adjust": "arm pitch/yaw of camera optical frame",
        "multi_view_union": "union of frusta over reachable poses",
    }
    return results


# ##############################################################################
# Policy evidence (reuse existing trajectories — no GPU policy rollout)
# ##############################################################################
def load_policy_evidence() -> Dict:
    out: Dict = {
        "policy": str(POLICY_PT),
        "sha256": None,
        "command_box": {
            "FULL_BOUNDS_pos_xyz_m": [[0.00, 0.60], [-0.435, 0.065], [-0.40, 0.60]],
            "FULL_BOUNDS_rpy_deg": [[-30, 30], [-30, 30], [-30, 30]],
            "relative_to": "stage416_default_TCP_[0.6998,-0.065,0.4727]",
            "note": "command limits ≠ guaranteed stable tracking",
        },
        "trajectories": {},
        "steady_eval": {},
        "status": {},
    }
    if POLICY_PT.exists():
        out["sha256"] = (
            subprocess.check_output(["sha256sum", str(POLICY_PT)], text=True).split()[0]
        )
    # raise / look bundles
    traj_files = {
        "raise_z030": Path("/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage416_m18000_z030.json"),
        "raise_z000": Path("/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage416_m18000_z000.json"),
        "look_level": Path("/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_look_bundle_stage416_m18000_z030/look_level.json"),
        "look_up": Path("/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_look_bundle_stage416_m18000_z030/look_up.json"),
        "look_down": Path("/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_look_bundle_stage416_m18000_z030/look_down.json"),
    }
    for name, path in traj_files.items():
        if not path.exists():
            out["trajectories"][name] = {"exists": False, "path": str(path)}
            continue
        d = json.loads(path.read_text())
        q = np.array(d.get("arm_q_final") or d.get("arm_q") or [], float)
        if q.size != 6 and "look_level_arm_q" in d:
            q = np.array(d["look_level_arm_q"], float)
        # look files structure
        if q.size != 6:
            # try common keys
            for k in ("arm_q_final", "final_arm_q", "q"):
                if k in d and len(d[k]) == 6:
                    q = np.array(d[k], float)
        rec = None
        if q.size == 6:
            rec = asdict(pose_record(name, q, source=str(path)))
        out["trajectories"][name] = {
            "exists": True,
            "path": str(path),
            "ee_pos_err_final": d.get("ee_pos_err_final"),
            "ee_ori_err_deg_final": d.get("ee_ori_err_deg_final"),
            "base_drift_m": d.get("base_drift_m"),
            "tcp_agl_mujoco_m": d.get("tcp_agl_mujoco_m"),
            "n_policy_steps": d.get("n_policy_steps"),
            "control": d.get("control"),
            "pose": rec,
        }
    # steady special CSV
    csv_path = LOCO_ROOT / "outputs/stage416/ppo_precision_20k_seed42/eval_steady_special_416_18000.csv"
    if csv_path.exists():
        rows = list(csv.DictReader(csv_path.open()))
        by_cat: Dict[str, List] = {}
        for r in rows:
            by_cat.setdefault(r["category"], []).append(r)
        summary = {}
        for cat, rs in by_cat.items():
            frac = [float(r["success50_5_frac"]) for r in rs]
            drift = [float(r["base_drift_mm"]) for r in rs]
            pos = [float(r["pos_median_mm"]) for r in rs]
            summary[cat] = {
                "n_seeds": len(rs),
                "success50_5_mean": float(np.mean(frac)),
                "pos_median_mm_mean": float(np.mean(pos)),
                "base_drift_mm_mean": float(np.mean(drift)),
                "dz": float(rs[0]["dz"]),
                "pitch_deg": float(rs[0]["pitch_deg"]),
            }
        out["steady_eval"] = {"path": str(csv_path), "by_category": summary}
    # held-out success
    hpath = LOCO_ROOT / "outputs/stage416/ppo_precision_20k_seed42/eval_heldout_416_18000.csv"
    if hpath.exists():
        rows = list(csv.DictReader(hpath.open()))
        fr = [float(r["success50_5_frac"]) for r in rows]
        out["heldout_eval"] = {
            "path": str(hpath),
            "n": len(rows),
            "success50_5_mean": float(np.mean(fr)),
        }
    # mapping of evidence layers
    out["status"] = {
        "ik_reachable": "measured_in_this_report",
        "command_box_limits": "FULL_BOUNDS from workspace_limits.py (stage416)",
        "policy_stable_tracking": "only poses with trajectory/eval evidence below; 0.88m stage410 home not directly re-rolled this session",
        "scale_cross_check": "0.7× Habitat FK raised optical≈0.881m (ppo_raise_habitat_fk_070.json) ≈ 1.0× stage410 optical; do not treat scale product as new measurement",
    }
    return out


# ##############################################################################
# Habitat mapping helpers
# ##############################################################################
def habitat_mapping(default: PoseRecord, candidates: List[Dict]) -> Dict:
    """Map real optical poses to Habitat agent-relative camera deltas.

    Habitat ObjectNav default: optical center above agent origin at 0.88 m,
    look horizontal forward, square-pixel HFOV 79°, 640×480.
    Do NOT bake the real camera's intrinsic forward offset into the Habitat
    *initial* viewpoint; report relative deltas for optional dynamic cameras.
    """
    # Habitat world: Y-up; agent forward -Z in render cam, but sensor height along +Y.
    # Base frame here: X forward, Y left, Z up.
    # Convert base → Habitat agent: (x_h, y_h, z_h) = (x_b, z_b_agl, -y_b) with yaw=0 agent.
    def base_to_hab_agent(p_b, agl):
        return [float(p_b[0]), float(agl), float(-p_b[1])]

    p0 = np.array(default.optical_pos_b, float)
    # Zero-increment Habitat camera: height 0.88, XY at agent center (0,0)
    habitat_default = {
        "optical_in_agent": [0.0, TARGET_OPTICAL_AGL, 0.0],
        "look": "horizontal_forward",
        "roll": 0.0,
        "note": "ApexNav/HM3D ObjectNav aligned; ignores real forward/lateral mount bias at init",
    }
    real_default_hab = {
        "optical_in_base": default.optical_pos_b,
        "optical_agl": default.optical_agl_m,
        "forward_bias_m": default.forward_offset_m,
        "lateral_bias_m": default.lateral_offset_m,
        "as_hab_agent_xyz": base_to_hab_agent(p0, default.optical_agl_m),
        "mapping_error_vs_habit_init": {
            "dxy_m": float(np.hypot(p0[0], p0[1])),
            "dz_m": float(default.optical_agl_m - TARGET_OPTICAL_AGL),
            "pitch_deg": default.pitch_deg,
            "yaw_deg": default.yaw_deg,
            "roll_deg": default.roll_deg,
        },
    }
    tests = []
    for c in candidates:
        p = np.array(c["optical_pos_b"], float)
        agl = float(c["optical_agl_m"])
        # relative to real default optical
        dp_real = p - p0
        dagl = agl - default.optical_agl_m
        # Habitat overlay: start from 0.88 agent-center, add validated relative motion
        # (translation in base axes, without re-adding absolute forward bias)
        hab_delta = {
            "d_forward_m": float(dp_real[0]),
            "d_left_m": float(dp_real[1]),
            "d_up_m": float(dagl),
            "dpitch_deg": float(c["pitch_deg"] - default.pitch_deg),
            "dyaw_deg": float(c["yaw_deg"] - default.yaw_deg),
            "droll_deg": float(c["roll_deg"] - default.roll_deg),
            "rotation_order": "R = Rz(dyaw) @ Ry(dpitch) @ Rx(droll) on optical axes expressed in base/Habitat-up",
            "optical_axis": "+Z_optical_forward_OpenCV; Habitat_render = optical @ Rx(pi)",
        }
        tests.append(
            {
                "name": c["name"],
                "relative_to_real_default": hab_delta,
                "habitat_camera_xyz_if_overlay": [
                    hab_delta["d_forward_m"],
                    TARGET_OPTICAL_AGL + hab_delta["d_up_m"],
                    -hab_delta["d_left_m"],
                ],
                "continuous_verified": c.get("continuous_ok"),
                "policy_evidence": c.get("policy_evidence"),
            }
        )
    # Explicit conversion tests requested
    conversion_tests = [
        {"name": "zero_increment", "d": [0, 0, 0], "rpy_deg": [0, 0, 0]},
        {"name": "raise_plus_0p10", "d": [0, 0, 0.10], "rpy_deg": [0, 0, 0]},
        {"name": "lateral_plus_0p10", "d": [0, 0.10, 0], "rpy_deg": [0, 0, 0]},
        {"name": "look_down_30", "d": [0, 0, 0], "rpy_deg": [0, -30, 0]},
    ]
    return {
        "habitat_default_init": habitat_default,
        "real_default_reference": real_default_hab,
        "coordinate_notes": {
            "base": "X forward, Y left, Z up; wheel contact z_world=0; base_link_z=0.4071",
            "optical": "OpenCV +X right +Y down +Z forward",
            "habitat_agent": "Y up; report overlay deltas so init stays at 0.88 without double-counting mount XY bias",
            "rotation_units": "degrees in JSON summaries; radians in solvers",
        },
        "candidate_overlays": tests,
        "conversion_tests_requested": conversion_tests,
    }


# ##############################################################################
# Plots
# ##############################################################################
def plot_side_view(default: PoseRecord, candidates: List[Dict], out: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    # chassis box approx
    ax.add_patch(plt.Rectangle((-0.65, 0), 1.30, 0.35, fill=False, linestyle="--", label="chassis approx"))
    ax.axhline(0.0, color="k", lw=1)
    ax.axhline(TARGET_OPTICAL_AGL, color="0.5", ls=":", label="0.88 m")
    # default optical
    ax.plot(default.forward_offset_m, default.optical_agl_m, "o", color="C0", label="default optical")
    R = np.array(default.optical_R)
    fwd = R[:, 2]
    ax.arrow(
        default.forward_offset_m,
        default.optical_agl_m,
        0.25 * fwd[0],
        0.25 * fwd[2],
        head_width=0.03,
        color="C0",
    )
    ax.plot(default.tcp_pos_b[0], default.tcp_agl_m, "x", color="C0", label="default TCP")
    for c in candidates:
        ax.plot(c["optical_pos_b"][0], c["optical_agl_m"], "o", label=c["name"])
        fwd = np.array(c["optical_R"])[:, 2]
        ax.arrow(
            c["optical_pos_b"][0],
            c["optical_agl_m"],
            0.2 * fwd[0],
            0.2 * fwd[2],
            head_width=0.025,
            length_includes_head=True,
        )
    ax.set_xlabel("base X forward (m)")
    ax.set_ylabel("AGL Z (m)")
    ax.set_title("Default observation config — side view (1.0×)")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_workspace_3view(samples: Dict[str, np.ndarray], mask: np.ndarray, out: Path, title: str) -> None:
    p = samples["optical_pos_b"][mask]
    agl = samples["optical_agl"][mask]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    axes[0].scatter(p[:, 0], p[:, 1], s=2, alpha=0.25, c=agl, cmap="viridis")
    axes[0].set_xlabel("X fwd"); axes[0].set_ylabel("Y left"); axes[0].set_title("top (XY)")
    axes[0].set_aspect("equal", adjustable="datalim")
    axes[1].scatter(p[:, 0], agl, s=2, alpha=0.25, c=samples["pitch_deg"][mask], cmap="coolwarm")
    axes[1].axhline(0.88, color="k", ls=":")
    axes[1].set_xlabel("X fwd"); axes[1].set_ylabel("AGL"); axes[1].set_title("side (X-Z)")
    axes[2].scatter(p[:, 1], agl, s=2, alpha=0.25, c=samples["yaw_deg"][mask], cmap="coolwarm")
    axes[2].axhline(0.88, color="k", ls=":")
    axes[2].set_xlabel("Y left"); axes[2].set_ylabel("AGL"); axes[2].set_title("front (Y-Z)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_height_pitch(samples: Dict[str, np.ndarray], mask: np.ndarray, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(6, 5))
    hb = ax.hexbin(
        samples["optical_agl"][mask],
        samples["pitch_deg"][mask],
        gridsize=40,
        cmap="magma",
        mincnt=1,
    )
    ax.axvline(0.88, color="c", ls="--", label="0.88 m")
    ax.set_xlabel("optical AGL (m)")
    ax.set_ylabel("optical pitch (deg)")
    ax.set_title("Height–pitch joint distribution (collision-free samples)")
    fig.colorbar(hb, ax=ax, label="count")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_occlusion(cov: Dict, out: Path) -> None:
    ex = cov["occlusion_example"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    cam = np.array(ex["camera_optical_pos_b"])
    edge = np.array(ex["table_edge_xyz_b"])
    tgt = np.array(ex["target_xyz_b"])
    ax.plot(cam[0], cam[2] + BASE_LINK_Z_WORLD, "o", label="camera optical")
    ax.plot(edge[0], ex["table_edge_agl"], "s", label="table front edge")
    ax.plot(tgt[0], ex["target_agl"], "^", label="table-inner target")
    ax.plot(
        [cam[0], tgt[0]],
        [cam[2] + BASE_LINK_Z_WORLD, ex["target_agl"]],
        "-",
        color="C3",
        label="line of sight",
    )
    ax.plot([edge[0], edge[0]], [0, ex["table_edge_agl"]], "k-", lw=2, label="table front")
    ax.axhline(0, color="0.4")
    ax.set_xlabel("base X (m)")
    ax.set_ylabel("AGL (m)")
    ax.set_title(
        f"Table-edge occlusion example (ASSUMED sizes); occluded={ex['occluded_by_table_edge']}"
    )
    ax.legend(fontsize=7)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_shelf_compare(cov: Dict, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    xs = []
    for i, (name, mode) in enumerate(cov["modes"].items()):
        band = mode.get("shelf_plane_visible_height")
        if not band:
            continue
        ax.plot([i, i], [band["z_agl_min"], band["z_agl_max"]], "o-", label=name)
        xs.append(i)
    for h in cov["assumptions"]["shelf_heights_m"]:
        ax.axhline(h, color="0.7", ls=":")
    ax.set_xticks(range(len(cov["modes"])))
    ax.set_xticklabels(list(cov["modes"].keys()), rotation=15)
    ax.set_ylabel("visible height AGL at shelf plane (m)")
    ax.set_title("Shelf plane coverage: default vs pitch-only (ASSUMED shelf x)")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


# ##############################################################################
# Candidate extraction
# ##############################################################################
def extract_candidates(
    probe: CollisionProbe,
    q_ref: np.ndarray,
    samples: Dict[str, np.ndarray],
    mask_coll_free: np.ndarray,
) -> List[Dict]:
    """Select purpose-named viewpoints that are actually feasible."""
    specs = [
        ("horizontal_forward_0p88", dict(agl=0.88, pitch=0, yaw=0, x=None)),
        ("high_look_down", dict(agl=1.35, pitch=-30, yaw=0, x=None)),
        ("low_observe", dict(agl=0.55, pitch=10, yaw=0, x=None)),
        ("forward_reach_level", dict(agl=0.88, pitch=0, yaw=0, x=1.15)),
        ("left_side_view", dict(agl=0.88, pitch=0, yaw=35, x=None)),
        ("right_side_view", dict(agl=0.88, pitch=0, yaw=-35, x=None)),
    ]
    # seed set
    seeds = [q_ref, Q_STAGE410, Q_STAGE416, Q_Z000, Q_Z030, Q_LOOK_UP, Q_LOOK_DOWN]
    idx = np.where(mask_coll_free)[0]
    rng = np.random.default_rng(0)
    if len(idx):
        seeds.extend(list(samples["q"][rng.choice(idx, size=min(40, len(idx)), replace=False)]))

    cands = []
    for name, sp in specs:
        # find nearest sample as warm start target
        best_i = None
        best_cost = 1e9
        for i in idx:
            agl = samples["optical_agl"][i]
            cost = abs(agl - sp["agl"]) + 0.02 * abs(samples["pitch_deg"][i] - sp["pitch"])
            cost += 0.02 * abs(samples["yaw_deg"][i] - sp["yaw"])
            if sp["x"] is not None:
                cost += 0.5 * abs(samples["optical_pos_b"][i, 0] - sp["x"])
            if cost < best_cost:
                best_cost = cost
                best_i = int(i)
        if best_i is None:
            cands.append({"name": name, "ok": False, "reason": "no_collision_free_samples"})
            continue
        # build target pose: keep sample position/attitude close to request
        T = fk_color(samples["q"][best_i])
        # adjust attitude toward requested pitch/yaw, roll=0, at desired height if possible
        pitch = math.radians(sp["pitch"])
        yaw = math.radians(sp["yaw"])
        fwd = np.array([math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch)])
        right = np.array([-math.sin(yaw), -math.cos(yaw), 0.0])  # matches measured right≈-Y at yaw0
        if np.linalg.norm(right) < 1e-9:
            right = np.array([0.0, -1.0, 0.0])
        right = right / np.linalg.norm(right)
        down = np.cross(fwd, right)
        down /= np.linalg.norm(down) + 1e-12
        right = np.cross(down, fwd)
        right /= np.linalg.norm(right) + 1e-12
        R_tgt = np.column_stack([right, down, fwd])
        p_tgt = T[:3, 3].copy()
        p_tgt[2] = sp["agl"] - BASE_LINK_Z_WORLD
        if sp["x"] is not None:
            p_tgt[0] = sp["x"]
        sol = multi_start_optical_ik(p_tgt, R_tgt, seeds + [samples["q"][best_i]], probe=probe)
        if not sol["ok"]:
            # keep closest sample as approximate candidate with residual
            q = samples["q"][best_i]
            rec = pose_record(name, q, source="nearest_sample_approx")
            path = continuous_path_ok(q_ref, q, probe)
            cands.append(
                {
                    **asdict(rec),
                    "ok": False,
                    "exact_ik": False,
                    "residual_pos_m": float(np.linalg.norm(p_tgt - fk_color(q)[:3, 3])),
                    "residual_rot_rad": float(
                        np.linalg.norm(tk.log_R(R_tgt @ fk_color(q)[:3, :3].T))
                    ),
                    "continuous_ok": path["ok"],
                    "path": path,
                    "policy_evidence": "unverified",
                    "note": "no exact IK under pitch/yaw/height/roll constraints; nearest feasible sample kept",
                }
            )
            continue
        q = sol["q"]
        rec = pose_record(name, q, source="multi_start_optical_ik")
        path = continuous_path_ok(q_ref, q, probe)
        path_back = continuous_path_ok(q, q_ref, probe)
        cands.append(
            {
                **asdict(rec),
                "ok": True,
                "exact_ik": True,
                "ik_ep": sol["best"]["ep"],
                "ik_er": sol["best"]["er"],
                "continuous_ok": path["ok"],
                "return_ok": path_back["ok"],
                "path": path,
                "path_return": path_back,
                "path_cost_l1_rad": float(np.abs(q - q_ref).sum()),
                "policy_evidence": "unverified",
                "note": "IK+collision+continuous from default; policy tracking not claimed unless listed in evidence",
            }
        )
    return cands


# ##############################################################################
# Report writer
# ##############################################################################
def git_rev(path: Path) -> str:
    try:
        return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    except Exception as e:
        return f"unknown:{e}"


def json_default(o):
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def dumps_json(obj, **kwargs) -> str:
    return json.dumps(obj, default=json_default, **kwargs)


def write_report(md_path: Path, payload: Dict) -> None:
    d = payload
    default = d["default_config"]
    lines = []
    lines.append("# Full-scale camera workspace & Habitat viewpoint mapping")
    lines.append("")
    lines.append(f"- Generated: `{d['meta']['generated_utc']}`")
    lines.append(f"- VLN repo: `{d['meta']['vln_git']}`")
    lines.append(f"- LocoManip_Lab: `{d['meta']['loco_git']}` (branch rangercr10-teleop)")
    lines.append(f"- URDF: `{d['meta']['urdf']}`")
    lines.append(f"- MuJoCo: `{d['meta']['mujoco_xml']}`")
    lines.append(f"- Policy: `{d['meta']['policy']}` sha256=`{d['meta']['policy_sha256']}`")
    lines.append(f"- Scale: **1.0×**; base fixed; wheels on ground z=0; `{GRIPPER_FIXED_NOTE}`")
    lines.append("")
    lines.append("## Protection / compute")
    lines.append("")
    lines.append(
        f"- Did not acquire/release sim lock; VLFM lock owner at start: `{d['meta'].get('lock_at_start')}`"
    )
    lines.append("- CPU-only MuJoCo collision + numpy FK/IK; `MUJOCO_GL=disabled`; thread caps = 2")
    lines.append("")
    lines.append("## Frames & extrinsics")
    lines.append("")
    lines.append("| Frame | Definition |")
    lines.append("|---|---|")
    lines.append("| ground | wheel contact plane, world z=0 |")
    lines.append(f"| base_link | z={BASE_LINK_Z_WORLD} m AGL (MuJoCo measured) |")
    lines.append("| arm mount | `cr10_mount_joint` xyz=`0.2462 0 0.1` in base_link |")
    lines.append("| TCP | `cr10_Link6` + offset `[0, 3e-5, 0.14389]` (teleop_kinematics) |")
    lines.append("| D455 mount | top of AG95: `d455_joint` xyz=`0 0.10 0.14` rpy=`0.7854 -1.5708 -2.3562` |")
    lines.append("| color optical | URDF `d455_color_optical_frame` (OpenCV axes) |")
    lines.append("")
    lines.append(
        f"Optical AGL = optical_z_base + {BASE_LINK_Z_WORLD}. "
        "**Do not** treat teleop `ee_offset_pos.z` as camera height."
    )
    lines.append("")
    lines.append("## Default observation config (target: 0.88 m, level, no roll)")
    lines.append("")
    lines.append(f"- Selected: **`{default['name']}`** from `{default['source']}`")
    lines.append(
        f"- Optical AGL **{default['optical_agl_m']:.4f} m**, TCP AGL **{default['tcp_agl_m']:.4f} m**"
    )
    lines.append(
        f"- Attitude pitch/yaw/roll = **{default['pitch_deg']:.3f} / {default['yaw_deg']:.3f} / {default['roll_deg']:.3f} deg**"
    )
    lines.append(
        f"- Optical XY in base: forward={default['forward_offset_m']:.3f} m, lateral={default['lateral_offset_m']:.3f} m"
    )
    lines.append(f"- Joint slack min = {default['joint_slack_rad']:.3f} rad")
    lines.append(f"- q = `{default['q']}`")
    lines.append("")
    err = d["default_search"]["error_vs_target"]
    lines.append(
        f"Target residuals: dH={err['d_agl_m']:+.4f} m, pitch={err['pitch_deg']:+.3f}°, "
        f"yaw={err['yaw_deg']:+.3f}°, roll={err['roll_deg']:+.3f}° → "
        f"**{'EXACT enough for paper default' if err['acceptable'] else 'APPROXIMATE — see residuals'}**"
    )
    lines.append("")
    lines.append("## Reachability layers")
    lines.append("")
    lines.append("### A. Joint-limit kinematic")
    lines.append(
        f"- Samples: {d['sampling']['n_total']} (uniform + local densify); joint limits = CR10 sim limits in teleop_kinematics"
    )
    lines.append(
        f"- Optical AGL range: {d['sampling']['kin_agl_min']:.3f} .. {d['sampling']['kin_agl_max']:.3f} m"
    )
    lines.append("")
    lines.append("### B. Collision-filtered + continuous from default")
    lines.append(
        f"- Collision-free samples: {d['sampling']['n_collision_free']} / {d['sampling']['n_total']}"
    )
    lines.append(
        f"- Model: `{MUJOCO_XML.name}` with {len(d['collision']['excludes'])} `<exclude>` pairs (adjacent links / wheels / gripper internals)"
    )
    lines.append(
        "- Continuity: joint-linear interp checked; on failure, optical local walk retried (one failed lerp ≠ unreachable)"
    )
    lines.append(
        f"- Continuous-ok fraction among IK boundary probes: {d['sampling'].get('continuous_probe_ok_frac')}"
    )
    lines.append("")
    lines.append("### C. Policy stable tracking (Stage 4.16 `model_18000.pt`)")
    lines.append("- Reused existing raise/look trajectories + steady eval CSVs (no new GPU rollouts).")
    pe = d["policy_evidence"]["status"]
    lines.append(f"- {pe['policy_stable_tracking']}")
    lines.append("")
    lines.append("## Answer table (for §3.2 / §4.1)")
    lines.append("")
    lines.append(d["answer_table_md"])
    lines.append("")
    lines.append("## Intrinsics")
    lines.append("")
    K = d["coverage"]["intrinsics"]
    lines.append(
        f"- Sim: 640×480, HFOV={K['hfov_deg']}°, VFOV={K['vfov_deg']:.4f}°, fx=fy={K['fx']:.3f}, cx={K['cx']}, cy={K['cy']}"
    )
    lines.append("- Real D455 calibration: **not available in-repo this run** (mark unverified).")
    lines.append("")
    lines.append("## Habitat mapping")
    lines.append("")
    lines.append(
        "Keep Habitat init optical at agent (0, 0.88, 0); overlay only validated relative deltas. "
        "Do not add the real mount forward bias on top of that init."
    )
    lines.append("")
    lines.append("## Figures")
    lines.append("")
    for fig in d["figures"]:
        lines.append(f"- `{fig}`")
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append(d["reproduce_cmd"])
    lines.append("```")
    lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")


def build_answer_table(default: PoseRecord, layers_cf: List[Dict], cands: List[Dict], policy: Dict) -> str:
    # height extremes for near-horizontal collision-free
    horiz_heights = []
    for L in layers_cf:
        h = L.get("horizontal_subset") or {}
        if h.get("n", 0) > 0:
            # approximate layer mid
            horiz_heights.append(0.5 * (L["z0"] + L["z1"]))
    # better: from candidates + default
    rows = []
    rows.append("| 问题 | 结论 | 证据层级 |")
    rows.append("|---|---|---|")
    ok088 = abs(default.optical_agl_m - 0.88) < 0.025 and abs(default.pitch_deg) < 2 and abs(default.roll_deg) < 2
    rows.append(
        f"| 0.88 m 默认水平构型能否实现 | **{'是' if ok088 else '近似'}** "
        f"(optical AGL={default.optical_agl_m:.3f} m, pitch={default.pitch_deg:.2f}°) | 运动学+无碰 |"
    )
    # horizontal min/max height from layers
    hmin = min((L["z0"] for L in layers_cf if (L.get("horizontal_subset") or {}).get("n", 0) > 0), default=float("nan"))
    hmax = max((L["z1"] for L in layers_cf if (L.get("horizontal_subset") or {}).get("n", 0) > 0), default=float("nan"))
    rows.append(
        f"| 水平前视最高/最低高度 (碰撞自由采样, \|pitch\|≤10°) | {hmax:.2f} / {hmin:.2f} m | 运动学+碰撞 |"
    )
    # per-height forward/lateral from 0.88 band
    band = next((L for L in layers_cf if abs(L["z0"] - 0.83) < 1e-6), None)
    if band and band.get("n", 0) > 0:
        hs = band.get("horizontal_subset") or band
        rows.append(
            f"| ≈0.88 m 层前伸/侧移 (水平子集) | X∈[{hs.get('x_min', band['x_min']):.2f},{hs.get('x_max', band['x_max']):.2f}], "
            f"Y∈[{hs.get('y_min', band['y_min']):.2f},{hs.get('y_max', band['y_max']):.2f}] m | 采样包络 |"
        )
    # pitch yaw ranges overall collision-free
    if layers_cf:
        pmin = min(L.get("pitch_min", 0) for L in layers_cf if L.get("n", 0) > 0)
        pmax = max(L.get("pitch_max", 0) for L in layers_cf if L.get("n", 0) > 0)
        ymin = min(L.get("yaw_min", 0) for L in layers_cf if L.get("n", 0) > 0)
        ymax = max(L.get("yaw_max", 0) for L in layers_cf if L.get("n", 0) > 0)
        rows.append(f"| 俯仰/偏航包络 (碰撞自由, 非同时可达) | pitch∈[{pmin:.0f},{pmax:.0f}]°, yaw∈[{ymin:.0f},{ymax:.0f}]° | 采样包络 |")
    # policy
    traj = policy.get("trajectories", {})
    pol_bits = []
    for k in ("raise_z030", "look_level", "look_up", "look_down"):
        if traj.get(k, {}).get("exists"):
            pol_bits.append(k)
    rows.append(
        f"| 已有连续运动+控制跟踪证据的视点 | {', '.join(pol_bits) if pol_bits else '无'} "
        f"(TCP/光心高度≈1.18–1.28 m @1×; 非 0.88 m 导航抬升包) | 策略轨迹 |"
    )
    rows.append(
        "| 推荐给 Habitat 的视点范围 | 初始固定 0.88 m 水平; 动态增量优先用已连续验证候选 "
        f"({', '.join(c['name'] for c in cands if c.get('continuous_ok'))}) | 混合 |"
    )
    rows.append(
        "| 仍未验证 | 实机 D455 标定内参; 全工作空间策略闭环跟踪; 视点间任意直达; "
        "细网格自碰之外的未建模线缆/外壳 | — |"
    )
    return "\n".join(rows)


# ##############################################################################
# Main
# ##############################################################################
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-samples", type=int, default=25000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out-repo", type=Path, default=REPO_REPORT)
    ap.add_argument("--out-shared", type=Path, default=SHARED_REPORT)
    args = ap.parse_args()

    t0 = time.time()
    args.out_repo.mkdir(parents=True, exist_ok=True)
    (args.out_repo / "figures").mkdir(exist_ok=True)
    (args.out_repo / "data").mkdir(exist_ok=True)
    args.out_shared.mkdir(parents=True, exist_ok=True)
    (args.out_shared / "samples").mkdir(exist_ok=True)
    (args.out_shared / "figures").mkdir(exist_ok=True)

    lock_at_start = ""
    lock_path = Path("/home/ubuntu/locomani/_sim_host_run.lock")
    if lock_path.exists():
        lock_at_start = lock_path.read_text(errors="ignore").strip().replace("\n", " | ")

    print("== versions ==")
    vln_git = git_rev(VLN_ROOT)
    loco_git = git_rev(LOCO_ROOT)
    policy_sha = (
        subprocess.check_output(["sha256sum", str(POLICY_PT)], text=True).split()[0]
        if POLICY_PT.exists()
        else None
    )
    print("VLN", vln_git)
    print("LOCO", loco_git)

    probe = CollisionProbe()
    print(f"excludes={len(probe.excludes)}  base contacts at stage410:", len(probe.contacts(Q_STAGE410)))

    # ----- default 0.88 search -----
    print("== default 0.88 search ==")
    # Target optical pose: AGL 0.88, look +X, roll 0. XY free but prefer near stage410.
    T_ref = fk_color(Q_STAGE410)
    target_p = T_ref[:3, 3].copy()
    target_p[2] = TARGET_OPTICAL_AGL - BASE_LINK_Z_WORLD
    # attitude from stage410 (already level)
    target_R = T_ref[:3, :3].copy()
    seeds = [
        Q_STAGE410,
        Q_STAGE416,
        Q_Z000,
        Q_Z030,
        tk.DEFAULT_Q,
        np.zeros(6),
    ]
    rng = np.random.default_rng(0)
    for _ in range(24):
        seeds.append(rng.uniform(LIMITS[:, 0], LIMITS[:, 1]))
    sol = multi_start_optical_ik(target_p, target_R, seeds, probe=probe, pos_tol=0.015, rot_tol=math.radians(2))
    if sol["ok"]:
        q_default = sol["q"]
        default_source = "multi_start_optical_ik→0.88_level"
    else:
        # Stage410 already matches to mm
        q_default = Q_STAGE410.copy()
        default_source = "stage410_ARM_DEFAULT (already ≈0.88 level)"
    default = pose_record("default_0p88_level", q_default, source=default_source)
    path_from_416 = continuous_path_ok(Q_STAGE416, q_default, probe)
    path_from_stow = continuous_path_ok(Q_STAGE410, q_default, probe)
    err = {
        "d_agl_m": default.optical_agl_m - TARGET_OPTICAL_AGL,
        "pitch_deg": default.pitch_deg,
        "yaw_deg": default.yaw_deg,
        "roll_deg": default.roll_deg,
        "acceptable": abs(default.optical_agl_m - TARGET_OPTICAL_AGL) < 0.025
        and abs(default.pitch_deg) < 2.0
        and abs(default.roll_deg) < 2.0,
    }
    print(asdict(default))
    print("error", err)

    # ----- sampling -----
    print("== sampling ==")
    samples = sample_workspace(probe, args.n_samples, args.seed, q_default)
    mask_all = np.ones(len(samples["q"]), dtype=bool)
    # ################################
    # Floor filter: ranger_cr10_simple_v2 has no arm–ground plane contacts.
    # Analytic reject if optical or TCP AGL < 0.05 m (in addition to mesh ncon).
    # ################################
    FLOOR_AGL_MIN = 0.05
    above_floor = (samples["optical_agl"] >= FLOOR_AGL_MIN) & (samples["tcp_agl"] >= FLOOR_AGL_MIN)
    mask_cf = (~samples["collision"]) & above_floor
    # continuous subset: check path from default for a subsample later
    layers_kin = summarize_layers(samples, mask_all & above_floor)
    layers_cf = summarize_layers(samples, mask_cf)
    boundary = ik_boundary_refine(probe, q_default, samples, mask_cf, n_probe=60)
    cont_ok = [b for b in boundary if b["path"]["ok"]]
    continuous_frac = len(cont_ok) / max(1, len(boundary))

    # save large samples to shared disk
    np.savez_compressed(
        args.out_shared / "samples" / "joint_workspace_samples.npz",
        q=samples["q"],
        optical_pos_b=samples["optical_pos_b"],
        tcp_pos_b=samples["tcp_pos_b"],
        pitch_deg=samples["pitch_deg"],
        yaw_deg=samples["yaw_deg"],
        roll_deg=samples["roll_deg"],
        collision=samples["collision"],
        optical_agl=samples["optical_agl"],
        tcp_agl=samples["tcp_agl"],
    )
    # small index in repo
    (args.out_repo / "data" / "samples_index.json").write_text(
        dumps_json(
            {
                "shared_npz": str(args.out_shared / "samples" / "joint_workspace_samples.npz"),
                "n_total": int(len(samples["q"])),
                "n_collision_free": int(mask_cf.sum()),
                "seed": args.seed,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # ----- candidates -----
    print("== candidates ==")
    cands = extract_candidates(probe, q_default, samples, mask_cf)
    # tag known policy evidence
    for c in cands:
        if not c.get("ok"):
            continue
        # mark look/raise proximity
        for pname, pq in [("look_up", Q_LOOK_UP), ("look_down", Q_LOOK_DOWN), ("z030", Q_Z030)]:
            if float(np.abs(np.array(c["q"]) - pq).sum()) < 0.35:
                c["policy_evidence"] = f"near_{pname}_trajectory"
    # also add verified policy poses as candidates
    policy = load_policy_evidence()
    for pname, qknown in [
        ("policy_z030_level", Q_Z030),
        ("policy_look_up", Q_LOOK_UP),
        ("policy_look_down", Q_LOOK_DOWN),
        ("policy_z000", Q_Z000),
    ]:
        rec = asdict(pose_record(pname, qknown, source="stage416_trajectory"))
        path = continuous_path_ok(q_default, qknown, probe)
        path_back = continuous_path_ok(qknown, q_default, probe)
        cands.append(
            {
                **rec,
                "ok": True,
                "exact_ik": True,
                "continuous_ok": path["ok"],
                "return_ok": path_back["ok"],
                "path": path,
                "path_return": path_back,
                "path_cost_l1_rad": float(np.abs(qknown - q_default).sum()),
                "policy_evidence": "stage416_model_18000_trajectory",
                "note": "from existing PPO raise/look bundle; tracking metrics in policy_evidence JSON",
            }
        )

    cand_path = args.out_repo / "data" / "candidate_viewpoints.json"
    cand_path.write_text(dumps_json(cands, indent=2), encoding="utf-8")

    # ----- coverage -----
    print("== coverage ==")
    K = pinhole_from_hfov(640, 480, 79.0)
    assert abs(K["fx"] - REF_K_640x480_HFOV79["fx"]) < 1e-6
    cov = coverage_geometry(default, K)

    # ----- habitat -----
    hab = habitat_mapping(default, cands)

    # ----- plots -----
    print("== plots ==")
    figs = []
    f1 = args.out_repo / "figures" / "default_side_view.png"
    plot_side_view(default, [c for c in cands if c.get("ok")], f1)
    figs.append(str(f1.relative_to(VLN_ROOT)))
    f2 = args.out_repo / "figures" / "camera_workspace_3view_collision_free.png"
    plot_workspace_3view(samples, mask_cf, f2, "Collision-free optical centers (1.0×)")
    figs.append(str(f2.relative_to(VLN_ROOT)))
    f2b = args.out_repo / "figures" / "camera_workspace_3view_kinematic.png"
    plot_workspace_3view(samples, mask_all, f2b, "Joint-limit kinematic optical centers (1.0×)")
    figs.append(str(f2b.relative_to(VLN_ROOT)))
    f3 = args.out_repo / "figures" / "height_pitch_joint.png"
    plot_height_pitch(samples, mask_cf, f3)
    figs.append(str(f3.relative_to(VLN_ROOT)))
    f4 = args.out_repo / "figures" / "table_shelf_occlusion.png"
    plot_occlusion(cov, f4)
    figs.append(str(f4.relative_to(VLN_ROOT)))
    f5 = args.out_repo / "figures" / "shelf_los_compare.png"
    plot_shelf_compare(cov, f5)
    figs.append(str(f5.relative_to(VLN_ROOT)))
    # copy figures to shared
    import shutil

    for f in [f1, f2, f2b, f3, f4, f5]:
        shutil.copy2(f, args.out_shared / "figures" / f.name)

    answer_md = build_answer_table(default, layers_cf, cands, policy)

    reproduce = (
        "OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MUJOCO_GL=disabled \\\n"
        "/home/ubuntu/miniconda3/envs/env_isaaclab5/bin/python \\\n"
        "  /home/ubuntu/locomani/VLN_Mobilemanipulator/scripts/measure_fullscale_camera_workspace.py \\\n"
        f"  --n-samples {args.n_samples} --seed {args.seed}"
    )

    payload = {
        "meta": {
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "vln_git": vln_git,
            "loco_git": loco_git,
            "urdf": str(URDF_PATH),
            "mujoco_xml": str(MUJOCO_XML),
            "policy": str(POLICY_PT),
            "policy_sha256": policy_sha,
            "lock_at_start": lock_at_start,
            "base_link_z_world": BASE_LINK_Z_WORLD,
            "wheel_radius_m": WHEEL_RADIUS_M,
            "gripper": GRIPPER_FIXED_NOTE,
            "elapsed_s": time.time() - t0,
        },
        "default_config": asdict(default),
        "default_search": {
            "target_optical_agl": TARGET_OPTICAL_AGL,
            "error_vs_target": err,
            "path_from_stage416": path_from_416,
            "path_from_stage410": path_from_stow,
            "ik_attempts_best": sol.get("best"),
        },
        "named_refs": {
            k: asdict(pose_record(k, q, source="named"))
            for k, q in [
                ("stage410", Q_STAGE410),
                ("stage416", Q_STAGE416),
                ("z000", Q_Z000),
                ("z030", Q_Z030),
                ("look_up", Q_LOOK_UP),
                ("look_down", Q_LOOK_DOWN),
            ]
        },
        "sampling": {
            "n_total": int(len(samples["q"])),
            "n_collision_free": int(mask_cf.sum()),
            "seed": args.seed,
            "kin_agl_min": float(samples["optical_agl"].min()),
            "kin_agl_max": float(samples["optical_agl"].max()),
            "cf_agl_min": float(samples["optical_agl"][mask_cf].min()) if mask_cf.any() else None,
            "cf_agl_max": float(samples["optical_agl"][mask_cf].max()) if mask_cf.any() else None,
            "layers_kinematic": layers_kin,
            "layers_collision_free": layers_cf,
            "boundary_probes": boundary,
            "continuous_probe_ok_frac": continuous_frac,
            "applicability": (
                "Sample extrema are envelopes over individually feasible poses; "
                "a corner combining independent x/y/z/rpy extrema is NOT claimed reachable."
            ),
        },
        "collision": {
            "xml": str(MUJOCO_XML),
            "excludes": probe.excludes,
            "missing_pairs_note": (
                "Fine mesh self-collision of cables/cloth/sensor housings beyond proxy geoms "
                "not modeled; exclude list filters adjacent always-touching pairs."
            ),
            "dist_eps": -1e-4,
        },
        "policy_evidence": policy,
        "coverage": cov,
        "habitat_mapping": hab,
        "candidates": cands,
        "figures": figs,
        "answer_table_md": answer_md,
        "reproduce_cmd": reproduce,
        "scale_cross_check": {
            "habitat_0p7_raise_optical_agl": 0.8811987042427063,
            "source": "/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_habitat_fk_070.json",
            "fullscale_stage410_optical_agl": asdict(pose_record("x", Q_STAGE410, "x"))["optical_agl_m"],
            "note": "0.7× raised ≈ full-scale stage410 height; cross-check only",
        },
    }

    summary_path = args.out_repo / "summary.json"
    # boundary probes can be large — keep in shared
    payload_shared = dict(payload)
    (args.out_shared / "summary_full.json").write_text(
        dumps_json(payload_shared, indent=2), encoding="utf-8"
    )
    # slim repo summary
    slim = dict(payload)
    slim["sampling"] = dict(payload["sampling"])
    slim["sampling"]["boundary_probes"] = f"see {args.out_shared}/summary_full.json"
    slim["sampling"]["layers_kinematic"] = "see data/layers_kinematic.json"
    (args.out_repo / "data" / "layers_kinematic.json").write_text(
        dumps_json(layers_kin, indent=2), encoding="utf-8"
    )
    (args.out_repo / "data" / "layers_collision_free.json").write_text(
        dumps_json(layers_cf, indent=2), encoding="utf-8"
    )
    (args.out_repo / "data" / "default_config.json").write_text(
        dumps_json(
            {
                "default": asdict(default),
                "search": payload["default_search"],
                "named_refs": payload["named_refs"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.out_repo / "data" / "habitat_mapping.json").write_text(
        dumps_json(hab, indent=2), encoding="utf-8"
    )
    (args.out_repo / "data" / "coverage.json").write_text(dumps_json(cov, indent=2), encoding="utf-8")
    (args.out_repo / "data" / "policy_evidence.json").write_text(
        dumps_json(policy, indent=2), encoding="utf-8"
    )
    summary_path.write_text(dumps_json(slim, indent=2), encoding="utf-8")

    write_report(args.out_repo / "REPORT.md", payload)
    (args.out_repo / "README.md").write_text(
        "# fullscale_camera_workspace\n\n"
        "Offline 1.0× RangerBox-CR10 camera workspace for Habitat viewpoint design.\n\n"
        f"See `REPORT.md`. Large samples: `{args.out_shared}/samples/`.\n\n"
        "## Reproduce\n\n```bash\n"
        + reproduce
        + "\n```\n",
        encoding="utf-8",
    )

    print("== done ==")
    print("report", args.out_repo / "REPORT.md")
    print("elapsed", round(time.time() - t0, 1), "s")
    print(answer_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
