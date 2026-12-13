# PROGRESS.md — 当前状态

更新时间：2026-12-13（代表性 Demo 冻结完成）

## 当前运行

- **正式 600**：暂停于 259；**不** resume / **不**新开
- **ApexNav-MM baseline**：冻结于 `76d3fd8` + 代表性 Demo 集
- **小物体 400**：暂缓

## 本轮交付

- 报告：`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/REPORT_REPRESENTATIVE_DEMOS.md`
- Demo 索引：`.../representative_demos/`（视频在 D 盘，不进 Git）
- 重跑批次：`mm_diagnose_repdemos_20261213`（10 ep，`SAVE_DEMO_FRAMES=1`）

## 结论摘要

- 成功闭环可复现（sofa_fill_089）；部分成功对重跑敏感（chair_076）
- 主瓶颈：底盘通行/转向碰撞、接近后无法确认、ObjectMap 误 STOP；already_at_goal 空转已非主因
- **不建议**据此新开正式 600

## 下一步

- 用户确认要改哪类适配（足迹/膨胀/站立）前，不改核心导航代码
- 不扩展机械臂主动朝向策略
