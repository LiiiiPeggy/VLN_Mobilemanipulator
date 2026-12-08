# formal_freeze_v1 — 600 spawn 合法性 + 导航回归收敛 + 正式配置冻结

日期：2026-12-08  
分支：`cursor/habitat-rangercr10-scale070`  
基线参考：`ffa7afa`（nav_term_fix）→ 本轮交付 **`cd77c8e`**  
PPO：`stage416/model_18000.pt`（sha256 `58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc`）  
Raise：`ppo_raise_stage416_m18000_z030.json`（sha256 `137f99536677575d2b86a25adf776d39d83393ff7c9f0a1de490f4a10be5310d`）  
碰撞门控：kinematic_collision_v1.2.2；构型 z030；0.7×；cam_off=0.52；Hybrid C；mm_v1

产物根：`reports/mm_objectnav_1000_v1/formal_freeze_v1/`  
Spawn：`reports/mm_objectnav_1000_v1/spawns_large_stage416/`  
正式清单：`adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_stage416_final.json`  
正式配置：`adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env`（`EPISODE_LIST` 仅指向上述清单）

---

## 1–4. 600 spawn 合法性（stage416 z030）

检查方式：`verify_repair_large600_stage416.py`（按场景复用 Habitat；无 Yolo/DINO/SAM/BLIP/LLM/ApexNav；正式 raise + v1.2.2）。方案 A：先 yaw，再 XY≤2 m。

| 项目 | 数量 |
|---|---:|
| 总任务数 | 600 |
| 原始起点直接合法 | **398**（345 本轮 + 53 resume） |
| 仅调整 yaw 后合法 | **30** |
| 调整位置（±yaw）后合法 | **145** |
| 仍无法修复（≤2 m） | **27** |
| 最终合法任务数 | **573** |

- 已知非法 `large_sofa_009` → **yaw_only** 合法；`large_plant_013` → **xy_yaw**（offset≈2.0 m）合法。
- 修复偏移：repaired 均值 offset≈1.02 m，|yaw| 均值≈16°；未扩大搜索、未换场景/类别、未放宽碰撞。
- 目标距离：清单无 GT 目标中心字段；以位置偏移作为难度变化代理（≤2 m）。**未**用在线 GT 优化起点。
- 六类仍各 100；`validation_status`：`ok_stage416_z030`×573 / `illegal_unrepaired_stage416`×27。
- 未修复明细：`unrepaired_27.csv`（含 link / min_d）。**按约束不擅自扩大搜索；待用户决定**（扩大半径 / 替换 / 跳过并改分母披露）。

**结论**：未达到「全部 600 初始化合法」。正式全量 600 **尚不具备**无保留启动条件。

---

## 5. chair_083 失败原因（日志对照，非随机归因）

| 版本 | MM-SR | 终止 |
|---|---|---|
| exec_efficiency 3epe | true | target_confirmed_stop @240 |
| nav_term_fix / formal_freeze 本轮 | false | step_budget_exhausted @400 |

同 spawn。首次有意义分叉 ≈step 53：

- **3epe**：Hybrid `partial_path`（倒车脱困）→ 后续接近并确认。
- **失败轮**：同一步 Hybrid `no_path`（nav_goal 不同）→ 稍后大量 `already_at_goal_pose`（253）与 soft_reach@dist_to_next≈0.25 m（150 次）↔ SEARCH/REACH 振荡；相机评测距离停在 ≈0.90 m；`pred` 主因 `distance_above_threshold`；**无** `online_target_confirmed`。

与三变量关系：

1. **动作感知 stuck（ffa7afa RESET）**：失败轮曾出现成功转向清零计数、无法进入 STUCKING/REACH；本轮已局部回退（见 §6）。
2. **NearObjectStuck 1.125 m**：非本例主因（软 REACH 已在 0.25 m 触发；确认仍失败）。
3. **Hybrid 冻结重评**：本轮失败 run `defer_apexnav_after_hybrid_exhausted=0`；主噪声是 `already_at_goal_pose` + 接近几何，**不是**地图计数风暴。已去掉「仅 map cell 变化解锁」。

**不宣称已恢复 chair_083。** 归类：接近/Hybrid 路径与确认距离门失败（平台+规划非确定性），非再叠脱困补丁范围。

本轮复测：`…/formal_freeze_v1/mm1000_formal_freeze_chair_083_20261208_211207`（MM false）。

---

## 6–7. stuck：正常转向 vs 无效循环；局部回退

| 版本 | stuck 计数 | 近物 |
|---|---|---|
| `2d1afd2` | 原生 XY | NearObjectStuck soft×2.0 |
| `ffa7afa` | 全局动作感知；成功 TURN **复位** | soft×2.5 |
| 中间 HOLD | 近 SEARCH 成功 TURN 不增不减 | soft×2.5 |
| **本轮** | **恢复原生 XY 进展**（局部回退 ffa7afa 计数） | **保留 soft×2.5**；soft_reach 仍动作感知 |

意图：成功 L/R 不再永久清零；原地无平移累加 → 近物 STUCKING→REACH；远离目标仍可 FINISH。

**bed_007 复测**：`Stucking action count=25` → **`[NearObjectStuck] … dist=0.97m thr=1.12m`** → REACH；**无** `Stuck for too long` 早停。终止 `target_confirmed_stop` @89，但 `mm_success=False`（`wrong_or_invalid_observation_at_stop`）— 感知/确认口径问题，非 stuck 早停回归。

---

## 8. Hybrid 冻结重评

解锁条件改为 **仅 goal XY / arm_q**（去掉 local map cell 计数）。单元断言：仅 map 变化不解锁。chair_083 失败不归因于该机制；**不再改 Hybrid A\***。

---

## 9. 最小回归

| 案例 | 结果 | 说明 |
|---|---|---|
| chair_083 | MM false @400 | 见 §5；未为凑成功调参 |
| bed_007 | NearObjectStuck→REACH；STOP 但 MM false @89 | stuck 早停已消除 |
| chair_009 | **复用** exec_efficiency 3epe（本轮未改底盘恢复核心） | planner_stop @123；blocked 主导，平台窄廊 |

未重跑 smoke12；未做三因子消融。

---

## 10. 删除 / 收敛的冗余

- 删除临时清单：`evaluation/lists/_tmp_large12_adapted*.json`
- 正式入口唯一：`run_mm_formal_defaults.env` + `run_mm_objectnav_batch.sh`（`EPISODE_LIST`→stage416 清单）
- `run_apexnav_real_episode.sh` 默认回退改为 stage416（禁止静默 `model_9999`/410d z040）
- 历史 `large600_final.json` **保留**可追溯；**不再**作为正式默认

保留：`verify_repair_large600_stage416.py`、spawn 审计 JSON、nav_term / exec_efficiency 报告。

---

## 11. 冻结指针

| 项 | 值 |
|---|---|
| 正式清单 | `mm_objectnav_1000_v1_large600_stage416_final.json`（sha256 `de6be6bd…a5a683`） |
| 正式 env | `run_mm_formal_defaults.env` |
| 模型 | stage416 `model_18000.pt` / sha256 `58d468a9…3cdc` |
| Raise / LOOK / chassis | `*_stage416_m18000_z030` |
| Git | **`cd77c8e`** |

模块冻结表（PPO/z030/0.7×/cam0.52/inf020_soft030/v1.2.2/Hybrid C/400/mm_v1/观测≤1.0 m/≥0.1%）按任务书执行，本轮未改。

---

## 12. 是否具备正式 600 条件？

**否（有条件）。**

- 工程侧：正式配置/入口/模型/清单路径已冻结；非法 spawn 分桶与 mm_success=None 口径保留；stuck 早停与 Hybrid map 风暴已收敛。
- 阻塞：`27` 个 episode 在 ≤2 m 方案 A 下仍非法 — **需用户决定**后再开全量。
- chair_083 正向 STOP **未**恢复；记为已知风险，不阻塞「配置冻结」，但披露验证缺口。
- **不**自动启动正式 600 / 小物体 400。

---

## 对任务书 12 问的直接回答

1. 直接合法：**398**  
2. 需调整：**175**（yaw 30 + xy 145）  
3. 难度：同场景/楼层/类；位移≤2 m；未用 GT 挑易点  
4. 全部合法？**否**（573/600）  
5. chair_083：step53 Hybrid 分叉 → 近 next_pos soft_reach 空转，确认距离门失败  
6. stuck：原生 XY + NearObjectStuck1.125 — bed_007 正常转向不再 FINISH，无效近物自旋可进 REACH  
7. 局部回退：ffa7afa「成功 TURN 复位 stuck」→ 原生 XY；保留 NearObjectStuck×2.5 与 Hybrid goal/arm 重评  
8. Hybrid 冻结重评：正常（去 map 解锁）  
9. 最小回归：083 仍失败；007 stuck 行为符合预期；009 复用  
10. 删 `_tmp_large12_*`；收敛正式默认  
11. 清单/env/模型 sha 见 §11；Git 见提交  
12. 正式 600：**等 27 未修复决策后**；当前不要无披露启动  
