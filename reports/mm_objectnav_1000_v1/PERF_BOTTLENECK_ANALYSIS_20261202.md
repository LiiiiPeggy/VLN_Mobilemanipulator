# Formal600 性能瓶颈分析（2026-12-02）

样本：正式批 `mm_large600_final_v1_20261201_104108` 已完成 **129** 轮（分析时点）。  
**正式批共享导航源码未改**；提速补丁在独立 worktree：`VLN_Mobilemanipulator_perf` / 分支 `cursor/habitat-rangercr10-perf-speed`。

## 1. 耗时排名（有证据）

| 排名 | 环节 | 量级 | 证据强度 |
|---:|---|---|---|
| 1 | Episode 内步进环（等规划 + 感知 + 执行） | 中位 **~1.74 s/step**（均值 3.13） | 强（steps stamp） |
| 2 | 步进前初始化（Habitat/URDF/raise/握手） | 中位 **~166 s**（elapsed−stamp_span）；非法起点仍 **~228 s** | 强/中 |
| 3 | 每轮重复加载 YOLO/DINO/BLIP2/SAM 后端口冲突退出 | 129×4 日志均 `Model loaded!`→`Address already in use` | 强（日志）；墙钟占比待专用计时 |
| 4 | `SAVE_DEMO_FRAMES=0` 仍写逐步 rgb_ee/depth_ee | **4.2 GB + 1.0 GB** / 129 轮；均 ~143 帧、~33 MB RGB/轮 | 强 |
| 5 | 每轮 ROS/roscore/exploration 重启 | host_gap−elapsed 中位 **~21 s** | 中 |
| 6 | 单次检测/分割/A*/PPO/碰撞细分 | — | **现有日志无** → 待开发案例计时 |

补充：`_publish_obs_bundle` 在 WAIT_TRIGGER 以 **4 Hz** 复写 `frame_0000`（与步进帧数统计重合为覆盖写）。

## 2. 冗余结论

1. **感知未常驻复用**：每轮 `docker exec -d` 启动四服务；端口已占用仍完整加载权重。  
2. **readiness bug**：`print("WAIT")` 时 Python/docker 退出码仍为 0，等待循环立刻 break。  
3. **观测发布与存盘耦合**：逐步 PNG 不受 `SAVE_DEMO_FRAMES` 控制。  
4. **FORCE_SPAWN 路径错误（正确性）**：容器内 `/home/ubuntu/locomani/...` **不存在**，强制起点被静默忽略，回退 `find_adapted_start`。15 个 invalid 中 **14** 个运行位姿与校验 spawn 偏差 >5 cm；spawn JSON 仍标 `ok/initial_penetration=false`。

## 3. 15× invalid_initial_penetration

- 根因：**校验清单 pose 未真正注入**（路径不可见），不是放宽碰撞能解决的问题。  
- 碰撞 link 以 `base_link` / `box_link` / 轮系为主。  
- 不删除历史失败；不放宽阈值。

## 4. 18× target_confirmed_stop 但 MM-SR 失败

全部 `reason=wrong_or_invalid_observation_at_stop`；`stop_safe=true`；在线 pred 均 ok。  
GT 细分：

| 类别 | n |
|---|---:|
| EE semantic 中无匹配目标类实例（`per_instance=[]`） | 15 |
| GT 可见但表面距 >1.0 m | 3 |

解读：在线确认多为 **错误实例 / FP**；非证据缺失。本轮不调阈值。

## 5. 提速补丁（仅 worktree）

无损（不改规划/阈值/预算）优先：

- VLM 端口复用  
- readiness `sys.exit(1)` on WAIT  
- `SAVE_STEP_FRAMES=0` 解耦 ROS 发布与逐步 PNG  
- 握手阶段 `save_frames=False`

**会改变行为（相对当前正式批的错误 spawn）**：

- FORCE_SPAWN host→`/workspace` 重写 —— 与冻结清单对齐，但与当前已跑 129 轮起点分布不同，**不可无标注混合**。

## 6. 切换与 ETA

- 当前剩余按 ~5.2 ep/h ≈ **91 h**。  
- 若 VLM 复用+减存盘带来 ~20–35% 墙钟下降（待 A/B 实测），剩余约 **59–73 h**。  
- A/B 需仿真锁；正式批持锁期间只准备代码，不切换。

JSON：`perf_bottleneck_analysis_20261202.json`
