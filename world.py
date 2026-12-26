"""Translate independently editable art direction into a deterministic, local set bible.

The model supplies descriptions, never Blender code or file paths. The job carries
all resolved positions and state, so a later shot can render in isolation.
"""

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "assets" / "world" / "catalogue.json"
WEATHER = ("clear", "rain", "snow", "fog")
STATES = ("intact", "broken", "removed", "lit", "off")

# id -> synonyms, enclosing width/depth/height in metres, mounting surface
_LIBRARY = {
    "desk": (
        "worktable|table|desk|workbench|drafting table|worktop",
        (2.2, 0.82, 1.27),
        "floor",
    ),
    "shelf": (
        "shelves|shelf|shelving|bookcase|bookshelf|bookshelves|books|book rack",
        (1.66, 0.41, 2.45),
        "floor",
    ),
    "clock": ("clock|wall clock", (0.82, 0.16, 0.82), "wall"),
    "chair": ("seat|chair|stool", (0.56, 0.63, 0.96), "floor"),
    "bench": ("bench|benches|pew|seating", (2.35, 0.66, 0.97), "floor"),
    "counter": (
        "counter|bar|kitchen island|cabinet|cupboard|drawers",
        (2.75, 0.82, 1.27),
        "floor",
    ),
    "bed": ("bed|bedstead|mattress|bunk", (2.17, 1.45, 1.1), "floor"),
    "plant": (
        "plant|potted plant|fern|palm|houseplant|foliage|planter",
        (1.05, 1.05, 1.86),
        "floor",
    ),
    "luggage": (
        "luggage|suitcase|steamer trunk|travel trunk|baggage|travel case",
        (0.7, 0.33, 0.67),
        "floor",
    ),
    "light": (
        "lamp|pendant light|light fixture|chandelier|lantern|hanging light",
        (0.61, 0.61, 1.61),
        "ceiling",
    ),
    "art": (
        "painting|artwork|poster|framed picture|wall art|canvas|portrait",
        (1.48, 0.12, 0.97),
        "wall",
    ),
    "screen": (
        "monitor|screen|display|terminal|television|computer|tv",
        (1.67, 0.12, 0.96),
        "wall",
    ),
    "streetlight": (
        "lamppost|streetlamp|street lamp|streetlight|street light|lamp post",
        (0.62, 0.62, 3.65),
        "floor",
    ),
    "crate": ("crate|wooden box|pallet", (0.86, 0.74, 0.76), "floor"),
    "fence": ("fence|railing|railings|handrail|balustrade", (3.3, 0.18, 1.06), "floor"),
    "rails": (
        "railway|railroad|rail line|train tracks|rail tracks|rails|tramway|train platform",
        (35, 2.5, 0.3),
        "track",
    ),
    "board": (
        "departure board|arrivals board|timetable|train schedule|signboard",
        (2.8, 0.15, 1.16),
        "wall",
    ),
}

# Characteristic furnishings are a fallback, not a replacement for the brief.
# These can be mixed freely, e.g. a bed and a workbench inside a conservatory.
_ROOMS = {
    "station": (
        "station|train platform|tram stop|railway platform|train depot|railroad platform|subway platform",
        "bench clock rails board",
    ),
    "workshop": (
        "workshop|workroom|workbench|atelier|repair shop|maker space|garage|woodshop|machine shop",
        "desk shelf light chair crate",
    ),
    "cafe": (
        "cafe|café|coffee shop|coffeehouse|diner|restaurant|bar|tavern|pub|bakery|bistro",
        "counter shelf light chair plant",
    ),
    "apartment": (
        "apartment|flat|lounge|living room|sitting room|home|loft|parlor|parlour",
        "bench plant light art shelf",
    ),
    "bedroom": ("bedroom|dormitory|hotel room|nursery", "bed art light chair plant"),
    "kitchen": ("kitchen|pantry|galley|dining room", "counter shelf desk light chair"),
    "library": (
        "library|bookshop|bookstore|reading room|archive|study",
        "shelf desk chair light",
    ),
    "office": (
        "office|boardroom|newsroom|classroom|schoolroom|conference room",
        "desk chair shelf screen plant",
    ),
    "lab": (
        "lab|laboratory|spaceship interior|observatory|control room|cockpit|science station|medical room|spaceship bridge|space station",
        "counter screen desk light",
    ),
    "gallery": (
        "gallery|museum|exhibition|foyer|hallway|corridor|lobby|hall",
        "art bench plant",
    ),
    "warehouse": (
        "warehouse|factory|factory floor|hangar|depot|storage room|basement|shed",
        "crate light shelf",
    ),
    "greenhouse": (
        "greenhouse|conservatory|glasshouse|botanical garden",
        "plant bench desk",
    ),
    "room": (
        "room|interior|indoors|inside|cottage|house|hut|cabin interior|stage set",
        "",
    ),
}
_OUTDOORS = {
    "street": (
        "street|alley|sidewalk|avenue|boulevard|market square|plaza|crosswalk|roadway|roadside",
        "streetlight bench",
    ),
    "park": (
        "park|public garden|courtyard|playground|town garden",
        "bench streetlight",
    ),
    "pier": (
        "pier|jetty|boardwalk|wharf|quay|dockside|marina|promenade",
        "fence streetlight",
    ),
}
SETS = (*_ROOMS, *_OUTDOORS)
_SKIES = {
    "clear": "clear sky|dry weather|sun comes out|rain stops|snow stops|fog lifts|cloudless|sunny|clear skies|stops raining|stops snowing",
    "snow": "snow|snowing|blizzard|snowfall|snowflake|snowstorm|flurries|snowy",
    "rain": "rain|raining|rainy|rainstorm|downpour|drizzle|drizzling|thunderstorm|rainfall|raindrop",
    "fog": "mist|fog|haze|foggy|misty|hazy|smog",
}
_ON = "glows?|lights? up|turns? on|switches? on|illuminated|lit|glowing"
_OFF = "goes dark|turns? off|switches? off|extinguished|goes out|unlit|off|darkens?"
_BROKEN = (
    "breaks?|broken|smash(?:es|ed)?|shatter(?:s|ed)?|crack(?:s|ed)?|splinter(?:s|ed)?"
)
_REMOVED = (
    "gone|missing|disappears?|vanish(?:es)?|removed?|takes? away|carries away|stolen"
)
_RECOVERED = "repairs?|repaired|replaced?|restores?|restored|returns?|appears?|intact"
_CHANGE = (
    ("broken", _BROKEN),
    ("removed", _REMOVED),
    ("intact", _RECOVERED),
    ("off", _OFF),
    ("lit", _ON),
)
_LAMPS = ("streetlight", "light", "screen", "board")


def _seed(value):
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:4], "big")


def _matches(words, text):
    return re.finditer(r"\b(?:" + words + r")(?:s)?\b", text, re.IGNORECASE)


def _negative(text, match):
    return bool(
        re.search(
            r"\b(?:no|without|exclude|avoid|never|remove all)\s+(?:(?:any|a|an|the|visible|extra|other)\s+)?$",
            text[: match.start()],
            re.IGNORECASE,
        )
    )


def _mentions(words, text):
    return any(not _negative(text, m) for m in _matches(words, text))


def _local_entries():
    """Only an explicit, trusted manifest can opt an embedded GLB into auto-casting."""
    if not MANIFEST.is_file():
        return []
    from director import inspect_asset

    records = json.loads(MANIFEST.read_text(encoding="utf8"))
    if not isinstance(records, list) or len(records) > 128:
        raise ValueError("Use a list of up to 128 assets in the world catalogue")
    accepted = []
    seen = set(_LIBRARY)
    for row in records:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("id", "file", "tags", "license", "source", "sha256")
        ):
            raise ValueError("Incomplete world asset metadata")
        asset = row["id"]
        size = row.get("size")
        if (
            not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", asset)
            or asset in seen
            or not re.fullmatch(r"[\w .-]{1,128}\.glb", row["file"])
            or not re.fullmatch(r"[\w -]+(?:\|[\w -]+)*", row["tags"])
            or len(row["tags"]) > 256
            or not isinstance(size, list)
            or len(size) != 3
            or not all(
                type(n) in (float, int) and 0.05 <= n <= maximum
                for n, maximum in zip(size, (3.8, 1.5, 3.4))
            )
        ):
            raise ValueError(f"Invalid world asset {asset}")
        if inspect_asset(row["file"])["sha256"] != row["sha256"]:
            raise ValueError(
                f"Changed world asset {asset}. Review it before updating its digest."
            )
        seen.add(asset)
        accepted.append(
            {
                k: row[k]
                for k in ("id", "file", "tags", "license", "source", "sha256", "size")
            }
            | {"mount": "floor", "label": asset.replace("_", " ").title()}
            | {
                k: row[k][:220]
                for k in ("credit", "version")
                if isinstance(row.get(k), str)
            }
        )
    return accepted


def catalogue():
    return [
        {
            "id": asset,
            "label": asset.title(),
            "tags": tags,
            "mount": mount,
            "license": "MIT",
            "source": "Kinetic procedural geometry",
            "size": list(size),
        }
        for asset, (tags, size, mount) in _LIBRARY.items()
    ] + _local_entries()


def search(query):
    """Match full phrases first. Longer tag matches beat a shared keyword."""
    weights = []
    for entry in catalogue():
        tags = entry["tags"] + "|" + entry["id"]
        matches = [
            len(m.group()) for m in _matches(tags, query) if not _negative(query, m)
        ]
        if matches:
            weights.append((max(matches), entry))
    return [row for _, row in sorted(weights, key=lambda pair: -pair[0])]


def _kind(text, place):
    candidates = []
    groups = {**_ROOMS, **_OUTDOORS}
    for name, (tags, _) in groups.items():
        for m in _matches(tags, text):
            if name == "station" and re.search(
                r"\b(?:space|orbital|research|charging|radio|police|fire|gas|service|listening|science) $",
                text[: m.start()],
            ):
                continue
            if _negative(text, m):
                continue
            if (
                name in _ROOMS
                and place != "studio"
                and name != "station"
                and not re.search(r"\b(?:inside|indoors|interior)\b", text)
            ):
                # Outdoor shots can look *at* a building without being inside it.
                continue
            candidates.append((name == "room", -len(m.group()), m.start(), name))
    return min(candidates)[-1] if candidates else None


def _weather(text):
    changes = []
    for kind, tags in _SKIES.items():
        for m in _matches(tags, text):
            changes.append(
                (m.start(), len(m.group()), "clear" if _negative(text, m) else kind)
            )
    return max(changes)[-1] if changes else None


def _state(text, entry):
    changes = []
    nouns = entry["tags"] + "|" + entry["id"]
    for item in _matches(nouns, text):
        before = text[max(0, item.start() - 35) : item.start()]
        after = text[item.end() : item.end() + 32]
        for state, verbs in _CHANGE:
            if state in ("lit", "off") and entry["id"] not in _LAMPS:
                continue
            # Restrict changes to the neighbouring noun phrase. Do not break every
            # prop just because the words "breaks a clock" occur in the same beat.
            if re.search(
                r"\b(?:"
                + verbs
                + r")\s+(?:(?:the|a|her|his|their|old|wall|new)\s+){0,3}$",
                before,
            ):
                changes.append((item.start(), state))
            if re.match(
                r"\s+(?:(?:is|has|now|was|been|still|being|suddenly|remains|flickers|goes)\s+){0,3}(?:"
                + verbs
                + r")\b",
                after,
            ):
                changes.append((item.end(), state))
    return max(changes)[-1] if changes else None


def _props(name, text, registry):
    # Terrain vocabulary often overlaps with furniture names.
    text = re.sub(
        r"\b(?:railway|rail|track|gravel|river|sea|flower|stream|lake|ocean|forest|sand|rock|garden) beds?\b",
        "",
        text,
    )
    defaults = (_ROOMS | _OUTDOORS).get(name, ("", ""))[1].split()
    if re.search(
        r"\b(?:unfurnished|bare room|no (?:furniture|props|clutter)|empty room|empty interior|empty stage|no objects)\b",
        text,
    ):
        defaults = []
    direct = []
    for asset, entry in registry.items():
        if name not in _ROOMS and entry["mount"] in ("wall", "ceiling"):
            continue
        tags = entry["tags"] + "|" + asset
        if asset == "plant" and name not in _ROOMS:
            tags = "potted plant|potted fern|planter|houseplant"
        hits = list(_matches(tags, text))
        if not hits:
            continue
        if any(_negative(text, m) for m in hits):
            if asset in defaults:
                defaults.remove(asset)
            continue
        if asset == "light" and all(
            text[: m.start()].endswith("street ") for m in hits
        ):
            continue
        direct.append((min(m.start() for m in hits), asset))
    return list(dict.fromkeys([key for _, key in sorted(direct)] + defaults))


def _layout(assets, registry, interior):
    # Back and foreground lanes leave x -2..2 and y -0.75..0.75 free for actors.
    floor = []
    props = []
    wall_x = [1.32, 3.86, -3.92, 6.5, -6.5]
    for asset in assets:
        data = registry[asset]
        w, d, h = data["size"]
        if data["mount"] == "ceiling":
            x, y, z = 1.44, 1.18, 2.72
        elif data["mount"] == "wall":
            if not wall_x:
                continue
            x, y, z = wall_x.pop(0), 3.71, 1.75
        elif data["mount"] == "track":
            x, y, z = 0, 6.6, -0.35
        else:
            back = asset == "shelf" or h > 1.6
            xs = (
                [-3.58, 3.65, -5.75, 5.85, -1.5, 0, 1.55]
                if back
                else [0, -2.56, 2.68, -1.58, 1.58, 4.8, -4.8, -6.7, 6.7]
            )
            lanes = [3.29 - d / 2, 1.66] if back else [1.66, 3.29 - d / 2]
            if not interior:
                lanes = [2.1, 3.6]
            available = [
                (x, y)
                for y in lanes
                for x in xs
                if all(
                    abs(x - a) >= (u + w) / 2 + 0.13 or abs(y - b) >= (v + d) / 2 + 0.10
                    for a, b, u, v in floor
                )
            ]
            if not available:
                continue
            x, y = available[0]
            floor.append((x, y, w, d))
            z = 0
        prop = {"id": asset, "x": x, "y": round(y, 3), "z": z, "state": "intact"}
        if "file" in data:
            prop.update({k: data[k] for k in ("file", "size", "sha256")})
        props.append(prop)
    return props


def _dial(beat, design, source, prior):
    """Clock hands use seconds since twelve and signed seconds per real second."""
    time = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?!\d)")
    if prior is None:
        dial, rate = 36600, 1
        text = beat + " . " + design + " . " + source
    else:
        dial, rate = prior
        text = beat
    if clock := time.search(text):
        dial = int(clock[1]) % 12 * 3600 + int(clock[2]) * 60 + int(clock[3] or 0)
    if re.search(r"\b(clock|hands?|time)\b", text):
        if re.search(r"\b(backwards?|reverse[sd]?|reversing|counterclockwise)\b", text):
            rate = -1
        elif re.search(
            r"\b(frozen|stopped|stops?|stuck|motionless|fixed|still hands|never moves?)\b",
            text,
        ):
            rate = 0
        elif re.search(r"\b(ticks?|ticking|restarts?|resumes?|forward)\b", text):
            rate = 1
    return dial, rate


def plan(shots, treatment, note=""):
    """Resolve continuity before rendering. Does not modify the treatment or the brief."""
    registry = {v["id"]: v for v in catalogue()}
    bible = {"sets": {}, "catalogue": list(registry.values())}
    if not shots:
        return bible
    treatment = treatment or {}
    note = (note or "").casefold()
    context = " ".join(
        str(treatment.get(k, "")) for k in ("story", "continuity", "visual")
    ).casefold()
    seed = _seed(treatment.get("story") or note)
    # Discover furnishings throughout a location before first appearance. A cupboard
    # revealed on the reverse angle must already exist in the establishing shot.
    groups = {}
    timeline = []
    previous = {}
    for s in shots:
        place = s["location"]
        design = s.get("set_design", "").casefold()
        beat = s.get("beat", "").casefold()
        # An explicit @name lets two locations share a type without sharing props.
        tag = re.search(r"(?<!\w)@([a-z0-9_-]{1,32})\b", design)
        kind = (
            _kind(re.split(r"[,;:]", design)[0], place)
            or _kind(design, place)
            or _kind(beat, place)
        )
        if place != "studio":
            # A synopsis can mention every location, including a station or
            # street visited much later. Only local cues override landscapes.
            kind = kind or place
        elif not kind or kind == "room":
            kind = (
                previous.get(place)
                or _kind(note, place)
                or _kind(context, place)
                or kind
                or place
            )
        if kind == "studio" and re.search(
            r"\b(?:floor|wall|window|bed|chair|desk|furniture|table|sofa|shelves|counter)\b",
            f"{design} {beat} {note}",
        ):
            kind = "room"
        if (
            kind in _ROOMS
            and place != "studio"
            and kind != "station"
            and not re.search(r"\b(?:inside|indoors|interior)\b", f"{design} {beat}")
        ):
            kind = place
        if place == "studio" and re.search(
            r"\b(?:bare|empty|product|plain|minimal|seamless|photo|photography) studio\b|\bcyclorama\b",
            design
            if _kind(design, place) not in (None, "room")
            else f"{design} {beat} {note}",
        ):
            kind = "studio"
        if place == "space" and kind not in _ROOMS:
            kind = place
        previous[place] = kind
        key = f"{place}.{kind}" + ("." + tag[1] if tag else "")
        groups.setdefault(key, {"name": kind, "directions": []})["directions"].append(
            f"{design}. {beat}"
        )
        timeline.append((key, design, beat))
    for key, group in groups.items():
        name = group["name"]
        interior = name in _ROOMS
        text = " . ".join(group["directions"])
        if len(groups) == 1 and name in SETS:
            text += " . " + note + " . " + context
        assets = _props(name, text, registry) if name not in ("space", "studio") else []
        # An isolated landscape stays a landscape unless the brief asks for props.
        if name not in SETS and not re.search(
            r"\b(?:with|by|beside|near|past|around|alongside|under|behind|on|in front of|abandoned|old|stands?|sits?)\b",
            text,
        ):
            assets = []
        bible["sets"][key] = {
            "id": key,
            "name": name,
            "seed": _seed(f"{seed}:{key}"),
            "interior": interior,
            "props": _layout(assets, registry, interior),
            "aged": _mentions(
                "abandoned|ruined|dusty|rusty|rusted|weathered|dilapidated|worn|derelict|decaying|distressed",
                text,
            ),
            "window": not bool(
                re.search(
                    r"\b(?:windowless|no windows?|without (?:a )?windows?)\b", text
                )
            ),
        }
    state = {}
    skies = {}
    clocks = {}
    clock_source = note + ". " + context
    initial = "clear"
    if not any(
        _weather(direction)
        for group in groups.values()
        for direction in group["directions"]
    ):
        initial = (
            _weather(note)
            or (_weather(context) if len(groups) == 1 else None)
            or "clear"
        )
    for s, (key, design, beat) in zip(shots, timeline, strict=True):
        frame = deepcopy(bible["sets"][key])
        skies[key] = _weather(beat) or _weather(design) or skies.get(key, initial)
        frame["weather"] = skies[key] if frame["name"] != "space" else "clear"
        focus = []
        for prop in frame["props"]:
            asset = prop["id"]
            ref = key, asset
            status = _state(beat, registry[asset]) or _state(design, registry[asset])
            # A synopsis can describe an event that happens much later. Per-shot
            # actions take precedence over a global description of an initial state.
            if ref not in state:
                has_change = any(
                    _state(direction, registry[asset])
                    for direction in groups[key]["directions"]
                )
                state[ref] = (
                    _state(note, registry[asset])
                    if len(groups) == 1 and not has_change
                    else None
                ) or "intact"
            if status:
                state[ref] = status
            prop["state"] = state[ref]
            if asset == "clock":
                prior = clocks.get(key)
                dial, rate = _dial(beat, design, clock_source, prior)
                if prop["state"] == "broken":
                    rate = 0
                prop.update(dial=dial, rate=rate)
                clocks[key] = ((dial + rate * s.get("seconds", 0)) % 43200, rate)
            if prop["state"] != "removed":
                for match in _matches(registry[asset]["tags"] + "|" + asset, beat):
                    if not _negative(beat, match):
                        focus.append((match.start(), -len(match.group()), asset, prop))
                        break
        if focus:
            min(focus)[3]["focus"] = True
        s["world"] = frame
    return bible
