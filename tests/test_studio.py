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
