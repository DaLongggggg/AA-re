"""Generate the offline A&A unit codex under its existing site directory."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SITE = TOOLS.parent
sys.path.insert(0, str(TOOLS))

from codex_data import (  # noqa: E402
    CATEGORIES, COUNTRIES, METRICS, PRIMARY, REFERENCE, VERSION, Codex, Sources,
    confined, metric_fields, number, raw, title,
)
from codex_details import render_entry, render_reference  # noqa: E402
from codex_html import code, compare_button, detail_link, h, image, name_html, page  # noqa: E402
from codex_media import Media  # noqa: E402


def put(relative, contents):
    output = confined(SITE, relative)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(contents, encoding="utf-8", newline="\n")


def json_text(value, *, indent=None):
    return json.dumps(value, ensure_ascii=False, indent=indent, allow_nan=False,
                      separators=(",", ":") if indent is None else None)


def card(record, codex):
    metrics = metric_fields(record.tree)
    nation = codex.nation(record.country)
    role = CATEGORIES[record.category]
    cover = image(record.icon, alt="", css="catalog-icon")
    if not cover:
        cover = '<span class="catalog-icon missing-glyph" aria-label="无可用图标">—</span>'
    is_general = record.kind == "general"
    tags = []
    for key, label in (("experience", "经验上限"),) if is_general else (("money", "造价"), ("health", "生命")):
        value = h(raw(metrics[key])) if number(metrics[key]) is not None else '<span title="源数据未提供">—</span>'
        tags.append(f'<span><span>{label}</span> <strong>{value}</strong></span>')
    if is_general and len(codex.variants[record.id]) > 1:
        tags.append(f'<span><strong>{len(codex.variants[record.id])}</strong> 个实例</span>')
    return f'''<li class="catalog-card" data-card="{h(record.id)}">
  <a class="catalog-card-link" href="{h(record.page)}" data-carry>
    {cover}<div class="card-title">
      <p>{h(title(nation.name, record.country))} <span aria-hidden="true">/</span> {h(role)}</p>
      <h3>{name_html(record.name, record.id, stacked=True)}</h3>
    </div>
  </a>
  <div class="card-bottom"><p class="card-facts">{"".join(tags)}</p>{compare_button(record)}</div>
</li>'''


def render_home(codex):
    tally = Counter(entry.kind for entry in codex.entries)
    districts = Counter(entry.country for entry in codex.entries)
    scene = codex.nation("RUS").media_refs["art"]
    if not scene["file"]:
        raise ValueError("The homepage image is absent from the source manifest")
    art = image(scene["file"], alt="游戏载入画面中的苏军坦克", css="feature-art", priority=True)
    figures = "".join(f'<div><dt>{PRIMARY[kind]}</dt><dd>{tally[kind]}</dd></div>' for kind in PRIMARY)
    flags = []
    for country in COUNTRIES:
        nation = codex.nation(country)
        flag = image(nation.icon, alt="", css="flag")
        flags.append(f'<li><a data-carry href="index.html?nation={country}#catalog">'
                     f'{flag}<span>{h(title(nation.name, country))}<small>{country}</small></span>'
                     f'<span class="country-count" aria-label="{districts[country]} 条">{districts[country]}</span></a></li>')
    nation_options = "".join(f'<option value="{country}">{h(title(codex.nation(country).name, country))}</option>'
                             for country in COUNTRIES)
    available_categories = {entry.category for entry in codex.entries}
    category_options = "".join(f'<option value="{key}">{h(value)}</option>' for key, value in CATEGORIES.items()
                                if key in available_categories)
    cards = "\n".join(card(r, codex) for r in codex.entries)
    content = f'''<section class="feature" aria-labelledby="site-title">
  <div class="shell feature-inner">
    <div class="feature-visual">{art}</div>
    <div class="feature-copy">
      <h1 id="site-title">单位图鉴</h1>
      <p>查阅《Axis &amp; Allies》（2004）五国的单位、建筑和将军档案。</p>
      <a class="primary" href="#catalog">检索条目</a>
      <dl class="feature-counts">{figures}</dl>
    </div>
  </div>
</section>
<div class="shell home-body">
  <nav aria-label="按国家查看条目" class="country-strip"><ul>{"".join(flags)}</ul></nav>
  <section class="catalog-section" id="catalog" aria-labelledby="catalog-title">
    <div class="section-heading"><h2 id="catalog-title">全部档案</h2><a data-carry href="reference/index.html">浏览资料索引</a></div>
    <form class="filters" id="filters" role="search" aria-label="筛选图鉴" hidden>
      <div class="search-field"><label for="search">搜索</label><input id="search" name="q" type="search" placeholder="中文、英文、单位 ID" autocomplete="off"></div>
      <div><label for="nation">国家</label><select id="nation" name="nation"><option value="">全部国家</option>{nation_options}</select></div>
      <div><label for="category">类别</label><select id="category" name="category"><option value="">全部类别</option>{category_options}</select></div>
      <div><label for="sort">排序</label><select id="sort" name="sort">
        <option value="">默认顺序</option><option value="money-asc">造价从低到高</option><option value="money-desc">造价从高到低</option>
        <option value="health-desc">生命从高到低</option><option value="defense-desc">防御从高到低</option>
        <option value="speed-desc">移动速度从高到低</option><option value="name">按名称</option>
      </select></div>
      <button class="quiet clear-filters" type="reset">重置</button>
    </form>
    <div class="catalog-status" id="results-heading" tabindex="-1"><p data-results role="status">{len(codex.entries)} 条档案</p></div>
    <noscript><p class="hint">可浏览全部静态条目。开启 JavaScript 可搜索、筛选、排序和对比。</p></noscript>
    <p class="empty-state" data-no-results hidden>没有符合条件的条目。可以重置筛选或试试完整 ID。</p>
    <ul class="catalog-grid" id="catalog-grid">{cards}</ul>
    <nav class="pagination" aria-label="条目分页" hidden>
      <button type="button" class="quiet" data-page="prev">上一页</button><span data-page-label></span>
      <button type="button" class="quiet" data-page="next">下一页</button>
    </nav>
  </section>
  <section class="home-sources" aria-labelledby="home-sources-title">
    <h2 id="home-sources-title">数据出处</h2>
    <p>条目来自 <code>Units/</code>、<code>Buildings/</code>、<code>Generals/</code> 与 <code>Nations/</code>。各页列出原始 TGI 行号及中英本地化来源。</p>
    <p>封面 {code(scene["file"]["source"])} {code(scene["field"]["from"])}</p>
  </section>
</div>'''
    return page("单位图鉴 | Axis & Allies", content, section="catalog", body_class="home")


def render_reference_index(codex):
    navigation, sections = [], []
    for kind, label in REFERENCE.items():
        records = codex.references[kind]
        navigation.append(f'<a href="#{kind}">{h(label)} <span>{len(records)}</span></a>')
        links = []
        for record in records:
            name = detail_link(record, "../")
            badge = image(record.icon, "../", "", "ref-index-icon")
            links.append(f'<li>{badge}<div>{name}<small>{code(record.id)} {code(record.source)}</small></div></li>')
        sections.append(f'<section class="record-section reference-group" id="{kind}">'
                        f'<div class="section-heading"><h2>{h(label)}</h2><p class="reference-count">{len(records)} 条</p></div>'
                        f'<ul class="reference-list">{"".join(links)}</ul></section>')
    content = f'''<div class="record-heading"><div class="shell compact-heading">
  <h1>资料索引</h1>
  <p>从国家、科技和属性查到能力、伤害与部队编制。</p>
</div></div>
<div class="shell document reference-document">
  <nav class="jump-nav" aria-label="资料分类">{"".join(navigation)}</nav>
  {"".join(sections)}
  <section class="home-sources"><h2>数据出处</h2>
  <p>每条目录记录旁标注实际 TGI 路径与行号。进入条目可查来源字段和本地化引用。</p></section>
</div>'''
    return page("资料索引 | 单位图鉴", content, prefix="../", section="reference")


def render_compare():
    content = '''<div class="record-heading"><div class="shell compact-heading">
  <h1>档案对比</h1>
  <p>从图鉴选择最多 4 项，逐列核对属性和赋值出处。</p>
</div></div>
<div class="shell compare-page">
  <div class="section-heading"><h2 id="compare-heading" tabindex="-1">已选档案</h2>
    <a data-carry href="index.html#catalog">返回条目列表</a>
  </div>
  <noscript><p>开启 JavaScript 后即可比较档案。条目页的静态属性表可直接阅读。</p></noscript>
  <p class="compare-status" data-compare-status role="status"></p>
  <div data-compare-content></div>
  <section class="home-sources"><h2>数据出处</h2>
  <p>表格保留有效字段的原始数值和最终赋值行。— 表示源树未给出相应数值，数字 0 是该字段明确提供的值。</p></section>
</div>'''
    return page("档案对比 | 单位图鉴", content, section="compare")


def catalog_row(record, codex, *, search_ids):
    stats = {}
    for key, field in metric_fields(record.tree).items():
        value = number(field)
        if value is not None:
            stats[key] = {"value": value, "raw": raw(field), "from": field["from"]}
    country = codex.nation(record.country)
    icon = {key: record.icon[key] for key in ("path", "w", "h")} if record.icon else {}
    return {
        "id": record.id, "href": record.href, "section": record.kind, "category": record.category,
        "country": record.country, "countryName": title(country.name, record.country),
        "name": {key: record.name[key] for key in ("zh", "en", "literal")}, "icon": icon,
        "searchIds": search_ids, "source": record.source, "stats": stats,
    }


def write_catalog(codex):
    records = {}
    for entry in codex.entries:
        variants = codex.variants.get(entry.id, [entry])
        for record in variants:
            if record.id in records:
                raise ValueError(f"Duplicate entry ID: {record.id}")
            records[record.id] = catalog_row(record, codex, search_ids=[v.id for v in variants])
    payload = {"version": VERSION, "records": records, "categories": CATEGORIES,
               "metrics": [{"key": key, "label": label, "unit": unit} for key, label, unit, _ in METRICS]}
    put("data/catalog.js", f'window.AACodex = {json_text(payload)};\n')


def build(unpack):
    sources = Sources(unpack)
    if SITE.is_relative_to(sources.root) or sources.root.is_relative_to(SITE):
        raise ValueError("The site and unpack directories must be separate")
    codex = Codex(sources)
    media = Media(sources, SITE)
    media.assign(codex)
    put("index.html", render_home(codex))
    put("compare.html", render_compare())
    put("reference/index.html", render_reference_index(codex))
    pages = ["index.html", "compare.html", "reference/index.html"]
    mapped = []
    for record in codex.entries:
        put(record.page, render_entry(record, codex, media))
        pages.append(record.page)
        for instance in codex.variants.get(record.id, [record]):
            mapped.append({"id": instance.id, "kind": instance.kind, "country": instance.country,
                           "source": instance.source, "href": instance.href, "primary": instance is record})
    for group in codex.references.values():
        for record in group:
            put(record.page, render_reference(record, codex, media))
            pages.append(record.page)
            mapped.append({"id": record.id, "kind": record.kind, "country": record.country,
                           "source": record.source, "href": record.href, "primary": True})
    write_catalog(codex)
    manifest = {
        "version": VERSION, "pages": sorted(pages), "records": mapped,
        "assets": sorted(media.files.values(), key=lambda item: item["path"]),
        "excluded_primary": dict(codex.exclusions),
        "by_category": dict(Counter(entry.category for entry in codex.entries)),
        "by_country": {country: dict(Counter(entry.kind for entry in codex.entries if entry.country == country))
                       for country in COUNTRIES},
        "without_primary_image": [r.id for r in codex.entries if not r.icon],
        "without_portrait_video": [r.id for r in codex.entries if r.kind == "general" and not r.media_refs["video"]["file"]],
    }
    put("data/build.json", json_text(manifest, indent=2) + "\n")
    print(f"HTML pages: {len(pages)}, primary pages: {len(codex.entries)}, mapped instances: {len(mapped)}")
    print(f"Assets: {len(media.files)}, no primary image: {len(manifest['without_primary_image'])}, "
          f"no portrait video: {len(manifest['without_portrait_video'])}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unpack", type=Path, help="Path to the read-only unpack directory")
    build(parser.parse_args().unpack)
