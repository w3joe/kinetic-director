"""Timeline, prompt and audio tests. Model calls are replaced with local fixtures."""

import io
import json
import wave
from copy import deepcopy

import pytest

import director
import film


def test_sample_structure_and_every_supported_length():
    sample = film.defaults()
    assert len(sample) == 24
    assert len({s["chapter"] for s in sample}) == 6
    assert len({s["beat"] for s in sample}) == 24
    assert sample[-1]["title"] == "THE LAST BEACON"
    assert {s["location"] for s in sample} == {"city", "forest", "mountains", "coast"}
    assert any(s["subject"] == "beacon" and s["action"] == "pulse" for s in sample)
    for seconds in range(6, 301):
        shots = film.defaults(seconds)
        assert sum(s["seconds"] for s in shots) == seconds
        assert 1 <= len(shots) <= 40
        assert all(2 <= s["seconds"] <= 15 for s in shots)
        assert len({s["beat"] for s in shots}) == len(shots)


@pytest.mark.parametrize("duration", [True, 0, 5, 301, 15.5])
def test_duration_guard(duration):
    with pytest.raises(ValueError):
        film.defaults(duration)


@pytest.mark.parametrize(
    "key,value",
    [
        ("location", "swamp"),
        ("subject", "../escape.glb"),
        ("subject", "unseen.glb"),
        ("time", "noon"),
        ("power", float("nan")),
        ("move", "pan"),
        ("framing", "extra"),
        ("title", "X" * 29),
        ("angle", -46),
        ("beat", " "),
        ("seconds", 1),
        ("seconds", 16),
        ("seconds", True),
        ("lens", 90),
        ("action", "sing"),
        ("rim", "#fff"),
    ],
)
def test_bad_shots(key, value):
    shots = film.defaults(30)
    shots[0][key] = value
    with pytest.raises(ValueError):
        film.validate(shots)


def fake_model(prompt, schema):
    # Deliberately awkward durations test proportional allocation and bounds.
    props = schema["properties"]
    if "chapters" in props:
        n = props["chapters"]["minItems"]
        assert n == props["chapters"]["maxItems"]
        answer = {
            "title": "EMPTY ORBIT",
            "look": props["look"]["enum"][0],
            "treatment": {
                "story": "An empty ship follows the same signal until its own echo fades.",
                "throughline": "Is anyone still listening?",
                "visual": "Long shadows over an empty hull.",
                "continuity": "Gold seam along the port side.",
                "sound": "The echo grows quieter.",
                "cast": [],
            },
            "chapters": [
                {
                    "chapter": f"Part {i + 1}",
                    "event": f"An unmanned ship passes moon {i + 1}.",
                    "rim": "#C5EE87",
                    "key": "#AACCEE",
                    "backdrop": "#08000B",
                }
                for i in range(n)
            ],
        }
    else:
        data = props["shots"]
        n = data["minItems"]
        assert 1 <= n == data["maxItems"] <= 4
        assert "EMPTY ORBIT" in prompt or "TIDE LINE" in prompt
        answer = {
            "shots": [
                {
                    "beat": f"A ship eclipses a second sun {j}.",
                    "location": "space",
                    "subject": "ship",
                    "action": "travel",
                    "time": "dusk",
                    "move": "orbit",
                    "framing": "wide",
                    "power": 0.88,
                    "angle": 33,
                    "lens": 34,
                    "seconds": 15 if j % 2 else 2,
                }
                for j in range(n)
            ]
        }
    return json.dumps(answer), {"model": "mock-qwen4", "seconds": 0.25, "tokens": 10}


@pytest.mark.parametrize(
    "seconds,count", [(6, 1), (30, 4), (38, 5), (180, 24), (300, 40)]
)
def test_planning_aggregates_batches(monkeypatch, seconds, count):
    monkeypatch.setattr(director, "request", fake_model)
    phases = []
    shots, stats = film.design(
        "Follow an unmanned ship through space",
        seconds=seconds,
        progress=lambda phase: phases.append(phase),
    )
    assert len(phases) == 1 + (count + 3) // 4
    assert "chapter 1 of" in phases[1]
    assert len(shots) == count
    assert sum(s["seconds"] for s in shots) == seconds
    assert all(s["location"] == "space" and s["subject"] == "ship" for s in shots)
    assert all(s["rim"] == "#C5EE87" for s in shots)
    assert [s["title"] for s in shots] == [""] * (count - 1) + ["EMPTY ORBIT"]
    assert len({s["chapter"] for s in shots}) == (count + 3) // 4
    assert stats["calls"] == 1 + (count + 3) // 4
    assert stats["tokens"] == 10 * stats["calls"]
    assert stats["seconds"] == 0.25 * stats["calls"]


def test_requested_count(monkeypatch):
    monkeypatch.setattr(director, "request", fake_model)
    shots, _ = film.design("Give me 9 shots of a spaceship", seconds=30)
    assert len(shots) == 9 and sum(s["seconds"] for s in shots) == 30
    with pytest.raises(ValueError):
        film.design("I want 8 shots", seconds=180)


def test_single_shot_revision_and_repair(monkeypatch):
    old = film.defaults()
    untouched = deepcopy(old)
    calls = []

    def revise(prompt, schema):
        calls.append(prompt)
        assert "beat" in schema["properties"]
        return json.dumps(
            {**old[17], "lens": 95 if len(calls) == 1 else 60, "rim": "#FCDC67"}
        ), {"model": "test"}

    monkeypatch.setattr(director, "request", revise)
    shots, metrics = film.design("Give shot 18 a 60 mm lens and yellow rim", old, 17)
    assert len(calls) == metrics["calls"] == 2
    assert old == untouched
    assert shots[:17] + shots[18:] == old[:17] + old[18:]
    assert shots[17] == {**old[17], "lens": 60, "rim": "#FCDC67"}
    with pytest.raises(ValueError):
        film.design("Invalid", old, -1)
    with pytest.raises(ValueError):
        film.design("Invalid", old, 0, seconds=30)


def test_local_glb_match(project, monkeypatch):
    asset = project.assets / "Skiff.glb"
    asset.touch()
    seen = []

    def inspect(name):
        seen.append(name)
        return {"name": name}

    monkeypatch.setattr(director, "inspect_asset", inspect)
    original = film.defaults(12)

    def change(prompt, schema):
        assert "Skiff.glb" in schema["properties"]["subject"]["enum"]
        return json.dumps({**original[0], "subject": "Skiff.glb"}), {"model": "test"}

    monkeypatch.setattr(director, "request", change)
    shots, _ = film.design("Use Skiff.glb here", original, 0, seconds=12)
    assert shots[0]["subject"] == "Skiff.glb"
    assert set(seen) == {"Skiff.glb"}


def test_score_reproducible_exact_stereo_cues():
    def synth(shots):
        audio = io.BytesIO()
        film.score(audio, shots)
        audio.seek(0)
        with wave.open(audio) as wav:
            assert wav.getnchannels() == 2 and wav.getsampwidth() == 2
            assert wav.getframerate() == 48000
            assert wav.getnframes() == 6 * 48000
            pcm = memoryview(wav.readframes(wav.getnframes())).cast("h")
        assert pcm[::2] != pcm[1::2]
        assert pcm[0] == pcm[-1] == 0
        assert 1000 < max(pcm) < 32767 and min(pcm) > -32768
        return pcm

    shots = film.defaults(6)
    original = synth(shots)
    assert original == synth(shots)
    shots[0]["action"] = "pulse"
    assert synth(shots) != original


def test_bad_model_text_keeps_valid_cameras_and_palettes(monkeypatch):
    def poor_text(prompt, schema):
        text, metrics = fake_model(prompt, schema)
        result = json.loads(text)
        if "chapters" in result:
            result["title"] = ","
            for chapter in result["chapters"]:
                chapter["chapter"] = ","
            result["chapters"][0]["chapter"] = ", heading:"
            result["chapters"][0]["event"] = "A copper storm swallows the cliffs."
            result["chapters"][1]["event"] = "A lighthouse blinks over the harbour."
        else:
            for i, shot in enumerate(result["shots"]):
                shot["beat"] = "..." if i == 0 else "The spaceship climbs out of orbit."
        return json.dumps(result), metrics

    monkeypatch.setattr(director, "request", poor_text)
    shots, stats = film.design("A film called TIDE LINE. Use copper light.", seconds=45)
    assert stats["calls"] == 3
    assert shots[-1]["title"] == "TIDE LINE"
    assert shots[0]["chapter"] == "01 / Copper Storm"
    assert shots[-1]["chapter"] == "02 / Lighthouse Blinks"
    assert len({s["beat"] for s in shots}) == len(shots)
    assert all(s["angle"] == 33 and s["rim"] == "#C5EE87" for s in shots)
    assert film._film_title("AAAAAAA", "No title please", "A storm arrives.") == ""
    assert (
        film._film_title("???", "Bright storm", "A storm arrives.") == "STORM ARRIVES"
    )


def test_story_precedes_stage_and_respects_director(monkeypatch):
    import portable

    prompts = []

    def model(prompt, schema):
        prompts.append(prompt)
        result, metrics = fake_model(prompt, schema)
        obj = json.loads(result)
        if "treatment" in obj:
            obj["look"] = "paper"
            obj["treatment"]["cast"] = [
                {
                    "name": name,
                    "height": height,
                    "hair": "coil",
                    "costume": "#324475",
                    "skin": "#935e48",
                    "hair_color": "#271832",
                }
                for name, height in (("Ava", 1.6), ("Sam", 1.74))
            ]
        else:
            obj["shots"][0].update(
                subject="pair", beat="Sam nods to Ava.", gesture="rest"
            )
        return json.dumps(obj), metrics

    monkeypatch.setattr(director, "request", model)
    note = "A story of two colleagues. Give me 2 shots."
    draft = "Ava is afraid of her first recital. Sam nods and she begins."
    story = portable.write_story(note, 12)
    assert story["treatment"]["look"] == "paper"
    assert "available sets" not in prompts[0] and "courier drone" not in prompts[0]
    shots, metrics = film.design(note, seconds=12, style="paper", draft=draft)
    assert metrics["treatment"]["story"] == draft
    assert draft in prompts[-1] and "Sam" in prompts[-1] and "stand_in" in prompts[-1]
    assert all(look in prompts[-1] for look in film.craft.LOOKS)
    assert shots[0]["performer"] == "partner" and shots[0]["gesture"] == "nod"
    assert shots[0]["stand_in"]


def test_draft_validation_and_auto_look(monkeypatch):
    calls = []

    def model(prompt, schema):
        result, metrics = fake_model(prompt, schema)
        calls.append(schema)
        obj = json.loads(result)
        if "treatment" in obj:
            # A model choosing its own look cannot override a specified one.
            obj["look"] = "neon" if len(calls) == 1 else "natural"
        return json.dumps(obj), metrics

    monkeypatch.setattr(director, "request", model)
    for draft in ["", "z" * 1101, 45]:
        with pytest.raises(ValueError):
            film.develop("A chase", draft=draft)
    with pytest.raises(ValueError):
        film.develop("A chase", style="wat")
    plan = film.develop("A chase", style="natural")
    assert plan["treatment"]["look"] == "natural" and len(calls) == 2
    assert calls[0]["properties"]["look"]["enum"] == ["natural"]


def test_blank_cast_and_prose_overflow(monkeypatch):
    calls = []

    def model(prompt, schema):
        result, metrics = fake_model(prompt, schema)
        calls.append(schema)
        obj = json.loads(result)
        if "treatment" in obj and len(calls) == 1:
            obj["treatment"]["story"] = "An unfinished sentence " * 75
        return json.dumps(obj), metrics

    monkeypatch.setattr(director, "request", model)
    _, stats = film.design("A moon over water. No people.", seconds=6)
    assert len(calls) == 3 and stats["treatment"]["story"].endswith("fades.")
    choices = calls[-1]["properties"]["shots"]["items"]["properties"]["subject"]["enum"]
    assert not set(film.PEOPLE).intersection(choices)


@pytest.mark.parametrize(
    "field", ["placement", "gesture", "performer", "timing", "sound"]
)
def test_new_controls_are_bounded(field):
    with pytest.raises(ValueError):
        film.validate([dict(film.defaults(6)[0], **{field: "unrecognized"})])


def test_ambience_and_silence_are_real_mix_decisions():
    audio = io.BytesIO()
    shots = film.defaults(15)
    shots[0]["sound"] = "ambience"
    shots[1]["sound"] = "silence"
    film.score(audio, shots)
    audio.seek(0)
    with wave.open(audio) as stream:
        assert any(stream.readframes(48000 * shots[0]["seconds"]))
        assert not any(stream.readframes(48000 * shots[1]["seconds"]))


def test_staging_preserves_explicit_gestures_and_negation():
    for beat, expected in [
        ("They extend an open palm.", "reach"),
        ("They nod once.", "nod"),
        ("They do not nod.", "rest"),
        ("They look back.", "turn"),
    ]:
        assert (
            film._staging({"subject": "lead", "beat": beat, "gesture": "rest"}, [])[
                "gesture"
            ]
            == expected
        )
    assert (
        film._staging(
            {"subject": "lead", "beat": "They nod once.", "gesture": "turn"}, []
        )["gesture"]
        == "turn"
    )
