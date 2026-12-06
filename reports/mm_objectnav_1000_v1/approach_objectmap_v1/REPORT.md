# 接近效率 + ObjectMap 统一 STOP（approach_objectmap_v1）

日期：2026-12-06  
分支：`cursor/habitat-rangercr10-scale070`  
基线：`ec62c70` → 本轮提交见 Git SHA  
配置：不变（Hybrid C / soft030 / PPO / collision v1.2.2 / cam0.65 / MM-SR mm_v1）  
**未**启正式 600 / 小物体 400。

## 1. 目标接近

### chair_083 为何曾始终 >1.7 m
- 已进入 SEARCH；stand-off 恒为 **1.15 m**（`0.5+0.65`），无 Python 重复叠加。
- 终止根因（confirm-gate 在线）：距 `next_pos` ≈0.25 m 时 stuck-escape 连转 → **`Stuck for too long`**；`ReachConfirmLook` 计数被 SEARCH 重规划重置，长期停在 1/6。
- **非**“轨迹非确定性”搪塞：日志有明确 STUCKING 终止。

### 本轮接近修复
| 改动 | 文件 |
|---|---|
| 近 stand-off + pose_stuck → soft REACH（不限 MOVE） | `exploration_fsm.cpp` |
| STUCKING 近目标 → REACH 而非杀局 | 同上 |
| ReachConfirmLook 预算在同 `next_pos` 上保留 | 同上 + `exploration_data.h` |
| cam-aware 失败后 **native {0.5,0.70,0.85} 回退** | `exploration_manager.cpp` |

### 0.65 m 相机补偿
- 仍只在 C++ `searchObjectPath` 加到径向 stand-off；**未发现多模块重复叠加或符号错误**。
- 0.65 是前向外伸近似，不是任意方向标量；故增加 native 回退，避免 1.15 m 环在窄廊不可达时完全无路径（chair_009）。

### chair_009
- ObjectMap 常可靠，但 `Failed to find object path` 仍多；本轮有少量 1.15 m stand-off 成功（hist 为 0）。
- blocked 109/197（≈55%），path≈15.7 m，与 hist 同量级；**高 blocked 主因仍是真实 `robot_env_collision` + 路径难达**，非轮胎阈值（v1.2.2 保持）。
- min 检测距离仍 ≈3 m；接近效率仅部分改善，未达 STOP。

## 2. ObjectMap ↔ STOP 对齐

### 暴露接口
- Topic：`/object/reliable_target`（`Float32MultiArray`）  
  `[id, fused_conf, obs_n, reliable, avg_x, avg_y, best_label, stamp]`
- `ObjectMap2D::getBestReliableTarget` / `publishReliableTarget`（`isConfidenceObject`）
- 无可靠簇时仍发布 top primary-label 供诊断（`reliable=0`）

### STOP 职责
- ObjectMap：可靠簇 / 融合置信度 / cluster id  
- Python：EE 仍看见该目标 + 距离≤1 m + vis≥0.1% + 2-of-3 + observation_id 去重 + world/cluster 关联  
- **删除**：explore 固定 5% 门控、贴边硬拒识（仅保留边界诊断字段）

### 额外工程修复（非第二套融合）
1. `objectmap_reliable=False` **不得**否掉 `SEARCH_{BEST,OVER_DEPTH,SUSPICIOUS}`（083 在 SUSPICIOUS 下近距可见）。  
2. **无检测帧不写入 2-of-3 窗口**（否则 ok@72 被中间空帧挤掉，ok@78 无法凑满 need=2）。

## 3. 回归结果

| 案例 | 位移 | blocked | min cam depth | ObjectMap reliable 出现 | 在线确认 | STOP | MM-SR | 耗时 |
|---|---|---|---|---|---|---|---|---|
| fill_086（retest） | 5.07 m | 60/126 | 2.06 m | 有（橱柜被原生标可靠） | 否 | planner_stop | false / `no_confirmed_stop` | 234 s |
| chair_083（winfix） | 3.16 m | 46/80 | **0.597 m** | 近距多为 False+SEARCH_SUSPICIOUS | **是@78** | **target_confirmed_stop** | **true** | 176 s |
| chair_009（首批） | 15.73 m | 109/197 | 2.99 m | 有 | 否 | planner_stop | false | 288 s |

对照：
- hist_083：成功，min≈0.76 m，path 7.4 m。  
- gate_083（修接近前）：min 1.74 m，Stuck 杀局。  
- hist fill：错误 `target_confirmed_stop`；本轮在线无错误确认。  
- 离线：fill hist 不确认；083 winfix 确认@78。

**说明**：fill 在线 ObjectMap 可把橱柜标成可靠 chair —— 属原生感知局限；本轮靠距离门与无 SEARCH 时的 unreliable 约束拦住错误 STOP，未加检测阈值/边缘禁令。

## 4. 版本与文件

主要修改：
- `baselines/ApexNav/.../object_map2d.{h,cpp}`
- `baselines/ApexNav/.../exploration_manager.cpp`
- `baselines/ApexNav/.../exploration_fsm.cpp` + `exploration_data.h`
- `adapters/habitat_rangercr10/src/target_confirm.py`
- `adapters/habitat_rangercr10/src/apexnav_real_episode.py`
- 测试 / 列表 / 本报告

删除的启发式：5% explore 确认门、贴边硬拒识逻辑。  
证据根：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/approach_objectmap_v1/`  
成功 083：`.../mm1000_mm_approach_083_winfix_20261206_210614_large_chair_083/`

### 剩余
- chair_009 路径可达性 / 高 blocked 未根治。  
- ObjectMap 假可靠（橱柜）仍可能在近距+SEARCH 下构成风险；需原生负证据/检测质量，非再堆启发式。  
- 正式 600：**不要**自动重启。
