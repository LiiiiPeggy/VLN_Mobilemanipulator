# PROGRESS.md — 当前状态

更新时间：2026-12-10（方案 A：正式 600 已暂停并完成首轮诊断修复）

## 当前运行

- **正式 600 已暂停**（方案 A）
  - `BATCH_ID=mm_large600_stage416_20261209_130953`
  - Freeze Git：`89420df`
  - `progress.n_completed=259`（最后完成 `large_toilet_030`）
  - OUT：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/formal600_stage416_20261209_130953`
  - 报告：`reports/mm_objectnav_1000_v1/formal600_stage416_v1/` + 诊断 `formal600_diagnose_20261210/REPORT.md`
  - 仿真锁：**已释放**；`large_toilet_064` 抢跑已 ABORT，未写入 progress

## 诊断分支

- 工作分支：`cursor/mm-formal600-diagnose-20261210`（自 `89420df`）
- 已修：
  1. STOP pending fallback 仅允许 `SEARCH_BEST`（禁止 SUSPICIOUS/OVER_DEPTH 旁路）
  2. 缺 GT semantic ID → `mm_success=None`；goal `object_id` 参与 ID 收集
- 单元测试：`test_target_confirm_gates.py` 通过
- **不** resume 旧 600；行为变更后需新批次

## 下一步

- 按 `formal600_diagnose_20261210/verify_list.json` 跑最多 6 ep 在线回归
- 继续排查底盘 UNKNOWN / 高 blocked / 速度（每步 0.28s sleep）
- 小物体 400：**继续暂缓**
- 新正式实验须用户确认后再开
