# PROGRESS.md — 2026-12-22

当前做 Habitat 原生视点 ObjectNav 对照，协议见 [原生评测约定](MEMORY.md#native)。MM / Ranger 实验暂停。ApexNav Qwen3-VL 正式 600 已完成：SR 67.33%，SPL 34.07%。BeliefMapNav 正式 600 正在跑：批次 `native_full_20261221_223916_belief_formal600`，宿主机锁由 `beliefmapnav_native` 持有。01:25 CST 已完成 32/600，前缀 SR 84.38%、SPL 49.53%，非正式。离线效率分析见 [belief_formal600_perf_20261222.json](reports/objectnav_native_eval_20261220/belief_formal600_perf_20261222.json)，未改正在运行的配置。

本轮模型仍是本地 `qwen3-vl:8b-instruct-q8_0`。各方法保留自身动作、规划和 STOP。APRR 已剔除。预试和冒烟不计正式成绩。正式 small400 暂停。

| 方法 | 常规 600 | SR | SPL | 小物体 400 |
|---|---|---|---|---|
| ApexNav | 600/600 正式完成 | 67.33% | 34.07% | 0/400；v3 四类映射冒烟已确认，4 轮均失败 |
| VLFM | 600/600 可复用（不接 Qwen） | 62.83% | 30.87% | 0/400；v3 四类映射冒烟已确认，4 轮均失败 |
| BeliefMapNav | 正式 600 运行中 32/600 | 前缀 84.38% 非正式 | 前缀 49.53% 非正式 | 0/400；v3 四类映射冒烟已确认，4 轮均失败 |
| MSGNav | 六类预试 3/6；正式 600 未跑 | — | — | 0/400；v3 四类映射冒烟已确认，4 轮均失败 |
| SG-Nav | 六类预试 4/6；正式 600 未跑 | — | — | 0/400；v3 四类映射冒烟已确认，4 轮均失败 |
| UniGoal | 六类预试 2/6；正式 600 未跑 | — | — | 0/400；v3 四类映射冒烟已确认，4 轮均失败 |

阶段材料：[本轮报告](reports/objectnav_native_eval_20261220/REPORT.md)、[ApexNav 正式 600](reports/objectnav_native_eval_20261220/apexnav_qwen3vl_formal600.json)、[MSGNav cup 循环诊断](reports/objectnav_native_eval_20261220/msgnav_cup_loop_diagnosis.json)、[Belief 效率分析](reports/objectnav_native_eval_20261220/belief_formal600_perf_20261222.json)。

MSGNav 小物体 cup 冒烟已自然跑完 500 步，没有提前中断。重复选择 Object 129 属于原生软历史约束加本地 Qwen 未遵守，以及到达后 TSDF 原地确认循环。保护机制未合入正式基线。

BeliefMapNav 旧 Demo `belief_demo4` 仍只作部署验证。价值体素提取失败根因已定位，正式 600 期间不改正在挂载的策略文件。600 结束后再补真实体素并重跑 Demo。

正式 400 仍未启动。SG-Nav / UniGoal / MSGNav 正式 600 排在 BeliefMapNav 600 与新版 Demo 之后。
