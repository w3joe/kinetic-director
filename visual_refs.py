"""Study images are local evidence, never loadable meshes or executable instructions."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import tempfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat
from pydantic import BaseModel, ConfigDict, Field, model_validator

import director
from render import write


class Study(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    key: str = Field(pattern="^[0-9a-f]{32}$")
    role: str = Field(default="whole frame", min_length=1, max_length=64)
    crop: list[float] = Field(default=[0, 0, 1, 1], min_length=4, max_length=4)
    note: str = Field(default="", max_length=320)
    exclude: str = Field(default="", max_length=160)
    weight: float = Field(default=1, ge=0, le=1)

    @model_validator(mode="after")
    def valid_crop(self):
        x, y, w, h = self.crop
        if min(x, y) < 0 or min(w, h) < 0.02 or x + w > 1.00001 or y + h > 1.00001:
            raise ValueError("Region must fit inside the image")
        return self


def root():
    return director.HOME / "references"


def measure(image, crop):
    x, y, w, h = crop
    if min(x, y) < 0 or min(w, h) < 0.02 or x + w > 1.00001 or y + h > 1.00001:
        raise ValueError("Region must fit inside the image")
    W, H = image.size
    im = image.crop(
        (int(x * W), int(y * H), max(1, round((x + w) * W)), max(1, round((y + h) * H)))
    )
    if min(im.size) < 2:
        raise ValueError("Choose a larger crop")
    im.thumbnail((256, 256))
    lum = im.convert("L")
    stats = ImageStat.Stat(lum)
    q = im.quantize(6)
    palette = q.getpalette()

    def half(box):
        return round(ImageStat.Stat(lum.crop(box)).mean[0] / 255, 3)

    return {
        "palette": [
            "#{:02x}{:02x}{:02x}".format(*tuple(palette[i * 3 : i * 3 + 3]))
            for count, i in sorted(q.getcolors(), reverse=True)
        ],
        "brightness": round(stats.mean[0] / 255, 3),
        "contrast": round(stats.stddev[0] / 128, 3),
        "edges": round(
            ImageStat.Stat(lum.filter(ImageFilter.FIND_EDGES)).mean[0] / 255, 3
        ),
        "light_bias": round(
            half((im.width // 2, 0, *im.size)) - half((0, 0, im.width // 2, im.height)),
            3,
        ),
    }


def store(raw, title, artist="Private upload", source="", license="Study only"):
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("Maximum 8 MiB")
    key = hashlib.sha256(raw + source.encode()).hexdigest()[:32]
    root().mkdir(exist_ok=True, parents=True)
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 20000000 or min(im.size) < 16:
                raise ValueError("Use a 16px or larger image under 20 megapixels")
            image = ImageOps.exif_transpose(im).convert("RGB")
    except (Image.DecompressionBombError, OSError) as e:
        raise ValueError("Use a valid PNG, JPEG or WebP") from e
    image.thumbnail((1280, 1280))
    if min(image.size) < 2:
        raise ValueError("Use a less extreme image aspect ratio")
    image.info.clear()
    with tempfile.NamedTemporaryFile(dir=root(), delete=False) as tmp:
        image.save(tmp, format="PNG")
    Path(tmp.name).replace(root() / f"{key}.png")
    item = {
        "key": key,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "title": title[:180],
        "artist": artist[:180],
        "source": source,
        "license": license[:160],
        "usage": "Visual study only",
        "metrics": measure(image, [0, 0, 1, 1]),
    }
    write(root() / f"{key}.json", item)
    return item


def upload(data, title="Local study"):
    return store(base64.b64decode(data, validate=True), title)


def resolve(study):
    s = Study.model_validate(study)
    path = root() / (s.key + ".json")
    if not path.is_file():
        raise ValueError("Reference is not in this workstation’s library")
    row = json.loads(path.read_text())
    with Image.open(path.with_suffix(".png")) as im:
        region = measure(im, s.crop)
    return {**row, **s.model_dump(), "region": region}


def library(query=""):
    rows = [
        json.loads(p.read_text())
        for p in sorted(root().glob("*.json"), key=lambda p: -p.stat().st_mtime)[:120]
    ]
    if not query.strip() or not rows:
        return rows
    import production

    if production.ready("vision"):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rank.json"
            write(
                p,
                {
                    "paths": [str(root() / (r["key"] + ".png")) for r in rows],
                    "query": query[:300],
                },
            )
            production.invoke("vision", "vision.py", "rank", p)
            for row, val in zip(rows, json.loads(p.read_text()), strict=True):
                row["similarity"] = val
            return sorted(rows, key=lambda r: -r["similarity"])
    return [r for r in rows if query.casefold() in r["title"].casefold()]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _read(path, limit):
    url = "https://api.openverse.org/v1/images/" + path
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "KineticDirector/3.0 (https://github.com/w3joe/kinetic-director)"
        },
    )
    with urllib.request.build_opener(NoRedirect).open(req, timeout=10) as h:
        return h.read(limit + 1)


def search(topic):
    """Only this explicit public topic leaves the machine. Fetch fixed-host thumbnails."""
    if not isinstance(topic, str) or not 2 <= len(topic.strip()) <= 150:
        raise ValueError("Enter a public search topic of 2–150 characters")

    def preview(row):
        key = row.get("id", "")
        src = row.get("foreign_landing_url") or ""
        if (
            not re.fullmatch("[a-f0-9-]{36}", key)
            or not src.startswith("https://")
            or row.get("mature")
        ):
            return None
        try:
            return store(
                _read(key + "/thumb/", 3000000),
                row.get("title") or topic,
                row.get("creator") or "Uncredited",
                src,
                (row.get("license") or "Check source")
                + " "
                + (row.get("license_version") or ""),
            )
        except (ValueError, OSError):
            return None

    rows = json.loads(
        _read("?" + urllib.parse.urlencode({"q": topic, "page_size": 6}), 1000000)
    )["results"]
    with ThreadPoolExecutor(3) as pool:
        return list(filter(None, pool.map(preview, rows)))
