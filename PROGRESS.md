# PROGRESS.md — 当前状态

更新时间：2026-12-08（Exec efficiency v1）

## 已完成

- 正式 PPO：**stage416 `model_18000` + z030**（见 `compact_ppo_stage416_v1`）。
- 执行效率修复（`exec_efficiency_v1` / 3epe）：
  - FORWARD **零位移满拒**计入 blocked streak；TURN 逻辑保持。
  - Hybrid 空搜 + 倒车预算耗尽后冻结至底盘有进展；opposite_turn 限流。
  - fill_086 blocked 87.8%→55%；chair_083 **MM 成功保留**；chair_009 持平 ~48.8%。
  - 扫掠非瓶颈（~1–2 ms）；未加缓存。
- smoke12（六类×2）：1/12 MM；报告见 `reports/mm_objectnav_1000_v1/exec_efficiency_v1/REPORT.md`。

## 下一步

- chair_009 类窄廊仍难 STOP（底盘包络）；接近/确认失败仍主因。
- **不**自动启动正式 600 / 小物体 400。
