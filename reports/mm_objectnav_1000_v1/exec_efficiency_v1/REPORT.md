# Exec efficiency v1 — ApexNav 运动适配最终验证

日期：2026-12-08  
基线：stage416 `model_18000` + z030（`compact_ppo_stage416_v1`）  
主 batch：`mm_exec_eff_3epe_20261208_052905`；smoke12：`mm_exec_eff_smoke12_20261208_061539`

## 1. 新权重已改善的问题（复用 compact，未再改 PPO）

- 夹爪/相机碰撞大降；TCP_xy −18%；cam offset 0.52。
- chair_083 在 z030 上已能 MM 成功；本轮修复后 **3epe 再次 MM 成功**。
- chair_009 blocked% 相对 model9999：74.4→48.8（构型收益）；本轮执行修复后保持 48.8。

## 2. FORWARD/TURN 重复碰撞 — 根因

| 现象 | 根因 |
|---|---|
| fill_086 贴墙连拒 FORWARD，Hybrid 几乎不触发 | `blocked_turn_streak` **只计 TURN** |
| streak≥3 后 Hybrid 返回 empty，随后永久锁死 | `n_recovery_oscillation≥3` 禁止再 `seed_reverse_escape` |
| 截断前进被当成进展 | 弱 truncated 清零 streak |

## 3. Hybrid 是否过保守

- 接管率低 ≠ 好：fill_086 需要脱困时未触发 / 触发后被震荡锁死。
- 过激解锁（3epa/b/c）又导致 chair_083 上 Hybrid 空搜×300、opposite_turn×60，丢失 MM。
- **最终策略**：仅对 **FORWARD 零位移满拒** 计入 streak；保留 turn 逻辑；opposite_turn 限流≤3；Hybrid 在倒车预算耗尽且空搜后 **冻结至底盘有进展**。

## 4. 代码修改

| 文件 | 变更 |
|---|---|
| `apexnav_real_episode.py` | FORWARD 满拒计入 streak；TURN 逻辑保持；有进展的 truncate 仍可清 streak |
| `reverse_planning.py` | opposite_turn 限流；`hybrid_dead_until_move`；`all_actions_blocked_at_start` 原因名 |

未改：碰撞阈值、膨胀、mm_v1、ObjectMap、PPO/primitive。

## 5. 扫掠耗时

Hybrid `planning_time_s` ≈ **1–2 ms**，expansions≈1。  
单步墙钟 ≈2.5–3.4 s → 主因感知/ROS/VLM。  
**未**加扫掠缓存（无收益）。

## 6. chair_009 对比（model9999 → z030 → 3epe）

| 指标 | hybrid9999 | z030 | **3epe** |
|---|---:|---:|---:|
| cam/夹爪外伸 | 高 | 紧凑 | 同 z030 |
| blocked% | 74.4 | 48.8 | **48.8** |
| Hybrid 接管% | 3.6 | 2.4 | **2.4** |
| gripper / camera / base | 79/9/83 | 1/2/60 | （构型同 z030） |
| min_d | 1.56 | 1.74 | ~1.7 |
| MM | F | F | F |
| s/step | 2.99 | 2.69 | **2.68** |

## 7. chair_083 正向回归

| 版本 | MM | blocked% | hyb_ov% | 备注 |
|---|---|---:|---:|---|
| z030 | **T** | 62.1 | 3.7 | 对照 |
| 3epe | **T** | 61.7 | 3.8 | 观测/确认正常 |

中间过激版本曾 `observed_but_no_stop`；已用限流+冻结收回。

## 8. fill_086（执行修复收益）

| 版本 | steps | blocked% | same_after_block | hyb_ov | MM |
|---|---:|---:|---:|---:|---|
| z030 | 400 | 87.8 | 45% | 4 | F |
| **3epe** | 109 | **55.0** | **27%** | 6 | F |

## 9. smoke12（六类×2，`mm_large_smoke12_supplement_adapted`）

| 项 | 值 |
|---|---|
| n | 12（2 个 0-step `target_not_found`） |
| MM | **1/12**（`large_bed_005`） |
| obs / SEARCH（有步数） | 见 `smoke12_summary.json` |
| 主失败桶 | unconfirmed_planner_stop×5，observed_but_no_stop×2，budget_exhausted×2 |
| 系统性问题 | 未见轮地假阻塞；无 Hybrid 空搜风暴；仍有接近/确认与个别 spawn 早停 |

**12 轮 MM-SR 不可外推 600 轮。**

## 10. 正式实验条件

| 项 | 判断 |
|---|---|
| 紧凑 PPO + primitive | 就绪 |
| 重复拒动 / Hybrid 锁死 | 已缓解（fill 证据） |
| chair_083 成功能力 | 3epe 通过 |
| chair_009 窄廊 STOP | 仍未解决（底盘包络） |
| 正式 600 | **不自动启动**；可开，但预期 MM-SR 仍低 |
| 小物体 400 | 继续暂缓 |

## 11. Git / 模型 / 路径

| 项 | 值 |
|---|---|
| Git SHA |  |
| Git SHA | `fcaf1cc923144a3a91091a6bb7ee558bf5265292` |
| 模型 SHA-256 | `58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc` |
| 配置 | `run_mm_formal_defaults.env`（stage416 z030, cam0.52） |
| 报告 | `reports/mm_objectnav_1000_v1/exec_efficiency_v1/` |
| Demo | `demo/chair_009_3epe_demo_2fps.mp4`，`demo/chair_083_3epe_demo_2fps.mp4` |
| 证据 | `case_compare_3epe.json`，`smoke12_summary.json` |
