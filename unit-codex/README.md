# Axis & Allies 单位图鉴

双击 `index.html` 打开图鉴。可按国家和类别筛选，按造价、生命、防御、移动速度或名称排序，也可搜索中英文名及完整 ID。条目上的「加入对比」可随站内导航携带至 `compare.html`，最多同时比较四个实例。将军页可分别比较同一人物的不同 Faction 实例。

## 收录口径

生成器将 `parsed/catalog.json` 中的顶层节点和实例与 `parsed/effective-index.json` 对账，再按源文件、节头行、节点名和完整 ID 对应 `parsed/effective-instances/` 中的实例。同一页面内保留大小写原样的 ID，查找按引擎规则忽略大小写。

| 栏目 | 收录规则 |
| --- | --- |
| 单位 | `Units/{USA,GBR,GER,JPN,RUS}/` 下节点名为 `Thing` 且继承链含 `Unit` 的非模板实例。分类按链中的 `AAUnitBiped`（步兵）、`AAUnitVehicleTank` 或 `AAUnitVehicleSPA`（装甲）、其余 `AAUnitVehicle`（车辆）、`AAUnitAirplane`（飞机）、`AAUnitSea`（舰船）匹配。其余归为其他单位。 |
| 建筑 | `Buildings/{USA,GBR,GER,JPN,RUS}/` 下节点名为 `Thing` 且链含 `Building` 的非模板实例。 |
| 将军 | `Generals/{USA,GBR,GER,JPN,RUS}/` 下类型为 `Faction` 且链含 `AAGeneral` 的实例。同一源文件且引用同一个肖像 ID 的实例归并为一人。与文件名同 ID 的实例为主档案。每个变体保留完整 ID、能力、数值、来源和按有效路径计算的差异。 |
| 参考资料 | `Nations/`、`Properties/`、`Regiments/`、`Organizations/`、`Game/ability_types_aa.tgi`、`Game/damage_types.tgi` 的实例，以及 `SpecialOps/` 中的 `AbilityDefinition` 实例。`is_technology = true` 的属性单列为科技。布局与阵形共用 ID 时分别建页，编制的布局引用只连向布局节点。 |

五国以外的 `Units/` 和 `Buildings/` 记录、基模板定义、五国 `Portrait` 与 `VFX` 实例不计入主档案。人物肖像按 `portrait_ids` 建立关联。单位副官的肖像按同源文件中的完整 ID 加 `_portrait` 关联。建筑特效按明确的 VFX 字段引用或同源文件列作关联资源，页面注明各自依据。

## 数据与出处

- 采用解包清单的修订有效树。`Template=` 与 `Inherit=` 使用同一递归合并规则。本地值覆盖继承值，列表按已有序追加，`Template=` 另外启用严格校验。站点读取合并结果，用 `from` 标出最终赋值行，并列出继承链与模板行号。
- 优先使用名称节点的本地化引用。单位、建筑、编制在 `name` 无可用值时可取 `editor_name`。描述按自身的 `description` 引用。查全局表时只归一化大小写，完整保留 `|flags` 后缀。相同中英文本只呈现一次，缺少汉化时保留英文原文。
- 有效属性表和对比使用 `BodyComponent`、`DetectionComponent`、`MoverComponent`、`EconomyComponent` 和将军根节点已赋值的数值。造价取 `EconomyComponent.Cost.money`。维护、产出及额度分别使用 `Upkeep` 与 `Production` 的原字段。依据为 `Game/resource_list.tgi` 和 `Templates/Components/template_{body,detection,mover,economy}.tgi`，以及 `_rea/README.md` 的游戏数据组织示例。未注明物理单位的距离沿用游戏距离，维护与产出的时间口径未作换算。
- 能力沿 `PerformerComponent`、`DefenderComponent`、`OnDeathAbility` 和 `Faction.Ability` 读取。内嵌定义直接取有效值，`ability_ids` 指向的特技按完整 ID 对应 `SpecialOps/` 定义。作用距离、再用间隔、动作后等待和效果量各保留原字段，依据为 `Templates/template_abilitydefinition.tgi`、`template_actorability.tgi` 和 `template_ability_effect.tgi`。效果表列定义值，实际结算与模板中的其它字段有关。
- 研究依据 `ResearchItem.property_ids`，前置和支援属性依据 `required_*` 和 `SupportProperty` 字段。编制成员按 `OrganizationComponent.Slot.element_ids` 做完整 ID 反查。关系无法解析到站内记录时保留原 ID。完整有效树逐个列出列表声明和列表项，未释义字段标「含义待确认」。缺失数值以「—」标明原因，原始数值 0 正常显示和排序。
- 游戏素材按 `web/assets.json` 的 `source` 查 `path`。绝对式游戏路径从 `Data` 根查找，相对式从对应 TGI 所在目录查找。`%sIcon` 展开 `View.resource_prefix`，UI 路径的 `/%s/` 依次尝试通用、1280、800。将军视频采用 `Video.rwd` 的网页转码，保留原版海报，图片重新压缩为 WebP。缺少可用于网页查看的网格和 glTF，模型区显示原因和可用的原模型引用。

## 构建与校验

目录与生成规则见 `AGENTS.md`。在本站目录使用已配有 Pillow 的 Python。将变量设为实际解释器、`unpack/` 及汉化补丁目录。

```powershell
& $pillowPython -I -B tools/build.py $unpackRoot
& $pillowPython -I -B tools/verify.py $unpackRoot $languagePatchRoot --write-samples
node --check codex.js
node --check data/catalog.js
```

`data/build.json` 记录页面、所有实例、素材出处和覆盖情况。校验脚本检查站内相对链接、片段、资源可读性、离线数据与 HTML 的选择器契约、记录与有效值覆盖及 80 MB / 15 MB 预算，并输出字节数和计数。`SAMPLES.md` 保留固定随机种子的十条原始 TGI 核对结果。

2026-12-01，主会话用断网的 Edge 从 `file://` 验证中英及 ID 检索、国家和类别筛选、排序、四项上限、移除、重载保持、手机视口及将军变体定位。本站用本机预览另查桌面和手机截图，确认键盘翻页、选中和移除后的焦点，以及对比表区分原值 0 和缺失值。
