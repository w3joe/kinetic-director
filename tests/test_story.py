"""Story direction tests use fake tool responses and in-memory audio only."""

import io
import json
import wave

import pytest

import director
import story


def test_default_story():
    shots = story.defaults()
    assert story.validate(shots) == shots
    assert [s["title"] for s in shots] == ["", "", "", "LAST SIGNAL"]
    assert [s["seconds"] for s in shots] == [7, 6, 9, 8]
    assert director.frame_counts({"shots": shots, "asset": {"story": True}}) == [
        168,
        144,
        216,
        192,
    ]


@pytest.mark.parametrize(
    "field,value",
    [
        ("move", "fly"),
        ("lens", 27),
        ("lens", 86),
        ("angle", -46),
        ("title", "Too soon"),
        ("power", float("nan")),
        ("rim", "#FEFE"),
        ("key", "999999"),
        ("seconds", 2),
        ("seconds", 13),
        ("seconds", 9.5),
        ("beat", " "),
        ("unknown", True),
    ],
)
def test_story_constraints(field, value):
    shots = story.defaults()
    shots[0][field] = value
    with pytest.raises(ValueError):
        story.validate(shots)


@pytest.mark.parametrize("total", [12, 13, 20, 30, 33, 47, 48])
def test_whole_film_duration(monkeypatch, total):
    def reply(prompt, schema):
        assert "shots" in schema["properties"]
        return json.dumps({"shots": story.defaults()}), {"model": "fake"}

    monkeypatch.setattr(director, "request", reply)
    shots, stats = story.design(f"Create a {total}-second film")
    assert sum(s["seconds"] for s in shots) == total
    assert story.validate(shots) == shots
    assert stats["model"] == "fake"


def test_repair_preserves_other_beats(monkeypatch):
    old = story.defaults()
    calls = []

    def reply(prompt, schema):
        calls.append(prompt)
        assert "shots" not in schema["properties"]
        return json.dumps({**old[2], "power": 3 if len(calls) == 1 else 1.5}), {}

    monkeypatch.setattr(director, "request", reply)
    shots, _ = story.design("Brighten the dish shot, target 31 seconds total", old, 2)
    assert len(calls) == 2
    assert shots[2] == {**old[2], "power": 1.5, "seconds": 10}
    assert [shots[i] for i in (0, 1, 3)] == [old[i] for i in (0, 1, 3)]
    assert old == story.defaults()


def test_impossible_timing_is_rejected_locally(monkeypatch):
    def unexpected(*args):
        pytest.fail("Invalid note should be rejected before model invocation")

    monkeypatch.setattr(director, "request", unexpected)
    with pytest.raises(ValueError, match="12 and 48"):
        story.design("Direct a 60-second film")
    with pytest.raises(ValueError, match="more than one"):
        story.design("Target 48 seconds total", story.defaults(), 2)


def test_score_duration_and_stereo():
    shots = [{**s, "seconds": 3 + i} for i, s in enumerate(story.defaults())]
    output = io.BytesIO()
    story.score(output, shots)
    output.seek(0)
    with wave.open(output, "rb") as source:
        assert source.getframerate() == 48_000
        assert source.getnchannels() == source.getsampwidth() == 2
        assert source.getnframes() == 18 * 48_000
        pcm = memoryview(source.readframes(source.getnframes())).cast("h")
    assert max(pcm) > 8000
    assert abs(min(pcm)) < 32000 and max(pcm) < 32000
    assert pcm[0] == pcm[-1] == 0
    assert pcm[::2] != pcm[1::2]
