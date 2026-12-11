# OTIOZ 协议：能写什么、四个坑、手补清单

## 1. 可用子集

只使用剪映《OTIO 协议 V1.0.0》里明确的子集：

```text
Timeline.1 → Stack.1 → Track.1 → Clip.1 / Gap.1
TimeRange.1 / RationalTime.1（rate = 1000，即毫秒）
ExternalReference.1（target_url 指向包内相对路径）
MissingReference.1（可编辑文字）
metadata.jianying：canvas / transform / scale / rotation / keyframes / cover / media_references
```

- 画布：`{"ratio":"9:16","width":1080,"height":1920}`。
- 封面：`Timeline.metadata.jianying.cover` 存 `material_id`，并在 `media_references` 里声明同 id 的引用。
- 文字：`text / font_size / text_color / alignment / bold_width / line_spacing / border / shadow`，位置走 `clip.transform`。
- 关键帧：`metadata.jianying.keyframes` 下 `scale.x / scale.y / transform.x / transform.y / rotation`，每项是 `[{time_us, value}]`。
- 坐标归一化：`x=(cx-540)/540`，`y=(960-cy)/960`；缩放相对画布宽。

## 2. 四个硬约束（违反会静默失败）

### 2.1 关键帧末点必须早于片段结束

- 统一压到 `dur - 0.02s`，绝不等于时长。
- 证据：同一张分镜表，末点等于时长时连续 6 次导入无记录；改成 `dur-0.02s` 后 3 套全部导入成功。

### 2.2 一个镜头只放一个片段

- 不为模拟缓动把镜头拆成 2–3 段；连续片段之间会生成 0ms 缺口，整包被拒。
- 缓动曲线只能进剪映手补（关键帧右键缓入/缓出）。
- flip 例外用「压扁的 A + 满屏的 B」两颗 clip，但它们在**不同轨**，不是同轨拆段。

### 2.3 时间先量化到毫秒

- 例如 0.95s 镜头在 55% 处拆段得到 522.5ms，浮点相减会落成 0ms Gap。
- 正确做法：所有起点先 `int(round(sec*1000))`，再用整数毫秒算间隔。

### 2.4 ZIP 结构与 deeplink

- ZIP **根目录**直接是 `content.otio` 与 `media/`，不要套一层父目录。
- 用 `zipfile.ZipFile(out,"w",ZIP_DEFLATED)` 逐文件写入，arcname 用相对路径。
- deeplink 只有在剪映**停在首页**时调用才稳定，每次导入只推一次。
- `featureEntry` 只 `quote` 一次；重复编码会解析失败。

```python
payload = {"sence": "main", "feature": "import_otio",
           "feature_context": {"otioz_url": os.path.abspath(path)}}
url = ("videocut://com.ies.videocut/uganchor/anchor_point/import_otio"
       "?featureEntry=" + urllib.parse.quote(json.dumps(payload), ensure_ascii=False, safe=""))
subprocess.run(["open", url])
```

- `sence` 是协议原字段拼写，别「纠正」成 sense。

## 3. 失败症状对照

| 症状 | 常见原因 | 修法 |
|---|---|---|
| 导入日志无记录、无报错 | 关键帧末点 = 时长；同轨拆段产生 0ms Gap | 末点压 `dur-0.02`；一镜一片段；毫秒量化 |
| 草稿出现但时长 0 或轨道为空 | ZIP 多套了一层目录，找不到 `content.otio` | 重打包，`content.otio` 放根 |
| 素材丢失/黑屏 | `target_url` 与包内路径大小写或目录不一致 | 用相对路径，打包前校验存在性 |
| deeplink 无反应 | 剪映不在首页；`featureEntry` 被二次编码 | 回首页重推；只编码一次 |
| 文字位置整体偏移 | 字体族未写入，导入后按默认字体重排 | 预期内，进剪映统一字体后微调 10–30px |

## 4. 写不进去的效果与替代做法

| 想要的效果 | 原因 | 替代做法 / 手补位置 |
|---|---|---|
| 真缓动曲线（ease-out 贝塞尔） | 关键帧只支持线性插值 | 关键帧右键缓入/缓出；或提高采样密度（0.06s 一点） |
| 圆形/椭圆人像蒙版 | 无 mask 通道 | 剪映里选中照片 → 蒙版 → 圆形 → 调羽化 |
| 径向暗场 / 渐变压暗 | 无渐变、遮罩图层 | 黑色纯色层 + 圆形蒙版 + 羽化，不透明度 45–55% |
| 转场 resource_id（叠化、闪白、3D 翻牌、擦除） | 无真实资源 ID 不可猜 | 硬切 + 0.14–0.26s 纯色块近似；进剪映加「划入/擦除/叠化」 |
| 字体族 | 只能写字号/颜色/描边，不嵌字体 | 导入后全选统一字体（黑体类或宋体类） |
| 白卡纸边框 + 投影 | 无边框/阴影滤镜通道 | 剪映加「描边 + 阴影」，或用预渲染卡片贴图 |
| 彩纸屑 / 粒子 | 无粒子图层 | 贴纸面板叠纸屑素材 |
| 白场闪 | 无闪白资源 | 1 帧白色纯色 clip 叠最上层，或用 0.06s 白场图 |
| 音频轨 / BGM | 本次生成器不写 audio 轨 | 手动拖 BGM，按拍长打点 |
| 非等比半屏出血 | 只认等比 scale，非等比会压扁人 | 9:16 等比卡片按半屏宽摆；或改用预裁 540×1920 素材 |
| 调色 / 滤镜 / 颗粒 / 暗角 | 需 effect_id | 剪映调节面板补，轻调即可 |

## 5. 可替换素材位命名

| 模板形态 | 命名 | 规格 | 对应关系 |
|---|---|---|---|
| 单图为主 | `media/photo_01.jpg … photo_NN.jpg` | 1080×1920（9:16） | 一镜一张，文件名即镜号 |
| 多图卡位 | `media/pNN_s.jpg` | 1080×1920 或 540×960（9:16） | NN=镜号，s=卡位号（band1–5） |
| 3:4 版面 | `media/photo_01.jpg` | 1080×1440（3:4） | 与画布上下黑边配合 |
| 封面 | `media/cover.jpg` | 1080×1920 | 首帧或指定时刻抽帧 |

位置、缩放、旋转都写死在时间线里，**换图不改版**。

用户换图三步：

```bash
unzip -o 模板.otioz -d work
# 用同名文件覆盖 work/media/ 下的照片（保持文件名与扩展名）
cd work && zip -r ../新模板.otioz content.otio media
# 剪映停在首页后，用 deeplink 推入 ../新模板.otioz
```

注意：

- 覆盖时保持**同名同扩展名**；大小写敏感。
- 重新打包后根目录必须仍是 `content.otio` + `media/`。
- 多图模板按 `pNN_s` 对应：同一镜号的多个卡位不要互换，否则层级会错。

## 6. 导入验收

- 看 `draft_acion_watch.json`：`type:"import_draft"` 且 `suc:true`。
- 看落盘 `draft_info.json`：时长、轨道数、视频素材数、文字数、带关键帧片段数是否符合预期。
- 例：14B → 20.03s / 10 轨 / 40 视频 / 59 文字 / 36 关键帧；14C → 18.95s / 14 轨 / 55 视频 / 58 文字 / 52 关键帧。
- 新包用新前缀（`_B_` / `_C_`）落草稿，旧草稿一律保留，不覆盖、不删除。
- 不打开编辑页时，以日志 + 明文 `draft_info.json` + 草稿目录三者互证，不靠截图下结论。
