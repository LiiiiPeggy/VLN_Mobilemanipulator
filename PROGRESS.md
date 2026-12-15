# PROGRESS.md — 当前状态

更新时间：2026-12-15（small400 高度 × PPO 缩放评估）

## 当前运行

- **正式 600**：暂停于 259；**不** resume / **不**新开
- **ApexNav-MM baseline**：冻结于 `76d3fd8` + 代表性 Demo 集
- **小物体 400**：暂缓；仅离线高度统计

## 本轮交付

- `reports/mm_objectnav_1000_v1/ppo_reach_scale_eval_20261215/`
  - `small400_unique_instances_height.csv`（91 实例）
  - `workspace_stats.json`
  - `REPORT_SCALE_VS_SMALL400.md`（主报告）
  - `REPORT_PPO_REACH_SCALE.md`（PPO 可达摘要，既有）

## 结论摘要

- small400 高度主峰桌/台面 0.75–0.95 m；货架代理 15 实例 / 68 ep（底面约 0.99–2.45 m）
- PPO 稳定相机 ≈1.56 m（1×）/ 1.09 m（0.7×）；Habitat 等关节角回放可按比例缩放
- 高度包络代理：0.7× 货架 B=7/15；0.65×→4/15；0.6×→3/15；0.5×→1/15
- **推荐待用户确认**：货架主动感知偏 **0.70×（最多 0.65×）**；桌面优先可试 **0.60×**；不建议 ≤0.55×

## 下一步

- 用户确认缩放比例前，不改正式机器人模型 / 不重训 / 不改 ApexNav
