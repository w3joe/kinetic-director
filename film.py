"""Direct variable-length storyboards and synthesize their score on the workstation."""

import json
import re
import sys
import wave
from array import array
from math import exp, sin, tanh, tau
from pathlib import Path
from random import Random
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

import director
import research
import story_craft as craft

BRIEF = (
    "THE LAST BEACON. The last light in a drowned city is no bigger than a seed. "
    "A courier drone carries it across the mountains and through a forest to the coast. "
    "A sailboat is drifting toward the rocks. The drone gives up its light to wake "
    "the lighthouse. As the boat turns, the first light of dawn answers the beam. "
    "Follow the drone left to right, cutting between vast landscapes and intimate "
    "views of its amber pulse. End on a quiet wide shot with the title."
)
PEOPLE = ("lead", "partner", "pair")
SUBJECTS = (*PEOPLE, "drone", "ship", "planet", "beacon", "tree", "cabin", "none")
Hex = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
ChapterName = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[^\r\n]+$")]
Title = Annotated[str, Field(max_length=28, pattern=r"^[^\r\n]*$")]


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class CameraOverrides(_Record):
    exposure: float = Field(default=0, ge=-2, le=2)
    saturation: float = Field(default=1, ge=0, le=1.5)
    warmth: float = Field(default=0, ge=-1, le=1)
    contrast: float = Field(default=0, ge=-1, le=1)
    softness: float = Field(default=0.5, ge=0.1, le=1)
    fill: float = Field(default=0.4, ge=0.05, le=1)
    aperture: float = Field(default=4, ge=1.4, le=22)
    focus: Literal["deep", "follow", "rack"] = "follow"
    shutter: float = Field(default=0, ge=0, le=270)
    viewpoint: Literal["eye", "low", "high"] = "eye"
    handheld: float = Field(default=0, ge=0, le=1)
    auto: bool = True


class Shot(_Record):
    set_design: str = Field(default="", max_length=180, pattern=r"^[^\r\n]*$")
    emotion: Literal[
        "neutral", "joy", "sorrow", "fear", "anger", "surprise", "doubt", "calm"
    ] = "neutral"
    speaker: Literal["lead", "partner", "narrator"] = "lead"
    dialogue: str = Field(default="", max_length=200, pattern=r"^[^\r\n]*$")
    camera_overrides: CameraOverrides = Field(default_factory=CameraOverrides)
    capture: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,48}$")
    beat: str = Field(min_length=1, max_length=200, pattern=r"^[^\r\n]+$")
    chapter: ChapterName
    seconds: int = Field(ge=2, le=15)
    location: Literal[
        "city", "mountains", "forest", "coast", "desert", "space", "studio"
    ]
    subject: str
    performer: Literal["lead", "partner", "both"] = "lead"
    gesture: Literal["reach", "nod", "turn", "rest"] = "rest"
    action: Literal["idle", "travel", "arrive", "depart", "rise", "pulse"]
    time: Literal["dawn", "day", "dusk", "night"]
    move: Literal["dolly", "track", "orbit", "static", "crane"]
    framing: Literal["wide", "medium", "close"]
    lens: int = Field(ge=28, le=85)
    angle: int = Field(ge=-45, le=45)
    power: float = Field(ge=0.35, le=2.5)
    rim: Hex
    key: Hex
    backdrop: Hex
    title: Title
    placement: Literal["center", "left", "right"] = "center"
    timing: Literal["even", "early", "late"] = "even"
    sound: Literal["score", "ambience", "silence"] = "score"
    stand_in: str = Field(default="", max_length=160, pattern=r"^[^\r\n]*$")


class Actor(_Record):
    name: ChapterName
    voice: Literal[
        "af_heart", "am_michael", "bf_emma", "bm_george", "af_bella", "am_puck"
    ] = "af_heart"
    height: float = Field(ge=0.7, le=2.3)
    hair: Literal["short", "bob", "coil", "bun", "bare"]
    costume: Hex
    hair_color: Hex
    skin: Hex


class Treatment(_Record):
    story: str = Field(min_length=12, max_length=1100)
    throughline: str = Field(min_length=4, max_length=280)
    continuity: str = Field(min_length=4, max_length=320)
    visual: str = Field(min_length=4, max_length=320)
    sound: str = Field(min_length=4, max_length=220)
    cast: list[Actor] = Field(max_length=2)


class Chapter(_Record):
    chapter: ChapterName
    event: str = Field(min_length=1, max_length=200)
    rim: Hex
    key: Hex
    backdrop: Hex


_CUT = TypeAdapter(Annotated[list[Shot], Field(min_length=1, max_length=40)])
_CUSTOM = re.compile(r"(?<!\d)(\d{1,3})[-\s]+shots?\b", re.IGNORECASE)


def validate(shots):
    checked = _CUT.validate_python(shots, strict=True)
    if not 6 <= sum(s.seconds for s in checked) <= 300:
        raise ValueError("The film must run between 6 and 300 seconds")
    for name in {s.subject for s in checked}.difference(SUBJECTS):
        if Path(name).name != name or not name.endswith(".glb"):
            raise ValueError("Unknown subject. Choose a built-in or a local GLB.")
        director.inspect_asset(name)
    return [s.model_dump(exclude_unset=True) for s in checked]


def _count(seconds, note=""):
    if type(seconds) is not int or not 6 <= seconds <= 300:
        raise ValueError("Choose a whole number of seconds from 6 to 300")
    match = _CUSTOM.search(note)
    n = int(match[1]) if match else max(1, (2 * seconds + 7) // 15)
    if not 1 <= n <= 40 or not 2 * n <= seconds <= 15 * n:
        raise ValueError(
            f"Choose {(seconds + 14) // 15}–{min(40, seconds // 2)} shots for {seconds} seconds"
        )
    return n


def _fit(shots, seconds):
    """Allocate whole seconds by relative weight, respecting both timing bounds."""
    if not 2 * len(shots) <= seconds <= 15 * len(shots):
        raise ValueError("Requested duration does not fit this shot count")
    total = sum(s["seconds"] for s in shots)
    ideal = [s["seconds"] * seconds / total for s in shots]
    step = 1 if total < seconds else -1
    for _ in range(abs(seconds - total)):
        eligible = (i for i, s in enumerate(shots) if 2 <= s["seconds"] + step <= 15)
        i = max(eligible, key=lambda j: step * (ideal[j] - shots[j]["seconds"]))
        shots[i]["seconds"] += step
    return validate(shots)


# The sample is a hand-directed reference. Fresh briefs use Qwen4's own outline.
# Each palette is the subject's edge light, the key light and the sky.
_CHAPTERS = (
    ("01 / Blackout", "city", "night", "#FF903B", "#76BFFF", "#08132F"),
    ("02 / The Divide", "mountains", "dawn", "#FFA140", "#D8D9FF", "#443B76"),
    ("03 / Beneath the canopy", "forest", "day", "#FFC14E", "#CAFFE0", "#1F605D"),
    ("04 / Salt wind", "coast", "dusk", "#FF8651", "#FFD1A4", "#53417A"),
    ("05 / The handoff", "coast", "night", "#FFAF44", "#8FCDFF", "#071C38"),
    ("06 / The reply", "coast", "dawn", "#FFCB72", "#FFE4BD", "#7F9DB7"),
)

# subject, action, move, framing, focal length, angle, seconds, intensity, beat
_SAMPLE = (
    (
        "none",
        "idle",
        "crane",
        "wide",
        30,
        15,
        9,
        0.85,
        "Step down through a drowned skyline. The last windows have gone black.",
    ),
    (
        "drone",
        "rise",
        "dolly",
        "medium",
        47,
        12,
        7,
        1.0,
        "A courier lifts from the roofline with a single seed of light.",
    ),
    (
        "drone",
        "pulse",
        "static",
        "close",
        76,
        0,
        6,
        1.4,
        "Three amber beats show the seed is alive.",
    ),
    (
        "drone",
        "depart",
        "track",
        "wide",
        35,
        18,
        8,
        1.1,
        "Follow the courier east as the towers drop away.",
    ),
    (
        "none",
        "idle",
        "crane",
        "wide",
        28,
        -16,
        8,
        1.0,
        "The ridge cuts a dark line through the first violet sky.",
    ),
    (
        "drone",
        "travel",
        "track",
        "medium",
        42,
        20,
        8,
        1.1,
        "The courier traces the ridge, barely clearing the pass.",
    ),
    (
        "drone",
        "rise",
        "orbit",
        "close",
        59,
        -25,
        6,
        1.3,
        "Swing beneath the drone as it climbs into cold light.",
    ),
    (
        "drone",
        "depart",
        "crane",
        "wide",
        32,
        21,
        8,
        1.2,
        "Crest the divide and let the small amber light disappear below.",
    ),
    (
        "tree",
        "idle",
        "dolly",
        "wide",
        35,
        -10,
        8,
        1.0,
        "Green swallows the horizon. A solitary tree marks the route.",
    ),
    (
        "drone",
        "travel",
        "track",
        "medium",
        50,
        10,
        7,
        1.15,
        "Track the seed between shafts of daylight.",
    ),
    (
        "drone",
        "pulse",
        "orbit",
        "close",
        72,
        22,
        6,
        1.5,
        "The pulse catches on the edge of the drone in the shade.",
    ),
    (
        "drone",
        "rise",
        "crane",
        "wide",
        30,
        -14,
        9,
        1.05,
        "Break above the treetops and find clear sky.",
    ),
    (
        "ship",
        "travel",
        "track",
        "wide",
        34,
        15,
        8,
        1.1,
        "A sailboat rides the last light toward a dark headland.",
    ),
    (
        "beacon",
        "idle",
        "static",
        "medium",
        54,
        0,
        6,
        0.78,
        "The lighthouse stands dark against the setting sun.",
    ),
    (
        "ship",
        "arrive",
        "dolly",
        "medium",
        61,
        -13,
        7,
        0.92,
        "Close the distance as the boat drifts toward the rocks.",
    ),
    (
        "drone",
        "travel",
        "crane",
        "wide",
        33,
        14,
        9,
        1.1,
        "The courier races along the shore before night falls.",
    ),
    (
        "drone",
        "arrive",
        "track",
        "medium",
        45,
        20,
        7,
        1.0,
        "The courier slows above the landing on the point.",
    ),
    (
        "drone",
        "pulse",
        "dolly",
        "close",
        78,
        6,
        6,
        1.65,
        "Move into the last bright heartbeat of the seed.",
    ),
    (
        "beacon",
        "rise",
        "crane",
        "medium",
        42,
        -18,
        7,
        1.2,
        "Follow the tower upward to the empty lantern.",
    ),
    (
        "beacon",
        "pulse",
        "orbit",
        "wide",
        36,
        25,
        10,
        1.85,
        "The seed takes hold. The beacon blinks twice and stays alight.",
    ),
    (
        "ship",
        "depart",
        "orbit",
        "medium",
        49,
        -21,
        7,
        1.15,
        "The sail turns out of danger into the first warm light.",
    ),
    (
        "drone",
        "depart",
        "track",
        "wide",
        38,
        16,
        7,
        0.72,
        "The little courier slips away over the water.",
    ),
    (
        "beacon",
        "pulse",
        "dolly",
        "medium",
        51,
        12,
        6,
        1.35,
        "A fresh sweep of gold answers the sunrise.",
    ),
    (
        "beacon",
        "idle",
        "static",
        "wide",
        30,
        0,
        10,
        1.18,
        "Hold the headland and the horizon together as the title settles.",
    ),
)

# Extra inserts extend the same arc to 40 shots without repeating a shot verbatim.
_INSERTS = {
    0: (
        "none",
        "idle",
        "static",
        "medium",
        62,
        0,
        5,
        0.65,
        "Hold on the dark slits between towers.",
    ),
    1: (
        "drone",
        "idle",
        "orbit",
        "medium",
        47,
        -24,
        6,
        1.0,
        "Circle the hovering courier before its first pulse.",
    ),
    3: (
        "none",
        "idle",
        "dolly",
        "wide",
        30,
        9,
        5,
        0.8,
        "The empty streets recede behind us.",
    ),
    4: (
        "drone",
        "arrive",
        "track",
        "wide",
        38,
        9,
        7,
        1.2,
        "A moving point reaches the foot of the mountains.",
    ),
    5: (
        "none",
        "idle",
        "static",
        "medium",
        70,
        0,
        5,
        1.0,
        "Compress the folds of the high pass.",
    ),
    7: (
        "none",
        "idle",
        "dolly",
        "wide",
        34,
        8,
        6,
        1.25,
        "Drift out over the far side of the ridge.",
    ),
    8: (
        "tree",
        "idle",
        "orbit",
        "close",
        62,
        19,
        5,
        0.95,
        "Catch a narrow seam of daylight behind the trunk.",
    ),
    9: (
        "drone",
        "arrive",
        "dolly",
        "medium",
        45,
        -8,
        6,
        1.08,
        "The courier comes to a stop in deep shade.",
    ),
    10: (
        "tree",
        "idle",
        "crane",
        "medium",
        46,
        9,
        6,
        1.2,
        "Look up from the roots to a break in the canopy.",
    ),
    12: (
        "none",
        "idle",
        "crane",
        "wide",
        28,
        -15,
        5,
        1.0,
        "Lift above the channel toward the headland.",
    ),
    13: (
        "beacon",
        "idle",
        "dolly",
        "close",
        77,
        6,
        5,
        0.61,
        "Hold on the dark glass of the lantern.",
    ),
    15: (
        "none",
        "idle",
        "static",
        "wide",
        38,
        0,
        7,
        0.85,
        "The last color leaves the water.",
    ),
    16: (
        "beacon",
        "idle",
        "dolly",
        "wide",
        31,
        -9,
        6,
        0.89,
        "The lighthouse looms against the stars.",
    ),
    18: (
        "beacon",
        "idle",
        "static",
        "close",
        65,
        0,
        5,
        0.82,
        "Wait a breath at the rim of the lantern.",
    ),
    20: (
        "ship",
        "travel",
        "track",
        "wide",
        38,
        15,
        6,
        1.08,
        "The sail clears the headland.",
    ),
    21: (
        "none",
        "idle",
        "crane",
        "wide",
        29,
        -10,
        6,
        1.24,
        "Rise above the now empty sea.",
    ),
}


def defaults(seconds=180):
    count = _count(seconds)
    if count <= 24:
        selected = (
            [23] if count == 1 else [round(i * 23 / (count - 1)) for i in range(count)]
        )
        inserts = set()
    else:
        selected = range(24)
        inserts = {
            list(_INSERTS)[int((i + 0.5) * len(_INSERTS) / (count - 24))]
            for i in range(count - 24)
        }
    shots = []
    for i in selected:
        chapter, location, time, rim, key, backdrop = _CHAPTERS[i // 4]
        for row in [_SAMPLE[i], _INSERTS[i]] if i in inserts else [_SAMPLE[i]]:
            subject, action, move, framing, lens, angle, duration, power, beat = row
            shots.append(
                {
                    "chapter": chapter,
                    "location": location,
                    "time": time,
                    "rim": rim,
                    "key": key,
                    "backdrop": backdrop,
                    "subject": subject,
                    "action": action,
                    "move": move,
                    "framing": framing,
                    "lens": lens,
                    "angle": angle,
                    "seconds": duration,
                    "power": power,
                    "beat": beat,
                    "title": "",
                }
            )
    shots[-1]["title"] = "THE LAST BEACON"
    return _fit(shots, seconds)


def _schema(model):
    spec = model.model_json_schema()
    return {
        key: {
            k: v
            for k, v in definition.items()
            if k not in ("title", "default")
            and (k != "pattern" or definition.get("pattern") == r"^#[0-9a-fA-F]{6}$")
        }
        for key, definition in spec["properties"].items()
        if key not in ("camera_overrides", "capture")
    }


def _object(properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _array(properties, count):
    return {
        "type": "array",
        "items": _object(properties),
        "minItems": count,
        "maxItems": count,
    }


def _subjects(note, existing, cast):
    roles = PEOPLE if len(cast) >= 2 else PEOPLE[: len(cast)]
    choices = [s for s in SUBJECTS if s not in PEOPLE or s in roles]
    custom = {s["subject"] for s in existing if s["subject"] not in SUBJECTS}
    if ".glb" in note.lower():
        for entry in director.ASSETS.iterdir():
            if entry.suffix == ".glb" and entry.name.lower() in note.lower():
                custom.add(entry.name)
    for name in sorted(custom):
        director.inspect_asset(name)
        choices.append(name)
    return choices


def _ask(prompt, schema, parse, stats):
    for attempt in range(2):
        text, metrics = director.request(prompt, schema)
        stats["model"] = metrics["model"]
        stats["seconds"] = round(stats["seconds"] + metrics.get("seconds", 0), 2)
        stats["tokens"] += metrics.get("tokens") or 0
        stats["calls"] += 1
        try:
            return parse(json.loads(text))
        except (ValueError, TypeError, KeyError) as exc:
            if attempt:
                raise
            prompt += f"\nCorrect the following error and return the entire requested object again: {str(exc)[:380]}"


def _subjects_prompt(choices):
    return (
        "Use only the available sets city, mountains, forest, coast, desert, space or studio. "
        "Subjects: "
        + ", ".join(choices)
        + ". Use ship for a sailboat on the coast or a spacecraft elsewhere. "
        "A beacon on the coast is a lighthouse. Use none for landscapes. "
        + craft.TOOLS
        + craft.COVERAGE
    )


def _words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def _good(text, limit, min_words=1):
    if (
        not isinstance(text, str)
        or not 1 <= len(text) <= limit
        or not text.isprintable()
    ):
        return False
    words = _words(text)
    if len(words) < min_words or not any(any(c.isalpha() for c in w) for w in words):
        return False
    plain = " ".join(words)
    return (
        plain
        not in {
            "title",
            "heading",
            "chapter heading",
            "chapter",
            "name",
            "beat",
            "none",
            "null",
            "na",
            "n a",
            "string",
            "untitled",
            "tbd",
            "placeholder",
            "unknown",
        }
        and sum(map(len, words)) >= max(2, len(text) // 3)
        and not re.fullmatch(r"(?:chapter|shot|beat|scene|part) \d+", plain)
        and not re.search(r"(.)\1{4,}", text)
        and not re.search(r"\b(\w+)(?:\s+\1){2,}\b", plain)
        and not re.search(r"[,;.!?]{4,}", text)
    )


def _heading(event):
    skip = {
        "a",
        "an",
        "the",
        "in",
        "by",
        "for",
        "to",
        "as",
        "from",
        "on",
        "over",
        "across",
        "past",
        "of",
        "toward",
        "through",
        "with",
        "into",
        "at",
        "it",
        "is",
        "and",
        "its",
        "this",
        "that",
        "we",
        "our",
        "then",
    }
    words = [
        word
        for word in _words(event)
        if word not in skip and len(word) > 1 and not word.isnumeric()
    ]
    return " ".join(words[:2]).title()[:26].strip() or "Horizon"


def _film_title(text, note, event):
    if re.search(
        r"\b(?:without (?:a )?title|no titles?|omit (?:the )?title)\b",
        note,
        re.IGNORECASE,
    ):
        return ""
    if _good(text, 28):
        return text.strip()
    named = re.search(
        r"\b(?:called|titled|named)\s+[\x22“]?([^.,!?“”\x22\n]{2,28})(?=[.,!?“”\x22\n]|$)",
        note,
        re.IGNORECASE,
    )
    if named and _good(named[1], 28):
        return named[1].strip()
    return _heading(event).upper()[:28]


def _chapters(chapters, note):
    seen = set()
    cleaned = []
    for i, chapter in enumerate(chapters):
        event = chapter.get("event")
        if not _good(event, 200, 3):
            event = " ".join(note.split())[:200]
        name = chapter.get("chapter", "")
        if not _good(name, 64) or tuple(_words(name)) in seen:
            name = f"{i + 1:02} / {_heading(event)}"
            if tuple(_words(name)) in seen:
                name = f"{i + 1:02} / {_heading(event)} (reprise)"
        seen.add(tuple(_words(name)))
        cleaned.append(
            Chapter.model_validate(
                {**chapter, "event": event, "chapter": name}
            ).model_dump()
        )
    return cleaned


def _shot_beat(row, seen, number):
    beat = row.get("beat")
    if not _good(beat, 200, 3) or tuple(_words(beat)) in seen:
        location = row["location"]
        subject = row["subject"]
        subject = "landscape" if subject == "none" else Path(subject).stem[:28]
        action = {
            "idle": "holds still",
            "travel": "crosses the frame",
            "depart": "moves out of view",
            "rise": "climbs into view",
            "arrive": "comes to rest",
            "pulse": "pulses with light",
        }[row["action"]]
        beat = f"{row['framing'].capitalize()} view of the {location} at {row['time']}. The {subject} {action}."
        if tuple(_words(beat)) in seen:
            beat = f"Shot {number} / {beat}"
    seen.add(tuple(_words(beat)))
    return beat


def _staging(shot, cast):
    """Resolve clearly described motion when a model leaves a human at rest.

    The director can always override these generated defaults in the inspector.
    """
    if shot["subject"] not in PEOPLE:
        if "gesture" in shot:
            shot["gesture"] = "rest"
        return shot
    if shot["subject"] == "pair" and not shot.get("performer"):
        # Old records may lack a role. Use a unique name at the start of
        # the beat if possible, and keep the default for ambiguous pairs.
        first = set(_words(shot["beat"])[:2]) - {"a", "the", "an"}
        owners = [
            role
            for role, actor in zip(PEOPLE, cast)
            if first.intersection(_words(actor["name"]))
        ]
        if len(owners) == 1:
            shot["performer"] = owners[0]
    if not shot.get("stand_in"):
        shot["stand_in"] = "Stylised performance. Check hand contacts and eyelines."
    if shot.get("gesture", "rest") == "rest":
        text = shot["beat"].casefold()
        if not re.search(r"\b(no|not|never|without|refuses|doesn.t)\b", text):
            for gesture, pattern in (
                ("nod", r"\bnod(?:s|ding|ded)?\b"),
                (
                    "reach",
                    r"\b(reach(?:es|ing|ed)?|(?:extend|offer|raise|hold)\w* (?:\w+ ){0,3}(?:palm|arm|hand)s?)\b",
                ),
                (
                    "turn",
                    r"\b(turns? (?:toward|away|around|her head|his head|their head)|glances?|looks? (?:back|away))\b",
                ),
            ):
                if re.search(pattern, text):
                    shot["gesture"] = gesture
                    break
    return shot


def _plan(note, count, seconds, style, stats, draft=None, packet=None, direction=None):
    n = (count + 3) // 4
    sizes = [count // n + int(i < count % n) for i in range(n)]
    properties = _schema(Chapter)
    # Let the model describe an event before naming it.
    properties = {"event": properties["event"], **properties}
    properties["chapter"]["minLength"] = 3
    looks = list(craft.LOOKS) if style == "auto" else [style]
    if direction:
        looks = ["natural"]
    narrative = _schema(Treatment)
    if draft:
        narrative.pop("story")
    for field in narrative.values():
        # Token masking at a string limit can cut a sentence mid-word.
        # Let the writer finish, then validate length and retry if necessary.
        field.pop("maxLength", None)
    narrative["cast"] = {
        "type": "array",
        "items": _object(_schema(Actor)),
        "maxItems": 2,
    }
    schema = _object(
        {
            "title": _schema(Shot)["title"],
            "treatment": _object(narrative),
            "chapters": _array(properties, n),
            "look": {"type": "string", "enum": looks},
        }
    )

    def parse(result):
        chapters = result["chapters"]
        if not isinstance(chapters, list) or len(chapters) != n:
            raise ValueError(f"Return exactly {n} chapters")
        chapters = _chapters(chapters, note)
        if draft:
            result["treatment"]["story"] = draft
        treatment = Treatment.model_validate(result["treatment"]).model_dump(
            exclude_unset=True
        )
        if result["look"] not in looks:
            raise ValueError("Use a permitted preview look")
        title = _film_title(result.get("title"), note, chapters[0]["event"])
        if not all(
            _good(value, 1100)
            for k, value in treatment.items()
            if k != "cast" and not (draft and k == "story")
        ):
            raise ValueError(
                "Write specific, single-paragraph directions in every field"
            )
        if len({tuple(_words(c["event"])) for c in chapters}) != n:
            raise ValueError("Give every chapter a distinct event")
        return dict(treatment, title=title, look=result["look"]), chapters

    outline = (
        f"Develop a {seconds}-second film in exactly {n} chapters for {count} shots. "
        "Write a specific short title or an empty string if requested. "
        "Each chapter needs a distinct short heading and one concrete event. "
        + craft.STORY
        + (
            (
                "Custom direction. The look field is only the underlying renderer. Design all assets and staging from "
                + json.dumps(
                    {
                        k: direction.get(k)
                        for k in (
                            "brief",
                            "reason",
                            "actors",
                            "objects",
                            "palette",
                            "values",
                        )
                    }
                )
            )
            if direction
            else craft.LOOK_GUIDE + f"Available preview looks: {looks}. "
        )
        + "\nBrief: "
        + note
    )
    outline += research.context(packet)
    if draft:
        outline += (
            "\nDirector-approved story. Keep its cast, events and ending. Plan coverage for this exact text.\n"
            + draft
        )
    treatment, chapters = _ask(outline, schema, parse, stats)
    return treatment, chapters, sizes


def develop(note, seconds=180, style="auto", draft=None, packet=None, direction=None):
    """Write the story before considering any limits of the 3D library."""
    if not isinstance(note, str) or not note.strip() or len(note) > 4000:
        raise ValueError("Provide a brief of 1 to 4000 characters")
    if draft is not None and (
        not isinstance(draft, str) or not 12 <= len(draft.strip()) <= 1100
    ):
        raise ValueError("Use 12–1100 characters for the draft")
    if style not in ("auto", *craft.LOOKS):
        raise ValueError("Unknown preview look")
    count = _count(seconds, note)
    stats = {"model": director.MODEL, "seconds": 0, "tokens": 0, "calls": 0}
    treatment, chapters, sizes = _plan(
        note,
        count,
        seconds,
        style,
        stats,
        draft,
        packet,
        **({"direction": direction} if direction else {}),
    )
    return {
        "treatment": treatment,
        "chapters": chapters,
        "sizes": sizes,
        "stats": stats,
    }


def dialogue_pass(shots, note, treatment, stats):
    """An explicitly requested spoken exchange may be absent in the initial shot list."""
    roles = list(PEOPLE[: len(treatment.get("cast", []))]) + ["narrator"]
    schema = _object(
        {
            "lines": {
                "type": "array",
                "minItems": 1,
                "maxItems": min(6, len(shots)),
                "items": _object(
                    {
                        "shot": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": len(shots),
                        },
                        "speaker": {"type": "string", "enum": roles},
                        "text": {"type": "string", "minLength": 1, "maxLength": 150},
                    }
                ),
            }
        }
    )

    def parse(raw):
        result = {}
        for line in raw["lines"]:
            idx = line["shot"] - 1
            if (
                not 0 <= idx < len(shots)
                or idx in result
                or line["speaker"] not in roles
            ):
                raise ValueError("Choose unique valid shot numbers and speakers")
            if (
                not line["text"].strip()
                or len(line["text"].split()) > shots[idx]["seconds"] * 2
            ):
                raise ValueError(
                    "Keep each line to under two words per second of shot duration"
                )
            result[idx] = line
        if not result:
            raise ValueError("Provide the requested lines")
        return result

    context = [
        (i + 1, s["seconds"], s["subject"], s["beat"]) for i, s in enumerate(shots)
    ]
    prompt = f"Supply only the requested spoken lines. One speaker per shot. Use exact supplied lines where possible, two words per second maximum. Choose shots where the speaker is visible for dialogue. Brief {note}. Cast {treatment.get('cast')}. Shots (number, seconds, subject, beat) {context}"
    for idx, line in _ask(prompt, schema, parse, stats).items():
        shots[idx].update(dialogue=line["text"], speaker=line["speaker"])
        if shots[idx].get("sound") == "silence":
            shots[idx]["sound"] = "ambience"


def design(
    note,
    shots=None,
    index=None,
    seconds=180,
    progress=None,
    *,
    style="auto",
    treatment=None,
    draft=None,
    packet=None,
    direction=None,
):
    """Plan a new film, or revise one zero-based shot and preserve every other shot."""
    if not isinstance(note, str) or not note.strip() or len(note) > 4000:
        raise ValueError("Provide a brief of 1 to 4000 characters")
    _count(seconds)
    old = validate(shots) if shots is not None else []
    stats = {"model": director.MODEL, "seconds": 0, "tokens": 0, "calls": 0}
    fields = _schema(Shot)
    if index is not None:
        choices = _subjects(note, old, (treatment or {}).get("cast", []))
        fields["subject"] = {"type": "string", "enum": choices}
        if type(index) is not int or not 0 <= index < len(old):
            raise ValueError("Select an existing shot")
        duration = seconds - sum(s["seconds"] for i, s in enumerate(old) if i != index)
        if not 2 <= duration <= 15:
            raise ValueError(
                "The requested runtime needs changes to more than one shot"
            )
        fields["seconds"] = {"type": "integer", "enum": [duration]}
        context = old[max(0, index - 1) : index + 2]
        prompt = (
            f"Revise shot {index + 1} of {len(old)} only, preserving every unrelated control, "
            f"chapter, and surrounding continuity. This shot lasts {duration} seconds. "
            + _subjects_prompt(choices)
            + research.context(packet)
            + f"\nOriginal treatment: {json.dumps(treatment)}. Current preview look: {style}."
            + f"\nNeighbourhood for continuity: {json.dumps(context)}\n"
            + f"Replace this one record: {json.dumps(old[index])}\nDirector's change: {note}"
        )

        def replace(result):
            current = old[index]
            for label, limit, min_words in (
                ("beat", 200, 3),
                ("chapter", 64, 1),
                ("title", 28, 1),
            ):
                if label == "title" and result.get("title") == "":
                    continue
                if not _good(result.get(label), limit, min_words):
                    result[label] = current[label]
            if any(
                _words(result["beat"]) == _words(prev["beat"])
                for j, prev in enumerate(old)
                if j != index
            ):
                result["beat"] = current["beat"]
            shot = Shot.model_validate({**current, **result}).model_dump(
                exclude_unset=True
            )
            if shot["subject"] not in choices:
                raise ValueError("Select an available subject")
            if shot["beat"] != current["beat"] and "gesture" not in note.casefold():
                _staging(shot, (treatment or {}).get("cast", []))
            shot["seconds"] = duration
            if shot == old[index]:
                raise ValueError("The revision must change the requested shot")
            for field in ("capture", "camera_overrides"):
                if field in current:
                    shot[field] = current[field]
            revised = old.copy()
            revised[index] = shot
            return validate(revised)

        return _ask(prompt, _object(fields), replace, stats), stats

    count = _count(seconds, note)
    if progress:
        progress(phase="Qwen4 · writing the story and planning its look")
    plan = develop(
        note,
        seconds,
        style,
        draft,
        packet,
        **({"direction": direction} if direction else {}),
    )
    treatment, chapters, sizes = plan["treatment"], plan["chapters"], plan["sizes"]
    stats = plan["stats"]
    stats["treatment"] = treatment
    title = treatment["title"]
    choices = _subjects(note, old, treatment["cast"])
    fields["subject"] = {"type": "string", "enum": choices}
    # Keeping the chapter palette outside the shot request reduces token cost and
    # makes the color script shared across close-ups and their establishing shots.
    for name in ("chapter", "title", "key", "rim", "backdrop"):
        fields.pop(name)
    arc = [c["event"] for c in chapters]
    film = []
    for i, (chapter, size) in enumerate(zip(chapters, sizes)):
        if progress:
            progress(
                phase=f"Qwen4 · chapter {i + 1} of {len(chapters)} · {chapter['chapter']}"
            )
        schema = _object({"shots": _array(fields, size)})
        prompt = (
            f"Storyboard chapter {i + 1} of {len(chapters)} for the short film {title!r}. "
            f"Return exactly {size} shots of this chapter ONLY, each averaging {seconds / count:.1f}s. "
            "Each beat describes "
            "one new image in 18 words or fewer. Match subject, location and time to the event. "
            "Use pulse to light a beacon, travel for movement across the frame, and idle for stillness. "
            "Angle is degrees, power is lighting intensity. "
            + _subjects_prompt(choices)
            + f"\nTreatment: {json.dumps(treatment)}"
            + f"\nFull story for context: {json.dumps(arc)}"
            + f"\nThis chapter: {json.dumps(chapter)}"
            + f"\nPrior shot: {json.dumps(film[-1] if film else None)}"
            + f"\nOriginal brief: {note}"
            + research.context(packet)
            + (
                "\nThe supplied treatment story is approved and overrides earlier plot ideas."
                if draft
                else ""
            )
            + (
                "\nCover the entire story including the setup and outcome in this batch."
                if len(chapters) == 1
                else ""
            )
        )

        def parse_batch(result, expected=size, palette=chapter):
            batch = result["shots"]
            if not isinstance(batch, list) or len(batch) != expected:
                raise ValueError(f"Return {expected} individual shots")
            fixed = {k: v for k, v in palette.items() if k != "event"}
            designs = []
            seen = {tuple(_words(s["beat"])) for s in film}
            for row in batch:
                beat = _shot_beat(row, seen, len(film) + len(designs) + 1)
                if re.search(
                    r"\b(no (?:dialogue|speech|talking|voices?)|wordless|silent film)\b",
                    note,
                    re.IGNORECASE,
                ):
                    row["dialogue"] = ""
                shot = Shot.model_validate({**row, **fixed, "beat": beat, "title": ""})
                if shot.subject not in choices:
                    raise ValueError("Select a subject from the available set")
                design = shot.model_dump(exclude_unset=True)
                designs.append(_staging(design, treatment["cast"]))
            return designs

        film.extend(_ask(prompt, schema, parse_batch, stats))
    if (
        not any(s.get("dialogue") for s in film)
        and re.search(
            r"\b(dialogue|spoken|conversation|exchange|narrat(?:or|ion)|voice[- ]?over)\b",
            note,
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(no|without|avoid|zero) (?:spoken )?(?:dialogue|speech|narration|voices?|conversation|lines?)\b|\b(wordless|silent film)\b",
            note,
            re.IGNORECASE,
        )
    ):
        if progress:
            progress(phase="Qwen4 · checking requested lines")
        dialogue_pass(film, note, treatment, stats)
    film[-1]["title"] = title
    return _fit(film, seconds), stats


# 24 kHz synthesis, linearly interpolated to 48 kHz PCM for the video timeline.
_RATE = 24_000
# Open voicings, beginning in D minor and resolving to D major at first light.
_CHORDS = (
    (73.416, 110.00, 146.83, 174.61, 329.63),
    (58.270, 116.54, 146.83, 220.00, 349.23),
    (87.307, 130.81, 164.81, 220.00, 293.66),
    (49.000, 98.000, 146.83, 174.61, 293.66),
    (55.000, 110.00, 164.81, 220.00, 293.66),
    (73.416, 110.00, 146.83, 185.00, 329.63),
)
# Filter cutoff, wind level and resonant frequency for each setting.
_AIR = {
    "coast": (0.22, 0.19, 114),
    "mountains": (0.055, 0.145, 349),
    "forest": (0.32, 0.084, 659),
    "desert": (0.080, 0.155, 247),
    "city": (0.040, 0.12, 60),
    "space": (0.005, 0.034, 98),
    "studio": (0.020, 0.027, 147),
}


def _chime(track, at, hz, strength, attack, decay, bend=0):
    """A point of light with an inharmonic glint, plus its first reflection."""
    first = round(at * _RATE)
    size = min(len(track) - first, round(decay * 6 * _RATE))
    for n in range(size):
        t = n / _RATE
        phase = tau * (hz * t + bend * (1 - exp(-13 * t)))
        color = sin(phase) + 0.32 * sin(phase * 2.008) + 0.14 * sin(phase * 3.014)
        track[first + n] += strength * (1 - exp(-t / attack)) * exp(-t / decay) * color


def _cues(shot, chord, idx):
    n = shot["seconds"]
    track = array("f", [0.0]) * (n * _RATE)
    # The falling third from the courier's motif returns an octave lower in the beam.
    if shot["action"] == "pulse":
        lighthouse = shot["subject"] == "beacon"
        onsets = (0.37, 0.63) if lighthouse else (0.25, 0.5, 0.75)
        notes = (293.665, 220.0) if lighthouse else (587.33, 440.0, 659.255)
        for u, hz in zip(onsets, notes):
            _chime(track, n * u, hz, 0.18, 0.008, 0.69 if lighthouse else 0.32, 1.3)
            _chime(track, n * u, hz / 4, 0.17, 0.005, 0.49)
    elif shot["action"] == "arrive":
        _chime(track, n * 0.70, chord[0], 0.23, 0.004, 0.31, 1.6)
    elif shot["action"] in {"rise", "depart"}:
        _chime(track, n * 0.17, chord[3], 0.092, 0.08, 0.72, -4)
    if shot["location"] == "forest":
        _chime(track, n * 0.14, 1568, 0.026, 0.03, 0.09, -7)
        _chime(track, n * 0.14 + 0.18, 1318, 0.021, 0.01, 0.14, -3)
    elif shot["location"] == "coast" and shot["subject"] == "ship":
        _chime(track, n * 0.23, 110, 0.055, 0.31, 1.2)
    if shot["action"] != "pulse":
        # Syncopated glass notes move between the chord tones.
        for j, pos in enumerate((0.12, 0.45, 0.73)):
            hz = chord[2 + ((idx + j) % 3)]
            _chime(track, n * pos, hz * (2 if j == 1 else 1), 0.067, 0.045, 0.83)
    return track


def score(path, shots):
    """Write a continuous 48 kHz stereo score with sample-aligned location cues."""
    shots = validate(shots)
    chapters = list(dict.fromkeys(s["chapter"] for s in shots))
    total = sum(s["seconds"] for s in shots)
    prev_l = prev_r = slow = fast = elapsed = 0
    out = path if hasattr(path, "write") else str(path)
    with wave.open(out, "wb") as wav:
        wav.setparams((2, 2, _RATE * 2, 0, "NONE", "NONE"))
        for idx, s in enumerate(shots):
            duration = s["seconds"]
            section = chapters.index(s["chapter"]) if len(chapters) > 1 else idx
            chord = (
                _CHORDS[-1]
                if idx == len(shots) - 1
                else _CHORDS[section % len(_CHORDS)]
            )
            cues = _cues(s, chord, idx)
            root, fifth, mid, third, high = [tau * hz for hz in chord]
            place = s["location"]
            cutoff, level, hum = _AIR[place]
            hum *= tau
            city = place == "city"
            coast = place == "coast"
            rotor = s["subject"] == "drone"
            moving = s["action"] in {"travel", "rise", "depart", "arrive"}
            rng = Random(f"beacon-{idx}-{place}")
            pcm = array("h")
            put = pcm.append
            delay = round(0.198 * _RATE)
            mix = s.get("sound", "score")
            crossfade = (idx and shots[idx - 1].get("sound", "score") != "score") or (
                idx + 1 < len(shots) and shots[idx + 1].get("sound", "score") != "score"
            )
            if mix == "silence":
                prev_l = prev_r = 0
            for i, cue in enumerate(cues):
                x = i / _RATE
                t = elapsed + x
                u = x / duration
                curve = sin(0.5 * tau * u)
                fade = min(1, x * 2.5, (duration - x) * 2.5)
                # Unbroken D/A pedal across all edits. New harmony breathes in at each cut.
                swell = 0.62 + 0.38 * curve
                pedal = 0.052 * sin(461.289 * t) + 0.043 * sin(
                    tau * 110 * t + 0.36 * sin(t * 0.43)
                )
                pad = (
                    0.09 * sin(root * t)
                    + 0.042 * sin(fifth * t)
                    + 0.042 * sin(mid * t + 0.55 * sin(t))
                )
                pad += 0.033 * sin(third * t) + 0.019 * sin(high * t + sin(0.55 * t))
                fast += cutoff * (rng.random() - 0.5 - fast)
                slow += 0.006 * (fast - slow)
                wash = 0.56 + 0.43 * sin(t * (1.35 if coast else 0.93))
                air = level * wash * (fast - slow) + (0.042 if city else 0.013) * sin(
                    hum * t + 0.5 * wash
                )
                # A passing motor arcs across the stereo field with the drone.
                pan = (2 * u - 1) if moving else 0.18 * sin(t)
                motor = 0
                if rotor:
                    motor = (0.011 + 0.025 * curve) * sin(
                        tau * (106 * x + 7 * duration * u * (1 - u)) + 1.2 * sin(t * 22)
                    )
                echo = 0.22 * cues[i - delay] if i >= delay else 0
                center = pedal + fade * (pad * swell + air + motor + cue + echo)
                side = fade * (
                    0.026 * sin(1.003 * third * t)
                    + 0.38 * air
                    + motor * pan
                    + 0.7 * echo
                )
                if mix == "ambience":
                    center, side = (
                        fade * (air + motor),
                        fade * (0.38 * air + motor * pan),
                    )
                elif mix == "silence":
                    center = side = 0
                elif crossfade:
                    center *= min(1, x * 14, (duration - x) * 14)
                gain = 30400 * min(1, t * 0.85, max(0, total - t - 1 / _RATE) * 0.64)
                left = round(gain * tanh(center + side))
                right = round(gain * tanh(center - side))
                put((left + prev_l) // 2)
                put((right + prev_r) // 2)
                put(left)
                put(right)
                prev_l, prev_r = left, right
            if sys.byteorder != "little":
                pcm.byteswap()
            wav.writeframesraw(pcm.tobytes())
            elapsed += duration
