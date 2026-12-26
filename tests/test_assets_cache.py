"""Exercise the actual GLB reader and render planning using a tiny embedded triangle."""

import copy
import hashlib
import json
import struct
from pathlib import Path

import pytest

import director
import render


def triangle(**overrides):
    geometry = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    meta = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "Triangle"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "buffers": [{"byteLength": len(geometry)}],
        "bufferViews": [{"buffer": 0, "byteLength": len(geometry)}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [0, 0, 0],
                "max": [1, 1, 0],
            }
        ],
        **overrides,
    }
    data = json.dumps(meta).encode()
    data += b" " * (-len(data) % 4)
    chunks = struct.pack("<I4s", len(data), b"JSON") + data
    chunks += struct.pack("<I4s", len(geometry), b"BIN\x00") + geometry
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def test_asset_change_invalidates_existing_take(project, take):
    path = project.assets / "sample.glb"
    content = triangle()
    path.write_bytes(content)
    asset = director.inspect_asset(path.name)
    assert asset["sha256"] == hashlib.sha256(content).hexdigest()
    assert asset["parts"] == ["Triangle"]
    assert asset["assembly"] is False
    take["asset"] = asset
    old_job, old_keys = render.prepare(project.home, take, "preview")
    assert Path(old_job["glb"]) == path
    path.write_bytes(triangle(nodes=[{"mesh": 0, "name": "Replacement"}]))
    with pytest.raises(ValueError):
        render.prepare(project.home, take, "preview")
    take["asset"] = director.inspect_asset(path.name)
    _, new_keys = render.prepare(project.home, take, "preview")
    assert old_keys != new_keys


@pytest.mark.parametrize(
    "source",
    [
        b"not a GLB",
        b"glTF",
        triangle(nodes=[]),
        triangle(images=[{"uri": "texture.png"}]),
        triangle(buffers=[{"uri": "external.bin", "byteLength": 36}]),
    ],
)
def test_invalid_or_external_glb_rejected(project, source):
    (project.assets / "bad.glb").write_bytes(source)
    with pytest.raises(ValueError):
        director.inspect_asset("bad.glb")


def test_paths_must_remain_in_asset_directory(project):
    outside = project.assets.parent / "outside.glb"
    outside.write_bytes(triangle())
    (project.assets / "linked.glb").symlink_to(outside)
    (project.assets / "wrong.gltf").write_bytes(triangle())
    for name in ("linked.glb", "../outside.glb", "wrong.gltf", "missing.glb"):
        with pytest.raises(ValueError):
            director.inspect_asset(name)


def test_shot_revision_reuses_exactly_192_frames(project, take):
    job, before = render.prepare(project.home, take, "preview")
    changed = copy.deepcopy(take)
    changed["shots"][2].update(hold=36, rim="#A8D8EA")
    _, after = render.prepare(project.home, changed, "preview")
    same = [i for i, pair in enumerate(zip(before, after)) if pair[0] == pair[1]]
    assert same == [0, 1, 3]
    assert sum(len(job["renders"][i]["frames"]) for i in same) == 192
    assert all(
        Path(t["directory"]).is_relative_to(project.home) for t in job["renders"]
    )


def test_preview_and_board_share_frames_but_final_is_independent(project, take):
    preview, keys = render.prepare(project.home, take, "preview")
    board, board_keys = render.prepare(project.home, take, "board")
    final, final_keys = render.prepare(project.home, take, "final")
    project_only, _ = render.prepare(project.home, take, "project")
    assert keys == board_keys
    assert set(keys).isdisjoint(final_keys)
    for i, (p, b, f) in enumerate(
        zip(preview["renders"], board["renders"], final["renders"])
    ):
        assert len(b["frames"]) == 1
        assert b["frames"][0] in p["frames"]
        assert p["frames"] == f["frames"] == list(range(1, director.LENGTHS[i] + 1))
        assert f["width"] == 1920
    assert not any(r["frames"] for r in project_only["renders"])


def test_renderer_update_invalidates_cached_images(project, take, monkeypatch):
    stub = project.assets.parent / "test_renderer.py"
    monkeypatch.setattr(render, "BLENDER", stub)
    stub.write_text("# first")
    _, old_keys = render.prepare(project.home, take, "preview")
    stub.write_text("# second")
    _, new_keys = render.prepare(project.home, take, "preview")
    assert set(old_keys).isdisjoint(new_keys)


def test_short_cache_is_local_to_retimed_scene(project):
    import story

    take = {"asset": director.inspect_asset("signal"), "shots": story.defaults()}
    preview, keys = render.prepare(project.home, take, "preview")
    assert sum(len(part["frames"]) for part in preview["renders"]) == 720
    take["shots"][1]["seconds"] = 8
    board, changed = render.prepare(project.home, take, "board")
    assert [n for n, (a, b) in enumerate(zip(keys, changed), 1) if a != b] == [2]
    assert board["lengths"] == [168, 192, 216, 192]
    assert [block["frames"][0] for block in board["renders"]] == board["board"]


def test_cast_changes_only_invalidate_affected_frames(project):
    import film

    actor = {
        "name": "A",
        "height": 1.6,
        "hair": "short",
        "costume": "#123456",
        "hair_color": "#101010",
        "skin": "#BB8560",
    }
    cast = [actor, dict(actor, name="B")]
    shots = film.defaults(15)
    shots[0]["subject"] = "pair"
    take = {
        "shots": shots,
        "treatment": {"cast": cast},
        "asset": director.inspect_asset("film"),
    }
    _, before = render.prepare(project.home, take, "board")
    actor["costume"] = "#77BBCC"
    _, after = render.prepare(project.home, take, "board")
    assert before[0] != after[0] and before[1] == after[1]
    cast.pop()
    with pytest.raises(ValueError, match="cast"):
        render.prepare(project.home, take, "board")


def test_sample_scenery_is_separate_from_new_stories(project):
    import film

    take = {"asset": director.inspect_asset("film"), "shots": film.defaults(15)}
    sample, old = render.prepare(project.home, take, "board")
    take["treatment"] = {"cast": []}
    fresh, new = render.prepare(project.home, take, "board")
    assert sample["legacy_scenery"] and not fresh["legacy_scenery"]
    assert set(old).isdisjoint(new)
