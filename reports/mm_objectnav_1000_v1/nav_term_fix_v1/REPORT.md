# nav_term_fix_v1 — ApexNav 剩余导航/终止问题诊断与工程收敛

日期：2026-12-08  
分支：`cursor/habitat-rangercr10-scale070`  
Git：`ffa7afa`  
PPO：`stage416/model_18000.pt`（sha256 `58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc`）  
正式配置：`run_mm_formal_defaults.env`（z030、cam_off=0.52、inf020_soft030、Hybrid C、mm_v1）

证据根：

- 诊断输入：`reports/mm_objectnav_1000_v1/exec_efficiency_v1/smoke12_summary.json`
- 本轮产物：`reports/mm_objectnav_1000_v1/nav_term_fix_v1/`
- 在线回归 run：`.../exec_efficiency_v1/mm1000_nav_term_fix_{bed_007,chair_083}_*`

---

## 1. 两个零步 target_not_found 的真实原因

| Episode | 场景 | 类别 | 真实终止 | 误标 fail_bucket |
|---|---|---|---|---|
| `large_sofa_009` | p53SfW6mjZe | sofa | `invalid_initial_penetration` | `target_not_found` |
| `large_plant_013` | q5QZSEeHe5g | plant | `invalid_initial_penetration` | `target_not_found` |

**不是**任务清单缺类、语义 ID 映射错误、楼层筛选或在线感知失败。

根因链：

1. Spawn JSON 仍钉 `raise_json=ppo_raise_stage410d_z040`，并声称 `initial_penetration=false`。
2. 正式运行使用 `PPO_RAISE_JSON=ppo_raise_stage416_m18000_z030.json`。
3. 同 pose + stage416 臂形后 `report_initial_penetration` 阻塞：
   - sofa_009：`base_link`+`box_link`，min_dist≈−3.5 cm
   - plant_013：多 link（臂/相机/底盘），min_dist≈−16.4 cm
4. `evaluate_episode_mm` 对零步穿透仍给 `mm_success=False / reason=no_confirmed_stop`，ingest 再映射成 `target_not_found`。

**修复**：

- `mm_evaluator`：`invalid_initial_penetration` → `mm_success=None`，`reason=illegal_spawn_penetration`
- `ingest_episode_run` / `fail_bucket_mm`：`illegal_spawn_penetration`（不再记 target_not_found）
- `large600` 清单标记两 ep `validation_status=illegal_spawn_stage416_penetration`
- 轻量元数据审计：`large600_metadata_audit.json`（600 唯一 ID、六类×100、场景/spawn 文件齐全；raise 钉仍为 stage410d 元数据，**不**批量作废）
- 初始化复验：`init_verify_stage416.json`（sofa/plant 穿透；bed_005 对照 ok）

正式 600 启动前需对非法 spawn **替换或跳过**（本轮未批量重生成起点）。

---

## 2. 五个 unconfirmed_planner_stop 的实际终止原因

均来自 C++ `FINAL_RESULT` → FSM `FINISH` → Habitat `STOP`，**未经** ObjectMap 2-of-3 确认。

| Episode | 步数 | 日志根因 | 分类 |
|---|---:|---|---|
| `large_bed_007` | 52 | `Stucking action count=25` → STUCKING；SEARCH 中 LEFT/RIGHT 振荡；dist_to_next≈0.97 m | **工程 Bug**：成功转向被算 stuck |
| `large_plant_015` | 66 | STUCKING（Explore Closest，next_pos 不变计数） | 卡住后原生终止（含阻塞） |
| `large_toilet_011` | 200 | STUCKING；blocked 81.5%；Hybrid `all_actions_blocked_at_start` 为主 | 底盘不可动 + 冻结后原生继续失败 |
| `large_tv_monitor_005` | 183 | STUCKING；`Failed to find object path` / SEARCH_EXTREME | 目标路径失败后卡住终止 |
| `large_chair_013` | 133 | `No passable frontier` → `NO_FRONTIER` → FINISH（`enable_no_frontier_look=false`） | **原生 ApexNav** NO_PASSABLE |

**已修复（bed_007 类）**：`exploration_fsm.cpp` 全局 `stucking_action_count` 改为动作感知（与 soft_reach 一致）：

- `MOVE_FORWARD`：仅 XY stuck
- `TURN_L/R`：仅 yaw stuck（成功 ±30° 不计）
- LOOK：不计

NearObjectStuck 阈值：`soft_reach*2.5`（1.125 m），覆盖 cam_off=0.52 的 stand-off≈1.02 m。

**回归**：`bed_007` 复测 → **无** `Stuck for too long` / `FINISH`，跑满 **400** 步 → `step_budget_exhausted`（path≈6.7 m）。  
说明提前 planner_stop 已消除；本 ep 仍未观测/确认目标（感知/探索局限，非再叠补丁范围）。

---

## 3. 底盘尺寸 / 规划足迹 / 通行宽度

| 量 | 1.0× | 0.7×（正式） |
|---|---:|---:|
| 底盘 L×W | 1.302×0.869 m | **0.911×0.609 m** |
| 外接圆半径 | 0.783 m | **0.548 m** |
| 直道最小廊宽（宽+0.10） | — | **≈0.71 m** |
| 原地转向直径（2R+0.10） | — | **≈1.20 m** |

- Hybrid / OnlineOccMap：`footprint_at_scale(robot_scale)` + tip + sweep（保留）
- ApexNav 硬膨胀 **0.20 m**（lock），软代价 R=0.30 / w=2.0 — 与上轮结论一致，**无**发现膨胀双重叠加
- 剩余 blocked 以 `base_link` 为主（构型收益后夹爪/相机已降）→ **平台几何可达性**，不放宽碰撞阈值

chair_009 类窄廊：GT `dtg_min`（相机→VIEW_POINTS 3D）可到 ≈1.56–1.74 m，但在线 confirm `median_depth` 常停在 ≈2.95 m — 见第 8 节口径。

---

## 4. Hybrid 冻结是否形成死锁？

**结论：部分确认风险，已做有界缓解；不是唯一早停原因。**

机制：`hybrid_dead_until_move` 在倒车预算耗尽且空搜后冻结（保留，防空搜风暴）。

smoke12 证据：

- 多 ep `expansions≈1` 且 reason=`all_actions_blocked_at_start`（起步邻接全被足迹/扫掠/failed-motion 拒绝，**不是**搜索“秒成功”）
- toilet_011 / sofa_017：大量空搜 + 高 blocked → 位姿难进展 → 冻结难解除 → stucking 累加

**修复**：冻结期间若 **目标 XY / 局部地图计数 / arm_q** 发生实质变化，允许最多 **3** 次重新评估；纯 stamp 变化不解锁；位姿进展仍清零计数。

---

## 5. Hybrid expansions≈1 的原因

`hybrid_astar_ppo` 在起点扩展一次后，所有候选动作因 footprint/sweep/banned 失败 → `reason=all_actions_blocked_at_start`，`expansions=1`。  
与扫掠耗时无关（planning_time_s 仍 ≈1–2 ms）。

---

## 6. 两个 observed_but_no_stop

| Episode | 现象 | 归类 |
|---|---|---|
| `large_chair_005` | ObjectMap `reliable=True` 98 步；confirm 主因 **`distance_above_threshold`**（median_depth 最小仍 >1.7 m）；最终 STUCKING planner_stop；stop 帧 GT 亦 distance 不合格，但中途曾有 GT 有效观测 | **接近失败**（底盘 blocked）+ 距离门；非确认窗口工程错误 |
| `large_tv_monitor_004` | GT `observation_success=True`；在线几乎全程 `reliable=False`；偶有 depth≤1 但 `objectmap_not_reliable`；夹爪/相机碰撞极多；预算耗尽 | **感知/ObjectMap 未形成可靠目标**（模型能力）+ 外伸碰撞 |

未改检测阈值、未取消 2-of-3 / TTL / reliable 三态。

---

## 7. 单步耗时主要在哪

smoke12 `sec_per_step` 中位约 **1.1–1.5 s**（tv_005≈2.8 s）。Hybrid 规划非瓶颈。

主要墙钟构成（既有日志 + 结构推断，本轮未开大规模 profiler）：

1. YOLO / DINO / SAM / BLIP 感知服务（步级）
2. RGB-D 渲染 + ROS 观测发布 / 地图更新
3. PPO primitive 执行 + Habitat 碰撞门控
4. 动作握手等待

未降感知频率、未减碰撞检查。感知去重属后续可选（无本轮硬证据的重复推理未强行删）。

---

## 8. min_d 口径统一

| 字段 | 含义 | chair_009 例 |
|---|---|---|
| `pred_surface_dist_min_m` / confirm `median_depth` | 在线预测表面距离 | hybrid 报告 **≈2.95 m** |
| `dtg_min` / `distance_to_goal_eval_only` | GT 相机→VIEW_POINTS **3D** | ingest / case_compare **≈1.56 m** |
| chassis VIEW_POINTS horizontal | 底盘水平距 | hybrid summary ≈1.84 m |
| blocked% | blocked 动作 / 步数 | ≠ link 命中次数（一步可多 link） |

跨版本比较必须分字段；禁止再用含糊 `min_d`。

---

## 9. 删除/收敛的冗余

- 修正重复/错误的 fail 归类（穿透≠未找到目标）
- 冻结重评复用既有 state，未加 Recovery Manager / 第二套 FSM
- 未恢复空搜数百次 / opposite_turn 风暴
- 新增轻量 `audit_large600_metadata.py`（元数据 only）

---

## 10. 最小回归结果

| 测试 | 结果 |
|---|---|
| sofa_009 / plant_013 初始化 | 仍穿透；fail_bucket→`illegal_spawn_penetration`；清单已标非法 |
| bed_005 初始化对照 | ok |
| bed_007 在线 | **不再 STUCKING FINISH**；400 步 budget_exhausted |
| chair_083 在线 | 本轮 **未** MM 成功（400 步、blocked 高）；无 STUCKING FINISH。正向 STOP **非本轮稳定复现**（记风险） |
| 单元：illegal spawn eval | 通过 |
| 单元：hybrid freeze re-eval | 通过 |

未重跑完整 smoke12；未启动正式 600 / 小物体 400。

---

## 11. 分类总表

### 已确认并修复的工程 Bug

1. 零步穿透误标 `target_not_found`
2. 成功转向计入 `stucking_action_count` → 过早 STUCKING FINISH
3. NearObjectStuck 阈值相对 cam_off=0.52 偏紧（一并放宽至 1.125 m）
4. Hybrid 冻结在环境/目标实质变化后永不重评（有界 3 次）

### 尚未确认 / 风险

- chair_083 正向 STOP 不稳定
- 动作感知 stuck 后更多 ep 会吃满 400 步转向（早停↓，预算耗尽↑）
- 全量 600 spawn 仍为 stage410d 钉；仅 2 个已证实非法，其余需抽样/替换策略

### ApexNav 原生局限

- `NO_FRONTIER` → FINISH（nf_look=false）
- 检测/ObjectMap 漏检或不可靠（tv_004）
- SEARCH 转圈找不到可确认目标（bed_007 复测）

### 平台可达性限制

- 0.7× 底盘包络 vs 窄廊；base_link 碰撞为主
- Hybrid 起点全动作不可行（expansions=1）
- 非法 spawn（stage416 臂形下穿透）

---

## 配置锁定（本轮未改）

硬膨胀 0.20 / 软 0.30×2.0 / kinematic_collision_v1.2.2 / 轮胎 0.25+0.06 / 预算 400 / ObjectMap+2-of-3 / mm_v1 / 观测 ≤1.0 m & ≥0.1%。
