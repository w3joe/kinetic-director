"""Run the actual job and approval logic with in-process model and render doubles."""

import copy
import os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

import studio


@pytest.fixture
def active_take(project, take, monkeypatch):
    # Preserve the OS lock and files, substituting only the expensive child processes.
    monkeypatch.setattr(
        studio,
        "subprocess",
        SimpleNamespace(
            DEVNULL=studio.subprocess.DEVNULL,
            STDOUT=studio.subprocess.STDOUT,
            Popen=lambda *a, **kw: SimpleNamespace(pid=os.getpid()),
        ),
    )
    monkeypatch.setattr(studio, "run", lambda *a, **kw: {"frames": 288, "reused": 192})
    studio.write(studio.STATE, {"takes": [take], "locks": [], "last": None})
    return take


def submit(take, **kwargs):
    return studio.start(
        "revise", note="Add 12 frames.", shot=3, base=take["id"], **kwargs
    )


@pytest.mark.parametrize("invalid", [[0], [5], [-1], [True], [1.25], "1", None])
def test_reject_invalid_lock_numbers(active_take, invalid):
    with pytest.raises(ValueError):
        studio.locks(invalid)
    assert not studio.state()["locks"]


def test_lock_prevents_replacements_and_stale_edits(active_take):
    assert studio.locks([3, 1, 3]) == [1, 3]
    with pytest.raises(ValueError):
        submit(active_take)
    with pytest.raises(ValueError):
        studio.start("create", note="Another film")
    with pytest.raises(ValueError):
        studio.start("revise", note="Stale edit", shot=2, base="aaaaaaaaaaaa")
    assert studio.state()["last"] is None


def test_simultaneous_submissions_allow_one_worker(active_take):
    def attempt(_):
        try:
            return submit(active_take)["id"]
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        accepted = [key for key in pool.map(attempt, range(2)) if key]
    assert accepted == [studio.state()["last"]]
    with pytest.raises(ValueError):
        studio.locks([1])


def test_manual_edit_preserves_approvals_and_parent(active_take):
    studio.locks([1, 2, 4])
    job = submit(active_take, controls={"hold": 36, "rim": "#A8D8EA"})
    studio.worker(job["id"])
    assert studio.status(job["id"])["state"] == "complete"
    checks = studio.check()
    assert checks["changed"] == [3]
    assert checks["locks"] == [1, 2, 4]
    assert checks["shots"][2]["hold"] == 36
    assert studio.state()["takes"][0] == active_take
    with pytest.raises(ValueError):
        submit(active_take)


def test_compromised_edit_cannot_overwrite_other_shots(active_take, monkeypatch):
    studio.locks([1, 2, 4])
    invalid = copy.deepcopy(active_take["shots"])
    invalid[2]["hold"] = 36
    invalid[3]["title"] = "Unrequested change"
    monkeypatch.setattr(studio, "generate", lambda *a: (invalid, {}))
    job = submit(active_take)
    with pytest.raises(ValueError):
        studio.worker(job["id"])
    assert studio.status(job["id"])["state"] == "failed"
    assert studio.state()["takes"] == [active_take]


def test_render_failure_preserves_last_good_cut(active_take, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("Render cancelled")

    monkeypatch.setattr(studio, "run", fail)
    job = submit(active_take, controls={"hold": 36})
    with pytest.raises(RuntimeError, match="Render cancelled"):
        studio.worker(job["id"])
    assert studio.status(job["id"])["state"] == "failed"
    assert studio.state()["takes"] == [active_take]
    assert studio.locks([2]) == [2]


def test_short_revision_moves_timeline_and_protects_other_scenes(active_take):
    job = studio.start("sample", asset="signal", quality="project")
    studio.worker(job["id"])
    first = studio.check()
    assert first["frames"] == [168, 144, 216, 192]
    studio.locks([1, 3, 4])
    revision = studio.start(
        "revise",
        note="Lengthen scene two",
        shot=2,
        base=first["take"],
        controls={"seconds": 8, "rim": "#90DFFF"},
    )
    assert revision["asset"] == "signal"
    studio.worker(revision["id"])
    checks = studio.check()
    assert checks["frames"] == [168, 192, 216, 192]
    assert checks["changed"] == [2]
    assert checks["shots"][1]["rim"] == "#90DFFF"
    assert studio.start("render", base=checks["take"])["asset"] == "signal"


def test_story_is_default_and_approvals_cover_the_entire_timeline(active_take):
    job = studio.start("sample")
    assert job["quality"] == "board" and job["asset"] == "film"
    studio.worker(job["id"])
    board = studio.check()
    assert len(board["shots"]) == 24 and sum(board["frames"]) == 4320
    assert studio.locks([1, 24]) == [1, 24]
    with pytest.raises(ValueError):
        studio.locks([25])
    with pytest.raises(ValueError):
        studio.start("revise", note="Replace", shot=24, base=board["take"])
    edit = studio.start(
        "revise",
        note="Cool light",
        shot=17,
        base=board["take"],
        controls={"rim": "#A8D8EA"},
        quality="board",
    )
    studio.worker(edit["id"])
    revised = studio.check()
    assert revised["changed"] == [17]
    assert revised["locks"] == [1, 24]
    assert revised["shots"][16]["rim"] == "#A8D8EA"
    assert studio.start("render", base=revised["take"])["quality"] == "preview"


@pytest.fixture
def storyboard(active_take):
    job = studio.start("sample", asset="film", seconds=30, note="Four beats")
    studio.worker(job["id"])
    return studio.latest(studio.state())


def test_restyle_preserves_story_without_inference(storyboard, monkeypatch):
    import film
    import portable

    def unexpected(*args, **kwargs):
        pytest.fail("Restyling does not require inference")

    monkeypatch.setattr(film, "design", unexpected)
    job = portable.restyle_storyboard(storyboard["id"], "paper")
    assert job["origin"] == "MCP" and job["style"] == "paper"
    assert job["target_seconds"] == 30 and job["quality"] == "board"
    studio.worker(job["id"])
    old, new = studio.state()["takes"][-2:]
    assert old == storyboard and old["style"] == "original"
    assert new["base"] == old["id"] and new["note"] == old["note"]
    assert new["shots"] == old["shots"] and new["imports"] == old["imports"]
    assert set(new["outputs"]) == {"board"} and new["stats"] is None
    assert studio.check()["style"] == "paper"
    assert studio.check()["changed"] == [1, 2, 3, 4]

    edit = studio.start(
        "revise",
        note="Tighter",
        base=new["id"],
        shot=2,
        controls={"lens": 74},
        style="noir",
    )
    assert edit["style"] == "paper"
    studio.worker(edit["id"])
    checks = studio.check()
    assert checks["style"] == "paper" and checks["changed"] == [2]
    render = studio.start("render", base=checks["take"])
    assert render["style"] == "paper"
    studio.worker(render["id"])
    assert studio.check()["style"] == "paper"


def test_restyle_rejections(storyboard):
    key = storyboard["id"]
    with pytest.raises(ValueError, match="different style"):
        studio.start("restyle", base=key)
    with pytest.raises(ValueError, match="Unknown style"):
        studio.start("restyle", base=key, style="retro")
    with pytest.raises(ValueError, match="Take changed"):
        studio.start("restyle", base="000000000000", style="paper")
    with pytest.raises(ValueError, match="storyboard"):
        studio.start("restyle", base=key, style="neon", quality="preview")
    studio.locks([4])
    with pytest.raises(ValueError, match="Unlock"):
        studio.start("restyle", base=key, style="noir")
    assert studio.latest(studio.state()) == storyboard


def test_non_story_cannot_restyle(active_take):
    with pytest.raises(ValueError, match="Story mode"):
        studio.start("restyle", base=active_take["id"], style="neon")


def test_restylable_legacy_story(storyboard):
    db = studio.state()
    del db["takes"][-1]["style"]
    studio.write(studio.STATE, db)
    assert studio.check()["style"] == "original"
    job = studio.start("restyle", base=storyboard["id"], style="natural")
    studio.worker(job["id"])
    assert studio.check()["style"] == "natural"


def test_restylable_story_import_guard(storyboard, monkeypatch):
    db = studio.state()
    parent = studio.latest(db)
    parent["shots"][0]["subject"] = "bird.glb"
    parent["imports"] = {"bird.glb": "before"}
    studio.write(studio.STATE, db)
    import director

    monkeypatch.setattr(director, "inspect_asset", lambda name: {"sha256": "after"})
    monkeypatch.setattr(studio, "inspect_asset", lambda name: {"sha256": "after"})
    job = studio.start("restyle", base=parent["id"], style="neon")
    with pytest.raises(ValueError, match="imported file changed"):
        studio.worker(job["id"])
    assert studio.latest(studio.state()) == parent


@pytest.mark.parametrize("method", ["plan_storyboard", "generate_shot"])
def test_mcp_style_propagation(active_take, method):
    import portable

    job = getattr(portable, method)("Night train", style="noir")
    assert job["style"] == "noir" and job["origin"] == "MCP"


def test_story_lifecycle_keeps_text_and_explicit_style(
    active_take, monkeypatch, project
):
    import film

    story = {
        "title": "Tide",
        "story": "A tide pool slowly drains.",
        "visual": "Layered ink.",
        "throughline": "Time passes.",
        "sound": "The waves ebb.",
        "continuity": "One shell remains.",
        "cast": [],
        "look": "paper",
    }

    def model(*args, **kwargs):
        assert kwargs["style"] == "auto"
        assert kwargs["draft"] == story["story"]
        return film.defaults(12), {"treatment": story, "calls": 2}

    monkeypatch.setattr(film, "design", model)
    job = studio.start("create", note="Ebb", seconds=12, draft=story["story"])
    studio.worker(job["id"])
    assert studio.check()["treatment"] == story and studio.check()["style"] == "paper"
    edit = studio.start(
        "revise",
        base=job["id"],
        shot=1,
        note="Delay the action and cut sound.",
        controls={"timing": "late", "sound": "silence"},
    )
    studio.worker(edit["id"])
    restyle = studio.start("restyle", base=edit["id"], style="natural")
    studio.worker(restyle["id"])
    assert studio.check()["treatment"] == story
    assert studio.check()["shots"][0]["sound"] == "silence"
    output = (project.home / "outputs" / restyle["id"] / "story.txt").read_text()
    assert story["story"] in output and "NATURAL" in output
    with pytest.raises(ValueError):
        studio.start("restyle", base=restyle["id"], style="auto")
