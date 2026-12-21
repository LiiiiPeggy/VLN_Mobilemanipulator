# BeliefMapNav 中文实现分析

更新于 2026-12-20。本文只分析论文、公开代码和本项目适配，不实现新的三维语义价值图。首轮 Habitat episode 尚未运行，涉及真实体素数、显存和截图的条目一律标待验证。

论文：NeurIPS 2025 BeliefMapNav。代码参考提交 `c9800d09c2e0f0203a0efbee976d421afade7456`。上游无根目录 LICENSE，源码留在独立目录，不重新发布。

## 1. 三维体素地图如何初始化？

论文 §3.3 把信念地图写成 `B = {(u, b_u)}`，`u ∈ Z^3`。代码在 `vlfm/mapping/openfusion/state.py` 的 `BaseState.__init__` 创建 Open3D `VoxelBlockGrid`，属性为 `tsdf/weight/color`。HM3D 参数在 `config/openspace/build.py`：`voxel_size=0.25`，`block_resolution=1`，`block_count=50000`。`CFState` 另外分配置信度哈希表、分层得分哈希表和 CLIP 特征库。

运行时由 `habitat_policies.HabitatMixin` 读取相机内参，并调用 `build_slam()`。真实首帧后的活动体素数待验证。

## 2. 每个体素实际存储哪些数据？

代码侧至少有：

- TSDF、权重、RGB：`VoxelBlockGrid`
- 观测置信度：`conf_hash_map`
- 场景/区域/物体三级得分：`hash_scale_score`
- 三级特征索引：`emb_keys`，特征在 `embedding_book`

论文写的是每层 CLIP 特征 `v̂_u^{l_s}` 和置信 `ŝ_u^{l_s}`，再合成标量信念 `b_u`。代码没有单独存一个名为 posterior probability 的场。Demo 若展示 `score_map` 或 `semantic_gain`，必须按原名标注，不能写成概率。

## 3. RGB-D 如何投影和融合？

`slam.VLSLAM.get_pyramid_clip_embedding` 用 SAM2 出实例 mask，再按尺度 1/2/4 切块提 CLIP 特征。`CFState.update` 先走父类 TSDF 积分，再把深度反投影到体素，按像素取三级特征和置信，并用哈希表做“更高分/更高置信才更新”。多帧不是简单平均，而是保留更高置信观测。

论文附录的多尺度 patch 与代码尺度列表一致。真实融合是否跑通待首轮验证。

## 4. 地图分辨率、空间范围、显存占用是多少？

论文 §4.1：0.25 m，约 45,000 个体素，单卡 4090 约 13 GB。代码默认 `block_count=50000`，`voxel_size=0.25`，`block_resolution=1`，因此一个 block 就是一个 0.25 m 体素。`CFState.embedding_book` 初始 `100000 x 512`。本机 A6000 实测峰值待首轮记录。

## 5. 目标类别如何转换为语义先验？

六个 HM3D 类在 `itm_policy.ITMPolicyV2.__init__` 写死房间/区域/物体短语和分层概率。未见类别调用 `_get_object_attributes()`，提示词要求输出三层、每层三个短语。论文 §3.3.2 还要求 LLM 给出 relevance `α`。代码对六类使用硬编码概率；未见类别的原提示不返回分数。本项目对未见类别暂用层内均匀概率，并记录 `probability_source=uniform_unseen_category`。这是适配，不是论文原式。

本轮 LLM 已改为本地 `qwen3-vl:8b-instruct-q8_0`，不再调用 GPT-4o。

## 6. Scene、Area、Object 三种语义如何融合？

论文用三级 scorer：Scene 看体积和实例数，Region 看密度，Object 看单位实例密度。代码对应 `get_scene_level_score`、`get_area_level_score`、`get_objects_level_score`。常数与论文 `w1=0.05, w2=0.1, w3=2, w4=0.01` 并不逐字相同，例如 Scene 代码是 `object_num/20 + volume/10`。最终 `compute_sum_similarity` 对三层特征分别与文本比相似度，取层间最大后再按概率加权求和。

## 7. 多帧语义特征如何更新？

`update_embedding_book` 维护特征库。体素侧仅当新的分层得分高于旧值时替换 `emb_keys`。置信度同样取历史最大值。这与论文“每层只保留最高置信特征”一致。

## 8. 观测置信度如何计算？

`compute_confidence_from_depth_torch` 用距离是否落在最佳观测区间、以及可选的 yaw/pitch 视场衰减。最佳距离来自六类硬编码区间，或未见类的 `_get_observation_range_attributes()`。论文 §3.4.1 只说检测置信随图像边缘和距离下降，没有给出与代码完全相同的分段公式。

## 9. 先验和后验信念如何计算？

论文：先验 `b_u = Σ α · sim + sim_target`；后验 `b_post = p_v · b_u`。代码没有直接生成名为 `b_post` 的数组。实际使用：

- `score_map`：三层 CLIP 相似度加权和，再平方归一化到约 [0,1]
- `active_confidence_value`：观测置信
- `active_uncertainty_value = 1 - confidence`
- `semantic_gain = active_uncertainty_value * score_map`

`get_uninspected_points` 里就是这组量。它们对应“还不确定且语义相近”的搜索收益，不是论文后验概率本身。

## 10. 如何处理已观测但未发现目标的区域？

论文用可见性图把“看过但没检测到”的位置后验压低。代码用高置信观测降低 `1-confidence`，从而降低 `semantic_gain`。已充分观察且不像目标的体素，搜索收益会下降。是否与论文 Figure 4 的可见性图数值一致，待首轮可视化核对。

## 11. 如何处理遮挡和可见性？

`compute_info_gain` 把候选前沿的四个朝向做投影，再用当前 TSDF `world.ray_cast` 得到渲染深度，只保留与渲染深度接近的体素。这是代码里的遮挡/可见性实现。未观测体素计入 `explore_gain = 未观测体素数 * 0.007`。论文对应 `w_unobserved=0.01`，数值不同。

## 12. 三维信念如何参与前沿收益计算？

对每个前沿四个朝向计算 `information_gain = explore_gain + semantic_information_gain`，其中语义项是视场内 `uncertainty * score * render_confidence` 之和再乘 `semantic_gain_weight=1.5`。随后 `SA_inte.py` 用 GPU 模拟退火优化前沿访问顺序。论文 §3.5 写的是按观测信念加权的期望路程；代码优化的是信息增益序列。这是重要差异。

## 13. 最终规划是否保留高度信息？

语义图保留三维坐标。前沿和局部 PointNav 仍主要在二维占据图上规划。`get_uninspected_points` 用高度窗过滤显示点，例如语义点约在地面以上 0.2–2.0 m。楼梯场景另有多层 obstacle map。因此“三维信念 + 二维执行规划”是当前公开实现。

## 14. 相机高度、观察方向及俯仰角如何确定？

论文与 Habitat 配置都是高 0.88 m、640×480、HFOV 79°。本容器 Hydra 解析结果与此一致。动作为前进 0.25 m、转向 30°、抬头/低头 30°。初始化阶段连续左转 12 次做环视。俯仰由 `_pitch_angle` 跟踪，楼梯时会主动 LOOK_UP/DOWN。环视计入 500 步预算。

## 15. 哪些模块可用于移动机械臂主动感知？

可迁移的是：三维体素语义存储、分层 CLIP 特征、观测置信、遮挡射线、信息增益和“未见类属性生成”。这些能给机械臂提供“下一视点看哪里”的价值，而不依赖底盘专用网络。

## 16. 哪些模块需要重新设计？

需要重做的包括：圆柱离散动作与 PointNav、把三维收益压到二维前沿、0.88 m 固定相机、六类硬编码先验、以及论文 0.1 m 成功半径。机械臂还要处理工作空间、末端相机外参和操作可达，不能直接复用当前 STOP 流程。

## 17. 论文公式与公开代码有哪些差异？

| 项目 | 论文 | 公开代码 |
|---|---|---|
| 成功半径 | 0.1 m | 上游默认 0.1 m；本项目评测改为 0.2 m |
| LLM | GPT-4o | 原 GPT-4o；本项目改为本地 Qwen3-VL Q8 |
| 体素数 | 约 45,000 | `block_count=50000` |
| 后验 | `p_v * b_u` | `uncertainty * score_map`，无同名后验场 |
| 未观测权重 | 0.01 | `explore_weight=0.007` |
| 规划目标 | 期望搜索路程 | 前沿信息增益 + 模拟退火 |
| 分层 scorer 权重 | 文中给出一组 w | 代码常数不完全相同 |
| 六类先验分数 | LLM 生成 | 代码写死 |
| 成功检测 | 开集检测 + GPT-4o 确认 | YOLO/GDINO/SAM + 本地 VLM 确认 |

## 可视化接口核对

`visualize_voxels_and_points`、`visualize_sampled_points`、`visualize_points_with_values` 仍走 matplotlib 三维窗口，且部分函数假设旧的外参类型。`get_score_map` 调用 `compute_sum_similarity` 时少传了 probability，不能直接当现成 Demo 接口。首张三维合成图应从 `get_uninspected_points` 取出的活动体素坐标和 `score_map`/`semantic_gain` 离线叠加到 Habitat 第三视角，并做深度遮挡。该截图待首轮 episode。

## 本项目适配，待首轮验证

- 独立容器 `vln-beliefmapnav`，只保留 `cupy-cuda11x==13.4.0`
- 本地 Qwen 图像走 `/api/chat`，不回退云端
- 启动脚本覆盖 `success_distance=0.2` 和原生相机
- small400 类别 id 映射为 bottle/bowl/cup/remote
- SAM 空 mask 不再丢帧，也不再复用上一张图的 mask

验证分级：chair 冒烟 `native_smoke_20261221_belief_chair_smoke5` 达到 `SINGLE_EPISODE_OK`。56 步后主动 STOP，success=1，SPL 0.6893，DTG 0.044 m。Qwen3-VL 看图确认 chair。该结果是单轮冒烟，不是正式 600 成绩。

<a id="rednet"></a>

## 2026-12-20 RedNet 单模型验证

使用 [BeliefMapNav 上游指定的 Google Drive 权重](https://drive.google.com/file/d/1U0dS44DIPZ22nTjw0RfO431zV-lMPcvv/view)，以共享缓存软链接提供给 `/workspace/BeliefMapNav/data/rednet_semmap_mp3d_40.pth`。文件大小 656550984 字节，CRC32C 与服务器返回的 `g8lbxA==` 一致。本地 SHA256 为 `f94d1c62a73bc05690ae29200d3dbd033ff243e7ce91755d1cd928bde844f995`。

在 vln-beliefmapnav 容器禁用 GPU 验证。PyTorch 2.0.1 强制 weights_only 模式无法解析旧权重里的 NumPy 标量。仅在本次验证进程内限制反序列化类型并调用原 load_rednet，严格加载 epoch 53 的 81972552 个参数。单帧合成 RGB-D 前向返回有限值，形状为 [1,480,640]。2026-12-21 04:16 CST 在同一容器用默认 `torch.load` 再次读取该文件成功。整套策略加载及真实 Habitat 首轮仍待验证。
