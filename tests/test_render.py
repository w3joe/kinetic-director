"""Check the frame sequence, contact sheet and cache without requiring a GPU."""

from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

import render


@pytest.fixture
def synthetic_renderer(monkeypatch):
    """Substitute the external renderer and encoder, keeping real files and links."""
    settings = {"offset": 0.0, "blank": False}

    def blender(cmd, **kwargs):
        job = render.read(Path(cmd[-1]))
        folder = Path(job["folder"])
        report = {
            "backend": "TEST",
            "projection": [
                [i + 1, f, 0.5, 0.5, 1] for i in range(4) for f in (1, 2, 3)
            ],
        }
        report["projection"][3][2] += settings["offset"]
        render.write(folder / "validation.json", report)
        lines = []
        for block in job["renders"]:
            index = block["index"]
            image = Image.new("RGB", (16, 10), job["shots"][index]["rim"])
            if not settings["blank"]:
                image.paste("black", (0, 0, 8, 10))
            for frame in block["frames"]:
                path = Path(block["directory"]) / f"{frame:04}.png"
                if not path.exists():
                    image.save(path)
                    lines.append(f"FRAME {index + 1} {frame}\n")
        return nullcontext(SimpleNamespace(stdout=lines, returncode=0))

    def encode(cmd, **kwargs):
        sequence = Path(cmd[cmd.index("-i") + 1]).parent
        assert sorted(p.name for p in sequence.glob("*.png")) == [
            f"{i:04}.png" for i in range(1, 289)
        ]

    monkeypatch.setattr(
        render,
        "subprocess",
        SimpleNamespace(
            PIPE=render.subprocess.PIPE,
            STDOUT=render.subprocess.STDOUT,
            Popen=blender,
            run=encode,
        ),
    )
    return settings


def test_revision_reuses_actual_frame_files(project, take, synthetic_renderer):
    first, second = project.home / "first", project.home / "second"
    original = render.run(first, take, "preview")
    assert original["frames"] == 288
    assert original["reused"] == 0
    take["shots"][2].update(hold=36, rim="#A8D8EA")
    revision = render.run(second, take, "preview")
    assert revision["reused"] == 192
    for frame in range(1, 289):
        filename = f"frames/{frame:04}.png"
        same = (first / filename).samefile(second / filename)
        assert same == (frame <= 120 or frame > 216)
    for i in (1, 2, 4):
        thumb = f"shot-{i}.jpg"
        assert (first / thumb).read_bytes() == (second / thumb).read_bytes()
    assert (first / "board.jpg").read_bytes() != (second / "board.jpg").read_bytes()


@pytest.mark.parametrize("issue", [{"offset": 0.04}, {"blank": True}])
def test_reject_incorrect_match_or_blank_frame(
    project, take, synthetic_renderer, issue
):
    synthetic_renderer.update(issue)
    folder = project.home / "bad"
    with pytest.raises(ValueError):
        render.run(folder, take, "board")
    assert not (folder / "result.json").exists()


def test_story_style_changes_cache_but_preserves_camera_and_timing(project):
    import director
    import film

    take = {"asset": director.inspect_asset("film"), "shots": film.defaults(30)}
    baseline, keys = render.prepare(project.home, take, "board")
    assert baseline["style"] == "original"
    assert (
        render.prepare(project.home, dict(take, style="original"), "board")[1] == keys
    )
    unique = set(keys)
    for style in ["natural", "neon", "noir", "paper"]:
        styled = dict(take, style=style)
        job, keys = render.prepare(project.home, styled, "board")
        assert job["style"] == style
        assert job["shots"] == baseline["shots"]
        assert job["board"] == baseline["board"]
        assert not unique.intersection(keys)
        unique.update(keys)
        assert render.prepare(project.home, styled, "preview")[1] == keys
        if style == "natural":
            assert job["renders"][0]["samples"] == 8
            assert (
                render.prepare(project.home, styled, "final")[0]["renders"][0][
                    "samples"
                ]
                == 24
            )
