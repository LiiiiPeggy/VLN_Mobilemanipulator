# PROGRESS.md — 当前状态

更新时间：2026-12-08（Compact PPO Stage4.16 / model_18000）

## 已完成

- 正式 PPO 切到 **stage416 `model_18000.pt`**（SHA `58d468a9…3cdc`），接口 117D/8D/scale0.25；home=`stage416`（非仅换路径）。
- 再生 LOOK/底盘/raise primitive：`ppo_*_stage416_m18000_z030`；旧 `model9999` 与 z000 bundle 保留可回退。
- **不用** Stage4.10d raise z040；采用 **z_hold=0.30**（z000 相机过低破坏 SEARCH）。
- 几何：TCP_xy −18%，cam offset **0.52**，`HYBRID_TIP_EXTRA_M=0.07`；Hybrid C / 膨胀 / mm_v1 / v1.2.2 **未改**。
- 三案例 `mm_compact_ppo416_z030_20261208_012036`：
  - chair_083：**MM 成功**（z000 曾失败）。
  - fill_086 / chair_009：gripper/camera 碰撞大降；blocked 主体转 base_link；009 blocked% 74→49，仍未 STOP。
- 报告：`reports/mm_objectnav_1000_v1/compact_ppo_stage416_v1/REPORT.md`

## 下一步

- 底盘/窄廊 base_link 贴障仍是主瓶颈（非臂外伸）；勿再堆复杂规划器，除非另开任务。
- **不**自动重启正式 600 / 小物体 400。
