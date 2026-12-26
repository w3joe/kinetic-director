"""Typed creative controls. The only model endpoint is a loopback Qwen4 worker."""

import copy
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parent
HOME = Path(os.getenv("KINETIC_HOME", ROOT / "studio")).resolve()
ASSETS = ROOT / "assets"
LENGTHS = [72, 48, 96, 72]
NAMES = ["First light", "Match cut", "Assembly", "Hero"]
BRIEF = "A solar eclipse becomes the rim of a black cinema lens. Separate the glass along its axis, reassemble, and pull focus onto the engraving. Warm highlights over cool graphite, quiet and precise."
MODEL = os.getenv("KINETIC_MODEL", "qwen4-35b-a3b")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


class Design(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rim: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    key: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    backdrop: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    move: Literal["orbit", "dolly", "track", "static"]
    lens: int = Field(ge=36, le=105)
    angle: int = Field(ge=-45, le=45)
    power: float = Field(ge=0.35, le=2.5)
    focus: Literal["front", "barrel", "pull"]
    finish: Literal["graphite", "silver", "bronze"]
    travel: float = Field(ge=0.3, le=1.0)
    hold: int = Field(ge=6, le=60)
    reveal: int = Field(ge=6, le=54)
    title: str = Field(max_length=24, pattern=r"^[A-Za-z0-9 .+/-]*$")


class Cut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shots: list[Design] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def continuity(self):
        for i, s in enumerate(self.shots):
            if s.hold % 2:
                raise ValueError("Hold must be an even frame count")
            if i in (0, 1) and s.move == "static":
                raise ValueError("The opening needs a moving camera")
        return self


def defaults():
    base = {
        "rim": "#FF994A",
        "key": "#CFDEFF",
        "backdrop": "#101625",
        "move": "orbit",
        "lens": 64,
        "angle": 24,
        "power": 1.0,
        "focus": "front",
        "finish": "graphite",
        "travel": 0.85,
        "hold": 24,
        "reveal": 26,
        "title": "UMBRA  /  50",
    }
    return [
        dict(base, **d)
        for d in [
            {"move": "track", "angle": 0},
            {"move": "dolly", "angle": 8},
            {"angle": 32, "focus": "barrel"},
            {"angle": -22, "focus": "pull", "move": "dolly"},
        ]
    ]


def validate(shots):
    return Cut(shots=shots).model_dump()["shots"]


def inspect_asset(name="umbra"):
    if not isinstance(name, str) or Path(name).name != name:
        raise ValueError("Use a product filename")
    if name == "film":
        return {
            "name": name,
            "film": True,
            "story": True,
            "assembly": False,
            "parts": [],
        }
    if name == "signal":
        return {
            "name": name,
            "story": True,
            "assembly": False,
            "parts": ["Observatory", "Transmission", "Alignment", "Response"],
        }
    if name == "umbra":
        return {
            "name": name,
            "parts": ["front", "glass", "inner", "iris", "barrel", "mount"],
            "axis": "local Z",
            "assembly": True,
        }
    file = (ASSETS / name).resolve()
    if file.parent != ASSETS or file.suffix.lower() != ".glb" or not file.is_file():
        raise ValueError("Choose a .glb inside assets/")
    with file.open("rb") as f:
        if f.read(4) != b"glTF":
            raise ValueError("Expected binary glTF")
        if (
            int.from_bytes(f.read(4), "little") != 2
            or int.from_bytes(f.read(4), "little") != file.stat().st_size
        ):
            raise ValueError("Expected a complete GLB 2.0 file")
        size = int.from_bytes(f.read(4), "little")
        if size > 8 * 1024**2 or f.read(4) != b"JSON":
            raise ValueError("Invalid GLB manifest")
        manifest = json.loads(f.read(size))
        if (
            not isinstance(manifest, dict)
            or not isinstance(manifest.get("nodes"), list)
            or any(not isinstance(n, dict) for n in manifest["nodes"])
        ):
            raise ValueError("Invalid node list")
        if any("uri" in a for k in ("buffers", "images") for a in manifest.get(k, [])):
            raise ValueError("Embed all resources in the GLB")
        f.seek(0)
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    parts = [n.get("name", "mesh") for n in manifest["nodes"] if "mesh" in n]
    if not parts:
        raise ValueError("No visible meshes")
    return {"name": name, "parts": parts[:64], "assembly": False, "sha256": sha}


def request(prompt, schema):
    port = int(os.getenv("KINETIC_PORT", "8094"))
    writing = "treatment" in schema.get("properties", {})
    data = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": "You design precise Blender shots and cinematic storyboards. Respond with JSON only.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.74 if writing else 0.25,
        "max_tokens": 3600 if writing else 2400,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "result", "strict": True, "schema": schema},
        },
    }
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )
    start = time.monotonic()
    from resources import lease

    with (
        lease(),
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            req, timeout=240
        ) as r,
    ):
        raw = json.load(r)
    if "qwen4" not in raw["model"].lower():
        raise ValueError("Expected Qwen4")
    return raw["choices"][0]["message"]["content"], {
        "model": raw["model"],
        "seconds": round(time.monotonic() - start, 2),
        "tokens": raw.get("usage", {}).get("completion_tokens"),
    }


def generate(note, asset, shots=None, index=None):
    editing = index is not None
    old = copy.deepcopy(shots or defaults())
    prompt = f"""Plan a fixed 12s commercial. Shots 1-4: eclipse tracking reveal, rim match cut and dolly back, {"optical explosion" if asset["assembly"] else "product orbit"}, hero and title. 24fps, lengths [72,48,96,72]. Choose values within schema. Black level should be dark. Keep hold at 24 unless requested. Hold is the EVEN number of fully separated frames in shot 3, 12 frames per half second. Travel is assembly extent. Angle is signed degrees of motion, power is light intensity, reveal is first visible frame in shot 1, title appears in shot 4. Use track or dolly in shot 1. Shot 2 tracks, dollies or orbits. When a focus pull is requested on the closing engraving, set shot 4 focus to pull. Match colors between shots. When asked for ice blue, use #90DFFF. Keep product finish consistent. Asset: {json.dumps(asset)}
Current controls: {json.dumps(old)}
"""
    props = {
        k: {a: b for a, b in v.items() if a != "title"}
        for k, v in Design.model_json_schema()["properties"].items()
    }
    item = {
        "type": "object",
        "properties": props,
        "additionalProperties": False,
        "required": list(props),
    }
    if editing:
        prompt += f"Return only the complete replacement controls for shot {index + 1}. Preserve all other controls exactly. Apply relative changes to the CURRENT values of that shot. "
        schema = item
    else:
        prompt += "Return all four designs, one per shot. "
        schema = {
            "type": "object",
            "properties": {
                "shots": {"type": "array", "items": item, "minItems": 4, "maxItems": 4}
            },
            "required": ["shots"],
            "additionalProperties": False,
        }
    prompt += "Director's instruction: " + note
    for attempt in range(2):
        content, stats = request(prompt, schema)
        try:
            result = json.loads(content)
            proposal = copy.deepcopy(old)
            if editing:
                proposal[index] = result
                if proposal == old:
                    raise ValueError("Request did not change the shot")
            else:
                proposal = result["shots"]
            return validate(proposal), stats
        except (ValueError, KeyError, TypeError) as exc:
            if attempt:
                raise
            prompt += f"\nPlease correct this validation failure: {str(exc)[:450]}"


SIGNAL_BRIEF = (
    "Last Signal. A lonely radio observatory sees a flash in the desert sky. "
    "The console receives five pulses. The dish turns. A second light answers. "
    "Use a silver moon, midnight blue mountains and amber instrumentation. "
    "Last 30 seconds with shots of 7, 6, 9 and 8 seconds."
)


def frame_counts(take):
    if take["asset"].get("story"):
        return [s["seconds"] * 24 for s in take["shots"]]
    return list(LENGTHS)


def validated(asset, shots):
    if asset.get("film"):
        import film

        return film.validate(shots)
    if asset.get("story"):
        import story

        return story.validate(shots)
    return validate(shots)
