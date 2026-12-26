"""Camera design, guardrails and review without a graphics dependency."""

import json

import pytest
from PIL import Image

import cinema
import visual_review as qa


def shot(**updates):
    return {
        "time": "day",
        "framing": "close",
        "lens": 65,
        "subject": "lead",
        "action": "travel",
        "move": "track",
        "beat": "The woodworker reaches for the hinge.",
        **updates,
    }


def test_creative_direction_and_repeat_planning():
    shots = [shot(), shot(move="static", title="Still")]
    original = [dict(s) for s in shots]
    treatment = {"look": "natural", "visual": "Warm, high-key, soft light."}
    cinema.plan(
        shots, treatment, "Icy, low-key light. Handheld, rack focus, f/2.8, low angle."
    )
    p, q = [s["cinema"] for s in shots]
    assert p["warmth"] < 0 and p["fill"] < 0.18 and p["softness"] > 0.85
    assert p["focus"] == "rack" and p["aperture"] == 2.8 and p["viewpoint"] == "low"
    assert p["handheld"] and not q["handheld"]
    assert q["focus"] == "deep"
    assert p["shutter"] == 0
    cinema.plan(shots, treatment, "No handheld, no motion blur, deep focus", "paper")
    assert shots[0]["cinema"]["focus"] == "deep"
    assert not shots[0]["cinema"]["handheld"]
    assert not shots[0]["cinema"]["shutter"]
    assert shots[0]["cinema"]["warmth"] > 0
    for s in shots:
        s.pop("cinema")
    assert shots == original


def test_manual_controls_and_monochrome():
    a = shot(camera_overrides={"exposure": -1.4, "auto": False, "warmth": 0.4})
    cinema.plan([a], {}, "Soft contrast", "noir")
    p = a["cinema"]
    assert p["saturation"] == 0 and p["contrast"] < 0
    assert (p["exposure"], p["warmth"], p["auto"]) == (-1.4, 0.4, False)


@pytest.mark.parametrize(
    "value",
    [
        {"exposure": 3.1},
        {"contrast": float("nan")},
        {"softness": -0.01},
        {"shutter": True},
        {"auto": 1},
        {"focus": "macro"},
        {"unrelated": "value"},
        [],
    ],
)
def test_invalid_overrides(value):
    with pytest.raises((TypeError, ValueError), match="amera"):
        cinema.plan([shot(camera_overrides=value)], {}, "")


def test_meter_ignores_scope_matte_and_extremes_are_bounded():
    matte = [[0] * 160] * 12
    result = qa.inspect_luma(matte + [[0, 25] * 80] * 66 + matte)
    assert result["near_black"] == 0.5
    assert qa.warnings(result)
    a = shot(cinema={"auto": True})
    assert qa.adjustment(result, a) == 1
    white = qa.inspect_luma([[230, 255] * 80] * 90)
    assert qa.adjustment(white, a) == -0.75
    night = qa.inspect_luma([[0, 48] * 80] * 90)
    assert qa.adjustment(night, a) > 0
    assert qa.adjustment(night, dict(a, time="night")) == 0
    blank = qa.inspect_luma([[0] * 160] * 90)
    assert "Blank" in qa.warnings(blank)[0]
    assert not qa.adjustment(blank, a)
    a["cinema"]["auto"] = False
    assert not qa.adjustment(result, a)


def test_new_board_report_checks_cuts_and_stride(tmp_path):
    review = {
        "metrics": {"median": 95},
        "issues": [],
        "corrections": ["Metered +0.6 EV"],
    }
    (tmp_path / "inspection.json").write_text(json.dumps(review))
    image = Image.new("RGB", (160, 90), "black")
    image.save(tmp_path / "0001.png")
    image.paste("white", (0, 0, 80, 90))
    image.save(tmp_path / "0013.png")
    job = {
        "shots": [
            shot(cinema={"auto": True}),
            shot(cinema={"auto": True}, stand_in="Glass missing"),
        ],
        "board": [13, 13],
        "renders": [
            {"index": i, "directory": str(tmp_path), "frames": [1, 4, 7, 10, 13]}
            for i in range(2)
        ],
    }
    info = qa.report(tmp_path, job)
    assert json.loads((tmp_path / "review.json").read_text()) == info
    assert info["issues"] == 4 and info["corrections"] == 2
    assert "Blank" in info["shots"][0]["issues"][0]
    assert "identical" in info["shots"][1]["issues"][1]
    assert "Glass missing" in info["shots"][1]["issues"][2]
    assert info["shots"][0]["samples"] == [1, 13]
    for render in job["renders"]:
        render["frames"] = []
    assert qa.report(tmp_path, job)["shots"][0]["samples"] == []


def test_builtin_hdri_explicit_natural_only():
    a = shot(beat="[hdri:forest]")
    cinema.plan([a], {}, "Normal day", "natural")
    assert "environment" not in a["cinema"]
    cinema.plan([a], {}, "Striking highlights [hdri:studio]", "natural")
    assert a["cinema"]["environment"]["file"] == "studio.exr"
    assert a["cinema"]["environment"]["license"] == "CC0"
    cinema.plan([a], {}, "[hdri:studio]", "paper")
    assert "environment" not in a["cinema"]


def test_hdr_metadata_and_digest(tmp_path, monkeypatch):
    import hashlib

    monkeypatch.setattr(cinema, "LIGHTING", tmp_path)
    for invalid in ("../a.hdr", "/tmp/city.exr", "film.py", "fake"):
        with pytest.raises(ValueError):
            cinema.environment(f"[hdri:{invalid}]")
    path = tmp_path / "atrium.exr"
    path.write_bytes(b"test-map")
    with pytest.raises(ValueError, match="metadata"):
        cinema.environment("[hdri:atrium.exr]")
    (tmp_path / "atrium.exr.json").write_text(
        json.dumps(
            {
                "license": "Custom",
                "source": "Photographer",
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    )
    env = cinema.environment("[hdri:atrium.exr]")
    assert env["source"] == "Photographer" and not env["builtin"]
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        cinema.environment("[hdri:atrium.exr]")


def test_rigged_subjects_skip_cuda_motion_blur():
    shots = [
        shot(subject=s, camera_overrides={"shutter": 180})
        for s in ("lead", "pair", "partner", "ship")
    ]
    cinema.plan(shots, {}, "", "natural")
    assert [s["cinema"]["shutter"] for s in shots] == [0, 0, 0, 180]
