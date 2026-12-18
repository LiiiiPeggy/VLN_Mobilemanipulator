# Full-scale camera workspace & Habitat viewpoint mapping

日期：2026-12-17（离线测量；保护 VLFM `native_large600_20261216_201150`）

用于论文 **§3.2 / §4.1** 仿真视点设计：1.0× RangerBox-CR10 + AG95 + 腕部 D455，底盘固定时相机能到哪里、朝哪看、能覆盖多大范围。

## 版本与资产

| 项 | 值 |
|---|---|
| VLN 仓 | `e07220f44e957a99357d23fea2f411b867875193`（`develop`） |
| LocoManip_Lab | `e21e1c755d5bb5270270062c4ca9a0740491882f`（`rangercr10-teleop`） |
| URDF | `LocoManip_Lab/.../ranger_cr10_converted.urdf`（D455 顶装 AG95） |
| MuJoCo | `mujoco/robots/ranger_cr10/ranger_cr10_simple_v2.xml` |
| 运动学 | `scripts/ranger_cr10/teleop_kinematics.py` |
| 策略权重 | `models/ranger_cr10/stage416/model_18000.pt` sha256=`58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc` |
| 夹爪 | AG95 固定在 home/keyframe 手指角（本轮不驱动抓取） |
| 比例 | **1.0×**；轮地接触面 = 世界 z=0；`base_link.z = 0.4071 m` |

交叉检查（旧缩尺，非本轮新测）：0.7× Habitat raise 光心≈0.881 m（`ppo_raise_habitat_fk_070.json`）≈ 本轮 1.0× stage410 光心 0.880 m。

## 保护 / 算力

- 未获取/释放仿真锁；启动时锁主：`owner=vlfm_native`。
- 独立进程、CPU、`MUJOCO_GL=disabled`、`OMP/MKL/OPENBLAS_NUM_THREADS=2`；未改容器/评测配置；未开 Habitat 导航/训练。

## 坐标系与外参

| 坐标系 | 定义 |
|---|---|
| ground | 轮地接触，z=0 |
| base_link | 离地 0.4071 m；X 前、Y 左、Z 上 |
| 臂座 | `cr10_mount_joint` xyz=`0.2462 0 0.1` |
| TCP | Link6 + `[0, 3e-5, 0.14389]` |
| D455 安装 | `d455_joint` xyz=`0 0.10 0.14` rpy=`0.7854 -1.5708 -2.3562`（顶装） |
| 光学系 | URDF `d455_color_optical_frame`（OpenCV：+X 右 +Y 下 +Z 前） |

**光心 AGL = optical_z_base + 0.4071。禁止把 teleop `ee_offset_pos.z` 或固定 TCP–相机标称差当成相机高度。**  
本默认构型实测：TCP AGL≈0.780 m，光心 AGL≈0.880 m（差≈0.100 m）。

## 默认观测构型（对齐 ApexNav 0.88 m 水平前视）

多初值光学 IK 搜索目标：光心 AGL=0.88 m、光轴水平向前、横滚≈0。

| 量 | 值 |
|---|---|
| 名称 | `default_0p88_level` |
| 来源 | 多初值光学 IK（解落在 stage410 `ARM_DEFAULT` 邻域） |
| q (rad) | `[0.2360, 0.0864, -2.3978, -0.8306, -1.3350, 0.0]` |
| 光心 base XYZ | `[0.896, -0.159, 0.473]` m |
| 光心 AGL | **0.8800 m** |
| TCP AGL | 0.7800 m |
| pitch / yaw / roll | −0.023° / +0.011° / +0.005° |
| 关节最小余量 | 0.462 rad |
| 相对 Habitat 初始 | 实体固有前偏 ≈0.90 m、侧偏 ≈−0.16 m；**Habitat 初始仍放 agent 中心上方 0.88 m，不把该偏置重复加到初始视点** |

从 stage416 收拢/抬升姿态可光学局部行走到达（见 `summary.json` → `default_search`）。XY 与 Habitat agent 中心不必重合。

## 可达范围（三层分开）

采样：30750（均匀关节 + 局部加密），限位见 `teleop_kinematics.LIMITS`。包络为**逐样本可行集合**，禁止把各维独立极值拼成虚假视点。

### A. 关节限位运动学可达

- 光心 AGL 原始采样约 −0.17 … 2.16 m（含穿地姿态）。
- **适用**：仅关节限位；不含碰撞/连续/策略。

### B. 碰撞 + 连续可达

- 网格无碰：19028 / 30750（`ranger_cr10_simple_v2` + 30 组 `<exclude>`）。
- **碰撞模型缺失**：XML **无手臂–地面平面接触**；穿地样本需解析过滤 `optical_agl≥0.05` 且 `tcp_agl≥0.05` → 剩余见 `data/layers_collision_free_floor_filtered.json`。
- 已过滤相邻常接触对（轮–舵、Link_i–Link_{i+1}、夹爪内部、D455–gripper 等）；线缆/外壳细碰 **未建模**。
- 连续：默认构型出发，关节线性插值失败时改光学局部行走重试；边界探针连续成功率 ≈ **93.9%**。单次插值失败 ≠ 无解。

地面过滤后，水平前视（|pitch|,|roll|≤10° 且 |yaw|≤15°）：

- 高度约 **0.32 … 2.02 m**
- ≈0.88 m 层：X∈[0.35, 1.07] m，Y∈[−1.10, 0.05] m（n=52）

### C. 策略稳定跟踪（Stage 4.16）

复用已有轨迹（**未新开 GPU PPO**）：

| 轨迹 | 光心 AGL@1× | pitch | ee_pos_err | base_drift |
|---|---:|---:|---:|---:|
| raise / look_level z030 | ≈1.278 m | ≈−0.2° | ≈85 mm | ≈1 mm |
| look_up | ≈1.270 m | ≈+30.3° | ≈93 mm | ≈1 mm |
| look_down | ≈1.296 m | ≈−27.9° | ≈69 mm | ≈1 mm |
| raise z000 | ≈0.953 m | ≈−0.2° | ≈97 mm | ≈0.5 mm |

- 指令箱 `FULL_BOUNDS`：相对 stage416 TCP 默认，pos Z∈[−0.40,+0.60] m，rpy 约 ±30°（详见 `workspace_limits.py`）——**指令上限 ≠ 稳定跟踪**。
- 稳态 special `high_60_pitch30`：50 mm / 5° 成功率约 93%（`eval_steady_special_416_18000.csv`）。
- **1× 下对 0.88 m 默认构型的 PPO 闭环跟踪：本轮未验证**（历史正式面用 0.7×+z030 把 Hab 光心压到 ≈0.88 m）。

## 视场与覆盖

| 项 | 值 |
|---|---|
| 分辨率 | 640×480 |
| HFOV | 79° |
| VFOV（方像素） | **63.453°** |
| fx=fy | 388.191；cx=320；cy=240 |
| 实机标定 | **未验证**（仓内无可用标定） |

区分：单帧 H/VFOV；光轴可调角（臂）；多视点联合（默认+俯仰±30° 等同位置并集，见 `data/coverage.json`）。

比较模式：默认水平 / 仅俯仰±30° / 允许平移+转动（候选视点）。  
假设家具尺寸（图中已标 ASSUMED）：桌高 0.75 m、搁架 0.4/0.8/1.2/1.6 m；目标立方 0.08 m。  
几何可见 ≠ 投影够大 ≠ 检测成功；检测本轮不做。

桌沿遮挡示例：`figures/table_shelf_occlusion.png`（视线、光心、桌沿、目标）。

## Habitat 映射

- 初始：agent `(0, 0.88, 0)` 水平前视；**不要**把实体前偏再叠到初始视点。
- 动态：在初始上叠加**已验证相对增量**（底盘轴：前/左/上 + R=Rz·Ry·Rx，角度单位见 JSON）。
- 光学→Habitat render：`T_render = T_optical @ Rx(π)`（与 `camera_model.py` 一致）。
- 转换测试清单：零增量 / 抬高 +0.10 / 侧移 +0.10 / 俯视 −30° → `data/habitat_mapping.json`。
- 参考构型高度偏差：实体默认光心相对 agent 中心有 XY 偏置；高度残差对本默认构型 ≈0。

## 候选视点

见 `data/candidate_viewpoints.json`。仅列出实际求解/轨迹：

| 名称 | 光心 AGL | 姿态 | 连续往返 | 策略证据 |
|---|---:|---|---|---|
| horizontal_forward_0p88 | 0.880 | 水平 | 是 | 运动学 only |
| forward_reach_level | 0.880 | 水平前伸 | 是 | 运动学 only |
| left_side_view | 0.880 | yaw+35° | 是 | 运动学 only |
| right_side_view | ≈0.91 | yaw≈−35° | 近似样本 | 精确 IK 失败 |
| low_observe | 0.550 | pitch+10° | 是 | 运动学 only |
| high_look_down | 1.350 | pitch−30° | 是 | 运动学 only |
| policy_z000 / z030 / look_* | 0.95–1.30 | 见上 | 是 | Stage4.16 轨迹 |

未验证的视点间直达 **不标可用**。固定库 vs 在线生成：仍待定。

## 总表（直接回答）

| 问题 | 结论 | 证据层级 |
|---|---|---|
| 0.88 m 默认水平构型能否实现 | **是**（optical AGL=0.880 m，pitch/yaw/roll≈0°；q≈stage410 `ARM_DEFAULT`） | 运动学 + 当前碰撞模型无碰 |
| 水平前视最高 / 最低高度 | **2.02 / 0.32 m**（\|pitch\|,|roll|≤10° 且 \|yaw|≤15°；地面过滤后） | 运动学 + 网格碰撞 + 解析地面过滤 |
| ≈0.88 m 层前伸 / 侧移 | X∈[0.35,1.07]，Y∈[−1.10,0.05] m（n=52） | 采样包络（非联合角点） |
| 俯仰 / 偏航可用包络 | 近前视(\|yaw|≤30°) pitch 采样可达约 ±85°+；yaw 可扫广角但**不可与任意位置拼凑** | 采样包络 |
| 已有连续运动 + 控制跟踪证据 | `raise_z030` / `look_level/up/down` / `z000`（1× 光心≈0.95–1.30 m）；`high_60_pitch30` 稳态较好 | Stage4.16 轨迹与评测 CSV |
| 0.88 m 默认构型的策略跟踪 | **本轮未直接重跑 PPO**；仅有运动学/连续可达。历史正式导航用 0.7×+z030 ≈0.88 m | 未验证（1× 直接跟踪） |
| 推荐给 Habitat 的视点范围 | 初始固定 **0.88 m 水平、agent 中心 XY=0**；动态优先：前伸、LOOK±30°、抬高至≈1.28 m（z030）；右侧视精确解本轮不足 | 混合 |
| 仍未验证 | 实机 D455 内参；1×@0.88 m 策略闭环；视点间任意直达；**地面平面碰撞**（模型缺失）；线缆/外壳细碰；检测成功 | — |

## 交付路径

| 路径 | 内容 |
|---|---|
| `reports/fullscale_camera_workspace/REPORT.md` | 本报告 |
| `reports/fullscale_camera_workspace/data/` | 默认构型、分层、候选、覆盖、映射、策略证据、答案表 |
| `reports/fullscale_camera_workspace/figures/` | 侧视 / 三视 / 高度–俯仰 / 桌架遮挡 |
| `/media/ubuntu/D/VLN_shared/reports/fullscale_camera_workspace/` | 全量 `joint_workspace_samples.npz`、`summary_full.json` |

## 复现

```bash
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MUJOCO_GL=disabled \
/home/ubuntu/miniconda3/envs/env_isaaclab5/bin/python \
  /home/ubuntu/locomani/VLN_Mobilemanipulator/scripts/measure_fullscale_camera_workspace.py \
  --n-samples 25000 --seed 0
```

本轮**不提交、不推送**。
