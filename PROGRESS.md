# PROGRESS.md — 当前状态

更新时间：2026-12-08（formal_freeze_v1）

## 已完成

- 正式 PPO：stage416 `model_18000` + z030；cam_off=0.52；Hybrid C；mm_v1。
- **formal_freeze_v1**（本轮）：
  - 全量 600 spawn 在 stage416 z030 / v1.2.2 下初始化检查：直接合法 398；yaw 修 30；xy 修 145；**未修复 27**；合法合计 **573**。
  - 方案 A 修复写入 `spawns_large_stage416/` + 正式清单 `mm_objectnav_1000_v1_large600_stage416_final.json`；`run_mm_formal_defaults.env` 唯一指向该清单。
  - stuck：局部回退 ffa7afa「成功 TURN 复位」→ 原生 XY；保留 NearObjectStuck soft×2.5。bed_007：NearObjectStuck@0.97→REACH，无 STUCKING 早停。
  - Hybrid 冻结重评：仅 goal/arm 解锁（去掉 map cell）。
  - chair_083 复测仍 MM 失败（接近/确认距离，非再叠补丁）。
  - 报告：`reports/mm_objectnav_1000_v1/formal_freeze_v1/REPORT.md`。

## 下一步

- **用户决策** 27 个 `illegal_unrepaired_stage416`（扩大搜索 / 替换 / 跳过并披露分母）后，方可启动正式 600。
- chair_083 正向 STOP 仍为已知缺口，勿为凑成功挑案例或调参。
- **不**自动启动正式 600 / 小物体 400。
