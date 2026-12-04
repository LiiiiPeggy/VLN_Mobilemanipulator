# kinematic_collision_v1.2.2 — 轮胎地面误阻塞验证报告

日期：2026-12-05  
分支：`cursor/habitat-rangercr10-scale070`  
范围：**仅**碰撞门控轮胎支撑阈值；未改 ApexNav / Hybrid / PPO / 膨胀 / STOP；**未**重启正式 600。

## 1. 环境确认

| 项 | 状态 |
|---|---|
| 正式 v3 600 | 已停（`FORMAL_V3_STOPPED.txt`，sofa_fill_098） |
| 仿真锁 | 单轮前后均已释放 |
| 容器 | `vln-rangercr10-integrate`（未动他人容器） |
| 代码门控 | 容器 import = `kinematic_collision_v1.2.2`，`SUPPORT_MAX_PENETRATION_M=0.06`，eps=`0.001` |
| PPO ckpt | `LocoManip_Lab/models/ranger_cr10/model_9999.pt` sha256=`94ffb7af2f9d0d88…` |
| 场景 | `bxsVRursffK` / episode_id=`2` |
| Spawn | `spawns_large_adapted/large_chair_001.json`（与历史同） |
| 膨胀 | `obstacles_inflation=0.20`（exploration.log 锁定） |
| Hybrid | `REVERSE_PLANNING_MODE=C` |
| 预算 | 400 / 374 |

冻结：`env_freeze.json`。

## 2. v1.2.2 修改

`adapters/habitat_rangercr10/src/execution_collision.py`

- `EXECUTOR_VERSION = kinematic_collision_v1.2.2`
- `SUPPORT_MAX_PENETRATION_M`: **0.05 → 0.06**
- `SUPPORT_PENETRATION_EPS_M = 1e-3`
- `shallow = dist >= -(0.06 + 0.001)`
- 支撑条件不变：`is_wheel ∧ near_floor ∧ upright ∧ shallow`（`SUPPORT_NORMAL_Y_MIN=0.25`）
- **未**取消 `robot_env` 门控；**未**对非支撑轮胎/底盘/臂放宽

## 3. 离线回归（历史 chair_001 steps.jsonl）

脚本：`scripts/offline_replay_wheel_support_v122.py`  
产物：`offline_replay_report.json`

| 指标 | v1.2.1 | v1.2.2 |
|---|---|---|
| 日志 blocked 步 | 97 | （同日志） |
| 轮胎–地板误标 `robot_env` | 89 | **0（救回 89）** |
| 原 blocked 步将仍拒绝 | 97 | **8**（含 `base_link`） |
| 合成：侧墙/家具/底盘/臂/深穿透 7cm | 拒绝 | 拒绝 |
| 合成：5.003–5.14 cm 支撑 | 拒绝（bug） | 允许 |

对照 ep：`chair_083`（成功）真 `base_link`/臂碰撞在两版均仍拒绝；`chair_009` 真碰撞主体不变。

**离线验收：通过（89/97 可复现）。**

## 4. 在线单轮 `large_chair_001`

批次：`mm_large_chair001_wheel_v122_20261205_013742`  
目录：`…/wheel_v122_chair001/mm1000_…_large_chair_001`  
对比：`online_chair001_compare.json`；Demo：`demos_compare/`

| 指标 | 历史 v1.2.1 | 在线 v1.2.2 |
|---|---|---|
| executor | v1.2.1 | **v1.2.2** |
| n_steps | 103 | 215 |
| sum_moved_m | 0.276 | **4.899** |
| 净 XY | ~0.13 m | **~0.73 m** |
| n_blocked_exec | 97 (94%) | 185 (86%) |
| 轮胎–地板误 `robot_env`（details） | **89** | **0** |
| 轮胎支撑放行（details） | — | 2060 |
| `base_link` robot_env events | 28 | 382（真侧碰，仍拒） |
| 轮胎非 near_floor（楼梯空洞等） | — | 3（仍拒，正确） |
| Hybrid override 步 | 74 | 41 |
| MOVE_BACKWARD | 36 | 7 |
| 终止 | planner_stop | planner_stop（未确认） |

动作：前进/转向/倒车均有成功执行（ok：FWD6 / L8 / R7 / BACK6）；blocked 主因变为 **`base_link`（116 步）与夹爪/臂**，不再是静息轮胎。

## 5. Demo / 地图

- 主视图黑三角等仍为 Habitat 渲染伪影，**不是**碰撞体。
- minimap 黑格 = occ + 0.20 inflation；与本轮轮胎 bug 分离。
- 新旧 `stop_compose` 已保存于 `demos_compare/`。

## 6. 验收结论

| 条件 | 结果 |
|---|---|
| v1.2.2 在线生效 | 是 |
| 正常轮胎地面支撑不再误拒 | 是（误标 89→0） |
| 历史 89/97 离线+在线证据 | 是 |
| `base_link` 侧碰仍拒绝 | 是 |
| 轮胎侧面/非地板仍拒绝 | 是（3 次） |
| 臂/夹爪门控仍有效 | 是 |
| 恢复可观位移 | 是（0.28→4.90 m） |
| 未改无关导航模块 / 未启 600 | 是 |

**剩余大量 blocked**：主体是真 `base_link`/夹爪环境接触与局部困住，**不是**轮胎 5cm 阈值问题；**禁止**再扩大 0.06。属后续导航/脱困任务。

**可否进入下一阶段导航修复：可以**（碰撞安全边界未破坏；本轮轮胎 bug 已闭环）。正式 600 **仍不要**自动重启。
