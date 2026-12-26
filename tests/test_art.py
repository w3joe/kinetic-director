"""Offline tests for direction, reference data and scene continuity."""

import io
import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from PIL import Image

import art
import director
import production
import research
import resources
import studio
import visual_refs
import visual_review


def example(name="mail-day"):
    doc = json.loads(
        (Path(__file__).parents[1] / "examples" / (name + ".json")).read_text()
    )
    return studio.load_plan(doc)


def test_direction_precedence_and_film_lock():
    layer = art.Direction.model_validate(
        {
            "title": "Something new",
            "locks": ["eye_size", "palette"],
            "palette": ["#2255cc"],
            "values": {"eye_size": 1.1, "graphic": 0.12},
            "chapters": {
                "Dusk": {
                    "values": {"eye_size": 0.73, "graphic": 0.4},
                    "palette": ["#030400"],
                }
            },
            "shots": {"2": {"values": {"graphic": 0.89, "eye_size": 1.33}}},
        }
    )
    a, s = art.resolve(layer, "Dusk", 2, art.Layer(values={"eye_size": 1.2}))
    assert a["graphic"] == 0.89 and a["eye_size"] == 1.1 and a["palette"] == ["#2255cc"]
    assert s["graphic"] == "shot" and s["eye_size"] == "film"
    assert art.resolve(layer, "Dusk", 1)[0]["graphic"] == 0.4


@pytest.mark.parametrize(
    "bad",
    [
        {"values": {"invented": 0}},
        {"values": {"aperture": 40}},
        {"locks": ["missing"]},
        {"version": 2},
        {"shots": {"0": {}}},
        {"palette": ["bad"]},
        {"objects": [{"uid": "a", "asset": "../a"}]},
        {"values": {"fill": float("nan")}},
        {"actors": {"lead": {"adapter": "../../x"}}},
        {"objects": [{"uid": "x", "asset": "chair"}, {"uid": "x", "asset": "book"}]},
    ],
)
def test_invalid_data_is_never_rendered(bad):
    with pytest.raises(ValueError):
        art.validate(bad)


def test_two_treatments_hold_blocking_and_handoff():
    a, b = (production.compile_plan(example(k)) for k in ("mail-day", "mail-ink"))
    assert a["version"] == 3
    assert a["sets"] == b["sets"]
    for s, t in zip(a["timeline"], b["timeline"], strict=True):
        assert s["world"] == t["world"] and s["art"]["graphic"] != t["art"]["graphic"]
        assert len(s["world"]["props"]) == 2
        assert {c["prop_id"] for c in s["performance"].values() if c["prop"]} == {
            "hand-letter"
        }
    transfer = a["timeline"][1]["performance"]
    assert (
        transfer["partner"]["exchange"] == "give"
        and transfer["lead"]["exchange"] == "take"
    )
    reading = a["timeline"][2]["performance"]["lead"]
    assert (
        reading["gaze"] == "prop"
        and reading["grip_side"] == transfer["lead"]["grip_side"]
    )


def test_table_layout_scale_clearance_focus_and_removal():
    take = example("porcelain")
    first, second = production.compile_plan(take)["timeline"]
    props = first["world"]["props"]
    bowls = [p for p in props if p["id"] == "bowl"]
    assert len({p["uid"] for p in bowls}) == 4
    assert len({p["colour"] for p in bowls}) == 4
    assert all(p["support"] == "table" and p["z"] == 0.778 for p in bowls)
    assert all(
        abs(a["x"] - b["x"]) >= 0.23 or abs(a["y"] - b["y"]) >= 0.23
        for i, a in enumerate(bowls)
        for b in bowls[i + 1 :]
    )
    assert [p["uid"] for p in second["world"]["props"] if p.get("focus")] == ["mist"]
    take["direction"]["changes"] = {"1": {"table": "removed"}}
    last = production.compile_plan(take)["timeline"][-1]
    assert all(
        p["state"] == "removed"
        for p in last["world"]["props"]
        if p.get("support") == "table"
    )


def test_unknown_assets_are_visible_and_audited():
    d = example()
    d["direction"]["objects"] = [{"uid": "custom", "asset": "cello"}]
    d["direction"]["actors"]["lead"]["adapter"] = "winged"
    book = production.compile_plan(d)
    assert book["timeline"][0]["world"]["props"][0]["proxy"] == "cello"
    assert "winged" in str(book["art_report"]["warnings"]) and "cello" in str(
        book["art_report"]["warnings"]
    )


def test_study_crops_and_projection():
    buf = io.BytesIO()
    image = Image.new("RGB", (128, 64), "#ffffff")
    image.paste("black", (0, 0, 64, 64))
    image.save(buf, format="PNG")
    key = visual_refs.store(buf.getvalue(), "Contrast")["key"]
    row = visual_refs.resolve({"key": key, "crop": [0, 0, 0.5, 1], "role": "face"})
    assert row["region"]["brightness"] == 0 and row["metrics"]["light_bias"] == 1
    assert visual_refs.library()[0]["key"] == key
    match = visual_review.compare_regions(
        image, {"instances": [{"lead": [0.25, 0.5, True]}]}, [row], "close"
    )
    assert match[0]["difference"]["brightness"] == 0
    with pytest.raises(ValueError):
        visual_refs.resolve({"key": key, "crop": [0.9, 0, 0.5, 1]})
    with pytest.raises(ValueError):
        visual_refs.resolve({"key": "../evil"})
    with pytest.raises(ValueError):
        visual_refs.store(b"not an image", "Invalid")


def test_proposal_deduplicates_model_counts(monkeypatch):
    monkeypatch.setattr(resources, "lease", nullcontext)
    monkeypatch.setattr(
        research, "local_request", lambda *a: {"evidence": "four pieces"}
    )
    desk = {
        "asset": "desk",
        "relation": "free",
        "target": "",
        "count": 1,
        "location": "",
    }
    bowl = {**desk, "asset": "bowl", "count": 4, "relation": "on", "target": "desk"}
    raw = {
        "objects": [desk, bowl, bowl],
        "actors": {},
        "choices": [
            {
                "title": "Clay",
                "reason": "x",
                "palette": ["#111111"] * 4,
                "values": {"graphic": 0.2},
            }
        ],
        "unsupported": "",
    }
    monkeypatch.setattr(director, "request", lambda *a: (json.dumps(raw), {}))
    choice = art.propose("A potter works", count=1)["choices"][0]
    assert len(choice["objects"]) == 2 and choice["objects"][1]["target"] == "item1"
    assert "duplicate" in choice["warnings"][0]


def test_colour_script_and_camera_override():
    d = example()
    d["direction"]["progression"] = ["#010101", "#556677", "#fafafa"]
    d["shots"][0]["camera_overrides"] = {"exposure": 0.81}
    book = production.compile_plan(d)
    assert [s["palette"][2] for s in book["art_report"]["colour_script"]] == d[
        "direction"
    ]["progression"]
    assert book["timeline"][0]["cinema"]["exposure"] == 0.81
    d["direction"]["locks"] = ["exposure"]
    assert production.compile_plan(d)["timeline"][0]["cinema"]["auto"] is False


def test_preview_is_separate_and_uses_original_shot_layers(monkeypatch):
    import render

    take = example()
    take.update(id="take1", asset=director.inspect_asset("film"), imports={})
    before = json.dumps(take)
    monkeypatch.setattr(studio, "state", lambda: {"takes": [json.loads(before)]})

    def sample(folder, t, quality):
        assert quality == "board" and len(t["shots"]) == 3
        assert t["production"]["timeline"][2]["art"]["graphic"] == 0.65
        (folder / "board.jpg").write_bytes(b"preview")

    monkeypatch.setattr(render, "run", sample)
    director.HOME.mkdir(exist_ok=True)
    assert art.preview("take1", {"shots": {"3": {"values": {"graphic": 0.65}}}})[
        "shots"
    ] == [1, 2, 3]
    assert json.dumps(take) == before
