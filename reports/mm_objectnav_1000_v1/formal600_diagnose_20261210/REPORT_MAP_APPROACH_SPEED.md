# 地图 / 接近 / 效率诊断修复（2026-12-13）

基线提交：`5d7410a` → 本轮诊断分支续修  
正式 600：仍暂停于 259；本轮**未** resume / **未**开新 600  
在线回归：`mm_diagnose_verify5_map_20261213`（5 ep，进行中或见 host log）

---

## 离线重评 259（评价修正，不反事实重放 STOP）

- 问题：历史 plant/tv 多例 `no_gt_semantic_ids_for_category` 被记成 MM 失败；goal 名为 flower/flowerpot/vase，名匹配易漏；需区分评价错误 vs 真失败。
- 实际证据：`offline_reeval_259.json`；25 例旧 nogt；用 episode **全部** goal `object_id` 对 `stop_ee_semantic` 重打分（类别级，非单实例排他）。
- 根因：GT ID 收集不完整；缺 ID 时旧路径写 `observation_ok=false`。
- 解决方法：离线重打分 + 在线收集补 flower/vase 别名；缺证据 → `mm_success=None`（已在 `5d7410a`）。
- 修改理由：先得到可信基线再改导航。
- 修改前后：
  - 原始 MM-SR：**17/259 = 6.56%**；GT 观测（批字段）：28/259 = 10.8%
  - 修正 MM-SR：**19/259 = 7.34%**（+2 均来自 plant 重标成功）；nogt 25 中仅 **2** 在 STOP 帧出现 goal id 且观测合格；**23** 仍为「STOP 帧无目标 ID」→ 真误停/未看见目标，非纯评价错误
  - plant：原 0 MM → 修正 **3** MM；其中评价可挽回 2；其余多为 ObjectMap 停在非 goal 实例上
- 删除的冗余：无新评价器；仅离线脚本产出。
- 剩余风险：object_id 与 semantic_id 在部分场景仍可能不一致；无 Habitat scene 时无法按类别名扫全楼层未进 goals 的实例（本评测用 ObjectNav goals_by_category 列表，符合类别任务定义）。

---

## 底盘首帧 UNKNOWN

- 问题：首诊 `base_cell_state=unknown` 206/252，疑似系统性地图失败。
- 实际证据：`base_unknown_assoc_259.json`；相机 `start_raw_occ` 几乎全 FREE；中后段底盘 FREE 133 / UNKNOWN 84 / OCC 35；首 unk 中 mid 仍 unk 175、转 FREE 31；首 unk 末态 NO_PASSABLE 仅 20，多数进入 SEARCH_*；`startup_prior=initial_footprint` 允许 F0 内 UNKNOWN 穿越且**不改写**占据。
- 根因：臂载相机偏移导致 FREE 射线以相机为中心（历史诊断仍成立）；**首帧 UNKNOWN 在 F0 下多为未观测常态，不是当前主失败驱动**。ground_free 在样本均值 cands≈50（非全 0）。
- 解决方法：本轮**未**无条件刷 FREE / 未动膨胀；保留 F0 + ground_free_ray。接近改为 LOS 感知外伸（见下），减少「地图以为到了、相机仍远」的二次伤害。
- 修改理由：证据表明不宜把 UNKNOWN 当唯一根因清图。
- 修改前后：行为未改地图写入；诊断结论从「必崩」修正为「常见但 F0 可规划」。
- 删除的冗余：无。
- 剩余风险：中后段底盘仍 UNKNOWN 84/252；走廊侧向 HY1 类覆盖不足仍在；若要写占地 FREE 需另立单变量并征得同意。

---

## 目标接近（SEARCH 84% → GT 观测 11%）

- 问题：177/259 进入 SEARCH 却无 GT 观测；46 ep 出现 `already_at_goal_pose`。
- 实际证据：`searchObjectPath` 曾把 `camera_forward_offset` **各向同性**加到 {0.5,0.7,0.85} 环半径；`median_distance_m` 已是相机→表面欧氏距（`observation_metrics.py`），与 mm_v1 一致。
- 根因：外伸被当成全方位径向补偿，接近点可落在目标「背后/侧方」，底盘判到站立环但 EE 朝向/距离不合格。
- 原版行为：仅 {0.5,0.7,0.85} 各向同性站立距，无外伸垫。
- 解决方法：`exploration_manager.cpp` — 先试 **LOS** 目标 `object + normalize(start−object)*(d+offset)`；再回退原生 {0.5,0.7,0.85}；**删除** `d+offset` 环半径。
- 修改理由：符合「外伸是前向安装长度」；恢复原版环距作为可靠回退。
- 修改前后：已 catkin 编入 `exploration_node`；在线 5 ep 回归验证中。
- 删除的冗余：各向同性 `d+offset` 候选环。
- 剩余风险：LOS 在狭窄绕行时仍可能失败而走 native；soft REACH / already_at_goal 仍可能过早停转，未本轮大删。

---

## 高 blocked 与 toilet

- 问题：步级 blocked 均值高；toilet MM 0。
- 实际证据：toilet 40：unconfirmed 25 / budget 11 / wrong STOP 3；末态 SEARCH_EXTREME 13、NO_PASSABLE 6、NO_COVERABLE 5；接近率低。
- 根因：混合真实几何（走廊/卫生间紧）+ 远站立环 + 探索耗尽；**不能**单靠放宽碰撞证明。
- 解决方法：本轮靠 LOS 接近改善可达观测；**不**放宽 v1.2.2。
- 剩余风险：平台宽度硬限制仍在。

---

## ObjectMap pending / plant_066

- 问题：verify6 中 plant_066 仍 `objectmap_reliable=True` 错 STOP。
- 实际证据：离线 STOP 帧 goal ids `[228,271]` **不在** semantic；属于可靠簇≠GT 目标实例（原生误检/错簇），非 pending 同步 bug。
- 根因：原生感知 FP（原版 1000-ep 亦 14.4% FP）。
- 解决方法：保留 `5d7410a` SEARCH_BEST-only fallback；不为 plant 加特判过滤。
- 剩余风险：ObjectMap reliable 正确率仍约 50%。

---

## 0.28s sleep

- 问题：~465 s/ep；每步 `rospy.sleep(0.28)`。
- 实际证据：`map_ros` 在 **depthPoseCallback** 内更新 value_map；`vis_timer` 0.25s 仅 RViz 重发布。
- 根因：把可视化定时器误当成规划同步屏障。
- 解决方法：默认 `MAP_SYNC_WAIT_S=0.05`（可环境覆盖）。
- 修改理由：保留短回调 settle，去掉无效 0.23s×步数。
- 修改前后：粗估 ~184 步 ×0.23s ≈ **42 s/ep**；以 verify5 墙钟为准。
- 删除的冗余：固定 0.28s 等待。
- 剩余风险：极慢主机上 0.05 可能偶发旧 value_map；可调 `MAP_SYNC_WAIT_S`。

---

## 八问简答

1. 修正后 MM-SR **19/259≈7.3%**；STOP 帧 goal-id 重标观测 22/259（批原 any-frame 观测字段 28，口径不同）。  
2. plant 评价可挽回约 **2/40**；其余零成功多为未看见 goal 实例或错 STOP。  
3. 首帧 UNKNOWN **否** — F0 下多数仍进 SEARCH，非系统性 NO_PASSABLE。  
4. 接近→观测差距主因：各向同性外伸站立环 + 朝向/误检，而非「从未 SEARCH」。  
5. 原生安全动作 / A* 环距保留；Hybrid 仍只做运动适配。  
6. pending 仍存在；错 STOP 主因更多是 reliable=True 的原生 FP。  
7. 0.28s **非必要**；改为 0.05s，预期约少 40s+/ep。  
8. **暂不建议**新开正式 600：等 verify5 确认接近与耗时后再议。

---

## Git / 产物

- 代码：`exploration_manager.cpp`（LOS 接近）、`apexnav_real_episode.py`（sleep + plant 别名）
- 离线：`offline_reeval_259.json` / `.jsonl`
- 验证清单：`verify5_map_approach.json`
