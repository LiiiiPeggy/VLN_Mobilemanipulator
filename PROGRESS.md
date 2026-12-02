# PROGRESS.md — 当前状态

更新时间：2026-12-02（正式 `mm_large600_budget400_v2` 已启动）

## 正式运行中

| 项 | 值 |
|----|----|
| 批次 | `mm_large600_budget400_v2_20261202_142956` |
| SHA | `b3e639180911a511d78b6730c0202f47cc0ccf8e` |
| 清单 | `mm_objectnav_1000_v1_large600_final.json`（600） |
| 预算 | MAX_STEPS=**400** / MAX_EXPLORE=**374** |
| 规划 | C + NavigationGoal yaw + soft030 + PPO + cam0.65 + mm_v1 |
| 日志 | `reports/mm_objectnav_1000_v1/formal600_budget400_v2_20261202_142956_host.log` |
| PID | `reports/mm_objectnav_1000_v1/formal600_budget400_v2_pid.txt` |

旧 500 步批仅 DIAGNOSTIC；progress 已挪到 `progress_DIAGNOSTIC_pre_*`。

## 本轮已合入

- NavigationGoal SE2 + Hybrid 终端 yaw；scheme_C `goal_id` 队列；Demo 红箭头/HUD
- Perf：VLM 复用、FORCE_SPAWN 硬失败、SAVE_STEP_FRAMES=0

## 暂缓

- 小物体 400；SE3 相机全身规划
