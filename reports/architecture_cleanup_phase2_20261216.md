# 架构清理收口（phase2，2026-12-16）

## 旧队列停止

- 核实 PID `2575129`：`bash …/budget_ab150/queue_after_formal.sh`，自 2026-11-17 启动，子进程为 tee + `sleep 60`，持续等待已退役 `formalgimbal`。
- `SIGTERM` 停止主进程及专属子进程；感知/ROS/`exploration_node` 未动。
- 仿真锁：`LOCK_FREE`。
- 删除临时：`queue_pid.txt`、`queue_nohup.out`、`queue_outer.log`（内容仅为 waiting 刷屏，与 outer 完全相同，无独有实验记录）。保留 `queue_after_formal.sh` / `run_diag.sh` 作历史脚本。

## A/B 规划

| 原功能 | 处理 |
|--------|------|
| Scheme A | 实质为「关闭 reverse」；无独立算法 | 入口移除；正式仅 C |
| Scheme B | `scheme_b_*` 路径引导倒车覆盖 | **删除** `scheme_b_should_reverse` / `scheme_b_decide` 及 episode 分支 |
| Scheme C | PPO Hybrid A* lattice | **保留** |

正式 `REVERSE_PLANNING_MODE=C` 行为不变。

## gimbal recovery

| 原功能 | 处理 |
|--------|------|
| blocked≥3 时 `gimbal_look_down` | **删除**（legacy/v2 两条） |
| opposite_turn / forced_forward / forced_turn | **保留**（正式 `legacy_arm_look` 实际走这些） |
| `apply_gimbal_look` / `fixed_base_gimbal` | **保留**（tabletop 对照与 LOOK 旧相机模式；非正式默认） |

正式路径 LOOK=`ppo_ee_rpy`，删除 gimbal recovery **不改变**正式导航。

## 历史 overlay

| 删除 | 保留 |
|------|------|
| `overlay.yaml`、`legacy018`、`mid030`、`halfwidth`、`halfwidth_softcost`、`inf020_soft010` | `inf020_soft030` |
| runner 多档 case | 仅允许 `INFLATION_PROFILE=inf020_soft030`（否则 exit 2） |

## 仍需保留的公共依赖

- Hybrid C：`scheme_c_decide`、OnlineOccMap、reverse/escape/native fallback、pending hybrid
- 原生 ApexNav 安全动作评价 / STOP handshake
- PPO EE LOOK + blocked 非 gimbal recovery
- `camera_modes.apply_gimbal_look`（tabletop）
- 六 baseline 与正式 `run_mm_formal_defaults.env`

## 代码量

| 文件 | 清理前 | 清理后 |
|------|--------|--------|
| `reverse_planning.py` | 1469 | 1346（−123） |
| `apexnav_real_episode.py` | 3416 | 3391（−25） |
| tracked 文件 | 6786 | 见 commit（−6 overlay） |

## 正式运行链路

不变：`vln-rangercr10-integrate` → `run_mm_formal_defaults.env` → `run_apexnav_real_episode.sh` / batch → stage416 z030 + soft030 + Hybrid C + mm_v1。

## 未再清理

- 剩余未跟踪实验产物（≈482）保留。
- 不改机器人尺寸、导航算法；不启仿真。

## Git

见 `develop` tip（本报告提交后 `git rev-parse HEAD`）。

最终 tip：`484662869fc57e9f09a03997689e0ceae836232b`。
