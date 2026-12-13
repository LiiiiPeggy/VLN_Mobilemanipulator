# PROGRESS.md — 当前状态

更新时间：2026-12-13（LOS 验证 + approach 修复 + fix30 配对完成）

## 当前运行

- **正式 600**：仍暂停于 `progress=259`；**不** resume；**不**建议新开 600
- **固定 30 轮配对**：`mm_diagnose_fix30_pair_20261213` **已完成 30/30**
  - 结果：`reports/.../fix30_pair_results.json`
  - 报告：`reports/.../REPORT_LOS_VERIFY_FIX30.md`
- **小物体 400**：继续暂缓

## 本轮结论

- LOS 接近生效；`MAP_SYNC_WAIT_S=0.05` 可保持
- confirm-look 耗尽 → blacklist + 暂时抑制 object-nav；Hybrid already_at_goal 冻结
- fix30 配对：MM **3→2**/30；STOP 观测 **3→6**；均耗时 **619→269 s**；already_at_goal **475→11**
- 259 口径：MM **17→19**（plant+3，tv−1）

## 下一步

- 用户确认前**不**开新正式 600
- 若需改机器人尺寸 / 预算 / 膨胀 / 接近策略，先给方案再改
