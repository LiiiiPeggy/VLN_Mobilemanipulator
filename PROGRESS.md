# PROGRESS.md — 当前状态

更新时间：2026-12-07（Hybrid 阻塞对齐 + ObjectMap 三态 STOP）

## 已完成

- 碰撞 **`kinematic_collision_v1.2.2`** 保持；**未**改 0.20/0.30 膨胀。
- Hybrid C：tip 足迹 + 中间扫掠；failed-motion 短记忆；blocked 清队列；soft_align 预算化；倒车失败不吞预算。
- ObjectMap STOP：`reliable_flag` 1/-1/0 → True/None/False；**explicit false 不被 SEARCH 绕过**；空检测入 2-of-3；近 ok 短 grace + settle LOOK。
- 回归 `mm_hybrid_block_om_v1e_20261207_233007`：
  - `chair_083`：**MM 成功**（确认@87，min≈0.75 m）。
  - `fill_086`：在线无错误确认 STOP。
  - `chair_009`：Hybrid mismatch 45→2、接管 38%→3.6%；min_d 仍≈2.95 m，未达 STOP。
- 报告：`reports/mm_objectnav_1000_v1/hybrid_block_objectmap_v1/REPORT.md`

## 下一步

- chair_009 类窄廊外伸真实碰撞 / 接近点可达性（分任务，勿再堆新全局规划器）。
- ObjectMap 假可靠（橱柜）属原生感知局限。
- **不**自动重启正式 600 / 小物体 400。
