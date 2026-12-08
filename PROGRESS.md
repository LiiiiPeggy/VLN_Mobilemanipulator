# PROGRESS.md — 当前状态

更新时间：2026-12-08（nav_term_fix_v1）

## 已完成

- 正式 PPO：stage416 `model_18000` + z030（`compact_ppo_stage416_v1`）。
- 执行效率：`exec_efficiency_v1`（FORWARD 满拒 streak、Hybrid 空搜冻结）。
- **nav_term_fix_v1**（本轮）：
  - 零步 `target_not_found` → 实为 `illegal_spawn_penetration`（sofa_009/plant_013）；ingest/mm_eval 已改。
  - `stucking_action_count` 动作感知；bed_007 复测不再 STUCKING 早停，跑满 400。
  - Hybrid 冻结有界重评（目标/局部地图/臂形）。
  - large600 元数据审计；两非法 spawn 已标记。
  - 报告：`reports/mm_objectnav_1000_v1/nav_term_fix_v1/REPORT.md`。

## 下一步

- 正式 600 前：替换/跳过已标记非法 spawn；抽样复查其余 stage410d 钉在 stage416 下的穿透。
- chair_083 正向 STOP 不稳定（本轮回归未成功）— 记风险，勿为凑成功挑案例。
- **不**自动启动正式 600 / 小物体 400。
