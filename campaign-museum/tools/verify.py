"""Check the generated site and replay a deterministic sample against game sources."""

import argparse
from collections import Counter
from functools import lru_cache
from html import escape
from html.parser import HTMLParser
import json
from math import isqrt
from os.path import abspath
from pathlib import Path, PurePosixPath
import random
import re
import struct
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zlib

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import CAMPAIGN, META, VERSION, Source, display_text, fields, load_site, slug, walk, within


SITE = Path(__file__).resolve().parents[1]
SEED = 20261201
WEB_MEDIA = {".jpg", ".webp", ".mp3", ".mp4"}
TEXT_FILES = {".html", ".css", ".js", ".cjs", ".md", ".py"}
FIELD = re.compile(r'^\s*(?:[a-zA-Z]+\s+)?([^\s=]+)\s*=\s*("[^"]*"|[^;]*)')
GROUP_HEADER = re.compile(r"^\s*\[Campaign\b", re.IGNORECASE)
MISSION_HEADER = re.compile(r"^\s*\[Mission\]", re.IGNORECASE)


class Verify:
    def __init__(self):
        self.errors = []

    def check(self, test, problem):
        if not test:
            self.errors.append(problem)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.text = text
        self.ids = []
        self.tags = []
        self.timeline = {}
        self.timeline_group = None
        self.cards = {}
        self.card_group = None
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        self.tags.append((tag, attrs))
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "li" and "data-item" in attrs:
            self.timeline_group = attrs["data-kind"]
        if self.timeline_group and tag == "a":
            self.timeline.setdefault(self.timeline_group, []).append(attrs["href"])
            self.timeline_group = None
        if tag == "article" and "data-item" in attrs:
            self.card_group = attrs["data-kind"]
        if self.card_group and tag == "a":
            self.cards.setdefault(self.card_group, []).append(attrs["href"])
            self.card_group = None


def load_pages(files, verify):
    pages = {}
    asset_sizes = {}
    allowed = WEB_MEDIA | TEXT_FILES
    for name, path in files.items():
        verify.check(path.stat().st_size <= 15_000_000, f"File over 15 MB: {name}")
        verify.check(path.suffix in allowed, f"Unexpected file format: {name}")
        if path.suffix in TEXT_FILES:
            text = path.read_text(encoding="utf-8")
            leak = re.search(r"[A-Za-z]:[/\\](?:Users|Documents and Settings)[/\\]", text, re.IGNORECASE)
            verify.check(not leak, f"Personal path in {name}")
            if path.suffix == ".html":
                pages[name] = Page(text)
        if path.suffix in {".jpg", ".webp"}:
            with Image.open(path) as image:
                asset_sizes[name] = image.size
                image.load()
    return pages, asset_sizes


def local_target(page, url):
    parts = urlsplit(url)
    path = unquote(parts.path)
    if parts.scheme or parts.netloc or "\\" in path or path.startswith("/"):
        raise ValueError("expected a relative URL")
    target = (SITE / page).parent / path if path else SITE / page
    canonical = Path(abspath(target))
    if not canonical.is_relative_to(SITE) or not canonical.resolve().is_relative_to(SITE):
        raise ValueError("link leaves the site")
    return canonical.relative_to(SITE).as_posix(), unquote(parts.fragment)


def verify_markup(files, pages, image_sizes, verify):
    touched = set()
    routes = {}
    records = {}
    refs = 0
    for page, doc in pages.items():
        routes[page] = set()
        verify.check(len(doc.ids) == len(set(doc.ids)), f"Duplicate HTML ID: {page}")
        verify.check(sum(tag == "h1" for tag, _ in doc.tags) == 1, f"Expected one H1: {page}")
        verify.check("sources" in doc.ids and VERSION in doc.text, f"No source/version section: {page}")
        verify.check(any(tag == "meta" and attrs.get("name") == "viewport" for tag, attrs in doc.tags),
                     f"No responsive viewport: {page}")
        for tag, attrs in doc.tags:
            if tag == "main" and "data-record" in attrs:
                kind, ident = attrs["data-type"], attrs["data-record"]
                verify.check((kind, ident) not in records, f"Duplicate record: {kind}/{ident}")
                records[kind, ident] = page
            for attr in ("for", "aria-controls", "aria-labelledby"):
                for ident in attrs.get(attr, "").split():
                    verify.check(ident in doc.ids, f"Dangling {attr} {ident}: {page}")
            for attr in ("href", "src", "poster"):
                if attr not in attrs:
                    continue
                refs += 1
                try:
                    target, fragment = local_target(page, attrs[attr])
                except (TypeError, ValueError):
                    verify.errors.append(f"Non-relative {attr} {attrs[attr]!r}: {page}")
                    continue
                verify.check(target in files, f"Missing or mis-cased {attr} {target}: {page}")
                if fragment:
                    verify.check(target in pages and fragment in pages[target].ids, f"Missing anchor {target}#{fragment}: {page}")
                if tag == "a" and target in pages:
                    routes[page].add(target)
                if tag == "img" and attr == "src":
                    dimensions = (int(attrs.get("width", 0)), int(attrs.get("height", 0)))
                    verify.check(image_sizes.get(target) == dimensions, f"Image size mismatch: {page} -> {target}")
                touched.add(target)
            if tag == "img":
                verify.check(attrs.get("loading") == "lazy" and "alt" in attrs, f"Image attributes: {page}")
            if tag in {"audio", "video"}:
                valid = attrs.get("preload") == "none" and {"controls", "src"} <= attrs.keys() and "autoplay" not in attrs
                verify.check(valid and (tag != "video" or "poster" in attrs), f"Media controls or poster: {page}")
    visited = set()
    todo = ["index.html"]
    while todo:
        page = todo.pop()
        if page not in visited:
            visited.add(page)
            todo.extend(routes[page] - visited)
    verify.check(visited == set(pages), f"Pages unreachable from index: {sorted(set(pages) - visited)}")
    unreferenced = {name for name, path in files.items() if path.suffix in WEB_MEDIA} - touched
    verify.check(not unreferenced, f"Unused assets: {sorted(unreferenced)}")
    return records, refs


def read_tgi(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if data[:80].count(b"\x00") > 8:
        return data.decode("utf-16-le")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


@lru_cache(maxsize=None)
def lines(root, file):
    return read_tgi(within(root, file).read_bytes()).splitlines()


def fields_from_lines(rows):
    entries = {}
    for line in rows:
        if match := FIELD.match(line):
            name, raw = match.groups()
            entries[name.lower()] = raw.strip().removeprefix('"').removesuffix('"')
    return entries


def raw_story(raw):
    groups = {}
    group = ""
    current = None
    for line in lines(raw, CAMPAIGN):
        if GROUP_HEADER.match(line):
            current = None
        elif MISSION_HEADER.match(line):
            current = {}
            groups[group].append(current)
        elif attrs := fields_from_lines([line]):
            if current is not None:
                current.update(attrs)
            elif "ids" in attrs:
                group = attrs["ids"].removeprefix("campaign_aa_")
                groups[group] = []
    result = {}
    for group, records in groups.items():
        result[group] = []
        for node in records:
            film = node["mission_type"] == "CINEMATIC"
            target = node["cinematic"] if film else node["map"]
            folder = "films" if film else "missions"
            result[group].append(f"{folder}/{slug(PurePosixPath(target).stem)}.html")
    return result


def verify_indices(raw, site, pages, records, verify):
    expected = {
        (item["type"], item["id"]): item["url"]
        for key in ("missions", "skirmish", "random", "films", "meta") for item in site[key]
    }
    verify.check(records == expected, "Site pages disagree with the parsed catalog")
    raw_maps = {
        path.relative_to(raw).as_posix().lower()
        for item in ("Maps", "Maps/Campaign") for path in within(raw, item).glob("*")
        if path.is_file() and path.suffix.lower() == ".rmp"
    }
    verify.check(raw_maps == {item["map"].lower() for item in site["missions"] + site["skirmish"]}, "RMP entry set")
    story = raw_story(raw)
    verify.check(pages["index.html"].timeline == story, "Home timeline differs from the original mission order")
    version_rows = fields_from_lines(lines(raw, "AVars_version.tgi"))
    intro_keys = [key for key in version_rows if re.fullmatch(r"introvideo\d+", key)]
    intros = [version_rows[key] for key in sorted(intro_keys, key=lambda key: int(key.removeprefix("introvideo")))]
    menu = [match[1].strip() for line in lines(raw, "UI/Menus/menu_background.tgi")
            if (match := re.match(r"\s*video_resource\s*=\s*(/Video/MainMenu/\w+IntroMovie\.bik)", line, re.IGNORECASE))]
    film_lists = {
        "campaign": [f"../{entry}" for group in ("allies", "axis", "tutorial") for entry in story[group] if entry.startswith("films/")],
        "intro": [f"../films/{slug(PurePosixPath(entry).stem)}.html" for entry in intros],
        "menu": [f"../films/{slug(PurePosixPath(entry).stem)}.html" for entry in menu],
    }
    verify.check(version_rows["version"] == VERSION and pages["films/index.html"].cards == film_lists,
                 "Version or video order differs from the original TGI")
    index_text = within(SITE, "data/catalog.js").read_text(encoding="utf-8").strip()
    prefix = "window.museumCatalog = "
    if not index_text.startswith(prefix) or not index_text.endswith(";"):
        raise ValueError("Invalid offline catalog wrapper")
    catalog = json.loads(index_text[len(prefix):-1])
    verify.check(catalog["version"] == VERSION, "Offline catalog version")
    by_url = {row["url"]: row for row in catalog["maps"]}
    maps = site["missions"] + site["skirmish"]
    verify.check(len(by_url) == len(maps) == len(catalog["maps"]), "Offline catalog map count")
    stats = {
        "playable": len(site["missions"]), "maps": len(maps), "films": len(site["films"]),
        "speech": len({track["asset"]["source"] for item in maps for track in item["tracks"]}),
    }
    for key, count in stats.items():
        marker = re.search(rf'<div data-count="{key}"><dt>[^<]+</dt><dd><strong>(\d+)</strong>', pages["index.html"].text)
        verify.check(marker and int(marker[1]) == count, f"Home count {key}")
    for item in maps:
        url = item["url"]
        row = by_url.get(url, {})
        slots = item["slots"]
        players = sum(not slot["independent"] and slot["playable"] for slot in slots) if slots is not None else None
        check_grid = row.get("grid") == [item["height"]["side"]] * 2
        verify.check(check_grid and row.get("worldSize") == item["height"]["world_size"], f"Comparison grid: {url}")
        verify.check(row.get("players") == players and row.get("kingdoms") == (len(slots) if slots is not None else None), f"Comparison roster: {url}")
        verify.check(row.get("id") == item["id"] and row.get("title") == item["title"].primary, f"Comparison title / id: {url}")
        verify.check(row.get("thumbnail") == f'assets/maps/{item["id"]}-terrain.webp', f"Comparison thumbnail: {url}")
        found = [attrs["data-track"] for _, attrs in pages[url].tags if "data-track" in attrs]
        verify.check(found == [track["id"].lower() for track in item["tracks"]], f"Voice track coverage: {url}")
    return stats, story


def match_literal(raw, patch, text, page, verify):
    for location in text.refs:
        if "/Localization/" not in location:
            continue
        root = patch if location.startswith("汉化补丁/") else raw
        file, offset = location.split("/", 1)[1].rsplit(":", 1)
        row = lines(root, file)[int(offset) - 1]
        value = fields_from_lines([row]).get(text.key.lower())
        expected = text.zh if root == patch else text.en
        verify.check(value is not None and display_text(value) == expected, f"Localized source mismatch: {location} / {text.key}")
        verify.check(not expected or escape(expected) in page.text, f"Localized value missing in page: {location}")


def check_section(raw, source, reference, keys, verify):
    file, offset = reference.removeprefix("Data/").rsplit(":", 1)
    lineno = int(offset)
    (parsed,) = [node for node in walk(source.tgi(file)) if node["line"] == lineno]
    original = lines(raw, file)
    verify.check(original[lineno - 1].strip().rstrip("]").lower() == parsed["header"].strip().rstrip("]").lower(),
                 f"TGI section differs at {reference}")
    selected = fields(parsed)
    result = {}
    for key in keys:
        if key in selected:
            field = selected[key]
            value = fields_from_lines([original[field["line"] - 1]]).get(key)
            expected = field["raw"].strip().removeprefix('"').removesuffix('"')
            verify.check(value == expected, f"TGI {key} differs at {file}:{field['line']}")
            result[key] = value
    return result


def map_chunks(raw, mapfile, wanted):
    data = within(raw, mapfile).read_bytes()
    magic, version, count = struct.unpack_from("<4sII", data)
    if (magic, version) != (b"TGCK", 2):
        raise ValueError(f"Unexpected RMP container: {mapfile}")
    result = {}
    for name, start, size, _, _ in struct.iter_unpack("<64sQQQQ", data[-count * 96:]):
        key = name.decode("utf-16-le").rstrip("\x00")
        if key in wanted:
            body = data[start:start + size]
            result[key] = zlib.decompress(body) if body.startswith(b"\x78\x9c") else body
    if result.keys() != set(wanted):
        raise ValueError(f"Missing RMP blocks: {mapfile}")
    return result


def map_sample(raw, patch, source, item, page, verify):
    if item["type"] == "missions":
        keys = ("name", "map", "mission_type", "loading_texture_left", "loading_texture_right")
        parsed = check_section(raw, source, item["refs"][0], keys, verify)
        verify.check(parsed["mission_type"] == "PLAYABLE" and parsed["map"].lstrip("/").lower() == item["map"].lower(),
                     f"Original playable map: {item['id']}")
    for text in (item["title"], *item.get("debrief", {}).values()):
        match_literal(raw, patch, text, page, verify)
    chunks = map_chunks(raw, item["map"], ("HEIGHT_MAP", "MAPSTRINGS", "MAP_HEADER", "TRIGGERS"))
    for name, data in chunks.items():
        verify.check(data == source.chunk(item["map"], name), f"Unpacked block {item['map']} / {name}")
    scale = struct.unpack_from("<f", chunks["HEIGHT_MAP"], 12)[0]
    side = isqrt(struct.unpack_from("<I", chunks["HEIGHT_MAP"], 20)[0])
    verify.check(side == item["height"]["side"] and scale * side == item["height"]["world_size"], f"Original map size: {item['id']}")
    embedded = fields_from_lines(read_tgi(chunks["MAPSTRINGS"]).splitlines())
    companion = fields_from_lines(lines(raw, item["sibling"]))
    keys = [key for key in embedded.keys() | companion.keys() if key == "map_description" or re.fullmatch(r"objective_\d+", key)]
    for key in keys:
        primary = display_text(embedded.get(key, "") or companion[key])
        verify.check(primary == item["words"][key].en and escape(primary) in page.text, f"Original text: {item['id']} / {key}")
    slots = item["slots"]
    total = None
    players = None
    if slots:
        total = struct.unpack_from("<I", chunks["MAP_HEADER"], slots[0]["offset"] - 4)[0]
        players = sum(slot["playable"] and not slot["independent"] for slot in slots)
        verify.check(total == len(slots), f"MAP_HEADER count: {item['id']}")
        for key, expected in (("grid", f"{side} × {side}"), ("world", f"{side * scale:g}"), ("players", players), ("kingdoms", total)):
            verify.check(f'data-stat="{key}">{expected}</dd>' in page.text, f"Rendered {key}: {item['id']}")
    for track in item["tracks"]:
        offset = track["offset"]
        block = chunks["TRIGGERS"]
        length = struct.unpack_from("<H", block, offset - 2)[0]
        raw_id = block[offset:offset + length * 2].decode("utf-16-le")
        verify.check(raw_id.lower() == track["id"].lower(), f"RMP speech ID: {item['id']} / {track['id']}")
        original = check_section(raw, source, track["ref"], ("ids", "files", "name"), verify)
        verify.check(original["ids"].lower() == track["id"].lower()
                     and f'Speech/Audio/{original["files"]}'.lower() == track["asset"]["source"].lower(),
                     f"Original audio record: {track['id']}")
        for _, transcript in track["subtitles"]:
            match_literal(raw, patch, transcript, page, verify)
    return {"id": item["id"], "ref": " / ".join(item["refs"]), "grid": side,
            "slots": players, "kingdoms": total, "objectives": sum(key.startswith("objective_") for key in keys),
            "voices": len(item["tracks"])}


def replay_sample(raw, patch, source, site, pages, verify):
    rng = random.Random(SEED)
    by_track = {group: [item for item in site["missions"] if item["group"] == group] for group in ("allies", "axis", "tutorial")}
    sample_maps = (
        rng.sample(by_track["allies"], 2) + rng.sample(by_track["axis"], 1)
        + rng.sample(by_track["tutorial"], 1) + rng.sample(site["skirmish"], 2)
    )
    audited = [map_sample(raw, patch, source, item, pages[item["url"]], verify) for item in sample_maps]
    for item in rng.sample(site["random"], 2):
        raw_values = check_section(raw, source, item["refs"][0], ("ids", "name", "description", "biome"), verify)
        verify.check(raw_values["biome"] == item["biome_id"], f"Original biome: {item['id']}")
        for size in item["sizes"]:
            keys = ("width", "height", "recommended_kingdoms_min", "recommended_kingdoms_max")
            originals = check_section(raw, source, size["ref"], keys, verify)
            verify.check(all(int(originals[key]) == size[key] for key in keys), f"Original map-size row: {item['id']}")
        for text in (item["title"], item["description"], item["biome"]):
            match_literal(raw, patch, text, pages[item["url"]], verify)
        audited.append({"id": item["id"], "ref": item["refs"][0], "biome": item["biome_id"], "sizes": len(item["sizes"]),
                        "size_refs": [size["ref"] for size in item["sizes"]]})
    item = rng.choice([film for film in site["films"] if film["category"] == "campaign"])
    raw_values = check_section(raw, source, item["refs"][0], ("name", "mission_type", "cinematic"), verify)
    verify.check(raw_values["mission_type"] == "CINEMATIC"
                 and f'Video{raw_values["cinematic"]}'.lower() == item["asset"]["source"].lower(), f"Original film: {item['id']}")
    match_literal(raw, patch, item["title"], pages[item["url"]], verify)
    audited.append({"id": item["id"], "ref": item["refs"][0], "sequence": item["sequence"], "video": item["asset"]["source"]})
    item = rng.choice(site["meta"])
    keys = ("ids", "name", "description", "default_kingdom", "map_ids", "map_table_ids", "cinematic_intro")
    raw_values = check_section(raw, source, item["refs"][0], keys, verify)
    verify.check(raw_values["default_kingdom"] == item["default"] and raw_values["map_ids"] == item["world"],
                 f"Original world map: {item['id']}")
    for text in (item["title"], item["description"]):
        match_literal(raw, patch, text, pages[item["url"]], verify)
    for side in item["sides"]:
        check_section(raw, source, side["ai_ref"], ("mgai_ids",), verify)
        check_section(raw, source, side["ref"], ("ids", "name", "capital_ids"), verify)
        match_literal(raw, patch, side["capital"], pages[item["url"]], verify)
    audited.append({"id": item["id"], "ref": item["refs"][0], "world": item["world"],
                    "default": item["default"], "kingdoms": len(item["sides"])})
    return audited


def decode_media(files, verify):
    import imageio_ffmpeg

    codec = imageio_ffmpeg.get_ffmpeg_exe()
    counts = Counter()
    for name, path in files.items():
        if path.suffix not in {".mp4", ".mp3"}:
            continue
        level = "info" if path.suffix == ".mp4" else "error"
        process = subprocess.run(
            [codec, "-hide_banner", "-nostdin", "-v", level, "-xerror", "-i", str(path), "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
        )
        verify.check(process.returncode == 0, f"FFmpeg decode failed: {name}")
        if path.suffix == ".mp4":
            dimensions = re.search(r"Video: h264[^\r\n]*yuv420p[^\r\n]*?\b(\d{2,4})x(\d{2,4})\b", process.stderr)
            verify.check(dimensions and int(dimensions[2]) <= 720, f"MP4 profile: {name}")
        if process.returncode == 0:
            counts[path.suffix] += 1
    return dict(counts)


def verify_site(unpack, patch, media):
    verify = Verify()
    files = {path.relative_to(SITE).as_posix(): path for path in sorted(SITE.rglob("*")) if path.is_file()}
    site_bytes = sum(path.stat().st_size for path in files.values())
    verify.check(site_bytes <= 80_000_000, "Site over 80 MB")
    pages, images = load_pages(files, verify)
    records, checked_refs = verify_markup(files, pages, images, verify)
    raw = within(unpack, "raw/Data")
    source = Source(unpack)
    site = load_site(source)
    stats, story = verify_indices(raw, site, pages, records, verify)
    samples = replay_sample(raw, patch, source, site, pages, verify)
    media_files = [p for p in files.values() if p.suffix in WEB_MEDIA]
    largest = max(files.values(), key=lambda path: path.stat().st_size)
    summary = {
        "pages": len(pages), "entries": len(records), "by_type": dict(Counter(kind for kind, _ in records)),
        "home": stats, "campaign": {
            group: dict(Counter(PurePosixPath(entry).parts[0] for entry in rows)) for group, rows in story.items()
        },
        "film_categories": dict(Counter(item["category"] for item in site["films"])),
        "asset_files": len(media_files), "asset_bytes": sum(path.stat().st_size for path in media_files),
        "site_files": len(files), "site_bytes": site_bytes,
        "largest": {"path": largest.relative_to(SITE).as_posix(), "bytes": largest.stat().st_size},
        "checked_links_and_resources": checked_refs, "decoded_images": len(images),
        "decoded_media": decode_media(files, verify) if media else "skipped",
        "sample_seed": SEED, "samples": samples, "issues": verify.errors,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return int(bool(verify.errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unpack", type=Path, help="Prepared, read-only unpack directory")
    parser.add_argument("patch", type=Path, help="Read-only Chinese patch directory containing Localization")
    parser.add_argument("--media", action="store_true", help="Decode every included video and audio track with imageio-ffmpeg")
    args = parser.parse_args()
    sys.exit(verify_site(args.unpack.resolve(strict=True), args.patch.resolve(strict=True), args.media))
