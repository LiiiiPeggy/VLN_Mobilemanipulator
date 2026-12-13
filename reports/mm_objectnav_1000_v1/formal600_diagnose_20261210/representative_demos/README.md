# Representative Demos（ApexNav-MM 冻结 `76d3fd8`）

完整报告：[`../REPORT_REPRESENTATIVE_DEMOS.md`](../REPORT_REPRESENTATIVE_DEMOS.md)

## 媒体位置（宿主机，不进 Git）

`/media/ubuntu/D/VLN_shared/runs/habitat_rangercr10/mm_objectnav_1000_v1/representative_demos_20261213/`

每个 `demo_XX_*/` 含：

- `demo.mp4` → 指向 `diagnose_repdemos_20261213/.../demo/apexnav_ranger_paper_demo.mp4`
- `keyframes/`（3–5 张）
- `stop_evidence/`（若有）
- `package.json`

本目录下各 `demo_XX_*/media` 为上述路径的符号链接。

## 快速打开

| Demo | Episode | 视频 |
|---|---|---|
| 01 | large_chair_076 | `.../demo_01_success/demo.mp4` |
| 02 | large_sofa_fill_089 | `.../demo_02_success/demo.mp4` |
| 03 | large_toilet_059 | `.../demo_03_blocked/demo.mp4` |
| 04 | large_bed_076 | `.../demo_04_turn_blocked/demo.mp4` |
| 05 | large_chair_fill_087 | `.../demo_05_approach/demo.mp4` |
| 06 | large_chair_052 | `.../demo_06_execution/demo.mp4` |
| 07 | large_sofa_088 | `.../demo_07_exploration/demo.mp4` |
| 08 | large_bed_002 | `.../demo_08_false_positive/demo.mp4` |
| 09 | large_chair_066 | `.../demo_09_observed_no_success/demo.mp4` |
| 10 | large_plant_fill_099 | `.../demo_10_observed_no_success/demo.mp4` |

索引：`demo_manifest.json`、`demo_detail_compare.json`、`failure_taxonomy_fix30.json`。

打包脚本：`package_demo_slot.py`（仅整理已有 run，不改导航）。
