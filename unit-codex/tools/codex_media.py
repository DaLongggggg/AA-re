"""Associate game resources by manifest source and write only the files used by the site."""

from pathlib import PurePosixPath
from shutil import copyfile

from PIL import Image

from codex_data import confined, digest, field_at, read_json, slug, text_value, walk


class Media:
    def __init__(self, sources, output):
        self.web = sources.web
        self.output = output
        manifest = read_json(self.web, "assets.json")["assets"]
        self.index = {(item["kind"], item["source"].casefold()): item for item in manifest
                      if item["kind"] in {"image", "video"}}
        self.videos = {item["source"]: item for item in read_json(self.web, "videos.json")["videos"]}
        self.files = {}

    def lookup(self, location, context, prefix="", kind="image"):
        if not location:
            return None
        location = location.replace("\\", "/")
        if "/%s/" in location:
            candidates = [location.replace("/%s/", folder) for folder in ("/", "/1280/", "/800/")]
        elif "%s" in location:
            candidates = [location.replace("%s", prefix)] if prefix else []
        else:
            candidates = [location]
        context_dir = PurePosixPath(context).parent.as_posix()
        for candidate in candidates:
            if kind == "video":
                path = "Video/" + candidate.lstrip("/")
            else:
                relative = candidate.lstrip("/") if candidate.startswith("/") else f"{context_dir}/{candidate}"
                path = "Data/" + relative
            match = self.index.get((kind, path.casefold()))
            if match:
                return match
        return None

    def image(self, source):
        if not source:
            return {}
        origin = source["source"]
        path = f"assets/images/{slug(PurePosixPath(origin).stem)}-{digest(origin)}.webp"
        if path not in self.files:
            target = confined(self.output, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(confined(self.web, source["path"])) as image:
                image = image.convert("RGBA" if source.get("has_alpha") else "RGB")
                image.thumbnail((768, 768), Image.Resampling.LANCZOS)
                lossless = source.get("has_alpha") or max(image.size) <= 96
                image.save(target, "WEBP", lossless=lossless, quality=85, method=6)
                width, height = image.size
            self.files[path] = {"path": path, "source": origin, "web": source["path"], "kind": "image",
                                "w": width, "h": height}
        return self.files[path]

    def video(self, source):
        if not source:
            return {}
        origin = source["source"]
        video = self.videos[origin]
        if (video["video_codec"] != "h264" or video["pixel_format"] != "yuv420p"
                or not 23 <= video["crf"] <= 26 or video["height"] > 720
                or source["path"] != video["file"] or source["poster"] != video["poster"]):
            raise ValueError(f"Portrait video does not meet the output format: {origin}")
        stem = f"assets/video/{slug(PurePosixPath(origin).stem)}-{digest(origin)}"
        path, poster = f"{stem}.mp4", f"{stem}.jpg"
        if path not in self.files:
            target = confined(self.output, path)
            poster_target = confined(self.output, poster)
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(confined(self.web, source["path"]), target)
            copyfile(confined(self.web, source["poster"]), poster_target)
            self.files[poster] = {"path": poster, "source": origin, "web": source["poster"], "kind": "poster"}
            self.files[path] = {
                "path": path, "source": origin, "web": source["path"], "kind": "video", "poster": poster,
                "w": video["width"], "h": video["height"], "crf": video["crf"],
                "codec": video["video_codec"], "pixel_format": video["pixel_format"],
            }
        return self.files[path]

    def image_field(self, field, record, prefix=""):
        return self.image(self.lookup(text_value(field), record.index["file"], prefix))

    def assign(self, codex):
        for entry in codex.entries:
            for record in codex.variants.get(entry.id, [entry]):
                self.assign_record(record, codex)
        for group in codex.references.values():
            for record in group:
                self.assign_record(record, codex)

    def assign_record(self, record, codex):
        field = lambda key: field_at(record.tree, key)
        if record.kind == "general":
            icon_key = "icon_texture_ids"
        elif record.kind == "nation":
            icon_key = "flag_icon"
        elif record.kind in {"unit", "building", "regiment"}:
            icon_key = "view/icon"
        else:
            icon_key = "icon"
        icon = field(icon_key)
        prefix = field("view/resource_prefix")
        record.icon = self.image_field(icon, record, text_value(prefix))
        if record.icon:
            record.media_refs["icon"] = {"field": icon, "prefix": prefix if "%s" in text_value(icon) else {}}
        if record.kind == "nation":
            art = field("loading_texture_left")
            record.media_refs["art"] = {"file": self.image_field(art, record), "field": art}
        if record.kind == "general":
            video = field("video_resource_ids")
            file = self.video(self.lookup(text_value(video), record.index["file"], kind="video"))
            record.media_refs["video"] = {"file": file, "field": video}
            identifier = text_value(field("portrait_ids"))
            portrait = codex.related["portrait"].get(identifier.casefold())
            if portrait:
                record.media_refs["portrait"] = {"record": portrait, "field": field("portrait_ids"), "files": []}
        if record.kind == "unit":
            self.attach_unit_portrait(record, codex)
        if record.kind == "building":
            self.attach_vfx(record, codex)

    def attach_unit_portrait(self, unit, codex):
        portrait = codex.related["portrait"].get(f"{unit.id.casefold()}_portrait")
        if not portrait or portrait.index["file"] != unit.index["file"]:
            return
        prefix = field_at(portrait.tree, "view/resource_prefix")
        prefix_value = text_value(prefix)
        files = []
        if prefix_value:
            for suffix, label in (("Base.dds", "肖像贴图"), ("BG.dds", "肖像背景贴图")):
                source = self.lookup(prefix_value + suffix, portrait.index["file"])
                if source:
                    files.append((label, self.image(source)))
        unit.media_refs["portrait"] = {"record": portrait, "field": prefix, "files": files}

    def attach_vfx(self, building, codex):
        references = {}
        for _, node in walk(building.tree):
            for key, field in node.get("fields", {}).items():
                if key.endswith("vfx_ids"):
                    references.setdefault(text_value(field).casefold(), field)
        records = []
        for identifier, record in codex.related["vfx"].items():
            if identifier in references or record.index["file"] == building.index["file"]:
                texture = field_at(record.tree, "texture")
                records.append({"record": record, "relation": references.get(identifier), "field": texture,
                                "file": self.image_field(texture, record)})
        if records:
            building.media_refs["vfx"] = records
