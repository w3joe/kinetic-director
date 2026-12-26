"""Last Signal. Local shot direction and a sample-accurate electronic score."""

import json
import re
import sys
import wave
from array import array
from math import exp, sin, tanh, tau
from random import Random
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

import director

RATE = 48_000
PULSES = (0.20, 0.32, 0.44, 0.68, 0.80)
SLEW = (0.10, 0.90)
BRIEF = (
    "Last Signal. In the high desert under a cold moon, an observatory receives "
    "five amber pulses. Follow its dish as it turns to the source. The sky replies."
)

HexColor = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]


class Shot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    rim: HexColor
    key: HexColor
    backdrop: HexColor
    move: Literal["dolly", "track", "orbit", "static"]
    lens: int = Field(ge=28, le=85)
    angle: int = Field(ge=-45, le=45)
    power: float = Field(ge=0.35, le=2.5)
    title: str = Field(max_length=32, pattern=r"^[A-Za-z0-9 .+/'!?-]*$")
    beat: str = Field(min_length=1, max_length=160, pattern=r"^[^\r\n]+$")
    seconds: int = Field(ge=3, le=12)


_CUT = TypeAdapter(Annotated[list[Shot], Field(min_length=4, max_length=4)])


def defaults():
    lighting = {"rim": "#FF9348", "key": "#98CDF0", "backdrop": "#0A1227", "power": 1.0}
    return [
        dict(
            lighting,
            move=move,
            lens=lens,
            angle=angle,
            seconds=seconds,
            title=title,
            beat=beat,
        )
        for move, lens, angle, seconds, title, beat in [
            (
                "dolly",
                45,
                15,
                7,
                "",
                "Moonlight catches the rim of a radio dish above the empty high desert.",
            ),
            (
                "track",
                55,
                -12,
                6,
                "",
                "Five pulses break the silence on the observatory monitor.",
            ),
            (
                "orbit",
                40,
                25,
                9,
                "",
                "The drive engages and turns the dish toward the source.",
            ),
            (
                "dolly",
                36,
                -10,
                8,
                "LAST SIGNAL",
                "The same five pulses return, this time across the sky.",
            ),
        ]
    ]


def validate(shots):
    checked = _CUT.validate_python(shots, strict=True)
    if any(s.title for s in checked[:3]):
        raise ValueError("Only shot 4 can carry a title")
    return [s.model_dump() for s in checked]


# Enforce explicit film budgets even when a model's four durations don't add up.
_TOTAL = re.compile(
    r"\b(\d{1,3})[-\s]*(?:s|secs?|seconds?)\b"
    r"(?=\s*(?:short|movie|film|cut|runtime|total|overall|story|video|long film)\b)",
    re.IGNORECASE,
)
_RUNTIME = re.compile(
    r"\b(?:total(?: runtime| length| duration)?|runtime|whole film|film length|"
    r"film duration|make the film|shorten the film|extend the film)"
    r"\s*(?:of|to|is|=|:)?\s*(\d{1,3})[-\s]*(?:s|secs?|seconds?)\b",
    re.IGNORECASE,
)


def _budget(note, index):
    explicit = _TOTAL.search(note) or _RUNTIME.search(note)
    if explicit:
        return int(explicit[1])
    # A single duration in the valid film range can only describe the whole
    # film if it exceeds one shot. Shorter values are shot-level controls.
    if index is None:
        times = re.findall(
            r"\b(\d{1,3})[-\s]*(?:s|secs?|seconds?)\b", note, re.IGNORECASE
        )
        if len(times) == 1 and int(times[0]) > 12:
            return int(times[0])
    return None


def _fit_length(shots, total, index):
    if not 12 <= total <= 48:
        raise ValueError("A four-shot film must run between 12 and 48 seconds")
    if index is not None:
        other = sum(s["seconds"] for i, s in enumerate(shots) if i != index)
        if not 3 <= total - other <= 12:
            raise ValueError("This total needs changes to more than one shot")
        shots[index]["seconds"] = total - other
        return
    # Distribute the rounding error to the most underrepresented shot first.
    lengths = [s["seconds"] for s in shots]
    ideals = [n * total / sum(lengths) for n in lengths]
    step = 1 if sum(lengths) < total else -1
    while sum(lengths) != total:
        choices = [i for i, n in enumerate(lengths) if 3 <= n + step <= 12]
        i = max(choices, key=lambda i: step * (ideals[i] - lengths[i]))
        lengths[i] += step
    for s, n in zip(shots, lengths):
        s["seconds"] = n


def design(note, shots=None, index=None):
    """Return (four controls, Qwen4 metrics). A revision uses a zero-based index."""
    if not isinstance(note, str) or not note.strip() or len(note) > 4000:
        raise ValueError("Provide a direction of 1 to 4000 characters")
    if index is not None and (type(index) is not int or not 0 <= index < 4):
        raise ValueError("Shot index must be 0 to 3")
    old = defaults() if shots is None else validate(shots)
    duration = _budget(note, index)
    if duration is not None:
        _fit_length([s.copy() for s in old], duration, index)

    item = Shot.model_json_schema()
    item.pop("title", None)
    for prop in item["properties"].values():
        prop.pop("title", None)
    prompt = (
        "Direct an atmospheric short film called Last Signal at 24 fps. "
        "Keep these four visual beats in order: (1) high-desert radio telescope "
        "at night, (2) console waveform receives five pulses, (3) dish slews "
        "toward the source, (4) sky answers and the title appears. "
        "Give each beat a short, concrete description of what we see. "
        "rim is the signal color, key is moonlight, backdrop is the night sky. "
        "lens is mm, angle is signed degrees, power sets light intensity. "
        "Keep lighting consistent unless directed otherwise. Use whole seconds "
        "from 3 to 12 per shot. Preserve current durations unless asked for "
        "a different tempo or length. Title must be empty on shots 1, 2 and 3. "
        "Only shot 4 has the final title. "
        f"Current controls: {json.dumps(old)}\n"
    )
    if index is None:
        schema = {
            "type": "object",
            "properties": {
                "shots": {"type": "array", "items": item, "minItems": 4, "maxItems": 4}
            },
            "required": ["shots"],
            "additionalProperties": False,
        }
        prompt += "Return all four shots in order. "
    else:
        schema = item
        prompt += (
            f"Replace shot {index + 1} only. Return that complete single shot. "
            "Preserve every unspecified control. Apply relative changes to current values. "
        )
    if duration is not None:
        prompt += f"Target whole film length: {duration} seconds. "
    prompt += "Director's note: " + note
    for attempt in range(2):
        text, stats = director.request(prompt, schema)
        try:
            result = json.loads(text)
            if index is None:
                revised = validate(result["shots"])
            else:
                proposed = old.copy()
                proposed[index] = result
                revised = validate(proposed)
            if duration is not None:
                _fit_length(revised, duration, index)
            if index is not None and revised == old:
                raise ValueError("No change made to the requested shot")
            return revised, stats
        except (ValueError, TypeError, KeyError) as err:
            if attempt:
                raise
            prompt += f"\nRepair this validation error: {str(err)[:400]}"


def _radio(mix, start, length, reply, rng):
    """A five-note call in D minor pentatonic, answered in a lower register."""
    for j, (beat, hz) in enumerate(zip(PULSES, (587.33, 880, 698.46, 523.25, 587.33))):
        at = round((start + beat * length) * RATE)
        hz *= 0.5 if reply else 1.0
        sustain = min(length * 0.085, 0.36)
        end = min(len(mix) - at, round(RATE * (2.1 if reply else sustain + 0.18)))
        for k in range(end):
            t = k / RATE
            phase = tau * hz * t
            if reply:
                # Soft, stretched partials ring out past the picture cue.
                tail = (1 - exp(-48 * t)) * exp(-2.6 * t)
                tone = sin(phase) + 0.36 * sin(phase * 2.005) + 0.14 * sin(phase * 3.01)
                sample = 0.22 * tail * tone
            else:
                gate = (1 - exp(-200 * t)) * exp(-58 * max(0, t - sustain))
                key = 0.10 * rng.uniform(-1, 1) * exp(-72 * t)
                sample = gate * (0.155 * sin(phase + 0.31 * sin(phase * 2)) + key)
            mix[at + k] += sample * (1.0 if j in (0, 4) else 0.82)


def _drive(mix, start, length, rng):
    """Brake release, changing motor pitch, gear teeth and a positive end stop."""
    first, last = (round((start + beat * length) * RATE) for beat in SLEW)
    phase = 0.0
    for k in range(first, last):
        u = (k - first) / (last - first)
        speed = sin(0.5 * tau * u)
        phase += tau * (37 + 79 * speed) / RATE
        gears = sin(phase * 5) * (0.6 + 0.4 * sin(phase * 0.125))
        mix[k] += speed * (
            0.088 * sin(phase) + 0.032 * gears + 0.008 * rng.uniform(-1, 1)
        )
    for at in (first, last):
        for k in range(min(len(mix) - at, round(0.52 * RATE))):
            t = k / RATE
            impact = sin(tau * (58 * t + 0.57 * (1 - exp(-180 * t))))
            bolt = exp(-115 * t) * rng.uniform(-1, 1)
            resonance = sin(tau * 773 * t) * exp(-30 * t)
            mix[at + k] += (
                0.4 * impact * exp(-19 * t) + 0.135 * bolt + 0.041 * resonance
            )


def score(path, shots):
    """Write 16-bit stereo PCM. At 24 fps each picture frame spans 2000 samples."""
    a, b, c, d = [s["seconds"] for s in validate(shots)]
    duration = a + b + c + d
    count = duration * RATE
    rng = Random(1967)
    mix = array("f", [0.0]) * count
    _radio(mix, a, b, False, rng)
    _drive(mix, a + b, c, rng)
    _radio(mix, a + b + c, d, True, rng)

    # A continuous pedal holds across the cuts. Two detuned upper voices widen
    # when the sky answers. Staggered reflections place the cues in the same space.
    samples = array("h")
    wind = drift = 0.0
    delay_l, delay_r = round(0.147 * RATE), round(0.223 * RATE)
    for i in range(count):
        t = i / RATE
        air = sin(0.76 * t)
        answer = min(1.0, max(0.0, (t - a - b - c + 0.85) / 1.4))
        swell = 0.75 + 0.16 * air + 0.22 * answer
        wind += 0.038 * (rng.uniform(-1, 1) - wind)
        drift += 0.003 * (wind - drift)
        gust = (wind - drift) * (0.048 + 0.028 * sin(0.91 * t))
        pedal = 0.101 * sin(tau * 73.416 * t) + 0.063 * sin(tau * 110 * t + air)
        halo = (0.021 + 0.046 * answer) * sin(tau * 293.665 * t + sin(0.4 * t))
        chord = 0.032 * sin(tau * (174.614 * t) + 0.27 * air)
        bed = swell * (pedal + chord) + halo
        side = 0.022 * sin(tau * 220.27 * t + 0.5 * air) + gust
        left = mix[i] + bed + side + (0.19 * mix[i - delay_l] if i >= delay_l else 0)
        right = mix[i] + bed - side + (0.16 * mix[i - delay_r] if i >= delay_r else 0)
        fade = min(1.0, t / 0.82, (count - 1 - i) / (RATE * min(1.8, d * 0.24)))
        gain = 30300 * fade
        samples.append(round(gain * tanh(left)))
        samples.append(round(gain * tanh(right)))
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(path if hasattr(path, "write") else str(path), "wb") as output:
        output.setparams((2, 2, RATE, 0, "NONE", "NONE"))
        output.writeframes(samples.tobytes())
