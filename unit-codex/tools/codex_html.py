"""Shared HTML for static index, entry and reference pages."""

from collections import defaultdict
from html import escape

from codex_data import CATEGORIES, METRICS, VERSION, metric_fields, number, raw, title, walk


def h(value):
    return escape(str(value), quote=True)


def code(value):
    return f"<code>{h(value)}</code>"


def absent(reason):
    return f'<span class="absent">— <span>{h(reason)}</span></span>'


def image(media, prefix="", alt="", css="", *, priority=False):
    if not media:
        return ""
    css = f' class="{h(css)}"' if css else ""
    fetch = ' fetchpriority="high"' if priority else ""
    return (f'<img{css} src="{h(prefix + media["path"])}" width="{media["w"]}" height="{media["h"]}"'
            f' loading="lazy"{fetch} decoding="async" alt="{h(alt)}">')


def name_html(pair, fallback="—", stacked=False):
    zh, en = pair.get("zh"), pair.get("en")
    if zh and en and zh != en:
        css = ' class="original"' if stacked else ""
        if stacked:
            return f'{h(zh)}<span{css} lang="en">{h(en)}</span>'
        return f'{h(zh)}（<span lang="en">{h(en)}</span>）'
    if zh:
        return h(zh)
    if en:
        return f'<span lang="en">{h(en)}</span>'
    return h(pair.get("literal") or fallback)


def description_html(pair, reason="该 TGI 记录没有可用的描述文本。"):
    zh, en, literal = (pair.get(key) for key in ("zh", "en", "literal"))
    if not any((zh, en, literal)):
        return f'<p>{absent(reason)}</p>'
    def paragraph(value, lang=""):
        return f'<p{lang}>{h(value.replace(chr(92) + "n", chr(10)))}</p>'
    segments = paragraph(zh or literal) if zh or literal else ""
    if en and en != zh:
        segments += paragraph(en, ' lang="en"')
    return f'<div class="description">{segments}</div>'


def name_sources(label, pair):
    pieces = []
    if pair.get("field"):
        pieces.append(code(pair["field"]))
    if pair.get("ref"):
        pieces.append(code("#" + pair["ref"]))
    for language, key in (("汉化", "zh_from"), ("英文", "en_from")):
        if pair.get(key):
            pieces.append(f"{language} {code(pair[key])}")
    if not pieces:
        return ""
    return f'<p class="provenance">{h(label)} {" / ".join(pieces)}</p>'


def detail_link(record, prefix="", *, fragment=True, identifier=False):
    href = record.href if fragment else record.page
    label = code(record.id) if identifier else name_html(record.display_name, record.id)
    return f'<a data-carry href="{h(prefix + href)}">{label}</a>'


def heading_breadcrumb(label, prefix="../", reference=False):
    if reference:
        path, text = "reference/index.html", "资料索引"
    else:
        path, text = "index.html#catalog", "检索条目"
    return (f'<nav class="breadcrumb" aria-label="当前位置">'
            f'<a data-carry href="{prefix}{path}">{text}</a><span aria-hidden="true">/</span>'
            f'<span aria-current="page">{h(label)}</span></nav>')


def page(label, content, *, prefix="", section="", description="", body_class=""):
    nav_items = []
    for key, target, name in (("catalog", "index.html", "图鉴"),
                              ("reference", "reference/index.html", "资料索引"),
                              ("compare", "compare.html", "对比")):
        current = ' aria-current="page"' if section == key else ""
        compare = ' data-compare-link' if key == "compare" else ""
        nav_items.append(f'<a data-carry{compare}{current} href="{prefix}{target}">{name}</a>')
    nav = "".join(nav_items)
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{h(description or '《Axis & Allies》单位图鉴与数据索引')}">
  <title>{h(label)}</title>
  <link rel="stylesheet" href="{prefix}codex.css">
  <script defer src="{prefix}data/catalog.js"></script>
  <script defer src="{prefix}codex.js"></script>
</head>
<body class="{h(body_class)}" data-root="{prefix}">
  <a class="skip-link" href="#main">跳到内容</a>
  <header class="masthead">
    <div class="shell masthead-inner">
      <a class="wordmark" data-carry href="{prefix}index.html" aria-label="AA-re，图鉴首页">AA-re</a>
      <nav class="masthead-nav" aria-label="站点栏目">{nav}</nav>
    </div>
  </header>
  <main id="main" tabindex="-1">{content}</main>
  <aside class="compare-tray" aria-label="已选档案" data-compare-tray hidden>
    <div class="shell tray-inner">
      <div><p class="tray-count" data-tray-count></p><p class="compare-status" data-tray-status role="status" hidden></p></div>
      <div class="tray-actions"><button class="quiet" type="button" data-clear-compare>清空</button>
        <a class="primary" data-carry href="{prefix}compare.html">查看对比</a></div>
    </div>
  </aside>
  <footer class="footer">
    <div class="shell footer-inner">
      <span>Axis &amp; Allies（2004）<span class="foot-divider"></span>游戏版本 {VERSION} <code>AVars_version.tgi:8</code></span>
      <span>非官方资料站。游戏素材及译文归各自权利人所有。</span>
    </div>
  </footer>
</body>
</html>
'''


def metrics_table(tree, *, general=False, price=None):
    metrics = metric_fields(tree)
    rows = []
    for key, label, unit, path in METRICS:
        if (key == "experience") != general:
            continue
        field = metrics[key]
        reason = "未提供数值"
        if key == "money" and price is not None:
            _, label, field, reason = price
        value = number(field)
        original_key = field.get("key", path.rpartition("/")[2])
        origin = field.get("from", "")
        rendered_value = h(raw(field)) if value is not None else absent(reason)
        source = code(origin) if origin else "—"
        rows.append(f'<tr data-metric="{key}" data-raw="{h(raw(field))}" data-source="{h(origin)}">'
                    f'<th scope="row">{h(label)}<small>{code(original_key)}</small></th>'
                    f'<td class="numeric">{rendered_value}</td><td>{h(unit) or "—"}</td>'
                    f'<td>{source}</td></tr>')
    return ('<div class="scroll-table metrics-table" role="region" aria-label="有效属性表" tabindex="0">'
            '<table><thead><tr><th scope="col">属性</th><th scope="col">数值</th><th scope="col">单位</th>'
            f'<th scope="col">最终赋值出处</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def full_tree(tree):
    """Render the field tree compactly, including declarations and repeated list items."""
    known_paths = {path for _, _, _, path in METRICS}
    contextual_keys = {"ids", "name", "editor_name", "description", "icon", "ability_type", "ability_ids",
                       "damage_type_ids", "recharge_time", "reload_time", "cost_faction_experience", "element_ids",
                       "layout_ids", "property_ids", "required_properties", "required_structures"}
    groups = defaultdict(list)
    field_count = 0
    for path, node in walk(tree):
        fields = node.get("fields", {})
        if not fields:
            continue
        group = path[0].split("[")[0] if path else "根节点"
        locator = "/".join(path) or node["name"]
        groups[group].append(f'[{locator}] {node.get("source", "")}'.strip())
        for key, field in fields.items():
            original_key = field.get("key", key)
            if field.get("flags"):
                original_key += "|" + field["flags"]
            value = raw(field)
            suffix = "" if "/".join((*path, key)) in known_paths or key in contextual_keys else "　含义待确认"
            if not value:
                value = "—（字段声明，源数据无赋值）"
            groups[group].append(f'  {original_key} = {value}　{field.get("from", "—")}{suffix}')
            field_count += 1
        groups[group].append("")
    sections = []
    for group, lines in groups.items():
        sections.append(f'<details class="field-group"><summary>{h(group)}</summary>'
                        f'<pre>{h(chr(10).join(lines))}</pre></details>')
    if not sections:
        sections.append(f'<p>{absent("有效树没有字段。")}</p>')
    return (f'<details class="raw-tree"><summary>完整有效字段 <span>{field_count:,}</span></summary>'
            '<p class="hint">按有效树列出原始键、值与赋值行。列表项用方括号中的位置区分，空方括号表示列表声明。</p>'
            f'{"".join(sections)}</details>')


def data_sources(record, sources):
    base_items = []
    for name in record.index["chain"]:
        template = sources.templates.get(name.casefold())
        origin = f'{template["file"]}:{template["line"]}' if template else ""
        base_items.append(f'<li>{code(name)} {code(origin) if origin else ""}</li>')
    chain = f'<ol class="source-list">{"".join(base_items)}</ol>' if base_items else ""
    scope = "严格校验" if record.index["base_kind"] == "Template=" else "允许新增字段和子节"
    return (f'<div class="data-source"><p>实例 {code(record.source)}</p>'
            f'<p>节点 {code(record.index["name"])}　继承标记 {code(record.index["base_kind"])}（{scope}）</p>'
            f'{name_sources("名称", record.name)}{name_sources("描述", record.description)}'
            f'<details><summary>继承链与模板定义</summary>{chain}</details></div>')


def country_label(codex, country, prefix="../", *, link=True):
    nation = codex.nation(country)
    if not nation:
        return h(country)
    return detail_link(nation, prefix) if link else h(title(nation.name, country))


def compare_button(record):
    label = h(f"将 {title(record.name, record.id)}（{record.id}）加入对比")
    return (f'<button type="button" class="quiet compare-button" data-pick="{h(record.id)}" '
            f'aria-pressed="false" aria-label="{label}" hidden>加入对比</button>')


def entry_header(record, codex):
    label = CATEGORIES[record.category]
    title_markup = name_html(record.name, stacked=True)
    icon = image(record.icon, "../", title(record.name, record.id), "record-media")
    if not icon:
        icon = f'<div class="image-missing">{absent("素材清单中未找到可用的关联图像")}</div>'
    return f'''<div class="record-heading">
  <div class="shell">
    {heading_breadcrumb(label)}
    <div class="record-heading-grid">
      <div>
        <p class="record-category">{country_label(codex, record.country)} <span aria-hidden="true">/</span> {h(label)}</p>
        <h1>{title_markup}</h1>
        <p class="record-id">{code(record.id)}</p>
        <div class="record-actions">{compare_button(record)}</div>
      </div>
      <figure class="record-plate {'portrait-plate' if record.kind == 'general' else ''}">{icon}</figure>
    </div>
  </div>
</div>'''
