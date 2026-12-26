"""Translate the director's brief into independent, editable camera and light decisions.

The LLM already chooses lenses, blocking, movement and its own palette. This
pass respects those choices. It only supplies controls the stage can perform.
"""

import hashlib
import json
import re
from math import isfinite
from pathlib import Path

RANGES = {
    "exposure": (-2, 2),
    "saturation": (0, 1.5),
    "warmth": (-1, 1),
    "contrast": (-1, 1),
    "softness": (0.1, 1),
    "fill": (0.05, 1),
    "aperture": (1.4, 22),
    "shutter": (0, 270),
    "handheld": (0, 1),
}
OPTIONS = {"focus": ("deep", "follow", "rack"), "viewpoint": ("eye", "low", "high")}


LIGHTING = Path(__file__).resolve().parent / "assets" / "world" / "lighting"
# Stock Blender 5.3 studio maps. Pin the exact inputs used to build the cut.
BUILTINS = {
    "city": "9e42abcd2fa3231e5c2485ca6dd64800534d157b7194ab7fe9cc3bf5a56d0256",
    "courtyard": "6690b47725965531559380121e6878373eb599655e35fefd109a4bd0911366f3",
    "forest": "bdf2298244affa0f85509380fd130ac6d4dfaa3c856df065998f7f4c1a93dc0d",
    "interior": "e945ff5c1ddd7a3aaf05e9fb5c3bc9cb93c5518414febd44ed2c394e013f0cbd",
    "night": "17480af5547465d160f7307c92585cf30820ca563f87f066395decbad8ac32a4",
    "studio": "c36c7fd390b2cdf8693360cf3662cb1d710c95fa799d9f822f42997167839b56",
    "sunrise": "6a1180126e4db7d01f134c5430ea43c1b263ab1a12faf58a444d9ce9c03f3a84",
    "sunset": "3bcafdda4f2d7b9759cc1d73004d34d721a274c29b1a0947be88a602dbac426b",
}


def checked_map(root, name, expected):
    if not isinstance(name, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{1,64}\.(exr|hdr)", name
    ):
        raise ValueError("Choose an EXR or HDR light map by filename")
    path = root / name
    if (
        path.resolve().parent != root
        or path.is_symlink()
        or not path.is_file()
        or not 0 < path.stat().st_size <= 128 * 1024**2
    ):
        raise ValueError("Choose a local light map up to 128 MB")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(
            f"Light map {name} has changed. Check the asset and its digest."
        )
    return path


def environment(note):
    """A file is selected only by an explicit directive in the director's brief."""
    match = re.search(r"\[hdri:([^\]]*)\]", note or "", re.IGNORECASE)
    if not match:
        return None
    name = match[1].strip()
    if name in BUILTINS:
        return {
            "file": name + ".exr",
            "source": "Greg Zaal, Poly Haven via Blender",
            "license": "CC0",
            "builtin": True,
            "sha256": BUILTINS[name],
        }
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.(exr|hdr)", name):
        raise ValueError("Choose a built-in light map name or custom filename")
    sidecar = LIGHTING / (name + ".json")
    if (
        sidecar.resolve().parent != LIGHTING
        or sidecar.is_symlink()
        or not sidecar.is_file()
        or sidecar.stat().st_size > 16384
    ):
        raise ValueError("Provide a light map metadata file beside the EXR or HDR")
    info = json.loads(sidecar.read_text(encoding="utf-8"))
    if not isinstance(info, dict) or not all(
        isinstance(info.get(k), str) and info[k].strip()
        for k in ("source", "license", "sha256")
    ):
        raise ValueError("Provide light map source, license and sha256")
    checked_map(LIGHTING, name, info["sha256"])
    return {
        "file": name,
        "source": info["source"],
        "license": info["license"],
        "builtin": False,
        "sha256": info["sha256"],
    }


def validate(settings):
    """Accept partial overrides, never silently clip user-specified values."""
    if not isinstance(settings, dict):
        raise TypeError("Camera controls must be an object")
    for name, value in settings.items():
        if name in RANGES:
            lo, hi = RANGES[name]
            if type(value) in (int, float) and lo <= value <= hi and isfinite(value):
                continue
        elif name in OPTIONS:
            if value in OPTIONS[name]:
                continue
        elif name == "auto" and isinstance(value, bool):
            continue
        raise ValueError(f"Invalid camera control: {name}")
    return dict(settings)


def _cue(text, choices, default):
    """Earlier instructions take priority. Ignore negated suggestions."""
    matches = []
    for pattern, value in choices:
        for found in re.finditer(r"\b(?:" + pattern + r")\b", text):
            if not re.search(
                r"\b(?:not|no|avoid|without|never)(?: a| any)? $", text[: found.start()]
            ):
                matches.append((found.start(), value))
    return min(matches, key=lambda item: item[0])[1] if matches else default


def plan(shots, treatment, note, style=None):
    """Build a fresh plan on every pass so revising a shot never inherits stale settings."""
    treatment = treatment or {}
    style = style or treatment.get("look") or "original"
    natural = style == "natural"
    hdri = environment(note) if natural else None
    base = (str(note or "") + ". " + str(treatment.get("visual", ""))).casefold()
    base = base.replace("-", " ")
    for s in shots:
        text = base + ". " + s.get("beat", "").casefold().replace("-", " ")
        close = s.get("framing") == "close"
        wide = s.get("framing") == "wide"
        night = s.get("time") == "night"
        motion = s.get("move") != "static" or s.get("action") != "idle"
        # Light ratios are shared across cuts unless the scene requests a change.
        key = _cue(
            text,
            [
                (
                    "low key|hard contrast|high contrast|chiaroscuro|silhouette|moody|brooding",
                    -1,
                ),
                ("high key|airy|bright and|sunlit|luminous|cheerful", 1),
            ],
            -0.55 if night else 0,
        )
        softness = _cue(
            text,
            [
                (
                    "diffused?|soft light|softly lit|overcast|mist|fog|cloudy|softbox|hazy",
                    0.96,
                ),
                ("hard light|harsh|direct sunlight|sharp shadows|hard edged", 0.18),
            ],
            0.63 + 0.19 * key,
        )
        warmth = _cue(
            text,
            [
                ("warm|golden|amber|sunset|tungsten|candlelit|firelight", 0.68),
                ("cold|cool|icy|moonlit|blue hour|steel blue|glacial", -0.62),
                ("neutral|white light", 0),
            ],
            {"night": -0.2, "dawn": 0.19, "dusk": 0.24}.get(s.get("time"), 0),
        )
        sat = _cue(
            text,
            [
                ("black and white|monochrome|greyscale|grayscale", 0.0),
                ("muted|washed out|desaturated|faded|pastel|bleach bypass", 0.71),
                ("vibrant|vivid|saturated|punchy|technicolor", 1.19),
            ],
            1,
        )
        focus = _cue(
            text,
            [
                (
                    "rack focus|racks focus|pull focus|focus pull|shifts? focus|focus shifts?",
                    "rack",
                ),
                ("deep focus|everything sharp|flat focus|all in focus", "deep"),
                (
                    "bokeh|shallow focus|shallow depth|selective focus|soft background",
                    "follow",
                ),
            ],
            "follow" if natural and not wide and s.get("subject") != "none" else "deep",
        )
        handheld = _cue(
            text,
            [
                ("handheld|hand held|shoulder mounted|shoulder camera", 0.65),
                ("tripod|stabili[sz]ed|locked off", 0.0),
            ],
            0,
        )
        requested_aperture = re.search(r"\bf/([0-9]{1,2}(?:\.\d+)?)\b", text)
        aperture = 3.5 if close else 5.6
        if requested_aperture and 1.4 <= float(requested_aperture[1]) <= 22:
            aperture = float(requested_aperture[1])
            if focus == "deep" and aperture < 8:
                focus = "follow"
        params = {
            "exposure": round(key * 0.28, 3),
            "warmth": warmth if style != "noir" else 0,
            "saturation": sat if style != "noir" else 0,
            "contrast": _cue(
                text,
                [
                    ("high contrast|hard contrast|deep blacks|chiaroscuro", 0.67),
                    ("low contrast|flat light|soft contrast|misty|pastel", -0.55),
                ],
                -key * 0.18,
            ),
            "softness": round(softness, 3),
            "fill": round(0.36 + key * 0.26, 3),
            "aperture": aperture,
            "focus": focus,
            "shutter": _cue(
                text,
                [
                    ("no motion blur|without motion blur|stop motion|crisp motion", 0),
                    ("long exposure|slow shutter|motion trails", 250),
                    ("fast shutter|staccato", 75),
                ],
                172 if motion and natural else 0,
            ),
            "viewpoint": _cue(
                text,
                [
                    ("low angle|worm.s eye|from below|ground level", "low"),
                    ("high angle|bird.s eye|from above|overhead|top down", "high"),
                    ("eye level|level camera", "eye"),
                ],
                "eye",
            ),
            "handheld": 0 if s.get("move") == "static" else handheld,
            "auto": not re.search(
                r"\b(?:manual exposure|fixed exposure|lock exposure|silhouette|fade to black|whiteout)\b",
                text,
            ),
        }
        params.update(validate(s.get("camera_overrides", {})))
        if s.get("subject") in ("lead", "partner", "pair"):
            # Cycles CUDA on the GB10 can drop an animated rig with shutter sampling.
            params["shutter"] = 0
        if s.get("title"):
            # The caption is geometry at a fixed distance near the lens.
            params["focus"] = "deep"
        s["cinema"] = validate(params)
        if hdri:
            s["cinema"]["environment"] = hdri.copy()
    return shots
