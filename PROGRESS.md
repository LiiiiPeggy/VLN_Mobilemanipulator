# PROGRESS.md — 当前状态

更新时间：2026-12-02 23:41（碰撞门控冻结 v1.2.1 / 0.25；记忆已压缩）

## 当前

| 项 | 值 |
|----|----|
| 正式批 | `mm_large600_budget400_v2_20261202_142956` **STOPPED**（124/600，MM-SR≈2.4%） |
| 执行层 | **`kinematic_collision_v1.2.1`**，`SUPPORT_NORMAL_Y_MIN=0.25`（已合入） |
| 锁 | 已释放 |

## 下一步

1. 对照 DIAG500：查 yaw/Hybrid 是否抬高 blocked → 过早 `planner_stop`。
2. 查错目标 STOP（在线确认 vs GT 0 实例）。
3. 根因修复后再开正式批；小物体 400 暂缓。
