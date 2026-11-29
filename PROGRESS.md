# PROGRESS.md — 当前状态

更新时间：2026-11-29（正式版冻结推送；large600 运行中；小物体离线起点构建中）  
证据优先于本文；冲突时以代码、`reports/`、`runs/`、容器实测为准。

## 研究目标与阶段

**目标**：六套 VLN/ObjectNav baseline 可复现评测 → RangerBox-CR10（0.7×）移动机械臂 ObjectNav baseline。  
**当前阶段**：正式套件 **`mm_objectnav_1000_v1`**（MM-SR + 视觉确认 STOP + C/soft030）。  
**唯一工作区**：`/home/ubuntu/locomani/VLN_Mobilemanipulator`（分支 `cursor/habitat-rangercr10-scale070`）。  
**容器**：`vln-rangercr10-integrate`；规划器 `/workspace/ApexNav/devel`（mtime 22:02，早于 batch 22:10）。

## 已完成（本轮）

- 正式配置源：`scripts/run_mm_formal_defaults.env`（C + inf020_soft030 + PPO + 500/474）。
- MM 评估核：`observation_metrics.py` / `target_confirm.py` / `mm_evaluator.py`；单测 10/10。
- 在线 STOP：预测 Mask+Depth 2/3；相机偏置 0.65 m；`SAVE_DEMO_FRAMES=0` 生效。
- **Git 冻结**：见 `reports/mm_objectnav_1000_v1/freeze_manifest.json` + `VERSION_DISCLOSURE.md`。  
  **披露**：batch 启动时工作树相对 `3170546` 仍脏；**不能**宣称整个 600 轮对应单一 preexisting SHA。exploration_node 在启动前已编好；启动后禁改共享导航代码。
- 哈希钉扎：large600 list `63f130fb…`；formal env `b4fff67b…`；PPO `94ffb7af…7ce5`；raise json `68d49848…`。

## 正式跑（进行中）

- **大物体 600**：`BATCH_ID=mm_large600_20261129_221053`（不中断、不改参）。  
  - OUT：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1`  
  - `large_chair_000`：预算 500/474 生效；`metric_version=mm_v1`；`mm_success=false`（`no_confirmed_stop`）；`online_target_confirmed=false`；demo/third 帧数=0；`spawn_status=invalid_initial_penetration`，`sum_moved_m=0`，`termination=planner_action_timeout`（malloc abort rc134）。**单集 spawn 非法，尚未判定为全批系统性错误**——继续观察后续 episode。  
  - 已进入 `large_chair_001`（同配置 CLI）。
- **小物体 400（离线）**：`build_mm_small_starts_offline.py` 已填满 400 个 ObjectNav 起点（`start_position` 无 null）；**尚未** Habitat 合法化 → `gap_vs_400_legal=400`。  
  - small400 SHA `8c3cd9d9…13e6ae`；统一清单（含离线填）`3ddc4a98…fed984f`；large600 哈希未变。  
  - 统计：`reports/mm_objectnav_1000_v1/small_starts_offline_summary.json`（cup 7 景/12 实例 max18；remote 6/12 max15）。  
  - Habitat 验证脚本：`validate_mm_small_starts_habitat.py`（持锁则拒绝启动）。

## 阻塞 / 缺口

1. 小物体：Habitat 验证（构型合法、首帧不可见、可达观察位）排队等锁；**合法任务数仍为 0/400**。  
2. cup/remote 实例稀少 → 多起点相关；见 summary。  
3. host `/` 盘 95%（D 盘 38%）；GPU ~10 GiB。

## 下一步（最多 5）

1. 继续监控 large600（尤其 spawn 合法率）；系统性错误再暂停。  
2. 锁空闲后跑 Habitat 验证；不足 400 则报告缺口不降标。  
3. 每类 1 冒烟 → 冻结 small+1000 哈希。  
4. 正式小物体 400（同配置）。  
5. 汇总 MM-SR。
