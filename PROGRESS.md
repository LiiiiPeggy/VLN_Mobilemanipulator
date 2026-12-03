# PROGRESS.md — 当前状态

更新时间：2026-12-03（yaw 回归修复；准备 budget400_v3）

## 已完成

- 删除失败批 `mm_large600_budget400_v2_20261202_142956` 运行目录（~2.2G）；最小诊断见 `reports/.../budget400_v2_DIAG_MINIMAL_20261203/`。
- 普通 path **`yaw_required=False`**；Hybrid 仅 stuck/behind/有界 post-reverse 对齐；LOOK/STOP 不清错覆盖。
- MM-SR：`stop_safe=None` 不再默认安全；缺证据 unscorable。
- 确认：跨实例不清窗合并已修。
- 碰撞门控保持 **v1.2.1 / 0.25**。

## 下一步

- e2e8 → 正式 `mm_large600_budget400_v3`（六类×100，400/374）。
- 小物体 400 暂缓。
