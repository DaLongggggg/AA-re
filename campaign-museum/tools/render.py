"""Render the museum's static HTML and ordinary-script comparison index."""

from html import escape
import json
from pathlib import PurePosixPath
import re

from model import CAMPAIGN, SPEECH, VERSION, Text, cite


NAV = (
    ("home", "战役", "index.html"),
    ("skirmish", "遭遇战", "skirmish/index.html"),
    ("random-maps", "随机地图", "random-maps/index.html"),
    ("films", "影片", "films/index.html"),
    ("meta", "元游戏", "meta/index.html"),
)
FILM_CATEGORIES = {"campaign": "战役影片", "intro": "游戏开场", "menu": "国别片头"}
N = "\n"


def h(value):
    return escape(str(value), quote=True)


def code(value):
    return f"<code>{h(value)}</code>"


def href(base, target):
    return h(base + target)


def link(base, target, label):
    return f'<a href="{href(base, target)}">{h(label)}</a>'


def titles(text, *, row=False):
    if row:
        primary, secondary = (re.sub(r"^\d+\.\s+", "", name) for name in (text.primary, text.secondary))
    else:
        primary, secondary = text.primary, text.secondary
    language = "zh-CN" if text.zh and text.zh != text.en else "en"
    second = f'<span class="secondary" lang="en">{h(secondary)}</span>' if secondary else ""
    return f'<span lang="{language}">{h(primary) if primary else "—"}</span>{second}'


def absence(reason):
    return f'<p class="missing"><span aria-hidden="true">—</span> {h(reason)}</p>'


def alternate_text(text):
    if not text.alternate:
        return ""
    return ('<details class="variant"><summary>同名 TGI 的不同写法</summary>'
            f'<p lang="en">{h(text.alternate)}</p></details>')


def passages(text, reason="源记录没有填写此文本。", *, evidence=True):
    if not text.primary:
        return absence(reason)
    language = "zh-CN" if text.zh and text.zh != text.en else "en"
    second = f'<p class="transcript-en" lang="en">{h(text.secondary)}</p>' if text.secondary else ""
    provenance = ""
    if evidence and text.refs:
        provenance = f'<p class="citation">{h(" / ".join(text.refs))}</p>'
    return f'<div class="passages"><p lang="{language}">{h(text.primary)}</p>{second}{alternate_text(text)}{provenance}</div>'


def image(base, media, alt="", classes=""):
    style = f' class="{h(classes)}"' if classes else ""
    return (
        f'<img{style} src="{href(base, media["local"])}" width="{media["width"]}" height="{media["height"]}"'
        f' alt="{h(alt)}" loading="lazy" decoding="async">'
    )


def video(base, media, label):
    return (
        f'<video controls preload="none" playsinline width="{media["width"]}" height="{media["height"]}"'
        f' aria-label="{h(label)}" poster="{href(base, media["local_poster"]["local"])}"'
        f' src="{href(base, media["local"])}">'
        f'{link(base, media["local"], "打开本地 MP4")}</video>'
    )


def sources(refs, *texts):
    locations = list(dict.fromkeys([*refs, *(ref for text in texts for ref in text.refs)]))
    lines = "".join(f"<li>{code(ref)}</li>" for ref in locations)
    return (
        f'<section class="sources" id="sources"><h2>数据出处</h2>'
        f'<p>游戏版本 <strong>{VERSION}</strong></p><ul>{lines}</ul></section>'
    )


def layout(body, title, active, path="index.html", *, kind="", item_id="", compare=False, modal=False):
    base = "../" if "/" in path else ""
    nav = "".join(
        f'<a href="{href(base, url)}"{" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for key, label, url in NAV
    )
    data = f'<script src="{base}data/catalog.js" defer></script>' if compare else ""
    zoom = (
        '<dialog id="map-preview" aria-labelledby="preview-title">'
        '<div class="preview-bar"><h2 id="preview-title">查看地图</h2>'
        '<form method="dialog"><button type="submit" autofocus>关闭</button></form></div>'
        '<div data-preview-image></div></dialog>'
    ) if modal else ""
    identification = f' data-record="{h(item_id)}" data-type="{h(kind)}"' if item_id else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{h(title)} | Axis &amp; Allies</title>
<link rel="stylesheet" href="{base}site.css">
{data}<script src="{base}site.js" defer></script>
</head>
<body>
<a class="skip" href="#main">跳到正文</a>
<header class="masthead">
  <div class="frame masthead-inner">
    <a class="brand" href="{base}index.html" lang="en">Axis &amp; Allies<span lang="zh-CN"> 战役博物馆</span></a>
    <nav class="site-nav" aria-label="馆内栏目">{nav}</nav>
  </div>
</header>
<main id="main" tabindex="-1"{identification}>
{body}
</main>
{zoom}
<footer class="footer"><div class="frame footer-inner"><span lang="en">Axis &amp; Allies</span>
<span>资料版本 {VERSION}</span>{link(base, "index.html", "返回战役首页")}</div></footer>
</body>
</html>
"""


def banner(title, secondary="", desc="", trail="", actions=""):
    subtitle = f'<p class="banner-en" lang="en">{h(secondary)}</p>' if secondary else ""
    text = f'<p class="banner-desc">{h(desc)}</p>' if desc else ""
    return (
        f'<header class="banner"><div class="frame">{trail}<h1>{h(title or "—")}</h1>'
        f'{subtitle}{text}{actions}</div></header>'
    )


def crumb(base, dest, parent, note=""):
    second = f'<span>{h(note)}</span>' if note else ""
    return f'<div class="crumb">{link(base, dest, parent)}{second}</div>'


def filters(label, target, placeholder, select_label, choices, *, extra=""):
    options = "".join(f'<option value="{h(value)}">{h(text)}</option>' for value, text in choices)
    return f"""<form class="filters" role="search" aria-label="{h(label)}" data-controls hidden>
  <label class="search-label" for="search"><span>搜索</span>
    <input type="search" id="search" data-search-input aria-controls="{h(target)}" placeholder="{h(placeholder)}">
  </label>
  <label for="filter-kind"><span>{h(select_label)}</span>
    <select id="filter-kind" data-match="kind" aria-controls="{h(target)}">{options}</select>
  </label>{extra}
  <output class="result-count" aria-live="polite" data-result-count></output>
</form>"""


def item_attrs(item, kind, subtype="", more=()):
    text = item["title"]
    keywords = [text.primary, text.secondary, item["id"], *more]
    return (
        f'data-item data-kind="{h(kind)}" data-subtype="{h(subtype)}" '
        f'data-search="{h(" ".join(str(word) for word in keywords if word))}"'
    )


def timeline_row(item):
    is_film = item["type"] == "films"
    if is_film:
        thumb = item["asset"]["local_poster"]
        marker = '<span class="film-tag">影片</span>'
        extra = (PurePosixPath(item["asset"]["source"]).stem,)
    else:
        thumb = item["art"]["right"] or item["assets"]["terrain"]
        marker = f'<span class="row-number" aria-label="第 {item["ordinal"]} 关">{item["ordinal"]:02}</span>'
        extra = (item["map_title"].primary, item["map"])
    attrs = item_attrs(item, item["group"], "film" if is_film else "mission", extra)
    return (
        f'<li class="timeline-row{" film-row" if is_film else ""}" {attrs}>'
        f'<a href="{h(item["url"])}">{marker}{image("", thumb)}<span class="row-title">'
        f'{titles(item["title"], row=True)}</span></a></li>'
    )


def homepage(site, counts):
    groups = []
    for group in site["groups"]:
        group_id = group["id"]
        n = sum(item["type"] == "missions" for item in group["items"])
        films = len(group["items"]) - n
        detail = f"{n} 个可玩关卡" + (f" / {films} 部影片" if films else "")
        groups.append(
            f'<section class="timeline {group_id}" id="{group_id}" data-item-group>'
            f'<header><h3>{titles(group["title"])}</h3><p>{detail}</p></header>'
            f'<ol class="timeline-list">{"".join(timeline_row(item) for item in group["items"])}</ol></section>'
        )
    axis = next(group for group in site["groups"] if group["id"] == "axis")
    hero = next(item for item in axis["items"] if item["type"] == "missions")
    hero_img = hero["art"]["right"] or hero["assets"]["terrain"]
    art_caption = "任务插画" if hero["art"]["right"] else "地形图"
    hero_label = re.sub(r"^\d+\.\s+", "", hero["title"].primary) + " / " + art_caption
    stats = (
        ("playable", counts["missions"], "可玩关卡", "两条战线与教程"),
        ("maps", counts["maps"], "固定地图", f'关卡地图与 {counts["skirmish"]} 张遭遇战地图'),
        ("films", counts["films"], "收录影片", "战役、开场与国别片头"),
        ("speech", counts["speech"], "收录语音", "地图触发器、音频与字幕可对接"),
    )
    metrics = "".join(
        f'<div data-count="{key}"><dt>{label}</dt><dd><strong>{n}</strong><small>{caption}</small></dd></div>'
        for key, n, label, caption in stats
    )
    group_choices = [("", "全部战线"), *((g["id"], g["title"].primary) for g in site["groups"])]
    type_filter = """<label for="filter-subtype"><span>记录类型</span>
    <select id="filter-subtype" data-match="subtype" aria-controls="timeline">
      <option value="">全部记录</option><option value="mission">可玩关卡</option><option value="film">战役影片</option>
    </select>
  </label>"""
    tools = filters("搜索剧本", "timeline", "关卡名、影片名或英文原文", "战线", group_choices, extra=type_filter)
    body = f"""<section class="hero" aria-labelledby="hero-heading">
  <div class="frame hero-inner">
    <figure class="hero-art">{image("", hero_img)}<figcaption>{link("", hero["url"], hero_label)}</figcaption></figure>
    <div class="hero-copy">
      <h1 id="hero-heading">战役博物馆</h1>
      <p>按游戏剧本查阅任务档案、地形图与过场影片。</p>
      <div class="actions"><a class="button" href="#campaigns">浏览战线</a>{link("", "compare.html", "对比地图")}</div>
    </div>
  </div>
</section>
<div class="inventory"><div class="frame"><dl class="metrics">{metrics}</dl></div></div>
<section class="frame content campaign-index" id="campaigns" data-filter>
  <div class="section-head"><div><h2>战役与教程</h2><p>关卡与影片按各自剧本的原序排列。</p></div></div>
  {tools}
  <div class="timelines" id="timeline">{N.join(groups)}</div>
  <p class="notice" data-no-results hidden>没有匹配的关卡或影片。可清除搜索词或调整筛选。</p>
  {sources([group["ref"] for group in site["groups"]] + ["Data/Maps/Campaign/", "Data/Maps/", "Video/Video/", *(cite(file) for file in SPEECH)])}
</section>"""
    return layout(body, "战役博物馆", "home")


def listing(title, path, active, intro, controls, content, refs, *, grid=False):
    body = banner(title, desc=intro) + f"""<div class="frame content" data-filter>
  {controls}
  <div id="records" class="{'entry-grid' if grid else 'lists'}">{content}</div>
  <p class="notice" data-no-results hidden>没有匹配的条目。可清除搜索词或调整筛选。</p>
  {refs}
</div>"""
    return layout(body, title, active, path)


def entry_card(item, media, label, category, more=(), *, heading="h2"):
    visual = image("../", media) if media else ""
    return (
        f'<article class="entry-card{" text-card" if not visual else ""}" {item_attrs(item, category, more=more)}>'
        f'<a href="{href("../", item["url"])}">{visual}<div class="entry-text">'
        f'<{heading}>{titles(item["title"])}</{heading}><p>{h(label)}</p></div></a></article>'
    )


def skirmish_index(items):
    groups = sorted({item["format"] for item in items})
    choices = [("", "全部编组"), *((group, group) for group in groups)]
    controls = filters("搜索遭遇战地图", "records", "地图名或文件名", "文件名编组", choices)
    cards = []
    for item in items:
        side = item["height"]["side"]
        label = f'{item["format"]} / {side} × {side} 高度网格'
        cards.append(entry_card(item, item["assets"]["terrain"], label, item["format"], (item["map"],)))
    return listing(
        "遭遇战地图", "skirmish/index.html", "skirmish", f"{len(items)} 张地图。编组按原始 RMP 文件名。",
        controls, "".join(cards), sources([f"Data/{item['map']}" for item in items]), grid=True,
    )


def film_index(items, groups):
    controls = filters(
        "搜索影片", "records", "影片名、原始文件名或国家", "影片类别",
        [("", "全部影片"), *FILM_CATEGORIES.items()],
    )
    output = []
    for category, heading in FILM_CATEGORIES.items():
        selection = [film for film in items if film["category"] == category]
        cards = "".join(
            entry_card(
                film, film["asset"]["local_poster"],
                f'{groups[film["group"]]["title"].primary} / 剧本节点 {film["sequence"]}' if category == "campaign"
                else PurePosixPath(film["asset"]["source"]).stem,
                category, (film["asset"]["source"],), heading="h3",
            )
            for film in selection
        )
        output.append(
            f'<section data-item-group><h2>{heading} <small>{len(selection)} 部</small></h2>'
            f'<div class="entry-grid">{cards}</div></section>'
        )
    return listing(
        "影片馆", "films/index.html", "films", "战役影片沿用剧本顺序。另收录游戏开场与国别主菜单片头。",
        controls, "".join(output),
        sources([cite(CAMPAIGN), cite("AVars_version.tgi"), cite("UI/Menus/menu_background.tgi"),
                 "Video/Video/Campaign/", "Video/Video/Intro/", "Video/Video/MainMenu/"]),
    )


def compare_link(item):
    return f'<a class="text-action" href="../compare.html?map={h(item["id"])}">对比这张地图</a>'


def slots_summary(item):
    slots = item["slots"]
    if slots is None:
        return None, None
    return sum(slot["playable"] and not slot["independent"] for slot in slots), len(slots)


def zoom_figure(media, label):
    alt = f"{label}，基于高度网格"
    return (
        f'<figure class="map-figure"><a href="{href("../", media["local"])}" data-zoom="{h(label)}"'
        f' aria-label="{h("放大" + label)}">{image("../", media, alt)}</a>'
        f'<figcaption>{h(label)}</figcaption></figure>'
    )


def row_table(headers, rows, label):
    head = "".join(f'<th scope="col">{h(cell)}</th>' for cell in headers)
    body = "".join(
        f'<tr><th scope="row">{row[0]}</th>{"".join(f"<td>{cell}</td>" for cell in row[1:])}</tr>'
        for row in rows
    )
    return (f'<div class="table-wrap" tabindex="0" role="region" aria-label="{h(label)}">'
            f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def roster(item, nations, generals):
    if item["slots"] is None:
        return absence("地图头中的王国记录未能核实。")
    rows = []
    refs = []
    for slot in item["slots"]:
        role = "独立势力" if slot["independent"] else ("可分配" if slot["playable"] else "非玩家")
        name = item["words"].get(slot["key"], Text())
        team = item["words"].get(slot["team"], Text(en=slot["team"]))
        cells = []
        for value, catalog in ((slot["nation"], nations), (slot["general"], generals)):
            label, source = catalog.get(value.lower(), (Text(en=value), ""))
            cells.append(titles(label))
            if source:
                refs += [source, *label.refs]
        refs += list(name.refs) + list(team.refs)
        identifier = f'<small class="field-id">{code(slot["key"])}</small>'
        rows.append(
            [titles(name) + alternate_text(name) + identifier, h(role), *cells, titles(team) + alternate_text(team),
             code(f'{slot["offset"]:#x}')]
        )
    footnotes = (
        '<p class="note">玩家槽位采用地图头中可分配的非独立王国。实际参与人数为 —，地图资源未记录运行时阵容。'
        '表中 — 表示源记录未指定该字段。</p>'
    )
    return footnotes + row_table(("王国", "槽位", "国家", "将军", "队伍", "地图头偏移"), rows, "王国与将军表") + (
        '<details class="section-refs"><summary>势力数据出处</summary>'
        f'<ul>{"".join(f"<li>{code(ref)}</li>" for ref in dict.fromkeys(refs))}</ul></details>'
    )


def speech_section(item):
    if not item["tracks"] and not item["speech_gaps"]:
        return absence("地图触发器内没有与收录语音对应的记录。")
    entries = []
    for track in item["tracks"]:
        media = track["asset"]
        label = track["title"].primary or track["id"]
        subs = "".join(
            f'<div class="subtitle"><p class="speaker" lang="en">{h(speaker or "—")}</p>'
            f'{passages(text, "语音定义引用的字幕无法定位。", evidence=False)}</div>'
            for speaker, text in track["subtitles"]
        ) or absence("语音定义没有字幕节。")
        refs = [
            f'{cite(item["map"])} · TRIGGERS @ {track["offset"]:#x}',
            track["ref"], media["source"], *track["title"].refs,
            *(ref for _, text in track["subtitles"] for ref in text.refs),
        ]
        evidence = f'<p class="citation">{h(" / ".join(dict.fromkeys(refs)))}</p>'
        entries.append(
            f'<details class="track" data-track="{h(track["id"].lower())}"{" open" if len(item["tracks"]) == 1 else ""}>'
            f'<summary>{titles(track["title"] if track["title"].primary else Text(en=label))}'
            f'<span class="track-duration">{media["duration"]:.1f} 秒</span></summary>'
            f'<div class="track-body"><audio controls preload="none" src="{href("../", media["local"])}"'
            f' aria-label="{h(label)}">{link("../", media["local"], "打开本地音频")}</audio>{subs}{evidence}</div></details>'
        )
    gaps = "".join(
        absence(f"触发器在 {offset:#x} 引用 {key}，两张语音定义表与对应音频未能匹配。")
        for key, offset in item["speech_gaps"]
    )
    return f'<p class="note">按触发器中语音 ID 首次出现的位置列出字幕与音频。</p>{"".join(entries)}{gaps}'


def chapter_navigation(item, group):
    position = item["sequence"] - 1
    links = []
    for shift, label in ((-1, "上一节点"), (1, "下一节点")):
        if 0 <= position + shift < len(group["items"]):
            target = group["items"][position + shift]
            links.append(
                f'<a href="{href("../", target["url"])}"><span class="note">{label}</span>'
                f'<strong>{h(target["title"].primary)}</strong></a>'
            )
    return f'<nav class="adjacent" aria-label="剧本顺序">{"".join(links)}</nav>'


def map_page(item, site, group=None):
    mission = group is not None
    words = item["words"]
    height = item["height"]
    players, kingdoms = slots_summary(item)
    parent = (f'index.html#{group["id"]}', group["title"].primary) if mission else ("skirmish/index.html", "遭遇战地图")
    note = f'剧本节点 {item["sequence"]} / {len(group["items"])}' if mission else f'文件名编组 {item["format"]}'
    head = banner(
        item["title"].primary, item["title"].secondary, trail=crumb("../", *parent, note),
        actions=f'<div class="actions">{compare_link(item)}{link("", "#terrain", "查看地形图")}</div>',
    )
    missing_map_text = "地图内嵌字符串与同名 TGI 均缺少此项。"
    briefing = passages(words.get("map_description", Text()), missing_map_text)
    objective_keys = sorted((key for key in words if re.fullmatch(r"objective_\d+", key)), key=lambda key: int(key.split("_")[-1]))
    objectives = "".join(
        f'<li data-objective="{h(key)}"><span class="field-id">{code(key)}</span>'
        f'{passages(words[key], missing_map_text)}</li>'
        for key in objective_keys
    )
    goal_body = (
        f'<p class="note">按原始键号列出，含目标的进度与条件版本。</p><ul class="objective-list">{objectives}</ul>'
        if objectives else absence(missing_map_text)
    )
    hints = [key for key in words if re.fullmatch(r"trigger_\d+_element_\d+", key)]
    hint_body = (
        '<details class="variant"><summary>地图触发提示</summary>'
        + "".join(f'<div class="hint"><span class="field-id">{code(key)}</span>{passages(words[key])}</div>' for key in hints)
        + '</details>'
    ) if hints else ""
    map_name = ""
    if mission and item["map_title"].primary != re.sub(r"^\d+\.\s+", "", item["title"].en):
        if item["map_title"].primary and item["map_title"].primary != item["title"].en:
            map_name = f'<p class="note">地图原题 <span lang="en">{h(item["map_title"].primary)}</span></p>'
    art = ""
    film = ""
    closing = ""
    if mission:
        images = []
        for side, label in (("left", "左幅"), ("right", "右幅")):
            asset = item["art"][side]
            if asset:
                images.append(
                    f'<figure>{image("../", asset, label + "任务插画")}<figcaption>{label}'
                    f'<small>{h(asset["source"])}</small></figcaption></figure>'
                )
            else:
                images.append(absence(f"{label}在任务表或素材清单中缺失。"))
        art = f'<section id="art"><h2>任务插画</h2><div class="art-pair">{"".join(images)}</div></section>'
        clips = []
        for path, ref, entry in item["films"]:
            if entry:
                clips.append(
                    f'<div class="video-panel"><h3>{link("../", entry["url"], entry["title"].primary)}</h3>'
                    f'{video("../", entry["asset"], entry["title"].primary)}'
                    f'<p class="citation">{h(ref)} / {h(entry["asset"]["source"])}</p></div>'
                )
            else:
                clips.append(absence(f"源记录引用 {path}，影片清单没有对应成片。出处 {ref}"))
        film_body = "".join(clips) or absence("关卡任务字段和地图触发器未提供对应的影片资源。")
        film = f'<section id="cinematic"><h2>关联过场</h2>{film_body}</section>'
        closing = (
            '<section id="debrief"><h2>任务结算</h2>'
            f'<h3>成功</h3>{passages(item["debrief"]["success"])}'
            f'<h3>失败</h3>{passages(item["debrief"]["failure"])}</section>'
        )
    side = height["side"]
    metrics = [
        ("grid", "高度网格", f"{side} × {side}"), ("world", "世界边长", f'{height["world_size"]:g}'),
        ("players", "玩家槽位", str(players) if players is not None else "—"),
        ("kingdoms", "王国记录", str(kingdoms) if kingdoms is not None else "—"),
    ]
    statline = "".join(f'<div><dt>{label}</dt><dd data-stat="{key}">{val}</dd></div>' for key, label, val in metrics)
    cite_refs = [
        *item["refs"],
        f'{cite(item["map"])} · HEIGHT_MAP / MAPSTRINGS / MAP_HEADER / TRIGGERS',
        "AA.exe · WorldParameters::Load (0x510580) / Session::AutoAssignKingdomToPlayer (0x778d10)",
    ]
    if mission:
        cite_refs += [asset["source"] for asset in item["art"].values() if asset]
        cite_refs += [cite(file) for file in SPEECH if any(cite(file) in track["ref"] for track in item["tracks"])]
    body = head + f"""<div class="frame content dossier">
  <nav class="jump" aria-label="本页内容">{link("", "#briefing", "任务档案")}{link("", "#terrain", "地形档案")}
    {link("", "#roster", "王国与将军")}{link("", "#speech", "语音台词")}</nav>
  <div class="dossier-lead">
    <section id="briefing">
      <h2>任务简报</h2>{map_name}{briefing}
      <h3>目标</h3>{goal_body}{hint_body}
    </section>
    <section id="terrain">
      <h2>地形档案</h2>
      <dl class="map-stats">{statline}</dl>
      <div class="terrain-pair">{zoom_figure(item["assets"]["terrain"], "地形着色图")}{zoom_figure(item["assets"]["hillshade"], "山体阴影图")}</div>
      <p class="note">两图均由 <code>HEIGHT_MAP</code> 生成。每格 {height["scale"]:g} 世界单位。</p>
    </section>
  </div>
  <section id="roster"><h2>王国与将军</h2>{roster(item, site["nations"], site["generals"])}</section>
{art}{film}
  <section id="speech"><h2>语音台词 <small>{len(item["tracks"])} 条</small></h2>{speech_section(item)}</section>
{closing}
  {sources(cite_refs, item["title"], item.get("map_title", Text()), *item.get("debrief", {}).values())}
{chapter_navigation(item, group) if mission else ""}
</div>"""
    active = "home" if mission else "skirmish"
    return layout(body, item["title"].primary, active, item["url"], kind=item["type"], item_id=item["id"], modal=True)


def film_page(item, groups):
    media = item["asset"]
    category = item["category"]
    group = groups.get(item.get("group"))
    label = f'{group["title"].primary} / 剧本节点 {item["sequence"]}' if group else FILM_CATEGORIES[category]
    head = banner(item["title"].primary, item["title"].secondary, trail=crumb("../", "films/index.html", "影片馆", label))
    language_note = absence("该战役影片的补丁字符串为空。") if category == "campaign" and not item["title"].zh else ""
    duration = f'{media["duration"]:.2f}'.rstrip("0").rstrip(".")
    body = head + f"""<div class="frame content film-dossier">
  <div class="video-panel">{video("../", media, item["title"].primary)}</div>
  <dl class="map-stats"><div><dt>片长</dt><dd>{duration} 秒</dd></div>
    <div><dt>画面</dt><dd>{media["width"]} × {media["height"]}</dd></div>
    <div><dt>原始片名</dt><dd>{code(PurePosixPath(media["source"]).name)}</dd></div></dl>
{language_note}
  {sources(item["refs"], item["title"])}
{chapter_navigation(item, group) if group else ""}
</div>"""
    return layout(body, item["title"].primary, "films", item["url"], kind="films", item_id=item["id"])


def random_index(items):
    controls = filters(
        "搜索随机地图配置", "records", "地名、配置 ID 或地貌", "地貌",
        [("", "全部地貌"), *sorted({(item["biome_id"], item["biome"].primary or item["biome_id"]) for item in items})],
    )
    cards = "".join(
        entry_card(item, None, item["biome"].primary or item["biome_id"], item["biome_id"],
                   (item["biome_id"], item["biome"].primary, item["biome"].secondary))
        for item in items
    )
    return listing(
        "随机地图配置", "random-maps/index.html", "random-maps",
        f"{len(items)} 份生成配置，含地貌、尺寸选项与推荐王国数。",
        controls, cards, sources([item["refs"][0] for item in items]), grid=True,
    )


def random_page(item):
    head = banner(item["title"].primary, item["title"].secondary,
                  trail=crumb("../", "random-maps/index.html", "随机地图配置"))
    rows = [
        [f'{size["width"]} × {size["height"]}',
         f'{size["recommended_kingdoms_min"]}–{size["recommended_kingdoms_max"]}', code(size["ref"])]
        for size in item["sizes"]
    ]
    labels = {"TerrainBlob": "地形块", "TerrainStreak": "地形带", "TerrainNoise": "地形噪声", "ActorGroup": "实体组"}
    counts = "".join(
        f'<div><dt>{h(labels.get(kind, kind))}</dt><dd>{count}</dd></div>'
        for kind, count in sorted(item["groups"].items())
    )
    body = head + f"""<div class="frame content dossier">
  <section><h2>生成配置</h2>{passages(item["description"])}
    <dl class="map-stats"><div><dt>地貌</dt><dd>{titles(item["biome"])} {code(item["biome_id"])}</dd></div>
    <div><dt>参考边长</dt><dd>{item["ref_size"]}</dd></div>
    <div><dt>模板</dt><dd>{code(item["template"])}</dd></div></dl>
    {absence("此条目为生成配置，源数据没有对应的固定地形图。")}
  </section>
  <section><h2>地图尺寸</h2>{row_table(("世界尺寸", "推荐王国数", "生效来源"), rows, "地图尺寸表")}</section>
  <section><h2>配置节</h2><p class="note">统计此 TGI 中直接定义的生成节。</p><dl class="map-stats">{counts}</dl></section>
  {sources(item["refs"], item["title"], item["description"], item["biome"])}
</div>"""
    return layout(body, item["title"].primary, "random-maps", item["url"], kind="random-maps", item_id=item["id"])


def meta_index(items, world):
    cards = "".join(entry_card(item, item["art"], item["default"], "meta", heading="h3") for item in items)
    kinds = {"NormalTerritoryTemplate": "普通地区", "NeutralTerritoryTemplate": "中立地区",
             "AliasTerritoryTemplate": "别名记录", "BackgroundTerritoryTemplate": "背景记录"}
    stats = "".join(
        f'<div><dt>{h(kinds.get(kind, kind))}</dt><dd>{count}</dd></div>'
        for kind, count in world["territories"].items()
    )
    body = banner("元游戏", desc=f"{len(items)} 份动态战役配置，共用世界地图。") + f"""<div class="frame content dossier">
  <section><h2>国别配置</h2><div class="entry-grid">{cards}</div></section>
  <section><h2>世界地图</h2><p>{sum(world["territories"].values())} 条 <code>Territory</code> 记录。
    地图桌 <span lang="en">{h(world["name"].primary)}</span> 定义了 {world["props"]} 个摆设。</p>
    <dl class="map-stats">{stats}</dl>
  </section>
  {sources(world["refs"], world["name"])}
</div>"""
    return layout(body, "元游戏", "meta", "meta/index.html")


def meta_page(item):
    head = banner(item["title"].primary, item["title"].secondary, trail=crumb("../", "meta/index.html", "元游戏"))
    rows = [
        [titles(side["title"]) + (" <small>默认</small>" if side["id"] == item["default"] else ""),
         titles(side["capital"]), h(side["regions"]), h(", ".join(map(str, side["objectives"])) or "—"),
         code(side["ai"])]
        for side in item["sides"]
    ]
    refs = [*item["refs"], *(side[key] for side in item["sides"] for key in ("ref", "ai_ref", "capital_ref"))]
    art = ""
    if item["art"]:
        refs.append(item["art"]["source"])
        art = f'<figure class="meta-scene">{image("../", item["art"], "国别选择画面")}</figure>'
    body = head + f"""<div class="frame content dossier">
  <section><h2>动态战役配置</h2>{passages(item["description"])}{art}
    <dl class="map-stats"><div><dt>默认王国</dt><dd>{code(item["default"])}</dd></div>
    <div><dt>地图</dt><dd>{code(item["world"])}</dd></div>
    <div><dt>地图桌</dt><dd>{code(item["table"])}</dd></div>
    <div><dt>片头字段</dt><dd>{code(item["intro"])}</dd></div></dl>
  </section>
  <section><h2>王国配置</h2><p class="note">地区数按王国模板的 Territory 节统计。</p>
    {row_table(("王国", "首都", "地区记录", "首都夺取目标", "战略 AI ID"), rows, "王国配置表")}
  </section>
  {sources(refs, item["title"], item["description"], *(side["capital"] for side in item["sides"]),
           *(side["title"] for side in item["sides"]))}
</div>"""
    return layout(body, item["title"].primary, "meta", item["url"], kind="meta", item_id=item["id"])


def comparison(site):
    options = []
    groups = {group["id"]: group["title"].primary for group in site["groups"]}
    maps = []
    for item in site["missions"] + site["skirmish"]:
        players, kingdoms = slots_summary(item)
        group = groups[item["group"]] if item["type"] == "missions" else "遭遇战 " + item["format"]
        height = item["height"]
        maps.append({
            "id": item["id"], "url": item["url"], "map": item["map"], "group": group,
            "title": item["title"].primary, "english": item["title"].secondary,
            "grid": [height["side"], height["side"]], "worldSize": height["world_size"],
            "players": players, "kingdoms": kingdoms, "ref": f'Data/{item["map"]}',
            "thumbnail": item["assets"]["terrain"]["local"],
        })
    by_group = {}
    for item in maps:
        by_group.setdefault(item["group"], []).append(item)
    for group, items in by_group.items():
        inner = "".join(
            f'<option value="{h(item["id"])}">{h(item["title"])}'
            + (f' / {h(item["english"])}' if item["english"] else "") + "</option>"
            for item in items
        )
        options.append(f'<optgroup label="{h(group)}">{inner}</optgroup>')
    choices = "".join(
        f'<label for="map-{i}">地图 {i}<select id="map-{i}" data-map-choice aria-controls="comparison">'
        f'<option value="">选择地图</option>{"".join(options)}</select></label>'
        for i in range(1, 5)
    )
    body = banner("地图对比", desc="并排查看最多四张地图的地形、尺寸和王国记录。") + f"""<div class="frame content dossier">
  <form class="comparison-controls" data-compare-controls hidden>{choices}
    <button type="reset">清空选择</button></form>
  <noscript><p class="notice">地图对比需要在浏览器中启用 JavaScript。</p></noscript>
  <p data-compare-status role="status" hidden></p>
  <section id="comparison" aria-label="对比结果" hidden></section>
  <p class="note">玩家槽位按地图头的非独立、可分配记录统计。— 表示对应字段未能核实。</p>
  {sources(["Data/Maps/Campaign/ · HEIGHT_MAP / MAP_HEADER", "Data/Maps/ · HEIGHT_MAP / MAP_HEADER"])}
</div>"""
    catalog = json.dumps({"version": VERSION, "maps": maps}, ensure_ascii=False, separators=(",", ":"))
    return layout(body, "地图对比", "", "compare.html", compare=True), "window.museumCatalog = " + catalog + ";\n"
