# Axis & Allies 单位图鉴

双击 `index.html` 打开图鉴。首页默认浏览小队与编制，可切换单位与载具、建筑和将军。未指定档案范围时，中英文名称及完整 ID 搜索覆盖所有条目。可按国家、类别筛选，按价格、生命、防御、移动速度或名称排序。条目上的「加入对比」可随站内导航携带至 `compare.html`，最多同时比较四个实例。将军页可分别比较同一人物的不同 Faction 实例。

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
- 玩家视图按有效 `RecruitComponent.RecruitActor.actor_ids` 精确验证直接招募。小队和单位有该证据时展示各自的 `Cost.money`，因此有明确来源的零价仍可显示。没有招募证据时，卡片、有效属性摘要、排序与对比的价格为缺失，原值和出处保留在完整有效树。建筑造价另列，对比按价格口径分行。静态招募记录可用于定位来源建筑或单位，游戏中的前置属性、关卡规则和可用性以实际状态为准。
- 能力沿 `PerformerComponent`、`DefenderComponent`、`OnDeathAbility` 和 `Faction.Ability` 读取。内嵌定义直接取有效值，`ability_ids` 指向的特技按完整 ID 对应 `SpecialOps/` 定义。作用距离、再用间隔、动作后等待和效果量各保留原字段，依据为 `Templates/template_abilitydefinition.tgi`、`template_actorability.tgi` 和 `template_ability_effect.tgi`。效果表列定义值，实际结算与模板中的其它字段有关。
- 研究依据 `ResearchItem.property_ids`，前置和支援属性依据 `required_*` 和 `SupportProperty` 字段。编制成员按 `OrganizationComponent.Slot.element_ids` 做完整 ID 反查。关系无法解析到站内记录时保留原 ID。完整有效树逐个列出列表声明和列表项，未释义字段标「含义待确认」。缺失数值以「—」标明原因，符合价格口径的 0 正常显示和排序。
- 小队页按槽位合计每个成员，并提供成员和招募来源的链接及赋值行。有直接招募记录且 ID 与成员的 `regiment_` 前缀组合匹配时，成员卡优先指向该编制，详情保留全部关联。编辑器名称有 `Tutorial` 或 `Unpacked` 的未匹配编制分别标为教程变体或展开变体，其余标为招募途径未确认。
- 同国同名小队在编辑器译名含有国名之外的区分信息时，卡片和成员关系采用有出处的变体名，保留游戏名称和完整 ID。
- 同名模板冲突单列两套槽位。苏军重型伞兵的两个实例均引用 `AARUSRegimentParatrooper`，解包有效树选用普通定义，重型文件的本地声明另有迫击炮兵和机枪兵。两种来源分别显示并保留成员反链，实机成员待确认。
- 游戏素材按 `web/assets.json` 的 `source` 查 `path`。绝对式游戏路径从 `Data` 根查找，相对式从对应 TGI 所在目录查找。`%sIcon` 展开 `View.resource_prefix`，UI 路径的 `/%s/` 依次尝试通用、1280、800。将军视频采用 `Video.rwd` 的网页转码，保留原版海报，图片重新压缩为 WebP。缺少可用于网页查看的网格和 glTF，模型区显示原因和可用的原模型引用。

## 构建与校验

目录与生成规则见 `AGENTS.md`。在本站目录使用已配有 Pillow 的 Python。将变量设为实际解释器、`unpack/` 及汉化补丁目录。

```powershell
& $pillowPython -I -B tools/build.py $unpackRoot
& $pillowPython -I -B tools/verify.py $unpackRoot $languagePatchRoot --write-samples
node --check codex.js
node --check data/catalog.js
```

`data/build.json` 记录页面、所有实例、素材出处和覆盖情况。校验脚本检查站内相对链接、片段、资源可读性、离线数据与 HTML 的选择器契约、记录与有效值覆盖及 80 MB / 15 MB 预算，并输出字节数和计数。`SAMPLES.md` 保留固定随机种子的原始 TGI 核对结果，以及五国普通步兵团、两栖变体、独立招募、零价和模板冲突的专项对照。

2026-12-01，主会话用断网的 Edge 从 `file://` 验证中英及 ID 检索、国家和类别筛选、排序、四项上限、移除、重载保持、手机视口及将军变体定位。本站用本机预览另查桌面和手机截图，确认键盘翻页、选中和移除后的焦点，以及对比表区分原值 0 和缺失值。
