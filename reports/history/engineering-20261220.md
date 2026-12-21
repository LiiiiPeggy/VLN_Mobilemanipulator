# 工程历史归档（截至 2026-12-20）

按日期、方法或报错检索。条目反映当时的配置，当前分工与进度见 [PROGRESS.md](../../PROGRESS.md)。

## 2026-12-20 MSGNav 模型切换与记忆整理

据用户反馈，正式批次因云端 LLM 余额不足受阻，决定将 MSGNav 及后续需要 LLM 的算法转向本地推理。12 月 18 日的云端配置仅供追溯。入口默认值见 [原生评测约定](../../MEMORY.md#native)，配置变更不能证明批次已恢复。

小物体视点冻结后，规则与长期记忆仍有待生成的旧说法。将协议集中到长期记忆，运行状态只在进度页更新。

## 2026-12-18 MSGNav 接入 + 小物体 400 冻结

**模块**：MSGNav 原生对照 / small400 view_points

**问题**：统一 0.88m/79° 相机导致 MSGNav TSDF frontier 面积为 0，无法探索；LLM `gpt-5.6-luna` 503。

**操作**：保留 MSGNav 原生相机；统一 sd=0.2 与步数帽 500；改用 `gpt-5.6-sol`；构建 large600 明文 JSON；CPU 环采样冻结 small400（400/400 ok）。UniGoal/APRR 记为不进主表。

**结论**：MSGNav 标为 adapted 协议（无 STOP / set_state）；冒烟产生有效 Step+LLM 后自动开正式批。

**相关**：`reports/objectnav_native_baselines_20261216/REPORT.md`；`scripts/run_msgnav_native_large600.sh`

---

## 2026-12-16 论文方向切换：原生 Habitat ObjectNav 对照

**模块**：评测协议 / 清单 / baseline 复用

**问题**：组会要求仿真改为无机械臂实体的原生视点评测；原 MM formal600 / Compact / passage 不再作为论文主实验。

**操作**：冻结 `objectnav_native_hm3dv2_large600_v1`；构建 `v2_native_large600` 过滤数据集；ApexNav 历史全量 val 按起点对齐复用 600；统一 `success_distance=0.2`；启动 VLFM 原生 large600；小物体视点待生成。

**结论**：常规 600 协议与官方 HM3D-v2 一致；ApexNav 常规可直接出表（SR 73.33%）；VLFM 旧 full_val（v1/未满/默认 0.1）不可直接填表。MM 资产保留、任务暂停。

**相关**：`PROGRESS.md`；`reports/objectnav_native_baselines_20261216/`；`MEMORY.md` §3.0c

---

## 2026-12-16 架构清理收口（A/B·gimbal recovery·overlay·旧队列）

**模块**：reverse_planning / blocked recovery / inflation overlay / host queue

**问题**：Scheme A/B 与 gimbal recovery、多档 overlay 仍可误用；`budget_ab150` 队列空等 formalgimbal 28 天。

**操作**：SIGTERM 停队列并删临时日志；删除 `scheme_b_*` 与 gimbal_look_down recovery；overlay 仅留 soft030；gitignore 覆盖 runner 临时态。

**结论**：正式 C + soft030 + PPO LOOK 行为不变；架构清理阶段结束。

**相关**：`reports/architecture_cleanup_phase2_20261216.md`

---

## 2026-12-16 架构收敛执行（删退役入口 + 分支 develop）

**模块**：Git / 正式入口 / 诊断脚本

**问题**：并列 agentA/B 与 integrate_defaults（9999/z040）易误用；诊断分支与 scale070 并列。

**操作**：合入诊断有效提交；归档 tag `archive/mm-formal600-diagnose-20261210`；统一开发分支更名为 `develop`；删除退役 compose/runner/`run_integrate_defaults.env` 及一次性 hy1/agent/9999 诊断脚本；runner 默认对齐 formal；六 baseline 保留。

**结论**：正式唯一面可运行；历史靠 Git/tag/`reports/`；不改机器人尺寸与导航算法。

**相关**：`reports/architecture_cleanup_20261216.md`；`MEMORY.md` §3.0b

---

## 2026-12-16 架构精简审计（未删码）

**模块**：运行入口 / compose / defaults

**问题**：正式路径外仍并列 agentA/B、integrate_defaults（9999）、多 overlay/lists，易误用。

**操作**：盘点入口；`AGENTS`/`MEMORY` 收口为「正式唯一面」；标注待确认删除项；**未删文件**。

**结论**：架构冗余主要是退役未收口 + 过时 defaults；同日已按用户确认执行删除（见上条）。

**相关**：`MEMORY.md` §3.0b；`PROGRESS.md`

---

## 2026-12-16 CodeGraph 启用

**模块**：工程工具 / Agent 代码定位

**问题**：大仓内函数与调用链靠纯 `rg` 成本高。

**操作**：本仓 `codegraph init/index`；CLI `codegraph` 1.1.3；索引落 `.codegraph/`（gitignore）。

**实测**：`status` ≈8600 files / 15 万 nodes / 32 万 edges，index up to date。

**结论**：Agent 查符号优先 CodeGraph；不替代四文件工程记忆；DB 不进 Git。

**相关**：`AGENTS.md` 任务执行；`MEMORY.md` §3.0

---

## 2026-12-13 representative demos freeze

**模块**：Demo 可视化；失败瓶颈归纳（无导航改码）

**问题**：fix30 提速但 MM 未升，需看清卡点。

**操作**：从 fix30 选 10 案；`SAVE_DEMO_FRAMES=1` 重跑；整理第三人称 Demo+关键帧；对照 fix30 STOP 证据。

**实测**：sofa 成功稳定；chair_076/chair_fill_087 重跑分歧已记录；主瓶颈为碰撞接近与确认/误检。

**结论**：冻结 `76d3fd8` Demo 集；不建议新开 600；不扩展臂主动朝向。

**相关**：`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/REPORT_REPRESENTATIVE_DEMOS.md`

---

## 2026-12-13 LOS verify + approach blacklist + fix30

**模块**：`searchObjectPath` LOS；`exploration_fsm` ReachConfirmLook；`reverse_planning`；fix30 配对

**问题**：LOS 后 bed_092 等同目标 soft_reach↔LOOK 耗尽再 SEARCH，Hybrid `already_at_goal`×266 空转；259 口径 plant/+2 表述不清。

**操作**：confirm-look 耗尽拉黑 stand-off 并暂时抑制全部 object-nav；Hybrid 同 XY already_at_goal 冻结；统一 `offline_reeval_259_unified.json`；seed=20261213 固定 30 轮配对。

**实测**：bed_092 400/646s→82/59s、already=0；fix30 MM 3→2、观测 3→6、均耗时 619→269s、already 475→11；`MAP_SYNC=0.05` 无回归。

**结论**：工程自旋与效率改善；MM 未升——不建议据此新开正式 600。

**相关**：`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/REPORT_LOS_VERIFY_FIX30.md`

---

## 2026-12-09 formal_freeze replace27（补齐非法起点）

**模块**：spawn 替换；正式清单；bed_007 STOP 离线诊断

**问题**：573/600 合法后余 27 非法；需同场景同楼层同类别补齐且不改导航。

**操作**：ObjectNav 池 + >2 m navmesh + 同楼层随机/合法 peer 邻域；固定种子；保留 Episode ID；bed_007 证据对照 GT。

**实测**：27/27 替换成功；清单 600 合法；场景计数不变；bed_007 为楼梯→bed 误检。

**结论**：正式数据集侧可冻结；等用户确认再开 600。

**相关**：`reports/mm_objectnav_1000_v1/formal_freeze_v1/REPORT_REPLACE27.md`

---

## 2026-12-08 formal_freeze（600 spawn + stuck 回退 + 配置冻结）

**模块**：spawn 校验/修复；exploration_fsm；reverse_planning；formal defaults/list

**问题**：stage410d z040 spawn 未在 stage416 z030 下全量验合法；ffa7afa 成功 TURN 复位 stuck → chair_083 近物 L/R 空转；正式清单/模型默认需冻结。

**操作**：按场景复用 Habitat 做 600 初始化检查（方案 A yaw→XY≤2 m）；写 stage416 清单与 spawn；stuck 计数局部回退原生 XY，保留 NearObjectStuck×2.5；Hybrid 冻结去 map 解锁；env/batch 钉 stage416。

**实测**：合法 573/600（未修 27，待用户决策）；bed_007 NearObjectStuck→REACH；chair_083 仍预算耗尽未确认。

**结论**：配置可冻结；全量 600 仍被 27 非法 spawn 阻塞。不自动开正式批。

**相关**：`reports/mm_objectnav_1000_v1/formal_freeze_v1/REPORT.md`

---

## 2026-12-08 nav_term_fix（终止误标 / STUCKING 早停）

**模块**：exploration_fsm / mm_evaluator / ingest / reverse_planning

**问题**：smoke12 零步被标 target_not_found；5× unconfirmed_planner_stop 多为 STUCKING/NO_FRONTIER；成功转向被计 stuck；Hybrid 冻结后难恢复。

**操作**：非法 spawn 分桶；stuck 计数动作感知 + NearObjectStuck thr=soft×2.5；冻结有界重评；large600 元数据审计并标记 sofa_009/plant_013。

**实测**：init 复验穿透确认；bed_007 复测无 FINISH、满 400；chair_083 本轮未 MM 成功。

**结论**：终止口径与早停工程 bug 已收敛；平台/感知局限保留。正式 600 不自动开。

**相关**：`reports/mm_objectnav_1000_v1/nav_term_fix_v1/REPORT.md`

---

## 2026-12-08 Exec efficiency（重复拒动 / Hybrid 冻结）

**模块**：apexnav_real_episode / reverse_planning

**问题**：compact z030 后 fill_086 仍 FORWARD 连拒且 Hybrid 锁死；过激解锁又毁掉 chair_083 MM。

**操作**：FORWARD 仅零位移满拒计入 streak；opposite_turn 限流；`hybrid_dead_until_move`；确认扫掠非耗时瓶颈。三案例 3epe + smoke12。

**实测**：fill blocked 87.8%→55%；083 MM 成功；009 持平；smoke12 MM 1/12。

**结论**：执行适配小修有效；正式 600 不自动开。

**相关**：`reports/mm_objectnav_1000_v1/exec_efficiency_v1/REPORT.md`

---

## 2026-12-08 Compact PPO Stage4.16（model_18000）

**模块**：habitat_rangercr10 / PPO primitives

**问题**：model_9999+raise z040 臂/夹爪水平外伸导致真实碰撞阻塞（fill_086/chair_009 gripper 主导）。

**操作**：核对 stage416 117D/8D/0.25 + stage416 home；切换 `run_mm_formal_defaults.env`；重生 raise/LOOK/chassis primitive；FK 对比后否决纯 z000（相机过低），采用 z_hold=0.30；cam offset 0.65→0.52；三案例回归。未改 Hybrid C / 膨胀 / mm_v1 / v1.2.2。

**实测**：TCP_xy −18%；gripper/camera 碰撞大降；chair_083 MM 成功；blocked 主体转 base_link；chair_009 blocked% 74→49 仍未 STOP。

**结论**：紧凑构型从本体减少外伸碰撞有效；窄廊底盘贴障仍是主瓶颈。正式 600/小400 未开。

**相关**：`reports/mm_objectnav_1000_v1/compact_ppo_stage416_v1/REPORT.md`

---

## 2026-10-29 仓库初始化与源码导入

**模块**：umbrella / baselines

**问题**：需在单仓管理六套 ObjectNav/VLN baseline，同时与 NBV、LocoManip 等工程共存于同一 A6000 主机。

**操作**：

- 创建 `/home/ubuntu/locomani/VLN_Mobilemanipulator`，远程 `git@github.com:LiiiiPeggy/VLN_Mobilemanipulator.git`。
- 克隆六套上游到 `baselines/`，记录 SHA 于 `reports/source_versions.md`。
- 配置 `.gitignore`（权重、数据集、缓存、嵌套 `.git`）。
- `shared/{datasets,checkpoints,cache,runs}_large` 软链至 `/media/ubuntu/D/VLN_shared/...`（根分区空间紧张）。

**实测结果**：

- SHA 与报告一致（见 `reports/source_versions.json`）。
- 宿主机：Ubuntu 22.04.5、RTX A6000、Driver 550.163.01、Docker 27.3.1。
- 他人容器 `nbv_fkie` 等仍在运行；未改动。

**结论**：导入阶段完成；**不等于**任何 baseline 可运行。大数据必须走 D 盘。

**相关**：`reports/source_versions.md`、`.gitignore`、`shared/`

---

## 2026-10-29 剥离嵌套 .git

**模块**：Git

**问题**：各 baseline 自带 `.git`，与 umbrella 冲突；且 `.gitignore` 的 `**/.git/` 会使嵌套历史无法被 umbrella 跟踪源码。

**操作**：编写并执行 `scripts/strip_nested_git.py`（先记录 SHA，再删除 `baselines/*` 下嵌套 `.git`）。

**实测结果**：`find baselines -name .git` 为空；写出 `reports/source_versions.json`。

**结论**：源码改由 umbrella 单一 Git 管理；上游 URL/SHA 以 `reports/source_versions.*` 为准。若需再同步上游，应重新 clone 到临时目录后按文件同步，而不是恢复嵌套仓库。

**相关**：`scripts/strip_nested_git.py`、`reports/source_versions.json`

---

## 2026-10-29 Docker 脚手架（未 build）

**模块**：Docker

**问题**：六套 Habitat/PyTorch 版本互斥，需独立 compose，并允许共享兼容镜像。

**操作**：新增

- `shared/docker/Dockerfile.habitat024`（VLFM 类，CUDA 11.7 + torch 1.12）
- `shared/docker/Dockerfile.habitat025`（MSGNav 类，CUDA 11.8 + torch 2.0 + habitat-sim 0.2.5）
- `shared/docker/Dockerfile.apexnav`（ApexNav，CUDA 12.1 + torch 2.5）
- `shared/docker/Dockerfile.lite`（APRR 等轻量审计）
- 六个 `baselines/<Name>/docker-compose.yml`（独立 `name:` / `container_name: vln-*`）

**实测结果**：文件就位；`docker images` **无** `vln-*`；**无**对应容器。Dockerfile 中部分 `pip install ... || true` 表明依赖安装仍是草稿。

**结论**：仅达到「编排草稿」，未达 `CONTAINER_READY`。SG-Nav（文档 0.2.4）与 UniGoal（文档 0.2.3）暂挂 `vln-habitat025`，**版本映射待校正**后再 build。

**相关**：`shared/docker/`、`baselines/*/docker-compose.yml`、`PROGRESS.md`

---

## 2026-10-29 建立轻量工程记忆

**模块**：文档 / Agent 协作

**问题**：多会话 Cursor 需恢复进度、避免重复安装与误改 NBV/他人环境。

**操作**：按 NBV_Mobilemanipulator 同构四文件落地 `AGENTS.md`、`MEMORY.md`、`PROGRESS.md`、本文件；内容以当时代码/Git/Docker/磁盘证据为准，不把计划写成完成。

**实测结果**：四文件可读；与 `baselines/`、`shared/docker/`、空 `runs/`、无 `vln-*` 镜像一致。

**结论**：后续会话任务开始必读 `AGENTS.md` + `PROGRESS.md`；状态变更只改变化项。

**相关**：四记忆文件；参照 `/home/ubuntu/locomani/NBV_Mobilemanipulator/AGENTS.md`

---

## 2026-10-31 habitat025 libOpenGL + VLFM 软链挂载 / 单 episode

**模块**：Docker / VLFM / MSGNav

**问题**：

1. `habitat_sim` 0.2.5 容器缺 `libOpenGL.so.0`。
2. VLFM `data/*` 大量绝对软链指向 `/media/ubuntu/D/VLN_shared/...`，容器内原先未挂载同路径导致场景/权重解析失败；GroundingDINO 权重链还二次指向未挂载的 NBV 路径。
3. `docker compose --force-recreate` 会清掉此前装在可写层的 VLFM 运行时 pip 包。

**操作**：

- `Dockerfile.habitat025` 增加 `libopengl0` / `libglvnd0` / `libgles2`；`DOCKER_BUILDKIT=1 docker build --network=host`（空 proxy build-args）→ `vln-habitat025:build` 再 tag `latest`；recreate `msgnav`（及 sgnav/unigoal）。
- VLFM compose 增加 `- /media/ubuntu/D/VLN_shared:/media/ubuntu/D/VLN_shared`；GD 权重改挂 `/shared/weights/grounding_dino`。
- 本地克隆 git 依赖到 `D/.../cache/vlfm_src` 后容器内 `pip install -e`；离线补 `bert-base-uncased` / `blip2_pretrained.pth` / `eva_vit_g.pth`；四 VLM 后台进程日志落 `D/.../runs/VLFM/vlm_servers/`。
- `python -m vlfm.run habitat_baselines.test_episode_count=1`。

**实测结果**：

- habitat025 rebuild **EXIT:0**（`runs/_build/habitat025_rebuild.log`）；smoke：`habitat_sim 0.2.5` + `libOpenGL.so.0 OK`。
- VLFM 单 episode **EXIT:0**；SR=0（`false_positive`）；日志 `/media/ubuntu/D/VLN_shared/runs/VLFM/single_episode_20261031_234730.log`；摘要 `runs/VLFM/single_episode_20261031_234730_summary.md`。

**结论**：025 OpenGL 与 VLFM 路径挂载问题已关闭；VLFM 升至 `SINGLE_EPISODE_OK`（任务成功与否另计）。运行时依赖需 bake 进镜像以免 recreate 丢失。

**相关**：`shared/docker/Dockerfile.habitat025`、`baselines/VLFM/docker-compose.yml`、`runs/_build/habitat025_rebuild.log`、`runs/VLFM/`

---

## 2026-11-01 VLFM deps bake-in + ApexNav Dockerfile 对齐

**模块**：Docker / VLFM / ApexNav

**问题**：VLFM 运行时包在 recreate 后丢失；open3d 拉 dash 4.x 与 pydantic 1.x 冲突；ApexNav 仍为占位镜像。

**操作**：

- `docker commit` `vln-vlfm` → `vln-habitat024:latest`/`build`（含 runtime deps + `dash<3`）。
- 确认 VLM 12181–12184；重跑单 episode；摘要 `runs/VLFM/single_episode_status.md`。
- `Dockerfile.apexnav` 对齐 024/025（空 proxy、Aliyun apt/pip、libopengl0/libglvnd0、跳过 lavis）；后台 `docker build -t vln-apexnav:build`。

**实测结果**：

- 镜像 ID `fe6b1ca643fd`；单 ep 再确认 EXIT:0 / SR=0 false_positive（`single_episode_20261101_001121.log`）。
- ApexNav build 拉取 CUDA base 中（见 `runs/_build/apexnav_build.log`）。

**结论**：VLFM 依赖已固化进 habitat024；ApexNav 正式构建进行中。

**相关**：`shared/docker/Dockerfile.apexnav`、`runs/VLFM/single_episode_status.md`

---

## 2026-11-01 MSGNav deps + API + 单 episode 阻塞于 open_clip

**模块**：MSGNav / Docker / API

**问题**：MSGNav 需 HiPart/pytorch3d/CLIP、HM3D 路径、LLM API；上游 `const.py` / `explore_utils_concept.py` 含占位或硬编码密钥；ObjectNav 官方为 `.json.gz` 而评测用 `json.load`；单 ep 还需 open_clip DFN5B 权重。

**操作**：

- 容器内装 deps 后 `docker commit` → `vln-habitat025:msgnav-deps`；compose 钉该 tag，并挂载 `/media/ubuntu/D/VLN_shared` + `env_file: .env`。
- 密钥改为环境变量；删除源码中硬编码 key；`.env.example` 入库；冒烟确认 `gpt-5.6-sol`（`gpt-5.5` 404）。
- 修正 `cfg/eval_hm3d.yaml` 场景/episode/SAM 路径；新增 `cfg/eval_hm3d_single_ep.yaml`；gunzip ObjectNav content → D 盘 `content_json`。
- 跑 `run_hm3d_evaluation.py -cf cfg/eval_hm3d_single_ep.yaml --specific 0`。

**实测结果**：

- deps/API：`runs/MSGNav/deps_status.md`（hipart/pytorch3d/clip OK；API OK）。
- 单 ep：YOLO/SAM 加载成功；`open_clip` 拉 `apple/DFN5B-CLIP-ViT-H-14` 时 `huggingface.co` `Network is unreachable` → EXIT:1（`runs/MSGNav/single_episode_status.md`）。
- 缓解：容器内 `HF_ENDPOINT=https://hf-mirror.com` 预拉至 `/shared/cache/huggingface`（下载进行中，未完成前不得宣称 MODEL_LOADED）。

**结论（当时）**：MSGNav=`DEPENDENCIES_READY`；单 ep 一度阻塞在 open_clip 权重拉取。后续用 HF 镜像预拉后已跑通（见下条）。

**相关**：`baselines/MSGNav/`、`runs/MSGNav/deps_status.md`、`runs/MSGNav/single_episode_status.md`

---

## 2026-11-01 MSGNav 单 episode 跑通

**模块**：MSGNav

**问题**：上一轮 open_clip DFN5B 直连 HuggingFace 失败。

**操作**：`HF_ENDPOINT=https://hf-mirror.com` + `HF_HOME=/shared/cache/huggingface` 预拉；停 VLFM VLM 腾 GPU；`run_hm3d_evaluation.py -cf cfg/eval_hm3d_single_ep.yaml --specific 0`。

**实测结果**：EXIT:0；场景 `zt1RVoi7PcG` / chair；SR/SPL=0（miss，非崩溃）；日志 `.../single_episode_20261101_012834.log`。

**结论**：MSGNav → `SINGLE_EPISODE_OK`。API 用 `gpt-5.6-sol`（本地 `.env`）。

**相关**：`runs/MSGNav/single_episode_status.md`

---

## 2026-11-01 ApexNav 正式镜像 rebuild（numpy pin）

**模块**：ApexNav / Docker

**问题**：`habitat-baselines` 把 numpy 升到 2.0.2/1.26.4，habitat-sim 0.3.1 import 崩；另 GitHub `git clone` TLS 失败。

**操作**：

- `Dockerfile.apexnav`：本地 tarball `COPY` habitat-lab v0.3.1；`pip install -e habitat-baselines --no-deps` + 手工 deps（`moviepy==1.0.3`）；`--force-reinstall --no-deps numpy==1.23.5 numba==0.60.0`。
- build → tag `:latest` → `compose up -d --force-recreate` → smoke。

**实测结果**：

- EXIT:0；镜像 `118284656358`（24.2GB）；smoke `1.23.5 0.3.1 2.5.0+cu121 True`。
- 状态 → `DEPENDENCIES_READY`。

**结论**：正式 ApexNav 镜像可用；应用权重/VLM/单 ep 仍待做。

**相关**：`shared/docker/Dockerfile.apexnav`、`runs/_build/apexnav_status.md`、`runs/_build/apexnav_rebuild.log`

---

## 2026-11-01 ApexNav 单 episode（ROS + VLM）

**模块**：ApexNav

**问题**：评测硬依赖 ROS1 Noetic + catkin `exploration_manager`；正式镜像为 Jammy、无 ROS；绝对软链需挂 `/media/ubuntu/D/VLN_shared`；Noetic `cv_bridge` 需 py3.8 boost，与 conda py3.9 冲突。

**操作**：

- compose 增加同路径挂载；补 mp3d `v1` 软链；装 LAVIS/GD/MobileSAM（`transformers==4.26.1`，numpy 钉死）。
- 从 **`nbv-fkie:noetic` 镜像**（非运行中容器）拷 `/opt/ros/noetic` + focal `.so`；`catkin_make` 出 `exploration_node`。
- VLM 12181–84 离线 HF bert；`habitat_publisher` 改为手写 `sensor_msgs/Image`（免 cv_bridge）。
- `habitat_evaluation.py --dataset hm3dv2 test_epi_num=0`；`docker commit` → `:single-ep-deps`。

**实测结果**：

- bed episode **Result: success**；SR=100%、SPL=70.06%、SoftSPL=69.35%、dtg=0.0556。
- 镜像 `50e76a268b26`；日志 `runs/ApexNav/single_episode_20261101_retry4.log`；`nbv_*` 未动。

**结论**：ApexNav → `SINGLE_EPISODE_OK`。Jammy+Focal Noetic 叠法可跑通但脆弱，长期宜专用 ROS/Noetic 基座 Dockerfile。

**相关**：`runs/ApexNav/single_episode_status.md`、`baselines/ApexNav/habitat2ros/habitat_publisher.py`、`baselines/ApexNav/docker-compose.yml`

---

## 2026-11-01 移动机械臂适配只读分析（VLFM/ApexNav/MSGNav）

**模块**：适配规划 / reports

**问题**：三套 `SINGLE_EPISODE_OK` 后需明确接 RangerBox-CR10（EE-D455 + REMANI）的代码锚点与最小改动面，避免误改上游评测协议。

**操作**：只读追踪三套 camera→state→action→stop；对照 `NBV_Mobilemanipulator` REMANI 接口与 `LocoManip_Lab` TCP（未改相邻仓）。

**实测结果（分析结论）**：

- VLFM：0.88 m/0°；12 步环视计费；STOP ρ&lt;0.9 vs Habitat success 0.1。
- ApexNav：0.88 m 硬编码；26 步 init 计费；habitat2ros topic 为最低成本实机钩子；success 0.2。
- MSGNav：1.5 m/−30°；连续 `set_state`；7 视角环视不计步；success 1.0 m。
- REMANI：`/ee_goal` + align FK/TF≈0.42 m Z；无 collision bool。

**结论**：优先 ApexNav topic 替换 → VLFM adapter → MSGNav 执行器；详见报告（**未实现**）。

**相关**：`reports/mobile_arm_adaptation_analysis.md`、`reports/baseline_validation.md` §7

---

## 2026-11-01 三套主线固定 8-ep 小批量（BATCH_OK）

**模块**：VLFM / ApexNav / MSGNav 评测 harness

**问题**：单 ep 通过后需可复现小批量；ApexNav 脚本误用 `vlfm.vlm`；MSGNav `NN_<scene>.json` 与 `listdir`+`shuffle` 导致 `--specific` 错位/崩溃；沙箱写 D 盘需容器内 runner。

**操作**：

- 容器确认：`vln-apexnav:single-ep-deps`、`vln-habitat024:latest`=`fe6b1ca643fd`、`vln-habitat025:msgnav-deps`。
- ApexNav：改用 `python -m vlm.{detector,itm,segmentor}.*`；`run_batch8_inner.sh`；ep0 校验后跑 0..7。
- VLFM / MSGNav：同模式容器内 runner；MSGNav 修 sorted/`--specific` 跳过 shuffle、剥离数字前缀；成功判定对齐 `Success rate by distance: 100.00`。
- 顺序独占 GPU：ApexNav → VLFM → MSGNav。

**实测结果**：

| Baseline | 完成/崩溃 | 任务成功 | SR / SPL | 峰显存 |
|----------|-----------|----------|----------|--------|
| ApexNav | 8/0 | 6/8 | 75% / ~58% mean | 12912 |
| VLFM | 8/0 | 2/8 | 25% / 0.1164 | 19356 |
| MSGNav | 8/0 | 3/8 | 37.5% / ~20.7 | 16507 |

证据：`runs/*/batch_8ep_status.md`；D `.../runs/batch_20261101/`。

**结论**：三套均 `BATCH_OK`（≥5/8 无崩溃）。任务 SR 偏低属算法/API 质量，非基础设施失败。

**相关**：`scripts/run_*_batch8.sh`、`baselines/*/run_batch8_inner.sh`、`reports/baseline_validation.md` §1–4

---

## 2026-11-02 共享数据缺口关闭（UniGoal / SG-Nav）

**模块**：`/media/ubuntu/D/VLN_shared` 数据集盘点

**问题**：清单曾把 UniGoal text-goal、instance 权限、全量 MP3D 标为待办；需按用户决策收敛。

**操作 / 核实**：

- 用户重下并替换 `datasets/textnav/val/val_text.json.gz`（mtime 2026-11-02）；`episodes=[]` 但 `attribute_data`=795。对照 UniGoal 代码：text 模式仍跑 IIN episode，按 `goal_key` 取文本 → **空 episodes 正常**；与 IIN val 1000 ep 的 `goal_key` 全对齐。
- instance_imagenav：用户已 `chmod`；宿主机可读；content=36。
- MP3D：维持现有 11 个 val `.glb`（对齐 objectnav mp3d val）；**不下载全库**；**不考虑跨楼层数据集**。

**结论**：公开大数据强制下载项清空；SG-Nav/UniGoal 下一阶段是 Habitat 版本对齐与挂载/软链，不是缺文件。

**相关**：`reports/manual_downloads.md`、`PROGRESS.md`、`MEMORY.md` §7

---

## 2026-11-02 Habitat Ranger+CR10 运动学 Demo（混合路径）

**模块**：`adapters/habitat_rangercr10/`

**问题**：要在现有 Habitat HM3D 中做 Ranger+CR10 可视化/运动/末端 RGB-D，且不破坏已通过 baseline。现网镜像均无 Bullet；URDF 需要 Bullet。

**操作**：

1. 自 `vln-apexnav:single-ep-deps` 克隆 `vln-rangercr10`，conda 安装 `habitat-sim=0.3.1=*headless_bullet*` → `built_with_bullet=True`，commit 为 `vln-rangercr10:bullet`（不覆盖 baseline tag）。
2. Bullet 容器 Windowless EGL 失败；`vln-apexnav` nobullet 仍可渲场景。
3. 交付混合 Demo：宿主机 MuJoCo（`env_isaaclab5`）FK+机器人网格；`vln-apexnav` 读 `fk_poses.json` 渲 EE RGB-D；拼图落 D 盘。
4. MuJoCo Teleop PPO smoke：117/8/3hist，`model_5999.pt` @ `1973cb4`。
5. ApexNav 闭环代码骨架保留，本轮 `deferred`。

**结论**：最低验收（入场/运动/动态相机）以**运动学混合 Demo**达成；不得写成全身动力学。URDF-in-Habitat 与 ApexNav 闭环待 EGL 修复。

**相关**：`reports/habitat_rangercr10_integration.md`、`runs/habitat_rangercr10/INDEX.md`

---

## 2026-11-03 EGL ICD 修复与原生 Habitat URDF

**模块**：`vln-rangercr10:bullet` + `adapters/habitat_rangercr10`

**问题**：Bullet 容器 Windowless EGL 失败，URDF 无法在 Habitat 内可视化。

**根因**：对比 `vln-apexnav` 后发现 `/usr/share/glvnd/egl_vendor.d/10_nvidia.json` 在 rangercr10 中为 **0 字节**（疑似 conda 换 headless_bullet 副作用）；GPU/capabilities 本身正常。

**操作**：

1. 恢复 ICD JSON；加入 `ensure_egl_icd.sh`；`docker commit` 更新 `vln-rangercr10:bullet`（不碰 baseline 镜像）。
2. 最小 RGB-D 通过后加载 URDF（52 links），跑 `kinematic_demo`（运动学）。
3. `apexnav_bridge` 有界脚本闭环（ApexNav 动作 ID + EE 反馈）。
4. PPO Habitat 探针明确 `probe_only_not_integrated`；权重仍 `model_5999.pt`。
5. 脚本以 `summary.status` 验收，容忍 close() rc=134。

**结论**：EGL→原生机器人/相机→ApexNav 运动学闭环 已独立达成；PPO 迁移另案。

**相关**：`reports/habitat_rangercr10_integration.md`

---

## 2026-11-03 真实 ApexNav planner → Ranger+CR10 多步闭环

**模块**：`adapters/habitat_rangercr10`

**问题**：需用真实 ApexNav 感知/地图/规划驱动 Habitat 中 Ranger+CR10，且初始 D455≈0.88 m 水平朝前（URDF FK）。

**操作**：

- 适配层：`ros_dynamic_publisher`（分开发布 base/EE）、`pointcloud_dynamic`、`apexnav_real_episode`、`initial_camera_pose`；`ARM_APEXNAV_INIT` 关节搜索钉扎。
- 孤立 ROS master `:11312`（不碰主机 NBV `:11311`）；rangercr10 内 `ln -sfn` `/workspace/ApexNav`；VLM 用本地 HF/TORCH cache + bert 目录软链；groundingdino 权重改为 D 盘实文件。
- 跑有界 Episode：HM3D TEEsavR23oF / chair，max_steps=12。

**实测结果**：

- 运行 `real_20261103_120649`：`scripted_policy_used=false`，12 个 `/habitat/plan_action`，ITM 有值，终止 `step_budget_exhausted`，未宣称成功。
- 初始相机 AGL≈0.870 m，角误差&lt;5°；LOOK 标明臂适配。
- `Simulator.close()` 仍可能 abort；任务以 summary 为准。
- 中心 patch 点云“一致性”随运动漂移≈步长，仅作代理诊断，非正式静态路标跟踪。

**结论**：最低验收（真实 planner 多步寻物尝试 + 可复现证据）达成；非 PPO、非批量 benchmark。

**相关**：`reports/habitat_rangercr10_integration.md`、`.../apexnav_real/real_20261103_120649/`

---

## 2026-11-03 姿态修复 + 论文风 Demo + 正式规划阶段

**模块**：`adapters/habitat_rangercr10`

**问题**：Demo 中机器人倾倒/穿模；第三人称易被挡；布局缺在线占据图；先前 12 步仅 FSM 初始化环视。

**操作**：

1. 根因：缺 Z-up→Y-up 根旋转 → 加 `Ry(-90)*Rx(-90)`；轮贴地 `snap_wheels_to_floor`；`find_adapted_start` 避开床柜（标 adapted）。
2. 第三人称后上方跟随 + 距离/高度回退避墙；`demo_compose` 16:9；`map_listener` 订阅 `/grid_map/*`。
3. `max_steps≥36`；phase 区分 `init_lookaround` / `explore_planner`；重标定 `ARM_APEXNAV_INIT`。

**实测结果**（`real_20261103_124521`）：

- 直立：`up_dot_hab_y=1.0`，轮高差≈1.6 mm；出生偏移≈1.8 m，`adapted_episode=true`。
- 26 步 init + 1 步 explore：`callActionPlanner` 返回 `NO_COVERABLE_FRONTIER`→STOP；地图有 occupied/free/unknown 消息。
- Demo：`demo/apexnav_ranger_paper_demo.mp4`；未宣称寻物成功。

**结论**：姿态与 Demo 验收达标；正式规划已进入但本场景 frontier 不足早停——后续换开阔 Episode 验证多步 FWD。

**相关**：`reports/habitat_rangercr10_integration.md`、`.../apexnav_real/real_20261103_124521/`、`.../pose_fix_20261103/`

---

## 2026-11-03 相机 FK / LOOK / free-space（不接新 PPO）

**模块**：`adapters/habitat_rangercr10`

**问题**：需区分初始视角错误 vs LOOK 遮挡；核对 LocoManip 新默认臂；解释 ApexNav free≈0。

**操作**：

- 只读 LocoManip HEAD `b0a536f` 的 `ARM_DEFAULT`（stage 4.10）；**不改**其训练、**不换** stage45j 权重。
- Habitat 诊断 `camera_view_diag.py`：对比 legacy / 4.10 / 旧搜索构型；INIT vs TURN_DOWN/UP。
- LOOK 改为 joint3（j5 在 L410 俯仰增益≈0）；符号按实测标定。
- 适配层 `ARM_DEFAULT`/`ARM_APEXNAV_INIT` 同步为 4.10 默认；光学高度容差放宽（TCP 0.88 vs D455≈0.78）。

**实测**：

- 4.10：光学水平，AGL≈0.78 m，near≈1.9%；DOWN near≈56%（执行诱发）；UP near≈1.9%。
- 先验闭环 free≈6 → NO_COVERABLE_FRONTIER：近场遮挡 + 狭窄出生 + frontier 空。

**结论**：初始视角以 4.10 默认为准；不因凑 0.88 光学高度改回搜索怪姿。新 PPO 另案钉扎。

**相关**：`.../camera_view_diag_20261103_132939/`、`reports/habitat_rangercr10_integration.md`

---

## 2026-11-04 Stage 4.10d 共钉扎 + MuJoCo PPO + ApexNav 多步探索

**模块**：`adapters/habitat_rangercr10` / LocoManip 只读同步

**问题**：需用 Stage 4.10d（顶装 D455 + 新默认关节 + `stage410d_ppo`）替换旧侧装/中间构型与 stage45j 混用；修复 LOOK/地图 free；争取真实多步探索。

**操作**：

1. 只读核对 LocoManip `rangercr10-teleop` @ `ec5fd65` / HEAD `2d6d1f5`；同步 URDF 到 D 盘 pin + `VERSION_stage410d.json`；`constants.ARM_DEFAULT` 对齐。
2. MuJoCo：`teleop_eval` drift/modes/coverage(`4.10`) + `check_self_collision --box 4.10`（不改训练代码）。
3. Habitat：`camera_view_diag`；FK 对比 Hab≈0.857 vs MuJoCo≈0.880；LOOK joint3；高度容差 2.5 cm；禁止高度追逐。
4. ApexNav：spawn 接触阈值放宽；默认更开阔 `Dd4bFSTQ8gi` eid=5；ROS `:11312`。
5. PPO–Habitat 探针改钉 stage410d，明确非成功。

**实测结果**：

- MuJoCo PPO 短测产物：`ppo_stage410d_mujoco_20261104_113929/`。
- 相机：INIT/DOWN/UP near=0；mosaic/report 落盘。
- TEEsav：free≈169 但仍 `NO_PASSABLE_FRONTIER`（1 explore STOP）。
- Dd4bFSTQ8gi：50 步，explore 24（MOVE_FORWARD×4 + TURN_LEFT×20），`step_budget_exhausted`；Demo mp4 已生成。
- PPO→Habitat：仍 blocked_by_observation_mismatch。

**结论**：P0/P1 达成；P2 在开阔 ep 达成真实多步规划与前进；P3 不阻塞。勿混 stage45j URDF/偏置。

**相关**：`reports/habitat_rangercr10_integration.md`、`.../apexnav_real/20261104_114652/`、`.../camera_view_diag_stage410d_20261104_114102/`

---

## 2026-11-04 Demo 统一 7 Hz + 白底占据图

**模块**：`adapters/habitat_rangercr10` Demo 采集/合成

**问题**：原论文风视频为每 planner 步 1 帧（ffmpeg 2 FPS），运动跳变；右下角地图为深色底，不适合论文图。

**操作**：

- `map_style.py` + `map_listener`：白底/浅灰自由/深色障碍/蓝机器人/橙轨迹。
- `demo_7fps_from_run.py`：按 `actions.jsonl` 时间戳 7 Hz 时间线；Habitat 插值重渲染第三人称与 EE；检测与地图内容 hold 最近真实更新；白底 remap + 轨迹叠加。
- 保留原 `apexnav_ranger_paper_demo.mp4`；新输出 `apexnav_ranger_paper_demo_7fps.mp4`。

**实测**（`20261104_114652`）：ffprobe **7/1**，300 帧，≈42.86 s；det≈1.17 Hz，map 内容≈0.30 Hz，显示 7 Hz；`not_ffmpeg_speedup_of_2fps=true`。

**结论**：三画面同步 7 FPS 达标；未改 PPO/规划器。

**相关**：`scripts/run_demo_7fps.sh`、`demo/demo_7fps_rates.json`、`reports/habitat_rangercr10_integration.md`

---

## 2026-11-04 ApexNav 频繁转向与膨胀/足迹诊断

**模块**：`adapters/habitat_rangercr10`（ROS 发布 / 启动 overlay）

**问题**：开阔 ep 上 MOVE_FORWARD 少、TURN_LEFT 连击；窄 ep `NO_PASSABLE_FRONTIER`；需核对 0.18 m 膨胀与 Ranger 尺寸。

**操作**：

1. 实测 MOVE_FORWARD 的 ROS 位移航向 vs odom：恒差 **180°** → 适配层 `hab_yaw_to_ros(+π)`。
2. MuJoCo 量底盘半长/半宽 0.651/0.435；对照 A/B/C 膨胀与 optimistic。
3. 独立 overlay + `exploration_rangercr10.launch`；验证 `legacy018` 与 `ranger_safe`。

**实测**：

- 修复后 yaw 误差≈0°；左转连击消失；legacy018 下 FWD 1.25 m（原 1.0 m）。
- ranger_safe(0.485) 生效 inflation≈0.48，但 free→0 早停。
- 未改 baseline 规划源码 / PPO。

**结论**：转向刷屏主因是航向约定错误；膨胀 0.18 对实机不安全但不是左转主因。

**相关**：`reports/apexnav_rangercr10_frontier_inflation.md`、`frontier_inflation_diag/`、`real_yawfix_legacy018_*`

---

## 2026-11-04 狭窄验证与中档膨胀对照

**模块**：`adapters/habitat_rangercr10`

**问题**：验收要求开阔+狭窄完整短 Episode，并检验是否可在安全约束下找到折中膨胀。

**操作**：

1. 窄场景 `TEEsavR23oF` chair/4 + yaw 修 + `legacy018`。
2. 开阔场景 + `mid030`（0.30 m，标不安全）在线对照。
3. 离线扫 0.25–0.435 并生成 raw/0.18/0.30/0.485 面板图。
4. 更新 `episode_compare.json` 与报告。

**实测**：

- 窄：仍 `expl_result=4` / STOP×1；与修复前一致 → NO_PASSABLE 非航向问题。
- 中档 0.30：free→1、inflate 2864，探索约 11 步后 STOP（行为接近 0.485）。
- 结论：无法靠各向同性加大膨胀同时满足 Ranger 足迹与可达 Frontier。

**相关**：`real_yawfix_narrow_legacy018_*`、`real_yawfix_open_mid030_*`、`map_panel_raw_018_030_0485.png`

---

## 2026-11-05 场景筛选与 yr17 多步探索

**模块**：`adapters/habitat_rangercr10`（scene_clearance / spawn / wheel viz）

**问题**：需在已下载 HM3D 中找适合 Ranger 足迹的场景，并验证 ApexNav 多步探索；轮胎不随底盘运动。

**操作**：

1. 对 36 个 ObjectNav-v2 场景重算多半径 navmesh，排出 Top-5。
2. 在 HY1/yr17 等场景跑真实 ApexNav；发现原起点易 NO_PASSABLE，过度外移易 NO_COVERABLE。
3. `prefer_open_clearance`：起点 1.5 m 内偏好 ~0.55 m clearance。
4. 接入 4WS 轮胎可视化并烟雾验证。

**实测**：`yr17PDCnDDW` chair/0 → Explore L3/R2/F6，前进 1.5 m；HY1 同策略仍早停。未改 ApexNav 规划/膨胀扫描。

**相关**：`reports/apexnav_rangercr10_scene_screening.md`、`real_wide_yr17_openband_*`

---

## 2026-11-05 Top-5 短测、HY1 差异与足迹安全

**模块**：`adapters/habitat_rangercr10`

**问题**：需验证 Top-5 探索稳定性；解释 yr17 vs HY1；证明 legacy018 路径对 Ranger 是否安全。

**操作**：

1. 开放带短测 eF36/LT9/k1cup；修复 spawn 轮角累积导致的 NaN FK。
2. 离线对照 yr17/HY1 日志与 expl_result。
3. yr17 路径定向足迹扫掠（GT navmesh 仅评价）。

**实测**：

- Top-5 均进入正式探索；eF36 为 EXPLORATION×24；yr17 为 SEARCH_EXTREME×12。
- HY1/LT9：NO_PASSABLE；k1cup：NO_COVERABLE（建图弱）。
- yr17 足迹 safe_ratio=0 → 展示规划 ≠ 安全通行。

**相关**：`reports/apexnav_rangercr10_top5_explore_safety.md`

---

## 2026-11-05 Habitat 整机 0.7× 代理缩放

**模块**：`adapters/habitat_rangercr10`（分支 `cursor/habitat-rangercr10-scale070`）

**问题**：1.0× Ranger 在 HM3D 通道偏紧；需验证均匀缩尺对通行/探索/Demo 的影响，且不改动真机 URDF/PPO。

**操作**：

1. 适配层生成 `..._s070.urdf`（缩放 origin xyz + mesh/box）；`robot_scale=0.7` 同步贴地与足迹。
2. `scale070_verify`：高度比/轮距比≈0.70，相机≈0.60 m，贴地 OK。
3. 同 episode 强制 1.0× spawn，跑 yr17/eF36/Dd4b/HY1；离线足迹回放。

**实测**：yr17 足迹 safe_ratio 0→1；探索距离未全面增加；HY1 仍 NO_PASSABLE。规划仍 legacy018。

**相关**：`reports/apexnav_rangercr10_scale070.md`

---

## 2026-11-05 MuJoCo teleop-PPO 抬臂 → 0.7× ApexNav

**模块**：`adapters/habitat_rangercr10`（同分支 `cursor/habitat-rangercr10-scale070`）

**问题**：需用已训练 stage410d PPO（非 IK）在 0.7× 代理上抬臂至可用视高，再交接 ApexNav 探索。

**操作**：

1. 核对契约：obs=117、hist=3、act=8、ACTION_SCALE=0.25、10 Hz；条件输入 `vel_cmd`+`ee_cmd`。
2. `ppo_mujoco_raise.py`：MuJoCo `teleop_eval.Sim` 执行 Z+0.40（箱顶），底盘 cmd=0；写出 `arm_q`。
3. Habitat 加载 0.7×，FK 验收 TCP/D455 AGL；`--ppo_raise_json` 同步关节后 26 步环视再探索。
4. 批跑 yr17/eF36/HY1；生成 7 FPS Demo。

**实测**：

- MuJoCo EE 跟踪≈1.9 cm / 3.4°；底盘漂移≈0.023 m；近限位 false。
- Habitat 0.7×：TCP≈0.811 m（目标 0.88 **未达**）；D455≈0.881 m 水平 OK。
- 三场景均 `entered_explore` 后立即 STOP（NO_PASSABLE 类 planner_stop）；FWD=0。
- Demo：`real_s070_pporaise_{yr17,ef36,hy1}_*/demo/*_7fps.mp4`（1280×720）。

**结论**：抬臂交接链路打通且未改权重/ApexNav/1.0×；TCP 高度与多步探索均未达核心验收的后半部分，已如实记录。

**相关**：`reports/apexnav_rangercr10_ppo_raise_s070.md`；`ppo_raise_s070_batch_20261105_171118.jsonl`

---

## 2026-11-05 抬臂后 NO_PASSABLE 根因与适配修复

**模块**：`adapters/habitat_rangercr10`（同分支）

**问题**：PPO 抬臂后 yr17/eF36/HY1 首次 `callActionPlanner` 均 `NO_PASSABLE_FRONTIER`。

**根因**（诊断 dump）：

1. ROS Z 用绝对 Habitat Y → map_ros 高度滤波错位。
2. 建图原点在 D455、规划起点在底盘（≈0.65 m）→ 起点 UNKNOWN。
3. AGL 对齐后机体近距点进 occupied；Habitat 覆盖 mindist 使 launch 近距滤波无效。

**修复**：AGL Z；odom XY=相机；发布前 self-hit 深度屏蔽 0.65 m；首次规划诊断落盘。

**实测**：yr17 EXPLORATION×8 + FWD 0.25 m；HY1 n_explore=54 + FWD；eF36 弱多步。未改 ApexNav 源码默认 / PPO / 1.0×。

**相关**：`reports/apexnav_rangercr10_nopassable_after_ppo_raise.md`；`ppo_raise_s070_nopassable_fix_20261105_183429.jsonl`

---

## 2026-11-05 环视占据放射伪影 / 无效深度修复

**模块**：`adapters/habitat_rangercr10` + ApexNav `map_ros` 局部补丁（同分支）

**问题**：抬臂环视时 `/grid_map` 出现大量自原点外射线条；怀疑近距自遮挡被写成 5 m。

**根因**：

1. 适配层曾将机体近距深度改写为 `depth_max` → 虚假终点参与占据与自由射线。
2. `convertTo` uint16 会把 NaN/Inf 变成 0/极值，须在转换前建有效掩码并跳过。
3. 仅靠 blanket `<0.65 m` 会误伤近距家具；几何掩码初期因 Habitat **-Z** 光轴与薄球模型漏检。

**修复**：`prepare_depth_for_apexnav` 无效→NaN；几何球/胶囊/AABB；`map_ros` NaN skip；归一化保 NaN。

**实测**（yr17，不覆盖旧 Demo）：

- before fix run：`..._yr17_fix_20261105_183316` occ/free 1026/675。
- after：`..._depthfix4_20261105_201112` occ/free 727/932；FWD 0.50 m；满 step budget。
- 占据相对相机 `r_med≈2 m`，无 r≈5 m 团簇。

**结论**：无效深度不再生成虚假终点/射线；短程真实 ApexNav 规划恢复。Demo 稀疏扇形仍可能来自 PointCloud2 射线散点可视化，不等于 max-range 伪影。

**相关**：`reports/habitat_rangercr10_depth_radial_fix.md`；`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/depth_radial_fix/`

---

## 2026-11-05 Demo Occupancy + Value Map 叠加

**模块**：`adapters/habitat_rangercr10` Demo 层（同分支）

**问题**：右下角仅显示几何占据，缺少 ApexNav 原生价值热力。

**操作**：订阅 `/grid_map/value_map`；按 `ApexNav.rviz` Intensity 黄→红叠加到 free；图例 Target/Value/occ；ITM cosine 与深度同帧对齐（先 `/blip2/cosine_score` 后 RGB-D）；7fps 保留热力色。

**实测**：`real_s070_pporaise_yr17_valuemap_20261105_210015` — value_map 点数=free=1067；cosine 0.10–0.40；7fps 1280×720@7Hz。未改规划/PPO/检测后端。

**相关**：`reports/habitat_rangercr10_valuemap_demo.md`

---

## 2026-11-05 Demo 地图取消 cell 边框

**模块**：`map_raster` / `map_listener`（Demo only）

**问题**：Occ+Value 面板每个 cell 呈独立小方块；需区分放射状真数据 vs 可视化空隙。

**操作**：按 0.05 m 分辨率填充 cell 足迹；离线 A/B 与 live 同时刻对照；证明 prior/after `/grid_map` cell 集合 Jaccard=1。

**结论**：假边框为 1px 欠采样；放射扇区为环视稀疏观测。未改规划输入。

**相关**：`reports/habitat_rangercr10_map_raster_fill.md`

---

## 2026-11-06 视场/环视/不可通行诊断 + yaw 步长对照

**模块**：`adapters/habitat_rangercr10` 诊断层（同分支）

**问题**：白栅格观感是否仍含可视化伪影；30° 环视是否造成覆盖盲区；NO_PASSABLE/A* 与地图误识别关系。

**操作**：

- 从 mapfill 正式环视提取每帧位姿/FOV 重叠/深度有效率（`lookaround_fov_diag`）。
- 首规划 passability 统计（free 分量、frontier、A*、inflate）。
- 有界对照：同 yr17 spawn、同 0.7×/PPO raise/legacy018，仅改 yaw 步 15/30/45°（mapping-only）。
- 发现对照空地图：缺 TURN_DOWN 时高度滤波易清空；曾写「光轴朝上」——**降级为待实际光轴测量验证**（非本轮实测结论）。对照脚本补 joint3−0.60 后地图恢复。

**实测**：

- HFOV/VFOV 方像素约 79°/63.45°（旧 59.25° 为错误 fy 推论，已降级）；30° 重叠 **49°（约 HFOV 的 62%）**，无水平盲楔。
- yaw15/30/45 末帧 occ/free：1010/1275、584/954、281/550。
- 未改规划器/缩放/PPO/深度 NaN/膨胀；未覆盖旧 Demo。

**结论**：当前不可通行压力主要来自 unknown+膨胀连通，而非 30° FOV 漏扫。若改环视步长须单独开实验。

**相关**：`reports/habitat_rangercr10_lookaround_fov_passability.md`；`reports/lookaround_yawstep_compare_20261106/`

---

## 2026-11-06 相机 optical 投影 / 内参 / 底盘 odom 修复

**模块**：`coord_habitat_ros` / `camera_model` / `ros_dynamic_publisher` / `depth_validity` / `pointcloud_dynamic`

**问题**：审查指出（并经独立解析验证）：(1) `C@R@C.T` 误用于 optical 位姿；(2) 曾向 map_ros 发 render 而非 optical；(3) 自遮挡 optical+`z=-d`；(4) fy 用 HFOV×H/W；(5) odom XY 相机代理。

**操作**：新增 optical 专用转换与方像素 K；默认 chassis odom；统一 self-hit/语义点云；修正 Python A* 起点 passable；更正 GT 探针命名；离线 `validate_camera_coord_chain` all_pass。

**未做（当时）**：完整 C++ episode 重测；未改膨胀/环视步长/PPO/缩放。

**相关**：`reports/habitat_rangercr10_camera_odom_coord_fix.md`；`reports/camera_coord_fix_20261106/`

---

## 2026-11-06 a5e291b 后 30° 正式回归 + 原生规划归因

**操作**：收尾 optical 调用方/文档；运行时几何验收；C++ `plan_diag`/`pipeline_diag`；同 spawn yr17→eF36→HY1 有界 30° 回归（≤20 探索）。

**结果**：

- 运行时：投影/ROS K/map_ros 射线、底盘 odom、几何自遮挡 **通过**。
- yr17：20× 原生 `EXPLORATION`，无 NO_PASSABLE，FWD×4。
- eF36/HY1：首规划 `NO_PASSABLE_FRONTIER`；底盘 `start_raw_occ=UNKNOWN`；候选 `NO_PATH` 且 inferred reject 以 unknown 为主（非 inflate）。
- 全程 `height_ground_band=0`（观察）；本轮未改 free 策略。

**决策**：下一步单变量修底盘 free 缺口；暂缓 15°。

**相关**：`reports/habitat_rangercr10_geomreg_30deg_native_plan.md`；`reports/geomreg_30deg_20261106/`

---

## 2026-11-06 底盘起点 UNKNOWN：地面 free-ray 单变量

**模块**：`map_ros` / `sdf_map2d` / `algorithm_rangercr10.xml`

**问题**：臂载相机相对底盘前向约 0.65 m；free 由障碍终点→相机射线雕刻。AGL∈[0, `filter_min_height`] 地面点原计入 `height_other` 丢弃 → 相机邻域可 FREE、底盘中心仍 UNKNOWN（eF36/HY1）。

**操作（仅一变量）**：

- Launch：`map_ros/ground_free_ray_enable=true`
- `filterPointCloudToXY`：地面带 → free-ray 候选（不写 OCCUPIED）
- `SDFMap2D::inputFreeRayCloud2D`：只 miss/free，遇已 OCCUPIED 不穿透
- 禁止项均未做：强制 UNKNOWN→FREE、缩膨胀、相机假 odom、15°、PPO/0.7×/环视

**结果（同 spawn 30° ≤20 探索）**：

| 场景 | 起点 | NO_PASSABLE | EXPLORATION | 净位移 |
|------|------|-------------|-------------|--------|
| yr17 | FREE→FREE | 0 | 20 | 0.85→1.56 m |
| eF36 | UNKNOWN→**FREE** | 1→**0** | 0→**20** | 0→**3.17 m** |
| HY1 | UNKNOWN→仍 UNKNOWN | 仍 1（第 4 次） | 0→3 后失败 | 0→0.25 m |

**结论**：根因判断成立（地面过滤）；eF36 完全恢复；HY1 为同根因下场景覆盖不足（地面候选多但未落底盘 0.3 m），另立单变量；暂缓 15°；足迹安全未专项宣称。

**相关**：`reports/base_start_unknown_diagnosis.md`；`reports/base_start_unknown_20261106/`

---

## 2026-11-06 地面 free-ray 正确性收口（分提交）

**模块**：`sdf_map2d` / `map_ros` / `astar2d` plan_diag / 三场景短跑

**操作与提交**：

1. `6df8ceb` — 同帧 `local_update` merge；离线对照全图膨胀。
2. `ef70acd` — AGL≤0.03+平面才 free-ray；5/10/20 cm→OCC；单测通过。
3. `813827c` — 0.25 m 豁免 observe-only；HY1 失败帧 dump；经典第 4 次=覆盖不足。
4. 本轮 short3 报告 — yr17/eF36 20 探索；HY1 再现首规划 NO_PASSABLE。

**结论**：地图更新与地面候选正确性门槛通过；HY1 仍归因底盘侧地面覆盖不足 → **允许另立补视单变量**（本轮未改姿态）。

**相关**：`reports/local_update_merge_20261106*`；`reports/ground_free_geometry_20261106*`；`reports/hy1_failframe_20261106*`；`reports/groundgate_short3_20261106*`

---

## 2026-11-06 HY1 重复性与补视 A/B/C

**操作**：triad 并列证据；豁免静默计数；C++ `test_map_pipeline_replay`；基线 5×（v2）；A/B/C 各 5×（EXTRA_PUBS=40）。

**结果**：基线 NO_PASSABLE 5/5；A/B/C 均为 NO_PASSABLE 5/5、free@0.3=0；C 不优于 B → **不支持朝向补视有效**。默认部署未改。

**相关**：`reports/hy1_triad_evidence_20261106*`；`reports/hy1_baseline_repeats_20261106*`；`reports/hy1_look_abc_20261106*`

---

## 2026-11-06 HY1 近底盘可观测性缺口定位

**模块**：固定构型探针 + `MapROS::diagProcessCloud3DKeepZ` + `test_map_pipeline_replay` Case C

**问题**：A/B/C 均 free@0.3=0；需区分「未见地面 / 过滤误杀 / 射线未穿格 / 地图更新失效」。

**操作**（未改默认部署与门控）：

- 探针保存 B/C 关节、相机位姿/optical R、底盘位姿、同步 RGB/raw depth/self-hit，并投影 0–0.3/0.3–0.6 m 候选地面。
- 镜像生产管道做环带逐阶段统计与 UNKNOWN 格追踪。
- 原生测试保留 XY-only Case A/B 并准确命名范围；新增真实 z=5/10/20 cm 3D-keep-Z Case C。

**实测**：

- B：光学近水平；环带 `n_in_fov=0`；点云 0–0.6 m=0；最近点≈1.58 m。
- C：j3−0.60 下俯成立（cam_z 0.88→0.56，fwd_z→−0.52）；环带仍 `n_in_fov=0`；点云 0–0.6 m=0；最近点≈0.85 m（织物，非足迹）。
- 0–0.3 m 代表格：无 free-ray miss；过滤/地图更新路径未触发。
- Case C ALL_PASS：低矮障碍经生产过滤后 OCCUPIED。

**结论**：最早缺口 = **目标地面未被看到**（传感器/姿态可观测性）。优先另立启动策略任务做几何可验证覆盖姿态；不修过滤/不强制 FREE。

**相关**：`reports/hy1_chassis_observability_20261106*`；`adapters/.../hy1_chassis_ground_observability_probe.py`

---

## 2026-11-06 HY1 启动观测几何可行性

**模块**：臂完整构型离线搜索 + 几何一致性 + MapROS CSV 回放

**操作**：冻结可观测性证据与 0.7× 足迹区带定义；在 URDF 限位内搜索 1449 构型；FOV/接触/深度/生产镜像/走廊连通；几何一致性复核；`test_map_cloud_csv_replay` 静态回放。未改默认部署与门控。

**结果**：

- 走廊目标地面：**可被看到**（cand05/06；lookdown_C geom=60）。
- 生产后走廊地面端点：**稀疏**（cand05=3；C raw62→after0）——门控过滤记录在案，本轮不改。
- 车下 0–0.3 m：**不可见**（足迹遮挡）。
- 起点模拟 free：**否** → 预告 start-state/接口风险。
- 优选：`cand05`（备选 `cand06`）。

**结论**：有限搜索内存在可行观察姿态；下一步特征开关静态多帧+独立启动实验，不把无解说成全局不存在。

**相关**：`reports/hy1_startup_pose_geometry_20261106*`

---

## 2026-11-06 cand05 静态多帧生产链路

**模块**：`STATIC_OBS_ENABLE` + exploration map_ros（无底盘、无改门控）

**操作**：固定 cand05；按 pipeline `frame_seq` 在 1/5/10/20 检查点采样走廊 FREE/起点/门控镜像；离线追踪 C 与 cand05 走廊地面损失阶段。

**结果**：

- N=5：走廊 FREE=82；其后新增=0 → **空间饱和**（停 40）。
- 跨度~0.25 m，非足迹级连续通路；底盘中心 **absent**。
- C：走廊 raw 62 → voxel 后 0（最早损失）。cand05：27→3 后保持。

**结论**：禁止加帧宣称改善；下一步覆盖重设计，并可选独立修 voxel Z 混合；不改起点豁免。

**相关**：`reports/hy1_cand05_static_multiframe_20261106*`

---

## 2026-11-06 HY1「空旷却包围底盘不可通行」根因

**模块**：离线冻结 run 分层诊断（只诊断）

**操作**：

- 冻结 `99ebb49` + `real_s070_hy1_base_rep_v2_r1_20261106_191426`（不用旧 7fps 视频推断）。
- 原生 `plan_seq_1_local_map` 分 FREE/UNKNOWN/OCC/inflate；足迹内/外分带；叠加相机轨迹与候选拒绝。
- 核对 odom/sensor_pose/射线起点；帧0→1 静态种子重投影。
- 交叉 cand05/C voxel 损失（独立支线）。

**结果**：

- 包围环 = **UNKNOWN**（0–0.3 全在车下；车外 moat≈0.5 m）；最近 OCC≈0.87 m；候选拒绝 unknown=3943、occ/inf=0。
- 相机偏置正确；legacy 代理关；重投影 max≈1.8 mm → 不支持外参/同步假障。
- 最近 FREE 0.52 m > 0.25 m 豁免 → 豁免不能打通。

**结论**：主因观测盲区→UNKNOWN；下一步覆盖重做；可选独立修 voxel；不强制 FREE/不扩豁免/不注 GT。

**相关**：`reports/hy1_surround_nontraversable_20261106*`

---

## 2026-11-07 初始足迹通行先验（startup_prior）

**模块**：Astar2D 规划查询 + 适配 launch；HY1 冻结地图原生 A/B

**操作**：

- 唯一开关 `startup_prior_mode=none|initial_footprint`（默认 none）。
- F0 由底盘位姿+`footprint_at_scale` 半轴一次生成；不改写占据；`initial_footprint` 关闭 0.25 m skip。
- `test_startup_prior_astar` 加载冻结 cells/candidates 跑生产 A*。

**结果**：A 0/26；B 5/26，路径长≈0.63 m；安全边 F0 外 UNKNOWN=0；OCC/inflate 仍拒；地图未变。

**结论**：启动先验接口有效；默认仍 none；执行安全另立。

**相关**：`reports/hy1_startup_prior_20261107*`

---

## 2026-11-07 启动先验 F0 外扩（expand_m）

**模块**：`astar2d` / Ranger launch / `run_apexnav_real_episode.sh`

**动机**：用户要求扩大启动先验范围；在不改写占据、不恢复 0.25 m skip 的前提下，用各向同性 margin 放大 F0。

**操作**：
- 新增 `exploration/startup_prior_expand_m`；F0_half = chassis_half + expand。
- launch 默认 0；`STARTUP_PRIOR_MODE=initial_footprint` 时脚本默认 expand **0.3**。
- 冻结回放扩为 A/B/C；sweep 0.3/0.5/0.8/1.0。

**结果**：expand 0.3 cells 221→729；可达仍 5/26；路径略短；OCC/inflate/外 UNKNOWN 拒检 PASS。本冻结集外扩不增候选数。

**结论**：接口就绪。首轮 live 冒烟因只重编 `path_searching`、未重编 `exploration_manager` 导致 ABI 错位 segfault；双包重编后冒烟 2/3 success（hy1/ef36），yr17 探索至预算耗尽。端到端 expand0.3 ±denoise 见下节。

**相关**：`reports/hy1_startup_prior_expand_20261107*`；`batch_smoke_exp03_20261107_164251.jsonl`

---

## 2026-11-07 障碍去噪 median3 A/B（expand=0.3 冻结基线）

**模块**：`sdf_map2d` / Ranger launch / ObjectNav e2e

**动机**：启动已解封后检验轻量 OCC 去噪是否改善任务 SR；禁止 DBSCAN/形态学；仅当前帧、剔除≠FREE、不延长射线。

**操作**：
- 冻结 `initial_footprint`+`expand_m=0.3`（有效半轴 0.756×0.604 m，729 cells）。
- 实现 `obstacle_denoise=none|median3`；同步重编 `path_searching`+`exploration_manager`（+plan_env 链）。
- 同清单 24-ep：A=`none`（`ab24_A_none_20261107_172219`）、B=`median3`（`ab24_B_med3_20261107_185105`）；预算 150/100。

**结果**：
- A SR_proxy **3/24**；B **4/24**；两侧 start_blocked=0、mid_nopass=0。
- B 平均剔除 ~1.8e4 OCC 投影；mean inflate 475891→343056（↓~28%）。
- 翻转：B 多成功 `dd4b_chair_5`/`dd4b_toilet_0`；A 的 `ef36_bed_4` 在 B 近失（dtg 0.98→1.14）。
- 主失败仍 `explore_no_goal`（A 18 / B 16）。yr17：曾 SEARCH_BEST_OBJECT，接近未闭合→预算耗尽。
- 路径/净位移与 SPL 同为 N/A；`forward_m` 与 fwd/turn 比两臂接近。

**结论**：median3 **不默认开启**（ΔSR 在噪声内且有近失回归）；开关保留。启动解封后下一瓶颈是目标搜索/接近/停止，不是再扩 F0 或加形态学去噪。

**相关**：`reports/obstacle_denoise_ab_20261107.md`；`reports/obstacle_denoise_ab_20261107/`

---

## 2026-11-07 ObjectHold：接近中丢目标云不立刻改探索

**模块**：`exploration_fsm.cpp`（Habitat 离散 FSM）

**问题**：yr17 在 `SEARCH_BEST_OBJECT` 推进至距接近点 ~1.2 m 时，高置信 `object_clouds` 变空；`planNextBestPoint` 返回 `EXPLORATION`；因 `replan_flag_` 在 SEARCH 下恒 true，探索稳定性启发式不保留旧路径 → 立刻切 frontier，终局被标 `explore_no_goal`。

**操作**：单点 ObjectHold——`final_result_==SEARCH_OBJECT` 且本拍为 EXPLORATION 时，复用上一拍 `next_pos_`/`path`，最多 12 次且距离 ≤3 m；重新 SEARCH 成功则清零。

**结果**：
- yr17：ObjectHold×6 → Reach → SR_proxy 成功（dtg≈0.48）。
- 同清单 24-ep：SR_proxy **3/24→4/24**；基线三成功保留；新增 `yr17_chair_0`；曾选中未完成 5→4。
- 仍有 16/24 `explore_no_goal` 且多数从未 SEARCH。

**结论**：局部根因已修且整批无回归；**不继续叠 hold/锁定**。下一刀应针对「从未进入 SEARCH」。

**相关**：`reports/object_approach_hold_20261107.md`；commit `87a233e`

---

## 2026-11-07 startup_prior → ObjectNav e2e A/B

**模块**：同一 24-ep 清单；A=`none` vs B=`initial_footprint`；短预算→探针→预算100 全量

**操作**：

- 冒烟 B 3 ep；短预算 50/20 全量 48；近失探针 B×3（预算 150/100）；全量 `ab24_b100_20261107_123427`（SKIP_DEMO=1）至 48/48。
- 唯一预算改动：`MAX_EXPLORE_ACTIONS` 20→100、`MAX_STEPS` 50→150；不改几何/感知/策略/默认 prior。

**结果**：

- 短：A SR 1/24 start_blocked 5；B SR 0 start_blocked 0；主失败 explore_no_goal。
- 探针：`ef36_bed_4` 近失闭合成功。
- b100 终表：A SR 2/24、B 3/24；start_blocked 5→0；mean_fwd 7.01→8.25；pairwise 仅 B 多成功 `hy1_chair_3`；SPL N/A。
- B 主失败仍 explore_no_goal 14/24（58%）。

**结论**：先验改善启动与探索持续性；SR 略升但非主增益来源。预算100 后瓶颈转为目标搜索/停止，禁止回头扩 F0。

**相关**：`reports/startup_prior_e2e_20261107.md`；`reports/startup_prior_e2e_20261107/`


---

## 2026-11-09 stop_not_near：评估改为 VIEW_POINTS

**模块**：`apexnav_real_episode.goal_distance`（仅评估）

**问题**：LabelMap 后 8/24 `stop_not_near`。逐例显示底盘已贴近接近点；其中 3 例（k1cup_sofa_0/chair_0、dd4b_bed_1）到 Habitat `view_points` 已 ≤1.0 m，但到物体中心 1.25–1.77 m。适配层误用 POINT，而 Habitat ObjectNav 默认 `distance_to=VIEW_POINTS`。

**其余 5 例**：错误物体/实例或 SEARCH_EXTREME 无 label=0（真失败，非口径问题）。

**操作**：`goal_distance` 默认 VIEW_POINTS；保留 POINT 诊断字段；阈值仍 1.0 m；不改规划/选目标/STOP。离线重算 Hold/LabelMap 同轨迹。

**结果**：LabelMap SR_proxy 记录 5/24 → 重算 **8/24**；原 5 成功保留；新增 3 为评估重分类。声明为评估修正，非策略增益。

**相关**：`reports/stop_near_viewpoint_20261109.md`


---

## 2026-11-08 从未 SEARCH：HM3D 类别映射修复

**模块**：`apexnav_real_episode`（Ranger↔ApexNav 适配）

**问题**：Hold 后 16/24 从未 `SEARCH_BEST`。审计显示 14/16 为 plant/sofa/tv_monitor：适配层试图 `from vlm.Labels import category_to_coco, id_to_name`，但 `Labels.py` 仅有 `HM3D_ID_TO_NAME`，ImportError 被吞 → 标签保持 HM3D 名 → `llm_answer_hm3d.txt` 键缺失 + YOLO COCO 不匹配 → `n_detections=0`。chair/bed/toilet 碰巧同名故能检。

**分类**：B=14，D=`ef36_toilet_3`，E=`dd4b_toilet_0`；A/F=0。主阻断在类别映射，非笼统「未探索到」。

**操作**：最小映射 `HM3D_ID_TO_NAME`（静态回退）；不改 Hold/F0/expand/denoise/置信/探索/预算。

**实测**：代表 3 ep 均出检；2/3 进 SEARCH。同清单 24-ep：候选 10→24，SEARCH_BEST 8→13，SR_proxy 4→5，原成功保留，+`dd4b_plant_5`。

**结论**：发现链路曾丢掉目标；映射修复后瓶颈转为有检不 SEARCH / SEARCH 近失。

**相关**：`reports/discovery_label_map_20261108.md`


---

## 2026-11-16～17 Ranger 穿模修复 + fixed_base_gimbal 基线

**模块**：`kinematic_demo` / `apexnav_real_episode` / `execution_collision` / `camera_modes`

**问题**：KINEMATIC 直接赋位姿；接触总数启发式可绕过；转向/LOOK 无碰撞拒绝 → 穿模。组会要求 0.7×、固定光心+云台俯仰、不启 PPO、冻结 F0/Hold/LabelMap。

**操作**：
1. 碰撞分类（wheel_support vs robot_env）；候选运动离散采样；试探/提交分离；初始穿透单独报告。
2. `camera_mode=fixed_base_gimbal`（simulated_gimbal）；LOOK ±30° 只改俯仰。
3. 修轮地高度带误判；episode 不再因单次 blocked 中止。
4. 冒烟 HY1/eF36/yr17；24-ep + recovery；代表性视频 `videos/penetration_fix_hy1_smoke3.mp4`。

**实测**：单测 all_ok；冒烟可移动；合并 24-ep SR_proxy **0/24**（新协议）。DINO 权重 symlink 曾指向容器内不存在的 `/shared/...`，改为 `.pth.real`。

**结论**：执行有效性与相机基线已落地；任务 SR 需在碰撞门控下单独解释，禁止关碰撞凑分。

**相关**：`reports/exec_collision_gimbal_20261116.md`


---

## 2026-11-17 ApexNav–Ranger 最小收口（预算 / 阻挡证据 / 受阻反馈）

**模块**：`execution_collision` v1.2 / `apexnav_real_episode` / `run_exec_collision_baseline_batch`

**问题**：
1. 默认 `MAX_STEPS=50` 使 `MAX_EXPLORE_ACTIONS=100` 失效；与协议 150/100 混谈。
2. 拒绝时 `contacts` 常为 start/committed，不是 first_blocking；`upright||vs_stage` 可能把低矮侧面当支撑。
3. lt9 初始穿透后几乎全拒；k1cup/ef36 无初始穿透但零平移且规划器反复同向转；yr17 在 init 阶段 STOP 被 batch 漏计。
4. 与 Cursor B formal 共用 `vln-rangercr10`/ROS 11312，开发批不可 pkill 对方。

**操作**：
1. 短预算 50 归档（`SHORT_BUDGET_50.md`）；any-phase STOP 校正（2 far STOP，SR 仍 0/24）。
2. v1.2：分别保存 start/first_blocking/committed；轮地 support 改 **必须 upright**；细节含 link/对方/法线/距离/采样序号。
3. 连续 3 次同底盘全拒绝 → 本步 gimbal LOOK/反向转（计预算）；summary 写 effective_budget / spawn_status / 路程·转角·受阻。
4. batch formal lock + `queue_after_formal.sh` 排队 wheel verify→150 diag→smoke→dev24。
5. 独立提交：`9399dee` / `6745243` / `cef07d7`。未改 `evaluation/`。

**实测（截至排队前）**：
- short50 taxonomy：invalid_spawn 4 / zero_trans stall 10 / moved_ok 10。
- lt9：轮子 min_dist≈−6.2 cm → `spawn_status=invalid_initial_penetration`（不扩容忍）。
- k1cup/ef36：合法空间拒转 + 无执行反馈导致同动作空转（旧 contacts 误显示 blocking=false）。
- hy1：可平移对照（≈3 m）。
- 部分 150：`ef36_bed_4` 在 init 第 25 步 STOP（dtg≈0.04）；旧 batch `planner_stop=false` 已修。

**结论**：实现缺陷已按证据收口；完整 150/100·dev24 数字待队列跑完后回填。正式独立评测应对齐 `fixed_base_gimbal` + 150/100 + v1.2 字段。

**相关**：`CURSOR_B_HANDOFF_FIELDS_v12.json`；`short50_corrected_stop_accounting.json`；`budget_ab150/`


---

## 2026-11-09～11 ApexNav HM3D-v2 全量论文复现

**模块**：原生 `habitat_evaluation.py`（非 Ranger 适配）

**问题**：24-ep Ranger 清单不足以对照论文；需按 Table I 跑 HM3D-v2 val 全 1000 ep，并统计 `check_failure` 原因。

**操作**：`vln-apexnav` + ROS `:11313`；`test_epi_num=-1 need_video=false`；输出 `hm3dv2_full_20261109_231528`；并行 `live_failures.md` 聚合 `record.txt`。

**实测**：1000/1000 完成（~13.1 h）。SR **74.4%** / SPL **37.65%** / SoftSPL 40.31%（论文 76.2 / 38.0）。失败：false positive 144、stepout feasible 42、[stepout] FN 26、stucking 22、其余 <10。进程收尾 `Unexpected error`/`exit_code=1`，指标与 record 已完整。

**结论**：基本复现成功（±2 pp）；残余差距主要由误认 STOP（false positive）主导，非协议漂移。

**相关**：`reports/apexnav_hm3dv2_full_repro.md`


---

## 2026-11-07 修复 SG-Nav / UniGoal 冒烟阻塞

**模块**：SG-Nav、UniGoal

**问题**：
1. SG-Nav 在 `print(num_episodes)` 后静默退出：MP3D 无 `.navmesh` → `geodesic_distance` segfault；另缺 `pytorch3d`。
2. UniGoal/SG-Nav VLM 调 model8 持续 502/超时：`image_url` 传了字符串而非 `{"url": data:...}`。

**操作**：
- 为 11 个 MP3D val 场景重算 navmesh（`scripts/build_mp3d_navmeshes.py`，r=0.18/h=0.88）。
- `vln-sgnav` 安装 `pytorch3d==0.7.4`。
- 修正 UniGoal `src/utils/llm.py` 与 SG-Nav `scenegraph.py` 的 VLM payload；外层重试、缩小 JPEG。
- smoke：`SGNAV_NUM_EPISODES`、`pipefail`、faulthandler。

**实测**：
- SG-Nav 1ep：`runs/SG-Nav/smoke_20261107_143201_host/`，goal=cabinet，success=0 / SPL=0 / dtg≈11.06 → **SINGLE_EPISODE_OK**（非论文复现）。
- UniGoal smoke120：`luna_smoke120/.../total.json` = `succ=0,spl=0`；VLM 多次 200 OK → **SINGLE_EPISODE_OK（弱，步数偏少）**。

**结论**：两边主阻塞已解除；论文指标仍需批量/长步数评测。自算 navmesh 可能使 SPL 与官方不完全可比。

**相关**：`runs/SG-Nav/smoke_status.md`、`runs/UniGoal/smoke_1ep_status.md`


---

## 2026-11-09～11 SG-Nav 换官方 navmesh + 20ep；MSGNav/UniGoal 优先级

**模块**：SG-Nav、MSGNav、UniGoal、数据资产

**问题**：
1. 自算 navmesh 与论文 SPL 不可比；用户要求删除并改用官方 `mp3d_habitat`。
2. SG-Nav 20ep 需可复现评测入口；model8 luna 超时频繁。
3. MSGNav gpt-4o 无密钥；UniGoal 仅弱 smoke，优先级让给 SG-Nav。

**操作**：
- 删除自算 `.navmesh`；安装官方 `mp3d_habitat` 到 `scene_datasets/mp3d/`（val 11）。
- SG-Nav：`SGNAV_LLM_SOFT_FAIL`、重试加重；`launch_sgnav_20ep_official.sh`；跑次 STAMP `20261109_230909`。
- MSGNav：luna 20ep 已完成并记 status；gpt-4o 跑次 **BLOCKED**；默认示例模型切 luna。
- UniGoal：维持 1ep 弱 smoke，未开批量。

**实测**：
- SG-Nav：官方 navmesh 下跑到 **18/20** 中断（容器随后退出）；18ep 均值 SR=**0.50** / SPL≈**0.131**（论文 ≈40.2 / 16.0；LLM≠GPT，**非复现宣称**）。
- MSGNav luna 20ep：SR_dist 50% / SPL 16.90（`luna_20ep_status.md`）。
- UniGoal：未继续。

**结论**：SG-Nav 主路径已切到官方 navmesh；收尾 20ep 与 UniGoal 批量仍待做。MSGNav 论文对照等 gpt-4o。

**相关**：`runs/SG-Nav/smoke_status.md`；`runs/MSGNav/luna_20ep_status.md`；`PROGRESS.md`

---

## 2026-11-18 桌边小物体配对观察采集（Cursor C）

**模块**：habitat_rangercr10 / tabletop_views

**问题**：需在同一底盘位姿下采集 `fixed_base_gimbal` vs `arm_view`（磁盘目录 `arm_ee`）配对画面 + 实例 GT 掩膜，供 D 离线检测。

**操作**：

- 从 HM3D semantic 枚举 cup/bowl/remote/bottle；独立渲染核对后锁定 12 实例。
- `RangerCr10KinematicEnv` 增加可选 semantic 传感器 + annotated dataset。
- 可见性排序 spawn（GT 仅用于布置）；共用臂/云台动作序列，不瞄准真值；拒动不重试。
- 大数据落 D 盘；`reports/.../captures/<pair>` 软链；报告与索引进 Git。

**实测结果**：12 对采集完成；9 对有可靠 GT 像素；3 对全程不可见标 `reliable_gt=false`；首对 init 帧一致、底盘未移。

**结论**：C 侧接口与批量画面已交付 D；导航六类入口未改。

**相关**：`adapters/habitat_rangercr10/experiments/tabletop_views/`；`reports/tabletop_views_pilot/capture/CAPTURE_REPORT.md`

---

## 2026-11-18/19 Ranger target-discovery followup（主目标 label=0）

**模块**：ApexNav–Ranger / 检测→object map

**问题**：formal150 中 34 例 spawn-ok ebe 无 SEARCH_BEST；最常见断点为 A_no_label0（25/34）——plant/tv 仅 YOLO COCO 主名，llm_answer 全是 COCO 时 DINO 不跑主目标，绿框仅 aux。

**操作**：
- `detect_label` 为 plant/tv 追加非 COCO 同义词并送入 `get_object`；`get_object_utils` 增加模糊 phrase 匹配。
- 配对 4 例（formal spawn）@150/100；启动全量 dev24 回归 `dev24_after_dinofix_20261119_011332`。

**实测结果**：
- 配对 4/4 label0↑；mv2 新获 SEARCH_BEST；XB4 达 SEARCH_OVER_DEPTH；ziup 对照 SEARCH_BEST+sr 保持。
- SR_proxy 未系统性抬升（近距花盆 over-depth / 错误 STOP 仍在）。

**结论**：应修「主目标检测→label=0」；发现更多目标，但 SEARCH_BEST/SR 还需后续 over-depth/置信度路径。

**相关**：`reports/ranger_target_discovery_followup/REPORT.md`；代码 `apexnav_real_episode.py` / `get_object_utils.py`

---

## 2026-11-22 统一分支整合（主会话）

**模块**：umbrella / Ranger VLN

**问题**：A 膨胀软代价与 B 目标发现/V2 恢复分叉；需可回退整合后再联合验证。

**操作**：以 `66869af` scale070 为基，合并 `d7926f9` 与 `09fadf4`，保全 B V2 未提交补丁；桌面冲突保留 12 对/9 可靠 + category_map 别名。

**相关**：`reports/integration_20261122/`

---

## 2026-11-22 joint4 膨胀×恢复对照（主会话）

**模块**：habitat_rangercr10 / ApexNav Ranger

**问题**：A 规划净空未转寻物收益；B V2 恢复是否与膨胀可叠加。

**操作**：统一分支 `a77f7d9` 上跑 hy1_plant_0 + Dd4b toilet_0 × {legacy018,inf020} × {legacy,v2}；补视 OFF；无 PPO。

**实测**：8/8 有效无成功。hy1 上 legacy+v2 最佳（dtg 0.485、near_goal）；dd4b 上 v2 未改善。默认保持 legacy018+legacy；下一项近距 3D 碰撞（g3 step106 d455/夹爪）。

**相关**：`reports/integration_20261122/joint4/JOINT4_REPORT.md`

---

## 2026-11-22 approach_fix ObjectHold max_dist

**模块**：exploration_fsm ObjectHold

**问题**：hy1 短暂 SEARCH 后因 dist=5.0>3.0 丢弃接近，near_goal 仍无 STOP。

**操作**：`object_hold_max_dist` 可配；配对 ON=8.0 / OFF=3.0（复用 joint4 g3）；nf_look OFF；无 PPO。

**实测**：hy1 接近/移动改善、仍无成功；Dd4b 持平；tee 回归缺口（非法 spawn）。默认保持 3.0。

**相关**：`reports/integration_20261122/approach_fix/APPROACH_FIX_REPORT.md`

---

## 2026-11-23 stop_fix soft_reach_on_any_stuck

**模块**：exploration_fsm REACH/STOP

**问题**：hy1 hold=8 ON 已 next_pos≈0.25 m 仍无 STOP；soft REACH 要求 last_action=MOVE_FORWARD，被拒转向不更新。

**操作**：加候选开关 `soft_reach_on_any_stuck`（默认 false）；hy1 OFF/ON 配对 + Dd4b/ziup 回归；无 PPO。

**实测**：hy1 ON→STOP（soft_reach）；Dd4b/ziup 未进入近距。默认保持 false。

**相关**：`reports/integration_20261122/stop_fix/STOP_FIX_REPORT.md`、基线 `383691d`

---

## 2026-11-23 soft_reach yaw-aware 核验

**模块**：exploration_fsm soft REACH

**问题**：已发布 `soft_reach_on_any_stuck` 在成功 TURN 后因 XY pose_stuck 误 STOP。

**操作**：改为动作感知卡住（MOVE→Δxy，TURN→Δyaw，LOOK 排除）；hy1 三组对照 + Dd4b 回归；边界脚本。

**实测**：hy1 修正后仍在受阻 TURN（dyaw≈5°）合法 STOP；Dd4b 无近距无 STOP；正向配对缺口。

**相关**：`reports/integration_20261122/stop_fix/SOFT_REACH_YAW_AUDIT.md`

---

## 2026-11-23 默认 LOOK 切 teleop-PPO EE（主会话）

**模块**：habitat_rangercr10 / LOOK / PPO

**问题**：`fixed_base_gimbal` LOOK 只改光学俯仰，不是训练栈末端姿态；开局抬臂已用 teleop-PPO，LOOK 应对齐同一权重。

**操作**：
- 新增 `run_mujoco_ee_orient` + `look_offset_rpy`（ee pitch 与 Hab optical **符号相反**已 FK 校准）。
- 宿主 `run_ppo_ee_look_bundle_host.sh` → `ppo_look_bundle_model9999/{look_up,look_down,look_level}.json`。
- Episode：`LOOK_BACKEND=ppo_ee_rpy` 时强制 `legacy_arm_look` + 预计算关节 + `probe_arm_motion` 回滚。
- **默认评测**改为：`LOOK_BACKEND=ppo_ee_rpy` + `PPO_LOOK_DIR` + `PPO_RAISE_JSON` z040（`run_integrate_defaults.env` / `run_apexnav_real_episode.sh` / argparse）。
- 截图脚本须 `observe_ee_only()`（仅 `sync_agent_sensors` 会得到贴地假机载图）。
- 清理：CONTAMINATED joint4、失败 dd4b 重试、重复 clear 截图、pid/tmp、bundle `*.jsonl`。

**实测**：
- LOOK 侧面光轴 UP≈+29.9° / DOWN≈−30.4° / LEVEL≈+1.6°；cam_AGL≈0.86–0.88 m（`pose_look_views/ppo_look_*`）。
- 尚无默认 PPO LOOK 的成功 episode；近期近成功仍为云台 hy1 yaw-aware（DTG≈0.48 m，`sr_proxy`）。

**结论**：评测默认走训练权重抬臂+LOOK；云台仅对照（`LOOK_BACKEND=gimbal PPO_RAISE_JSON=`）。底盘运动仍非 PPO。

**相关**：`MEMORY.md` §7 LOOK/PPO 行；`PROGRESS.md`；`reports/integration_20261122/pose_look_views/`

---

## 2026-11-23 默认底盘低层切 teleop-PPO（主会话）

**模块**：habitat_rangercr10 / chassis exec / PPO

**问题**：ApexNav 离散 MOVE/TURN 原为 Habitat 运动学瞬移；用户要求底盘也用训练权重看效果。

**操作**：
- 宿主 `run_mujoco_chassis_segment`：raised EE hold + `vel_cmd` → body-frame ΔSE2 unit segments。
- `EXEC_BACKEND=ppo_chassis`（默认）回放 + `probe_base_motion`；缺 bundle 回退 kinematic。
- Filter 对齐官方 `lock_output=True`。

**实测**（空地 MuJoCo）：forward≈0.27 m；turn ≈±0.59–0.60 rad。

**结论**：高层仍 ApexNav；底盘低层可走 PPO 跟踪位移；场景碰撞只认 Habitat。非全身动力学。

**相关**：`ppo_chassis_bundle_model9999/`；`--exec_backend`；`MEMORY.md`

---

## 2026-11-23 hy1 ppo_chassis 冒烟 + 7fps 轮胎确认（主会话）

**模块**：habitat_rangercr10 / demo 观影 / 默认后端

**问题**：2fps paper demo 上看不出轮胎是否在转，担心轮可视化失效；是否应回退 kinematic-only。

**操作 / 确认**：
- 冒烟 run：`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/apexnav_real_integrate/ppo_chassis_hy1_20261123_220210_hy1_plant_0`（LOOK=ppo_ee_rpy，EXEC=ppo_chassis）。
- 用户确认：同 run 的 **`demo/apexnav_ranger_paper_demo_7fps.mp4` 可见轮胎/轮运动**；2fps 为一帧一动作过粗。
- 轮胎为运动学可视化（底盘 Δ / segment `wheel_q_final` + 7fps 位姿插值），不是轮地动力学。
- **决策：默认保持 PPO**（`LOOK_BACKEND=ppo_ee_rpy`，`EXEC_BACKEND=ppo_chassis`）；不切回 kinematic-only。
- Demo 地图 inset 意图：橙=已执行 traj，紫=原生 A* `selected_path`（`plan_xy` / `overlay_astar_path_on_demo.py`）；与并行 overlay 工作不冲突。

**结论**：轮 viz 正常；评测默认继续 PPO 控制。
**后续约定（用户 2026-11-23）**：**demo 录制仍用默认 2fps**；**除非用户明确要求，否则不生成 7fps**。

**相关**：`PROGRESS.md`；`MEMORY.md` Demo/轮行；`run_integrate_defaults.env`；`AGENTS.md`


---

## 2026-11-24 HY1 倒车规划 A/B/C 消融（主会话）

**模块**：habitat_rangercr10 / reverse_planning / ApexNav 执行层

**问题**：HY1 plant 贴墙后二维 A* 只请求 TURN_*，原地转向碰撞，预算耗尽；需要比较「路径引导倒车」与「SE(2) 倒车规划」。

**操作**：
- 核对 HEAD=`0ef0f8f`；确认 `KinoAstar` 为 Dubins+非负 arc（非 Reeds–Shepp）。
- 实测 PPO `model_9999` 负 vx 倒车（0.15/0.25/0.40 m）并写入 `move_backward.json`。
- 新增 `REVERSE_PLANNING_MODE=A|B|C`（默认 A）：B=路径引导倒车；C=PPO 基元 Hybrid A* lattice。
- 同 `FORCE_SPAWN` HY1 plant 配对：A 不可变基线；B/C 实测。

**实测（orig 预算）**：
- A：moved≈0.85 m，blocked=29。
- B：moved≈2.92 m，blocked=23，rev×4≈1.16 m。
- C：moved≈4.23 m，blocked=13，rev×6≈1.74 m，hybrid=4。
- 三者均 `explore_budget_exhausted`；未改 STOP/SR 定义。
- C 曾因容器残留 exploration_node 出现 handshake timeout（已清理后重跑成功）。

**结论**：倒车可改善该狭窄案例的位移与碰撞次数；**单场景不得外推 SR**；正式默认仍为 mode A。

**相关**：`reports/hy1_reverse_planning_ablation.md`；`reverse_planning.py`；`run_abc_hy1.sh`

---

## 2026-11-26 默认导航切换为 C + inf020_soft010（主会话）

**模块**：habitat_rangercr10 默认配置

**问题**：消融后需将已验证的倒车方案 C 与硬膨胀 0.20 + soft cost 设为正式默认；停止继续扫膨胀参数。

**操作**：
- `run_integrate_defaults.env` / `run_apexnav_real_episode.sh` / `exploration_rangercr10.launch` / argparse 默认改为 `REVERSE_PLANNING_MODE=C`、`INFLATION_PROFILE=inf020_soft010`（inflate=0.20，lock=true，soft R=0.10/w=2.0）。
- 保留 `legacy018` / mode A|B 显式复现开关。
- 同 HY1 plant spawn、`MAX_STEPS=200`/`MAX_EXPLORE=170` 跑一次新默认 Demo，并用 rosparam + C++ soft_cost 日志验收。

**结论**：后续入口默认走 C + inf020_soft010；未经用户要求勿改回 A/legacy018。

**相关**：`AGENTS.md`；`PROGRESS.md`；`MEMORY.md`；本轮 HY1 run 目录

---

## 2026-11-26 near_goal 改为相机→VIEW_POINT 三维距（主会话）

**模块**：habitat_rangercr10 评估距离

**问题**：底盘到视点水平距会在相机外伸 ~0.65 m 时产生假 near_goal / 低检测。

**操作**：默认 `distance_to_goal_mode=CAMERA_VIEW_POINTS_3D`（相机光学 xyz↔最近 view_point 欧氏 3D）；保留底盘水平与 POINT 诊断字段；不改规划/STOP。

**结论**：评估与官方 agent 距脱钩；在线 STOP 仍是 ApexNav 底盘 REACH。视点为离散 agent 位姿集（非单点/非连续范围）。

**相关**：`apexnav_real_episode.goal_distance`；`MEMORY.md`

---

## 2026-11-26 相机对齐 STOP 设计共识（未实现）

**模块**：接近 / STOP

**问题**：用户希望「相机到视点附近即 STOP」，而非底盘踩到官方视点再停。

**结论（待实现）**：
1. **推荐**：视点反解底盘停靠 \(p_{chassis}^*=p_{vp,xy}-R(yaw)t_{cam\_in\_base}\)，规划仍跟底盘目标。
2. 次选：适配层用相机–视点距强制 STOP（易与 FSM 抢控制）。
3. 不优先改 C++ REACH 参考点。
评估已用相机 3D dtg；在线策略未改。

**相关**：`PROGRESS.md` 下一步；`MEMORY.md`

---

## 2026-11-26 Demo 默认开启 A* 路径/目标叠加（主会话）

**模块**：plan_diag / Demo map overlay

**问题**：soft030 attach 调试 launch 未开 plan_diag → 无 `native_plan_diag.jsonl`，地图无紫 A*/红目标。

**操作**：launch/`run_integrate_defaults.env` 默认 `PLAN_DIAG_ENABLE=true`；`_refresh_astar_plan_ros` 保持上一帧非空路径以免闪断。

**相关**：`exploration_rangercr10.launch`；`apexnav_real_episode.py`

---

## 2026-11-26 soft 代价半径 0.10→0.30（主会话）

**模块**：habitat_rangercr10 默认膨胀档

**问题**：inf020_soft010 下 HY1 Demo 仍明显贴墙；用户要求加大软代价半径至 0.30 m。

**操作**：新增默认档 `inf020_soft030`（硬 0.20 + soft R=0.30/w=2.0 + lock）；保留 `inf020_soft010` 历史复现；同 HY1 spawn 重跑验收。

**相关**：`overlay_inf020_soft030.yaml`；`run_integrate_defaults.env`

---

## 2026-11-29 MM ObjectNav 1000-v1 工程收敛与冒烟

**模块**：habitat_rangercr10 / ApexNav FSM / 评估

**问题**：需统一大小物体 ObjectNav、相机对齐接近、视觉确认 STOP、MM-SR，并准备 1000 轮。

**操作**：

- 新增 `observation_metrics` / `target_confirm` / `mm_evaluator` / `episode_loader`；正式 env `run_mm_formal_defaults.env`。
- C++：接近距离 +`camera_forward_offset_m`；`/habitat/target_confirmed`；REACH 确认 LOOK≤6。
- Python：2/3 预测确认、GT 仅离线评分、`SAVE_DEMO_FRAMES` 关帧存盘、小物体 detect_label。
- 清单 1000 + large600 子集；单测 10/10；HY1 plant 冒烟 `metric_version=mm_v1`。

**实测结果**：冒烟 `status=ok`，短预算耗尽；`enable_visual_confirm_stop=true`、`camera_forward_offset_m=0.65` 生效；demo 帧 0。小物体起点待 spawn 填充。

**结论**：正式 MM 管线可跑大物体；小 400 需先完成合法起点验证再计入。

**相关**：`reports/mm_objectnav_1000_v1/`；`evaluation/lists/mm_objectnav_1000_v1*.json`

## 2026-11-29 — MM formal freeze + large600 start disclosure

- 落地 MM-SR / 视觉确认 STOP / 相机偏置 / formal env / 1000 清单构建器。
- `mm_large600_20261129_221053` 于 22:10 启动时 Git 仍脏；exploration_node 22:02 已编。
- 版本披露：`reports/mm_objectnav_1000_v1/VERSION_DISCLOSURE.md`；不得宣称全批单一 preexisting SHA。
- chair_000：invalid_initial_penetration + 全阻 + planner_action_timeout；配置核验通过（500/474、mm_v1、demo=0）。
- 持锁期间禁改共享导航；小物体起点离线构建不占仿真。

## 2026-11-29 — large600 系统性非法起点暂停

**现象**：`large_chair_000/001` 均为 `invalid_initial_penetration`，零位移；不是 STOP/MM-SR 配置错误。

**决策**：暂停 `mm_large600_20261129_221053`，释放仿真锁。禁止放宽碰撞阈值凑数。

**小物体**：ObjectNav 起点离线 400 已填满；Habitat 4 条冒烟 1 通过 / 2 非法构型 / 1 无可达观察位。全量 400 Habitat 验证进行中。

**相关**：`reports/mm_objectnav_1000_v1/LARGE600_PAUSE_SYSTEMIC.md`

## 2026-12-01 — Demo/STOP 修复 + large600_final 正式启动

**模块**：Demo 渲染 / 视觉确认 STOP 握手 / MM-SR 证据 / 起点补齐

**问题**：
- 第三人称看不到完整 Ranger+CR10；四宫格风险。
- plant_011：在线确认≥2 次仍未 `target_confirmed_stop`（hybrid 覆盖 STOP）。
- STOP 证据缺失 → `mm_success=null`。
- 合法起点 553/600，缺口 47。

**操作**：
- 恢复 16:9 第三人称+EE+地图；第三人称 LoS/近距跟随。
- `online_confirmed_force_stop` + scheme_C 尊重 STOP/清 pending；`SAVE_STOP_EVIDENCE` 与 Demo 帧分离。
- `fill_mm_large_starts_gap.py` 补齐 47 → `mm_objectnav_1000_v1_large600_final.json`。
- 冒烟获 ≥5 真实 `mm_success`（plant/tv/chair/bed）。

**实测**：正式批 `mm_large600_final_v1_20261201_104108` 已启动（OUT 在 D 盘 smoke6/formal600_*）。

**相关**：`reports/mm_objectnav_1000_v1/smoke6_panels/`；`…/mm_large600_final_v1_20261201_104108_freeze.json`

## 2026-12-02 — yaw 合入 + 碰撞门控 0.25 + budget400_v2 停机

**合入**：NavigationGoal SE2 + scheme C 终端 yaw（~20°）/`goal_id` 队列；正式预算 **400/374**；FORCE_SPAWN 硬失败。

**碰撞门控**：HM3D 轮地浅接触 `n_y`≈0.25–0.45 在 v1.2（门槛 0.45）被判假侧碰（`chair_085` blocked 174/183）。定为 **`kinematic_collision_v1.2.1`，`SUPPORT_NORMAL_Y_MIN=0.25`**；仍禁 `vs_stage`-only 豁免。

**停机**：`mm_large600_budget400_v2_20261202_142956` STOPPED（124/600，MM-SR≈2.4%）。相对 DIAG500：confirm↓、blocked↑；0.25 **不能**单独解释全部回归。结果仅诊断、不混批。

**相关**：`navigation_goal.py`；`execution_collision.py`；`formal600_budget400_v2_STOPPED.json`

## 2026-12-03 — 恢复 path 无硬 yaw + 清理 budget400_v2

**根因**：`goal_type=path` 上 `yaw_required=True` 使 Hybrid 强制终端朝向 → blocked 暴增、过早 planner_stop。

**修复**：参考 yaw 保留、默认不强制；Hybrid 回归 stuck/behind；MM `stop_safe=None` 不默认安全；确认窗按实例重置。删除 v2 运行树，保留最小诊断。启动 v3。

**相关**：`navigation_goal.py`；`reverse_planning.py`；`mm_evaluator.py`；`target_confirm.py`

## 2026-12-04 — budget400_v3 停机诊断；假障碍解读；轮地穿透阈值

**模块**：Hybrid C / 碰撞分类 / STOP 证据观感

**问题**：
- 正式 v3 Hybrid 接管过高（~38.5%）；MM-SR 4.35%@299。
- compose 主视图「空地大量黑障碍」；`high_block_chair_001` 几乎不动。

**操作/结论**：
- Hybrid：去掉 `path_behind` 单独触发；streak≥3 或 (behind∧streak≥2)；同动作不覆盖。diag8（8 ep）已跑完（未含 chair_001）。
- 主视图黑块 = third-person **渲染伪影**；minimap 黑 = occ+inflation。
- `large_chair_001`：89/97 blocked 来自 `rr_wheel` 地面接触 `distance≈-0.050~-0.051` 刚过旧 5 cm → 误 `robot_env`。升 **v1.2.2**（`SUPPORT_MAX_PENETRATION_M=0.06`+eps）。未重启 600。

**相关**：`execution_collision.py`；`reverse_planning.py`；`reports/.../budget400_v3_DIAG_20261204/`

## 2026-12-05 — chair_001 轮胎误阻塞 v1.2.2 在线验证

**模块**：`execution_collision` kinematic gate

**问题**：静息轮胎穿透约 5.00–5.14 cm 在 v1.2.1（阈值 5 cm）被标 `robot_env`，chair_001 几乎不动。

**操作**：阈值 0.06+eps；离线回放脚本；单轮在线（同 spawn/场景/PPO/C/inf020）；未启 600。

**结果**：离线 89/97；在线误标 0；位移 0.28→4.90 m；剩余 blocked 主因 base/夹爪真碰撞。可进下一阶段导航修复。

**相关**：`reports/mm_objectnav_1000_v1/wheel_support_v122_offline/REPORT.md`

## 2026-12-05 — 目标误确认 STOP 门控（ObjectMap 对齐）

**模块**：`target_confirm.py` / `apexnav_real_episode.py`

**问题**：Python 2-of-3 用原始 YOLO+SAM 直接 latch STOP，绕过 ObjectMap；fill_086 橱柜边缘误确认。

**修复**：可靠 SEARCH（BEST/OVER_DEPTH/SUSPICIOUS）优先；explore 需 vis≥0.05；贴边残缺 defer；世界系关联。

**结果**：离线正负向通过；在线负向通过；在线正向因未靠近存在验证缺口。

**相关**：`reports/mm_objectnav_1000_v1/target_confirm_gate_v1/REPORT.md`

## 2026-12-06 — 接近效率 + ObjectMap 统一 STOP

**模块**：`exploration_fsm.cpp` / `exploration_manager.cpp` / `object_map2d.*` / `target_confirm.py`

**问题**：chair_083 在 0.25 m 处 Stuck 杀局、未进 1 m；STOP 仍靠 5%/贴边启发式而非 ObjectMap。

**修复**：近目标 soft REACH + confirm-look 预算保留；stand-off native 回退；发布 `/object/reliable_target`；删 5%/贴边硬门；空检测不挤占 2-of-3。

**结果**：083 在线 MM 成功（0.60 m@78）；fill 无错误确认；009 仍高 blocked。

**相关**：`reports/mm_objectnav_1000_v1/approach_objectmap_v1/REPORT.md`

---

## 2026-12-07 — Hybrid 阻塞对齐 + ObjectMap 三态 STOP

**模块**：`reverse_planning.py` / `apexnav_real_episode.py` / `target_confirm.py` / `object_map2d.cpp`

**问题**：chair_009 Hybrid 清图可走但 Habitat 拒动（gripper/d455）；倒车振荡；`reliable=0` 与 pending 混淆致 SEARCH 绕过；空窗时效差；083 近距仅 1 次 ok 凑不齐 2-of-3。

**修复**：tip+扫掠；failed-motion；soft_align 预算；三态 reliable；空检测入窗+grace+TTL；settle LOOK。

**结果**：v1e — 083 MM 成功；fill 无误 STOP；009 mismatch 45→2、接管 38%→3.6%，min_d 仍≈2.95 m。

**相关**：`reports/mm_objectnav_1000_v1/hybrid_block_objectmap_v1/REPORT.md`

## 2026-12-10 — 正式600暂停 + STOP/GT 诊断修复

**模块**：`target_confirm.py` / `mm_evaluator.py` / `apexnav_real_episode.py`

**问题**：formal600 跑至 259/600，MM-SR≈6.6%；62 次在线 STOP 中 32 次为 pending+SEARCH_SUSPICIOUS fallback 误确认；plant 多例缺 GT semantic ID 被记为 MM 失败。

**操作**：方案 A 暂停（progress=259，锁释放）；对照原版 HM3D-v2 1000-ep（SR 74.4%）；离线漏斗；收紧 STOP fallback 仅 SEARCH_BEST；goal object_id 收集 GT ID；缺 ID → mm_success=None。

**结果**：单元测试通过；离线估计可阻止 29 次错 STOP、损失 3 次真 STOP；未 resume 600；未改膨胀/预算/碰撞阈值。

**相关**：`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/REPORT.md`

## 2026-12-13 — 地图/接近/效率（formal600 暂停后）

**模块**：`exploration_manager.cpp` / `apexnav_real_episode.py` / 离线重评

**问题**：259 轮 MM≈6.6%；SEARCH→观测落差大；0.28s/步空等；首帧 UNKNOWN 被过度归因。

**操作**：goal-id 离线重评；确认 F0 下 UNKNOWN 非主因；LOS 外伸接近替换各向同性 d+offset；MAP_SYNC_WAIT 0.05；plant flower/vase 别名；catkin 重建 exploration_node。

**结果**：离线 MM 17→19；verify5 在线进行中；不 resume 600。

**相关**：`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/REPORT_MAP_APPROACH_SPEED.md`

## 2026-12-16 — 保持 0.7× 整机，调整 Hybrid C 执行恢复

取消再缩小底盘的计划，保留以往缩放分析。MapROS 的膨胀点云排除了原始占据格，旧离散检查还会漏掉侧面。旧失败记忆不能约束原生重试，满拒倒车可能按命令量计费，PPO 段末同步也发生在底盘探测之后。

改为有向足迹扫掠和每步重算，统一探索恢复，增加关节同步复检。第一版与第二版分别暴露全局倒车额度耗尽和净位移重置不可达，第三版转为滚动窗口。初始化和正常转向被误判为循环后，第四版增加接触条件、隔离环视历史、采用实测短转向。旧 soft_align 和冻结至位移逻辑退役。根据暂停清单修正了正式批次尚未启动的过时记载。

两版固定 30 轮均完成。第四版降低满拒，但进退循环、四向全拒和成功例回退仍存在。详见 [通行回归报告](../../reports/mm_objectnav_1000_v1/passage_20261216/REPORT.md)。

## 2026-12-16 — 小地图与原生占据层核查

此前记忆误将 Demo 黑格解释为含膨胀的占据层。核对 MapListener 和末次原生规划快照后更正。bed_076 的左侧开阔区域存在误占据，旧深度配新位姿可离线复现这些格子。另有无有效投影却仍写入旧射线的记录。详见[离线对照](../../reports/mm_objectnav_1000_v1/passage_20261216/REPORT.md#右下角地图与实际可达性)。

## 2026-12-16 — 修复等待重发和 MapROS 点云残留

等待期间统一复用动作后的 EE 观测，点云保留容量并逐帧清空有效长度。两轮配对中，旧版 11 次空投影仍有射线，新版 42 次空投影均无射线。bed_076 进入卧室但距离未达标，chair_066 未确认。详见[建图修复两轮实测](../../reports/mm_objectnav_1000_v1/passage_20261216/REPORT.md#建图修复两轮实测)。

## 2026-12-16 — Compact Ranger 底盘 30% 预检

按新的 30% 目标单独做离线检查。保留轮组和安装高度时，单轮转向已超出目标宽度。原后箱也会与置中的 CR10 活动臂相交。停止在几何检查阶段，未修改 URDF 或执行导航实验。详见[几何检查](../../reports/mm_objectnav_1000_v1/compact_geometry_20261216/REPORT.md)。
