# PROGRESS.md — 当前状态

更新时间：2026-12-04（e2e→formal v3 启动中）

## 已完成

- 删除失败批 `mm_large600_budget400_v2_20261202_142956` 运行目录（~2.2G）；最小诊断见 `reports/mm_objectnav_1000_v1/budget400_v2_DIAG_MINIMAL_20261203/`。
- 普通 path **`yaw_required=False`**；Hybrid 仅 stuck/behind/有界 post-reverse 对齐；LOOK/STOP 不清错覆盖。
- MM-SR：`stop_safe=None` 不再默认安全；缺证据 unscorable。
- 确认：跨实例不清窗合并已修。
- 碰撞门控保持 **v1.2.1 / 0.25**。
- 清理 sandbox 伪跑：`reports/.../runs_out` 空目录与 docker.sock 失败 host log；e2e 门禁改为要求真实 completion（非 missing_summary）。
- 正式入口：`run_mm_formal_defaults.env` + `run_mm_objectnav_batch.sh` + `run_apexnav_real_episode.sh`；链式启动 `reports/mm_objectnav_1000_v1/launch_e2e_then_formal_v3.sh`。

## 进行中

- e2e8 → 正式 `mm_large600_budget400_v3_*`（六类×100，400/374，OUT 在 D）。

## 下一步

- 小物体 400 暂缓。
