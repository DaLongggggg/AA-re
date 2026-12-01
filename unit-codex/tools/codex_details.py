"""Render source-backed fields and relations for individual records."""

from codex_data import (
    CATEGORIES, REFERENCE, field_at, flatten, group_members, ids, items, member_fields, node_at, number,
    raw, text_value, title,
)
from codex_html import (
    absent, code, compare_button, country_label, data_sources, description_html, detail_link, entry_header,
    full_tree, h, heading_breadcrumb, image, metrics_table, name_html, name_sources, page,
)


def section(identifier, title, inner):
    return f'<section class="record-section" id="{identifier}"><h2>{h(title)}</h2>{inner}</section>'


def data_points(point_fields):
    rows = []
    for key, label, unit, field in point_fields:
        present = number(field) is not None
        shown = h(raw(field)) if present else absent("源字段未给出数值")
        origin = field.get("from")
        rows.append(f'<div><dt>{h(label)} <small>{code(field.get("key", key))}</small></dt>'
                    f'<dd>{shown}{" " + h(unit) if unit and present else ""}'
                    f'{f"<small>{code(origin)}</small>" if origin else ""}</dd></div>')
    return f'<dl class="data-points">{"".join(rows)}</dl>'


def ids_html(field, codex, kinds, *, node_type=""):
    values = []
    for identifier in ids(field):
        found = [r for r in codex.lookup(identifier, *kinds) if not node_type or r.index["name"] == node_type]
        if len(found) == 1:
            record = found[0]
            label = name_html(record.display_name, identifier)
            values.append(f'<a data-carry href="../{h(record.href)}">{label} <small>{code(identifier)}</small></a>')
        elif found:
            choices = [f'<a data-carry href="../{h(r.href)}">{h(r.index["name"])} {code(identifier)}</a>' for r in found]
            values.append(" / ".join(choices))
        else:
            values.append(f'{code(identifier)} <small>无本站条目</small>')
    return ", ".join(values)


def relation_row(label, field, codex, *kinds, node_type=""):
    values = ids_html(field, codex, kinds, node_type=node_type)
    if not values:
        return ""
    origin = field.get("from")
    return (f'<li><strong>{h(label)}</strong> {values}'
            f'{f" <small>{code(origin)}</small>" if origin else ""}</li>')


def related_items(rows, reason):
    entries = "".join(rows)
    return f'<ul class="relations">{entries}</ul>' if entries else f'<p>{absent(reason)}</p>'


def research_item(tree, codex):
    prop = field_at(tree, "property_ids")
    scope = field_at(tree, "type")
    required = [relation_row("研究项", prop, codex, "technology", "property")]
    for key, label, kinds in (("required_structures", "前置建筑", ("building",)),
                              ("required_properties", "前置属性", ("technology", "property"))):
        mode = "任一" if field_at(tree, f"{key}_any").get("value") is True else "全部"
        required.append(relation_row(f"{label}（{mode}）", field_at(tree, key), codex, *kinds))
    time_cost = data_points((
        ("research_time", "研究时间", "", field_at(tree, "research_time")),
        ("money", "研究造价", "资金", field_at(tree, "researchcost/money")),
    ))
    return (f'<div class="research-item">{related_items(required, "没有属性 ID。")}'
            f'<p class="provenance">研究范围 {code(raw(scope))} {code(scope.get("from", "—"))}</p>'
            f'{time_cost}</div>')


def properties(record, codex):
    tree = record.tree
    required = [
        relation_row("前置建筑", field_at(tree, "elementcomponent/required_structures"), codex, "building"),
        relation_row("前置属性", field_at(tree, "elementcomponent/required_properties"), codex, "technology", "property"),
        relation_row("前置属性", field_at(tree, "required_properties"), codex, "technology", "property"),
    ]
    attached = []
    for path, label in (("propertiescomponent/property", "携带属性"),
                        ("structurecomponent/technologyproperty", "建筑提供的科技"),
                        ("elementcomponent/supportproperty", "支援属性")):
        for child in items(tree, *path.split("/")):
            attached.append(relation_row(label, field_at(child, "property_ids"), codex, "technology", "property"))
    available = [research_item(item, codex) for item in items(tree, "researchcomponent", "researchitem")]
    body = (f'<h3>前置要求</h3>{related_items(required, "当前记录没有声明前置建筑或属性。")}'
            f'<h3>携带或提供的属性</h3>{related_items(dict.fromkeys(attached), "当前记录没有这类属性引用。")}'
            f'<h3>可研究项目</h3>{"".join(available) or f"<p>{absent('当前记录没有研究项目。')}</p>"}')
    return section("technology", "科技与前置", body)


def organization(record, codex):
    tree = record.tree
    def memberships(index, target, basis):
        rows = []
        for regiment, fields in index.get(record.id.casefold(), ()):
            link = f'<a data-carry href="../{h(regiment.page)}#{target}">{name_html(regiment.display_name, regiment.id)}</a>'
            origins = " / ".join(code(field["from"]) for field in fields)
            original = f'<small>游戏名称 {name_html(regiment.name)}</small>' if regiment.variant_name else ""
            rows.append(f'<li data-squad="{h(regiment.id)}" data-basis="{basis}" data-count="{len(fields)}">'
                        f'{link} {code(regiment.id)} <strong>×{len(fields)}</strong> {original}<small>{origins}</small></li>')
        return rows
    effective = memberships(codex.regiments, "slots", "effective")
    declared = memberships(codex.declared_regiments, "declared-members", "declared")
    membership = related_items(effective, "有效槽位未引用这个完整 ID。")
    if declared:
        membership += ('<h3>同名模板原文中的编制</h3>'
                       '<p class="hint">以下记录来自同名模板原文。解包有效树采用了另一份同名定义，实机编制待确认。</p>'
                       + related_items(declared, ""))
    layout = relation_row("编制布局", field_at(tree, "organizationcomponent/layout_ids"), codex, "organization",
                          node_type="OrganizationLayout")
    recruits = [relation_row("可招募", field_at(actor, "actor_ids"), codex, "regiment", "unit", "building")
                for actor in items(tree, "recruitcomponent", "recruitactor")]
    body = (f'<h3>有效树中的编制</h3>{membership}{recruit_routes(record, codex)}'
            f'<h3>布局与可招募对象</h3>{related_items([layout, *recruits], "当前记录没有布局或招募其他对象的引用。") }')
    return section("organization", "所属编制", body)


def recruit_routes(record, codex):
    routes = []
    for actor, field in codex.recruiters.get(record.id.casefold(), ()):
        actor_type = "建筑" if actor.kind == "building" else "单位" if actor.kind == "unit" else "编制"
        routes.append(f'<li data-recruiter="{h(actor.id)}" data-origin="{h(field["from"])}">'
                      f'<strong>{actor_type}</strong> {detail_link(actor, "../")} {code(actor.id)} '
                      f'<small>{code(field["from"])}</small></li>')
    return '<h3>直接招募来源</h3>' + related_items(routes, "未找到建筑或单位的直接招募记录。")


def ability_effects(definition, codex):
    effects = []
    for effect in items(definition, "effect"):
        effect_type, amount = field_at(effect, "type"), field_at(effect, "amount")
        damage = field_at(effect, "damage_type_ids")
        element = field_at(effect, "thing_ids") or field_at(effect, "actor_ids")
        if not text_value(effect_type) and not text_value(damage) and number(amount) is None:
            continue
        evidence = dict.fromkeys(field.get("from") for field in (effect_type, amount, damage, element) if field.get("from"))
        amount_text = h(raw(amount)) if number(amount) is not None else absent("源未给出效果量")
        damage_text = ids_html(damage, codex, ("damage",)) or absent("源未给出伤害类型")
        addendum = ids_html(element, codex, ("unit", "building", "regiment"))
        kind = code(raw(effect_type)) if text_value(effect_type) else "—"
        effects.append(f'<tr><th scope="row">{kind}{f"<small>{addendum}</small>" if addendum else ""}</th>'
                       f'<td class="numeric">{amount_text}</td><td>{damage_text}</td>'
                       f'<td>{" / ".join(map(code, evidence))}</td></tr>')
    if not effects:
        return f'<p>{absent("能力定义没有直接列出的效果。")}</p>'
    return ('<div class="scroll-table effect-table" role="region" aria-label="能力效果" tabindex="0">'
            '<table><thead><tr><th scope="col">效果类型</th><th scope="col">效果量（amount）</th>'
            '<th scope="col">伤害类型</th><th scope="col">出处</th></tr></thead>'
            f'<tbody>{"".join(effects)}</tbody></table></div>')


def abilities_for(record, codex, media):
    tree = record.tree
    nodes = []
    if record.kind == "general":
        nodes = [("将军特技", binding) for binding in items(tree, "ability")]
    elif record.kind == "special":
        return ability_card("特技定义", {}, tree, record, codex, media, None)
    else:
        for path, label in (("performercomponent", "主动能力"), ("defendercomponent", "守备能力")):
            nodes.extend((label, binding) for binding in items(tree, path, "ability"))
        on_death = node_at(tree, "bodycomponent", "ondeathability")
        if node_at(on_death, "abilitydefinition") or text_value(field_at(on_death, "ability_ids")):
            nodes.append(("死亡触发", on_death))
    entries = []
    for label, binding in nodes:
        definition = node_at(binding, "abilitydefinition")
        identifier = text_value(field_at(binding, "ability_ids"))
        targets = codex.lookup(identifier, "special") if identifier else []
        target = targets[0] if len(targets) == 1 else None
        if target:
            definition = target.tree
        entries.append(ability_card(label, binding, definition, target or record, codex, media, target))
    if not entries:
        return f'<p>{absent("该有效树没有定义此类能力。")}</p>'
    return "".join(entries)


def ability_card(label, binding, definition, record, codex, media, target):
    get = lambda key: field_at(definition, key)
    identifier = text_value(field_at(binding, "ability_ids"))
    kind = get("ability_type")
    name = codex.sources.labeled(get("name"))
    desc = codex.sources.labeled(get("description"))
    class_name = (definition.get("chain") or binding.get("chain") or [label])[0]
    heading = name_html(name, identifier or class_name)
    icon_field = get("icon")
    icon_data = record.icon if target or record.kind == "special" else media.image_field(icon_field, record)
    icon = image(icon_data, "../", "", "skill-icon")
    if not icon:
        icon = f'<span class="skill-icon missing-glyph" aria-label="图标缺失">—</span>'
    associated = [relation_row("能力类型", kind, codex, "ability"),
                  relation_row("特技条目", field_at(binding, "ability_ids"), codex, "special"),
                  relation_row("前置属性", field_at(binding, "required_properties"), codex, "technology", "property")]
    projectile = text_value(get("projectile_ids"))
    if projectile:
        associated.append(f'<li><strong>投射物 ID</strong> {code(projectile)} <small>{code(get("projectile_ids").get("from", "—"))}</small></li>')
    points = [
        ("range", "作用距离", "游戏距离", get("range")),
        ("min_range", "最小作用距离", "游戏距离", get("min_range")),
        ("area", "范围半径", "米（游戏）", get("area")),
        ("recharge_time", "再用间隔", "秒（游戏）", get("recharge_time")),
    ]
    reload_time = field_at(binding, "reload_time") or get("reload_time")
    if reload_time:
        points.append(("reload_time", "动作后等待", "秒（游戏）", reload_time))
    if field_at(binding, "cost_faction_experience"):
        points.append(("cost_faction_experience", "将军经验消耗", "经验", field_at(binding, "cost_faction_experience")))
    sources = dict.fromkeys(n.get("source") for n in (binding, definition) if n.get("source"))
    icon_source = (f'<p class="provenance">图标 {code(icon_data["source"])} {code(icon_field.get("from", "—"))}</p>'
                   if icon_data else f'<p class="provenance">图标 {absent("素材清单中没有可用的图像。")}</p>')
    relations = related_items(associated, "没有登记能力类型或前置引用。") if any(associated) else ""
    return f'''<article class="ability-card">
  <header>{icon}<div><h3>{heading}</h3><p>{h(label)} <small>{code(identifier or class_name)}</small></p></div></header>
  {description_html(desc, "能力定义没有可用描述。")}
  {data_points(points)}
  {ability_effects(definition, codex)}
{relations}
  <p class="provenance">能力出处 {" / ".join(map(code, sources))}</p>
  {name_sources("名称", name)}{name_sources("描述", desc)}{icon_source}
</article>'''


def media_notes(record, *, overview=True):
    gallery = []
    if overview:
        model = field_at(record.tree, "view/aspectnormal/model")
        model_ref = f'<p class="provenance">模型引用 {code(raw(model))} {code(model.get("from", "—"))}</p>' if text_value(model) else ""
        gallery.append(f'<div class="model-unavailable"><h3>模型预览</h3><p>{absent("解包未提供可渲染的网格或 glTF。")}</p>{model_ref}</div>')
        icon = record.media_refs.get("icon", {})
        if record.icon and icon:
            location = code(icon["field"].get("from", "—"))
            prefix = icon["prefix"].get("from")
            gallery.append(f'<p class="provenance">图标 {code(record.icon["source"])} {location}'
                           f'{f" / 路径前缀 {code(prefix)}" if prefix else ""}</p>')
    video = record.media_refs.get("video", {})
    if film := video.get("file"):
        gallery.append(f'<figure class="portrait-video"><video controls playsinline preload="none" '
                       f'width="{film["w"]}" height="{film["h"]}" poster="../{h(film["poster"])}" '
                       f'aria-label="{h(title(record.name, record.id))}的游戏肖像动画">'
                       f'<source src="../{h(film["path"])}" type="video/mp4"></video>'
                       f'<figcaption>肖像动画 {code(film["source"])} {code(video["field"].get("from", "—"))}</figcaption></figure>')
    elif video:
        gallery.append(f'<p>肖像动画 {absent("视频清单中没有可用的肖像动画。")}</p>')
    if portrait := record.media_refs.get("portrait"):
        other = portrait["record"]
        relation = "肖像 ID 引用" if record.kind == "general" else "同源文件内的完整单位 ID 加 _portrait"
        gallery.append(f'<p>关联肖像 {code(other.id)} <small>{h(relation)}</small> {code(other.source)} '
                       f'{code(portrait["field"].get("from", "—"))}</p>')
        if portrait["files"]:
            plates = []
            for label, asset in portrait["files"]:
                plates.append(f'<figure>{image(asset, "../", label)}<figcaption>{label} {code(asset["source"])}</figcaption></figure>')
            gallery.append(f'<div class="texture-grid">{"".join(plates)}</div>')
    if effects := record.media_refs.get("vfx"):
        plates = []
        for effect in effects:
            related = effect["record"]
            reference = effect["relation"]
            association = f'字段引用 {code(reference["from"])}' if reference else "同文件资源"
            art = effect["file"]
            preview = image(art, "../", "关联地表特效贴图") if art else absent("清单没有对应贴图")
            source = code(art["source"]) if art else ""
            plates.append(f'<figure>{preview}<figcaption>{code(related.id)} {association} '
                          f'{code(related.source)} {source} {code(effect["field"].get("from", "—"))}</figcaption></figure>')
        gallery.append(f'<h3>关联特效素材</h3><div class="texture-grid">{"".join(plates)}</div>')
    return "".join(gallery)


def source_section(record, codex):
    scope = '<p class="hint">实际 TGI 位置按文件与行号标注。有效字段同时保留跨文件继承的赋值行。</p>'
    return section("sources", "数据出处", scope + data_sources(record, codex.sources))


def common_entry(record, codex, media):
    overview = section("facts", "有效属性", metrics_table(record.tree, price=codex.price(record)))
    description = ("单位数据只提供名称和编辑器名，当前记录没有描述文本。" if record.kind == "unit"
                   else "该建筑 TGI 没有可用的描述文本。")
    overview += section("description", "描述", description_html(record.description, description))
    combat = ('<p class="hint">再用间隔、动作后等待和效果量按原字段列出。效果量是定义值，实战结算受其他字段影响。</p>'
              + abilities_for(record, codex, media))
    association = organization(record, codex)
    if record.kind == "unit":
        overview = association + overview
        association = ""
    return (overview + section("abilities", "能力", combat) + properties(record, codex) + association
            + section("appearance", "外观与关联素材", media_notes(record)) + full_tree(record.tree) + source_section(record, codex))


def variant_diff(primary, variant):
    first, next_fields = flatten(primary.tree), flatten(variant.tree)
    changes = []
    for path in sorted(first.keys() | next_fields.keys()):
        a, b = first.get(path, {}), next_fields.get(path, {})
        if (raw(a), a.get("type")) == (raw(b), b.get("type")):
            continue
        orig = code(raw(a)) if raw(a) else "—"
        changed = code(raw(b)) if raw(b) else "—"
        changes.append(f'<tr><th scope="row">{code(path)}</th><td>{orig}<small>{code(a.get("from", "—"))}</small></td>'
                       f'<td>{changed}<small>{code(b.get("from", "—"))}</small></td></tr>')
    if not changes:
        return "<p>有效字段值与主档案一致。</p>"
    return (f'<details class="raw-tree"><summary>与主档案的字段差异 <span>{len(changes)}</span></summary>'
            '<p class="hint">按有效树路径比较，能力与其它列表项按原序匹配。— 表示该侧路径没有值。</p>'
            '<div class="scroll-table diff-table" role="region" aria-label="变体字段差异" tabindex="0">'
            f'<table><thead><tr><th scope="col">字段路径</th><th scope="col">{code(primary.id)}</th>'
            f'<th scope="col">{code(variant.id)}</th></tr></thead><tbody>{"".join(changes)}</tbody></table></div></details>')


def general_entry(record, codex, media):
    variants = codex.variants[record.id]
    brief = section("description", "人物档案", description_html(record.description))
    body = brief + section("appearance", "肖像与关联素材", media_notes(record))
    if len(variants) > 1:
        tabs = "".join(f'<a href="#{h(v.anchor)}">{code(v.id)}</a>' for v in variants)
        body += f'<nav class="jump-nav" aria-label="将军变体">{tabs}</nav>'
    for i, variant in enumerate(variants):
        group = "主档案" if i == 0 else "变体档案"
        header = f'<div class="section-heading"><h2>{group} {code(variant.id)}</h2>{compare_button(variant)}</div>'
        public = field_at(variant.tree, "public")
        settings = f'<p class="provenance">公开字段 {code(raw(public) or "—")} {code(public.get("from", "—"))}</p>'
        variant_bio = ""
        if i and any(record.description[k] != variant.description[k] for k in ("zh", "en", "literal")):
            variant_bio = description_html(variant.description)
        if i and variant.media_refs.get("video", {}).get("file") != record.media_refs.get("video", {}).get("file"):
            variant_bio += media_notes(variant, overview=False)
        diff = variant_diff(record, variant) if i else ""
        body += (f'<section class="record-section variant" id="{h(variant.anchor)}" data-record="{h(variant.id)}">'
                 f'{header}{settings}{variant_bio}{metrics_table(variant.tree, general=True)}'
                 f'<h3>能力</h3>{abilities_for(variant, codex, media)}{diff}{full_tree(variant.tree)}'
                 f'<h3>数据出处</h3>{data_sources(variant, codex.sources)}</section>')
    return body


def render_entry(record, codex, media):
    jump = ""
    if record.kind == "general":
        body = general_entry(record, codex, media)
    else:
        targets = (("facts", "属性"), ("abilities", "能力"), ("technology", "科技"), ("organization", "编制"),
                   ("appearance", "外观"), ("sources", "出处"))
        jump = ('<nav class="jump-nav" aria-label="条目小节">'
                + "".join(f'<a href="#{identifier}">{label}</a>' for identifier, label in targets) + "</nav>")
        body = common_entry(record, codex, media)
    content = f'{entry_header(record, codex)}<div class="shell document" data-record="{h(record.id)}">{jump}{body}</div>'
    return page(f'{title(record.name, record.id)} | 单位图鉴', content, prefix="../", section="catalog", body_class="detail")


def nation_content(record, codex):
    art = record.media_refs.get("art", {})
    art_file = art.get("file")
    picture = ""
    if art_file:
        picture = (f'<figure class="nation-art">{image(art_file, "../", "游戏国别载入画面")}'
                   f'<figcaption>{code(art_file["source"])} {code(art["field"]["from"])}</figcaption></figure>')
    field = field_at(record.tree, "factions")
    factions = []
    for identifier in ids(field):
        found = codex.lookup(identifier, "general")
        if len(found) == 1:
            factions.append(f'<li>{detail_link(found[0], "../")} {code(identifier)}</li>')
    listing = []
    for category, label in CATEGORIES.items():
        matching = [r for r in (*codex.entries, *codex.references["regiment"])
                    if r.category == category and r.country == record.country]
        if matching:
            listing.append(f'<li><a data-carry href="../index.html?nation={record.country}&amp;category={category}#catalog">'
                           f'{label} <span>{len(matching)}</span></a></li>')
    icon_source = ""
    if record.icon:
        icon_source = (f'<p class="provenance">旗帜 {code(record.icon["source"])} '
                       f'{code(field_at(record.tree, "flag_icon").get("from", "—"))}</p>')
    return (section("national-records", "按类别查看图鉴", f'<ul class="item-index">{"".join(listing)}</ul>')
            + section("factions", "国家引用的将军实例", f'<ul class="relations">{"".join(factions)}</ul>'
                      f'<p class="provenance">引用 {code(field.get("from", "—"))}</p>')
            + (section("art", "游戏载入画面", picture + icon_source) if picture else ""))


def regiment_content(record, codex):
    layout = relation_row("编制布局", field_at(record.tree, "organizationcomponent/layout_ids"), codex, "organization",
                          node_type="OrganizationLayout")
    positions = []
    for i, slot in enumerate(items(record.tree, "organizationcomponent", "slot"), 1):
        element = field_at(slot, "element_ids")
        values = ids_html(element, codex, ("unit", "building")) or absent("空槽位")
        positions.append(f'<li>{values}<small>{code(element.get("from") or slot.get("source", "—"))}</small></li>')
    if positions:
        slots = f'<ol class="relations">{"".join(positions)}</ol>'
    else:
        slots = f'<p>{absent("该编制没有声明槽位。")}</p>'
    price = codex.price(record)
    context, editor = codex.regiment_context(record)
    _, label, field, reason = price
    amount = f'<strong>{h(raw(field))} 资金</strong> {code(field["from"])}' if number(field) is not None else absent(reason)
    status = f'<p>{context}</p>'
    if editor:
        status += f'<p>{name_html(editor)}</p>{name_sources("编辑器名称", editor)}'
    recruitment = f'<p>{label} {amount}</p>{status}{recruit_routes(record, codex)}'
    members = member_table(member_fields(record.tree), codex, "effective")
    declared = ""
    if conflict := codex.slot_conflicts.get(record.id):
        note = (f'<p>两份文件都声明了 {code(conflict["name"])}。解包时保留的定义为 {code(conflict["kept"])}。'
                f'下表来自同名声明 {code(conflict["declared"])}，实机采用哪份编制待确认。</p>')
        if conflict["names"]:
            source_name = conflict["names"][0]
            note += f'<p>原文声明名称 {name_html(source_name)}</p>{name_sources("原文声明名称", source_name)}'
        declared = section("declared-members", "同名模板原文中的成员", note + member_table(conflict["fields"], codex, "declared"))
    positions = f'<details><summary>逐个查看有效槽位</summary>{slots}</details>'
    return (section("recruitment", "招募", recruitment)
            + section("slots", "编制成员（有效树）", members + related_items([layout], "没有布局引用。") + positions)
            + declared + section("facts", "编制属性", metrics_table(record.tree, price=price)) + properties(record, codex))


def member_table(fields, codex, basis):
    rows = []
    for identifier, matches in group_members(fields):
        member = ids_html(matches[0], codex, ("unit", "building"))
        origins = " / ".join(code(field["from"]) for field in matches)
        rows.append(f'<tr data-member="{h(identifier)}" data-basis="{basis}" data-count="{len(matches)}">'
                    f'<th scope="row">{member}</th><td class="numeric">{len(matches)}</td><td>{origins}</td></tr>')
    if not rows:
        return f'<p>{absent("没有填入成员的槽位。")}</p>'
    return ('<div class="scroll-table member-table" role="region" aria-label="成员与数量" tabindex="0">'
            '<table><thead><tr><th scope="col">成员</th><th scope="col">数量</th><th scope="col">槽位出处</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def render_reference(record, codex, media):
    label = REFERENCE[record.kind]
    icon = image(record.icon, "../", title(record.name, record.id), "reference-icon")
    title_markup = name_html(record.display_name, record.id, stacked=True)
    is_squad = record.kind == "regiment"
    breadcrumb = (f'<nav class="breadcrumb" aria-label="当前位置"><a data-carry href="../index.html?view=regiment#catalog">小队与编制</a></nav>'
                  if is_squad else heading_breadcrumb(label, reference=True))
    action = f'\n  <div class="squad-actions">{compare_button(record)}</div>' if is_squad else ""
    header = f'''<div class="record-heading reference-heading"><div class="shell">
  {breadcrumb}
  <div class="reference-title">{icon}<div><h1>{title_markup}</h1>
    <p class="record-id">{code(record.id)} {country_label(codex, record.country) if record.country and record.kind != 'nation' else ''}</p>
  </div></div>{action}
</div></div>'''
    tree = record.tree
    body = "" if title(record.name, "") else f'<p class="provenance">名称 {absent("有效节点没有可用的名称文本。")}</p>'
    if record.variant_name:
        body += f'<p>游戏名称 {name_html(record.name)}</p>{name_sources("变体名称", record.variant_name)}'
    if record.kind == "nation":
        body += nation_content(record, codex)
    elif record.kind == "special":
        body += section("ability", "能力定义", abilities_for(record, codex, media))
    elif record.kind == "regiment":
        body += regiment_content(record, codex)
    elif record.kind in {"technology", "property"}:
        body += section("description", "属性说明", description_html(record.description))
        required = relation_row("前置属性", field_at(tree, "required_properties"), codex, "technology", "property")
        providers = [f'<li>{detail_link(entity, "../")} <small>{code(item["source"])}</small></li>'
                     for entity, item in codex.research.get(record.id.casefold(), ())]
        body += section("links", "前置与研究出处", related_items([required, *providers], "当前记录未匹配到前置属性或研究入口。"))
    elif record.kind == "damage":
        questions = (("damage_filter", "伤害过滤值", "", field_at(tree, "damage_filter")),)
        body += section("facts", "伤害字段", data_points(questions) + '<p class="hint">过滤值的结算含义待确认。</p>')
    elif record.kind == "organization":
        users = []
        if record.index["name"] == "OrganizationLayout":
            for regiment in codex.references["regiment"]:
                relation = field_at(regiment.tree, "organizationcomponent/layout_ids")
                if text_value(relation).casefold() == record.id.casefold():
                    users.append(f'<li>{detail_link(regiment, "../")} <small>{code(relation["from"])}</small></li>')
        elif record.index["name"] == "Banner":
            for regiment in codex.references["regiment"]:
                relation = field_at(regiment.tree, "view/banner_ids")
                if text_value(relation).casefold() == record.id.casefold():
                    users.append(f'<li>{detail_link(regiment, "../")} <small>{code(relation["from"])}</small></li>')
        body += section("links", "引用此组织记录的编制", related_items(users, "本索引未找到显式引用。"))
    if record.icon and record.kind not in {"nation", "special"}:
        body += f'<p class="provenance">图标 {code(record.icon["source"])} {code(record.media_refs["icon"]["field"]["from"])}</p>'
    body += full_tree(tree) + source_section(record, codex)
    content = f'{header}<div class="shell document" data-record="{h(record.id)}">{body}</div>'
    return page(f'{title(record.display_name, record.id)} | {label}', content, prefix="../",
                section="catalog" if is_squad else "reference", body_class="detail")
