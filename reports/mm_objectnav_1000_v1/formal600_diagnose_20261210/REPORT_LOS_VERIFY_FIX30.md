# LOS 接近策略验证、剩余接近修复与固定30轮阶段性实验

日期：2026-12-13  
分支：`cursor/mm-formal600-diagnose-20261210`（基线提交 `b5eb246`，本轮追加 approach-blacklist / object-nav suppress）  
证据：`verify5_pair_compare_enriched.json`、`offline_reeval_259_unified.json`、`diagnose_verify5_map_20261213/`、`diagnose_recheck3_bedsuppress_20261213/`、`diagnose_fix30_pair_20261213/`

---

### LOS 接近策略是否生效

- 问题：需确认 `searchObjectPath` 是否真正走 LOS 定向站立点，而非仅看 5 轮 MM 成败。
- 根因/证据：`exploration.log` 中 sofa_089 有 **15×** `LOS cam-aware`；bed_092 verify5 有 **181×**；toilet_030 有 **12×**。pair 文件早期 `los_log_hits=0` 是宿主机路径 grep 漏检，已用 enriched JSON 纠正。
- 解决方法：保留现有 LOS→native `{0.5,0.7,0.85}` 回退；不改公式。
- 修改理由：日志已证明策略在线生效。
- 修改前后：sofa 成功保留（MM True→True），路径更短（72→51 步，79.7s→61.7s）。
- 删除的冗余代码：无（本项）。
- 验证状态及剩余风险：LOS 生效；但抵达后朝向/观察仍依赖 LOOK，且 **无地图射线遮挡检查**（仅 A* 可达）。

### 接近点与相机朝向不一致 / already_at_goal 循环

- 问题：bed_092 verify5 在假目标 LOS 点附近 **266×** `already_at_goal_pose`，`blocked_turn_streak` 达 90，TURN 被 `robot_env` 挡住；`ReachConfirmLook` 耗尽后同一 stand-off 被 soft_reach 反复重入（soft_reach×159 / Reach×180），预算耗尽仍无 ObjectMap reliable。
- 根因：① Hybrid 在 `yaw_required=False` 下将位置到达视为 goal_reached；② confirm-look 耗尽后清空 anchor，下一周期再次 SEARCH 同一可疑物；③ 仅拉黑 LOS 点时 native 0.5 m 环仍可从其他径向回灌。
- 解决方法：
  1. ReachConfirmLook 耗尽 → `setApproachBlacklist` + **暂时抑制全部 object-nav**，直到底盘离开 clear=2.0 m；
  2. soft_reach / hard REACH / NearObjectStuck / extreme 均尊重 blacklist；
  3. Hybrid：同一 XY `already_at_goal` ≥8 且 blocked_turn≥3 → `already_at_goal_freeze_hybrid`。
- 修改理由：底盘到接近点 ≠ 有效观察；必须打断无效 SEARCH↔REACH 自旋，把预算还给 frontier。
- 修改前后（bed_092）：

  | | verify5（修前） | recheck3（修后） |
  |---|---|---|
  | steps | 400 | 82 |
  | elapsed | 645.9 s | 58.7 s |
  | already_at_goal | 266 | 0 |
  | blocked | 282 | 0 |
  | moved | 1.61 m | 5.66 m |
  | soft_reach 重入 | 159 | 0（exhaust 后） |
  | MM | False | False（目标仍远，感知局限） |

- 删除的冗余代码：无新状态机；复用 ReachConfirmLook 退出点。
- 验证状态及剩余风险：工程循环已破；bed_092 仍因错误/可疑目标与不可达真实床失败（Situation C 感知侧）。**未**对普通导航强制终端 yaw。

### 0.05 s 地图同步等待

- 问题：`MAP_SYNC_WAIT_S` 0.28→0.05 是否引入旧地图/错误 STOP。
- 根因/证据：verify5 中 sofa 仍 `objectmap_reliable` 正确 STOP；toilet 不再走历史 suspicious 错停长轨迹（627s→265s）；未见新增异常 `planner_stop` 与 ObjectMap 错配潮。value_map 仍在 `depthPoseCallback` 更新。
- 解决方法：**保持 0.05 s**，不恢复无条件 0.28 s。
- 修改理由：成功案例与错停收敛均无同步回归信号。
- 修改前后：非 bed 四轮平均墙钟略降；单步 sofa 1.11→1.21 s（步数减少主导）。预计“每轮稳省 42 s”**未**在 5 轮上稳定兑现——bed 修前反而更慢。
- 验证状态：可维持 0.05；若正式批出现偶发旧图，再加有界事件等待。

### 历史 259 轮评价口径统一

- 问题：报告写 plant「只 +2」与类别表不一致。
- 根因：总体 **17→19（+2）** = plant **0→3（+3）** + tv_monitor **2→1（−1，`large_tv_monitor_006` STOP 帧观测无效）**。
- 解决方法：新增 `offline_reeval_259_unified.json`；不覆盖原 `offline_reeval_259.*`。
- 观测口径：**历史 any-frame/代理观测 28/259** 保留（缺逐帧语义无法重算）；**修正 STOP 帧 goal-id 观测 22/259**。二者不可直接相减。
- 验证状态：类别之和 = 总体（17/19）已核对。

### ObjectMap / pending STOP

- 问题：0.05 s 是否让 reliable 更滞后；plant_066 是否要再调阈值。
- 证据：sofa 可靠 STOP 仍正确；plant_066 仍为错误可靠目标上的确认 STOP（原生感知局限）。**不**改检测阈值。
- 保留：pending 仅 SEARCH_BEST 允许回退。

### 固定 30 轮配对

- 清单：`fix30_pair_list.json`，seed=`20261213`，每类 5 个，来自已完成 259，**未**按历史成功率筛选。
- 结果：`fix30_pair_results.json`；批次 `mm_diagnose_fix30_pair_20261213`（30/30 完成）。

| 指标 | 旧版本30轮 | 新版本30轮 |
|---|---|---|
| MM-SR（修正口径） | 3/30 | **2/30** |
| STOP 帧有效观测（新跑 summary） | 3/30（旧 corr_obs） | **6/30** |
| ObjectMap reliable 曾出现 | — | 10/30 ep |
| LOS 接近日志 | 多为 0（旧各向同性） | **18/30** ep |
| object-nav suppress | 0 | **15/30** ep |
| already_at_goal 次数合计 | **475** | **11** |
| 在线正确 STOP | — | 2 |
| 错误 STOP | — | 2 |
| planner_stop | — | 26 |
| 预算耗尽 | — | 0 |
| blocked 比例（均值） | 60.6% | 48.4% |
| 实际路径长度（均值） | 5.61 m | 4.60 m |
| 平均单轮耗时 | **619 s** | **269 s（−56%）** |
| 平均单步耗时 | 2.78 s | 1.97 s（−29%） |

- 成功翻转：无新增 MM；丢失 `large_plant_fill_099`（旧为离线重评成功，新跑未确认 STOP）。
- 判断：接近自旋与耗时显著改善，**MM-SR 未提升**；符合 Situation C（平台/原生感知/观察距离仍主导失败）。

---

## 十问简答

1. **verify5**：MM 1/5（仅 sofa）；LOS 在 sofa/bed/toilet 生效；bed 陷入 already_at_goal 循环；toilet 错停路径缩短。
2. **LOS 有效吗？** 是（日志与 sofa 成功路径；fix30 中 18/30 ep 有 LOS）。
3. **朝向不一致？** 是风险：LOS 只保证站立点 A* 可达，不保证最终 yaw/光轴；bed verify5 上到点后 TURN 全挡。
4. **already_at_goal 循环？** verify5 仍有；**blacklist + object-nav suppress 后 bed_092 与 fix30（475→11）已消除**。
5. **0.05 s 可靠吗？** 当前证据下可保持。
6. **单轮提速？** fix30 均值 **619→269 s（−56%）**；单步 2.78→1.97 s。verify5 成功短轨迹约 −18 s；**不是**简单的每轮稳省 42 s。
7. **259 统计统一？** 是：17/19，plant+3 且 tv−1。
8. **固定30轮？** MM 3→2；观测 3→6；耗时大降；already_at_goal 大降。
9. **主因？** 平台接近/碰撞包络 + 原生 ObjectMap 可疑/错误目标 + ≤1 m 观察；工程自旋已压。
10. **新开正式600？** **不建议**——配对 MM 未改善；先冻结当前修复作诊断基线。不恢复旧600；小物体400继续暂缓。

---

## 代码改动摘要

- `exploration_manager.{h,cpp}` / `exploration_fsm.cpp`：confirm-look 耗尽 blacklist + object-nav suppress。
- `reverse_planning.py`：`already_at_goal_freeze_hybrid`。
- 重建：`vln-rangercr10-integrate` 内 `exploration_manager`。
