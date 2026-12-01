# PROGRESS.md — 当前状态

更新时间：2026-12-01（正式 large600 已启动；代码冻结提交待推送）

## 已完成

1. **Demo**：16:9 第三人称背景 + 左下 EE + 右下地图；第三人称可见 Ranger+CR10（LoS/近距跟随）。
2. **STOP 握手**：在线确认后 `online_confirmed_force_stop`；scheme_C 尊重 STOP 并清空 pending；plant/tv/bed 等多例 `target_confirmed_stop`。
3. **证据**：`SAVE_STOP_EVIDENCE` 与 `SAVE_DEMO_FRAMES` 分离；STOP 写 `EVIDENCE_DONE` + 离线 MM-SR。
4. **真实 MM-SR 成功（≥5）**：
   - `plant_015`、`tv_monitor_004`、`chair_031`、`plant_055`、`bed_016`
   - 面板：`reports/mm_objectnav_1000_v1/smoke6_panels/*_mm_success_*.png`
5. **600 合法起点**：`evaluation/lists/mm_objectnav_1000_v1_large600_final.json`（六类各100；553+fill47）
   - SHA256：`19b248bc2c109a7be63e3444c305e7b91c65fa2d87dee3beb18d509d9323a7a4`
6. **正式批次已启动**：`mm_large600_final_v1_20261201_104108`
   - OUT：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1_smoke6/formal600_20261201_104108`
   - 配置：C + soft030 + PPO LOOK/EXEC + cam_off=0.65 + 500/474 + mm_v1 + SAVE_DEMO_FRAMES=0 + SAVE_STOP_EVIDENCE=1
   - 首集：`large_chair_001`（持锁运行中）

## 进行中

- **正式 600 轮**续跑与监控（断点续跑由 batch 脚本支持）
- 批次结束后汇总六类 MM-SR / 失败分布 / 代表性 Demo

## 暂缓

- 小物体 400
