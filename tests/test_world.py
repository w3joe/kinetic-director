"""Exercise the actual procedural generator without importing bpy."""

import json
from itertools import combinations

import pytest

import director
import world
import world_scene as stage


def shot(design, beat="", location="studio"):
    return {"location": location, "set_design": design, "beat": beat, "seconds": 6}


def prop(record, asset):
    return next(p for p in record["world"]["props"] if p["id"] == asset)


def test_set_state_survives_reverse_angle_and_change_of_location():
    shots = [
        shot("station", "A clock ticks."),
        shot("station", "The clock breaks as rain starts."),
        shot("cafe, clock", "The clock gleams."),
        shot("station", "Silence."),
        shot("station", "She repairs the clock. Rain stops."),
    ]
    book = world.plan(shots, {}, "A clock breaks in the final act. The rain starts.")
    assert len(book["sets"]) == 2
    assert [s["world"]["weather"] for s in shots] == [
        "clear",
        "rain",
        "clear",
        "rain",
        "clear",
    ]
    assert [prop(s, "clock")["state"] for s in shots] == [
        "intact",
        "broken",
        "intact",
        "broken",
        "intact",
    ]
    assert [prop(shots[i], "clock")["x"] for i in (0, 1, 3, 4)] == [
        prop(shots[0], "clock")["x"]
    ] * 4
    assert prop(shots[0], "clock")["focus"]
    assert not prop(shots[3], "clock").get("focus")
    assert book["sets"]["studio.station"]["props"] != shots[1]["world"]["props"]
    assert (
        world.plan(shots, {}, "A clock breaks in the final act. The rain starts.")
        == book
    )
    assert json.loads(json.dumps(shots)) == shots


def test_mechanical_clock_signed_motion_and_freeze():
    shots = [
        shot("railway station", "The clock is stopped at 4:47."),
        shot("station", "Clock runs backwards."),
        shot("station", "Waiting."),
    ]
    world.plan(shots, {})
    assert [(prop(s, "clock")["dial"], prop(s, "clock")["rate"]) for s in shots] == [
        (17220, 0),
        (17220, -1),
        (17214, -1),
    ]


def test_named_spaces_custom_furnishings_and_weather():
    shots = [
        shot("Workshop @west, windowless with a stool and a lamp", "Lamp goes dark."),
        shot("Workshop @east, no shelves, snow"),
        shot("Workshop @west", "The stool disappears."),
        shot("Workshop @west", "Silence."),
    ]
    book = world.plan(shots, {})
    assert len(book["sets"]) == 2
    assert not shots[0]["world"]["window"]
    assert prop(shots[0], "light")["state"] == "off"
    assert prop(shots[1], "light")["state"] == "intact"
    assert not any(p["id"] == "shelf" for p in shots[1]["world"]["props"])
    assert prop(shots[-1], "chair")["state"] == "removed"
    assert shots[1]["world"]["weather"] == "snow"


@pytest.mark.parametrize(
    ("kind", "place"),
    [
        ("product studio with glossy floor", "studio"),
        ("bare studio with a textured wall", "studio"),
        ("space station in orbit", "space"),
        ("camera tracks across an island", "coast"),
    ],
)
def test_empty_stages_stay_empty(kind, place):
    shots = [shot(kind, location=place)]
    world.plan(shots, {})
    assert not shots[0]["world"]["props"]
    assert not shots[0]["world"]["interior"]


def test_catalogue_geometry_and_licensing():
    assert (
        world.search("an abandoned railway platform with a clock")[0]["id"] == "rails"
    )
    assert not world.search("no clocks")
    for entry in world.catalogue():
        assert entry["source"] and entry["license"]
        if "file" in entry:
            continue
        batch = stage.furniture({**entry, "state": "intact"}, 4873)
        assert len(batch.faces) == len(batch.surfaces) > 0
        assert all(0 <= i < len(batch.vertices) for f in batch.faces for i in f)
        for axis, size in zip(zip(*batch.vertices), entry["size"], strict=True):
            assert max(axis) - min(axis) <= size + 0.0001, entry["id"]


@pytest.mark.parametrize("name", world.SETS)
def test_sets_are_built_off_the_performance_lane(name):
    shots = [
        shot(name, location="city" if name in ("street", "park", "pier") else "studio")
    ]
    book = world.plan(shots, {})
    room = shots[0]["world"]
    assert room["name"] == name
    geometry = stage.architecture(room, True)
    assert geometry.faces and geometry.vertices
    assets = {entry["id"]: entry for entry in book["catalogue"]}
    floor = []
    for p in room["props"]:
        entry = assets[p["id"]]
        if entry["mount"] == "floor":
            width, depth, _ = entry["size"]
            assert p["y"] - depth / 2 > 0.75
            floor.append((p["x"], p["y"], width, depth))
    for (x, y, w, d), (a, b, u, v) in combinations(floor, 2):
        assert abs(x - a) > (w + u) / 2 or abs(y - b) > (d + v) / 2


def test_opt_in_asset_metadata_and_digest(monkeypatch, tmp_path):
    file = tmp_path / "registry.json"
    monkeypatch.setattr(world, "MANIFEST", file)
    monkeypatch.setattr(
        director, "inspect_asset", lambda filename: {"sha256": "a" * 64}
    )
    entry = {
        "id": "armillary",
        "file": "sphere.glb",
        "tags": "armillary|brass sphere",
        "size": [0.6, 0.6, 1.1],
        "source": "Local test",
        "license": "CC0-1.0",
        "sha256": "a" * 64,
    }
    file.write_text(json.dumps([entry]))
    shots = [shot("office with a brass sphere")]
    world.plan(shots, {})
    assert prop(shots[0], "armillary")["file"] == "sphere.glb"
    for key, value in (
        ("file", "../sphere.glb"),
        ("license", ""),
        ("size", [1000, 1, 1]),
        ("sha256", "b" * 64),
        ("tags", "a.*|b"),
    ):
        file.write_text(json.dumps([{**entry, key: value}]))
        with pytest.raises(ValueError):
            world.plan(shots, {})


def test_global_location_does_not_leak_into_outdoor_cuts():
    shots = [
        shot("train station"),
        shot("empty coastline", location="coast"),
        shot("evergreens", location="forest"),
        shot("station", location="coast"),
        shot("", location="coast"),
    ]
    world.plan(
        shots,
        {"story": "The station waits in the distance."},
        "The station with a bench overlooks a coastline.",
    )
    assert [s["world"]["name"] for s in shots] == [
        "station",
        "coast",
        "forest",
        "station",
        "coast",
    ]
    for i in (1, 2, 4):
        assert shots[i]["world"]["props"] == []


def test_outdoor_language_and_natural_ground():
    shots = [
        shot("forest with mossy trunks, fern undergrowth", location="forest"),
        shot("railway station, cracked gravel track bed", location="city"),
        shot("coastal cliff path, tall grass", location="coast"),
    ]
    world.plan(shots, {})
    assert not shots[0]["world"]["props"]
    assert not {"luggage", "bed"}.intersection(
        prop["id"] for prop in shots[1]["world"]["props"]
    )
    for s in (shots[0], shots[2]):
        g = stage.architecture(s["world"], True)
        assert "loam" in g.surfaces
        assert "stone" not in g.surfaces
        assert max(g.vertices[i][2] for i in g.faces[0]) == 0
