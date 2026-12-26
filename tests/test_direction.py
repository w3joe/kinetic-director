"""Check the Qwen4 boundary without loading a model or contacting a server."""

import copy
import json

import pytest

import director


def test_timeline_and_defaults():
    shots = director.defaults()
    assert director.validate(shots) == shots
    assert director.LENGTHS == [72, 48, 96, 72]
    assert sum(director.LENGTHS) == 12 * 24
    with pytest.raises(ValueError):
        director.validate(shots[:-1])
    with pytest.raises(ValueError):
        director.validate(shots + [shots[0]])


@pytest.mark.parametrize(
    "index, field, invalid",
    [
        (0, "move", "static"),
        (1, "move", "static"),
        (2, "move", "fly"),
        (0, "reveal", 55),
        (1, "lens", "64"),
        (2, "lens", 35),
        (2, "hold", 25),
        (2, "hold", 62),
        (2, "power", float("nan")),
        (2, "rim", "blue"),
        (2, "travel", 1.1),
        (3, "angle", 46),
        (3, "title", "a" * 25),
        (3, "unknown_field", 123),
    ],
)
def test_invalid_direction_rejected(index, field, invalid):
    shots = director.defaults()
    shots[index][field] = invalid
    with pytest.raises(ValueError):
        director.validate(shots)


def test_revision_repairs_invalid_hold_without_editing_parent(take, monkeypatch):
    before = copy.deepcopy(take["shots"])
    calls = []

    def reply(prompt, schema):
        calls.append(prompt)
        replacement = dict(before[2], hold=35 if len(calls) == 1 else 36, rim="#A8D8EA")
        return json.dumps(replacement), {"model": "qwen4-test"}

    monkeypatch.setattr(director, "request", reply)
    revised, stats = director.generate(
        "Add half a second of hold and a blue rim.", take["asset"], take["shots"], 2
    )
    assert len(calls) == 2
    assert take["shots"] == before
    assert revised == [
        before[0],
        before[1],
        dict(before[2], hold=36, rim="#A8D8EA"),
        before[3],
    ]
    assert stats["model"] == "qwen4-test"


def test_repair_attempts_are_bounded(take, monkeypatch):
    calls = []

    def malformed(prompt, schema):
        calls.append(prompt)
        return "incomplete JSON", {}

    monkeypatch.setattr(director, "request", malformed)
    with pytest.raises(ValueError):
        director.generate("Make a film.", take["asset"])
    assert len(calls) == 2
