# 目标误确认 / 错误 STOP 修复报告（confirm-gate v1）

日期：2026-12-05  
分支：`cursor/habitat-rangercr10-scale070`  
范围：视觉 STOP 确认门控；**未**改碰撞 v1.2.2 / Hybrid / PPO / 膨胀 / MM-SR；**未**启 600。

## 1. 根因（源码 + fill_086 日志）

| 环节 | 实际行为 |
|---|---|
| 检测 | ApexNav `get_object`：chair∈COCO → **YOLOv7**；SAM 跟 bbox |
| ObjectMap | Python 把 mask 点云 + score 发到 C++；融合/`isConfidenceObject` 驱动 SEARCH |
| 最终 STOP（旧） | **独立** `TargetConfirmTracker`：原始 mask+depth 2-of-3 → `/habitat/target_confirmed` |
| fill_086 | 规划多为 **EXPLORATION**；橱柜边缘 `chair@0.69`，vis≈2.1%，depth≈0.52 m；2 帧即确认；GT `n_visible=0` |

**结论：ApexNav 导航用 ObjectMap；Python STOP 曾绕过 ObjectMap，两套目标判断。**  
0.69 来自 YOLO；STOP 用原始检测+几何，不是融合后的可靠簇。

## 2. 修复（复用 ObjectMap 状态，不重写融合）

文件：
- `adapters/habitat_rangercr10/src/target_confirm.py`
- `adapters/habitat_rangercr10/src/apexnav_real_episode.py`（传入 `expl_result` / world centroid / bbox）
- 测试：`tests/test_target_confirm_gates.py`
- 离线回放：`scripts/offline_replay_target_confirm_gates.py`

门控（保留 2-of-3 + 独立 observation_id）：
1. **优先** `EXPL_RESULT ∈ {SEARCH_BEST=1, OVER_DEPTH=2, SUSPICIOUS=3}`（ObjectMap 可靠搜索；**不含** EXTREME=6）。
2. 纯 EXPLORATION 仅当 `visible_ratio ≥ 0.05`（完整观测；不改 MM-SR 的 0.1% 阈值）。
3. 贴边且 vis&lt;0.05 → `incomplete_boundary_observation`（禁止整边屏蔽）。
4. 世界系 XY 关联同一实例；重复 observation_id 不计。

未改：YOLO/DINO 阈值、全局 mask 阈值、ObjectMap C++、Frontier/A*/Hybrid/PPO/碰撞。

## 3. 回归结果

| 测试 | 结果 |
|---|---|
| 单元：fill_086 边缘模式 | 不确认 |
| 单元：SEARCH_SUSPICIOUS + 12% mask | 确认 |
| 单元：explore + 35% mask | 仍确认 |
| 单元：重复 observation_id | 忽略 |
| 离线历史 fill_086 | **不确认** |
| 离线历史 chair_083 | **确认**（step≈142） |
| 在线 fill_086（新） | **无** `target_confirmed_stop`（负向通过） |
| 在线 chair_083 ×2 | **验证缺口**：全程检测距离 ≥1.74 m，几何未过 1 m，门控无机会；非门控误杀近距成功帧 |

正向缺口属接近轨迹非确定性（Hybrid/规划），与本轮 STOP 门控正交。历史成功日志的离线回放 + 单元测试覆盖确认路径。

## 4. 是否可进下一阶段

- 误确认主路径（explore + 残缺边缘）已堵住。  
- 正式 600 / 小物体 400：**不要**自动重启。  
- 后续：接近效率 / 真 base 卡住 / ObjectMap cluster_id ROS 暴露（可选）。
