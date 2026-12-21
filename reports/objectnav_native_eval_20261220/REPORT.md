# 原生 ObjectNav 阶段报告

更新于 2026-12-22 00:50 CST。本轮使用 Habitat 原生圆柱体与 HM3D ObjectNav-v2 固定清单。统一项是平台、数据、相机与成功阈值；各方法保留自身动作、规划与 STOP。预试与正式成绩分开记录。BeliefMapNav 正式 600 正在运行。离线效率分析见 [belief_formal600_perf_20261222.json](belief_formal600_perf_20261222.json)。

## 表1 方法部署进度

| 方法 | 环境 | 本地多模态 | 统一硬件 | 原生运动机制 | 常规完成数 | 小物体完成数 | 当前阻塞 |
|---|---|---|---|---|---|---|---|
| ApexNav | `vln-apexnav` | Qwen3-VL 缓存 | 圆柱 / 0.88 / 640×480 / 79° | 原生 STOP 已恢复 | 600/600 | 0/400 | 小物体映射已验证；冒烟 4 轮均未成功；正式 400 未跑 |
| VLFM | 可复用既有 600 | 不接 Qwen | 常规已满足 | 保留原离散动作 | 600/600 可复用 | 0/400 | 小物体映射已验证；冒烟 4 轮均未成功 |
| BeliefMapNav | 正式 600 运行中 | Qwen3-VL 已看图确认 | 启动脚本覆盖 sd=0.2 与相机 | 保留原生规划 | 运行中前缀，非正式 | 0 | 正式 600 占用宿主机锁；小物体正式 400 暂停 |
| MSGNav | 六类预试完成 | Qwen3-VL 多图决策 | 相机 0.88 / 79° | 已恢复 set_state / TSDF | 0 | 0 | 小物体映射已验证；冒烟 4 轮均未成功；正式 600 未跑 |
| SG-Nav | 六类预试完成 | Qwen3-VL `/api/chat`，`num_predict=1024` | HM3D-v2 配置已写 | 保留 Scene Graph 与 TURN_RIGHT_2 | 0 | 0 | 小物体映射已验证；冒烟 4 轮均未成功；正式 600 未跑 |
| UniGoal | 六类预试完成 | Qwen3-VL 已调用 | 640×480，内部 4 倍下采样 | 保留原生 FMM / 15° | 0 | 0 | 小物体映射已验证；冒烟 4 轮均未成功；正式 600 未跑 |

## 表2 正式实验

| 方法 | 常规 SR | 常规 SPL | 小物体 SR | 小物体 SPL | 总体 SR | 总体 SPL |
|---|---|---|---|---|---|---|
| ApexNav Qwen3-VL | 67.33% | 34.07% | — | — | — | — |
| ApexNav 旧 600 | 73.33%，不可标 Qwen3-VL | 36.69% | — | — | — | — |
| VLFM | 62.83% | 30.87% | — | — | — | — |
| 其余方法 | 未出正式成绩 | — | — | — | — | — |

历史 ApexNav 1000 轮：`hm3dv2_full_20261109_231528`，SR 74.4%，SPL 37.65%。旧 600 与 1000 均使用旧先验，不能标为 Qwen3-VL 成绩。

## 表3 Demo 交付

| 方法 | 类别 | episode | 成功状态 | 步数 | 视频时长 | 视频路径 |
|---|---|---|---|---|---|---|
| BeliefMapNav | chair | smoke2 / `large_chair_034` 起点 | 成功 | 56 | 28.5 s | 旧视频未通过本轮验收：`runs/BeliefMapNav/native_demo_20261221_belief_demo4/belief_native_demo_2hz.mp4` |

## 方法协议差异

| 方法 | 前进方式 | 转向方式 | 滑动 | 环视机制 | STOP 机制 | 实际一步定义 |
|---|---|---|---|---|---|---|
| ApexNav | 原生 0.25 m | 原生 30° | 配置禁滑 | 初始化环视 | 抵达目标后 FINISH/STOP | 一次离散 Habitat 动作 |
| VLFM | 原生离散 | 原生离散 | 待核对 | 方法自有 | 主动 STOP | 一次离散动作 |
| BeliefMapNav | 原生 PointNav / 离散 | 原生 | 启动脚本禁滑 | 初始化左转 12×30° | 主动 STOP | 一次离散动作；chair 冒烟 56 步 |
| MSGNav | 原生 TSDF 分阶段位移 | 原生视角选择 | 配置允许滑动 | 原生 extra view，非强制 12×30° | VLM `yes` 作 STOP 等价 | 一次高层 look-plan-move |
| SG-Nav | 原生 FMM 短步 | 配置 30° | 历史配置禁滑 | 初始化低头/抬头环视与 `TURN_RIGHT_2` | 主动 STOP | 一次离散动作；六类预试步数 17–250 |
| UniGoal | 原生 FMM | 配置 15° | 原生允许滑动 | 方法自有局部步 | 主动 STOP；超时不补 STOP | 一次离散动作；六类预试步数 94–500 |

<a id="stop-audit"></a>

## 2026-12-20 ApexNav 错误批次中断与 STOP 根因

用户授权后于 18:47 CST 中断错误正式批次 `native_large600_qwen3vl_20261220_062121`。中断前该批次完成 328/600，滚动均值 SR 57.32%、SPL 21.01%、SoftSPL 26.34%、DTG 1.6566 m。这些数字只用于说明批次已污染，不作为正式成绩。中断后宿主机锁已释放，ApexNav 评测、ROS master `11313` 与 VLM 端口 `12181–12184` 已退出；共享 Ollama `:11434` 保持运行。无用户 crontab、tmux 或 screen 自动续跑。

逐轮配对审计固定在前 318 个相同任务：

| 相同任务 | 旧版 | 错误批次 |
|---|---:|---:|
| 成功数 | 238 | 181 |
| SR | 74.84% | 56.92% |
| SPL | 约 37.86% | 20.94% |
| 平均记录动作数 | 173.0 | 473.4 |
| 到达 500 步上限 | 20 | 285 |
| 存在连续至少 30 次左转 | 0 | 232 |

旧 SPL 由滚动均值差分恢复，有舍入误差。159 轮共同成功，22 轮新增成功，79 轮旧成功现失败。例 `large_toilet_021` 旧版 91 步成功，新版 500 步中左转 462 次后失败。

删除前对完整 `expl.log` 复核：`[VisualConfirm] enable=true` 出现 329 次，`enable=false` 为 0；`[ReachConfirmLook]` 3613 次；`ApproachBlacklist` 11293 次；`target_confirmed` 与 latched confirm 均为 0。同日冒烟 `055000`、六类预试 `055643` 与三组小物体预试日志同样记录 `enable=true`。这些批次均使用同一错误停止机制，成绩作废。

根因：Ranger 移动机械臂为 STOP 增加了 `/habitat/target_confirmed` 视觉确认。原生 `exploration.launch` 未覆盖该开关，C++ 默认 `enable_visual_confirm_stop_=true`。原生 `habitat_evaluation.py` 从不发布该话题。FSM 在 `REACH_OBJECT` 后进入 `ReachConfirmLook`，耗尽后屏蔽接近点并继续探索，表现为到达目标后持续转向直至 500 步。同源码还把 `camera_forward_offset_m` 默认设为 0.65，这是机械臂相机前伸，不是圆柱体原生接近点。公开 ApexNav 与仓库初始提交在抵达目标后直接 `FINISH→STOP`。

修复：原生默认关闭视觉确认，并把相机前伸默认改为 0；Ranger 启动文件继续显式打开 MM 参数。`exploration_node` 已于 18:49 重编。不得读取目标真值或测地距离触发在线 STOP。Qwen3-VL 先验保持固定。

错误批次目录、同机制预试、前缀配对 JSON/JSONL 与 318 轮 CSV 已按授权删除，不再保留逐轮结果。历史 1000 轮、旧 600 成绩记录、VLFM 600、数据集与 Qwen 缓存保留。

## ApexNav 修复后回归（非正式成绩）

运行目录：

- 典型 7 任务：`/media/ubuntu/D/VLN_shared/runs/ApexNav/native_large600_qwen3vl_20261220_apex_typical7`
- 六类预试：`/media/ubuntu/D/VLN_shared/runs/ApexNav/native_large600_qwen3vl_20261220_apex_pilot6_fix`
- 正式 600：`/media/ubuntu/D/VLN_shared/runs/ApexNav/native_large600_qwen3vl_20261220_apex_native_qwen3vl_fix`

两次回归日志均为 `[VisualConfirm] enable=false`，`ReachConfirmLook` 与 `ApproachBlacklist` 计数为 0。

| 批次 | 完成 | 成功 | 失败类型 | 步数范围 | 主动 STOP |
|---|---|---|---|---|---|
| 典型 7 | 7/7 | 5 | `large_bed_073`、`large_toilet_021` 为 false positive | 62–156 | 7/7 |
| 六类预试 | 6/6 | 5 | toilet 为 false positive | 59–267 | 6/6 |

这两批用于确认原生 STOP 恢复，不写入正式成绩表。false positive 表示已经主动 STOP，但测地距未到 0.2 m，不是 500 步空转。

<a id="apex-formal600"></a>

## ApexNav Qwen3-VL 正式 600

批次 `native_large600_qwen3vl_20261220_apex_native_qwen3vl_fix` 于 2026-12-20 19:12 CST 从零启动，2026-12-21 04:13 CST 结束，`EXIT=0`，墙钟 32441 s。宿主机锁已释放，评测与 VLM 端口已退出。结果目录：`/media/ubuntu/D/VLN_shared/runs/ApexNav/native_large600_qwen3vl_20261220_apex_native_qwen3vl_fix`。摘要见 [apexnav_qwen3vl_formal600.json](apexnav_qwen3vl_formal600.json)。

| 指标 | 值 |
|---|---|
| 完成 | 600/600 |
| SR | 67.33%（404/600） |
| SPL | 34.07% |
| SoftSPL | 37.70% |
| DTG | 1.8201 m |
| 平均步数 | 175.9 |
| 达到 500 步 | 56 |
| 连续左转 ≥ 30 | 0，最长 18 |
| `[VisualConfirm] enable=false` | 601 |
| `ReachConfirmLook` / `ApproachBlacklist` | 0 / 0 |

结果构成：success 404，false positive 122，stepout feasible 36，stepout false negative 18，stucking 8，no frontier 7，stucking false negative 4，infeasible 1。infeasible 是 `7MXmsvcQjpJ` 的 couch，记入分母。false positive 表示已经主动 STOP，但测地距未到 0.2 m。

分类 SR：chair 80%，bed 83%，couch 76/99，toilet 52%，tv 51%，potted plant 62%。toilet 有 46 次 false positive，属于接近后主动停止但未进入 0.2 m，不是视觉确认空转。

该成绩使用固定 Qwen3-VL 先验，低于旧先验 600 的 73.33% / 36.69%。旧成绩不能标为 Qwen3-VL。STOP 机制已恢复，剩余差距需要在先验配对比较中再拆，不能据此回调正式测试集类别分数。

## large600 SHA

记录冻结值 `26949db8…` 与当前文件 `2c6874a2…` 不同。Habitat 过滤集与当前清单按场景、类别、起点、朝向重合 600/600，差异属于序列化，不是任务集合变化。详见 [large600_sha_identity.json](large600_sha_identity.json)。VLFM 常规 600 在该 Habitat 内容集上可继续复用。

## small400

正式清单已冻结为 v3：`objectnav_native_hm3dv2_small400_v3.json`，SHA `7106ff567fcb840c032c4d841921a80db5e6e34fde01060debe504148bd21cd7`。Habitat 复核 400/400：起点可导航，到最近视点测地距最小 2.00 m，统一相机 640×480 / 79° / 0.88 m / 俯仰 0° 下每轮至少有一个可见视点，最少可见像素 224。类别映射为 bottle 0、bowl 1、cup 2、remote 3。内容目录 `/media/ubuntu/D/VLN_shared/datasets/objectnav/hm3d/v2_native_small400_v3`。详见 [small400_v3_freeze.json](small400_v3_freeze.json)。

v2 SHA `743acd34…` 不再作为正式清单。修复包括：替换 `7MXmsvcQjpJ` 的 5 个非法起点；把视点朝向改为面向目标；重采样测地距小于 2 m 的起点；把 12 个 cup 和 5 个 bowl 重建到真正看得见同类物体的楼层；替换 `wcojb4TFT35` 中 3 个始终看不见唯一瓶子实例的任务。任务选择未使用检测器或 Qwen 结果。v2 记录仍保留，但不用于正式评测。

## 小物体预试失败

明细见 [small_object_pilot_failures.json](small_object_pilot_failures.json)。ApexNav 小物体预试与错误 STOP 同源，只保留失败类型记录，不作有效成绩。MSGNav 旧预试使用旧相机或过宽离散化，也不计入正式成绩。

- MSGNav bowl：VLM `yes`，DTG 6.63 m，属于错误确认。
- MSGNav cup：VLM `yes`，DTG 2.14 m，确认位置不够近。
- MSGNav bottle：DTG 0.85 m，VLM `no`，接近未达 0.2 m 且确认失败。
- MSGNav remote：无前沿后模型返回 `No Frontier is available.`，解析失败，目标未确认。

## 其他方法部署备注

- VLFM `load_hm3d_id_to_name()` 已按数据集映射。容器内实测 large600 为 `chair, bed, potted plant, toilet, tv, couch`，small400 为 `bottle, bowl, cup, remote`。常规 600 不重跑。v3 映射冒烟 `native_small400_20261221_vlfm_small400_v3_smoke4`：日志目标分别为 bottle、bowl、cup、remote，未出现六类旧名称。4/4 跑完，success 0，SPL 0，DTG 5.10 m，`stop_called=0`，`target_detected=0`。该冒烟只证明类别映射，非正式成绩。
- BeliefMapNav chair 冒烟 `native_smoke_20261221_belief_chair_smoke5`：56 步，主动 STOP，success=1，SPL 0.6893，DTG 0.044 m。Qwen3-VL 根据红框图像回答 `yes`。此前失败原因依次是 ultralytics 无法加载 SAM2、SAM2 导入抢占 Hydra、以及 `state.py` 在缺少 torchshow 时未导入 `time`。该冒烟非正式成绩。
- BeliefMapNav 六类预试 `native_pilot6_20261221_belief_pilot6`：6/6 跑完，success 0.6667，SPL 0.4247，SoftSPL 0.4395，DTG 1.1949 m。各轮末步 499、124、77、188、499、99。两轮到步数上限。预试非正式成绩。
- MSGNav 原生运动冒烟 `native_large600_20261221_msgnav_native_smoke`：2 个独立 `list_id`。`large_chair_030` 9 步成功，DTG 0.038 m；`large_chair_034` 22 步后 VLM 确认，但 DTG 8.61 m，记失败。观测次数分别为 64 与 156，一步是高层决策。真实 Habitat 中前沿非空。该冒烟非正式成绩。此前冒烟 2 轮加六类预试交叉出现 `large_chair_034`，属于有意复验，不是正式评测内部重复。
- MSGNav 六类预试 `native_large600_pilot6_20261221_msgnav_pilot6`：6 个独立 `list_id` 跑完，success 0.50，SPL 0.2600，SoftSPL 0.3462，DTG 2.1257 m。bed / toilet / tv_monitor 成功；`large_chair_034` 再次 22 步错误确认，DTG 8.61 m；sofa 主动确认但 DTG 1.108 m；plant 100 步后 VLM 查询失败且无前沿，未 STOP，DTG 2.924 m，计入分母。观测次数 36–700，一步仍是高层决策。配置保持 `max_episode_steps=500`。该预试非正式成绩。
- SG-Nav chair 冒烟 `native_smoke_20261221_sgnav_native_smoke4`：101 步，success=1，SPL 0.6691，DTG 0.050 m。容器向本地 Qwen3-VL 发出 185 次 `/api/chat`，并选中 qwen3-vl 图像模板。此前失败包括 NLTK 联网下载挂起、场景软链不可见、以及缺少原生 `TURN_RIGHT_2`。该冒烟非正式成绩。
- SG-Nav 六类预试第一次 `native_pilot6_20261221_sgnav_pilot6` 在第 4 轮因未限制 `num_predict` 被中断。中断前 chair / bed / sofa 均成功，Ollama 单次生成到 7508 token。该中断批次只作诊断，不作预试成绩。
- SG-Nav 六类预试 `native_pilot6_20261221_sgnav_pilot6_numpredict`：6/6 跑完，success 0.6667，SPL 0.2403，SoftSPL 0.3475，DTG 2.0983 m，超时与 soft-fail 均为 0。chair / bed / sofa / toilet 成功；tv_monitor 77 步后 DTG 3.98 m；plant 在初始化环视后 17 步结束，DTG 8.48 m。Habitat `episode_id` 被重编号，唯一性按场景、类别和起点核对，6 个任务互不重复。该预试非正式成绩。
- UniGoal 新增 `goal_type=object`，只提供类别名，不读实例图或 `attribute_data`。冒烟配置改为 640×480，内部帧改为 160×120 以保持原生 4 倍下采样。类别任务跳过缺失的 semantic sensor。Qwen 生成上限 `num_predict=1024`，否则关系提议可能一直生成到 3 分钟超时。`20261221_unigoal_object_smoke5` 对应 `large_chair_034`：218 步结束，success=0，SPL=0，SoftSPL 0.3155，DTG 0.4254 m，路程 22.89 m。此前 smoke3/smoke4 的 success/SPL/DTG 实际来自结束后的残留指标，但 episode 号和步数被自动 reset 覆盖。现已在 reset 前快照。该冒烟非正式成绩。bowl/remote 已写入 `name2index`，但 Mask R-CNN 类别表尚未覆盖这两类，小物体能力待验证。
- UniGoal 六类预试 `native_smoke_20261221_unigoal_pilot6`：6/6 跑完，success 2/6，SPL 0.2000。sofa 94 步成功，tv_monitor 196 步成功；chair 主动 STOP 但 DTG 0.425 m；bed 主动 STOP 但 DTG 4.777 m；toilet 与 plant 到 500 步且未 STOP。STOP 标志已能正确记录。该预试非正式成绩。
- BeliefMapNav Demo `native_demo_20261221_belief_demo4`：chair 成功，56 步，SPL 0.6893，DTG 0.044 m。视频 `runs/BeliefMapNav/native_demo_20261221_belief_demo4/belief_native_demo_2hz.mp4`，1280×720，2 Hz，57 帧。体素图来自实时 `extract_point_cloud()`，第三人称由动作回放渲染。该 Demo 非正式成绩。
- BeliefMapNav 小物体映射冒烟 `native_smoke_small_20261221_belief_small_smoke4`：4/4 跑完。日志目标依次为 bottle、bowl、remote、cup，未出现六类旧名称。success 0，SPL 0，SoftSPL 0.0184，DTG 5.2727 m，`target_detected=0`，`stop_called=0`。因未检测到目标，本冒烟未触发 Qwen 确认。该冒烟只证明类别映射，非正式成绩。
- UniGoal 已把 COCO Mask R-CNN 的 bowl=45、remote=65 映射到 `name2index` 15/16，原生配置 `num_sem_categories` 改为 17。
- SG-Nav 小物体映射冒烟 `native_smoke_small_20261221_sgnav_small_smoke4`：4/4 跑完，任务按场景、类别和起点互不重复。目标依次为 bottle、cup、bowl、remote。4 轮均到 500 步且未成功，SR 0，SPL 0，平均 DTG 4.181 m；remote 结束时 DTG 0.527 m。该冒烟只证明类别映射，非正式成绩。
- UniGoal 小物体映射冒烟 `native_smoke_20261221_unigoal_small_smoke4`：4/4 跑完。`cat_id` 分别为 bottle 14、cup 13、bowl 15、remote 16。配置 `llm_model` 为 `qwen3-vl:8b-instruct-q8_0`，`num_sem_categories=17`。bottle 在 341 步主动 STOP，但 DTG 2.161 m；cup / bowl / remote 到 500 步且未 STOP。SR 0，SPL 0。任务按场景、类别和起点互不重复。该冒烟只证明类别映射和 bowl/remote 检测通道，非正式成绩。
- ApexNav 小物体映射冒烟 `native_small_qwen3vl_20261221_apex_small_smoke4`：4/4 跑完，墙钟 358 s。缓存命中 bottle / cup / bowl / remote。`[VisualConfirm] enable=false`，`ReachConfirmLook` 与 `ApproachBlacklist` 为 0。bottle 160 步主动 STOP，false positive，DTG 0.361 m；cup 被标 infeasible，0 步，计入分母；bowl 500 步，`[stepout] false negative`；remote 500 步主动 STOP 后仍记 stepout feasible。汇总 SR 0，SPL 0，SoftSPL 12.20%，DTG 2.397 m。该冒烟非正式成绩。
- MSGNav 小物体映射冒烟 `native_small400_20261221_msgnav_small_smoke4`：4 个独立 `list_id` 跑完。目标为 bottle / bowl / remote / cup，未出现六类旧名称。汇总 SR 0，SPL 0，SoftSPL 0.0963，平均高层步数 152.25，平均 DTG 5.986 m。`small_bottle_001` 29 步后 VLM 确认，DTG 0.498 m；`small_bowl_006` 37 步后确认，DTG 1.929 m；`small_remote_002` 43 步未确认，DTG 19.168 m；`small_cup_006` 到 500 步上限，DTG 2.350 m，观测 3964 次，VLM 调用 934 次，墙钟 21764 s。该冒烟从冻结清单按类各取 1 条，任务集合与 Habitat smoke4 子集不同，非正式成绩。cup 轮已自然结束，未提前中断。
- MSGNav cup 循环：`small_cup_006` 在第 44 步后位姿停在 `[-0.189, -2.900, 9.772]`，路程保持 44.966 m。Object 129 被标成 coffee mug，选择 459 次，最长连续 456 次；确认回答 no 共 464 次；`next point is the same as the current point` 455 次。历史“不正确”记录进入了后续提示。`object_judge=no` 已写入决策，但提示词不读该字段，上游 goatbench 同样如此。解析器不拒绝重复 Object。Qwen 查询平均耗时从 8.26 s 升到 13.29 s，第 498 步历史行 462 条。该 Object 靠近卡住位姿，但与 GT cup 中心约在 z=5.4–5.8 不是同一处。根因是原生软约束加本地模型未遵守，以及到达后原地确认。详见 [msgnav_cup_loop_diagnosis.json](msgnav_cup_loop_diagnosis.json)。保护机制未合入正式基线。
- BeliefMapNav 正式 600 `native_full_20261221_223916_belief_formal600` 于 22:39 CST 启动。清单 600 条，场景+类别+起点唯一。Hydra 实测 success_distance 0.2，相机 640×480 / 79° / 高 0.88 / 俯仰 0，max_episode_steps 500，Demo 导出关闭。01:25 CST 已完成 32/600，前缀 SR 84.38%、SPL 49.53%、SoftSPL 49.59%、DTG 0.969 m，非正式。失败 5 轮中，错误停止 2，满 500 步 1，未满步且未 STOP 2。
- BeliefMapNav 正式 600 效率离线检查（00:50 CST，26/600，未改运行配置）：已完成轮平均墙钟 270.2 s、平均 108.2 步、约 2.50 s/步。成功 23 轮平均 210 s，失败 3 轮平均 729 s，差异主要来自步数。最近 10 轮平均 162 s；30/50 窗口尚未满。主耗时是每步 YOLO + 约 1.93 次 GroundingDINO（楼梯必跑，YOLO 空检后约 93% 再跑目标词）+ 本地 SAM2 全图分割 + OpenFusion 更新 + 每前沿 4 朝向信息增益，以及 `_visualize=True` 的逐步 `merge_images` 写盘。154 次 Qhull 异常被捕获并把 volume/density 置 0，单次约 0.02 ms，不是主瓶颈。Ollama 在确认间隙卸载，启动后重载 4 次。按已完成均值外推 600 轮约 45 h，95% 区间约 31–59 h；若后续接近最近 10 轮则约 27 h。详见 [belief_formal600_perf_20261222.json](belief_formal600_perf_20261222.json)。工程优化只记录，等 600 结束后再做一致性验证。

## MSGNav 相机与 TSDF 修复

水平视角下 TSDF 从地板下 0.2 m 起算，按地板上 0.6 m 切片。CPU 合成平地深度下，原切片只连通初始 81 格、0 个前沿；修正地板偏移、切片高度与浮点取整后连通 3323 格、提取 3 个前沿。本轮已撤回强制 0.25 m / 30° / 禁滑 / 12 次环视，相机与 TSDF 修复保留。真实 Habitat 冒烟见上文 MSGNav 原生运动冒烟，前沿非空。

<a id="cpu-check"></a>
## 其他五种方法 CPU 复核与入口修复

2026-12-20 23:22 的 CPU 复核发现入口问题。其后已完成对应 Habitat 冒烟，CPU 结果不再单独当作通过证据。

- SG-Nav 宿主脚本改用 `docker inspect` 取网关。inner 脚本按模式设置轮数，smoke 使用独立 YAML 指向 smoke2，场景切片改为 `[0:N]`。容器内 Habitat 数据集加载：`[-1:-1]` 为 0 轮，修复后 smoke2 / large600 / small400 为 2 / 600 / 400 轮。其后已完成 chair 冒烟和六类预试。
- UniGoal 冒烟分辨率改为 640×480。类别任务配置只有 RGB-D，`construct_envs` 在缺少 `semantic_sensor` 时跳过该赋值。其后已完成类别冒烟和六类预试。
- MSGNav 日志键、续跑键和验收键统一为 `list_id`。其后已完成原生运动冒烟和六类预试。
- BeliefMapNav inner 脚本 `small` 模式指向冻结的 `v2_native_small400_v3`。chair 冒烟、六类预试和小物体映射冒烟已完成。
- 核对清单、Habitat 分场景文件和 MSGNav JSON，按场景、类别、起点与四元数（四位小数）比对，常规 600 和小物体 400 均匹配，清单 `list_id` 各自唯一。该检查不能替代起点合法性和可见性验证。
