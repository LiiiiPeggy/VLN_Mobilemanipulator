# PROGRESS.md — 当前状态

更新时间：2026-12-05（目标误确认 STOP 门控 v1）

## 已完成

- 碰撞 **`kinematic_collision_v1.2.2`**（轮胎误阻塞）已离线+在线验证；SHA 见历史 `3eeb939`。
- **视觉 STOP 误确认门控**：对齐 ApexNav `EXPL_RESULT` 可靠 SEARCH；explore 仅完整观测；贴边残缺不确认。
  - 离线：`fill_086` 不确认 / 历史 `chair_083` 确认。
  - 在线：`fill_086` 不再错误 `target_confirmed_stop`。
  - 在线 `chair_083`：轨迹未靠近（距离&gt;1.7 m）→ 验证缺口（导航非门控）。
  - 报告：`reports/mm_objectnav_1000_v1/target_confirm_gate_v1/REPORT.md`

## 下一步

- 接近/脱困与真 `base_link` 卡住（分任务）。
- ObjectMap cluster_id 若需更强身份，可经 ROS 暴露（可选）。
- **不**自动重启正式 600 / 小物体 400。
