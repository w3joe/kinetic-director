"""Resolve recurring cast, choreography, object exchanges and offline motion clips."""

import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path

CLIPS = Path(__file__).resolve().parent / "assets" / "cast"
ROLES = ("lead", "partner")
PROPS = {
    "key": "key",
    "watch": "watch|timepiece|compass|locket|pendant",
    "cup": "mug|cup|coffee|tea",
    "ball": "ball|orb|sphere|marble",
    "letter": "card|envelope|letter|note|photograph|ticket|photo",
    "book": "book|journal|notebook|diary",
    "box": "parcel|package|box|gift",
    "phone": "phone|telephone|mobile|smartphone",
    "flower": "rose|flower|daisy|sunflower",
}
EMOTIONS = {
    "joy": "smil|laugh|giggl|delight|happ|grin|joy|cheer",
    "fear": "fear|scared|terrifi|panic|worr|trembl|afraid|anxio",
    "sorrow": "sad|sob|griev|tearful|weep|despair|cry|sorrow",
    "anger": "glare|angr|anger|furio|rage|scowl",
    "surprise": "surpris|startl|stun|shock|gasp|amaz|astonish",
    "doubt": "doubt|hesitat|suspici|skeptic|sceptic|puzzl|unsure",
    "calm": "peaceful|calm|relax|serene|content",
}
CAPTURE = re.compile(r"\[capture:([^\]]*)\]", re.IGNORECASE)


def _match(text, options, default):
    for name, pattern in options.items():
        if re.search(r"\b(?:" + pattern + r")\w*\b", text, re.IGNORECASE):
            return name
    return default


def _read_clip(slug):
    """Pack only the tracked joints the stage needs, capped at 15 seconds."""
    if not isinstance(slug, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", slug):
        raise ValueError("Use a simple motion clip name, e.g. [capture:wave]")
    path = CLIPS / (slug + ".json")
    try:
        if path.is_symlink() or path.stat().st_size > 8_000_000:
            raise ValueError("Use a local motion clip up to 8 MB")
        data = json.loads(path.read_text())
        fps, frames = data["fps"], data["frames"]
        if type(fps) not in (int, float) or not 1 <= fps <= 120:
            raise ValueError("Check motion clip frame rate (1–120 fps)")
        if not isinstance(frames, list) or not 1 <= len(frames) <= math.ceil(15 * fps):
            raise ValueError("Use 1 frame to 15 seconds of motion")
        poses = []
        for raw in frames:
            # MediaPipe world landmarks. In Blender Y is depth and Z is up.
            if len(raw) != 33:
                raise ValueError("Expected 33 world landmarks per pose")
            points = []
            for idx in (11, 13, 15, 23, 25, 27, 12, 14, 16, 24, 26, 28):
                point = raw[idx]
                if isinstance(point, dict):
                    point = [point[k] for k in "xyz"]
                x, y, z = point[:3]
                if any(
                    type(v) not in (int, float) or not -10 <= v <= 10 for v in (x, y, z)
                ):
                    raise ValueError("Expected finite metric coordinates")
                points.append([x, z, -y])
            poses.append(points)
        return {"name": slug, "fps": fps, "poses": poses}
    except (OSError, TypeError, KeyError, ValueError, IndexError) as exc:
        raise ValueError(
            f"Cannot load assets/cast/{slug}.json. Check the motion clip format."
        ) from exc


def _name_key(text):
    # A director may type a name without accents or use decomposed Unicode.
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(c)
    )


def _clauses(text, actors, fallback=None):
    """Keep stage directions local to their named subject, including paired shots."""
    lines = {r: [] for r in ROLES}
    if not actors:
        return {r: "" for r in ROLES}
    text = _name_key(text)
    names = {_name_key(a["name"]): r for r, a in zip(ROLES, actors)}
    pattern = re.compile(
        r"(?<!\w)(?:"
        + "|".join(sorted(map(re.escape, names), key=len, reverse=True))
        + r")(?!\w)",
        re.IGNORECASE,
    )
    for clause in re.split(r"[.!?;\n]+", text):
        # Keep the indirect object of a transfer with the person giving it.
        matches = [
            m
            for m in pattern.finditer(clause)
            if not re.search(
                r"\b(gives?|passes?|hands?|returns?|offers?|handing|passing|giving|to)\s+$",
                clause[: m.start()],
                re.IGNORECASE,
            )
        ]
        if not matches:
            for r in ROLES:
                if fallback in (r, "both"):
                    lines[r].append(clause)
        for i, m in enumerate(matches):
            stop = matches[i + 1].start() if i + 1 < len(matches) else len(clause)
            lines[names[m[0]]].append(clause[m.start() if i else 0 : stop])
    return {r: ". ".join(v) for r, v in lines.items()}


def _appearance(actor, relevant):
    name = actor["name"]
    clothes = _match(
        relevant,
        {
            "coat": "coat|trench|parka|jacket|overcoat",
            "suit": "suit|tuxedo|blazer",
            "hoodie": "hood|sweatshirt",
            "dress": "dress|gown|skirt",
            "apron": "apron|chef|baker|barista|mechanic|artisan",
        },
        "shirt",
    )
    return {
        "seed": int.from_bytes(
            hashlib.blake2s(name.encode(), digest_size=4).digest(), "big"
        ),
        "wardrobe": clothes,
        "mature": bool(
            re.search(
                r"\b(elder(?:ly)?|older|aged|senior|grand(?:mother|father)|old (?:man|woman)|wrinkled|[6-9]\d.year.old)\b",
                relevant,
                re.IGNORECASE,
            )
        ),
        "pendant": bool(
            re.search(r"\b(pendant|loupe|locket|medallion)\b", relevant, re.IGNORECASE)
        ),
        "glasses": bool(
            re.search(r"\b(glasses|spectacles|eyeglasses)\b", relevant, re.IGNORECASE)
        ),
        "scarf": bool(re.search(r"\b(scarf|muffler)\b", relevant, re.IGNORECASE)),
        "beard": bool(re.search(r"\b(beard\w*|goatee)\b", relevant, re.IGNORECASE)),
    }


def _choreography(beat, previous):
    """Separate a group action from the other actor's response."""

    def matches(pattern):
        return bool(re.search(pattern, beat, re.IGNORECASE))

    unison = matches(r"\b(unison|simultaneously|synchron\w+|together)\b")
    follow = matches(r"\b(mirror\w*|imitat\w*|mimic\w*|copies|follows?|echoes?)\b")
    arms = matches(r"\b(?:arms|both hands|hands overhead)\b")
    sweep = matches(r"\b(sweep\w*|swings?|arcs?|spread\w*|whips?)\b")
    conducting = matches(r"\b(conduct(?:s|ing|ed)?|baton\w*|beat(?:s|ing)? time)\b")
    gesture = ""
    if matches(r"\b(bows?|bowing|bends? forward)\b"):
        gesture = "bow"
    elif previous == "bow" and matches(r"\b(rises?|rising|straightens?)\b"):
        gesture = "recover"
    elif arms and matches(r"\b(lower\w*|slows?|drop\w*)\b"):
        gesture = "lower"
    elif sweep:
        gesture = "sweep"
    elif conducting:
        gesture = "conduct"
    elif arms and matches(r"\b(rais\w*|lift\w*|overhead|above)\b"):
        gesture = "raise"
    front = bool(gesture) or matches(
        r"\b(stare\w* ahead|face\w* forward|forward facing|look\w* ahead)\b"
    )
    group = (
        unison or follow or bool(gesture and matches(r"\b(both|pair)\s+(?!hands|arms)"))
    )
    return {
        "dance": gesture,
        "front": front,
        "group": group,
        "synchronous": unison,
        "two_arms": arms or gesture in ("bow", "recover"),
        "quick": matches(r"\b(fast\w*|quick\w*|rapid\w*|blur|frantic\w*)\b"),
        "repeated": conducting or matches(r"\b(repeat\w*|again|rhythm\w*|arcs)\b"),
        "march": matches(r"\b(knees? high|high knees?|march\w*)\b"),
    }


def _object_action(beat, actors, held):
    """Require an object handled in the same phrase as a physical action."""
    verbs = r"\b(?P<give>gives?|passes?|hands?|returns?|offers?|handing|passing|giving)\b|\b(?:holds?|holding|clutch\w*|lift\w*|rais\w*|carr\w*|read\w*|sips?|checks?|takes?|picks? up|grasp\w*|cradles?|unfold\w*|shows?)\b"
    text = beat
    for actor in actors:
        text = re.sub(
            r"(?<!\w)" + re.escape(_name_key(actor["name"])) + r"(?!\w)", "person", text
        )
    for clause in re.split(r"[.!?;,]", text):
        for verb in re.finditer(verbs, clause, re.IGNORECASE):
            if re.search(
                r"\b(?:not|without|never|refuses to|doesn.t|no)\s*$",
                clause[: verb.start()],
                re.IGNORECASE,
            ):
                continue
            after = clause[verb.end() :].casefold().strip()
            after = re.split(
                r"\b(?:hands?|palms?|arms?|toward|towards|beside|above|near|to watch|key light|cup of light)\b",
                after,
            )[0]
            giving = bool(verb["give"])
            for kind, pattern in PROPS.items():
                if re.match(r"(?:[\w'-]+\s+){0,5}(?:" + pattern + r")s?\b", after):
                    return kind, giving
            if giving and held and re.match(r"(?:person )?(it|this|that)\b", after):
                return held, True
    return "", False


def plan(shots, treatment, note=""):
    """Derive cast cues on validated render copies, leaving editable shots intact."""
    treatment = treatment or {}
    actors = treatment.get("cast", [])
    text = "\n".join(
        [note or "", treatment.get("story", ""), treatment.get("continuity", "")]
    )
    wardrobe = _clauses(text, actors, "lead")
    looks = {r: _appearance(a, wardrobe[r]) for r, a in zip(ROLES, actors)}
    clips, hands, seated = {}, {}, set()
    default_clip = CAPTURE.search(note or "")
    previous = ""
    for shot in shots:
        shot.pop("performance", None)
        subject = shot.get("subject")
        if subject not in (*ROLES, "pair"):
            continue
        visible = ROLES if subject == "pair" else [subject]
        role = shot.get("performer", "lead") if subject == "pair" else subject
        beat = shot.get("beat", "")
        clip_match = CAPTURE.search(beat) or default_clip
        clip_name = shot.get("capture") or (clip_match[1] if clip_match else None)
        capture = None
        if clip_name is not None:
            if not isinstance(clip_name, str):
                raise ValueError("Use a simple motion clip name")
            if clip_name not in clips:
                clips[clip_name] = _read_clip(clip_name)
            capture = clips[clip_name]
        choreography = _choreography(beat, previous)
        previous = choreography["dance"]
        lines = _clauses(beat, actors, role)
        actions = {r: _object_action(lines[r], actors, hands.get(r)) for r in visible}
        present, giving = actions.get(role, ("", False))
        exchange = (
            subject == "pair" and role in ROLES and giving and not choreography["dance"]
        )
        prop = present if exchange else ""
        cues = {}
        for r in visible:
            if r not in looks:
                raise ValueError("Select a figure from the story cast")
            acting = role in ("both", r)
            emotion = shot.get("emotion", "neutral") if acting else "neutral"
            if acting and emotion == "neutral":
                emotion = _match(lines[r], EMOTIONS, "neutral")
            gesture = shot.get("gesture", "rest") if acting else "rest"
            gait = "still"
            if acting:
                if shot.get("action") in ("travel", "arrive", "depart"):
                    gait = "walk"
                if re.search(
                    r"\b(run(?:s|ning)?|sprint\w*|jog\w*|dash\w*)\b",
                    lines[r],
                    re.IGNORECASE,
                ):
                    gait = "run"
                if re.search(
                    r"\b(sits?|sitting|seated|settles? into)\b", lines[r], re.IGNORECASE
                ):
                    seated.add(r)
                if gait != "still" or re.search(
                    r"\b(rise[sn]?|stands?|standing|stood)\b", lines[r], re.IGNORECASE
                ):
                    seated.discard(r)
                if re.search(r"\b(waves?|waving|waved)\b", lines[r], re.IGNORECASE):
                    gesture = "wave"
                elif re.search(r"\bpoint(?:s|ed|ing)?\b", lines[r], re.IGNORECASE):
                    gesture = "point"
                elif re.search(r"\b(bows?|bowing)\b", lines[r], re.IGNORECASE):
                    gesture = "bow"
            if actions[r][0]:
                hands[r] = actions[r][0]
            if re.search(
                r"\b(drops?|releases?|sets? down|puts? down|pockets?)\b",
                lines[r],
                re.IGNORECASE,
            ):
                hands.pop(r, None)
            responding = choreography["group"] and not acting
            if choreography["dance"] and (acting or responding):
                gesture = choreography["dance"]
            elif (
                not acting
                and choreography["front"]
                and re.search(
                    r"\b(glances?|turns? to watch|looks? sideways)\b",
                    beat,
                    re.IGNORECASE,
                )
            ):
                gesture = "turn"
            if not acting and not exchange:
                emotion = _match(
                    lines[r],
                    EMOTIONS,
                    shot.get("emotion", "neutral") if responding else "neutral",
                )
            if choreography["march"] and (
                not acting or subject != "pair" or not choreography["dance"]
            ):
                gait = "march"
            cue = {
                "front": choreography["front"] and not exchange,
                "two_arms": choreography["two_arms"],
                "quick": choreography["quick"],
                "repeated": choreography["repeated"],
                "delay": 0.067 if responding and not choreography["synchronous"] else 0,
                **looks[r],
                "emotion": emotion,
                "gesture": "reach" if exchange else gesture,
                "gait": "sit" if r in seated else gait,
                "prop": prop or hands.get(r, ""),
                "exchange": ("give" if r == role else "take") if exchange else "",
            }
            if capture and acting:
                cue["clip"] = capture
            cues[r] = cue
        if exchange:
            hands.pop(role, None)
            hands["partner" if role == "lead" else "lead"] = prop
        shot["performance"] = cues
    return shots
