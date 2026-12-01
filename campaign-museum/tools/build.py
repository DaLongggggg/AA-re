"""Generate the offline campaign museum from the prepared unpack directory."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shutil
import sys

from PIL import Image

# Isolated Python omits the script directory. Add only these trusted site tools.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import Source, load_site, read_json, slug, within
import render


SITE = Path(__file__).resolve().parents[1]


class Gallery:
    def __init__(self, source):
        self.web = source.web
        self.videos = {
            row["source"].lower(): row for row in read_json(source.web, "videos.json")["videos"]
        }
        self.written = {}

    def create(self, local, asset):
        previous = self.written.get(local)
        if previous and previous != asset["source"]:
            raise ValueError(f"Media name collision: {local} and {asset['source']}")
        self.written[local] = asset["source"]
        out = within(SITE, local)
        out.parent.mkdir(parents=True, exist_ok=True)
        return out

    def image(self, asset, local):
        out = self.create(local, asset)
        with Image.open(within(self.web, asset["path"])) as source_image:
            if source_image.size != (asset["width"], asset["height"]):
                raise ValueError(f"Unexpected dimensions: {asset['path']}")
            image = source_image.convert("RGBA" if asset.get("has_alpha") else "RGB")
            lossless = asset["kind"] == "map-image"
            image.save(out, format="WEBP", lossless=lossless, quality=87, method=6)
        asset["local"] = local

    def copy(self, asset, local):
        out = self.create(local, asset)
        original = within(self.web, asset["path"])
        if original.stat().st_size != asset["bytes"]:
            raise ValueError(f"Unexpected media size: {asset['path']}")
        shutil.copyfile(original, out)
        asset["local"] = local

    def film(self, item):
        asset = item["asset"]
        video = self.videos[asset["source"].lower()]
        if (
            video["file"] != asset["path"] or video["poster"] != asset["poster"]
            or video["video_codec"] != "h264" or video["pixel_format"] != "yuv420p"
            or not 23 <= video["crf"] <= 26 or asset["height"] > 720
        ):
            raise ValueError(f"Unsuitable video: {asset['source']}")
        self.copy(asset, f'assets/films/{item["id"]}.mp4')
        with Image.open(within(self.web, asset["poster"])) as poster:
            width, height = poster.size
        poster = {"source": asset["source"], "path": asset["poster"], "width": width, "height": height,
                  "bytes": asset["poster_bytes"]}
        self.copy(poster, f'assets/films/{item["id"]}.jpg')
        asset["local_poster"] = poster

    def publish(self, site):
        for item in site["missions"] + site["skirmish"]:
            for variant, asset in item["assets"].items():
                self.image(asset, f'assets/maps/{item["id"]}-{variant}.webp')
            for asset in item.get("art", {}).values():
                if asset:
                    name = slug(PurePosixPath(asset["source"]).stem)
                    self.image(asset, f"assets/art/{name}.webp")
            for track in item["tracks"]:
                asset = track["asset"]
                if "local" not in asset:
                    name = slug(PurePosixPath(asset["source"]).stem)
                    self.copy(asset, f"assets/speech/{name}.mp3")
        for item in site["films"]:
            self.film(item)
        for item in site["meta"]:
            if item["art"]:
                self.image(item["art"], f'assets/art/{item["id"]}.webp')


def write_text(relative, text):
    output = within(SITE, relative)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8", newline="\n")


def generate(unpack):
    source = Source(unpack)
    site = load_site(source)
    gallery = Gallery(source)
    gallery.publish(site)
    counts = {key: len(site[key]) for key in ("missions", "skirmish", "random", "films", "meta")}
    counts["maps"] = counts["missions"] + counts["skirmish"]
    counts["speech"] = len({
        track["asset"]["local"] for item in site["missions"] + site["skirmish"] for track in item["tracks"]
    })
    groups = {group["id"]: group for group in site["groups"]}
    comparison, catalog = render.comparison(site)
    pages = {
        "index.html": render.homepage(site, counts),
        "skirmish/index.html": render.skirmish_index(site["skirmish"]),
        "random-maps/index.html": render.random_index(site["random"]),
        "films/index.html": render.film_index(site["films"], groups),
        "meta/index.html": render.meta_index(site["meta"], site["world"]),
        "compare.html": comparison,
    }
    details = [
        [(item, render.map_page(item, site, groups[item["group"]])) for item in site["missions"]],
        [(item, render.map_page(item, site)) for item in site["skirmish"]],
        [(item, render.random_page(item)) for item in site["random"]],
        [(item, render.film_page(item, groups)) for item in site["films"]],
        [(item, render.meta_page(item)) for item in site["meta"]],
    ]
    for collection in details:
        for item, body in collection:
            if item["url"] in pages:
                raise ValueError(f"Duplicate detail URL: {item['url']}")
            pages[item["url"]] = body
    for path, html in pages.items():
        write_text(path, html)
    write_text("data/catalog.js", catalog)
    print(json.dumps({
        "pages": len(pages), **counts, "media_files": len(gallery.written),
        "media_bytes": sum(within(SITE, path).stat().st_size for path in gallery.written),
    }, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unpack", type=Path, help="Prepared, read-only unpack directory")
    args = parser.parse_args()
    generate(args.unpack.resolve(strict=True))
