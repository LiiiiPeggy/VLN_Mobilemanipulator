# Hybrid A* 阻塞对齐 + ObjectMap STOP 三态（hybrid_block_objectmap_v1）

日期：2026-12-07  
分支：`cursor/habitat-rangercr10-scale070`  
基线 HEAD：`4e1a64b` → 本轮提交见文末 Git SHA  
配置：Hybrid C / soft030 / PPO / `kinematic_collision_v1.2.2` / cam0.65 / MM-SR `mm_v1`  
**未**启正式 600 / 小物体 400。

证据根：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/hybrid_block_objectmap_v1/`  
正式三案例批次：`mm_hybrid_block_om_v1e_20261207_233007`

---

## 1. 真实根因

### chair_009 主要 blocked 来源（修前 `approach_objectmap_v1`）

| 碰撞类型（`robot_env_links` 计数） | 次数 | 占比（相对 link 命中） |
|---|---:|---:|
| gripper | 85 | 46% |
| camera (d455) | 66 | 36% |
| base_link | 28 | 15% |
| wheel 真实侧碰 | 5 | 3% |
| 地面支撑误判 | 0 | 0% |
| 其他 | 1 | &lt;1% |

按动作（blocked/truncated）：`MOVE_BACKWARD` 45、`TURN_R` 26、`TURN_L` 25、`MOVE_FORWARD` 13。

阶段画像：
- Hybrid 接管 **75/197（38%）**；其中 **45** 次「Hybrid 判可走 → 执行层 Habitat 拒动」（`map_clear_exec_block`）。
- ObjectMap 多次 `reliable=True`，但最近检测仍 ≈**2.99 m**，无 ≤1 m 有效观察。
- 主因是 **末端/相机外伸与底盘真实碰撞** + **规划足迹偏底盘、缺扫掠**，不是轮胎地面误阻塞，也不是单纯 A* 无路径。

### Hybrid A* ↔ 执行碰撞不一致

| 问题 | 结论 |
|---|---|
| 规划足迹偏底盘 | 是：未覆盖外伸 tip；本轮加入 tip 半长补偿 + 中间位姿扫掠 |
| 重复硬膨胀叠加 | **未发现** 0.20 m 被二次叠加；保留原膨胀参数 |
| 动作扫掠缺失 | 是：曾只检终点；现对 MOVE/BACK/TURN 用 primitive 中间位姿 `footprint_sweep_clear_hab` |
| 过期队列 / 重复脱困 | 是：blocked 后仍按完整 primitive 前进；soft_align@streak0 诱发进退振荡 |
| 修后 mismatch | chair_009：`map_clear_exec_block` **45→2**；Hybrid 接管率 **38%→3.6%** |

### ObjectMap / 2-of-3

- 旧补丁「SEARCH 下 reliable=false 一票否决无效」根因是把 **pending（未就绪）** 与 **explicit false** 混成二元 0。
- C++ 现发 `reliable_flag ∈ {1, -1, 0}` → Python `True / None / False`；**explicit False 不再被 SEARCH 绕过**；仅 `None` 在 SEARCH_* 可回退。
- 「空检测不进窗」导致跨时空累计；现改为：正常空检测进窗为负证据；近 ok 后短 grace；重复 `observation_id` / 无效感知不进窗；TTL 淘汰陈旧 ok。

---

## 2. 实际修改

| 文件 | 修复 |
|---|---|
| `reverse_planning.py` | tip footprint；`footprint_sweep_clear_hab`；failed-motion 短记忆；blocked 清 pending；soft_align 预算化；倒车失败不吞预算；opposite-turn 脱困 |
| `apexnav_real_episode.py` | `update_after_exec` 用真实位姿；可靠旗三态解析；近 ok 后最多 2 次 FORWARD→LOOK settle（凑 2-of-3） |
| `target_confirm.py` | 三态 gate；空检测入窗 + grace；TTL；duplicate/invalid 不计数 |
| `object_map2d.cpp` | `reliable_flag` 1/-1/0 |
| 测试 | `test_reverse_planning_fixes.py`；扩展 `test_target_confirm_gates.py`（16/16 通过） |

删除/收敛：streak0 无条件 soft_align；SEARCH 永久绕过 unreliable；无限期空窗保留。  
保留：ApexNav 高层；Hybrid C；v1.2.2；inf0.20/soft0.30；cam-aware→native 回退；同目标 LOOK 预算；mm_v1。

---

## 3. 回归结果（v1e）

| 案例 | 路径 | blocked | Hybrid接管 | 最近检测 | 确认 | MM-SR | 耗时 |
|---|---:|---:|---:|---:|---|---|---:|
| fill_086 | 4.18 m | 82/121（67.8%） | 2.5% | 2.48 m | 否 | false | 375 s |
| chair_083 | 3.55 m | 56/89（62.9%） | 4.5% | **0.75 m** | **是@87**（settle LOOK） | **true** | 270 s |
| chair_009 | 5.49 m | 125/168（74.4%） | 3.6% | 2.95 m | 否 | false | 502 s |

对照（修前）：

| 案例 | 路径 | blocked | Hybrid | map_clear→exec拒 | min_d | MM-SR |
|---|---:|---:|---:|---:|---:|---|
| fill_086 retest | 5.07 m | 60/126 | 7.9% | 0 | 2.06 m | false |
| chair_083 winfix | 3.16 m | 46/80 | 12.5% | 7 | 0.60 m | true |
| chair_009 | 15.7 m | 109/197 | **38%** | **45** | 2.99 m | false |

### 碰撞 link 分类（修前 → v1e）

**chair_009**

| 类型 | 修前 | v1e |
|---|---:|---:|
| gripper | 85 | 79 |
| camera | 66 | 9 |
| base_link | 28 | 76 |
| wheel | 5 | 7 |
| 动作主因 | BACKWARD 主导 | FORWARD/TURN 主导（倒车循环↓） |

**chair_083（成功）**：仍以 `base_link` + 原地 TURN 为主（构型贴障转向），无新类别爆炸。

**耗时**：009 约 1.46→2.99 s/step（扫掠+拒动记忆）；083 成功轮 3.0 s/step（可接受，未做六类冒烟）。

### chair_009 接近是否改善

- Hybrid 误接管与「清图拒动」显著下降；倒车振荡收敛。
- **未**进入 1 m；min_d 仍 ≈2.95 m。失败转为更早的 planner_stop + 原生 FORWARD 真实碰撞，属剩余路径可达性问题，非本轮再堆新规划器范围。

---

## 4. STOP 对齐

| 项 | 状态 |
|---|---|
| SEARCH 是否仍绕过 **explicit** `reliable=false` | **否**（单测 `test_explicit_unreliable_not_bypassed_by_search`；近距 synth：`search_explicit_false`→不确认） |
| pending (`None` / flag=-1) | SEARCH_* 可回退；EXPLORATION 不可 |
| 消息同步 | 三态旗写入 `/object/reliable_target[3]`；Python 区分 True/None/False |
| 2-of-3 时效 | 空检测入窗；grace 仅保护近 ok 后短暂漏检；TTL；duplicate 不计；实例切换不继承 |
| fill_086 近距历史误检 | 离线 hist：`would_confirm=false`（多为 `objectmap_not_reliable`）。**缺口**：若原生 ObjectMap 在近距给 `reliable=True`，几何满足时仍可能 STOP（`explore_reliable_native_limit`）——记为 ApexNav 感知局限，未加橱柜特判 |
| 在线 fill_086 | 无错误确认 STOP（min_d 2.48 m，未达 1 m 门） |

083 成功证据：ok@86 → settle `TURN_DOWN`@87 → `n_ok_in_window=2` → `target_confirmed_stop`；`objectmap_reliable=null`（pending）+ SEARCH，符合三态设计。

---

## 5. 版本

- Git SHA：`c539c56`（功能提交 `b488df4`）。  
- 报告：`reports/mm_objectnav_1000_v1/hybrid_block_objectmap_v1/REPORT.md`  
- Demo（2fps，`*.mp4` 不进 Git；D 盘 runs）：
  - `.../hybrid_block_objectmap_v1/demo_v1e_large_chair_009_2fps.mp4`
  - `.../hybrid_block_objectmap_v1/demo_v1e_large_chair_083_2fps.mp4`
  - 修前 009 逐帧 demo 目录仅有 `last_compose.png`，无完整帧序列可对照编码。
- 单元测试：16/16。  
- **剩余**：chair_009 窄廊真实外伸碰撞导致无法逼近至 1 m；ObjectMap 假可靠仍可能在近距几何满足时触发 STOP。  
- **不**自动启动正式 600 / 小物体 400。
