# PROGRESS.md — 当前状态

更新时间：2026-12-16（架构收敛完成）

## 当前运行

- **正式 600**：暂停于 259；**不** resume / **不**新开
- **ApexNav-MM baseline**：冻结于 `76d3fd8` + 代表性 Demo 集
- **小物体 400**：暂缓
- **缩放 / Compact Ranger**：下一阶段再改底盘尺寸；本轮未改

## 本轮交付

- Git：`main` + `develop`；诊断分支归档 tag 后删除
- 退役入口与一次性 hy1/agent/9999 脚本已删
- 正式唯一配置：`run_mm_formal_defaults.env`
- 报告：`reports/architecture_cleanup_20261216.md`

## 下一步

1. Compact Ranger：底盘长宽各缩小 50%（单独提交，勿与本轮混）
2. 用户确认缩放/PPO 可达结论后，再定小物体 400 是否恢复
