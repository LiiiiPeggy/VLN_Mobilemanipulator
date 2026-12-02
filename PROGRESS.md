# PROGRESS.md — 当前状态

更新时间：2026-12-02 23:36（用户停止 budget400_v2；记忆已同步）

## 正式批状态

| 项 | 值 |
|----|----|
| 批次 | `mm_large600_budget400_v2_20261202_142956` |
| 状态 | **STOPPED_BY_USER**（锁已释放） |
| 完成 | **124/600**；MM-SR **3/124 ≈ 2.4%** |
| 终止 | planner_stop 93 · confirm_stop 13 · 穿透 14 · 预算 4 |
| SHA（启动时） | `b3e6391`（yaw）；运行中热改碰撞门控 → `kinematic_collision_v1.2.1` |
| 证据 | `reports/mm_objectnav_1000_v1/formal600_budget400_v2_STOPPED.json` |

结果保留诊断，**勿与下一正式切混合**。旧 500 步批仍为 DIAGNOSTIC。

## 低 MM-SR 诊断摘要（相对 DIAG500 同清单重叠）

- confirm 率 27%→11%；dtg_min 中位 1.36→2.01 m；blocked 中位 15→66。
- 主失败：`unconfirmed_planner_stop`；次要：错目标 STOP（在线确认但 GT 实例=0）。
- 嫌疑：scheme C + NavigationGoal yaw 增加转向/倒车被门控；另有轮地假侧碰（已放宽至 0.25，仍有残余）。

## 下一步

1. 定位 yaw/Hybrid 是否导致无效 blocked 与过早 planner_stop（对比 DIAG500）。
2. 评估错目标 STOP（在线 vs GT）。
3. 根因修复并验收后再开新正式批；小物体 400 暂缓。
