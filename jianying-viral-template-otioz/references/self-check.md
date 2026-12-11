# 自检：场景检测 + 逐帧可见面积

目标：用数据证明「节奏不是匀速」「照片始终占屏」，不靠目测。

## 1. 节奏：ffmpeg 场景检测

```bash
ffmpeg -hide_banner -nostats -i 成片.mp4 \
  -vf "select='gt(scene,0.06)',showinfo" -an -f null - 2>&1 \
  | grep -o 'pts_time:[0-9.]*'
```

口径：

- 阈值 0.06 用于快速剪辑；纯色卡片多、颜色接近的片可降到 0.06 以下再人工核对。
- 去掉 0.09s 内的重复检测：闪白会在同一爆点产生两帧变化。
- 以 0 和视频结尾为边界，算相邻切点间隔的 `min / 中位 / max / 标准差 / max÷min`。
- `cut_rate = 切点数 / 时长 × 60`。
- 统计 `≤0.15s` 的爆点个数与 `>1.0s` 的呼吸长镜个数，两者**必须同时 >0**。

判读：

| 结果 | 结论 |
|---|---|
| 中位 1.0–1.2s、max÷min <10 | 匀速，不合格 |
| 中位 0.1s、max 1.5s、max÷min 15 | 张弛成立 |
| 最长无切点区间 >3s | 有静止幕，不合格 |

参考：v1 中位 1.03–1.17s、max÷min 5.6–82、0 个 ≤0.15s 爆点；v2 中位 0.10s、max 1.50–1.53s、标准差 0.31–0.35s、35–59 个爆点、5–7 个呼吸。

## 2. 占屏：逐帧可见面积

### 2.1 单图（overscan 公式）

素材按 1.30 倍画布预贴后，缩放 `s` 时的可见比例：

```text
coverage = min(1, 1.30 × s)²
```

- `s=0.70` → `0.91² = 82.8%`（实测 82.7%，差值为取整与旋转）。
- `s≥0.77` → 满屏。
- 门禁：任意帧最小值 ≥70%。

### 2.2 多图（painter 栅格化）

按图层顺序把每张卡的旋转矩形栅格化，后画的覆盖先画的，统计每个标签的像素占比：

- 单卡可见比例 = 该卡未被后层遮挡的面积 / 画布面积。
- 总覆盖 = 所有卡可见面积之和 / 画布面积。
- 采样步长 4–8px；1080×1920 画布足够稳定。
- 五图段从 `u ≥ 1.62s`（全部落位）起统计；split2/tri3 从 `u ≥ 0.24s` 起统计。
- 只统计设计内的稳态，飞入期遮挡不计入最小值。

门禁：

| 类型 | 要求 |
|---|---|
| 单图逐帧最小 | ≥70%（实测 82.7%） |
| 多图单卡最小 | 记录在案，五图约 9.5–11.0% |
| 多图总覆盖 | 不应长期低于 70%，否则画面发空 |

## 3. 脚本用法

```bash
# 节奏（需要 ffmpeg / ffprobe）
python3 scripts/verify_metrics.py scene 成片.mp4 --thresh 0.06 --dedupe 0.09

# 单图 overscan
python3 scripts/verify_metrics.py area --zoom 0.70,0.77,1.0

# 多图：cx,cy,w,rot 分号分隔（h 自动按 9:16 计算）
python3 scripts/verify_metrics.py area --cards "195,310,330,0;885,310,330,0;540,960,352,0;195,1610,330,0;885,1610,330,0"

# 脚本自检
python3 scripts/verify_metrics.py area --selftest
```

`scene` 输出 JSON：`duration / cuts / cut_rate_per_min / min / median / max / std / max_div_min / burst_le_015 / breath_ge_10 / longest_interval`。

`area` 输出 JSON：`cards / per_card / min_card / coverage`。

## 4. 交付前清单

- [ ] 平均镜头 ≤1.2s，最长镜头 <3s。
- [ ] cut rate ≥50/min，密集段最短 0.30–0.32s。
- [ ] 同时存在 0.1s 连闪与 1.0–1.5s 呼吸长镜。
- [ ] 单图逐帧占屏最小 ≥70%（目标 82.7%）。
- [ ] 多图占比 25–35%，与单图交替。
- [ ] 每幕 2.6–3.8s 留白。
- [ ] 关键帧末点全部 < 片段时长（`validate(doc)` 零问题）。
- [ ] 同轨无 0ms Gap，ZIP 根目录正确。
- [ ] deeplink 导入日志 `suc:true`，`draft_info.json` 与设计一致。
- [ ] 旧草稿与旧工程未被修改。
