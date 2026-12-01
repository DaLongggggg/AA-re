"""Verify the standalone codex and sample its generated values against original TGI lines."""

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from html import escape
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

TOOLS = Path(__file__).resolve().parent
SITE = TOOLS.parent
sys.path.insert(0, str(TOOLS))

from PIL import Image  # noqa: E402

from codex_data import (  # noqa: E402
    COUNTRIES, METRICS, PRIMARY, VERSION, Codex, Sources, confined, field_at, group_members, items,
    member_fields, metric_fields, node_at, number, raw, read_json, source_file, text_value,
)

SAMPLE_SEED = 20261201
TOTAL_BUDGET = 80_000_000
FILE_BUDGET = 15_000_000
ALLOWED_SUFFIX = {".html", ".css", ".js", ".json", ".py", ".md", ".webp", ".jpg", ".mp4"}
PRIVATE_PATH = re.compile(r"(?i)\b[a-z]:[\\/](?:users|documents and settings)[\\/]")
TYPE_PREFIX = re.compile(r"^(?:float|int|integer|point2|point3|fixed|kf32|sfloat|bool|flag|boolean|string|localizable|localized)\s+", re.I)


class PageScan(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.references = []
        self.ids = Counter()
        self.cards = []
        self.card_prices = {}
        self.card_representatives = {}
        self.members = {}
        self.squads = {}
        self.recruiters = set()
        self.picks = []
        self.selectors = Counter()
        self.metrics = defaultdict(dict)
        self.entity = ""
        self.h1 = 0
        self.language = ""
        self.issues = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "html":
            self.language = attributes.get("lang")
        if tag == "h1":
            self.h1 += 1
        for key in ("href", "src", "poster"):
            if key in attributes:
                self.references.append((key, attributes[key]))
        if "srcset" in attributes:
            self.issues.append("srcset must also be checked by verifier before it can be used")
        if any(key.startswith("on") for key in attributes):
            self.issues.append("inline event handler")
        if "id" in attributes:
            self.ids[attributes["id"]] += 1
        if "data-card" in attributes:
            self.cards.append(attributes["data-card"])
            self.card_prices[attributes["data-card"]] = attributes.get("data-card-price")
        if "data-card-representative" in attributes:
            self.card_representatives[self.cards[-1]] = attributes["href"]
        for attribute, records in (("data-member", self.members), ("data-squad", self.squads)):
            if attribute in attributes:
                key = (attributes["data-basis"], attributes[attribute])
                need(key not in records, f"Duplicate relation {key}")
                records[key] = int(attributes["data-count"])
        if "data-recruiter" in attributes:
            self.recruiters.add((attributes["data-recruiter"], attributes["data-origin"]))
        if "data-pick" in attributes:
            self.picks.append(attributes["data-pick"])
        self.selectors.update(key for key in attributes if key.startswith("data-"))
        if "data-record" in attributes:
            self.entity = attributes["data-record"]
        if "data-metric" in attributes:
            self.metrics[self.entity][attributes["data-metric"]] = (attributes["data-raw"], attributes["data-source"])
        if tag == "img" and (attributes.get("loading") != "lazy" or "alt" not in attributes
                             or not attributes.get("src") or not attributes.get("width") or not attributes.get("height")):
            self.issues.append("image missing lazy loading, path, dimensions or alt")
        if tag == "video" and (attributes.get("preload") != "none" or not attributes.get("poster")
                               or "controls" not in attributes):
            self.issues.append("video missing poster, controls or preload=none")


class OriginalTgi:
    def __init__(self, root):
        self.root = root.resolve()
        self.files = {}

    def line(self, location):
        relative, _, offset = location.rpartition(":")
        if relative not in self.files:
            contents = confined(self.root, relative).read_bytes()
            if contents.startswith((b"\xff\xfe", b"\xfe\xff")):
                decoded = contents.decode("utf-16")
            else:
                try:
                    decoded = contents.decode("utf-8-sig")
                except UnicodeDecodeError:
                    decoded = contents.decode("cp1252")
            self.files[relative] = decoded.splitlines()
        return self.files[relative][int(offset) - 1]

    def assignment(self, location):
        line = self.line(location).strip()
        lhs, sep, rhs = line.partition("=")
        if not sep:
            raise ValueError(f"No assignment at {location}")
        key = TYPE_PREFIX.sub("", lhs.strip()).strip()
        quoted = False
        for index, char in enumerate(rhs):
            if char == '"':
                quoted = not quoted
            elif char == ";" and not quoted:
                rhs = rhs[:index]
                break
        return key, rhs.strip()


def need(test, description):
    if not test:
        raise ValueError(description)


def read_catalog():
    prefix = "window.AACodex = "
    contents = confined(SITE, "data/catalog.js").read_text(encoding="utf-8").strip()
    need(contents.startswith(prefix) and contents.endswith(";"), "Invalid offline data script wrapper")
    return json.loads(contents[len(prefix):-1])


def resolve_local(current, reference):
    link = urlsplit(reference)
    path = unquote(link.path)
    need(not link.scheme and not link.netloc and not path.startswith(("/", "\\")) and "\\" not in path,
         f"Non-relative reference on {current}: {reference}")
    target = (SITE / current).parent.joinpath(path).resolve() if path else SITE / current
    need(target.is_relative_to(SITE), f"Reference leaves site on {current}: {reference}")
    return target.relative_to(SITE).as_posix(), unquote(link.fragment)


def check_pages(actual, manifest, browser):
    pages = {path for path in actual if path.endswith(".html")}
    need(pages == set(manifest["pages"]) and len(pages) == len(manifest["pages"]), "HTML page inventory differs from build manifest")
    scans = {}
    for path in sorted(pages):
        parser = PageScan()
        contents = actual[path].read_text(encoding="utf-8")
        parser.feed(contents)
        parser.close()
        need(not parser.issues, f"HTML issue on {path}: {parser.issues[:5]}")
        need(parser.h1 == 1 and parser.language == "zh-CN", f"Incorrect title structure on {path}")
        need(VERSION in contents and "数据出处" in contents, f"Missing version or provenance on {path}")
        for selector in ("data-compare-tray", "data-tray-count", "data-tray-status"):
            need(parser.selectors[selector] == 1, f"Missing or duplicate [{selector}] on {path}")
        if path == "index.html":
            for selector in ("filters", "search", "nation", "category", "sort", "catalog-grid", "results-heading"):
                need(parser.ids[selector] == 1, f"Missing or duplicate #{selector} on {path}")
            need(parser.selectors["data-view"] == 5, "Missing catalog view controls")
        elif path == "compare.html":
            need(parser.selectors["data-compare-content"] == parser.selectors["data-compare-status"] == 1,
                 f"Incomplete comparison template on {path}")
        need(not (parser.ids - Counter(set(parser.ids))), f"Duplicate fragment ID on {path}")
        scans[path] = parser

    references = 0
    assets_linked = set()
    problems = []
    for path, scan in scans.items():
        for kind, reference in scan.references:
            references += 1
            try:
                target, fragment = resolve_local(path, reference)
                if target not in actual or (fragment and (target not in scans or fragment not in scans[target].ids)):
                    problems.append(f"{path}: {kind}={reference!r}")
                if target.startswith("assets/"):
                    assets_linked.add(target)
            except ValueError as exc:
                problems.append(str(exc))
    for record in browser["records"].values():
        references += 1
        target, fragment = resolve_local("compare.html", record["href"])
        if target not in scans or (fragment and fragment not in scans[target].ids):
            problems.append(f'Offline index target missing for {record["id"]}: {record["href"]}')
        if record["icon"]:
            references += 1
            icon, fragment = resolve_local("compare.html", record["icon"]["path"])
            if icon not in actual or fragment:
                problems.append(f'Offline index image missing for {record["id"]}: {icon}')
            assets_linked.add(icon)
    need(not problems, f"{len(problems)} link or resource errors:\n" + "\n".join(problems[:25]))
    return scans, references, assets_linked


def check_inventory(codex, manifest, browser, scans):
    expected = {}
    for entry in codex.entries:
        for record in codex.variants.get(entry.id, [entry]):
            expected[record.href] = (record, record is entry)
    catalog_records = dict(expected)
    catalog_records.update((record.href, (record, True)) for record in codex.references["regiment"])
    for group in codex.references.values():
        for record in group:
            expected[record.href] = (record, True)
    declared = {r["href"]: r for r in manifest["records"]}
    need(set(expected) == set(declared) and len(declared) == len(manifest["records"]), "Record coverage differs from upstream index")
    need(browser["version"] == VERSION == manifest["version"], "Version differs between browser data and manifest")
    cards = scans["index.html"].cards
    need(cards == [rec.id for rec in (*codex.home_regiments(), *codex.entries)], "The pre-rendered listing differs from the squad-first catalog")
    need(set(browser["records"]) == {record.id for record, _ in catalog_records.values()}, "Wrong comparison records")
    need(manifest["excluded_primary"] == dict(codex.exclusions), "Portrait/VFX exclusions differ from upstream index")
    for href, (record, is_primary) in expected.items():
        covered = declared[href]
        expected_row = (record.id, record.kind, record.country, record.source, is_primary)
        need(tuple(covered[key] for key in ("id", "kind", "country", "source", "primary")) == expected_row,
             f"Incorrect metadata for {record.id} at {record.source}")
        if href not in catalog_records:
            continue
        exported = browser["records"][record.id]
        need(exported["href"] == record.href and exported["source"] == record.source and exported["id"] == record.id,
             f"Incorrect browser metadata for {record.id}")
        need(exported["name"] == {key: record.name[key] for key in ("zh", "en", "literal")},
             f"Incorrect browser localization for {record.id}")
        display = {key: record.variant_name[key] for key in ("zh", "en", "literal")} if record.variant_name else None
        need(exported.get("displayName") == display, f"Incorrect browser variant name for {record.id}")
        need(record.id in scans[record.page].picks, f"Cannot add {record.id} to comparison from its entry page")
        metric_values = metric_fields(record.tree)
        price_kind, price_label, price_field, reason = codex.price(record)
        metric_values["money"] = price_field
        if is_primary:
            shown = raw(price_field) if number(price_field) is not None else ""
            need(scans["index.html"].card_prices[record.id] == shown, f"Wrong card price for {record.id}")
        need((exported["priceKind"], exported["priceLabel"], exported["priceReason"]) == (price_kind, price_label, reason),
             f"Wrong comparison price category for {record.id}")
        numbers = {key: {"value": number(field), "raw": raw(field), "from": field["from"]}
                   for key, field in metric_values.items() if number(field) is not None}
        need(exported["stats"] == numbers, f"Comparison data differs from the effective tree for {record.id}")
        expected_metrics = {key: (raw(field), field.get("from", "")) for key, field in metric_values.items()
                            if (key == "experience") == (record.kind == "general")}
        need(scans[record.page].metrics[record.id] == expected_metrics,
             f"Static attribute table differs from the effective tree for {record.id}")
        if record.kind in {"unit", "building", "regiment"}:
            key = record.id.casefold()
            scan = scans[record.page]
            need(scan.recruiters == {(actor.id, field["from"]) for actor, field in codex.recruiters.get(key, ())},
                 f"Incorrect recruitment links for {record.id}")
            if record.kind == "regiment":
                declared_slots = codex.slot_conflicts.get(record.id, {}).get("fields", ())
                expected_members = {(basis, member): len(fields) for basis, group in
                                    (("effective", member_fields(record.tree)), ("declared", declared_slots))
                                    for member, fields in group_members(group)}
                need(scan.members == expected_members, f"Incorrect member counts for {record.id}")
            else:
                expected_squads = {(basis, squad.id): len(fields) for basis, index in
                                   (("effective", codex.regiments), ("declared", codex.declared_regiments))
                                   for squad, fields in index.get(key, ())}
                need(scan.squads == expected_squads, f"Incorrect squad backlinks for {record.id}")
                for squad, _ in codex.regiments.get(key, ()):
                    if squad.id.casefold() == f"regiment_{key}" and codex.recruiters.get(squad.id.casefold()):
                        need(scans["index.html"].card_representatives.get(record.id) == f"{squad.page}#slots",
                             f"Card should prefer the directly recruited matching squad for {record.id}")


def check_assets(actual, assets_linked, manifest, sources):
    assets = {item["path"]: item for item in manifest["assets"]}
    reel = {item["source"]: item for item in read_json(sources.web, "videos.json")["videos"]}
    originals = {(item["kind"], item["source"]): item for item in read_json(sources.web, "assets.json")["assets"]}
    paths = {name for name in actual if name.startswith("assets/")}
    need(paths == assets_linked == set(assets) and len(paths) == len(manifest["assets"]), "Missing or unused asset files")
    for path, item in assets.items():
        kind = item["kind"]
        source = originals[("video" if kind == "poster" else kind, item["source"])]
        need(item["web"] == source["poster" if kind == "poster" else "path"], f"Asset source/path mismatch: {path}")
        uncompressed = confined(sources.web, item["web"])
        if kind in {"poster", "video"}:
            need(actual[path].read_bytes() == uncompressed.read_bytes(), f"Video or poster changed after conversion: {path}")
        if kind in {"poster", "image"}:
            with Image.open(actual[path]) as image:
                if kind == "image":
                    need(image.size == (item["w"], item["h"]) and image.format == "WEBP", f"Incorrect image format or size: {path}")
                else:
                    need(image.format == "JPEG", f"Incorrect poster format: {path}")
                image.verify()
        elif kind == "video":
            original = reel[item["source"]]
            need(item["poster"] in paths and item["w"] == original["width"] and item["h"] == original["height"]
                 and item["h"] <= 720 and item["codec"] == original["video_codec"] == "h264"
                 and item["pixel_format"] == original["pixel_format"] == "yuv420p" and item["crf"] == original["crf"]
                 and 23 <= item["crf"] <= 26 and actual[path].read_bytes()[4:8] == b"ftyp", f"Unexpected video format: {path}")
    return Counter(item["kind"] for item in assets.values())


def exact_field(reader, key, field):
    original_key, original_value = reader.assignment(field["from"])
    need(original_key.casefold() == field.get("key", key).casefold() and original_value == raw(field),
         f'Raw TGI assignment differs from effective field {key} at {field["from"]}')
    return original_key, original_value


def inline(value):
    return "`" + str(value).replace("|", "\\|").replace("`", "′") + "`"


def choose_samples(codex):
    rng = random.Random(SAMPLE_SEED)
    samples = []
    variants = [record for group in codex.variants.values() for record in group[1:]]
    for kind, count in (("unit", 4), ("building", 3), ("general", 3)):
        if kind == "general":
            pool = sorted(variants, key=lambda record: record.id.casefold())
        else:
            pool = sorted((record for record in codex.entries if record.kind == kind and
                           any(number(field) is not None and source_file(field["from"]) != record.index["file"]
                               for field in metric_fields(record.tree).values())), key=lambda record: record.id.casefold())
        rng.shuffle(pool)
        chosen_countries, chosen_categories = set(), set()
        for record in pool:
            if record.country in chosen_countries or (kind == "unit" and record.category in chosen_categories):
                continue
            samples.append(record)
            chosen_countries.add(record.country)
            chosen_categories.add(record.category)
            if len(chosen_countries) == count:
                break
        need(len(chosen_countries) == count, f"Sample pool too small for {kind}")
    return samples


def sample_ability_facts(record):
    tree = record.tree
    if record.kind == "general":
        return [(key, field_at(binding, key)) for binding in items(tree, "ability")
                for key in ("ability_ids", "cost_faction_experience") if text_value(field_at(binding, key))]
    bindings = items(tree, "performercomponent", "ability") + items(tree, "defendercomponent", "ability")
    for binding in bindings:
        definition = node_at(binding, "abilitydefinition")
        if not definition:
            continue
        facts = [(key, field_at(definition, key)) for key in ("range", "recharge_time") if number(field_at(definition, key)) is not None]
        for effect in items(definition, "effect"):
            if text_value(field_at(effect, "damage_type_ids")):
                facts.append(("damage_type_ids", field_at(effect, "damage_type_ids")))
                if number(field_at(effect, "amount")) is not None:
                    facts.append(("amount", field_at(effect, "amount")))
                break
        return facts
    return []


def sample_report(codex, original, patch):
    samples = choose_samples(codex)
    output = ["# 原始 TGI 抽查", "", f"固定随机种子 `{SAMPLE_SEED}`。对有跨文件继承数值的单位和建筑，以及将军变体分层抽样。",
              "每组覆盖不同国家，单位组也覆盖不同类别。",
              "对照实例节头、原始 ID、有效数值、可用的能力字段，以及名称和描述的中英本地化赋值行。表中保留原始拼写和值。", ""]
    assignment_count = 0
    bilingual_count = 0
    for record in samples:
        header = original.line(record.source).casefold()
        header_pattern = rf'^\s*\[\s*{re.escape(record.index["name"])}\s+{re.escape(record.index["base_kind"][:-1])}\s*=\s*{re.escape(record.index["base"])}\s*\]'
        need(re.search(header_pattern, header, re.I) is not None, f"Raw node header differs at {record.source}")
        output.extend([f"## {record.id}", "", f"实例节头 `{record.source}`", "",
                       "| 原始键 | 原值 | 赋值出处 |", "| --- | --- | --- |"])
        selections = [("ids", field_at(record.tree, "ids"))]
        for key, _, _, path in METRICS:
            field = field_at(record.tree, path)
            if number(field) is not None:
                selections.append((path.rpartition("/")[2], field))
        if record.kind == "general":
            selections.append(("public", field_at(record.tree, "public")))
        selections.extend(sample_ability_facts(record))
        for key, field in selections:
            original_key, original_value = exact_field(original, key, field)
            output.append(f'| {inline(original_key)} | {inline(original_value)} | {inline(field["from"])} |')
            assignment_count += 1
        output.append("")
        for label, pair in (("名称", record.name), ("描述", record.description)):
            if not pair["ref"]:
                continue
            key, reference = original.assignment(pair["field"])
            need(key.casefold() in {"name", "editor_name", "description"} and reference == '"#' + pair["ref"] + '"',
                 f'Localization reference differs at {pair["field"]}')
            output.append(f'- {label}引用 {inline(pair["ref"])}，见 {inline(pair["field"])}。')
            for lang, label, reader in (("en", "英文原文", original), ("zh", "汉化补丁", patch)):
                location = pair[f"{lang}_from"]
                if not location:
                    continue
                original_key, value = reader.assignment(location)
                need(original_key.casefold() == pair["ref"].casefold() and value == '"' + pair[lang] + '"',
                     f"{lang} string differs at {location}")
                output.append(f'  - {label} {inline(location)}。')
                bilingual_count += 1
        output.append("")
    output[6:6] = [f"通过 {len(samples)} 条记录、{assignment_count} 处有效值和 {bilingual_count} 处本地化赋值核对。", ""]
    return "\n".join([*output, *recruitment_report(codex, original, patch)]), {
        "records": len(samples), "effective_values": assignment_count, "localized_values": bilingual_count,
    }


def recruitment_report(codex, original, patch):
    lines = ["", "## 五国招募与槽位专项核对", "",
             "核对五国普通步兵团、美军两栖变体、真实零价编制、独立招募例外，以及苏军同名模板。",
             "逐条对照原文的价格行、成员行和招募项，并检查各成员页的反链。", ""]

    def squad(identifier, expected_members, expected_price, expected_recruiter):
        record = codex.lookup(identifier, "regiment")[0]
        counts = Counter()
        for member, fields in group_members(member_fields(record.tree)):
            for field in fields:
                _, value = exact_field(original, "element_ids", field)
                counts[value.casefold()] += 1
            need(any(r.id == record.id and len(refs) == len(fields) for r, refs in codex.regiments[member.casefold()]),
                 f"Missing effective backlink for {member} → {identifier}")
        need(counts == expected_members, f"Unexpected original composition for {identifier}: {counts}")
        _, value = exact_field(original, "money", codex.price(record)[2])
        need(value == expected_price, f"Unexpected original squad price for {identifier}")
        routes = codex.recruiters[identifier]
        for _, field in routes:
            _, target = exact_field(original, "actor_ids", field)
            need(target.casefold() == identifier, f"Wrong raw recruitment ID at {field['from']}")
        need(any(actor.id == expected_recruiter and actor.kind == "building" for actor, _ in routes),
             f"Missing named recruiting building {expected_recruiter} for {identifier}")
        members = "、".join(f"`{member}` ×{count}" for member, count in counts.items())
        route_sites = "、".join(f"`{actor.id}`（`{field['from']}`）" for actor, field in routes)
        lines.append(f"- `{identifier}` 整队 {value} 资金（`{codex.price(record)[2]['from']}`），{members}。招募来源 {route_sites}。")

    for country in COUNTRIES:
        tag = country.lower()
        infantry = f"{tag}_infantry"
        squad(f"regiment_{infantry}", {infantry: 4, f"{infantry}_mg": 1, f"{infantry}_co": 1}, "50", f"{tag}_hq_infantry")
    home = confined(SITE, "index.html").read_text(encoding="utf-8")
    for country in COUNTRIES:
        unit_id = f"{country.lower()}_infantry"
        regular, amphibious = [codex.lookup(f"regiment_{unit_id}{suffix}", "regiment")[0] for suffix in ("", "_amphib")]
        editor = amphibious.variant_name
        need(not regular.variant_name and editor.get("zh", "").endswith("两栖"), f"Missing named amphibious variant for {country}")
        key, reference = original.assignment(editor["field"])
        loc_key, localized = patch.assignment(editor["zh_from"])
        need(key.casefold() == "editor_name" and reference == '"#' + loc_key + '"' and localized == '"' + editor["zh"] + '"',
             f"Wrong amphibious variant localization for {country}")
        card = home.split(f'data-card="{amphibious.id}"', 1)[1].split('</li>', 1)[0]
        unit_card = home.split(f'data-card="{unit_id}_amphib"', 1)[1].split('</li>', 1)[0]
        unit = codex.lookup(f"{unit_id}_amphib", "unit")[0]
        detail = confined(SITE, unit.page).read_text(encoding="utf-8")
        affiliation = detail.split(f'data-squad="{amphibious.id}"', 1)[1].split('</li>', 1)[0]
        name = escape(editor["zh"], quote=True)
        need(f'<h3>{name}' in card and name in unit_card and name in affiliation,
             f"Variant name not visible throughout the catalog for {country}")
        lines.append(f"- `{amphibious.id}` 显示「{editor['zh']}」。编辑器名称引用 `{editor['field']}`，译文 `{editor['zh_from']}`。")
    squad("regiment_usa_infantry_amphib", {"usa_infantry": 3, "usa_infantry_amphib": 1, "usa_infantry_mg": 1,
                                          "usa_infantry_co": 1}, "50", "usa_hq_infantry")
    squad("regiment_usa_hq_infantry", {"usa_truck_infantry": 1}, "0", "usa_corps")

    normal = {"rus_paratrooper": 5, "rus_paratrooper_co": 1}
    declared = {"rus_paratrooper": 3, "rus_paratrooper_mortar": 1, "rus_paratrooper_mg": 1, "rus_paratrooper_co": 1}
    for identifier, money in (("regiment_rus_paratrooper_heavy", "200"), ("regiment_rus_paratrooper_heavy_ground", "100")):
        squad(identifier, normal, money, "rus_hq_airborne")
        conflict = codex.slot_conflicts[identifier]
        for site in (conflict["kept"], conflict["declared"]):
            need(f"[template {conflict['name'].casefold()} " in original.line(site).casefold(), f"Wrong duplicate template at {site}")
        counts = Counter()
        for member, fields in group_members(conflict["fields"]):
            for field in fields:
                _, value = exact_field(original, "element_ids", field)
                counts[value.casefold()] += 1
            need(any(r.id == identifier for r, _ in codex.declared_regiments[member.casefold()]),
                 f"Missing declared backlink from {member} to {identifier}")
        need(counts == declared, f"Wrong duplicate-template composition for {identifier}")
        lines.append(f"  - 同名模板原文 `{conflict['declared']}` 为普通伞兵 ×3、迫击炮伞兵 ×1、机枪伞兵 ×1、指挥官 ×1。"
                     f"解包选用 `{conflict['kept']}`，实机成员待确认。")

    for identifier, kind, original_cost, visible in (("usa_infantry", "unit", "0", False),
                                                    ("usa_battleship", "unit", "500", False),
                                                    ("usa_truck_supply", "unit", "25", True),
                                                    ("usa_truck_corps_amphibious", "unit", "400", True),
                                                    ("regiment_rus_infantry_tutorial", "regiment", "50", False)):
        record = codex.lookup(identifier, kind)[0]
        cost = metric_fields(record.tree)["money"]
        _, value = exact_field(original, "money", cost)
        need(value == original_cost and (number(codex.price(record)[2]) is not None) == visible,
             f"Raw money and player price incorrectly conflated for {identifier}")
        routes = codex.recruiters.get(identifier, ())
        for _, field in routes:
            _, recruited = exact_field(original, "actor_ids", field)
            need(recruited.casefold() == identifier, f"Invalid independent recruitment source for {identifier}")
        evidence = "、".join(f"`{actor.id}`（`{field['from']}`）" for actor, field in routes)
        outcome = f"独立招募价 {value}，来源 {evidence}" if visible else "玩家价格为 —，未找到直接招募记录"
        lines.append(f"- `{identifier}` 底层 `Cost.money` 为 {value}（`{cost['from']}`）。{outcome}。")
    return [*lines, ""]


def verify(unpack, patch, write_samples):
    sources = Sources(unpack)
    codex = Codex(sources)
    original = OriginalTgi(confined(sources.root, "raw/Data"))
    _, version = original.assignment("AVars_version.tgi:8")
    need(version == VERSION, f"Unexpected game version: {version}")
    report, sample_counts = sample_report(codex, original, OriginalTgi(patch))
    samples = confined(SITE, "SAMPLES.md")
    if write_samples:
        samples.write_text(report, encoding="utf-8", newline="\n")
    if samples.exists():
        need(samples.read_text(encoding="utf-8") == report, "Saved TGI sample report differs from current output")

    actual = {p.relative_to(SITE).as_posix(): p for p in SITE.rglob("*") if p.is_file()}
    sizes = {path: p.stat().st_size for path, p in actual.items()}
    maximum = max(sizes, key=sizes.get)
    need(sum(sizes.values()) <= TOTAL_BUDGET and sizes[maximum] <= FILE_BUDGET, "Site exceeds its size budget")
    for path, absolute in actual.items():
        need(absolute.resolve().is_relative_to(SITE) and absolute.suffix in ALLOWED_SUFFIX,
             f"File format or path is outside the delivery scope: {path}")
        if absolute.suffix in {".html", ".css", ".js", ".json", ".md", ".py"}:
            contents = absolute.read_text(encoding="utf-8")
            need(not PRIVATE_PATH.search(contents), f"Personal path in {path}")
        if absolute.suffix == ".json":
            json.loads(contents)
        if absolute.suffix == ".css":
            need(not re.search(r"\burl\s*\(|@import\b", contents, re.I), f"Unexpected stylesheet dependency in {path}")
        if path == "codex.js":
            need(not re.search(r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource)\s*\(", contents), "Unexpected runtime network dependency")

    manifest = read_json(SITE, "data/build.json")
    browser = read_catalog()
    scans, link_count, assets_linked = check_pages(actual, manifest, browser)
    check_inventory(codex, manifest, browser, scans)
    asset_counts = check_assets(actual, assets_linked, manifest, sources)
    primary = Counter(record.kind for record in codex.entries)
    reference = Counter({kind: len(group) for kind, group in codex.references.items()})
    squad_contexts = Counter(codex.regiment_context(record)[0] for record in codex.references["regiment"])
    supported_prices = Counter(record.kind for record in (*codex.entries, *codex.references["regiment"])
                               if number(codex.price(record)[2]) is not None)
    print(json.dumps({
        "html_pages": len(scans), "primary_pages": sum(primary.values()), "primary": primary,
        "faction_instances": sum(map(len, codex.variants.values())), "references": reference,
        "reference_records": sum(reference.values()), "exclusions": dict(codex.exclusions),
        "catalog_cards": len(scans["index.html"].cards), "compare_records": len(browser["records"]),
        "player_prices": supported_prices, "squad_recruitment": squad_contexts,
        "slot_conflict_records": len(codex.slot_conflicts),
        "localized_samples": sample_counts, "link_checks": link_count, "broken_links": 0,
        "assets": asset_counts, "asset_files": sum(asset_counts.values()),
        "asset_bytes": sum(sizes[path] for path in assets_linked), "site_files": len(sizes),
        "site_bytes": sum(sizes.values()), "max_file": maximum, "max_file_bytes": sizes[maximum],
        "primary_images_missing": len(manifest["without_primary_image"]),
        "portrait_videos_missing": len(manifest["without_portrait_video"]),
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unpack", type=Path)
    parser.add_argument("patch", type=Path, help="Read-only root of the language patch")
    parser.add_argument("--write-samples", action="store_true", help="Write the repeatable sample report inside the site")
    args = parser.parse_args()
    try:
        verify(args.unpack, args.patch, args.write_samples)
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
