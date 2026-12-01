"""Read the unpacked catalog and resolve evidence used by the museum."""

from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
import struct


CAMPAIGN = "Campaign/campaign_aa.tgi"
META = "MetaGame/mg_campaigns.tgi"
SPEECH = ("Audio/sounds_speech.tgi", "Audio/sounds_speech_tutorial.tgi")
CAMPAIGN_GROUPS = ("allies", "axis", "tutorial")
VERSION = "1.0.5.0"


def within(root, relative):
    parts = relative.split("/")
    if any(not part or part in {".", ".."} or "\\" in part or ":" in part for part in parts):
        raise ValueError(f"Invalid relative path: {relative!r}")
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Path outside {root.name}: {relative!r}")
    return path


def read_json(root, relative):
    return json.loads(within(root, relative).read_text(encoding="utf-8"))


def slug(value):
    name = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not name:
        raise ValueError(f"No URL name for {value!r}")
    return name


def display_text(value):
    return value.replace(r"\n", "\n").replace(r"\&", "&").replace("\x13", '"').strip()


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get("children", ()))


def fields(node):
    return {field["key"].lower(): field for field in node.get("fields", ())}


def value(field):
    return field.get("value", field["raw"])


def get(node, key, default=None):
    field = fields(node).get(key)
    return default if field is None else value(field)


def cite(file, line=None):
    return f"Data/{file}:{line}" if line is not None else f"Data/{file}"


def resource_path(value):
    if not value.startswith("/") or value.startswith("//"):
        raise ValueError(f"Expected a game-root resource path: {value!r}")
    return value[1:]


def localized_key(field):
    return (field["key"] + ("|" + field["flags"] if "flags" in field else "")).lower()


@dataclass(frozen=True)
class Text:
    zh: str = ""
    en: str = ""
    key: str = ""
    refs: tuple = ()
    alternate: str = ""

    @property
    def primary(self):
        return self.zh or self.en

    @property
    def secondary(self):
        return self.en if self.zh and self.en != self.zh else ""


class Source:
    def __init__(self, unpack):
        self.parsed = within(unpack, "parsed")
        self.web = within(unpack, "web")
        self.catalog = {
            row["file"].lower(): row for row in read_json(self.parsed, "catalog.json")["files"]
        }
        self.strings = read_json(self.parsed, "localization.json")["strings"]
        self.maps = {
            row["map"].lower(): row for row in read_json(self.parsed, "maps.json")["maps"]
        }
        self.assets = {
            (row["source"].lower(), row.get("variant")): row
            for row in read_json(self.web, "assets.json")["assets"]
        }

    def tgi(self, file, directory="tgi"):
        name = self.catalog[file.lower()]["file"]
        doc = read_json(self.parsed, f"{directory}/{PurePosixPath(name).with_suffix('.json')}")
        if doc["file"] != name:
            raise ValueError(f"Catalog and parser disagree on {name}")
        return doc["nodes"]

    def global_text(self, key):
        row = self.strings.get(key.lower(), {})
        refs = tuple(
            prefix + row[side + "_from"]
            for side, prefix in (("en", "Data/"), ("zh", "汉化补丁/"))
            if row.get(side) and row.get(side + "_from")
        )
        return Text(display_text(row.get("zh") or ""), display_text(row.get("en") or ""), key, refs)

    def text(self, node, key):
        field = fields(node).get(key)
        if field is None:
            return Text()
        if ref := field.get("ref"):
            return self.global_text(ref)
        return Text(en=display_text(str(value(field))))

    def art(self, referenced, directory):
        # The stock branch without a resolution substitution is the fallback.
        ref = referenced.replace("%s/", "")
        return self.assets.get((f"Data/{directory}/{ref}".lower(), None))

    def chunk(self, mapfile, name):
        return within(self.parsed, f"maps/{mapfile}/{name}.bin").read_bytes()

    def map_words(self, row):
        file = row["settings"]["file"]
        sibling = {
            localized_key(field): field
            for node in row["settings"]["nodes"] if node.get("language", "").lower() == "default"
            for field in node.get("fields", ())
        }
        raw = {key.lower(): text for key, text in row["strings"]["entries"].items()}
        result = {}
        for key in raw.keys() | sibling.keys():
            locations = []
            embedded = display_text(raw[key]) if key in raw else ""
            companion = display_text(str(value(sibling[key]))) if key in sibling else ""
            if key in raw:
                locations.append(f"{cite(row['map'])} · MAPSTRINGS / {key}")
            if key in sibling:
                locations.append(cite(file, sibling[key]["line"]))
            result[key] = Text(
                en=embedded or companion, key=key, refs=tuple(locations),
                alternate=companion if embedded and companion and embedded != companion else "",
            )
        return result


class BlockReader:
    def __init__(self, data, offset):
        self.data = data
        self.offset = offset

    def number(self, fmt):
        (result,) = struct.unpack_from(fmt, self.data, self.offset)
        self.offset += struct.calcsize(fmt)
        return result

    def string(self):
        size = self.number("<H") * 2
        start = self.offset
        self.offset += size
        if self.offset > len(self.data):
            raise ValueError("Truncated UTF-16 field")
        return self.data[start:self.offset].decode("utf-16-le")


def framed(value):
    data = value.encode("utf-16-le")
    return struct.pack("<H", len(data) // 2) + data


def trigger_values(block, field_kind):
    labels = framed("ma_" + field_kind) + framed("mi_" + field_kind) + b"\x01"
    for match in re.finditer(re.escape(labels), block, re.IGNORECASE):
        reader = BlockReader(block, match.end())
        yield reader.string(), match.end() + 2


SLOT_ID = re.compile(
    rb"(?:" + "kingdom_".encode("utf-16-le") + rb"|" + "independent_".encode("utf-16-le")
    + rb")(?:[0-9]\x00)+",
    re.IGNORECASE,
)


def map_slots(block):
    """Read verified prefixes of the duplicated WorldParameters kingdom tables."""
    candidates = []
    for match in SLOT_ID.finditer(block):
        offset = match.start() - 2
        if offset < 4:
            continue
        reader = BlockReader(block, offset)
        try:
            key = reader.string()
            if key.lower() != match.group().decode("utf-16-le").lower():
                continue
            independent = reader.number("<B")
            nation = reader.string()
            general = reader.string()
            reader.string()  # Color ID
            reader.string()  # Handicap ID
            if reader.string().lower() != key.lower():
                continue
            reader.string()  # Localized string fallback
            reader.string()  # Strategic AI ID
            required = reader.number("<B")
            playable = reader.number("<B")
            team = reader.string()
        except (struct.error, ValueError):
            continue
        if (
            {independent, required, playable} <= {0, 1}
            and bool(independent) == key.lower().startswith("independent_")
            and (not nation or nation.lower().startswith("nation_"))
            and (not team or re.fullmatch(r"team_\d+", team, re.IGNORECASE))
        ):
            candidates.append({
                "offset": offset, "key": key.lower(), "nation": nation, "general": general,
                "team": team.lower(), "independent": bool(independent), "playable": bool(playable),
            })
    if not candidates:
        return None
    (declared,) = struct.unpack_from("<I", block, candidates[0]["offset"] - 4)
    if not declared or len(candidates) != declared * 2:
        return None
    first, second = candidates[:declared], candidates[declared:]
    (repeated,) = struct.unpack_from("<I", block, second[0]["offset"] - 4)
    if (
        declared != repeated
        or len({slot["key"] for slot in first}) != declared
        or [slot["key"] for slot in first] != [slot["key"] for slot in second]
    ):
        return None
    return first


def speech_catalog(source):
    tracks = {}
    for file in SPEECH:
        for node in source.tgi(file):
            if node["name"].lower() != "audio":
                continue
            key = get(node, "ids")
            ref = "Speech/Audio/" + get(node, "files")
            audio = source.assets.get((ref.lower(), None))
            subtitles = [
                (get(child, "ldf_speaker"), source.text(child, "text"))
                for child in node.get("children", ()) if child["name"].lower() == "subtitle"
            ]
            tracks[key.lower()] = {
                "id": key, "asset": audio, "title": source.text(node, "name"),
                "ref": cite(file, node["line"]), "subtitles": subtitles, "media_ref": ref,
            }
    return tracks


def roster_catalog(source):
    nations = {}
    generals = {}
    for name, row in source.catalog.items():
        if name.startswith("nations/"):
            for node in source.tgi(row["file"]):
                if node["name"].lower() == "nation":
                    nations[get(node, "ids").lower()] = (
                        source.text(node, "name"), cite(row["file"], node["line"]),
                    )
        elif name.startswith("generals/") and row["instances"]:
            for node in source.tgi(row["file"]):
                if node["name"].lower() == "faction" and get(node, "ids"):
                    generals[get(node, "ids").lower()] = (
                        source.text(node, "name"), cite(row["file"], node["line"]),
                    )
    return nations, generals


def map_record(source, row, folder, speech):
    mapfile = row["map"]
    words = source.map_words(row)
    height = row["height_map"]
    slugged = slug(PurePosixPath(mapfile).stem)
    images = {}
    for variant, path in row["images"].items():
        asset = source.assets[(f"Data/{mapfile}".lower(), variant)]
        if asset["path"] != path:
            raise ValueError(f"Map image sources disagree on {mapfile} / {variant}")
        images[variant] = asset

    triggers = source.chunk(mapfile, "TRIGGERS")
    refs = {}
    for track, offset in trigger_values(triggers, "speech"):
        if track:
            refs.setdefault(track.lower(), offset)
    track_records = [
        {**speech[track], "offset": offset}
        for track, offset in refs.items() if track in speech and speech[track]["asset"]
    ]
    slots = map_slots(source.chunk(mapfile, "MAP_HEADER"))
    return {
        "id": slugged, "url": f"{folder}/{slugged}.html", "type": folder,
        "map": mapfile, "sibling": row["settings"]["file"],
        "title": words.get("map_name", words.get("name", Text())),
        "words": words, "height": height, "assets": images, "slots": slots,
        "tracks": track_records,
        "speech_gaps": [(key, offset) for key, offset in refs.items() if key not in speech or not speech[key]["asset"]],
        "film_refs": [
            (ref, offset) for ref, offset in trigger_values(triggers, "string")
            if ref.startswith("/") and ref.lower().endswith(".bik")
        ],
        "refs": [cite(mapfile), cite(row["settings"]["file"])],
    }


def video_record(asset, title, category, refs):
    item_id = slug(PurePosixPath(asset["source"]).stem)
    return {
        "id": item_id, "url": f"films/{item_id}.html", "type": "films",
        "title": title, "category": category, "asset": asset, "refs": [*refs, asset["source"]],
    }


def campaign_records(source, speech):
    groups = {}
    for campaign in source.tgi(CAMPAIGN):
        group_id = get(campaign, "ids").removeprefix("campaign_aa_")
        group = {"id": group_id, "title": source.text(campaign, "name"), "items": [],
                 "ref": cite(CAMPAIGN, campaign["line"])}
        groups[group_id] = group
        playable = 0
        nodes = [node for node in campaign["children"] if node["name"].lower() == "mission"]
        for position, node in enumerate(nodes, 1):
            kind = get(node, "mission_type")
            title = source.text(node, "name")
            ref = cite(CAMPAIGN, node["line"])
            if kind == "CINEMATIC":
                path = resource_path(get(node, "cinematic"))
                asset = source.assets[(f"Video/{path}".lower(), None)]
                item = video_record(asset, title, "campaign", [ref])
            elif kind == "PLAYABLE":
                playable += 1
                map_path = resource_path(get(node, "map"))
                item = map_record(source, source.maps[map_path.lower()], "missions", speech)
                item["map_title"] = item["title"]
                item["title"] = title if title.primary else item["map_title"]
                item["art"] = {
                    side: source.art(get(node, f"loading_texture_{side}"), "Campaign")
                    if get(node, f"loading_texture_{side}") else None
                    for side in ("left", "right")
                }
                item["debrief"] = {
                    gate: source.text(node, f"debriefing_{gate}") for gate in ("success", "failure")
                }
                item["films"] = [
                    (resource, cite(CAMPAIGN, fields(node)[key]["line"]))
                    for key in ("cinematic_intro", "cinematic_outro")
                    if (resource := get(node, key)) and resource.lower() != "null"
                ]
                item["ordinal"] = playable
                item["refs"].insert(0, ref)
            else:
                raise ValueError(f"Unexpected mission type {kind!r} at {ref}")
            item["sequence"] = position
            item["group"] = group_id
            group["items"].append(item)
    return [groups[key] for key in CAMPAIGN_GROUPS]


def film_records(source, campaign_films, nations):
    intro_file = "AVars_version.tgi"
    (variables,) = source.tgi(intro_file)
    if get(variables, "version") != VERSION:
        raise ValueError("Unexpected game version")
    intro_fields = [
        (int(key.removeprefix("introvideo")), field) for key, field in fields(variables).items()
        if re.fullmatch(r"introvideo\d+", key)
    ]
    intro = []
    for _, field in sorted(intro_fields):
        asset = source.assets[(f"Video/{resource_path(value(field))}".lower(), None)]
        title = Text(en=PurePosixPath(asset["source"]).stem)
        intro.append(video_record(asset, title, "intro", [cite(intro_file, field["line"])]))
    if {item["asset"]["source"].lower() for item in intro} != {
        name for name, _ in source.assets if name.startswith("video/video/intro/") and name.endswith(".bik")
    }:
        raise ValueError("Intro order and Video.rwd do not cover the same films")
    menu = []
    file = "UI/Menus/menu_background.tgi"
    for node in walk(source.tgi(file)):
        path = get(node, "video_resource", "")
        if node["name"].lower() != "videoresource" or not path.lower().endswith("intromovie.bik"):
            continue
        asset = source.assets[(f"Video/{resource_path(path)}".lower(), None)]
        country = asset["source"].rsplit("/", 1)[-1][:3].lower()
        name, nation_file = nations[f"nation_{country}"]
        menu.append(video_record(asset, name, "menu", [cite(file, node["line"]), nation_file]))
    return [*campaign_films, *intro, *menu]


def random_records(source):
    records = []
    for name, row in sorted(source.catalog.items()):
        if not re.fullmatch(r"randommap/rmc_[^/]+\.tgi", name):
            continue
        file = row["file"]
        (node,) = [node for node in source.tgi(file) if node["name"].lower() == "rmc"]
        (effective,) = source.tgi(file, "effective-instances")
        spec = effective["fields"]
        sizes = [
            {**{key: value(field) for key, field in entry["fields"].items()}, "ref": cite(entry["source"])}
            for entry in effective["children"]["mapsize"]["items"]
        ]
        biome_id = get(node, "biome")
        terrain_file = source.catalog.get(f"terrain/{biome_id}.tgi")
        biome = Text()
        refs = [cite(file, node["line"])]
        if terrain_file:
            for candidate in source.tgi(terrain_file["file"]):
                if candidate["name"].lower() == "biome" and get(candidate, "ids", "").lower() == biome_id.lower():
                    biome = source.text(candidate, "name")
                    refs.append(cite(terrain_file["file"], candidate["line"]))
        item_id = slug(get(node, "ids"))
        records.append({
            "id": item_id, "url": f"random-maps/{item_id}.html", "type": "random-maps",
            "title": source.text(node, "name"), "description": source.text(node, "description"),
            "biome": biome, "biome_id": biome_id, "ref_size": value(spec["reference_size"]),
            "sizes": sizes, "template": node["template"],
            "groups": Counter(child["name"] for child in node.get("children", ())),
            "refs": [*refs, cite(spec["reference_size"]["from"]), *(size["ref"] for size in sizes)],
        })
    return records


def meta_records(source):
    map_file = "MetaGame/mg_map.tgi"
    table_file = "MetaGame/mg_maptable.tgi"
    (world,) = [node for node in source.tgi(map_file) if get(node, "ids") == "worldmap" and not node.get("template_definition")]
    (table,) = [node for node in source.tgi(table_file) if get(node, "ids") == "worldmaptable"]
    templates = {node["name"].lower(): node for node in source.tgi(map_file) if node.get("template_definition")}
    territories = {}
    kinds = Counter()
    for child in world["children"]:
        if child["name"].lower() != "territory":
            continue
        template = templates[child["template"].lower()]
        key = get(template, "ids")
        territories[key.lower()] = (source.text(template, "name"), cite(map_file, template["line"]))
        kinds[template["template"]] += 1
    nodes = source.tgi(META)
    kingdoms = {node["name"].lower(): node for node in nodes if node.get("template_definition")}
    records = []
    for node in nodes:
        if node["name"].lower() != "dynamiccampaign":
            continue
        if get(node, "map_ids") != get(world, "ids") or get(node, "map_table_ids") != get(table, "ids"):
            raise ValueError("A DynamicCampaign references a different world")
        sides = []
        for child in node["children"]:
            if child["name"].lower() != "kingdom":
                continue
            template = kingdoms[child["template"].lower()]
            side_id = get(template, "ids")
            capital_id = get(template, "capital_ids")
            capital, ref = territories.get(capital_id.lower(), (Text(), cite(map_file)))
            objectives = [
                get(objective, "capital_captures") for objective in template.get("children", ())
                if objective["name"].lower() == "objective"
            ]
            sides.append({
                "id": side_id, "title": source.text(template, "name"), "ai": get(child, "mgai_ids"),
                "capital_id": capital_id, "capital": capital, "capital_ref": ref,
                "objectives": [objective for objective in objectives if objective is not None],
                "regions": sum(c["name"].lower() == "territory" for c in template.get("children", ())),
                "ref": cite(META, template["line"]), "ai_ref": cite(META, child["line"]),
            })
        item_id = slug(get(node, "ids"))
        records.append({
            "id": item_id, "url": f"meta/{item_id}.html", "type": "meta",
            "title": source.text(node, "name"), "description": source.text(node, "description"),
            "default": get(node, "default_kingdom"), "sides": sides,
            "world": get(node, "map_ids"), "table": get(node, "map_table_ids"),
            "intro": get(node, "cinematic_intro"), "art": source.art(get(node, "choose_background_texture"), "MetaGame"),
            "refs": [cite(META, node["line"]), cite(map_file, world["line"]), cite(table_file, table["line"])],
        })
    return records, {
        "territories": kinds, "name": source.text(table, "name"), "props": len(table["children"]),
        "refs": [cite(META), cite(map_file, world["line"]), cite(table_file, table["line"])],
    }


def load_site(source):
    speech = speech_catalog(source)
    nations, generals = roster_catalog(source)
    groups = campaign_records(source, speech)
    nodes = [item for group in groups for item in group["items"]]
    missions = [item for item in nodes if item["type"] == "missions"]
    narrative = [item for item in nodes if item["type"] == "films"]
    fixed = [
        map_record(source, row, "skirmish", speech)
        for name, row in sorted(source.maps.items())
        if re.fullmatch(r"maps/[^/]+\.rmp", name)
    ]
    for item in fixed:
        item["format"] = re.match(r"^Maps/\((\d+v\d+)\)", item["map"], re.IGNORECASE)[1]
    paths = {item["map"].lower() for item in missions + fixed}
    indexed = {
        str(PurePosixPath(name).with_suffix(".rmp")) for name in source.catalog
        if re.fullmatch(r"maps/(campaign/)?[^/]+\.tgi", name)
    }
    if len(paths) != len(missions) + len(fixed) or paths != indexed:
        raise ValueError("Campaign, map index and TGI catalog do not cover the same maps")
    films = film_records(source, narrative, nations)
    asset_to_film = {film["asset"]["source"].lower(): film for film in films}
    for item in missions:
        refs = item["films"] + [
            (path, f"{cite(item['map'])} · TRIGGERS @ 0x{offset:x}") for path, offset in item["film_refs"]
        ]
        item["films"] = [
            (path, ref, asset_to_film.get(f"Video/{resource_path(path)}".lower()))
            for path, ref in refs
        ]
    meta, world = meta_records(source)
    return {
        "groups": groups, "missions": missions, "skirmish": fixed, "films": films,
        "random": random_records(source), "meta": meta, "world": world,
        "nations": nations, "generals": generals,
    }
