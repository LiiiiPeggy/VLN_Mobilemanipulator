# fullscale_camera_workspace

离线 **1.0×** RangerBox-CR10 腕部 D455 观测空间测量，服务 Habitat 视点设计（论文 §3.2 / §4.1）。

- 报告：[`REPORT.md`](REPORT.md)
- 答案表：[`data/answer_table.md`](data/answer_table.md)
- 候选视点：[`data/candidate_viewpoints.json`](data/candidate_viewpoints.json)
- 图表：[`figures/`](figures/)
- 全量样本（共享盘）：`/media/ubuntu/D/VLN_shared/reports/fullscale_camera_workspace/samples/joint_workspace_samples.npz`

## 复现

```bash
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MUJOCO_GL=disabled \
/home/ubuntu/miniconda3/envs/env_isaaclab5/bin/python \
  /home/ubuntu/locomani/VLN_Mobilemanipulator/scripts/measure_fullscale_camera_workspace.py \
  --n-samples 25000 --seed 0
```

CPU / 无窗口；不占用仿真锁与评测 GPU。
