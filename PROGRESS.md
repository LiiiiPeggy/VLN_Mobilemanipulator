# PROGRESS.md — 当前状态

更新时间：2026-12-13（地图/接近/效率修复 + verify5 在线中）

## 当前运行

- **正式 600**：仍暂停于 `progress=259`（`mm_large600_stage416_20261209_130953`）；**不** resume
- **诊断回归**：`BATCH_ID=mm_diagnose_verify5_map_20261213`（5 ep）
  - OUT：`.../diagnose_verify5_map_20261213`
  - 日志：`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/verify5_map_host.log`
  - 改动：LOS cam-aware 接近、`MAP_SYNC_WAIT_S=0.05`、plant GT 别名

## 本轮结论（详见 REPORT_MAP_APPROACH_SPEED.md）

- 离线重评：MM 17→**19**/259；plant 评价可挽回 2；多数 nogt 实为 STOP 帧无 goal id
- 首帧 UNKNOWN：常见但 F0 可规划，**非**主失败驱动
- 接近：去掉各向同性 `d+offset`，改 LOS + 原生环距
- 效率：0.28s/步 → 默认 0.05s

## 下一步

- 等 verify5 结束写定量前后对比
- 用户确认前**不**开新正式 600；small400 仍暂缓
