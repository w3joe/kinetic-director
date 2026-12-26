"""Performance planning and local motion data. No Blender or model required."""

import json
from copy import deepcopy

import pytest

import cast

TREATMENT = {
    "cast": [{"name": "Ari"}, {"name": "Bea"}],
    "story": "Ari, a baker in glasses, steps outside. Bea, wearing a scarf and coat, follows.",
}


def actor(beat, subject="lead", **kwargs):
    return {"subject": subject, "beat": beat, **kwargs}


def test_recurring_identity_and_context():
    shots = [
        actor("Ari smiles."),
        actor("Clouds.", "none"),
        actor("Bea turns.", "partner"),
        actor("Ari runs.", "pair"),
    ]
    cast.plan(shots, TREATMENT)
    lead = shots[0]["performance"]["lead"]
    partner = shots[2]["performance"]["partner"]
    pair = shots[3]["performance"]
    assert "performance" not in shots[1]
    assert lead["emotion"] == "joy" and partner["emotion"] == "neutral"
    assert lead["wardrobe"] == "apron" and lead["glasses"] and not lead["scarf"]
    assert partner["scarf"] and partner["wardrobe"] == "coat" and not partner["glasses"]
    assert lead["seed"] == pair["lead"]["seed"] != partner["seed"]
    assert pair["lead"]["gait"] == "run" and pair["partner"]["gait"] == "still"
    first = deepcopy(shots)
    assert cast.plan(shots, TREATMENT) == first
    shots[0]["subject"] = "none"
    cast.plan(shots, TREATMENT)
    assert "performance" not in shots[0]


def test_sitting_and_resuming_motion():
    shots = [
        actor("Ari sits and smiles."),
        actor("Ari looks away.", emotion="fear"),
        actor("Ari walks home.", action="depart"),
    ]
    cast.plan(shots, TREATMENT)
    assert [s["performance"]["lead"]["gait"] for s in shots] == ["sit", "sit", "walk"]
    assert shots[1]["performance"]["lead"]["emotion"] == "fear"


def test_prop_handoff_with_cutaway_and_reversed_roles():
    shots = [
        actor("Bea lifts a letter.", "partner"),
        actor("Bea hands the letter to Ari.", "pair", performer="partner"),
        actor("Traffic passes.", "none"),
        actor("The two smile.", "pair"),
        actor("Ari pockets the letter."),
    ]
    cast.plan(shots, TREATMENT)
    assert shots[0]["performance"]["partner"]["prop"] == "letter"
    handoff = shots[1]["performance"]
    assert handoff["lead"]["exchange"] == "take"
    assert handoff["partner"]["exchange"] == "give"
    assert shots[3]["performance"]["lead"]["prop"] == "letter"
    assert not shots[3]["performance"]["partner"]["prop"]
    assert not shots[4]["performance"]["lead"]["prop"]


def test_choreography_cannot_create_props_from_names_or_verbs():
    shots = [
        actor("Teal raises both hands, conducting the wind. Rose follows.", "pair"),
        actor(
            "Rose sweeps both arms wide. Teal turns to watch.",
            "pair",
            performer="partner",
        ),
        actor("The pair bow in unison.", "pair", performer="both"),
        actor("The pair rise slowly.", "pair", performer="both"),
    ]
    t = {"cast": [{"name": "Teal"}, {"name": "Rose"}]}
    cast.plan(shots, t)
    for s in shots:
        assert all(
            not c["prop"] and not c["exchange"] for c in s["performance"].values()
        )
    a, b, c, d = [s["performance"] for s in shots]
    assert a["lead"]["gesture"] == a["partner"]["gesture"] == "conduct"
    assert a["lead"]["two_arms"] and a["partner"]["delay"] > 0
    assert b["partner"]["gesture"] == "sweep" and b["lead"]["gesture"] == "turn"
    assert c["lead"]["gesture"] == c["partner"]["gesture"] == "bow"
    assert c["lead"]["delay"] == c["partner"]["delay"] == 0
    assert d["lead"]["gesture"] == d["partner"]["gesture"] == "recover"


def test_mocap_packs_joint_positions_in_blender_axes(tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "CLIPS", tmp_path)
    pose = [{"x": 0, "y": 0, "z": 0} for _ in range(33)]
    pose[11] = [0.4, -0.6, 0.2]
    (tmp_path / "pose-2.json").write_text(json.dumps({"fps": 30, "frames": [pose]}))
    shots = [actor("Bea stops.", "pair", performer="partner")]
    cast.plan(shots, TREATMENT, "use [capture:pose-2]")
    clip = shots[0]["performance"]["partner"]["clip"]
    assert clip["poses"][0][0] == [0.4, 0.2, 0.6]
    assert len(clip["poses"][0]) == 12 and clip["fps"] == 30
    assert "clip" not in shots[0]["performance"]["lead"]


@pytest.mark.parametrize(
    "slug", ["", "../file", "missing", "abs/path", " spaced", "x" * 49]
)
def test_bad_capture_names(slug, tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "CLIPS", tmp_path)
    with pytest.raises(ValueError, match="motion|capture"):
        cast.plan([actor(f"Walk. [capture:{slug}]")], TREATMENT)


@pytest.mark.parametrize(
    "bad",
    [
        {"fps": 0, "frames": []},
        {"fps": 24, "frames": [[1] * 32]},
        {"fps": 30, "frames": [[[0, 0, 1e25]] * 33]},
    ],
)
def test_clip_validation(bad, tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "CLIPS", tmp_path)
    (tmp_path / "broken.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="clip format"):
        cast.plan([actor("Look. [capture:broken]")], TREATMENT)


def test_missing_actor_never_creates_placeholder():
    with pytest.raises(ValueError, match="story cast"):
        cast.plan([actor("No actor.")], {})


def test_named_clauses_keep_wardrobe_and_props_separate():
    t = deepcopy(TREATMENT)
    t["story"] = (
        "Ari, a baker in glasses, and Bea, a mechanic in a red suit, greet each other."
    )
    shots = [
        actor(
            "Ari waves both hands. Bea watches, holding a flower.",
            "pair",
            performer="lead",
        )
    ]
    cast.plan(shots, t)
    a, b = shots[0]["performance"].values()
    assert a["wardrobe"] == "apron" and a["glasses"]
    assert b["wardrobe"] == "suit" and not b["glasses"]
    assert not a["prop"] and b["prop"] == "flower"


def test_anonymous_continuity_belongs_to_lead_and_names_allow_accent_variants():
    t = {
        "cast": [{"name": "Éloise"}, {"name": "Milo"}],
        "story": "Eloise wears a scarf. Milo adjusts his glasses.",
        "continuity": "Ink-blue work coat. A loupe on a leather cord.",
    }
    shots = [actor("Eloise holds the phone.", "pair")]
    cast.plan(shots, t, "An elderly person arrives at a station.")
    a, b = shots[0]["performance"].values()
    assert a["wardrobe"] == "coat" and a["pendant"] and a["mature"] and a["scarf"]
    assert a["prop"] == "phone" and not a["glasses"]
    assert b["glasses"] and b["wardrobe"] == "shirt" and not b["pendant"]
