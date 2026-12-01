"""Load and reconcile the read-only A&A release data used by the codex."""

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field as dataclass_field
from hashlib import sha256
from pathlib import PurePosixPath


VERSION = "1.0.5.0"
COUNTRIES = ("USA", "GBR", "GER", "JPN", "RUS")
PRIMARY = {"unit": "单位", "building": "建筑", "general": "将军"}
CATEGORIES = {
    "regiment": "小队与编制",
    "infantry": "步兵", "armor": "装甲", "vehicle": "车辆", "air": "飞机",
    "sea": "舰船", "other": "其他单位", "building": "建筑", "general": "将军",
}
UNIT_BASES = (
    ("aaunitbiped", "infantry"), ("aaunitvehicletank", "armor"),
    ("aaunitvehiclespa", "armor"), ("aaunitvehicle", "vehicle"),
    ("aaunitairplane", "air"), ("aaunitsea", "sea"),
)
REFERENCE = {
    "nation": "国家", "technology": "科技", "property": "属性",
    "ability": "能力类型", "special": "将军特技", "damage": "伤害类型",
    "regiment": "编制", "organization": "组织",
}

# Fields are scoped to their actual nodes. Units with different meanings can share a key.
METRICS = (
    ("money", "造价", "资金", "economycomponent/cost/money"),
    ("health", "生命", "", "bodycomponent/health"),
    ("defense", "防御", "", "bodycomponent/defense"),
    ("speed", "最大移动速度", "游戏距离/秒", "movercomponent/speed_max"),
    ("detection", "探测范围", "游戏距离", "detectioncomponent/detection_range"),
    ("remote", "远程探测范围", "游戏距离", "detectioncomponent/remote_detection_range"),
    ("upkeep_money", "资金维护", "资金", "economycomponent/upkeep/money"),
    ("upkeep_oil", "石油维护", "石油", "economycomponent/upkeep/oil"),
    ("upkeep_ammo", "弹药维护", "弹药", "economycomponent/upkeep/ammo"),
    ("population", "占用单位额度", "", "economycomponent/upkeep/unit_limit_consumed"),
    ("capacity", "提供单位额度", "", "economycomponent/production/unit_limit_provided"),
    ("building_slots", "占用建筑额度", "", "economycomponent/upkeep/building_limit_consumed"),
    ("building_capacity", "提供建筑额度", "", "economycomponent/production/building_limit_provided"),
    ("production_money", "资金产出", "资金", "economycomponent/production/money"),
    ("production_oil", "石油产出", "石油", "economycomponent/production/oil"),
    ("production_ammo", "弹药产出", "弹药", "economycomponent/production/ammo"),
    ("experience", "将军经验上限", "经验", "experience_max"),
)

TOPICAL = {
    "nations": "nation", "properties": "property", "regiments": "regiment",
    "organizations": "organization", "game/ability_types_aa.tgi": "ability",
    "game/damage_types.tgi": "damage",
}


def confined(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts or re.search(r"[:\\\x00]", name):
        raise ValueError(f"Unsafe relative path: {name!r}")
    result = root.joinpath(*relative.parts).resolve()
    if not result.is_relative_to(root):
        raise ValueError(f"Path outside its data directory: {name!r}")
    return result


def read_json(root, name):
    return json.loads(confined(root, name).read_text(encoding="utf-8-sig"))


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-") or "record"


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()[:10]


def source_file(location):
    return location.rpartition(":")[0] or location


def node_at(tree, *keys):
    for key in keys:
        tree = tree.get("children", {}).get(key, {})
    return tree


def field_at(tree, path):
    *keys, key = path.split("/")
    return node_at(tree, *keys).get("fields", {}).get(key, {})


def items(tree, *keys):
    return node_at(tree, *keys).get("items", [])


def raw(field):
    value = field.get("raw")
    return "" if value is None else str(value)


def text_value(field):
    value = raw(field).strip().strip('"')
    return "" if value.casefold() in {"", "null"} else value


def ids(field):
    return [value.strip() for value in text_value(field).split(",") if value.strip()]


def number(field):
    value = field.get("value")
    return value if field.get("type") in {"int", "float", "fixed"} and type(value) in {int, float} else None


def walk(tree, parts=()):
    yield parts, tree
    for key, child in tree.get("children", {}).items():
        if child.get("list"):
            declaration = child.get("declaration")
            path = parts + (key,)
            if declaration:
                yield parts + (f"{key}[]",), {
                    "name": child["name"], "source": declaration["source"],
                    "fields": {f["key"].casefold(): f for f in declaration.get("fields", [])},
                }
            for i, item in enumerate(child.get("items", ()), 1):
                yield from walk(item, path[:-1] + (f"{key}[{i}]",))
        else:
            yield from walk(child, parts + (key,))


def flatten(tree):
    return {
        "/".join((*path, key)): value
        for path, node in walk(tree)
        for key, value in node.get("fields", {}).items()
    }


def metric_fields(tree):
    return {key: field_at(tree, path) for key, _, _, path in METRICS}


def member_fields(tree):
    return [field_at(slot, "element_ids") for slot in items(tree, "organizationcomponent", "slot")]


def group_members(fields):
    groups = {}
    for field in fields:
        members = ids(field)
        if not members:
            continue
        if len(members) != 1:
            raise ValueError(f"Expected a single member ID at {field['from']}")
        identifier = members[0]
        groups.setdefault(identifier.casefold(), (identifier, []))[1].append(field)
    return groups.values()


@dataclass
class Record:
    index: dict
    tree: dict
    kind: str
    country: str = ""
    category: str = ""
    page: str = ""
    anchor: str = ""
    name: dict = dataclass_field(default_factory=dict)
    description: dict = dataclass_field(default_factory=dict)
    icon: dict = dataclass_field(default_factory=dict)
    media_refs: dict = dataclass_field(default_factory=dict)
    variant_name: dict = dataclass_field(default_factory=dict)

    @property
    def id(self):
        return self.index["ids"]

    @property
    def source(self):
        return self.tree["source"]

    @property
    def href(self):
        return self.page + (f"#{self.anchor}" if self.anchor else "")

    @property
    def display_name(self):
        return self.variant_name or self.name


def entry_type(row):
    parts = row["file"].split("/")
    if len(parts) < 3 or parts[1].upper() not in COUNTRIES:
        return "", ""
    root, country = parts[0].casefold(), parts[1].upper()
    signature = set(name.casefold() for name in row["chain"])
    node = row["name"].casefold()
    if root == "units" and node == "thing" and "unit" in signature:
        return "unit", country
    if root == "buildings" and node == "thing" and "building" in signature:
        return "building", country
    if root == "generals" and node == "faction" and {"aageneral", "faction"} <= signature:
        return "general", country
    if root in {"units", "generals"} and node == "thing" and "portrait" in signature:
        return "portrait", country
    if root == "buildings" and node == "thing" and "vfx" in signature:
        return "vfx", country
    return "", ""


def category(record):
    if record.kind != "unit":
        return record.kind
    chain = {base.casefold() for base in record.index["chain"]}
    return next((label for base, label in UNIT_BASES if base in chain), "other")


class Sources:
    def __init__(self, unpack):
        self.root = unpack.resolve()
        self.parsed = confined(self.root, "parsed")
        self.web = confined(self.root, "web")
        effective = read_json(self.parsed, "effective-index.json")
        self.index = effective["instances"]
        self.templates = {item["name"].casefold(): item for item in effective["templates"]}
        self.strings = read_json(self.parsed, "localization.json")["strings"]
        self.catalog = {item["file"]: item for item in read_json(self.parsed, "catalog.json")["files"]}
        self.trees = {}

    def node(self, row):
        path = row["effective"]
        if path not in self.trees:
            doc = read_json(self.parsed, path)
            if doc["file"] != row["file"]:
                raise ValueError(f"Effective file points to the wrong source: {path}")
            self.trees[path] = {(n["line"], n.get("ids"), n["name"]): n for n in doc["nodes"]}
        tree = self.trees[path][row["line"], row["ids"], row["name"]]
        if tree["source"] != f'{row["file"]}:{row["line"]}' or tree.get("chain", []) != row["chain"]:
            raise ValueError(f"Effective tree disagrees with index: {tree['source']}")
        return tree

    def check_catalog(self, rows, files):
        documented = set()
        for file in files:
            doc = self.catalog[file]
            definitions = {(n["line"], n["name"], n["base"], n["base_kind"]) for n in doc["top_level"]
                           if not n["is_template"] and n["base"]}
            instances = {(i["line"], i["name"], i["base"], i["base_kind"]) for i in doc["instances"]}
            if definitions != instances:
                raise ValueError(f"Catalog declarations differ from its instances: {file}")
            documented.update((file, i["line"], i["name"], i["ids"], i["base"], i["base_kind"], i["effective"])
                              for i in doc["instances"])
        indexed = {(i["file"], i["line"], i["name"], i["ids"], i["base"], i["base_kind"], i["effective"])
                   for i in rows}
        if indexed != documented:
            raise ValueError(f"Catalog/index mismatch: {list(indexed ^ documented)[:8]}")

    def labeled(self, field):
        value = text_value(field)
        ref = field.get("ref") or (value[1:] if value.startswith("#") else "")
        pair = self.strings.get(ref.casefold(), {}) if ref else {}
        return {
            "ref": ref, "field": field.get("from", ""),
            "zh": pair.get("zh", ""), "en": pair.get("en", ""),
            "zh_from": pair.get("zh_from", ""), "en_from": pair.get("en_from", ""),
            "literal": value if not ref else "",
        }

    def record(self, row, kind, country=""):
        tree = self.node(row)
        if not isinstance(row["ids"], str) or not row["ids"]:
            raise ValueError(f"Missing record ID: {tree['source']}")
        name = self.labeled(field_at(tree, "name"))
        if not any(name[k] for k in ("zh", "en", "literal")) and kind in {"unit", "building", "regiment"}:
            editor_name = self.labeled(field_at(tree, "editor_name"))
            if any(editor_name[k] for k in ("zh", "en", "literal")):
                name = editor_name
        record = Record(row, tree, kind, country, name=name,
                        description=self.labeled(field_at(tree, "description")))
        record.category = category(record)
        return record


class Codex:
    def __init__(self, sources):
        self.sources = sources
        self.entries = []
        self.references = defaultdict(list)
        self.variants = {}
        self.related = defaultdict(dict)
        self.regiments = defaultdict(list)
        self.declared_regiments = defaultdict(list)
        self.slot_conflicts = {}
        self.recruiters = defaultdict(list)
        self.research = defaultdict(list)
        self.by_kind = defaultdict(lambda: defaultdict(list))
        self.exclusions = Counter()
        self.load_records()
        self.index_relations()
        self.index_regiment_names()

    def load_records(self):
        sources = self.sources
        data_dirs = {"units", "buildings", "generals"}
        scope = {
            file for file in sources.catalog
            if (parts := file.casefold().split("/"))[0] in TOPICAL or file.casefold() in TOPICAL
            or (parts[0] in data_dirs and len(parts) >= 3 and parts[1].upper() in COUNTRIES)
            or parts[0] == "specialops"
        }
        rows = [row for row in sources.index if row["file"] in scope]
        sources.check_catalog(rows, scope)
        generals = defaultdict(list)
        for row in rows:
            file = row["file"]
            parts = file.casefold().split("/")
            kind, country = entry_type(row)
            if parts[0] in data_dirs:
                if kind in {"portrait", "vfx"}:
                    record = sources.record(row, kind, country)
                    self.related[kind][record.id.casefold()] = record
                    self.exclusions[kind] += 1
                elif kind == "general":
                    generals[file].append(sources.record(row, kind, country))
                elif kind:
                    record = sources.record(row, kind, country)
                    record.page = f"entries/{country.lower()}-{slug(record.id)}.html"
                    self.entries.append(record)
                else:
                    raise ValueError(f"Unclassified instance in a country directory: {file}:{row['line']}")
                continue
            topical = TOPICAL.get(parts[0]) or TOPICAL.get(file.casefold())
            if parts[0] == "specialops" and row["name"] == "AbilityDefinition" and "AbilityDefinition" in row["chain"]:
                topical = "special"
            if not topical:
                continue
            nation = next((part.upper() for part in parts[1:] if part.upper() in COUNTRIES), "")
            if topical == "nation":
                nation = PurePosixPath(file).stem.upper()
            record = sources.record(row, topical, nation)
            if topical == "property" and field_at(record.tree, "is_technology").get("value") is True:
                record.kind = "technology"
            self.references[record.kind].append(record)

        for file, variants in generals.items():
            identity = {text_value(field_at(v.tree, "portrait_ids")).casefold() for v in variants}
            primary = [v for v in variants if v.id.casefold() == PurePosixPath(file).stem.casefold()]
            if len(primary) != 1 or len(identity) != 1 or not all(identity):
                raise ValueError(f"Cannot group general variants under a single identity: {file}")
            first = primary[0]
            ordered = [first] + sorted((v for v in variants if v is not first), key=lambda v: v.index["line"])
            self.entries.append(first)
            self.variants[first.id] = ordered
            for record in ordered:
                record.page = f"entries/{first.country.lower()}-general-{slug(first.id)}.html"
                record.anchor = f"variant-{slug(record.id)}"

        for kind, records in self.references.items():
            slugs = Counter(slug(rec.id) for rec in records)
            for rec in records:
                tag = slug(rec.id)
                if slugs[tag] > 1:
                    tag += f"-{slug(rec.index['name'])}-{digest(rec.source)}"
                rec.page = f"reference/{kind}-{tag}.html"
            records.sort(key=lambda rec: (title(rec.name, rec.id).casefold(), rec.id.casefold(), rec.source))

        self.entries.sort(key=lambda rec: (list(CATEGORIES).index(rec.category), COUNTRIES.index(rec.country), rec.id.casefold()))
        counts = Counter(rec.kind for rec in self.entries)
        variants_count = sum(map(len, self.variants.values()))
        if counts != {"unit": 240, "building": 80, "general": 20} or variants_count != 24:
            raise ValueError(f"Scope changed: {counts}, Faction instances: {variants_count}")
        paths = [r.page for r in self.entries] + [r.page for group in self.references.values() for r in group]
        if len(paths) != len(set(paths)):
            raise ValueError("Two records would write the same detail page")

    def index_relations(self):
        for entry in self.entries:
            for record in self.variants.get(entry.id, [entry]):
                self.by_kind[record.kind][record.id.casefold()].append(record)
        for group in self.references.values():
            for record in group:
                self.by_kind[record.kind][record.id.casefold()].append(record)
        for regiment in self.references["regiment"]:
            for identifier, fields in group_members(member_fields(regiment.tree)):
                self.regiments[identifier.casefold()].append((regiment, fields))
            if conflict := self.slot_conflict(regiment):
                self.slot_conflicts[regiment.id] = conflict
                for identifier, fields in group_members(conflict["fields"]):
                    self.declared_regiments[identifier.casefold()].append((regiment, fields))
        for record in (*self.entries, *self.references["regiment"]):
            for option in items(record.tree, "recruitcomponent", "recruitactor"):
                field = field_at(option, "actor_ids")
                for identifier in ids(field):
                    self.recruiters[identifier.casefold()].append((record, field))
            for research_item in items(record.tree, "researchcomponent", "researchitem"):
                for property_id in ids(field_at(research_item, "property_ids")):
                    self.research[property_id.casefold()].append((record, research_item))

    def slot_conflict(self, regiment):
        index = regiment.index
        base = index["base"].casefold()
        file = index["file"]
        kept = self.sources.templates[base]
        local = [node for node in self.sources.catalog[file]["top_level"]
                 if node["is_template"] and node["name"].casefold() == base and
                 (file, node["line"]) != (kept["file"], kept["line"])]
        if not local:
            return None
        doc = read_json(self.sources.parsed, str(PurePosixPath("tgi", file).with_suffix(".json")))
        declaration = next(node for node in doc["nodes"] if node["line"] == local[0]["line"])
        fields = [{**field, "from": f'{file}:{field["line"]}'}
                  for component in declaration.get("children", ()) if component["name"].casefold() == "organizationcomponent"
                  for slot in component.get("children", ()) if slot["name"].casefold() == "slot"
                  for field in slot.get("fields", ()) if field["key"].casefold() == "element_ids"]
        if not fields:
            return None
        names = [self.sources.labeled({**field, "from": f'{file}:{field["line"]}'})
                 for field in declaration.get("fields", ()) if field["key"].casefold() in {"name", "editor_name"}]
        return {"name": declaration["name"], "kept": f'{kept["file"]}:{kept["line"]}',
                "declared": f'{file}:{declaration["line"]}', "fields": fields, "names": names}

    def price(self, record):
        """Expose money as a player price only when its context establishes one."""
        field = metric_fields(record.tree)["money"]
        if record.kind == "building":
            return "construction", "建筑造价", field, "源树未提供造价数值"
        if record.kind == "general":
            return "", "", {}, ""
        routes = self.recruiters.get(record.id.casefold(), ())
        kind, label = ("squad", "整队招募价") if record.kind == "regiment" else ("unit", "独立招募价")
        if routes:
            return kind, label, field, "有招募记录，源树未提供价格数值"
        if record.kind == "unit" and (self.regiments.get(record.id.casefold()) or self.declared_regiments.get(record.id.casefold())):
            return kind, label, {}, "未找到独立招募记录，可查所属编制"
        return kind, label, {}, "未找到直接招募记录"

    def regiment_context(self, record):
        routes = self.recruiters.get(record.id.casefold(), ())
        if routes:
            label = "有建筑招募记录" if any(actor.kind == "building" for actor, _ in routes) else "有单位招募记录"
            return label, {}
        editor = self.sources.labeled(field_at(record.tree, "editor_name"))
        english = editor["en"].casefold()
        if "tutorial" in english:
            return "教程变体", editor
        if "unpacked" in english:
            return "展开变体", editor
        return "招募途径未确认", {}

    def index_regiment_names(self):
        squads = self.references["regiment"]
        names = Counter((record.country, record.name["zh"]) for record in squads)
        for record in squads:
            original = record.name["zh"]
            if not original or names[record.country, original] < 2:
                continue
            editor = self.sources.labeled(field_at(record.tree, "editor_name"))
            country = self.nation(record.country).name["zh"]
            qualified = editor["zh"].removeprefix(country).strip()
            if qualified and qualified != original:
                record.variant_name = editor

    def home_regiments(self):
        def order(record):
            price = number(self.price(record)[2])
            return (price is None, price == 0, COUNTRIES.index(record.country),
                    record.id.casefold() != f"regiment_{record.country.lower()}_infantry", record.id.casefold())
        return sorted(self.references["regiment"], key=order)

    def lookup(self, identifier, *kinds):
        key = identifier.casefold()
        return [record for kind in kinds for record in self.by_kind[kind].get(key, ())]

    def nation(self, country):
        records = self.lookup(f"nation_{country}", "nation")
        return records[0] if records else None


def title(pair, fallback="—"):
    return pair.get("zh") or pair.get("en") or pair.get("literal") or fallback
