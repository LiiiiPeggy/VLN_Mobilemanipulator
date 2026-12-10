# 正式600暂停诊断与最小修复（2026-12-10）

分支：`cursor/mm-formal600-diagnose-20261210`（freeze 对照：`89420df`）  
批次：`mm_large600_stage416_20261209_130953`  
暂停点：`progress.n_completed=259`（`large_toilet_030` 完成后）；`large_toilet_064` 抢跑已 ABORT，未入 progress。  
锁：已释放。产物保留。

---

## 历史原版 ApexNav / VLN 复现

| 算法 | 数据集 | 任务数 | SR | SPL | 论文 SR | Git SHA / 镜像 | 配置 |
|---|---|---:|---:|---:|---:|---|---|
| ApexNav 原版 | HM3D-v2 val | 1000 | **74.4%** | **37.65%** | 76.2 / 38.0 | 上游 `049971b6…`；镜像 `50e76a268b26` | `config/habitat_eval_hm3dv2.yaml`；500 步；fwd 0.25 m / turn 30°；success_distance 0.2 |
| ApexNav | HM3D-v2 | 8 | 75% | ~58% | — | 同上 | `runs/ApexNav/batch_8ep_status.md` |
| VLFM | HM3D | 8 | 25% | 0.116 | — | `fe6b1ca643fd` | `runs/VLFM/batch_8ep_status.md` |
| MSGNav | HM3D | 8 | 37.5% | 20.7% | — | habitat025 | `runs/MSGNav/batch_8ep_status.md` |

原版 ApexNav 关键配置要点：Habitat 0.3.1；相机 ~0.88 m / HFOV 79°；YOLO+DINO+SAM+BLIP2；ObjectMap 自适应可靠目标；离散动作 0.25 m / 30°；预算 500；官方 SR/SPL。  
证据：`reports/apexnav_hm3dv2_full_repro.md`，D 盘 `.../ApexNav/hm3dv2_full_20261109_231528`。  
**结论：原版复现已充分，本轮不重跑 30 轮原版对照。**

---

## 暂停时 259 轮失败漏斗

分母均为 **N=259**（`progress.json`）。

| 阶段 | 数量 | 比率 |
|---|---:|---:|
| 合法初始化 | 259 | 100% |
| 任意目标检测 (`n_detections>0`) | 218 | 84.2% |
| ObjectMap `reliable=True` 曾出现 | 83 | 32.0% |
| 进入 SEARCH（any） | 217 | 83.8% |
| SEARCH_BEST | 61 | 23.5% |
| 接近代理（near_goal 或 pred_dist≤1.5） | 120 | 46.3% |
| SEARCH 后未接近 | 105 | 40.5% |
| GT 有效观测 | 28 | 10.8% |
| 在线确认 STOP | 62 | 23.9% |
| MM-SR | 17 | 6.6% |

未确认 planner_stop 细分（按末帧 `native_plan_diag.result`，可重叠语义已互斥归桶）：

| 桶 | 次数 |
|---|---:|
| SEARCH_then_other_stop | 51 |
| SEARCH_EXTREME | 31 |
| NO_PASSABLE | 23 |
| NO_FRONTIER | 15 |
| plan_result::EXPLORATION | 10 |
| already_at_goal_pose_loop | 7 |

在线 STOP 门控 × MM：

| 确认来源 | STOP | MM 成功 | MM 失败 | 正确率 |
|---|---:|---:|---:|---:|
| ObjectMap reliable=True | 26 | 13 | 13 | 50% |
| pending + SEARCH fallback | 36 | 4 | 32 | **11%** |

其中 fallback×`SEARCH_SUSPICIOUS`(expl=3)：失败 29 / 成功 3。

**plant（40）**：检测 39、SEARCH 37、接近 26、在线 STOP 12、**GT 观测 0、MM 0**。12 次 STOP 中 9 次 ObjectMap reliable、3 次 fallback；多例 `stop_gt_score.reason=no_gt_semantic_ids_for_category`。  
**toilet（40）**：检测 32、SEARCH 32、接近 10、STOP 3、GT 1、MM 0；末态多为 SEARCH_EXTREME / NO_PASSABLE / NO_FRONTIER。

运动：mean steps≈184，mean moved≈4.76 m，blocked 步占比均值≈55%，mean elapsed≈465 s。

细节 JSON：`funnel_pause259_v2.json`（本目录旁 `formal600_stage416_v1/`）。

---

### 错误 STOP：SEARCH_SUSPICIOUS 绕过 ObjectMap

- 问题：ObjectMap `reliable=None`（pending）时，Python STOP 把 `SEARCH_SUSPICIOUS/OVER_DEPTH` 当作可确认门控，2-of-3 后直接 STOP；GT 常 0 实例（楼梯/背景误检为 bed/tv/plant）。
- 证据：62 次 STOP 中 36 次 `apexnav_reliable_search_fallback`，32 失败；29 次 expl=3。`target_confirm.py` 旧 `APEXNAV_RELIABLE_SEARCH={1,2,3}`。bed_007 同型。
- 根因：把 C++ Navigation Mode（可疑目标接近）误当作 EE STOP 的可靠语义门。
- 原版行为：STOP/FINISH 走 ObjectMap `isConfidenceObject`；SUSPICIOUS 只驱动搜索路径，不单独作为评测成功。
- 解决方法：pending 时仅允许 `SEARCH_BEST`；SUSPICIOUS/OVER_DEPTH/EXTREME 必须等 `reliable=True`。
- 修改理由：离线可阻止 29 次错误 STOP，仅损失 3 次曾靠 suspicious fallback 的真成功；真成功主路径仍是 ObjectMap reliable（13/17）。
- 修改前后：门控正确率 fallback 11%→（预期仅 SEARCH_BEST 残留）；单元测试已更新。
- 删除的冗余：无新框架；收紧集合，去掉 SUSPICIOUS/OVER_DEPTH 的 STOP 旁路。
- 验证状态：单元测试已通过；在线回归待跑。

### GT semantic ID 缺失被记成 MM 失败

- 问题：plant/tv 多例 `_collect_gt_semantic_ids` 空 → `observation_ok=False` → MM-SR 记失败，而非不可评分。
- 证据：`stop_gt_score` 中 `no_gt_semantic_ids_for_category` 至少 25 次（plant 19 / tv 6）；plant_066 有 `goals.object_id` 与非空 `ee_semantic`，但 ID 列表为空。
- 根因：仅靠 category 名匹配；未用 ObjectNav `object_id`；空 ID 当失败而非 None。
- 原版行为：官方 SR 用 Habitat 测量，不依赖本适配层 ID 收集。
- 解决方法：优先 goal `object_id`→`semantic_id`；扩展 plant/tv 别名；`evaluate_episode_mm` 对缺 ID 返回 `mm_success=None`。
- 修改理由：符合「缺证据标 None」；避免 plant 零成功被评测误伤掩盖。
- 修改前后：离线约 6 个已确认 STOP 会从 false→unscorable；在线 ID 命中率待回归验证。
- 删除的冗余：无。
- 验证状态：evaluator 单测通过；在线 GT 命中待验证。

### 底盘首帧 UNKNOWN / 接近不足（平台限制，本轮未改参）

- 问题：`first_plan_diag.base_cell_state=unknown` 206/252；接近率仅 46%；blocked 步 ~55%；mean 位移仅 ~4.8 m。
- 证据：`planner_first_call_diag`；`map_pipeline` 相机处 `start_raw_occ` 多为 FREE(1)，`ground_free_cands` 常 0；`chassis_connected_free` diag 恒 `unavailable`。
- 根因（待继续）：末端相机相对底盘外伸导致 FREE 更新偏相机；地面 free-ray 候选极少；与原版 0.88 m 机头相机几何不同。非单点一行补丁可证伪。
- 原版行为：机头相机，底盘≈相机水平投影，FREE 覆盖起点。
- 解决方法：本轮**未**放宽膨胀/碰撞/预算；保留启动 footprint prior。后续若改相机外参或 prior，需用户确认。
- 验证状态：已确认现象；系统性几何修复未在本轮落地。

### 运行速度

- 问题：~465 s/ep，GPU util ~8%。
- 证据：每步 `rospy.sleep(0.28)`（等 value_map 0.25s timer）+ VLM；原版 1000-ep ~13.1 h（≈47 s/ep）。
- 根因：串行感知 + 固定 sleep + PPO 回放 + 碰撞探针；非 Hybrid（1–2 ms）。
- 解决方法：本轮未降感知分辨率；sleep 调整需回归 value_map，标为下一步。
- 验证状态：未改行为。

---

## 移动机械臂 vs 原版主要差异

| 项 | 原版 | 当前 MM |
|---|---|---|
| 平台 | 圆盘 agent r=0.18 | Ranger+CR10 0.7× |
| 相机 | 机头 0.88 m | EE + 外伸补偿 0.52 m |
| 动作 | Habitat 0.25 m / 30° | PPO LOOK/EXEC primitives |
| 预算 | 500 | 400（探索 374） |
| 成功度量 | Habitat SR/SPL | mm_v1（视觉确认 ∧ GT） |
| 规划 | 原生 ApexNav | 原生 + Hybrid C 适配 |

## 已确认系统性 Bug / 实际修复

1. STOP：`SEARCH_SUSPICIOUS` pending fallback → 仅 `SEARCH_BEST`。  
2. 评测：缺 GT semantic ID → `mm_success=None`；收集补 goal `object_id`。

## 仍存在的限制

- ObjectMap reliable=True 仍有 ~50% 错误 STOP（原生 FP，论文复现亦 ~14% FP）。  
- plant/toilet 接近与地图几何；blocked 高。  
- already_at_goal / soft_reach 在部分 ep 仍出现，未本轮大改。  
- 每步 0.28 s sleep 未动。

## 最小回归

- 单元：`tests/test_target_confirm_gates.py` OK；mm_evaluator 缺 ID→None OK。  
- 在线 4～6 ep：建议清单见 `verify_list.json`（需另启，不自动恢复 600）。

## Git / 实验建议

- Freeze：`89420df` 保留。  
- 本修复分支提交后：**不要**混入旧 259 批；行为已变，需**新正式批次**。  
- 旧 259：历史对照。  
- **不**建议 resume 旧 600；**不**自动开 small400。
