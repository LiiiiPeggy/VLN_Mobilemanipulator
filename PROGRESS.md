# PROGRESS.md — 当前状态

更新时间：2026-12-09（formal_freeze replace27 完成）

## 已完成

- 正式 PPO：stage416 `model_18000` + z030；cam0.52；Hybrid C；mm_v1；stuck=原生 XY + NearObjectStuck×2.5。
- **600 spawn 全部合法**：573 原验证 + **27 同场景替换**；非法 0。
- 正式清单：`mm_objectnav_1000_v1_large600_stage416_final.json`（sha256 `fb2861eb…d3f81`）；`run_mm_formal_defaults.env` 唯一指向。
- bed_007 错误 STOP：楼梯误检为 bed（感知局限）；评估口径正确。
- 报告：`reports/mm_objectnav_1000_v1/formal_freeze_v1/REPORT_REPLACE27.md`。

## 下一步

- **用户确认后**再启动正式 600（本轮不自动开）。
- 小物体 400 暂缓。
- 不再为 chair_083 / chair_009 改导航算法。
