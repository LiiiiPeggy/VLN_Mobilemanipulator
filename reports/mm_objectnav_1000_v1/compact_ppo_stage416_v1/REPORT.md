# Compact PPO Stage4.16（model_18000）导航构型切换

日期：2026-12-08  
分支：`cursor/habitat-rangercr10-scale070`  
主变量：PPO 权重 + 配套 primitive / 相机外伸；导航/碰撞/成功标准保持不变。

## 结论（先看）

- 正式配置已切到 **Stage4.16 `model_18000.pt`** + **`z_hold=0.30`** primitive（非 Stage4.10d raise z040）。
- 相对 `model_9999` raise z040：水平 TCP 外伸约 **−18%**（MuJoCo `tcp_xy` 0.92→0.75 m；0.7× 前向约 0.64→0.52 m），相机高度（MuJoCo AGL）基本持平 ~1.18 m。
- 三案例（相对 hybrid `model9999` v1e）：
  - **夹爪/相机真实碰撞显著下降**（fill_086 gripper 112→7；chair_009 gripper 79→1）。
  - **chair_083 MM 成功保留**（z000 曾因相机过低丢 SEARCH，z030 恢复）。
  - **blocked 比例未整体下降**：碰撞主体从 gripper/camera 转到 **base_link**；窄廊通行仍受底盘包络限制。
- **不**启动正式 600 / 小物体 400。

## 配置差异（旧 → 新）

| 项 | model_9999（旧正式） | model_18000 stage416（本轮） |
|---|---|---|
| Checkpoint | `LocoManip_Lab/.../model_9999.pt` SHA `94ffb7af…7ce5` | `.../stage416/model_18000.pt` SHA `58d468a9…3cdc` |
| Actor | MLP 117→512→256→128→8 | **同构** 117D/8D，无 obs norm |
| Action scale | 0.25 | 0.25 |
| Control | teleop EE pose + chassis vx/wz | 同；home 用 **stage416** 默认关节 |
| 导航抬臂 | raise **z040**（Stage4.10d home） | **z_hold=0.30**（非 z040；z000 相机过低已否决） |
| LOOK/底盘 primitive | `ppo_*_bundle_model9999` | `ppo_*_bundle_stage416_m18000_z030` |
| `CAMERA_FORWARD_OFFSET_M` | 0.65 | **0.52** |
| `HYBRID_TIP_EXTRA_M` | （旧 tip 逻辑） | **0.07** |
| Hybrid / 膨胀 / MM | C / 0.20+soft0.30 / mm_v1 | **不变** |

接口核对证据：LocoManip `stage416` README/manifest + 本仓 `constants.py`（`PPO_HOME_PROFILE=stage416`）+ raise JSON `num_obs=117`/`num_actions=8`/`action_scale=0.25`。

## 导航构型 FK（MuJoCo base 系）

| 指标 | 旧 9999+z040 | 新 416 z000 | **新 416 z030（正式）** |
|---|---:|---:|---:|
| TCP_xy (m) | 0.920 | 0.765 | **0.752** |
| TCP_x @0.7 (m) | 0.641 | 0.526 | **0.517** |
| TCP_AGL MuJoCo (m) | 1.187 | 0.858 | **1.184** |
| Hab 相机高度近似@0.7 (m) | ~0.83 | ~0.60 | **~0.83** |
| 整机水平包络 tip_r (m) | 0.714 | 0.605 | **0.596** |
| 原地转向扫掠直径 (m) | 1.428 | 1.211 | **1.193** |

`geometry_compare.json` 含关节角、authored default、envelope。

**raise z040：** 不再使用。stage416 默认 hold 已更紧凑；纯 z000 使 Hab 相机过低（~0.65 m）导致 chair_083 无 SEARCH。选用 **适度 Z+0.30**，高度回到可用区间且保持紧凑水平外伸。

## Primitive 实测（z030 bundle）

| 动作 | 路径/转角 | stop |
|---|---|---|
| MOVE_FORWARD | 0.271 m | path_target（目标 0.25） |
| MOVE_BACKWARD | 0.264 m | path_target |
| TURN_LEFT | +0.602 rad | yaw_target（目标 ±π/6） |
| TURN_RIGHT | −0.601 rad | yaw_target |
| LOOK_LEVEL | tcp_agl 1.184，tcp_x 0.739 | — |
| LOOK_UP / DOWN | agl 1.190 / 1.214 | — |
| raise z030 | 90 policy steps，base drift &lt;1 mm | — |

产物目录（D 盘，旧 bundle 保留可回退）：

- `/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/ppo_raise_stage416_m18000_z030.json`
- `.../ppo_look_bundle_stage416_m18000_z030/`
- `.../ppo_chassis_bundle_stage416_m18000_z030/`
- z000 对照：`..._m18000/` 与 `..._z000.json` 保留

## 三案例回归

Batch：`mm_compact_ppo416_z030_20261208_012036`  
对照：hybrid `mm_hybrid_block_om_v1e_20261207_233007`（model9999）与 stage416 z000 `mm_compact_ppo416_v1_20261208_003606`。

| 案例 | 版本 | path_m | blocked% | gripper | camera | base_link | min_d | MM-SR | 耗时 s |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| fill_086 | hybrid9999 | 4.18 | 67.8 | 112 | 33 | 10 | 2.58 | F | 376 |
| fill_086 | z000 | 3.86 | 69.9 | 9 | 3 | 89 | 0.72 | F | 674 |
| fill_086 | **z030** | 4.38 | **87.8** | **7** | **6** | **351** | **0.93** | F | 1361 |
| chair_083 | hybrid9999 | 3.55 | 62.9 | 0 | 0 | 56 | 0.87 | **T** | 270 |
| chair_083 | z000 | 6.57 | 85.9 | 1 | 0 | 221 | 0.66 | F (obs) | 813 |
| chair_083 | **z030** | 11.28 | **62.1** | 9 | 7 | 144 | 0.89 | **T** | 611 |
| chair_009 | hybrid9999 | 5.49 | 74.4 | 79 | 9 | 83 | 1.56 | F | 502 |
| chair_009 | z000 | 6.89 | 66.0 | 65 | 26 | 107 | 1.59 | F | 581 |
| chair_009 | **z030** | 4.29 | **48.8** | **1** | **2** | **60** | 1.74 | F | 331 |

解读：

1. **本体外伸碰撞**：gripper/camera 命中大幅减少 → 紧凑构型有效。
2. **通行 blocked**：fill_086 因步数拉满 + base_link 贴障，blocked% 升；chair_009 blocked% 降但 min_d 仍 &gt;1 m，未达 STOP。
3. **检测能力**：z030 恢复 chair_083 成功；z000 的 observed_but_no_stop 说明过低相机损害 SEARCH。
4. **耗时**：chair_009 更快；fill_086 因 400 步耗尽更慢。

完整表：`case_compare.json`。

## Demo / 截图

- 构型对比帧：`demo/nav_pose_hybrid_model9999_frame0.png`、`demo/nav_pose_stage416_z030_frame0.png`
- chair_009 2fps：`demo/chair_009_z030_demo_2fps.mp4`

## Git / 模型 / 报告

| 项 | 值 |
|---|---|
| Git SHA | `2206cc6673047874fa8e447bf116f77bb4683bd8` |
| 本报告 | `reports/mm_objectnav_1000_v1/compact_ppo_stage416_v1/` |
| 模型 SHA-256 | `58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc` |
| 正式 env | `adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env` |
| 运行根 | `/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/compact_ppo_stage416_v1/` |

## 未做

- 正式 600 / 小物体 400
- 新增 NBV / 全身规划 / 脱困逻辑
- 修改碰撞阈值或 mm_v1 成功标准
