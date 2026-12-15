# MEMORY.md — 长期有效知识

只记录经代码/配置/运行验证、可长期复用的信息。  
临时进度见 `PROGRESS.md`；决策与排障过程见 `PROCESS.md`；完整日志在 `runs/` / `reports/`。

## 1. 研究目标与平台约束

| 项 | 内容 |
|----|------|
| 目标 | 复现并对比六套零样本 / goal-oriented 导航 baseline，再适配移动机械臂 VLN |
| 目标平台 | AgileX **RangerBox-CR10**（四轮转向底盘 + Dobot CR10 + AG95）；策略与仿真参考 `LocoManip_Lab`，NBV 感知/规划参考 `NBV_Mobilemanipulator` |
| 仿真主栈 | Habitat（各 baseline 版本不同，见下表）；后期再接 Isaac / 实机，勿提前混用 |
| 硬约束 | 不破坏 NBV/FKIE/SSMI/REMANI；不改上游默认评估协议；大文件落 `/media/ubuntu/D/VLN_shared` |

## 2. 宿主机环境（导入时快照 + 2026-10-29 复核）

证据：`reports/source_versions.md`；本机 `nvidia-smi` / `docker version`。

| 组件 | 值 |
|------|-----|
| 主机名 | `ubun` |
| OS | Ubuntu 22.04.5 LTS |
| GPU | NVIDIA RTX A6000，49140 MiB，Driver **550.163.01** |
| CUDA（驱动侧） | 12.4 |
| Docker | **27.3.1**，Compose **v2.29.7**，nvidia runtime 可用 |
| 磁盘 | `/` 约 245 GiB 可用（~93%，紧张）；`/media/ubuntu/D` 约 1.9 TiB 可用（大数据优先） |
| 项目根 | `/home/ubuntu/locomani/VLN_Mobilemanipulator` |

宿主机已有长期容器（**禁止动**）：`nbv_fkie`、`nbv_ssmi`、以及 `lxy`/`zxg`/`zfy`/`hkp`/`chn`/`cjf`/`gly`/`yly` 等。`scene_graph:latest` **无** habitat_sim，不可当 VLN 基座。

本机 conda 中**无** baseline 专用环境；评测一律走 `vln-*` 容器。

## 3. 仓库布局与共享数据

```
VLN_Mobilemanipulator/
  baselines/{VLFM,ApexNav,MSGNav,APRR,SG-Nav,UniGoal}/
    docker-compose.yml                          # 每套独立 compose
  shared/docker/Dockerfile.{habitat024,habitat025,apexnav,lite}
  shared/{datasets,checkpoints,cache}/          # gitkeep 占位
  shared/{datasets,checkpoints,cache,runs}_large → /media/ubuntu/D/VLN_shared/...
  runs/<Baseline>/                              # 摘要结果
  reports/                                      # 审计报告
  scripts/strip_nested_git.py                   # 导入后剥离嵌套 .git
  .codegraph/                                   # CodeGraph 本机索引（勿提交）
```

- 大权重/场景/缓存写入 `shared/*_large`（D 盘），不要写满根分区。
- `.gitignore` 已排除 datasets、checkpoints、cache、常见权重后缀与嵌套 `.git/`；`pointnav_weights.pth` 有例外规则（VLFM 自带导航权重）。
- VLFM/ApexNav compose 只读挂载 NBV 仓内 GroundingDINO 权重目录（若存在）：`NBV_Mobilemanipulator/checkpoints/grounding_dino` → `/shared/weights/grounding_dino`。

## 3.0 CodeGraph（代码检索，2026-12-16）

| 项 | 内容 |
|----|------|
| 用途 | 符号搜索、调用图、单点源码+依赖、改动影响；方便 Agent 定位函数/类 |
| CLI | `/home/ubuntu/.local/bin/codegraph`（当前 **1.1.3**） |
| 本仓索引 | `.codegraph/codegraph.db`（`.codegraph/.gitignore` 忽略 DB；仅跟踪该 ignore 文件） |
| 规模（启用时） | ≈8600 files / 15 万 nodes / 32 万 edges；`codegraph status` 显示 up to date |
| 常用命令 | `query` / `explore` / `node` / `callers` / `callees` / `impact` / `files` / `sync` |
| 相邻仓 | `LocoManip_Lab`、`UniLab` 等亦可有各自 `.codegraph/` |
| 边界 | **不**替代 `AGENTS/PROGRESS/MEMORY/PROCESS` 工程记忆；大改代码后必要时 `codegraph sync`（或 `index`）刷新 |

## 3.0b 架构精简面（2026-12-16 已执行）

**正式唯一运行面**：

`vln-rangercr10-integrate` + `run_mm_formal_defaults.env` + `run_apexnav_real_episode.sh` / `run_mm_objectnav_batch.sh` + stage416 z030 + `inf020_soft030` + Hybrid C + `mm_v1`。

| 类别 | 处理 |
|------|------|
| Git | `main` + `develop`；诊断分支归档 tag `archive/mm-formal600-diagnose-20261210` 后删除 |
| `run_integrate_defaults.env` / agentA/B 入口 | **已删除**；历史仅 Git/`reports/` |
| 膨胀 overlay | **仅** `inf020_soft030`；历史 yaml 已删（Git 可追溯） |
| evaluation/lists | **保留**；正式指针仅 `*_stage416_final` / small400 |
| 一次性 hy1/diag/agent 批跑脚本 | **已删除**；通用 test/verify/render/PPO host 保留 |
| 规划 | **仅 Scheme C**；A/B 代码已删 |
| blocked recovery | **无 gimbal_look_down**；保留 opposite_turn / forced_* |
| LOOK gimbal 相机模式 | tabletop 对照仍可用；正式 LOOK=`ppo_ee_rpy` |
| model_9999 / z040 / stage410d 入口 | **已删除**；权重仍在 D 盘，勿物理删 |
| 六 baseline | **全部保留**（VLFM/ApexNav/MSGNav/APRR/SG-Nav/UniGoal） |
| 空 `configs/` | **已删** |

原则：新改动只挂正式唯一路径；不平行加 compose/runner/defaults；不引入 Manager/Factory/Registry。  
证据：`reports/architecture_cleanup_20261216.md`（入口/分支）、`reports/architecture_cleanup_phase2_20261216.md`（A/B·gimbal recovery·overlay·旧队列）。架构清理阶段 **已结束**。

## 3.1 Docker 镜像规划

| 镜像名 | Dockerfile | 服务 | 说明 |
|--------|------------|------|------|
| `vln-habitat024` | `Dockerfile.habitat024` | `vln-vlfm` | **正式 + VLFM deps commit**（2026-11-01）：`fe6b1ca643fd`，19GB；sim 0.2.4 + lab 0.2.420230405 + torch 1.12.1+cu113；Aliyun apt/pip；LAVIS/spacy/MobileSAM/GD 在容器内装后 `docker commit`；open3d 需 `dash<3`（pydantic v1） |
| `vln-habitat025` | `Dockerfile.habitat025` | `vln-msgnav`（及暂挂的 sgnav/unigoal） | **正式**（2026-10-31）：`ff049f5c4eed`，22.6GB；CUDA 11.8 + torch 2.0.1 + habitat-sim 0.2.5；须 Aliyun apt。MSGNav 运行时 extras：`vln-habitat025:msgnav-deps`=`1b1bdc94f963`（HiPart/pytorch3d/clip/`ollama`；勿 recreate 冲掉未 commit 层） |
| `vln-apexnav` | `Dockerfile.apexnav` | `vln-apexnav` | **正式 + 单 ep 运行时 commit**（2026-11-01）：`50e76a268b26`（`:single-ep-deps`/`:latest`，28.2GB；build 底 `118284656358`）；CUDA 12.1 + torch 2.5.0+cu121 + habitat-sim/lab **0.3.1**；**numpy 钉死 1.23.5**；运行时含 LAVIS/GD/MobileSAM、ROS Noetic（自 `nbv-fkie:noetic` **镜像**拷贝）+ catkin `exploration_node`；compose 挂 `/media/ubuntu/D/VLN_shared` 同路径；证据 `runs/ApexNav/single_episode_status.md` |
| `vln-lite` | `Dockerfile.lite` | `vln-aprr` | 基于 `pytorch/pytorch:2.3.1-cuda12.1` 的轻量审计镜像 |

容器名固定为 `vln-{vlfm,apexnav,msgnav,aprr,sgnav,unigoal}`，与 `nbv_*` / 他人容器隔离。  
证据：`runs/_build/habitat024_status.md`、`runs/_build/habitat024_retry.log`。

## 4. 六个 baseline：架构与依赖差异

上游 SHA 权威表：`reports/source_versions.md`。下表为文档宣称栈；**VLFM / MSGNav / ApexNav 已在本机容器验证到 `BATCH_OK`**（其余仍偏文档级）。

| Baseline | 任务形态 | 关键栈（文档宣称） | Habitat | 官方 Docker / 环境入口 | 额外注意 |
|----------|----------|-------------------|---------|------------------------|----------|
| **VLFM** | ObjectNav；frontier + VLM value map | Python 3.9；torch 1.12.1+cu113；GroundingDINO；LAVIS；可选 Spot | sim `v0.2.4`；lab `0.2.420230405`（`pyproject.toml`） | compose → `vln-habitat024`；上游另有 `docker/Dockerfile` | **BATCH_OK**；需 yolov7；`data/pointnav_weights.pth` |
| **ApexNav** | ObjectNav；target-centric fusion + 自适应探索 | conda `apexnav_environment.yaml`；torch 2.5.0（cu118/121/124） | **sim/lab 0.3.1** | compose → `vln-apexnav` | **BATCH_OK**；VLM=`vlm.*` 多端口；ROS Noetic planner |
| **MSGNav** | ObjectNav / GOAT-Bench；多模态 3D scene graph | Python 3.9；torch 2.0.1+cu118；open-clip；ultralytics | **sim 0.2.5**；vendored `habitat-lab/` | compose → `vln-habitat025:msgnav-deps` | **BATCH_OK**；需 LLM API（`gpt-5.6-sol`） |
| **APRR** | OVMM / Home-Robot 系 | 依赖 Facebook `home-robot` + Habitat challenge 镜像文档 | 随 home-robot / habitat-lab 子树 | compose → `vln-lite`（审计用）；完整栈仍参考官方 challenge 镜像 | 子模块未完全初始化；评测脚本 `runb.sh` / `run_rl.sh` |
| **SG-Nav** | ObjectNav；在线 3D scene graph → LLM | Python 3.9；habitat-sim 0.2.4；GLIP / GroundingDINO / SAM | **sim 0.2.4**；vendored `habitat-lab/` | compose → `vln-sgnav`（habitat025 族） | **必须**用 `tools/agent.py` 覆盖 habitat-sim 的 `agent/agent.py`；MP3D 须**官方** `.navmesh` |
| **UniGoal** | 统一 goal（image/text；object 仍在完善） | Python 3.8；sim/lab 0.2.3；Grounded-SAM；detectron2；pytorch3d | **sim/lab 0.2.3**；`third_party/habitat-lab` | compose → `vln-unigoal` | 与 SG-Nav 同组作者；接口相近但版本更旧；论文主任务偏 HM3D IIN |

### Habitat 版本互斥（重要）

`0.2.3`（UniGoal）/ `0.2.4`（VLFM、SG-Nav）/ `0.2.5`（MSGNav）/ `0.3.1`（ApexNav）**不可**混装进同一 conda/容器环境。这是六套独立 compose/容器的主要技术理由。镜像层若仅差 Python 包，可共享同一 CUDA base，但环境前缀必须隔离。

## 5. 关键启动命令（本机路径）

路径均相对于各 `baselines/<Name>/`。带证据的标「已验证」。

- **VLFM**（BATCH_OK）：`scripts/run_vlfm_batch8.sh` → 容器内 `python -m vlfm.vlm.*` 12181–84 + `python -m vlfm.run habitat_baselines.test_episode_count=8`
- **ApexNav**（BATCH_OK）：`scripts/run_apexnav_batch8.sh` → ROS + `python -m vlm.detector/itm/segmentor.*`（**不是** `vlfm.vlm`）+ `habitat_evaluation.py --dataset hm3dv2 test_epi_num=0..7`；镜像 `:single-ep-deps`=`50e76a268b26`
- **MSGNav**（BATCH_OK）：`scripts/run_msgnav_batch8.sh` → `run_hm3d_evaluation.py -cf cfg/eval_hm3d_batch8.yaml --specific 0..7`；密钥仅 `baselines/MSGNav/.env`；`--specific` 时场景列表排序且跳过 shuffle
- **APRR**：`bash runb.sh` / `bash run_rl.sh`
- **SG-Nav**：`scripts/run_sgnav_smoke.sh` / `launch_sgnav_20ep_official.sh`；`SGNAV_NUM_EPISODES`；MP3D **val 11 景**+官方 `mp3d_habitat` navmesh（不扩全库）
- **UniGoal**：`scripts/run_unigoal_smoke.sh`；`python main.py --goal_type {ins-image|text}`；数据：HM3D + IIN v3 + text-goal（见下）

## 6. 移动机械臂 VLN 适配——接口约束（预先遵守）

完整锚点分析（只读）：`reports/mobile_arm_adaptation_analysis.md`；摘要见 `reports/baseline_validation.md` §7。  
在未明确要求前，不做平台耦合重构。适配须遵守：

1. **保留上游评测入口**：Habitat episode、动作空间、成功判定与 SPL 等指标不被静默改写；平台相关改动放在适配层或配置开关后。
2. **观测对齐**：明确 RGB-D 分辨率、相机外参、深度单位与坐标系（光学系 vs link 系）；参考 NBV 工程中 D455 坐标教训（见 NBV `MEMORY.md`，勿在未验证时照搬）。三套仿真相机假设不同：VLFM/ApexNav **0.88 m/≈0°/79°**；MSGNav **1.5 m/−30°/120°**。
3. **动作接口**：VLFM/ApexNav 为离散 Habitat 动作（ApexNav 另有 look± 与 `/cmd_vel`）；MSGNav 为连续 `set_state` 传送。底盘/臂需经显式封装，禁止在算法核心写死 CR10 关节。执行面优先 REMANI：`/ee_goal`、`/ee_current_pose`、`/planning/finish`（`NBV_Mobilemanipulator/scripts/nbv_to_remani_ee_goal.py`）。
4. **地图与坐标系**：frontier / scene graph 假设的 2D 导航网格与 Ranger 四轮转向运动学不同；适配时单独验证足迹与碰撞。Camera→EE：`T_world_ee = T_world_cam · inv(T_ee_cam)` + `--align-remani-ee`（FK vs TF≈0.42 m Z）。
5. **环视计费**：VLFM 12 步、ApexNav 26 步计入 episode；MSGNav 7 视角**不计步**——实机对比须显式计费。
6. **资源隔离**：推理权重与 HM3D/MP3D 场景只放 D 盘共享目录；容器只挂载需要的子集。

## 7. 已验证的工程结论（本仓库）

| 结论 | 证据 |
|------|------|
| 六套源码已导入，SHA 见 `reports/source_versions.md` / `.json` | 导入记录 + strip 脚本 |
| 嵌套 `.git` 已剥离，umbrella 为唯一 Git | `find baselines -name .git` 为空 |
| 大数据走 `/media/ubuntu/D/VLN_shared`；compose 对 VLFM/MSGNav 挂载同路径以解析绝对软链 | `shared/*_large`；各 `docker-compose.yml` |
| `vln-habitat024/025` 正式镜像可用；六 `vln-*` 容器 Up | `docker images` / `docker ps` |
| VLFM=`BATCH_OK`（8/8 无崩溃；SR=25% SPL=0.1164；峰显存 19356 MiB） | `runs/VLFM/batch_8ep_status.md`；D `.../batch_20261101/VLFM/` |
| MSGNav=`BATCH_OK`（8/8 无崩溃；SR_dist=37.5% SPL≈20.7%；峰显存 16507 MiB） | `runs/MSGNav/batch_8ep_status.md`；D `.../batch_20261101/MSGNav/` |
| ApexNav=`BATCH_OK`（8/8 无崩溃；任务成功 6/8；峰显存 12912 MiB） | `runs/ApexNav/batch_8ep_status.md`；D `.../batch_20261101/ApexNav/metrics.csv`；VLM=`vlm.*` 非 `vlfm.vlm` |
| ApexNav 原生 HM3D-v2 val **1000-ep 论文复现**：SR **74.4%** / SPL **37.65%**（论文 76.2 / 38.0；Δ −1.8 / −0.35 pp）；失败主因 **false positive 14.4%**（占失败 56%） | `reports/apexnav_hm3dv2_full_repro.md`；D `.../hm3dv2_full_20261109_231528`；墙钟 ~13.1 h；ROS `:11313` |
| Ranger 执行层：**`kinematic_collision_v1.2.2`**；probe/commit + start/first_blocking/committed；轮地 support=`near_floor∧shallow∧upright`，**`SUPPORT_NORMAL_Y_MIN=0.25`**（v1.2 曾用 0.45，HM3D 轮地 `n_y`≈0.25–0.45 会假侧碰卡死，如 `chair_085`）；**`SUPPORT_MAX_PENETRATION_M=0.06`(+1 mm eps)**（v1.2.1 的 0.05 会把静息轮胎 ~5.0–5.1 cm 穿透标成 `robot_env`，如 `large_chair_001` 空旷卡住）；**禁止** `vs_stage`-only 豁免；离散 0.05 m/5°；`contact_test`≠无碰撞 | `execution_collision.py` |
| 在线 STOP 确认：优先 ObjectMap `reliable=True`；pending 时 **仅** `SEARCH_BEST` 可 EE-confirm（**禁止** SUSPICIOUS/OVER_DEPTH/EXTREME 旁路；formal600 有 29/32 错 STOP 来自 SUSPICIOUS+pending）；世界系/cluster 关联；**不**用 GT 控 STOP；缺 GT semantic ID → MM `None` 非 false；ObjectMap C++ 仍负责导航搜索 | `target_confirm.py`；`mm_evaluator.py`；`reports/mm_objectnav_1000_v1/formal600_diagnose_20261210/REPORT.md` |
| 目标接近：`camera_forward_offset` **禁止**各向同性加到 stand-off 环；先 LOS `object+normalize(start−object)*(d+off)`，再原生 {0.5,0.7,0.85} | `exploration_manager.cpp` `searchObjectPath` |
| 每步 map 同步：value_map 在 depthPoseCallback 更新；**不要**等 vis_timer 0.25s；默认 `MAP_SYNC_WAIT_S=0.05` | `apexnav_real_episode.py` |
| 首帧底盘 UNKNOWN：臂载相机偏移下常见；`startup_prior=initial_footprint` 可规划；formal600 首 unk→NO_PASSABLE 仅少数，非主因 | `base_unknown_assoc_259.json`；`REPORT_MAP_APPROACH_SPEED.md` |
| plant GT 名常为 flower/flowerpot/vase；收集须含别名 + episode goal `object_id` | `_collect_gt_semantic_ids` |
| Demo/`stop_compose` 主视图黑三角、灰白切面 = Habitat **third-person 渲染裁剪/穿模伪影**，不是 Bullet 障碍；右下角 ApexNav minimap 黑格 = 深度投影占据 + inflation（才是规划障碍语义） | STOP 证据 `stop_compose` / `stop_third` / `stop_map` |
| 相机模式：`fixed_base` / `fixed_base_gimbal`（云台 LOOK 对照） / `legacy_arm_look`；**默认 LOOK=`LOOK_BACKEND=ppo_ee_rpy`**：teleop-PPO `ee_offset_rpy` 俯仰末端（Z hold），Habitat 只同步关节；`gimbal` 为旧对照 | `camera_modes.py`；`ppo_mujoco_raise.run_mujoco_ee_orient`；`--look_backend` |
| 短预算批 `MAX_STEPS=50`（init26 后≈24 explore；`MAX_EXPLORE=100` 不生效）≠ 协议预算 `150/100`；禁止混算 | `SHORT_BUDGET_50.md`；`short50_corrected_stop_accounting.json` |
| short50 合并 24-ep：SR_proxy **0/24**（any-phase STOP 校正后仍 0；2× far STOP）；taxonomy：invalid_spawn 4 / zero_trans stall 10 / moved_ok 10 | `ab24_combined_aggregate.json` |
| 连续 3 次相同底盘全拒绝 → 本步改为 gimbal LOOK/反向转（计入预算）；`ACTION_FINISH`≠运动完成 | `apexnav_real_episode.py` |
| STOP/`SR_proxy`：任意 phase 的 STOP + **dtg≤1.0**；dtg=相机→最近 VIEW_POINT **3D**；勿用 `step<26` 过滤漏计 | `ingest_episode_run.py`；`goal_distance` |
| 与 Cursor B 共享 `vln-rangercr10` ROS：formal lock 存在时开发批拒绝启动（exit 75） | `run_exec_collision_baseline_batch.sh`；`budget_ab150/queue_after_formal.sh` |
| ApexNav 需 ROS1 Noetic + catkin planner；Jammy 上可用 Focal Noetic 文件树 + focal `.so`，但 `cv_bridge`/py3.8 boost 与 conda py3.9 不兼容 → 适配层手写 Image | 同 status；`habitat2ros/habitat_publisher.py` |
| MSGNav 需 `ollama` 包（即使 `use_ollama:false` 也会 import） | 已 bake 进 `:msgnav-deps` |
| MSGNav 可用 API：`gpt-5.6-luna`（当前默认示例）/ 曾验 `gpt-5.6-sol`；`gpt-5.5` 404；论文对照需 **gpt-4o**（无密钥则暂停） | 容器冒烟；密钥仅本地 `.env` |
| MSGNav luna **20ep**：SR_dist **50%** / SPL **16.90**（非论文全量；usage 记账仍异常） | `runs/MSGNav/luna_20ep_status.md`；D `.../MSGNav_luna_20ep/` |
| ObjectNav HM3D v2 的 `.json.gz` 需解压为 plain JSON 才可被 MSGNav `json.load` | `.../objectnav/hm3d/v2/val/content_json` |
| open3d 与 pydantic v1：需 `dash<3` | VLFM habitat024 commit 镜像 |
| UniGoal `val_text.json.gz` 的 `episodes=[]` 为设计；文本在 `attribute_data`，episode 来自 IIN；`goal_key`=`{scene}_{goal_object_id}` 与 attrs **1000/1000** 对齐 | `datasets/textnav/` + `instance_imagenav/`；代码 `instanceimagegoal_env.py` |
| IIN 磁盘目录名 `instance_imagenav_hm3d_v3`；UniGoal 期望 `hm3d/v3/` → 接线时软链 | `reports/manual_downloads.md` |
| UniGoal=`SINGLE_EPISODE_OK（弱）`：luna smoke120 `succ=0,spl=0`；批量/论文复现未开 | `runs/UniGoal/smoke_1ep_status.md`；`luna_smoke120/` |
| 共享公开大数据：MP3D 维持 val 11 景；**官方** `mp3d_habitat.zip`（含 `.navmesh`）已装；自算 navmesh **勿用**（已删） | `reports/manual_downloads.md`；`scene_datasets/mp3d/` |
| SG-Nav=`SINGLE_EPISODE_OK`；官方 navmesh 20ep 跑到 **18/20** 中断（18ep SR=0.50 / SPL≈0.131；LLM=luna ≠ 论文 GPT） | `runs/SG-Nav/smoke_status.md`；STAMP `20261109_230909` |
| SG-Nav/UniGoal VLM：OpenAI 兼容 `image_url` 必须 `{"url":"data:..."}`；model8 易超时 → 重试 + soft-fail | `scenegraph.py`；UniGoal `src/utils/llm.py` |
| SG-Nav 容器需 `pytorch3d==0.7.4`；GLIP CUDA 去 THC（`common.hpp`） | `vln-sgnav`；`GLIP/.../cuda/*.cu` |
| Ranger+CR10 适配落在 `adapters/habitat_rangercr10/`，不改 baseline 默认配置 | 目录 + compose `vln-rangercr10:bullet` |
| LocoManip URDF/ARM 仍钉扎 `rangercr10-teleop` @ **`ec5fd65`（stage 4.10d 几何）**；**正式 PPO** 为 Stage4.16 **`models/ranger_cr10/stage416/model_18000.pt`**（SHA-256 `58d468a9…3cdc`；obs=117 act=8 scale=0.25 hist=3 @10Hz；`PPO_HOME_PROFILE=stage416`）。旧 `model_9999.pt`（`94ffb7af…7ce5`）及 bundle 保留回退。接口同构 MLP；**禁止**只换 ckpt 路径却沿用 4.10d home | `constants.py`；`run_mm_formal_defaults.env` |
| 现网 VLN 镜像均 `built_with_bullet=False`；URDF 需专用 bullet 构建 | `habitat_sim.built_with_bullet` |
| EGL 修复后原生 URDF-in-Habitat 可用；混合 Demo 仍作后备 | `run_kinematic_demo.sh`；`reports/habitat_rangercr10_integration.md` |
| URDF Z-up→Habitat Y-up 根旋转必须 `Ry(-π/2)*Rx(-π/2)`，否则底盘倾倒 | `kinematic_demo._urdf_to_habitat`；`up_dot_hab_y≈1` |
| 底盘高度经轮贴地后 `DEFAULT_BASE_Y≈0.4419`（轮半径 0.125） | `kinematic_demo.py`；`snap_wheels_to_floor` |
| ObjectNav 原始起点常不适配完整 Ranger+CR10 → `find_adapted_start`，须标 `adapted_episode` | `spawn_utils.py` |
| Stage **4.10d** 默认臂 `[0.236,0.086,-2.398,-0.830,-1.335,0]`；D455 **顶装** AG95；MuJoCo 光学≈0.88 m，Habitat FK≈0.857 m、水平、near=0 | `ARM_DEFAULT`；`fk_compare_stage410d_*` |
| URDF/D455/PPO **必须共钉扎**；禁止旧侧装 URDF + 新 PPO | `URDF_HABITAT` pin `stage410d_ec5fd65` |
| LOOK（历史臂适配）：joint3 ±0.6 rad；4.10d 下 INIT/DOWN/UP near≈0。**现默认改走 `LOOK_BACKEND=ppo_ee_rpy`**，见下表 | `camera_view_diag.py`；`look_offset_rpy` |
| 真实 ApexNav ROS 闭环：孤立 master `:11312`；勿占 NBV `:11311` | `run_apexnav_real_episode.sh` |
| FSM 前 26 步 init lookaround；其后 `callActionPlanner` | `exploration_fsm.cpp` |
| free 过少/NO_PASSABLE：近场遮挡+狭窄出生+膨胀；开阔 ep + 4.10d 可达 free≈180 与多步 FWD | `20261104_114652` vs `real_20261103_124521` |
| Demo 占据图必须订阅 `/grid_map/*`；论文风白底配色 | `map_listener.py`；`map_style.py`；`demo_compose.py` |
| Demo 价值热力复用原生 `/grid_map/value_map`（ApexNav.rviz 黄→红）；仅叠 free；occ 不被覆盖 | `map_listener.render_panel`；`VALUE_*` in `map_style.py` |
| Demo 应按 `sdf_map/resolution`（0.05 m）填充 cell 足迹，避免 1px 散点假边框；不改规划输入 | `map_raster.py`；`habitat_rangercr10_map_raster_fill.md` |
| 环视放射状在原始 `/grid_map` 点云中已存在（稀疏角向采样）；与 1px 可视化空隙需区分 | `compare_map_raster_styles.py` |
| Habitat HFOV=79° 方像素：fx=fy≈388.191，VFOV≈63.45°（**禁止** HFOV×H/W 得 fy） | `camera_model.pinhole_from_hfov`；launch fy=fx |
| Optical→ROS：`R_ros=C@R_optical`（勿用 `C@R@C.T` 发 camera pose）；render=`optical@Rx(π)` | `hab_optical_rot_to_ros`；`mat4_hab_optical_to_ros_pose` |
| `/habitat/odom` 默认真实底盘 XY；旧相机 XY 代理仅 `legacy_camera_xy_proxy` | `ros_dynamic_publisher` |
| ApexNav TURN=π/6≈30° → 水平重叠 **49° ≈ HFOV 的 62%**（勿写「49%」）；旧 VFOV=59.25° 已降级 | `habitat_rangercr10_camera_odom_coord_fix.md` |
| 缺 TURN_DOWN 时高度滤波易清空地图；光轴俯仰以 FK/`camera_world_matrix` 实测为准（PPO LOOK 已校准 ±30°） | `apexnav_real_episode._execute_action`；`pose_look_views/` |
| `planner_first_call_diag` 是 Python 近似，不是 C++ frontier/A* 正式结果 | `planner_first_call_diag.py` 头注释 |
| 原生规划诊断：`exploration/plan_diag_*` → `native_plan_diag.jsonl`；建图流水线 `map_ros/pipeline_diag_*` | 可关；不改决策 |
| a5e291b 后运行时几何验收通过；yr17 30° 可持续探索；修复前 eF36/HY1 底盘起点 UNKNOWN→NO_PASSABLE | `habitat_rangercr10_geomreg_30deg_native_plan.md` |
| GRID_STATE：UNKNOWN=0 FREE=1 OCCUPIED=2；勿把 unknown 拒绝计数当成唯一失败原因 | `sdf_map2d.h`；native plan diag |
| 相机邻域 FREE ≠ 底盘起点 FREE；臂载 D455 相对底盘 XY 偏移 ≈0.65 m | `base_start_unknown_diagnosis.md` |
| 地面带 AGL[0,`filter_min_height`] 原丢弃→`height_other`；适配 `ground_free_ray_enable` 只打 free 射线不写 OCCUPIED | `map_ros`；`SDFMap2D::inputFreeRayCloud2D`；`algorithm_rangercr10.xml` |
| groundfree 后：eF36 起点 FREE+20×EXPLORATION；yr17 对照 OK；HY1 起点仍 UNKNOWN（部分规划后 NO_PASSABLE） | `reports/base_start_unknown_20261106/` |
| 同帧 `inputFreeRayCloud2D` 必须 **merge** `local_update_*`，否则障碍盒外 OCC 本帧不膨胀 | `sdf_map2d.cpp`；`local_update_merge_20261106` |
| 地面 free 仅 AGL≤`ground_free_max_agl`(0.03)+平面；`(max,filter_min]`→低矮 OCC；禁止整段 0–0.28 当地面 | `map_ros`；`ground_free_geometry_20261106` |
| A* `||nbr-start||≤0.25` 跳过安全检查；起点 UNKNOWN 仍成功 ⇒ 依赖该豁免（observe：`path_relied_near_start_exemption`） | `astar2d.cpp`；`hy1_failframe_20261106` |
| 门控后 short3：yr17/eF36 通；HY1 仍首规划 NO_PASSABLE（free@0.3=0）→ 覆盖不足，可另立补视 | `groundgate_short3_20261106` |
| HY1 钉死 spawn 下首规划 NO_PASSABLE 高度可复现（5/5）；首规划前深度帧 ≈54–57 | `hy1_baseline_repeats_20261106` |
| A/B/C 补视：额外 40 帧@4Hz；C=LOOK_DOWN 朝底盘侧地面；**C 相对 B 无改善**，三组均 free@0.3=0 | `hy1_look_abc_20261106` |
| HY1 固定构型：B/C 车体 0–0.6 m 地面均不在 FOV、无有效深度点；最早缺口=观察覆盖；原生 3D z=5/10/20 cm→OCC 正常 | `hy1_chassis_observability_20261106`；`MapROS::diagProcessCloud3DKeepZ` |
| 0.7× half_l≈0.46 m：0–0.3 m 诊断环多在车下；验收用车外带+前向走廊，不等于环带 | `hy1_startup_pose_geometry_20261106` |
| 完整臂搜索：走廊地面几何可见（cand05/06；C 亦可见）；生产平面/离群后走廊端点稀疏（C:62→0）；车下不可见 | 同上；`test_map_cloud_csv_replay` |
| 单帧 MapROS free-ray 候选可进管道，log-odds 端点仍常 UNKNOWN；起点在车下可能仍 UNKNOWN→接口问题另立 | 同上 |
| cand05 静态多帧：走廊 FREE 于 N=5→82 后饱和（跨度~0.25 m）；起点 absent；帧计数以 pipeline `frame_seq` 为准 | `hy1_cand05_static_multiframe_20261106` |
| 走廊地面门控最早损失在 **voxel**（C:62→0；cand05:27→3）；非先被平面/离群清零 | `gate_stage_loss_diag.json` |
| HY1 首规划包围底盘：主因 **UNKNOWN moat**（0–0.3 全 UNKNOWN 且在车下；车外 0.3–0.6 仍以 UNKNOWN 阻断）；非近场 OCC/膨胀；拒绝 unknown≫0、occ/inf=0 | `hy1_surround_nontraversable_20261106`；run `..._hy1_base_rep_v2_r1_20261106_191426` |
| `map_pipeline_diag.start_raw_occ` = **相机格**；`native_plan_diag.start_raw_occ` = **底盘**；二者不可混读 | `map_ros.cpp` pipeline 窗口 |
| 相机偏置已进链路：sensor_pose optical、odom=chassis、射线起点=camera_pos_；legacy 代理关；环视 0→1 同点重投影深度误差 max≈1.8 mm | 同上；`ros_dynamic_publisher` |
| 最近 FREE≈0.52 m > A* 0.25 m 豁免 → 本帧豁免救不了 NO_PASSABLE；禁止据此扩大豁免 | `native_plan_diag`；`astar2d` |
| `startup_prior_mode`：`none`（默认）\|`initial_footprint`；F0=底盘足迹一次生成；仅规划查询放行 F0∩UNKNOWN；不改地图；`initial_footprint` 关闭 0.25 m near-start skip | `astar2d`；`algorithm_rangercr10.xml`；`hy1_startup_prior_20261107` |
| `startup_prior_expand_m`：各向外扩（米）；有效半轴=足迹半轴+expand；launch 默认 0；Ranger `initial_footprint` 入口默认 **0.3**（可 `EXPAND_M=0` 回退） | `astar2d`；`run_apexnav_real_episode.sh`；`hy1_startup_prior_expand_20261107` |
| 先验 ≠ 视觉 FREE ≠ 完整足迹安全验收；外扩仍拒 OCC/inflate/F0 外 UNKNOWN，禁止恢复 0.25 m skip 凑通 | 同上 |
| ObjectNav e2e（24-ep，expand=0）：先验消除 start_blocked（5→0）；b100 SR_proxy A 2/24→B 3/24；SPL N/A；B 主失败 `explore_no_goal` 14/24 | `reports/startup_prior_e2e_20261107.md`；`ab24_b100_20261107_123427` |
| HY1 冻结：expand 0→0.3 cells 221→729，可达仍 5/26（其余非单靠足迹外 UNKNOWN） | `hy1_startup_prior_expand_20261107` |
| `obstacle_denoise=none\|median3`：仅滤当前帧障碍投影（OCC 写入/膨胀前）；不改 FREE/射线延长；剔除≠FREE | `sdf_map2d`；`algorithm_rangercr10` launch |
| expand0.3 去噪 A/B（同 24-ep）：A none SR 3/24，B med3 4/24；start_blocked=0；inflate↓~28%；主失败仍 explore_no_goal；**默认 denoise=none** | `reports/obstacle_denoise_ab_20261107.md` |
| ObjectHold：`SEARCH_OBJECT` 下高置信 object 云瞬时为空时，有界复用上一拍接近点（≤12 miss、≤3 m），避免立刻切 frontier | `exploration_fsm.cpp`；`MAX_OBJECT_HOLD_MISS` |
| yr17 首次接近失败：seq67 无 Navigation Mode 日志→云空；非停止门控、非从未检测；Hold 后 yr17 SR_proxy 成功 | `reports/object_approach_hold_20261107.md` |
| expand0.3+Hold 24-ep：SR_proxy 3/24→4/24；原成功保留；曾选中未完成 5→4；主剩余失败仍多为从未 SEARCH | `ab24_hold_20261107_231416` |
| HM3D ObjectNav 六类须映射为 Apex 检测/LLM 标签：`plant→potted plant`、`tv_monitor→tv`、`sofa→couch`（与 `HM3D_ID_TO_NAME` 一致）；`Labels.py` **无** `category_to_coco`/`id_to_name` | `vlm/Labels.py`；`llm_answer_hm3d.txt`；`apexnav_real_episode` |
| 未映射时 plant/sofa/tv_monitor：`read_answer` 键缺失→`llm_warn`；YOLO 不命中 COCO → 全剧 `n_detections=0` → 永不 SEARCH（类 B，Hold 批 14/16） | `reports/discovery_label_map_20261108.md` |
| 映射修复 24-ep：有效候选 10→24；SEARCH_BEST 8→13；SR_proxy 4→5；原 4 成功保留；+`dd4b_plant_5`；explore_no_goal 16→11 | `ab24_labelmap_20261108_220204` vs Hold |
| 映射后主剩余：有检/近义簇不进 SEARCH_BEST，或 SEARCH 后 `stop_not_near`（勿再改映射阈值） | 同上；tv 簇常 label≠0 |
| ObjectNav `view_points`：每个 goal 一组**离散 agent 位姿**（xyz+四元数+iou），非单点最优、非连续范围；成功看最近视点。HY1 plant 单实例可达数百点 | episode.json；Habitat DistanceToGoal |
| Ranger 评估距离（**默认**）：**相机光学 xyz → 最近 VIEW_POINT 三维欧氏距**；底盘水平/POINT 仅诊断。视点高度≈站立高，3D 含相机 AGL 差。官方 Habitat 仍是 agent→VIEW_POINTS | `goal_distance`；`DIST_CAMERA_VIEW_POINTS_3D` |
| SR_proxy=`planner_stop ∧ dtg≤1.0`；dtg=相机–视点 3D；**不可直接比论文 SR**；`success_claimed` 恒 False | `ingest_episode_run.py`；`apexnav_real_episode` |
| **在线 STOP 仍=ApexNav REACH（底盘/`next_pos_`）**，评估相机距不触发 STOP。若要「相机到视点附近再停」：推荐把视点反解为底盘停靠点 \(p_{vp}-R\cdot t_{cam}\)（目标偏置）；适配层强制 STOP 为次选。**待实现** | 设计结论 2026-11-26；未改 FSM |
| `get_object` 的 `label_indices`：0=目标类，>0=similar_answer 辅助；`ndet>0`≠目标类候选；SEARCH 成功口径用 SEARCH_BEST | `get_object_utils.py`；LabelMap 分类表 |
| STOP 判据：底盘距接近点 `next_pos_` < 0.20（soft 0.45）；与 eval viewpoint/中心无关 | `exploration_fsm.cpp` REACH_DISTANCE |
| 改 `path_searching` ABI 相关接口后须同步重编 `exploration_manager`（仅编前者会 segfault=infra_fail） | `adapters/habitat_rangercr10/README.md` |
| Ranger ObjectNav 适配成功代理：`planner_stop` ∧ dtg≤1.0 m；官方 SPL / 净位移本路径不算（无 geodesic/位姿轨迹） | `summarize_startup_prior_e2e.py` |
| 父 shell 污染 `FORCE_SPAWN_JSON` 会导致错场景；复测脚本须钉死路径 | `run_hy1_baseline_repeats.sh` |
| 豁免反事实须静默检查边+采样，禁止因起点 UNKNOWN 单独置位，禁止污染 reject 计数 | `astar2d.cpp` checkPointSafetySilent |
| GT occ 探针是 navmesh **邻域**审计，不是 precise false-occupied rate | `gt_false_occupied_probe` |
| ITM cosine 须在同帧 RGB-D 之前发布到 `/blip2/cosine_score`，否则 value_map 融旧分 | `apexnav_real_episode` 发布顺序；`value_map2d.cpp` |
| 7fps 离线重渲染勿对已含价值热力的 paper map 做 legacy 重映射 | `demo_7fps_from_run._is_paper_or_value_map` |
| Demo **录制默认 2fps**（`apexnav_ranger_paper_demo.mp4`）；**仅用户明确要求时**再离线 7fps。7fps 可看清轮胎滚动，但勿默认生成；勿用 ffmpeg 加速 2fps 冒充 7 Hz | `run_apexnav_real_episode.sh` ffmpeg；`demo_7fps_from_run.py`；`run_demo_7fps.sh` |
| Demo 7 Hz：按真实时间戳插值重渲染，检测/地图内容 hold | 同上 |
| Demo 地图 inset：橙=已执行 traj，紫=原生 A* `selected_path`（有 `plan_diag`/`astar_plan_ros` 时）；在线 `render_panel(plan_xy=...)`，离线 `overlay_astar_path_on_demo.py` | `map_listener.py`；`apexnav_real_episode`；`scripts/overlay_astar_path_on_demo.py` |
| Ranger 底盘碰撞半长/半宽 ≈0.651/0.435 m；外接 R≈0.783 m；ApexNav 默认膨胀 0.18 m **小于** 足迹 | MuJoCo `base_link_col`；`apexnav_rangercr10_frontier_inflation.md` |
| Habitat→ROS odom 航向须 `hab_yaw+π`（与 `(-z,-x)` 位移一致）；否则恒差 180° 导致 TURN_LEFT 空转 | `hab_yaw_to_ros`；`ros_dynamic_publisher.py` |
| ApexNav `optimistic=false` 时未知格进 ESDF 障碍；膨胀↑会进一步吃掉 free | `sdf_map2d.cpp`；足迹对照实验 |
| 适配膨胀档：**默认 `inf020_soft030`（硬0.20+软R=0.30/w=2.0+lock）**；历史 `inf020_soft010` / `legacy018`(P0) / `halfwidth` / `halfwidth_softcost` / `mid030` / `ranger_safe`；`lock_obstacles_inflation` 解耦 Habitat radius | `overlay_*.yaml`；`run_mm_formal_defaults.env`；`sdf_map2d` lock |
| 软代价距离场须用 inflate-only ESDF（`distance_buffer_obs_`），勿用含 UNKNOWN 的 `getDistance`（optimistic=false 会压 frontier） | `astar2d::edgeTraversalCost` |
| 在线 ≥0.30 m 半径即可把开阔图 free 压到 ≈0–1；窄场景 yaw 修复后仍 `NO_PASSABLE` | `real_yawfix_open_mid030_*`；`real_yawfix_narrow_legacy018_*` |
| HM3D val 100 景；ObjectNav-v2 val content 36 与场景对齐；MP3D 11 景可用但本轮未跑 | `scene_datasets/hm3d/val`；`objectnav/hm3d/v2/val/content` |
| Ranger 足迹筛选：重算 navmesh r=0.18/0.435/0.485/0.783；Top 几何场景 HY1、yr17、eF36、LT9、k1cup | `scene_clearance/`；`apexnav_rangercr10_scene_screening.md` |
| 大场景原起点易 NO_PASSABLE；spawn 偏好 clearance≈0.55 m 且 offset≤1.5 m 后 yr17 多步 FWD×6/1.5 m | `spawn_utils.prefer_open_clearance`；`real_wide_yr17_openband_*` |
| Habitat 四轮可视化：4WS+URDF 左右轴符号；由底盘 ΔSE2 / PPO segment `wheel_q_final` 驱动的**运动学**关节更新（位姿插值后 7fps 可见滚动）；臂静止时轮胎冻结；≠轮地动力学 | `kinematic_demo._update_wheels_from_base_delta`；`wheel_q_final` in chassis segments；`wheel_kinematics_smoke` |
| spawn 探针须 `update_wheel_joints=False` 并复位轮角，否则大场景易 NaN FK | `spawn_utils.py` |
| Top-5 均可 `entered_callActionPlanner`；多步规划：yr17=SEARCH_EXTREME，eF36=EXPLORATION；HY1/LT9/k1cup 早停 | `top5_openband_compare.json` |
| yr17 legacy018 路径足迹回放 oriented_safe_ratio=0（中心 clearance 降至 <0.435） | `footprint_path_safety/yr17_openband/` |
| 规划成功 ≠ 足迹安全 ≠ 寻物成功；须分三层记录 | `apexnav_rangercr10_top5_explore_safety.md` |
| 适配层整机均匀缩放：`robot_scale`→生成 URDF（xyz+mesh scale）+ 贴地/足迹/相机 AGL 目标；默认 1.0× 不变 | `robot_scale.py`；`scale_urdf.py`；`RangerCr10KinematicEnv` |
| `scaled_robot_proxy_070`：半宽≈0.304 m，相机目标 0.616 m；yr17 足迹 safe_ratio 1.0；不可冒充实机成绩 | `apexnav_rangercr10_scale070.md` |
| 缩尺改善足迹安全 ≠ 自动更长探索；HY1 早停在 0.7× 仍在 | `scale070_compare_batch_*.jsonl` |
| 初始化抬臂：MuJoCo 原生 teleop-PPO（`ee_command_from_offset`）；Habitat **只同步臂关节**；禁止 IK 替代。**正式不再用 Stage4.10d raise z040**；stage416 用 `z_hold=0.30`（`ppo_raise_stage416_m18000_z030.json`）。纯 z000 使 Hab 相机过低、破坏 SEARCH | `ppo_mujoco_raise.py`；`run_mm_formal_defaults.env` |
| LOOK_UP/DOWN（**默认评测**）：`LOOK_BACKEND=ppo_ee_rpy`；同一权重 `dpos=(0,0,z_hold)` + `drpy=(0,∓π/6,0)`——**ee pitch 与 Hab optical 符号相反**；正式 `PPO_LOOK_DIR=.../ppo_look_bundle_stage416_m18000_z030`（`z_hold=0.30`）；episode 强制 `legacy_arm_look` FK。旧 `ppo_look_bundle_model9999` 仅回退 | `look_offset_rpy`；`run_mm_formal_defaults.env` |
| PPO LOOK 实测（0.7× hy1 开敞 SE2）：LEVEL optical≈+1.6° / cam_AGL≈0.878 m；UP≈+29.9° / 0.857 m；DOWN≈−30.4° / 0.860 m | `reports/integration_20261122/pose_look_views/ppo_look_*_{side,ee_rgb}.png`；`ppo_look_capture_meta.json` |
| 截图/机载 RGB：**必须** `observe_ee_only()`（`sync_agent_sensors` 只填 `_ee_T`，不 `_set_agent_pose`→易得到贴地假视角） | `kinematic_demo.observe_ee_only`；`capture_ppo_look_side_ee.py` |
| 云台 LOOK 旧对照：`LOOK_BACKEND=gimbal` + 空 `PPO_RAISE_JSON`；`fixed_base_gimbal` 只改姿态不改光心相对底盘 | `camera_modes.py` |
| 0.7× FK：抬臂后 TCP AGL≈0.811 m（目标 0.88±0.02 未达）；D455 optical≈0.881 m 且水平（≠TCP） | `ppo_raise_habitat_fk_070.json`；`apexnav_rangercr10_ppo_raise_s070.md` |
| PPO/ApexNav 交接：抬臂完成保持 `arm_q`，再 26 步环视；二者不同时控底盘/臂 | `--ppo_raise_json`；`handover.json` |
| 底盘 MOVE/TURN（**默认保持** `EXEC_BACKEND=ppo_chassis`，勿擅自切回 kinematic-only）：宿主 MuJoCo `vel_cmd` unit segment（`move_forward`/`turn_*`）→ Habitat 回放 body-frame ΔSE2 + `probe_base_motion`；MuJoCo 无 HM3D；对照回退 `kinematic` | `run_mujoco_chassis_segment`；`run_ppo_chassis_bundle_host.sh`；`run_mm_formal_defaults.env`；`--exec_backend` |
| hy1 ppo_chassis 冒烟（2026-11-23）：`.../apexnav_real_integrate/ppo_chassis_hy1_20261123_220210_hy1_plant_0`；默认 demo 2fps；同目录 7fps 仅作点名复查（用户曾确认可见轮运动） | 该 run 目录；`PROGRESS.md` |
| PPO 倒车（`model_9999`，`vx=-0.25`，z040）：0.15/0.25/0.40 m 目标均真实后退（Δ≈−0.19/−0.29/−0.42，yaw/横漂 <3 mm）；unit=`move_backward.json`；**禁止**用前进片段取负伪造 | `ppo_reverse_validation_model9999/`；`run_ppo_reverse_validation.sh` |
| `REVERSE_PLANNING_MODE=C`（**仅 C**）：PPO 基元 Hybrid A* lattice；A/B 已删；KinoAstar 仍为 Dubins+非负 arc（非正式路径） | `reverse_planning.py`；`run_mm_formal_defaults.env`；`run_apexnav_real_episode.sh` |
| HY1 plant 同 spawn 消融（orig 预算）：A moved≈0.85/blocked=29；B≈2.92/23/rev≈1.16 m；C≈4.23/13/rev≈1.74 m；三者均 budget exhausted（非 ObjectNav 成功） | `reports/hy1_reverse_planning_ablation.md`；`reports/hy1_reverse_planning/` |
| BaseCommandFilter 官方：`lock_output=True, hysteresis=0`（抬臂/LOOK/底盘共用） | `ppo_mujoco_raise._official_base_filter` |
| stage416 导航构型（z030）：MuJoCo TCP_xy≈0.75 m（旧 9999+z040≈0.92，−18%）；TCP_AGL≈1.18 m 持平；0.7× 前向 cam offset **0.52**（旧 0.65）；`HYBRID_TIP_EXTRA_M=0.07`；转向扫掠直径≈1.19 m | `reports/.../compact_ppo_stage416_v1/geometry_compare.json` |
| ROS Z 必须发 **AGL**（`hab_y - floor_y`）；绝对 Habitat Y 会使 map_ros 高度滤波错位 | `coord_habitat_ros.hab_pos_to_ros` |
| `/habitat/odom` 默认真实底盘 XY（`odom_xy_mode=chassis`）；旧相机 XY 代理仅 `legacy_camera_xy_proxy` | `ros_dynamic_publisher`（a5e291b 后） |
| Habitat `depth_sensor.min_depth` 会覆盖 `map_ros/depth_filter_mindist`；近距/无效深度须在适配层处理 | 无效→**NaN**（禁改写 5 m/0）；`depth_validity.py` 几何自遮挡；`map_ros` 跳过 NaN |
| 近距改写为 max-range 会在环视中产生虚假占据终点/自由射线 | `habitat_rangercr10_depth_radial_fix.md`；采用 `..._depthfix4_*` |
| catkin 前缀：`/workspace/ApexNav` → `baselines/ApexNav` | devel 路径 |
| HM3D-v2 goals 在 `goals_by_category`；宜滤同层 | `_goals_for_episode` |


## 8. 常见兼容性风险



| 风险 | 说明 | 应对方向 |
|------|------|----------|
| Habitat 小版本分裂 | 见 §4 | 一 baseline 一环境 |
| SG-Nav/UniGoal 挂错镜像 | 文档要 0.2.4 / 0.2.3，compose 暂用 habitat025 | 专用镜像或改映射 |
| MP3D 无 `.navmesh` | ObjectNav `DISTANCE_TO_GOAL` → `geodesic_distance` **segfault** | **优先**官方 `mp3d_habitat` 资产；自算脚本仅应急且 SPL 不可与论文直接比 |
| model8 VLM `image_url` | 传字符串会被网关/兼容层打回 502/超时；OpenAI 兼容需 `{"url":"data:..."}` | UniGoal `src/utils/llm.py`、SG-Nav `scenegraph.py`（对齐 MSGNav） |
| SG-Nav 缺 pytorch3d | `compute_3d_iou_accuracte_batch` import 失败 | 容器 `pytorch3d==0.7.4`（py39/cu118/torch2.0.1） |
| model8 长评测超时 | SG-Nav/UniGoal 长时间卡死或反复 502 | `OPENAI_CALL_RETRIES` + `SGNAV_LLM_SOFT_FAIL=1`；勿当论文 LLM |
| MSGNav open_clip 预训练 | `ViT-H-14-quickgelu`/`dfn5b` 需 HF 大权重；直连常失败 | `HF_ENDPOINT=hf-mirror.com` + D 盘 `HF_HOME` 预拉 |
| `docker compose --force-recreate` | 清掉未 bake 的 pip 层 | 用 `docker commit` tag（如 `:msgnav-deps`）或写入 Dockerfile |
| APRR 子模块不全 | data / detection 未拉全 | 按需补齐 |
| SG-Nav agent 热补丁 | 必须覆盖 habitat-sim `agent.py` | Dockerfile/启动脚本 |
| LLM/API 密钥 | MSGNav 等需在线 LLM | 只用 `.env`（gitignore），勿写入记忆正文 |
| 显存争用 | A6000 ~49GB；他人进程可能占用 | 跑前 `nvidia-smi`；错峰 |
| habitat-sim headless_bullet EGL | 根因常为 `10_nvidia.json` 被清空（0B） | `ensure_egl_icd.sh` 恢复 ICD；勿动宿主机驱动 |
| 原生 URDF 入场 | `vln-rangercr10:bullet` + 物理开启可加载 51+1 links | `run_kinematic_demo.sh` |
| 运动学 vs 动力学 | Demo 为状态写入 | 必须标 `kinematic_state_set`，禁止写成全身动力学 |
| habitat-sim close | 0.3.1 常 rc=134 / heap 噪声 | 以 `summary.status` 判定；脚本接受 0/134 |
| PPO→Habitat 全身控制 | 勿把 MuJoCo 力矩/轮速 ctrl 当 Habitat 驱动；场景几何只在 Habitat | 抬臂/LOOK/底盘 unit-segment：MuJoCo 推理 → sync 关节/ΔSE2；`probe_*` 门控 |
| teleop Z+ 箱顶 | KEYBOARD_BOX_410 Z_OFFSET_MAX=0.40；再抬需训练侧改箱/策略 | 0.7× 上 TCP 0.88 当前不可达；诚实记录 shortfall |
| 抬臂后 NO_PASSABLE | 高度错位 + 相机/底盘起点分裂 + 自遮挡进 occupied | 见 `apexnav_rangercr10_nopassable_after_ppo_raise.md`；禁 optimistic=true 凑数 |
| ApexNav VLM 离线 | bert/blip2/dino 勿直连 HF | `HF_HOME`/`TORCH_HOME` + `/workspace/ApexNav/bert-base-uncased`；dino 权重用 D 盘实文件 |
| 动态相机 | 不可再用固定 +0.88 m | 适配层发真实 EE SE3；第三人称渲染勿覆盖 EE 观测 |
| 桌边视点 pilot | 离线复用生产 `get_object`（YOLO:12184+SAM:12183）；`similar_answer=[]`；查询 cup/bowl/remote/bottle；mug→cup；命中=目标类∧指定实例 IoU≥0.5；确认=≤3 视角≥1 hit；指标名「桌边目标确认率」 | `adapters/.../tabletop_views/`；`reports/tabletop_views_pilot/`；共同起点 `492f53f` |
| 桌边数据根 | A 大图在 D 盘；`reports/.../captures/<pair_id>` 为 symlink；夹具 `fixture_`/`smoke_synth_` 不进正式分母 | `CAPTURE_LAYOUT.md`；`locked_instances.md`（12 例） |

## B：错误 STOP 与 NoFrontierLook（2026-11-20/22 验证）

| 项 | 内容 |
|----|------|
| 独立工作区（历史） | `/home/ubuntu/locomani/B_VLN_Mobilemanipulator`；保全 `/home/ubuntu/locomani/B_followup_safe/` |
| 错误 STOP 根因 | 12/12：`NO_PASSABLE/NO_COVERABLE`→`FINAL NO_FRONTIER`→`ROS FINISH`→`ACTION STOP`；非 SEARCH 选错 |
| 开关 | ROS `enable_no_frontier_look`（默认 false=legacy）；ON 时最多 24 次 TURN_* 计入预算后再 FINISH |
| V2 恢复（候选开关） | Look 左右交替；turn 连续挡：`opposite_turn`→`forced_forward`；仅 `moved_m>0` 清零 escalate；证据 `reports/integration_20261122/b_v2/` |
| 证据 | `reports/ranger_target_discovery_followup/wrong_stop_audit/` |

## ObjectHold 距离门（2026-11-22 approach_fix）

| 项 | 内容 |
|----|------|
| 现象 | over-depth SEARCH 的 `next_pos` 常约 5 m；`OBJECT_HOLD_MAX_DIST=3.0` 首 miss 即 drop |
| 开关 | ROS/`OBJECT_HOLD_MAX_DIST`（launch→exploration_node）；默认 **3.0**；候选 **8.0** |
| 证据 | hy1：hold 8.0 时 keep×26，dtg 0.485→0.167，moved↑；仍无 REACH/STOP（阻断见 soft_reach） |
| 注意 | 正式套件改用 **MM-SR (`metric_version=mm_v1`)**；旧 `SR_proxy`/VIEW_POINTS 仅历史复现 |
| Demo 紫 A* / 红目标：`selected_path`（尾点=红目标）；**默认 `PLAN_DIAG_ENABLE=true`**；缺 `native_plan_diag.jsonl` 则无叠加 | `exploration_rangercr10.launch`；`_refresh_astar_plan_ros` |
| 机载 D455 相对底盘：stage416 z030 @0.7× 正式 **`camera_forward_offset_m=0.52`**（旧 9999+z040 为 0.65）；stand-off 仍走 cam-aware next_pos | `run_mm_formal_defaults.env`；launch |
| ObjectMap 可靠目标 ROS：`/object/reliable_target`；`reliable_flag` **1/-1/0** → Python **True/None/False**；explicit False 不被 SEARCH 绕过；None 仅 SEARCH_* 可回退；正常空检测入 2-of-3（近 ok 后短 grace）；TTL + observation_id 去重 | `object_map2d.cpp`；`target_confirm.py` |
| Hybrid C 足迹：底盘矩形 + tip 半长补偿 + primitive 中间扫掠；blocked 清 pending + failed-motion 短记忆；soft_align 仅倒车后预算；**FORWARD 零位移满拒**计入 streak；倒车预算耗尽且 Hybrid 空搜后 `hybrid_dead_until_move`；opposite_turn 限流≤3 | `reverse_planning.py`；`apexnav_real_episode.py` |
| 近 ok 后最多 2 步 FORWARD→LOOK settle，凑齐 2-of-3 | `apexnav_real_episode.py` |
| 近 stand-off pose_stuck → soft REACH；同 next_pos 保留 ReachConfirmLook 预算，避免 Stuck 杀局 | `exploration_fsm.cpp` |

## MM ObjectNav 1000-v1（2026-11-29）

| 项 | 内容 |
|----|------|
| 正式配置源 | `adapters/habitat_rangercr10/scripts/run_mm_formal_defaults.env` |
| 单轮 / 批量入口 | `run_apexnav_real_episode.sh`；`evaluation/scripts/run_mm_objectnav_batch.sh` |
| MM-Success | 自主确认 STOP ∧ GT 可见≥0.1% ∧ 表面中位距≤1.0 m ∧ 安全；同实例；`mm_success`∈{true,false,null} |
| 在线 STOP | 预测 Mask+Depth；2/3 窗确认 → `/habitat/target_confirmed`；REACH 最多 6 LOOK；**禁止**真值进策略 |
| 共享几何 | `src/observation_metrics.py`（在线/离线共用） |
| 清单 | `evaluation/lists/mm_objectnav_1000_v1.json`（600+400）；小物体 val 语义实例 cup18/bowl56/remote15/bottle86 → 多起点相关 |
| Demo 开销 | 正式 `SAVE_DEMO_FRAMES=0`（跳过逐帧 Demo）；**STOP 证据**由独立 `SAVE_STOP_EVIDENCE=1` 保存 third/EE/map |
| 逐步 RGB/Depth 存盘 | 与 ROS 发布解耦；perf 分支默认 `SAVE_STEP_FRAMES=0`（正式冻结 SHA 仍逐步写盘） | `apexnav_real_episode._publish_obs_bundle` |
| FORCE_SPAWN 路径 | 容器内须 `/workspace/VLN_Mobilemanipulator/...`；宿主机 `/home/ubuntu/...` 不可见会静默忽略并 `find_adapted_start` | `run_apexnav_real_episode.sh` |
| Demo 布局 | 16:9 单画布：第三人称全幅背景 + 左下 EE(检测/Mask) + 右下占据小地图（紫 A* / 橙轨迹） | `kinematic_demo.py`；`demo_compose` |
| 在线确认→STOP | 2/3 确认后强制 `target_confirmed_stop`；scheme_C 清空 pending 且不得覆盖 STOP | `apexnav_real_episode.py`；`reverse_planning.py` |
| 冒烟证据 | `reports/mm_objectnav_1000_v1/smoke6_panels/*_mm_success_*.png` |
| 协议 | `reports/mm_objectnav_1000_v1/evaluation_protocol.md` |

## soft REACH any-stuck（2026-11-23 stop_fix，yaw-aware 修正）

| 项 | 内容 |
|----|------|
| 现象 | SEARCH + next_pos≈0.25 m 时受阻 TURN 需 soft REACH；但首版 any_stuck 用 **XY pose_stuck**，会把成功原地转向误判为卡住 |
| 开关 | `SOFT_REACH_ON_ANY_STUCK` / `soft_reach_on_any_stuck`；默认 **false**；候选 **true** |
| 行为 | ON：MOVE→\|Δxy\| stuck；TURN_L/R→\|Δyaw\|&lt;ACTION_ANGLE/2；LOOK（UP/DOWN）不因 XY 闲置触发 |
| 证据 | 已发布 ON 误 STOP（成功 TURN−30°）；yaw-aware ON：TRUNC TURN dyaw=−0.087 → 合法 STOP；`SOFT_REACH_YAW_AUDIT.md` |
| 近期近成功 demo（云台 LOOK，非 PPO LOOK） | hy1 yaw-aware：`sr_proxy=true`，DTG≈0.48 m，`planner_stop`；视频 `apexnav_real_integrate/stop_fix_yaw_20261123_174959/.../demo/apexnav_ranger_paper_demo.mp4`；证据 `stop_fix/evidence_hy1_yaw_aware/` |
| 相关 | `reports/integration_20261122/stop_fix/` |
| 清理 | 已删 CONTAMINATED joint4、失败 dd4b 重试、重复 `*_clear` 副本、wrapper pid、look bundle `*.jsonl`；保留最终 `ppo_look_*` 与 hy1 demo |

## MM ObjectNav 1000-v1 freeze

| 项 | 值 | 证据 |
|----|----|------|
| 正式配置 | `run_mm_formal_defaults.env`（含 `SAVE_STOP_EVIDENCE`） | scripts/ |
| large600 正式清单 | **`mm_objectnav_1000_v1_large600_stage416_final.json`**（sha256 `fb2861eb…d3f81`；600 全合法：573 原验证 +27 同场景替换；`EPISODE_LIST` 唯一指向）。历史 `large600_final.json` 仅追溯 | evaluation/lists/；`formal_freeze_v1/` |
| 历史 raw/ok | `…_large600.json` / `…_adapted_ok_only.json` 保留不覆盖 | evaluation/lists/ |
| PPO **stage416 model_18000**（正式） | SHA-256 `58d468a9…3cdc` | LocoManip_Lab/models/ranger_cr10/stage416/ |
| PPO model_9999（回退） | SHA-256 `94ffb7af…7ce5` | LocoManip_Lab/models/ranger_cr10/ |
| raise | **z030 stage416**（非 z040）；bundle `ppo_*_stage416_m18000_z030` | D 盘 runs/habitat_rangercr10/ |
| 最近正式批 | 尚未用 stage416 清单开全量；历史 `budget400_v2` STOPPED 勿混批 | `formal_freeze_v1/REPORT.md` |
| 导航默认 | C + soft030 + **400/374** + **cam0.52** + tip_extra0.07 + vis_confirm 2/3；SAVE_DEMO/STEP=0，STOP_EVIDENCE=1；执行层 **v1.2.2 / SUPPORT_NORMAL_Y_MIN=0.25**；PPO stage416 z030；stuck=原生 XY + NearObjectStuck soft×2.5 | `run_mm_formal_defaults.env` |
| spawn 校验 | 正式前须 stage416 z030 初始化合法；工具 `verify_repair_large600_stage416.py` / `replace_unrepaired_27_stage416.py`；**600/600 已合法** | `spawns_large_stage416/`；`REPORT_REPLACE27.md` |
| 历史批 | 500 步 `…104108`=DIAGNOSTIC（FORCE_SPAWN 路径错）；与 budget400_v2 均不可混算 | reports/ |
| 批间禁改 | 持锁禁改导航核心；执行层常量热改经挂载影响后续 ep（须披露） | AGENTS.md |

## NavigationGoal / scheme C（2026-12-03）

- 普通 path：参考 yaw（face best_step）+ **`yaw_required=False`**；勿对每个路径点硬约束终端朝向。
- Hybrid C：转向受阻 / FORWARD 满拒 / path_behind / 有界 post-reverse 对齐；STOP/LOOK 优先；blocked 清队列；空搜后冻结至底盘进展。
- 执行层：**v1.2.1 / SUPPORT_NORMAL_Y_MIN=0.25**。
- budget400_v2 已删大体积产物；诊断最小集 `budget400_v2_DIAG_MINIMAL_20261203`。正式下一批：`mm_large600_budget400_v3`。
