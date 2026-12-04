# budget400_v3 诊断报告（停止于 299/600）

更新：2026-12-04  
批次：`mm_large600_budget400_v3_20261204_021534`  
Git（运行时）：`45dfe1f`  
停止点：`large_sofa_fill_098`（summary 已写入；批处理已杀；锁已释放）  
数据：`batch_*.jsonl` 299 行；`summary_*_STOPPED.json`

## 1. 停止确认

| 项 | 状态 |
|---|---|
| 批处理 / episode 进程 | 已退出 |
| 仿真锁 | 已释放（owner 批处理 EXIT / 核验后清除） |
| 防重启 | `/tmp/start_formal_v3_only.sh` 已改名 `.STOPPED_*`；`FORMAL_V3_STOPPED.txt` |
| 保留数据 | 299 轮完整保留，供诊断 |

## 2. 总览指标

| 指标 | 值 |
|---|---|
| 完成 | **299 / 600** |
| MM-SR | **13 / 299 = 4.35%** |
| 合法初始化 | 223 / 299 = 74.6% |
| target_confirmed_stop | 47（其中 MM 成功 13，错误/无效确认 34） |
| planner_stop | 174 |
| invalid_initial_penetration | 76 |
| blocked/steps 中位 | 0.61 |
| 位移中位 | 3.4 m |
| Hybrid 接管（explore 步） | **~38.5%**（61 轮抽样） |
| 倒车动作中位 | 6 / episode |

## 3. 成功漏斗（已跑类别：chair/bed/sofa）

分母：total=299；其后阶段默认 / legal_init=223（MM-SR 用 /total）。

| 阶段 | 数量 | 比例 |
|---|---|---|
| 总 Episode | 299 | 100% |
| 合法初始化 | 223 | 74.6% of total |
| 有效探索与移动（moved≥0.5 或 steps≥40） | 201 | 90.1% of legal |
| 检测到目标类别（启发式） | 164 | 73.5% of legal |
| 进入 SEARCH_OBJECT（search_any/best） | 140 | 62.8% of legal |
| 接近目标区域（near 或 dtg_min&lt;2） | 93 | 41.7% of legal |
| GT 曾有效观测（步骤抽样字段弱） | 低置信 | 见注 |
| 在线视觉确认 | 47 | 21.1% of legal |
| target_confirmed_stop | 47 | 21.1% of legal |
| 最终 MM-SR | 13 | **4.35% of total** |

按类（MM 成功 / 总数）：chair 3/100 · bed 6/100 · sofa 4/99。  
plant / toilet / tv_monitor **未跑到**，不计失败。

注：步骤里 GT observation 字段稀疏，漏斗中 “GT 曾有效观测” 低估；应以 STOP 证据与 `observation_success` 为准。Observation Success（在确认 STOP 上）远低于确认次数 → 假阳性确认是主要 MM 损耗之一。

## 4. 失败原因（主因，互斥归类）

| 主因 | 数量 |
|---|---|
| 已发现目标但无法接近 | **100** |
| 非法初始构型 | **76** |
| 始终未发现目标即 planner_stop | **57** |
| 错误/无效目标确认 STOP | **34** |
| 已接近但未确认即 planner_stop | 16 |
| MM 成功 | 13 |
| 预算耗尽 | 1 |

C++ `native_plan_diag` 末态抽样：EXPLORATION / SEARCH_* 为主，另有 `NO_PASSABLE_FRONTIER`、`NO_COVERABLE_FRONTIER`（非全部混为 planner_stop）。

碰撞抽样（blocked contacts）：**base_link / box_link / 臂与夹爪** 为主；`wheel_support` 多为支撑接触。轮胎 0.25 阈值下轮胎已非主阻塞源。

## 5. 与历史重叠对比（同 episode_id 抽样）

| 对照批 | 抽样 | hist blocked 中位 | cur blocked 中位 | hist moved 中位 | cur moved 中位 | hist MM | cur MM |
|---|---|---|---|---|---|---|---|
| `final_v1_20261201`（偏早期好案例） | 30 | **0.0** | 0.62 | **6.35** | 2.48 | 4/30 | 1/30 |
| `budget400_v2` | 30 | 0.62 | 0.61 | 4.09 | 2.01 | 1/30 | 0/30 |

结论：相对 final_v1 明显回归（位移↓、blocked↑）；相对 v2 位移略差、blocked 相近。差异混杂碰撞版本 / yaw / Hybrid 补丁，**不能单归因**。

## 6. 当前最集中的三个环节（含证据）

1. **方案 C Hybrid 过度接管**  
   - 证据：explore 步 **38.5%** 被 override；`path_behind` 曾单独触发 Hybrid；`n_hybrid_calls` 中位 ~50。  
   - 源码：`reverse_planning.scheme_c_decide` 旧 `need` 条件。  
   - 影响：原生 `decideNextAction` 被稀释 → 接近失败、反复倒车/转向。

2. **非法初始构型占比过高（25.4%）**  
   - 证据：76× `invalid_initial_penetration`；sofa 更严重。  
   - 与执行门控 v1.2.1 一致拒绝；清单/spawn 预检未覆盖全部。

3. **错误目标确认（34/47 确认 STOP）**  
   - 证据：bed/chair 多例 `wrong_or_invalid_observation_at_stop`；e2e 已见 bed_001。  
   - 检测假阳性 vs 关联/类别映射需继续用 STOP 证据区分。

## 7. 原生 ApexNav vs 适配（摘要）

| 层 | 位置 | 角色 |
|---|---|---|
| C++ 规划真源 | `baselines/ApexNav/.../exploration_*.cpp` | Frontier / ValueMap / A* / SEARCH / REACH / STUCKING |
| Python 桥 | `apexnav_real_episode.py` + ROS publisher | 观测、PPO 执行、visual confirm |
| 额外策略 (C) | `reverse_planning.py` Scheme C | **高风险偏离**：替换 C++ 离散动作 |

必须保留 (A)：动态相机/odom、AGL 高度、scale070、PPO、mm 视觉确认、膨胀参数。  
应收敛 (C)：Hybrid 仅脱困；禁止 path_behind 单独接管。

`CAMERA_FORWARD_OFFSET_M=0.65`：仅在 C++ `searchObjectPath` 加到 base stand-off，未见 Python 重复叠加。

## 8. 已实施最小修复（本轮）

- 收紧 Hybrid `need`：要求 `blocked_turn_streak≥3`，或 `(path_behind ∧ streak≥2)`，或 soft_align；不再 `path_behind` 单独触发。  
- Hybrid 结果若与 ApexNav 请求动作相同且非脱困，则 **不覆盖**（`hybrid_matches_native_keep_apexnav`）。  
- **不**自动重启 600 轮。

## 8b. compose「假障碍」与 `high_block_chair_001`（2026-12-04）

| 观感 | 实际含义 |
|---|---|
| 主视图黑三角/灰白切面 | Habitat third-person **渲染裁剪伪影**，不进 Bullet / 不单独写占据 |
| 右下角 minimap 黑格 | 深度投影 **occupied + inflation**；走廊变窄常为膨胀/墙脚，不是主视图伪影本身 |

典型例：`wrong_confirm_chair_fill_086`（误确认 STOP）、`cant_approach_chair_009`（接近失败+高 blocked）、`success_ref_chair_083`（MM 成功，伪影≠失败原因）。

`high_block_chair_001`：净位移 ~0.13 m，blocked 97/103，Hybrid override 74。接触日志中 89 次 `rr_wheel`–`stage_static` 为 near_floor∧upright 但 `distance≈-0.0500..-0.0514`（旧 `SUPPORT_MAX_PENETRATION_M=0.05` → `shallow=False` → 误 `robot_env`）。离线回放：救回 89/97；余 8 步含真实 `base_link` 侧碰。代码已升 **v1.2.2**（阈值 0.06+eps）。

## 9. 待验证 / 未改

- 非法 spawn 批量复核与补清单。  
- 错误确认：类别/实例关联与 STOP 证据。  
- 轮地 v1.2.2 + Hybrid 收紧后重跑含 `large_chair_001` 的小集（diag8 已跑完但未含该 ep / 未含 v1.2.2）。  
- 原生 `habitat_evaluation.py` 小对照（若环境可起）。
