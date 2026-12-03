# PROGRESS.md — 当前状态

更新时间：2026-12-04（scheme C 倒车脱困修复；重跑 e2e→formal v3）

## 已完成

- 删除失败批 `budget400_v2`（~2.2G）；诊断见 `budget400_v2_DIAG_MINIMAL_20261203/`。
- path `yaw_required=False`；MM-SR/确认/碰撞 v1.2.1@0.25。
- e2e 发现 Hybrid 在转向连续失败时仍输出 TURN_* 且 **0 倒车**；已改为 `seed_reverse_escape`。
- 正式入口 + docker 预检 + blocked/steps 中位数门禁。

## 进行中

- 重跑 e2e8 → `mm_large600_budget400_v3_*`（通过门禁后自动正式批）。

## 下一步

- 小物体 400 暂缓。
