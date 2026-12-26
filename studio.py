"""Single-writer project store shared by Portable, review UI and CLI."""

import argparse
import fcntl
import json
import subprocess
import sys
import time
import traceback
import uuid
from contextlib import contextmanager
from pathlib import Path

from director import (
    BRIEF,
    HOME,
    ROOT,
    SIGNAL_BRIEF,
    defaults,
    frame_counts,
    generate,
    inspect_asset,
    validated,
)
from render import read, run, write

STATE = HOME / "state.json"


@contextmanager
def mutex():
    HOME.mkdir(exist_ok=True, parents=True)
    with (HOME / "mutex").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def jobfile(key):
    if not isinstance(key, str) or len(key) != 12 or not key.isalnum():
        raise ValueError("Invalid job ID")
    return HOME / "jobs" / (key + ".json")


def status(key):
    j = read(jobfile(key))
    if not j:
        raise ValueError("Unknown job")
    if (
        j["state"] == "running"
        and j.get("pid")
        and not Path(f"/proc/{j['pid']}").exists()
        and sys.platform == "linux"
    ):
        j.update(state="failed", error="Worker exited. Retry the job.")
    return j


def state():
    return read(STATE, {"takes": [], "locks": [], "last": None})


def latest(db):
    if not db["takes"]:
        raise ValueError("Create your first take")
    return db["takes"][-1]


def active(db):
    return db["last"] and status(db["last"])["state"] == "running"


def locks(numbers):
    if not isinstance(numbers, list) or any(
        type(n) != int or not 1 <= n <= 4 for n in numbers
    ):
        raise ValueError("Use shot numbers 1–4")
    with mutex():
        db = state()
        if active(db):
            raise ValueError("Wait until the current job finishes")
        latest(db)
        db["locks"] = sorted(set(numbers))
        write(STATE, db)
    return db["locks"]


def start(
    action,
    note="",
    shot=0,
    quality="preview",
    asset="umbra",
    base=None,
    origin="CLI",
    controls=None,
):
    if action not in ("create", "revise", "render", "sample"):
        raise ValueError("Invalid action")
    if quality not in ("preview", "board", "final", "project"):
        raise ValueError("Invalid quality")
    if not isinstance(note, str) or len(note) > 4000:
        raise ValueError("Maximum 4000 characters")
    if action in ("revise", "create") and not note.strip():
        raise ValueError("Add a direction")
    with mutex():
        db = state()
        if active(db):
            raise ValueError("A job is already running")
        if action in ("revise", "render"):
            current = latest(db)
            asset = current["asset"]["name"]
            if base != current["id"]:
                raise ValueError("Take changed. Reload before editing.")
            if action == "revise":
                if type(shot) != int or not 1 <= shot <= 4:
                    raise ValueError("Choose shot 1–4")
                if shot in db["locks"]:
                    raise ValueError("Shot is locked")
        else:
            if db["locks"]:
                raise ValueError(
                    "Unlock approved shots before generating an entirely new film"
                )
            inspect_asset(asset)
        key = uuid.uuid4().hex[:12]
        j = {
            "id": key,
            "action": action,
            "shot": shot,
            "base": base,
            "asset": asset,
            "quality": quality,
            "note": note,
            "state": "running",
            "phase": "Starting",
            "since": time.time(),
            "origin": origin,
            "controls": controls,
        }
        write(jobfile(key), j)
        with (HOME / "jobs" / f"{key}.log").open("w") as log:
            p = subprocess.Popen(
                [sys.executable, str(ROOT / "studio.py"), "worker", key],
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        j["pid"] = p.pid
        write(jobfile(key), j)
        db["last"] = key
        write(STATE, db)
        return j


def worker(key):
    with mutex():
        j = status(key)
        db = state()

    def progress(**kw):
        j.update(kw)
        write(jobfile(key), j)

    try:
        action = j["action"]
        if action in ("revise", "render"):
            parent = latest(db)
            asset = parent["asset"]
            shots = parent["shots"]
        else:
            asset = inspect_asset(j["asset"])
            shots = None
        if action == "render":
            take = parent
        else:
            stats = None
            if asset.get("story"):
                import story
            if action == "sample":
                designs = story.defaults() if asset.get("story") else defaults()
            else:
                progress(
                    phase="Applying controls"
                    if j["controls"] is not None
                    else "Qwen4 · directing "
                    + ("shot " + str(j["shot"]) if shots else "four shots")
                )
                if j["controls"] is not None:
                    designs = list(shots)
                    designs[j["shot"] - 1] = dict(
                        designs[j["shot"] - 1], **j["controls"]
                    )
                    designs = validated(asset, designs)
                elif asset.get("story"):
                    designs, stats = story.design(
                        j["note"], shots, j["shot"] - 1 if shots else None
                    )
                else:
                    designs, stats = generate(
                        j["note"], asset, shots, j["shot"] - 1 if shots else None
                    )
            if shots:
                for n, (a, b) in enumerate(zip(shots, designs), 1):
                    if (n != j["shot"] or n in db["locks"]) and a != b:
                        raise ValueError("Protected shot changed")
            take = {
                "id": key,
                "asset": asset,
                "shots": designs,
                "stats": stats,
                "note": j["note"],
                "origin": j["origin"],
                "base": j["base"],
                "outputs": {},
            }
        progress(phase="Validating")
        folder = HOME / "outputs" / key
        write(folder / "take.json", take)
        result = run(folder, take, j["quality"], progress)
        take["outputs"][j["quality"]] = dict(id=key, **result)
        with mutex():
            if action != "render":
                db["takes"].append(take)
            write(STATE, db)
            progress(
                state="complete",
                phase="Ready",
                take=take["id"],
                seconds=round(time.time() - j["since"], 2),
            )
    except Exception as exc:
        traceback.print_exc()
        progress(state="failed", phase="Stopped", error=str(exc)[:512])
        raise


def check():
    db = state()
    take = latest(db)
    validated(take["asset"], take["shots"])
    comparisons = []
    if take["base"]:
        old = next(t for t in db["takes"] if t["id"] == take["base"])
        comparisons = [
            i + 1 for i, (a, b) in enumerate(zip(old["shots"], take["shots"])) if a != b
        ]
    return {
        "take": take["id"],
        "changed": comparisons,
        "frames": frame_counts(take),
        "locks": db["locks"],
        "shots": take["shots"],
        "outputs": take["outputs"],
        "asset": take["asset"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "create",
            "sample",
            "revise",
            "render",
            "status",
            "worker",
            "check",
            "lock",
        ],
    )
    parser.add_argument("note", nargs="?", default="")
    parser.add_argument("--asset", default="umbra")
    parser.add_argument("--shot", type=int, default=3)
    parser.add_argument(
        "--quality", default="preview", choices=["board", "project", "preview", "final"]
    )
    parser.add_argument("--wait", action="store_true")
    a = parser.parse_args()
    if a.action == "worker":
        worker(a.note)
    elif a.action == "check":
        print(json.dumps(check(), indent=2))
    elif a.action == "lock":
        print(locks([int(v) for v in a.note.split()]))
    else:
        if a.action == "status":
            j = status(a.note or state()["last"])
        else:
            base = latest(state())["id"] if a.action in ("render", "revise") else None
            j = start(
                a.action,
                a.note
                or (
                    (SIGNAL_BRIEF if a.asset == "signal" else BRIEF)
                    if a.action in ("create", "sample")
                    else ""
                ),
                a.shot,
                a.quality,
                a.asset,
                base,
            )
        print(json.dumps(j), flush=True)
        if a.wait:
            while j["state"] == "running":
                time.sleep(1)
                j = status(j["id"])
            print(json.dumps(j))
            if j["state"] != "complete":
                sys.exit(1)
