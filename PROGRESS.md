# PROGRESS.md — 当前状态

更新时间：2026-12-02（NavigationGoal yaw + 正式 budget400_v2 启动准备）

## 正式配置（冻结目标）

| 项 | 值 |
|----|----|
| 分支 | `cursor/habitat-rangercr10-scale070` |
| 清单 | `adapters/.../lists/mm_objectnav_1000_v1_large600_final.json`（600） |
| 规划 | ApexNav + Hybrid A* **C** + **NavigationGoal yaw** |
| PPO | model_9999；LOOK/EXEC PPO |
| 膨胀 | inf020_soft030；cam_off=0.65 |
| 预算 | **MAX_STEPS=400** / **MAX_EXPLORE=374** |
| 指标 | mm_v1（观测≤1.0m ∧ 可见≥0.1% ∧ 确认 STOP） |
| 存盘 | SAVE_STEP_FRAMES=0；SAVE_DEMO_FRAMES=0（正式）；SAVE_INIT_DIAG=0 |

## 已完成

1. 旧 500 步批 `mm_large600_final_v1_20261201_104108` → **DIAGNOSTIC**（勿混入正式）。
2. Perf：VLM 复用、FORCE_SPAWN 硬失败/路径映射、逐步 RGB-D 关。
3. `navigation_goal.py` + Hybrid 终端 yaw + scheme_C `goal_id` 队列绑定。
4. Demo：目标红箭头 + pose HUD；`/habitat/nav_goal` PoseStamped。
5. 单测 `test_navigation_goal_yaw.py` 5/5 OK。
6. C++ REACH 注释：position≠observation_pose；STOP 仍靠视觉确认。

## 进行中

- 提交/推送后启动 `mm_large600_budget400_v2`（大物体 600）。

## 暂缓

- 小物体 400
- 全身 SE(3) 相机规划（仅预留 `camera_target_pose`）
