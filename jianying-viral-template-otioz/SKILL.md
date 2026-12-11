---
name: jianying-viral-template-otioz
description: 设计剪映爆款照片模板并生成可导入的 OTIOZ 工程，含节奏与照片占屏率的硬指标自检。当用户要做剪映爆款模板、卡点照片视频、OTIOZ 导出与整包换图，或要验证节奏和照片占屏时使用。不用于普通视频剪辑或非剪映工程。
---

# 剪映爆款模板 · 设计与 OTIOZ 落地

一句话流程：**一套设计系统 → 一张分镜表 → 成片与 OTIOZ 同源生成 → 量化自检 → deeplink 导入 → 整包换图**。

## 何时触发与不触发

- 触发：用户要「剪映爆款模板 / 卡点照片视频 / 图文成片 / 跨年或年度回顾模板」，或要求生成 `.otioz`、deeplink 导入、整包换照片。
- 触发：用户问「照片占屏够不够」「节奏是不是匀速」「为什么 OTIOZ 导不进去」。
- 不触发：普通剪辑、调色、字幕排版、非剪映工程（PR/FCP 原生工程）等与本流程无关的请求。

## 铁律

1. **单一数据源**：一张分镜表同时驱动 mp4 渲染与 OTIOZ 生成，禁止两份时间轴各自维护。
2. **不碰旧资产**：只读用户已有草稿与工程；新包用新名字区分（如 `_B_` 快节奏、`_C_` 多图快剪）。
3. **不靠目测验收**：节奏用 ffmpeg 场景检测，占屏用逐帧面积计算，两者都出 JSON 数据。
4. **写不进去的效果不硬写**：OTIO 只认 transform/scale/rotation/关键帧/可编辑文字，其余进「手补清单」。

## 工作流

### 1. 锁定设计系统

先定死四件事，再动画面：

| 项 | 规则 | 已验证示例 |
|---|---|---|
| 网格 | 瑞士式硬网格，8 的倍数 | 72 / 90 / 120px，边距同量级 |
| 字号 | 六级跨度，最大与最小 ≥10 倍 | 148→20、520→22、480→20 |
| 配色 | 三色锁定，一点色只服务焦点 | 纸 `#F2EFE8`+墨 `#111111`+红 `#E23A2E` |
| 留白 | 每幕 2.6–3.8s 的呼吸，字幕句尾留空拍 | 14/15/16 三套均按此 |

- 一点色只承担「一条竖线 + 一条横线 + 一个圆点 + 一块色块」这类极少元素，绝不做第二主色。
- 大字压照片时先垫径向暗场或压暗层，保证任何底图上都读得清。
- 文字必须让位照片：章节/结语 84–116px，正文 28–46px，页眉/页码 20px。
- 详细参数见 [design-system.md](references/design-system.md)。

### 2. 先写分镜表

按 `assets/shot_sheet_template.csv` 的列写：`t,d,kind,photo,motion,note`。

- 先用「起承转合」排段落，再填镜头；爆点段每镜 0.30–0.32s，落点后接 1.0–1.5s 呼吸长镜。
- 多图镜头按 `split2 / tri3 / pip / five` 标注，并预留内部切点（55% / 55% / 50% / 无）。
- 分镜表就是唯一事实源：渲染脚本读它，OTIOZ 生成脚本也读它。

### 3. 渲染 + 量指标

- 照片一律按 **1.30 倍画布预贴**（1080×1920 画布 → 素材贴 1404×2496），zoom 从 0.70 起跳，最差瞬间仍有 **82.7%** 可见面积，落定 100%。
- 每帧采样计算可见面积：单图取多边形裁剪面积，多图按 painter 顺序栅格化算遮挡后面积。
- 达到门禁再往下走，不达标先改分镜表，不要靠加特效糊过去。

### 4. 生成 OTIOZ

- 用 [otioz_lib.py](scripts/otioz_lib.py) 构造 `Timeline.1 → Stack.1 → Track.1 → Clip.1/Gap.1`，直接复用其 `image_clip / text_clip / track / keyframes / build / packaging`。
- 单图模板：一条主照片轨 + flip 底衬轨 + 装饰 PNG 轨 + 文字轨 + 页码轨。
- 多图模板：`band0` 满屏底图，`band1–5` 卡位；后出现的轨在上层，与 painter 顺序一致。
- 文字按时间贪心装箱到不同轨，保证同轨不重叠。

### 5. 协议自检（不过不许导入）

- 每个关键帧序列末点 `time_us` 必须 **严格小于** 片段时长，统一压到 `dur-0.02s`。
- **一个镜头只放一个片段**，不为模拟缓动拆段。
- 所有时间先量化到毫秒再算 Gap，避免 0ms Gap。
- ZIP 根目录直放 `content.otio` 与 `media/`，不套一层父目录。
- 跑 `python3 scripts/otioz_lib.py --selftest` 与自有 `validate(doc)`，零问题再打包。

### 6. deeplink 导入

```python
payload = {"sence": "main", "feature": "import_otio",
           "feature_context": {"otioz_url": "/abs/path/x.otioz"}}
url = ("videocut://com.ies.videocut/uganchor/anchor_point/import_otio"
       "?featureEntry=" + urllib.parse.quote(json.dumps(payload), safe=""))
```

- `sence` 是协议原字段拼写，不要改成 sense。
- `featureEntry` 只编码一次；先让剪映停在首页再调用，每次导入只推一次。
- 导入后看 `draft_acion_watch.json` 的 `suc:true` 与落盘 `draft_info.json` 的时长/轨道/素材数，不看首页截图就下结论。

### 7. 换图交付

- 单图模板：`media/photo_01.jpg … photo_NN.jpg`，一镜一张，按镜号对应。
- 多图模板：`media/pNN_s.jpg`（镜号_卡位），9:16 竖图，卡位号决定它在哪一层。
- 3:4 版面用 1080×1440，9:16 满屏用 1080×1920；位置/缩放/旋转已写死，换图不改版。
- 交付时说清三步：解压 → 同名覆盖 → 重新打包（根目录保持 `content.otio`）→ deeplink。

## 硬指标门禁

| 指标 | 要求 | 实测基准 |
|---|---|---|
| 平均镜头 | ≤1.2s | 0.43–0.56s |
| 密集段最短 | 0.30–0.32s | 0.30 / 0.32s |
| cut rate | ≥50/min | 105–137/min |
| 最长镜头 | 不出现 3s 静止幕 | 0.95–1.70s |
| 张弛并存 | 0.1s 连闪与 1.0–1.5s 呼吸长镜同时存在 | 标准差 0.31–0.35s |
| 照片占屏 | 逐帧最小 ≥70% | 82.7% / 均值 99.4–99.5% |
| 多图占比 | 25–35%，且与单图交替 | 32.1–33.1%，交替 8 次 |
| 每幕留白 | 目标 2.6–3.8s | 14 为 2.9–3.8s；15 的 3-2-1 短幕 2.0s、收尾 1.6s；16 例外 3.4–5.2s |

数据口径与段落表见 [rhythm.md](references/rhythm.md)。

## 六种入场动效

| 动效 | 做法 |
|---|---|
| zoom | scale 0.70 → 1.06 放大落定 |
| flyL / flyR | 左右飞入，带 ∓8° 旋转 |
| flyU | 下方飞入，带 6° 旋转 |
| push | 1.00 → 1.06 缓慢推近 |
| spin | 0.90 起手，−12° 甩正 |
| flip | scaleX 压扁翻页，下一张满屏打底 |

- 每套至少用 3 种，同段落不要连续同向。
- 五图飞入：间隔 0.18–0.30s（实拍 0.20s），每张先放大到约 1010px 抢视觉，再落到 2-1-2 宫格四角+中心。
- 公式、坐标与多图排版见 [motion-and-layout.md](references/motion-and-layout.md)。

## 协议写不进去的效果

缓动曲线、蒙版、转场 resource_id、字体族、音频轨、非等比出血、边框投影、粒子——一律进手补清单，并给出不依赖协议的替代做法。对照表与替代方案见 [otioz-protocol.md](references/otioz-protocol.md)。

## 自检命令

```bash
# 协议库自检（零依赖）
python3 scripts/otioz_lib.py --selftest

# 节奏：ffmpeg 场景检测 + 间隔统计
python3 scripts/verify_metrics.py scene output.mp4 --thresh 0.06 --dedupe 0.09

# 占屏：单图 overscan 公式 + 多图遮挡后可见面积
python3 scripts/verify_metrics.py area --zoom 0.70
python3 scripts/verify_metrics.py area --cards "195,310,330,0;885,310,330,0;540,960,352,0;195,1610,330,0;885,1610,330,0"
```

验收阈值、JSON 字段和判读方法见 [self-check.md](references/self-check.md)。

## 文件地图

- [design-system.md](references/design-system.md)：网格、字号、配色、留白、文字层级。
- [rhythm.md](references/rhythm.md)：节奏硬指标、起承转合、BPM 与拍长、段落表。
- [motion-and-layout.md](references/motion-and-layout.md)：六动效公式、五图飞入、多图排版与面积账。
- [otioz-protocol.md](references/otioz-protocol.md)：协议子集、四条硬约束、手补清单、换图命名。
- [self-check.md](references/self-check.md)：场景检测与逐帧面积的计算口径。
- [otioz_lib.py](scripts/otioz_lib.py)：最小可用 OTIOZ 写入库，含 `validate`。
- [verify_metrics.py](scripts/verify_metrics.py)：节奏与占屏量化脚本。
- [shot_sheet_template.csv](assets/shot_sheet_template.csv)：分镜表模板。
