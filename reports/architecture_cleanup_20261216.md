# 架构收敛报告（2026-12-16）

本轮只做工程清理：不改底盘尺寸、不改导航算法、不启动正式实验。

## 1. Git 分支

| 阶段 | 分支 |
|------|------|
| 清理前（本地/远端） | `main`、`cursor/habitat-rangercr10-scale070`、`cursor/mm-formal600-diagnose-20261210` |
| 清理后目标 | `main`（稳定基线）、`develop`（唯一开发） |

- 诊断相对 scale070 独有 6 个提交（`5d7410a`…`ae665a6`），全部合入。
- 归档 tag：`archive/mm-formal600-diagnose-20261210` → `ae665a6`（诊断阶段终点，清理提交之前）。
- 不覆盖 `main`；无 force-delete 掩盖未合并提交。
- 改名前检查：远端默认分支仍为 `main`；无仓库级 CI；无其他 worktree；无分支保护工具链（`gh` 未装）阻断。

## 2. 删除的退役入口

| 路径 | 理由 |
|------|------|
| `adapters/.../scripts/run_integrate_defaults.env` | 仍默认 9999/z040/cam0.65/500，与正式冲突 |
| `run_apexnav_real_episode_agentA/B.sh` | 并列 clone 退役运行入口 |
| `docker-compose.agentA_navinf.yml` | 同上 |
| `docker-compose.agentB_nofrontier.yml` | 同上 |
| `run_nofrontier_look_paired_agentB.sh` / `run_phase0b_postfix_held_lock.sh` / `check_agentB_mount_safety.sh` | 仅服务 agentB |

## 3. 删除的诊断 / 退役测试脚本

一次性 hy1 几何/门控脚本、frontier/top5/scale070 对照批跑、startup_prior e2e、exec_collision（gimbal）批跑、`run_ppo_reverse_validation.sh`（9999）、`run_ppo_stage410d_mujoco.sh`。

历史证据仍在 `reports/` 与 Git；不建 archive 目录搬代码。

## 4. 保留

- 六 baseline：`VLFM` / `ApexNav` / `MSGNav` / `APRR` / `SG-Nav` / `UniGoal`
- 正式链路脚本、`run_mm_formal_defaults.env`、PPO host bundle、通用 test/verify、demo/render、膨胀 overlay 多档文件、evaluation lists、Hybrid C / LOOK / reverse / escape 运行时逻辑
- D 盘权重与实验大数据（未物理删除）

## 5. 配置收敛

- 唯一正式默认：`run_mm_formal_defaults.env`（补 `MAP_SYNC_WAIT_S=0.05`）
- `run_apexnav_real_episode.sh` 未 source 时的 fallback 对齐 formal：`integrate` 容器、`legacy_arm_look`、400/374、stage416 bundles、ROS 11316
- `host_sim_lock.sh` 默认 `LOCK_OWNER=integrate`
- 禁止静默回退 9999/z040

## 6. 正式唯一运行链路

`vln-rangercr10-integrate` → `run_mm_formal_defaults.env` → `run_apexnav_real_episode.sh` / `run_mm_objectnav_batch.sh` → stage416 z030 + soft030 + Hybrid C + mm_v1

## 7. 剩余未删模块（有意保留）

| 模块 | 原因 |
|------|------|
| `reverse_planning` A/B 分支代码 | Hybrid C 同文件；A/B 仅显式复现 |
| gimbal LOOK 运行时路径 | blocked recovery / 历史对照仍可能走到；无独立入口 |
| overlay legacy018/soft010/… | 复现配置，非第二套默认 |
| `frontier_inflation_diag.py` 等 src diag | 无独立 runner 后作库内参考；未证明无引用 |
| kinematic demo 脚本 | README 演示；非正式评测入口 |

## 8. 最小验证与文件统计

| 检查 | 结果 |
|------|------|
| `bash -n` 正式 runner / lock / batch | OK |
| `source run_mm_formal_defaults.env` 关键键参数 | OK（integrate / stage416 / z030 / soft030 / C / mm_v1 / 400·374 / cam0.52 / MAP_SYNC 0.05） |
| `model_18000.pt` SHA-256 前缀 | `58d468a9…3cdc` |
| stage416 look/chassis/raise 资产 | 存在于 D 盘 |
| `docker compose …integrate.yml config` | OK |
| 六 baseline 目录 | 均在 |
| 退役入口路径 | 已不存在 |
| `py_compile` reverse_planning + sample test | OK |

| 统计 | 数值 |
|------|------|
| 清理前 tracked 文件 | 6811 |
| 清理后 tracked 文件 | 6785（−26） |
| 本轮增删行 | 见 cleanup commit `git show --stat` |

最终分支：`develop`（由 `cursor/habitat-rangercr10-scale070` 更名）；归档 tag `archive/mm-formal600-diagnose-20261210` → `ae665a6`。
清理主体 commit：`0f68f38`（+219 / −5792 行，36 files）。`develop` tip 以 `origin/develop` 为准（报告回填链 `0f67204`→`9c910ef`）。
