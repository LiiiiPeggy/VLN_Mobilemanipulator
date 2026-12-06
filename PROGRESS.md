# PROGRESS.md — 当前状态

更新时间：2026-12-06（接近效率 + ObjectMap 统一 STOP）

## 已完成

- 碰撞 **`kinematic_collision_v1.2.2`** 保持有效。
- **接近修复**：近 stand-off soft REACH；STUCKING→REACH；ReachConfirmLook 同目标保留；cam-aware 后 native stand-off 回退。
- **ObjectMap STOP**：`/object/reliable_target`；删除 5%/贴边硬门；保留 world/cluster 关联与 observation_id 去重；空检测不挤占 2-of-3 窗。
- 回归：
  - `chair_083` 在线 **MM 成功**（确认@78，min depth≈0.60 m）。
  - `fill_086` 在线无错误确认 STOP。
  - `chair_009` 仍接近失败（blocked 高 / path 难）；仅部分 stand-off 改善。
- 报告：`reports/mm_objectnav_1000_v1/approach_objectmap_v1/REPORT.md`

## 下一步

- chair_009 类真实碰撞与不可达接近（分任务）。
- ObjectMap 假可靠（橱柜）属原生感知局限，勿再堆边缘启发式。
- **不**自动重启正式 600 / 小物体 400。
