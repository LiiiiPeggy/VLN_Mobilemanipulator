# PROGRESS.md — 当前状态

更新时间：2026-12-16（架构清理结束；记忆已对齐）

## 当前运行

- **分支**：`develop`（唯一开发）；`main` 基线不动
- **正式 600**：暂停于 259；**不** resume / **不**新开
- **小物体 400**：暂缓
- **架构清理**：**已结束**（退役入口 / Scheme A·B / gimbal recovery / 历史 overlay / 旧队列）

## 正式唯一面（摘要）

`vln-rangercr10-integrate` + `run_mm_formal_defaults.env` + stage416 z030 + soft030 + Hybrid **C** + mm_v1

## 下一步

1. Compact Ranger：底盘长宽各缩小 50%（**单独提交，勿与清理混提**）
2. 缩放/PPO 可达结论确认后，再定 small400
