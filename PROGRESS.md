# PROGRESS.md — 当前状态

更新时间：2026-12-04（正式 v3 已停；Hybrid 过度接管诊断与收紧）

## 已完成

- 正式批 `mm_large600_budget400_v3_20261204_021534` **已安全停止**（299/600，`sofa_fill_098` 断点；锁已释放；不自动重启）。
- 诊断：`reports/mm_objectnav_1000_v1/budget400_v3_DIAG_20261204/DIAGNOSTIC_REPORT.md`
  - MM-SR **13/299≈4.35%**；非法初始 76；Hybrid explore 接管 ~38.5%。
  - 主因：无法接近 / 非法 spawn / 未发现目标；确认 STOP 假阳性偏多。
- 最小修复：Hybrid **不再**因 `path_behind` 单独接管；streak 阈值提高；与原生同动作则不覆盖。

## 进行中

- 固定 6–8 案例回归验证（不启动 600）。
- 非法 spawn / 错误确认仍为后续项。

## 下一步

- 验证 Hybrid 收紧后 blocked/位移是否改善。
- 确认导航基本恢复后再安排正式实验。
- 小物体 400 暂缓。
