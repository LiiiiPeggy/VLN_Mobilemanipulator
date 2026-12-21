# MEMORY.md — 可复用的工程知识

<a id="native"></a>

## 原生 ObjectNav 对照

使用 Habitat 圆柱 agent，不加载 Ranger。HM3D ObjectNav-v2 清单在 `adapters/habitat_rangercr10/evaluation/lists/`，只用 `objectnav_native_` 前缀，避免混用 MM 清单和 `mm_v1`。

| 项目 | 约定 |
|---|---|
| 常规 600 | `objectnav_native_hm3dv2_large600_v1.json`，6 类各 100。过滤数据在 `/media/ubuntu/D/VLN_shared/datasets/objectnav/hm3d/v2_native_large600/`。当前清单文件 SHA256 为 `2c6874a2d1a75bbb095a24836d76d4981ddb1cb5fcc62c27b9942ad75ffd3461`，与记录冻结值 `26949db8…` 不同；Habitat 过滤集与当前清单按类别+起点重合 600/600 |
| 小物体 400 | 正式清单为 `objectnav_native_hm3dv2_small400_v3.json`，SHA `7106ff567fcb840c032c4d841921a80db5e6e34fde01060debe504148bd21cd7`。400/400 起点可导航，到视点测地距 ≥ 2.00 m，统一相机下每轮至少 1 个可见视点，最少可见像素 224。Habitat 内容在 `v2_native_small400_v3`，类别映射 bottle/bowl/cup/remote = 0/1/2/3。v2 SHA `743acd34…` 仅保留为修复前记录。Habitat 内容文件不得写入 `list_id`，`scene_id` 必须是 `hm3d_v0.2/val/...basis.glb`。冻结记录见 [small400_v3_freeze.json](reports/objectnav_native_eval_20261220/small400_v3_freeze.json) |
| 统一硬件与预算 | 圆柱半径 0.18 m、高 0.88 m；相机高 0.88 m，640×480，HFOV 79°，初始俯仰 0°；最多 500 个导航决策步。前进、转向、滑动、环视由各方法自己决定，不再强制 0.25 m / 30° / 禁滑 |
| 默认成功与指标 | 方法主动 STOP 或等价终止后，到最近同类 view_point 的测地距 ≤ 0.2 m。禁止超时补 STOP、禁止用真值距离触发停止。VLFM 包内默认 0.1 m 须覆盖。统计 SR、SPL、SoftSPL、DTG，并记录实际步数、路程、转角、观测次数 |
| ApexNav 复用 | `hm3dv2_full_20261109_231528` 按场景 content 顺序、start_position 和类别匹配。episode_id 跨类重复，不可只用场景和编号。当前新先验批次的 `record.txt` 把每场景 episode 重编号为 0 起，配对必须跟 Habitat content 顺序，不能直接用 record 里的 Episode ID。SPL 由 record.txt 滚动均值差分恢复。large600 清单当前 SHA `2c6874a2…` 与旧冻结值 `26949db8…` 不同，但 Habitat 任务 600/600 一致 |
| BeliefMapNav | 上游 `ZiboKNOW/BeliefMapNav` `c9800d09c2e0f0203a0efbee976d421afade7456`，无根 LICENSE，源码不重新发布。容器 `vln-beliefmapnav` 基于 `vln-habitat025`。只保留 `cupy-cuda11x==13.4.0`，同时安装通用 `cupy` 会让 `lavis` 导入失败。Hydra 默认相机已是 0.88 / 640×480 / 79°、500 步，但 `success_distance` 默认 0.1，启动时必须改 0.2。默认数据路径是 HM3D v1，必须覆盖到 native 列表。small400 的 category id 是 bottle/bowl/cup/remote，不能沿用六类 `HM3D_ID_TO_NAME`。入口 `scripts/run_beliefmapnav_native.sh`。v3 映射冒烟日志目标为 bottle/bowl/remote/cup |
| UniGoal 小物体 | Mask R-CNN 使用 COCO 连续 id：bottle 39、cup 41、bowl 45、remote 65。`name2index` 中 bowl=15、remote=16，原生 `num_sem_categories` 必须为 17，否则检测写入会越界。未映射时 `found_goal` 无法匹配 bowl/remote，原生 STOP 不会触发。v3 映射冒烟实测 `cat_id` 为 bottle 14、cup 13、bowl 15、remote 16 |
| VLFM | `scripts/run_vlfm_native_large600.sh` → `baselines/VLFM/run_native_large600_inner.sh`。结果在 `/media/ubuntu/D/VLN_shared/runs/VLFM/native_large600_20261216_201150` |
| ApexNav 停止判定 | 原生默认 `enable_visual_confirm_stop=false`、`camera_forward_offset_m=0`。Ranger 启动文件继续显式打开 MM 参数。原生评测不发布 `/habitat/target_confirmed`。错误批次根因见 [阶段报告](reports/objectnav_native_eval_20261220/REPORT.md#stop-audit)。修复后 Qwen3-VL 正式 600 为 SR 67.33%、SPL 34.07%，见 [apexnav_qwen3vl_formal600.json](reports/objectnav_native_eval_20261220/apexnav_qwen3vl_formal600.json) |
| MSGNav | [原生配置](baselines/MSGNav/cfg/eval_hm3d_native_large600.yaml) 保留 `set_state` 环视和 TSDF `agent_step`，一步是一次高层决策。水平视角下 TSDF 从地板下 0.2 m 起算，按地板上 0.6 m 切片。任务唯一键、续跑键和验收键都用 `list_id`。small400 的 `episode_id` 是官方序号，不能拿来验收。主指标取逐轮 `episodes.jsonl` |
| VLFM 类别 | `load_hm3d_id_to_name()` 读数据集 `category_to_task_category_id`。常规六类映射为 chair/bed/potted plant/toilet/tv/couch；small400 实测为 bottle/bowl/cup/remote。VLFM 常规 600 不重跑 |
| SG-Nav / UniGoal 容器路径 | `vln-sgnav` 与 `vln-unigoal` 未挂载 `/media/ubuntu/D/VLN_shared` 根路径。数据用 `/shared/datasets_large`，输出用 `/workspace/runs`。两容器都没有 `ip`，网关从 `docker inspect` 读取。宿主机 `scene_datasets/hm3d_v0.2` 软链指向绝对 `/media/.../hm3d`，容器内必须改链到 `/shared/datasets_large/scene_datasets/hm3d`，同时保留 episode 里的 `hm3d_v0.2` 前缀。SG-Nav 的 content 场景切片必须用 `[0:N]`，`[-1:-1]` 会得到 0 轮。CPU 复核：smoke2 为 2 轮，large600 为 600 轮，small400 为 400 轮。GLIP 导入时不要无条件 `nltk.download`，本地已有 punkt 与 tagger。UniGoal 类别任务不要配置 semantic sensor，冒烟分辨率为 640×480，内部 `frame_width/height` 用 160×120 保持 4 倍下采样。本地 Qwen 请求需限制 `num_predict`，否则可能生成到服务端 3 分钟超时。SG-Nav 原生 `/api/chat` 默认 `num_predict=1024`；未限制时一次请求可生成 7000+ token，客户端 180 s 超时后服务端仍继续生成。UniGoal `agent.step` 在 episode 结束后会自动 reset，逐轮指标必须在 reset 前快照，否则 `episode_no/time` 会被下一轮覆盖。STOP 动作以 `{'action': 0}` 传入，不能只用 `action == 0` 判断。Habitat 会把 content 内 `episode_id` 重编号，任务唯一性必须用场景、类别和起点 |
| BeliefMapNav Demo | `BELIEF_DEMO_DIR` 打开后导出第一人称 RGB 和实时体素点云俯视图。`get_pc()` 会因 `poses` 未追加而返回空，Demo 直接读 `world.extract_point_cloud()`。第三人称由动作回放离线渲染，不进入策略。Open3D `take_snapshot` 需兼容 numpy 颜色和 numpy 外参 |
| BeliefMapNav 权重 | GroundingDINO 离线需 `data/GroundingDINO_SwinT_OGC_local.py` 和本地 BERT。`data/rednet_semmap_mp3d_40.pth` 软链接到 `/media/ubuntu/D/VLN_shared/cache/beliefmapnav/` 下同名文件。[来源和校验](reports/beliefmapnav_analysis_20261220/REPORT.md#rednet)。容器内 ultralytics 8.2.31 不能加载 `sam2.1_b.pt`，改用共享缓存中的官方 SAM2 源码 `/shared/cache/beliefmapnav/sam2` 与 `configs/sam2.1/sam2.1_hiera_b+.yaml`。不要为安装 SAM2 升级 torch |
| MSGNav 模型 | [常规入口](scripts/run_msgnav_native_large600.sh) 使用宿主机 Ollama `qwen3-vl:8b-instruct-q8_0`（digest `cc61569a6185…`，Q8_0）。容器走 compose 网关访问 `*:11434`，调用原生 `/api/chat` 且 `think=false`、`temperature=0`。必须保留原图像；`OLLAMA_STRIP_IMAGES` 默认 0。多图确认请求约 3.6 万 token，宿主机 `OLLAMA_CONTEXT_LENGTH` 需 ≥65536。纯文本 `qwen3:8b` 与云端 `gpt-5.6-sol` 批次分开统计 |
| MSGNav 重复确认 | 原生 CLR 把历史选择写进提示，并写明再次选择不正确物体被禁止，但附加说明允许“非常自信”时重选；解析器不硬性拒绝已确认失败的 Object。`object_judge=no` 会写入决策记录，下一次提示并不读取该字段，上游 goatbench 同样如此。v3 cup 冒烟 `small_cup_006` 从第 44 步起位姿冻结，Object 129（coffee mug）被连续重选 456 次，确认 464 次均为 no。详见 [msgnav_cup_loop_diagnosis.json](reports/objectnav_native_eval_20261220/msgnav_cup_loop_diagnosis.json)。冷却、降权或提前失败会改变原生行为，未确认前不合入正式基线 |
| BeliefMapNav 价值体素 | Demo 调用 `get_score_map()` 时，`valid_buf_indices` 经 DLPack 后停在 CPU，而 `buf_coords()` 走 CUDA VoxelBlockGrid，日志为 `ParallelFor for CUDA cannot run on device CPU:0`。同函数还漏传 `compute_sum_similarity(..., probabilites)`。策略决策链的同类调用带 `.cuda()` 且传入 probability。价值提取失败时 Demo 曾静默改用 RGB 点云，不能当作价值体素验收 |
| BeliefMapNav Qhull | `state.py` 的 `compute_volume_and_density` 在 patch 点共面或共线时捕获 ConvexHull 异常，并把 volume/density 置 0。区域分把 volume 0 当成 inf，该区域体积项变为 0。正式 600 前缀 154 次异常，单次失败约 0.02 ms，不是主耗时。等价跳过退化点云并保持 0 值，须等 600 结束后再验证。见 [belief_formal600_perf_20261222.json](reports/objectnav_native_eval_20261220/belief_formal600_perf_20261222.json) |
| BeliefMapNav Ollama | 确认请求间隔常超过默认 keep-alive，模型会卸载。正式 600 启动后到 00:50 共加载 4 次；首次约 69 s，对应第一步 74 s 等待。当前 `/api/ps` 为空。保持加载属于工程项，不改确认协议，须等 600 结束后再验证 |

## 运行环境与数据

- 各方法的 Compose 在 `baselines/<Name>/docker-compose.yml`，镜像定义见 `shared/docker/`。上游版本见[源码记录](reports/source_versions.md)。
- 数据、权重、缓存和完整输出使用 `shared/{datasets,checkpoints,cache,runs}_large`，指向 `/media/ubuntu/D/VLN_shared/`。容器使用绝对软链时核对挂载路径。仓库内 `runs/<Name>/` 保留轻量摘要。
- 本地 LLM：用户目录 `~/.local/bin/ollama`（0.40.24），监听 `0.0.0.0:11434`，模型目录 `/media/ubuntu/D/VLN_shared/cache/ollama`。Qwen3-VL 多图请求使用 `OLLAMA_CONTEXT_LENGTH=65536`；32768 会在确认阶段 HTTP 400。`vln-*` 为 bridge 网络，容器内 `localhost:11434` 不是宿主机。SG-Nav / UniGoal 冒烟脚本在读取 `.env` 后改写为网关地址与 `qwen3-vl:8b-instruct-q8_0`。
- ApexNav 类别先验：历史 `llm/answers/llm_answer_hm3d.txt` 保留。Qwen3-VL 新缓存为 `llm_answer_hm3d_qwen3vl_q8.txt` 与 `llm_answer_hm3d_small400_qwen3vl_q8.txt`。新旧关联物体、房间和融合阈值不一致，旧 600 轮不能标为 Qwen3-VL 成绩。
- 不同 Habitat 版本存在依赖冲突。下表列上游要求或早期验证条件，具体镜像和补丁以对应 Compose、Dockerfile 和启动脚本为准。重建容器可能丢失未写入镜像的依赖。

| 方法 | 容器 | 复现时重点核对 |
|---|---|---|
| ApexNav | `vln-apexnav` | Habitat 0.3.1，ROS1 Noetic 与 catkin。视觉服务使用 `vlm.*`，与 VLFM 的模块路径不同 |
| VLFM | `vln-vlfm` | Habitat-Sim 0.2.4，`vlfm.vlm.*`，检查 PointNav 权重。open3d 与 pydantic v1 配合时需 `dash<3` |
| MSGNav | `vln-msgnav` | Habitat-Sim 0.2.5。读取 HM3D 时先解压为普通 JSON。检查 Python 的 `ollama` 包与 open_clip 权重 |
| SG-Nav | `vln-sgnav` | 上游 Habitat-Sim 0.2.4。检查 agent 补丁、GLIP 和 pytorch3d。历史 MP3D 评测依赖官方 navmesh，缺失可使测地距计算崩溃 |
| UniGoal | `vln-unigoal` | 上游 Habitat 0.2.3。文本任务从 IIN 取 episode，从 `attribute_data` 取描述，文本文件的空 episodes 属正常现象 |
| BeliefMapNav | `vln-beliefmapnav` | Habitat 0.2.5。检查 cupy-cuda11x、dash<3、setuptools 与 GroundingDINO。容器重建后需重装未进镜像的依赖。LLM 走宿主机 Ollama 网关，不走 GPT-4o |

## 历史资料索引

| 查找内容 | 资料 |
|---|---|
| 重要决策与排障过程 | [工程历史归档](reports/history/engineering-20261220.md)，按日期、方法或报错搜索 |
| 机器快照、CodeGraph、镜像、早期冒烟与兼容性 | [技术资料归档](reports/history/technical-notes-20261220.md) §2–5、§8 |
| RangerBox-CR10、PPO、D455、碰撞、Demo 和 MM 评测 | 技术资料归档 §3.0b、§6–7 及文末专题。查找 `stage416`、`ppo_ee_rpy`、`mm_v1` 或 `scheme C` |
| 入口精简与保留范围 | [架构清理](reports/architecture_cleanup_20261216.md) 和[第二阶段](reports/architecture_cleanup_phase2_20261216.md) |
| 门口通行、占据图与底盘缩放 | [通行回归](reports/mm_objectnav_1000_v1/passage_20261216/REPORT.md) 和[几何检查](reports/mm_objectnav_1000_v1/compact_geometry_20261216/REPORT.md) |
