"""Offline integration tests for new projects. No web access or model downloads."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

import director
import film
import portable
import production
import render
import research
import studio
from story_craft import export_text


def idea(i):
    return {
        "title": f"Choice {i}",
        "premise": f"A potter takes a different turn {i} and saves the day.",
        "detail": "Salt leaves a trace.",
        "visual": "Sunlight on salt crystals.",
        "sources": [1],
    }


def packet():
    return research.save(
        "Tidal flats",
        [
            {
                "title": "Tide report",
                "url": "https://example.com/tide",
                "note": "Repeated tides leave visible traces.",
            }
        ],
        [idea(i) for i in range(3)],
    )


def document():
    return json.loads(
        (Path(__file__).parents[1] / "examples/platform.json").read_text()
    )


def test_online_is_explicit(monkeypatch):
    def forbidden(*args):
        pytest.fail(
            "Saving or reusing existing research must not make network requests"
        )

    monkeypatch.setattr(research, "_fetch", forbidden)
    p = packet()
    data = research.select(p["research_id"], 2)
    assert "Choice 1" in research.context(data)
    assert "Choice 0" not in research.context(data)
    assert "example.com/tide" in research.bibliography(data)
    assert portable.read_research(p["research_id"])["ideas"][1] == idea(1)
    assert research.select(None, None) is None
    assert research.context(None) == ""
    assert research.bibliography(None) == ""


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "http://localhost/data",
        "https://u:p@example.org/a",
        "file:///tmp/note",
        "https://a.test/ a",
    ],
)
def test_no_unsafe_source_links(url):
    with pytest.raises(ValueError):
        research.Source(title="Location", url=url, note="Ordinary source data.")


def test_mcp_citation_validation():
    p = packet()
    with pytest.raises(ValueError):
        research.get("../unrelated.json")
    with pytest.raises(ValueError):
        research.select(p["research_id"], 0)
    for ids in [[0], [2], [1, 1], []]:
        with pytest.raises(ValueError):
            research.save(
                p["topic"], p["sources"], [idea(0), idea(1), dict(idea(2), sources=ids)]
            )


def test_public_topic_only(monkeypatch):
    calls = []

    def fetch(url, params):
        calls.append((url, params))
        if "openalex" in url:
            raise OSError("unavailable")
        return {
            "pages": [
                {
                    "title": "Harbour",
                    "key": "Harbour",
                    "description": "Shelter for boats",
                    "excerpt": "A <b>safe</b> harbour.",
                },
                {
                    "title": "Movie",
                    "key": "Movie",
                    "description": "2022 film",
                    "excerpt": "Unrelated film plot",
                },
            ]
        }

    monkeypatch.setattr(research, "_fetch", fetch)
    refs = research.search("tidal ports")
    assert len(refs) == 1 and "A safe harbour" in refs[0]["note"]
    assert len(calls) == 2
    assert all(args.get("q", args.get("search")) == "tidal ports" for _, args in calls)
    with pytest.raises(ValueError):
        research.search("x" * 181)


def test_plan_roundtrip_propagates_research(monkeypatch):
    dossier = research.select(packet()["research_id"], 1)
    doc = document()
    doc["research"] = dossier
    doc["timeline"] = [{"world": {"props": ["bogus"]}}]
    doc["folder"] = "/unknown"
    plan = studio.load_plan(doc)
    assert "folder" not in plan and "timeline" not in plan
    assert "Tide report" in export_text(plan)
    assert production.compile_plan(plan)["research"] == dossier
    assert studio.load_plan(plan) == plan
    prompts = []

    def model(prompt, schema):
        prompts.append(prompt)
        if "chapters" in schema["properties"]:
            treatment = doc["treatment"].copy()
            title = treatment.pop("title")
            look = treatment.pop("look")
            result = {
                "title": title,
                "look": look,
                "treatment": treatment,
                "chapters": [
                    {
                        k: doc["shots"][0][k]
                        for k in ("rim", "key", "backdrop", "chapter")
                    }
                    | {"event": "The tide leaves a trace."}
                ],
            }
        else:
            result = {"shots": [doc["shots"][0]]}
        return json.dumps(result), {"model": "test"}

    monkeypatch.setattr(director, "request", model)
    film.design("One empty beach", seconds=6, packet=dossier)
    assert len(prompts) == 2 and all(
        "Choice 0" in p and "Choice 2" not in p for p in prompts
    )


def test_one_shot_edit_and_recut():
    parent = studio.load_plan(document())
    parent["production"] = production.compile_plan(parent)
    revised = deepcopy(parent)
    revised["shots"][1]["camera_overrides"] = {"focus": "deep", "warmth": -0.8}
    revised["shots"][1]["set_design"] = "Apartment with a plant"
    changed = production.compile_plan(revised, parent, 1)
    assert changed["timeline"][1]["cinema"]["warmth"] == -0.8
    for i, d in enumerate(changed["timeline"]):
        if i != 1:
            assert d == parent["production"]["timeline"][i]
    cut, story = studio.edit_plan(parent, {"order": [2, 1, 2]})
    assert cut == [parent["shots"][1], parent["shots"][0], parent["shots"][1]]
    assert story == parent["treatment"]
    for order in [[0], [False, 1], [], [300], ["2"], [1] * 42]:
        with pytest.raises(ValueError):
            studio.edit_plan(parent, {"order": order})
    actors = deepcopy(story["cast"])
    actors[0]["voice"] = "bm_george"
    actors[1]["hair"] = "coil"
    _, recast = studio.edit_plan(parent, {"cast": actors})
    assert recast["cast"] == actors
    assert parent["treatment"] != recast
    actors[0]["name"] = "wrong identity"
    with pytest.raises(ValueError):
        studio.edit_plan(parent, {"cast": actors})


def test_animatic_retains_board_frames(project):
    t = studio.load_plan(document())
    t["asset"] = director.inspect_asset("film")
    job, keys = render.prepare(project.home, t, "animatic")
    full, fullkeys = render.prepare(project.home, t, "draft")
    assert keys == fullkeys
    assert sum(len(x["frames"]) for x in full["renders"]) == 60 * 24
    for b, k in zip(job["board"], job["renders"], strict=True):
        assert b in k["frames"] and len(k["frames"]) < len(
            full["renders"][k["index"]]["frames"]
        )


def test_silence_and_missing_voice_kit(project, monkeypatch):
    t = studio.load_plan(document())
    t["asset"] = director.inspect_asset("film")
    job, _ = render.prepare(project.home, t, "board")
    monkeypatch.setenv("KINETIC_SPEECH", str(project.home / "absent"))
    with pytest.raises(ValueError, match="setup-speech"):
        production.audio(project.home, job, production.compile_plan(t), project.home)
    for s in job["shots"]:
        s["sound"] = "silence"
    assert (
        production.audio(project.home, job, production.compile_plan(t), project.home)
        is None
    )


def test_explicit_lines_added_only_when_needed(monkeypatch):
    t = studio.load_plan(document())
    shots = t["shots"]
    for s in shots:
        s["dialogue"] = ""
    monkeypatch.setattr(
        director,
        "request",
        lambda *a: (
            json.dumps(
                {"lines": [{"shot": 2, "speaker": "lead", "text": "What time is it?"}]}
            ),
            {"model": "test"},
        ),
    )
    film.dialogue_pass(
        shots, t["brief"], t["treatment"], {"calls": 0, "seconds": 0, "tokens": 0}
    )
    assert shots[1]["dialogue"] == "What time is it?"
    assert all(not s["dialogue"] for i, s in enumerate(shots) if i != 1)
