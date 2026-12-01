# 战役博物馆

双击本目录的 `index.html` 即可离线查阅《Axis & Allies》1.0.5.0。首页按同盟国战役、轴心国战役和教程列出剧本节点。地图对比可同时选择最多四张关卡或固定遭遇战地图。

## 生成与检查

从工作树根目录运行以下 PowerShell 命令。`$aaPython` 指向已有 Pillow 和 imageio-ffmpeg 的 Python 解释器，`$aaUnpack` 和 `$aaPatch` 分别指向已复审的解包目录与包含 `Localization` 的汉化补丁目录。`$aaNode` 指向已有的 Node.js 可执行文件。

```powershell
& $aaPython -I -B -X utf8 .\campaign-museum\tools\build.py $aaUnpack
& $aaPython -I -B -X utf8 .\campaign-museum\tools\verify.py $aaUnpack $aaPatch --media
& $aaNode .\campaign-museum\tools\check_interactions.cjs
```

构建只覆盖本站的同名导出。校验会检查可达性、链接与片段、素材格式与可读性、来源覆盖和体积，并报告未被网页引用的素材。`--media` 逐个解码音频与影片。Node 测试直接执行站点脚本，覆盖中英文搜索、组合筛选、四地图对比和放大视图。

主会话另用 Edge 在断网的 `file://` 环境验证了桌面和手机视口、搜索、键盘放大地图与 Esc 关闭、地图对比、音频及影片播放。浏览器未报错。

## 数据口径

- 战役依据 `Campaign/campaign_aa.tgi` 的 `Mission` 原序，`PLAYABLE` 和 `CINEMATIC` 分开计数。开场和主菜单片头分别按 `AVars_version.tgi`、`UI/Menus/menu_background.tgi` 排列。主菜单使用 `Video.rwd` 的成片。
- 固定地图对账 `parsed/maps.json`、`parsed/catalog.json` 及 `Maps/` 和 `Maps/Campaign/` 的原始 RMP。地图文本按 `MAPSTRINGS` 和同名 TGI 的本地键匹配。两处都有内容时优先显示 RMP，差异可展开。全局译文按完整的小写字符串键匹配。网站显示换行及引号时会转换游戏内的对应显示符号。
- 高度网格和地图图像均来自 `HEIGHT_MAP` 的派生数据。王国总数取 `MAP_HEADER` 中首张 `WorldParameters` 王国表的记录数，包含独立势力。玩家槽位取该表中可分配且非独立的记录数。国家与将军由同一条王国记录的 `nation`、`faction` ID 对接 TGI。原始地图不包含运行时参与人数。
- 语音按 `TRIGGERS` 中实际序列化的语音字段和两张 `sounds_speech*.tgi` 对接，字幕来自定义内的字符串引用。实际播放次序还取决于触发条件。教程一的 `allies00_intro` 有引用但缺少可匹配音频。包内另有 `T1L37.mp3` 和 `TestSpeech.mp3`，没有核实到收录地图的触发绑定。
- 随机地图的尺寸和推荐王国数读取继承后的有效值。元游戏概览来自动态战役配置、世界地图及地图桌，国别页列出配置里的片头引用。
- 素材以 `unpack/web/assets.json` 的 `source` → `path` 定位。地图图像无损转 WebP，任务及国别插图压缩为 WebP。沿用已符合 H.264、yuv420p、CRF 23、720p 以内条件的 MP4 与海报，语音沿用解包后的 MP3。

## 原文抽样

校验以种子 `20261201` 分层随机抽取 10 条。地图样本核对了原始 TGI 与 RMP 内的文本、尺寸、王国数及语音引用。下表的网格值为边长。

| 记录 | 核对值 | 原文出处 |
| --- | --- | --- |
| 同盟国斯大林格勒 | 网格 225，玩家槽位 1，王国 5，目标文本 4，语音 1 | `Campaign/campaign_aa.tgi:83`，`Maps/Campaign/allies03_stalingrad.TGI` / `.RMP` |
| 同盟国库尔斯克 | 网格 225，玩家槽位 1，王国 4，目标文本 3，语音 1 | `Campaign/campaign_aa.tgi:95`，`Maps/Campaign/allies04_kursk.TGI` / `.RMP` |
| 轴心国苏伊士运河 | 网格 193，玩家槽位 1，王国 5，目标文本 6，语音 1 | `Campaign/campaign_aa.tgi:283`，`Maps/Campaign/axis03_suez_canal.TGI` / `.RMP` |
| 教程一 | 网格 129，玩家槽位 2，王国 3，目标文本 8，语音 47 | `Campaign/campaign_aa.tgi:11`，`Maps/Campaign/tutorial01.TGI` / `.RMP` |
| 2v2 库尔斯克 | 网格 225，玩家槽位 4，王国 6，目标文本 3，语音 0 | `Maps/(2v2)Kursk.TGI` / `.RMP` |
| 3v3 斯大林格勒 | 网格 225，玩家槽位 6，王国 8，目标文本 4，语音 0 | `Maps/(3v3)Stalingrad.TGI` / `.RMP` |
| 法国随机配置 | `temperate_grassland`，6 个尺寸选项 | `RandomMap/rmc_france.tgi:2`，`Templates/template_rmc_aa.tgi:109,115,121,127,133,139` |
| 阿拉斯加随机配置 | `arctic_tundra`，6 个尺寸选项 | `RandomMap/rmc_alaska.tgi:2`，`Templates/template_rmc_aa.tgi:109,115,121,127,133,139` |
| 同盟国终章影片 | 剧本第 16 节点，`AlliesVictory.bik` | `Campaign/campaign_aa.tgi:226`，`Video/Video/Campaign/AlliesVictory.bik` |
| 英国元游戏配置 | `worldmap`，默认 `kingdom_great_britain`，5 个王国 | `MetaGame/mg_campaigns.tgi:1884` |
