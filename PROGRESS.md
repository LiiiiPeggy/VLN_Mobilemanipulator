# PROGRESS.md — 当前状态

更新时间：2026-12-04（e2e8 完成；正式 budget400_v3 启动）

## 已完成

- v2 失败批清理 + 最小诊断。
- path `yaw_required=False`；scheme C 倒车脱困 / near-goal 转向堵死 escape。
- e2e8 `mm_large_e2e8_yawfix_v3_20261204_014612`：8/8 真实跑通；2× target_confirmed_stop；median blocked/steps≈0.74。
- 碰撞 v1.2.1@0.25；门禁修复 shell_rc=0 误判。

## 进行中

- 正式 `mm_large600_budget400_v3_*`（400/374，六类×100）。

## 下一步

- 小物体 400 暂缓。
