# 代表性成功/失败 Demo 与主要失败瓶颈

冻结版本：`76d3fd8`  
Demo 重跑批次：`mm_diagnose_repdemos_20261213`（`SAVE_DEMO_FRAMES=1`）  
对照批次：`mm_diagnose_fix30_pair_20261213`  
索引：`representative_demos/demo_manifest.json`  
媒体根目录（不进 Git）：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/`

**约束遵守**：未改导航/膨胀/PPO/碰撞阈值/成功标准；未扩展机械臂主动朝向；未缩放机器人；未开新 600。

**重跑说明**：最多 10 轮完整重跑。`large_chair_076`（fix30 成功→重跑失败）与 `large_chair_fill_087`（fix30 错误 STOP→重跑成功）结果不一致，**已如实记录，未反复重跑**。成功过程以 fix30 STOP 证据 + 稳定成功 `sofa_fill_089` 视频为主。

---

## 一键打开视频

1. [Demo 01 · large_chair_076](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_01_success/demo.mp4)
2. [Demo 02 · large_sofa_fill_089](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_02_success/demo.mp4)
3. [Demo 03 · large_toilet_059](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_03_blocked/demo.mp4)
4. [Demo 04 · large_bed_076](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_04_turn_blocked/demo.mp4)
5. [Demo 05 · large_chair_fill_087](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_05_approach/demo.mp4)
6. [Demo 06 · large_chair_052](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_06_execution/demo.mp4)
7. [Demo 07 · large_sofa_088](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_07_exploration/demo.mp4)
8. [Demo 08 · large_bed_002](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_08_false_positive/demo.mp4)
9. [Demo 09 · large_chair_066](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_09_observed_no_success/demo.mp4)
10. [Demo 10 · large_plant_fill_099](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_10_observed_no_success/demo.mp4)

媒体根目录：[representative_demos_20261213](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/)

## Demo 索引

| Demo | Episode ID | 类别 | fix30 | 重跑视频 | 主要瓶颈 | 关键 Step | 视频 |
|---|---|---|---|---|---|---|---|
| 01 | large_chair_076 | chair | MM✓ | 分歧失败 | 感知/确认不稳定 | fix30 STOP≈59 | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_01_success/demo.mp4) |
| 02 | large_sofa_fill_089 | sofa | MM✓ | MM✓ | （正常成功基线） | STOP≈80 | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_02_success/demo.mp4) |
| 03 | large_toilet_059 | toilet | ✗ | ✗ | 窄廊底盘碰撞 | first_block≈3 | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_03_blocked/demo.mp4) |
| 04 | large_bed_076 | bed | ✗ | ✗ | 接近后转向/碰撞 | LOS+blocked | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_04_turn_blocked/demo.mp4) |
| 05 | large_chair_fill_087 | chair | 错STOP | MM✓ | LOS 站立偏远（fix30） | STOP 时 GT≈1.02–1.09 m | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_05_approach/demo.mp4) |
| 06 | large_chair_052 | chair | ✗ | ✗ | 规划可行但执行阻塞 | blocked≈200+ | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_06_execution/demo.mp4) |
| 07 | large_sofa_088 | sofa | ✗ | ✗ | 探索中臂/底盘碰撞 | Link2/base | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_07_exploration/demo.mp4) |
| 08 | large_bed_002 | bed | 错STOP | 错STOP | ObjectMap 错误确认 | STOP≈38，GT 实例=0 | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_08_false_positive/demo.mp4) |
| 09 | large_chair_066 | chair | 曾观测未确认 | 同 | 到达观察区但未确认 | suppress/预算 | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_09_observed_no_success/demo.mp4) |
| 10 | large_plant_fill_099 | plant | 曾观测未确认 | 同 | 远距离可见未确认 | 终帧距离≫1 m | [打开视频](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_10_observed_no_success/demo.mp4) |

---

### Demo 01：large_chair_076 — fix30 成功（重跑分歧）

- 视频：[打开 Demo 01](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_01_success/demo.mp4)（重跑，**未复现成功**）
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_01_success/keyframes/)；fix30 STOP：[evidence](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/diagnose_fix30_pair_20261213/mm1000_mm_diagnose_fix30_pair_20261213_large_chair_076/evidence/)
- 实验版本：fix30=`76d3fd8` 成功；repdemo 重跑同配置失败
- 目标类别：chair
- 最终结果：fix30 MM-SR✓（STOP 帧 GT 中位距离 0.75 m，可见比 12.8%）；重跑 `observed_but_no_confirmed_stop`
- 运行过程：init LOOK → SEARCH_BEST → LOS 接近 → ObjectMap reliable → 确认 STOP（fix30）
- 关键失败时刻：重跑约 Step 6 起高频 blocked；未形成可靠确认
- 问题：同一 spawn/配置下确认链路不稳定
- 证据：fix30 `stop_gt_score.json` ok；重跑 suppress×81、blocked×113
- 根因：**待验证**——检测/ObjectMap 时序与确认窗口敏感，非确定性
- 原版 ApexNav：离散机体通常更易在近距直接 STOP
- 可能的解决方法：仅工程侧加确认日志对齐（observation_id）；**不**扩机械臂主动朝向
- 是否 baseline 适配：可做观测同步诊断；非算法创新
- 是否主动感知创新：否

### Demo 02：large_sofa_fill_089 — 正常成功

- 视频：[打开 Demo 02](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_02_success/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_02_success/keyframes/) · [stop_evidence](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_02_success/stop_evidence/)
- 实验版本：fix30 与 repdemo 均成功（`76d3fd8`）
- 目标类别：sofa
- 最终结果：MM-SR✓；STOP 中位距离 ≈0.85 m，可见比 ≈24%
- 运行过程：探索 → SEARCH → LOS×12 → soft_reach/confirm-look → ObjectMap reliable → STOP
- 关键失败时刻：无（成功）
- 问题：无
- 证据：两侧 `mm_success=true`；视频可见完整第三人称+地图叠加
- 根因：正常可达场景下 ApexNav 流程可闭环
- 原版 ApexNav：行为符合预期
- 可能的解决方法：无需
- 是否 baseline 适配：—
- 是否主动感知创新：—

### Demo 03：large_toilet_059 — 窄廊底盘碰撞

- 视频：[打开 Demo 03](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_03_blocked/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_03_blocked/keyframes/)
- 实验版本：fix30 / repdemo 一致失败
- 目标类别：toilet
- 最终结果：`planner_stop`；从未 LOS/ObjectMap 接近
- 运行过程：探索主导；Step≈3 起 TURN/FORWARD 大量 `base_link`/`box_link` 碰撞；Hybrid `partial_path` 频繁
- 关键失败时刻：Step 3（first_block）
- 问题：卫生间/窄廊几何下底盘足迹无法完成转向与推进
- 证据：blocked 82/118（≈69%）；links 以 `base_link` 为主；LOS=0
- 根因：**真实空间不足 + 足迹偏大**（与路径选择叠加）；非单纯“漏掉正确路径”可解释全部
- 原版 ApexNav：小足迹机体更易通过
- 可能的解决方法：保持 baseline 则记为平台局限；若适配需改足迹/膨胀需先征得同意
- 是否 baseline 适配：仅诊断；改尺寸/膨胀属策略变更
- 是否主动感知创新：否

### Demo 04：large_bed_076 — 接近后转向/碰撞失败

- 视频：[打开 Demo 04](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_04_turn_blocked/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_04_turn_blocked/keyframes/)
- 实验版本：fix30（LOS+suppress）；repdemo（LOS 多、suppress 少）均失败
- 目标类别：bed
- 最终结果：`planner_stop`；终帧无 GT 有效观测
- 运行过程：SEARCH_SUSPICIOUS → LOS 站立 → soft_reach/LOOK → 大量 TURN blocked（base/d455）→ 探索结束
- 关键失败时刻：fix30 soft_reach/exhaust 段；blocked 从早期持续
- 问题：接近点附近无法安全转向对齐观察
- 证据：fix30 LOS10/suppress21/soft7；blocked≈83；`base_link` 主导
- 根因：接近几何与底盘转向包络冲突；黑名单在 fix30 触发后转为探索，**未**变成“更快假成功”
- 原版 ApexNav：近距机体旋转代价更低
- 可能的解决方法：保持底盘朝向策略下，仅能改善站立点可达性（已有 LOS）；**禁止**新增臂优先生朝向
- 是否 baseline 适配：接近几何属适配边界
- 是否主动感知创新：臂主动观察属未来工作，本轮不做

### Demo 05：large_chair_fill_087 — LOS 接近偏远 / 错误 STOP（fix30）

- 视频：[打开 Demo 05](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_05_approach/demo.mp4)（**重跑变为成功**）
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_05_approach/keyframes/)；fix30 失败证据：[evidence](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/diagnose_fix30_pair_20261213/mm1000_mm_diagnose_fix30_pair_20261213_large_chair_fill_087/evidence/)
- 实验版本：fix30 错 STOP；repdemo 成功（分歧）
- 目标类别：chair
- 最终结果：fix30 `wrong_or_invalid_observation_at_stop`——GT 可见但中位距离 **1.02–1.09 m**（阈值 1.0）；重跑成功
- 运行过程：fix30 SEARCH_BEST + LOS×22 → 在线确认 STOP，但 GT 距离略超阈值
- 关键失败时刻：fix30 STOP Step≈72
- 问题：底盘到达接近点后相机仍略远于 1 m；在线预测却通过
- 证据：fix30 `stop_gt_score` 多实例 `distance_above_threshold`
- 根因：LOS/站立与相机外伸后的有效观察包络仍有缝隙；在线/离线距离不一致
- 原版 ApexNav：相机与机体近似同轴，缝隙更小
- 可能的解决方法：微调站立（仍底盘 LOS，不引入臂优先）；或接受为平台局限
- 是否 baseline 适配：站立距离属适配
- 是否主动感知创新：否

### Demo 06：large_chair_052 — 规划/执行阻塞

- 视频：[打开 Demo 06](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_06_execution/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_06_execution/keyframes/)
- 实验版本：两侧一致失败
- 目标类别：chair
- 最终结果：长轨迹 `planner_stop`；LOS=0
- 运行过程：长期 EXPLORATION；Hybrid `no_path`/`all_actions_blocked` 极高；base/d455 碰撞
- 关键失败时刻：Step≈2 起 blocked
- 问题：地图上仍有探索尝试，但动作执行持续被拒
- 证据：fix30 blocked 279/339；`no_path`×192
- 根因：在线栅格可通行性与真实碰撞包络不一致（膨胀/足迹）
- 原版 ApexNav：足迹匹配栅格假设
- 可能的解决方法：诊断膨胀与足迹一致性（改参需批准）
- 是否 baseline 适配：是潜在适配项
- 是否主动感知创新：否

### Demo 07：large_sofa_088 — 探索失败（臂/机体碰撞）

- 视频：[打开 Demo 07](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_07_exploration/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_07_exploration/keyframes/)
- 实验版本：两侧失败
- 目标类别：sofa
- 最终结果：`planner_stop`；路径较长仍无可靠目标接近
- 运行过程：大范围探索；`cr10_Link2`/`base_link`/`d455` 碰撞突出
- 关键失败时刻：早期 Step 1+
- 问题：探索阶段机械臂构型与环境干涉，限制有效扫图
- 证据：fix30 links `cr10_Link2`×61 高于 base
- 根因：固定 home/LOOK 构型在家具环境易刮擦——**非** frontier 逻辑单独错误
- 原版 ApexNav：无长臂
- 可能的解决方法：保持现有 LOOK 触发；不扩展臂策略；记为平台局限
- 是否 baseline 适配：有限（构型已冻结）
- 是否主动感知创新：未来可研究，本轮不做

### Demo 08：large_bed_002 — ObjectMap 错误 STOP

- 视频：[打开 Demo 08](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_08_false_positive/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_08_false_positive/keyframes/) · [stop_evidence](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_08_false_positive/stop_evidence/)
- 实验版本：两侧均为 `wrong_or_invalid_observation_at_stop`
- 目标类别：bed
- 最终结果：在线 `objectmap_reliable` 触发 STOP；STOP 帧 GT **0 可见实例**
- 运行过程：短轨迹 LOS×9 → 确认 STOP（blocked=0）
- 关键失败时刻：STOP Step≈38
- 问题：可靠目标与真值床不一致（误检/错实例）
- 证据：`stop_gt_score.n_visible_instances=0`；`target_confirmed` 在线 metrics ok
- 根因：**原生感知/ObjectMap 局限**（对照 plant_066 verify5 同类）
- 原版 ApexNav：同类误检也会 STOP（成功定义不同）
- 可能的解决方法：不调检测阈值（用户禁止堆补丁）；记 baseline 感知上限
- 是否 baseline 适配：否（已限制 pending 门控）
- 是否主动感知创新：更好的目标验证属未来工作

### Demo 09：large_chair_066 — 曾观测但未确认

- 视频：[打开 Demo 09](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_09_observed_no_success/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_09_observed_no_success/keyframes/)
- 实验版本：fix30 `observed_but_no_confirmed_stop`；重跑预算耗尽同类
- 目标类别：chair
- 最终结果：episode 内 GT/观测曾成立，但无正确自动 STOP；终帧距离 ≈2.1 m
- 运行过程：LOS → confirm-look 耗尽 →（fix30）suppress → 离开
- 关键失败时刻：confirm exhausted / 终局
- 问题：有效观察窗口短暂，确认门控未锁存
- 证据：mm reason=`observed_but_no_confirmed_stop`；fix30 suppress×2
- 根因：确认窗口与接近保持能力不足；黑名单避免死循环但也可能离开仍可见目标
- 原版 ApexNav：近距更易连续满足确认
- 可能的解决方法：不扩臂；可评估是否延长同一目标确认而不重置（需证据后再议）
- 是否 baseline 适配：谨慎工程项
- 是否主动感知创新：主动保持观察属创新，本轮不做

### Demo 10：large_plant_fill_099 — 远距离“观测”未确认

- 视频：[打开 Demo 10](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_10_observed_no_success/demo.mp4)
- 关键截图：[keyframes](file:///media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/demo_10_observed_no_success/keyframes/)
- 实验版本：两侧 `observed_but_no_confirmed_stop`
- 目标类别：plant
- 最终结果：评估器曾判 episode 级观测，但终帧距离 3–5 m，无确认 STOP
- 运行过程：LOS/ soft_reach → exhaust → suppress（fix30）→ planner_stop
- 关键失败时刻：LOOK 耗尽后
- 问题：远距离可见 ≠ MM 成功；抑制后未再形成 ≤1 m 确认
- 证据：终帧 `distance_above_threshold`；fix30 suppress×6
- 根因：接近失败 + 确认失败；抑制打断空转但未提升成功率
- 原版 ApexNav：更易推近
- 可能的解决方法：记为接近能力上限；不改成功标准
- 是否 baseline 适配：接近几何
- 是否主动感知创新：否（本轮）

---

## fix30 失败原因粗分（最新版本，n=30）

来源：`representative_demos/failure_taxonomy_fix30.json`

| 主因标签 | 数量 | 说明 |
|---|---:|---|
| chassis_collision_dominant | 8 | 高 blocked、少/无 LOS |
| approach_then_suppress_or_abandon | 7 | LOS 后 confirm 耗尽并抑制 |
| search_approach_fail_no_confirm | 4 | 有 LOS 但未确认 |
| exploration_or_no_detection | 4 | 基本未进入有效 SEARCH |
| observed_but_no_confirmed_stop | 3 | 曾观测无 STOP |
| false_or_invalid_stop | 2 | 在线 STOP 但 GT 失败 |
| success | 2 | MM 成功 |

阶段分布（主因）：**接近/执行 ≈ 搜索/探索 > 确认/误检**。  
`already_at_goal` 空转已基本消除（475→11），但成功率未升——时间多花在“更快失败/继续探索”，而非更多正确 STOP。

---

## 总问题清单（用户要求格式）

### 无效接近循环已消除，但成功率未升
- 问题：耗时与 already_at_goal 大降，MM 3→2/30。
- 证据：fix30 配对表；Demo 04/09/10 抑制后仍失败。
- 根因：瓶颈转到真实接近几何、碰撞与感知确认，而非状态机空转。
- 建议：停止堆状态机补丁；用 Demo 冻结 baseline。
- 修改理由：再补丁难动 MM。
- 是否改变 ApexNav baseline：否。

### 底盘碰撞是真实几何限制（部分）
- 问题：toilet/chair 高 blocked。
- 证据：Demo 03/06 `base_link` 碰撞主导。
- 根因：足迹与窄空间不匹配；同时存在栅格-执行不一致（Demo 06）。
- 建议：不缩放/不改阈值除非用户批准。
- 是否改变 baseline：改足迹/膨胀会改。

### LOS 站立仍可能 >1 m
- 问题：fix30 Demo 05 GT 距离 1.02+ m 仍在线 STOP。
- 证据：`stop_gt_score`。
- 根因：底盘站立与相机外伸包络缝隙。
- 建议：仅底盘侧微调站立（需批准）；禁止臂优先朝向。
- 是否改变 baseline：站立参数属适配。

### ObjectMap 错误 STOP 仍在
- 问题：Demo 08 / plant_066 类。
- 证据：在线 reliable vs GT 0 实例。
- 根因：原生感知上限。
- 建议：保留现有 pending 限制；不调阈值。
- 是否改变 baseline：否。

### 黑名单/抑制未导致“系统性过早放弃成功”
- 问题：是否过早放弃。
- 证据：sofa 成功仍含 suppress；失败案抑制后无更多正确 STOP。
- 根因：抑制打断空转；成功依赖是否本就可确认。
- 建议：保留。
- 是否改变 baseline：否。

### 6 次 STOP 帧有效观测仅 2 次 MM：已拆开
- `chair_076`/`sofa_fill_089`：真正成功。
- `chair_fill_087`：错 STOP（距离略超）——确认/距离缝隙。
- `chair_066`/`plant_fill_099`/`plant_025`：`observed_but_no_confirmed_stop`——有观测窗口但无自动确认 STOP。
- 结论：主要是**确认未触发/接近不够**，不是评价器单独算错（STOP 帧评分与 reason 一致）。

---

## 七问简答

1. **主要阶段**：接近与执行碰撞 > 确认/误检 > 纯探索放弃。  
2. **底盘尺寸**：**是主要瓶颈之一**（toilet/窄廊/转向），但不是唯一（误检、确认窗口、LOS 缝隙并存）。  
3. **仍有适配错误？** 有迹象：栅格 vs 真实碰撞（Demo 06）；LOS 距离缝隙（Demo 05）。非新导航算法问题。  
4. **到达有效区未确认？** 有（Demo 09/10；fix30 的 3 个 observed_but_no_confirmed_stop）。  
5. **黑名单过早放弃？** 未证明系统吃掉本可成功任务；sofa 成功可并存 suppress。  
6. **可在原生 ApexNav 下修？** 仅限工程同步/站立微调/膨胀诊断（需批准）；不可靠堆状态机。  
7. **应记为 baseline 局限？** 足迹窄空间、ObjectMap 误检、无臂主动再观察——是。

## 按严重程度排序的瓶颈

1. 底盘足迹下的通行/转向碰撞（toilet、长探索阻塞）  
2. 接近后无法保持 ≤1 m 有效观察并完成确认  
3. ObjectMap/检测错误可靠 STOP  
4. LOS 站立与相机包络的残余距离缝隙  
5. （已缓解）already_at_goal / SEARCH↔REACH 空转  

**建议**：将 `76d3fd8` + 本 Demo 集视为当前 ApexNav-MM baseline 冻结证据；**不**开新正式 600，直至明确要做哪一类**经批准**的适配改动。
