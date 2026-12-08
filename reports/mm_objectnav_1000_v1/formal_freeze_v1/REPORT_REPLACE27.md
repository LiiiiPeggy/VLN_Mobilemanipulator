# formal_freeze_v1 — 27 非法起点补齐 + 正式 600 数据集冻结

日期：2026-12-09  
分支：`cursor/habitat-rangercr10-scale070`  
基线：`cd77c8e` → 本轮交付见文末 Git SHA  
正式清单：`adapters/habitat_rangercr10/evaluation/lists/mm_objectnav_1000_v1_large600_stage416_final.json`  
清单 SHA-256：`fb2861eb21ed58b51b92971a81e6e3cb0419ce8e67eccc312cccb7e29e2d3f81`  
模型：`stage416/model_18000.pt` / `58d468a99a581696e99e3caf02121230148998dfd4bd72ee3f0e3cc2a8883cdc`  
Raise：`ppo_raise_stage416_m18000_z030.json` / `137f99536677575d2b86a25adf776d39d83393ff7c9f0a1de490f4a10be5310d`  
种子：`20261209`（替换采样）

---

## 1. 27 个任务替换结果

保留既有 **573** 合法任务不动。对 `unrepaired_27.csv` 仅在同场景、同楼层、同类别下替换起点（保留 Episode ID / object_id / 类别）。

| 来源 | 数量 |
|---|---:|
| ObjectNav 候选池 | 5 |
| navmesh（>2 m，绕合法 peer） | 18 |
| 同楼层随机 navmesh | 1 |
| 合法 peer 邻域 | 3 |
| **合计替换** | **27** |
| 仍失败 / 需跨场景 | **0** |

明细：`replace_27_final.csv`、`replace_27_merged.json`。

---

## 2. 最终 600 合法性

| 项 | 值 |
|---|---|
| Episode 唯一 ID | 600 |
| 六类 ×100 | 是 |
| `ok_stage416_z030` | 573 |
| `ok_stage416_z030_replaced` | 27 |
| 非法 / 缺失 spawn | **0** |
| FORCE_SPAWN 均 `ok` 且无穿透 | 是 |
| 场景相对历史 final 的计数差 | **无变化**（未跨场景） |

573 复用既有 stage416 证据；27 仅做初始化碰撞门控（v1.2.2 + raise z030）。

---

## 3. 距离与分布

欧氏目标距离（goals_by_category.position，离线）：

| 集合 | n | mean | p50 | p10–p90 |
|---|---:|---:|---:|---|
| 最终全 600 | 600 | 7.00 m | 6.44 m | 2.77–11.88 |
| 27 替换前 | 27 | 6.29 m | 5.96 m | 2.24–12.68 |
| 27 替换后 | 27 | 5.81 m | 4.71 m | 3.07–8.11 |

替换位移 offset：mean 5.69 m，p50 4.56 m（相对原非法起点；**未**宣称与 ≤2 m 方案同等难度）。  
类别分布不变；场景计数相对历史 large600_final **无增减**；楼层保持各任务原 floor band。  
可计算 geodesic 的替换已写入 `geodesic_to_goal_after`（见 merged JSON）。GT 仅离线使用。

---

## 4. bed_007 错误 STOP 原因

证据：`…/formal_freeze_v1/mm1000_formal_freeze_bed_007_20261208_212843/evidence/`

| 项 | 结果 |
|---|---|
| 在线检测 | `bed` conf≈0.49；bbox 贴边 |
| SAM mask | 大面积楼梯踏步（可见比≈20.6%） |
| 在线 median depth | ≈0.99 m → 通过 ≤1.0 m |
| ObjectMap reliable | `null`；门控走 `apexnav_reliable_search_fallback` |
| 2-of-3 | 窗口内 2 次 ok → `target_confirmed_stop` @89 |
| GT stop 帧 | `observation_ok=false`，`n_visible_instances=0`（无 bed） |
| RGB 证据 | 楼梯被标成 bed（视觉误检） |

**归类：原生检测/感知误检（楼梯→bed），非评估同步 Bug，非 ObjectMap 实现错误。**  
mm_v1 正确给出 `wrong_or_invalid_observation_at_stop`。未改检测阈值，未为 bed_007 加特例。

---

## 5. 已知算法/平台局限（冻结，不再改导航）

- chair_083：接近/Hybrid 路径非确定性 + 确认距离门，MM 未恢复。  
- chair_009：窄廊底盘 blocked（平台几何）。  
- ApexNav 漏检 / ObjectMap unreliable / NO_FRONTIER：如实计失败。  
- 视觉假阳性（本 bed_007）：MM-SR 用 GT 卡死错误确认。

导航栈保持：原生 ApexNav + Hybrid C + 原生 XY stuck + NearObjectStuck 1.125 m + stage416 z030 + cam0.52 + v1.2.2 + inf020_soft030 + 400 步 + ObjectMap 三态 + 2-of-3 + mm_v1。

---

## 6–8. 冻结指针

| 项 | 值 |
|---|---|
| 正式清单 | `…/mm_objectnav_1000_v1_large600_stage416_final.json` |
| 清单 SHA-256 | `ea67f849…ddbc9` |
| 正式 env | `run_mm_formal_defaults.env`（`EPISODE_LIST` 已指向该清单） |
| 批入口 | `run_mm_objectnav_batch.sh` |
| 模型 SHA-256 | `58d468a9…3cdc` |
| Git | **`5e0c026`**（清单 meta 记录 commit 见后续 SHA 记录提交） |

---

## 9. 是否满足正式 600 启动条件？

**是（配置与任务侧）。** 600/600 初始化合法；正式配置/入口/模型已钉死；导航算法本轮未改。  
**不**自动启动；待用户确认。小物体 400 仍暂缓。

---

## 10. 启动与断点续跑

```bash
# 持仿真锁后（AGENTS.md）
source adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env
# 确认 EPISODE_LIST → stage416_final.json；SAVE_DEMO/STEP=0；STOP_EVIDENCE=1
BATCH_ID=mm_large600_stage416_$(date +%Y%m%d_%H%M%S) \
  bash adapters/habitat_rangercr10/evaluation/scripts/run_mm_objectnav_batch.sh

# 断点续跑：同一 OUT_DIR/progress.json + 相同 EPISODE_LIST/BATCH 配置；
# 脚本按 progress 跳过已完成；勿改清单或模型哈希。
```

非法初始化 → `mm_success=None` / 单独分桶；证据缺失 ≠ 正常导航失败；**不**静默改分母。
