# PROGRESS.md — 当前状态

更新时间：2026-12-16（架构清理阶段结束）

## 当前运行

- **正式 600**：暂停于 259；**不** resume / **不**新开
- **小物体 400**：暂缓
- **架构清理**：已收口（退役入口/A·B/gimbal recovery/历史 overlay/旧队列）

## 本轮交付

- 停止 `budget_ab150/queue_after_formal.sh` 僵尸队列
- Scheme C only；删除 scheme B 与 gimbal blocked-recovery
- overlay 仅 `inf020_soft030`
- 报告：`reports/architecture_cleanup_20261216.md`、`reports/architecture_cleanup_phase2_20261216.md`

## 下一步

1. Compact Ranger：底盘长宽各缩小 50%（**单独提交**）
2. 缩放/PPO 可达结论确认后，再定 small400
