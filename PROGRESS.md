# PROGRESS.md — 当前状态

更新时间：2026-12-05（chair_001 轮胎误阻塞 v1.2.2 在线验证通过）

## 已完成

- 正式批 `mm_large600_budget400_v3_20261204_021534` **已停**（299/600）；锁释放；不自动重启。
- Hybrid 收紧（去掉 path_behind 单独触发）已合入；diag8 已跑。
- **`kinematic_collision_v1.2.2`**：`SUPPORT_MAX_PENETRATION_M=0.06`(+1mm eps)。
  - 离线：历史 chair_001 **89/97** 假 blocked 复现可救。
  - 在线单轮：位移 0.28→**4.90 m**；轮胎–地板误 `robot_env` **89→0**；`base_link`/臂仍拒。
  - 报告：`reports/mm_objectnav_1000_v1/wheel_support_v122_offline/REPORT.md`

## 进行中 / 下一步

- 轮胎 bug **已闭环**；可进入后续导航问题（接近效率、真 base 卡住、错误确认等），**分任务**处理。
- **不**重启正式 600，直至明确批准。
- 小物体 400 暂缓。
