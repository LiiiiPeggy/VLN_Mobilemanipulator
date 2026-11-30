# PROGRESS.md — 当前状态

更新时间：2026-11-30（优先大物体600；小物体暂缓）  
证据优先于本文；冲突时以代码、`reports/`、`runs/`、容器实测为准。

## 研究目标与阶段

**目标**：RangerBox-CR10（0.7×）MM ObjectNav baseline（`mm_objectnav_1000_v1`）。  
**当前阶段**：修复大物体合法起点 → 六类冒烟/STOP 截图 → 用户确认后正式 large600。  
**工作区**：`/home/ubuntu/locomani/VLN_Mobilemanipulator`（`cursor/habitat-rangercr10-scale070`）。  
**HEAD 基线**：`490f5e8`（其上有未提交的 abort/adapt 改动）。

## 进行中

- **large600 起点适配**：`adapt_mm_large_starts.py` 全量跑（按景批处理；PPO raise z040 arm + `report_initial_penetration` 硬门）。  
  - 日志：`reports/mm_objectnav_1000_v1/large_adapt_full600.log`  
  - 冒烟 12：7/12 合法（原 2 + 邻域 5）。  
- **非法构型立即终止**：`apexnav_real_episode` 在 raise 后若穿透 → `invalid_initial_penetration` abort（不烧全阻预算）。  
- **find_adapted_start**：候选须穿透门通过才算 ok。

## 已暂停 / 暂缓

- 旧批 `mm_large600_20261129_221053`：系统性非法起点已停。  
- **小物体 400**：暂缓（保留离线清单 + 21 habitat_ok + 拒绝统计）。

## 下一步

1. 等 full600 适配结束 → 冻结 `*_large600_adapted(_ok_only).json` 哈希。  
2. 六类冒烟（含 HY1 plant）+ 收集 3–6 个真实 MM-SR 成功 STOP 截图供确认。  
3. 确认后开正式 600（同 formal 配置）。  
4. 汇总 MM-SR / 图表 / commit push。
