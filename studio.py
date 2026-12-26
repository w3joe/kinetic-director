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
from story_craft import LOOKS as STYLES
from story_craft import export_text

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


def worker_alive(pid):
    # A child can have exited while its original CLI parent still holds a zombie.
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except (FileNotFoundError, ProcessLookupError):
        return False
    return fields[0] not in ("Z", "X")


def status(key):
    j = read(jobfile(key))
    if not j:
        raise ValueError("Unknown job")
    if (
        j["state"] == "running"
        and j.get("pid")
        and sys.platform == "linux"
        and not worker_alive(j["pid"])
    ):
        j.update(state="failed", error="Worker exited. Retry the job.")
    j.setdefault("style", "original")
    return j


def state():
    db = read(STATE, {"takes": [], "locks": [], "last": None})
    for take in db["takes"]:
        if take["asset"].get("film"):
            take.setdefault("style", "original")
    return db


def latest(db):
    if not db["takes"]:
        raise ValueError("Create your first take")
    return db["takes"][-1]


def active(db):
    return db["last"] and status(db["last"])["state"] == "running"


def locks(numbers):
    with mutex():
        db = state()
        if active(db):
            raise ValueError("Wait until the current job finishes")
        count = len(latest(db)["shots"])
        if not isinstance(numbers, list) or any(
            type(n) != int or not 1 <= n <= count for n in numbers
        ):
            raise ValueError(f"Use shot numbers 1–{count}")
        db["locks"] = sorted(set(numbers))
        write(STATE, db)
    return db["locks"]


def start(
    action,
    note="",
    shot=0,
    quality=None,
    asset="film",
    base=None,
    origin="CLI",
    controls=None,
    seconds=180,
    style=None,
    draft=None,
):
    creating_story = asset == "film" and action == "create"
    if draft is not None and (
        not creating_story
        or not isinstance(draft, str)
        or not 12 <= len(draft.strip()) <= 1100
    ):
        raise ValueError("A new Story draft needs 12–1100 characters")
    if style is None:
        style = "auto" if creating_story else "original"
    if style not in STYLES and not (style == "auto" and creating_story):
        raise ValueError("Unknown style. Choose " + ", ".join(STYLES))
    if (
        asset == "film"
        and action in ("create", "sample")
        and (type(seconds) != int or not 6 <= seconds <= 300)
    ):
        raise ValueError("Choose a story duration of 6–300 seconds")
    if controls is not None and (action != "revise" or not isinstance(controls, dict)):
        raise ValueError("Controls require a shot revision")
    if action not in ("create", "revise", "render", "sample", "restyle"):
        raise ValueError("Invalid action")
    if quality is None:
        quality = "board" if action in ("create", "sample", "restyle") else "preview"
    if action == "restyle" and quality != "board":
        raise ValueError("Restyle creates a storyboard. Review it before exporting.")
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
        if action in ("revise", "render", "restyle"):
            current = latest(db)
            asset = current["asset"]["name"]
            if base != current["id"]:
                raise ValueError("Take changed. Reload before editing.")
            inherited = current.get("style", "original")
            if action == "restyle":
                if not current["asset"].get("film"):
                    raise ValueError("Only Story mode supports restyling")
                if db["locks"]:
                    raise ValueError("Unlock all shots before restyling the storyboard")
                if style == inherited:
                    raise ValueError("Choose a different style")
                note = current["note"]
                seconds = sum(s["seconds"] for s in current["shots"])
            else:
                style = inherited
            if action == "revise":
                count = len(current["shots"])
                if type(shot) != int or not 1 <= shot <= count:
                    raise ValueError(f"Choose shot 1–{count}")
                if shot in db["locks"]:
                    raise ValueError("Shot is locked")
        else:
            if db["locks"]:
                raise ValueError(
                    "Unlock approved shots before generating an entirely new film"
                )
            if not inspect_asset(asset).get("film") and style != "original":
                raise ValueError("Only Story mode supports styles")
        key = uuid.uuid4().hex[:12]
        j = {
            "id": key,
            "action": action,
            "shot": shot,
            "base": base,
            "asset": asset,
            "target_seconds": seconds,
            "style": style,
            "quality": quality,
            "note": note,
            "state": "running",
            "phase": "Starting",
            "since": time.time(),
            "origin": origin,
            "controls": controls,
            "draft": draft,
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
        if action in ("revise", "render", "restyle"):
            parent = latest(db)
            asset = parent["asset"]
            shots = parent["shots"]
        else:
            asset = inspect_asset(j["asset"])
            shots = None
        if action == "render":
            take = parent
            take.setdefault("style", "original")
        else:
            stats = None
            treatment = parent.get("treatment") if shots else None
            if asset.get("film"):
                import film
            elif asset.get("story"):
                import story
            if action == "restyle":
                progress(phase="Restyling storyboard")
                designs = shots
            elif action == "sample":
                if asset.get("film"):
                    designs = film.defaults(j["target_seconds"])
                else:
                    designs = story.defaults() if asset.get("story") else defaults()
            else:
                progress(
                    phase="Applying controls"
                    if j["controls"] is not None
                    else "Qwen4 · directing "
                    + (
                        "shot " + str(j["shot"])
                        if shots
                        else ("storyboard" if asset.get("film") else "four shots")
                    )
                )
                if j["controls"] is not None:
                    designs = list(shots)
                    designs[j["shot"] - 1] = dict(
                        designs[j["shot"] - 1], **j["controls"]
                    )
                    designs = validated(asset, designs)
                elif asset.get("film"):
                    duration = (
                        sum(x["seconds"] for x in shots)
                        if shots
                        else j["target_seconds"]
                    )
                    designs, stats = film.design(
                        j["note"],
                        shots,
                        j["shot"] - 1 if shots else None,
                        seconds=duration,
                        progress=progress,
                        style=j["style"],
                        treatment=treatment,
                        draft=j.get("draft"),
                    )
                    if not shots:
                        treatment = stats.pop("treatment")
                        progress(style=treatment["look"])

                elif asset.get("story"):
                    designs, stats = story.design(
                        j["note"], shots, j["shot"] - 1 if shots else None
                    )
                else:
                    designs, stats = generate(
                        j["note"], asset, shots, j["shot"] - 1 if shots else None
                    )
            if asset.get("film"):
                designs = validated(asset, designs)
                length = sum(x["seconds"] for x in designs)
                if not 6 <= length <= 300 or (
                    not shots and length != j["target_seconds"]
                ):
                    raise ValueError(
                        "Story duration must match the requested runtime and stay within 6–300 seconds."
                    )
            if shots:
                if len(shots) != len(designs):
                    raise ValueError("A revision must preserve the number of shots")
                for n, (a, b) in enumerate(zip(shots, designs), 1):
                    if (n != j["shot"] or n in db["locks"]) and a != b:
                        raise ValueError("Protected shot changed")
            take = {
                "id": key,
                "asset": asset,
                "shots": designs,
                "style": j["style"],
                "stats": stats,
                **({"treatment": treatment} if treatment else {}),
                "note": j["note"],
                "origin": j["origin"],
                "base": j["base"],
                "outputs": {},
            }
        if take["asset"].get("film") and action != "render":
            take["imports"] = {
                s["subject"]: inspect_asset(s["subject"])["sha256"]
                for s in take["shots"]
                if s["subject"].lower().endswith(".glb")
            }
            if shots and any(
                take["imports"].get(k, v) != v
                for k, v in parent.get("imports", {}).items()
            ):
                raise ValueError("An imported file changed. Start a fresh film.")
        progress(phase="Validating")
        folder = HOME / "outputs" / key
        write(folder / "take.json", take)
        if take.get("treatment"):
            (folder / "story.txt").write_text(export_text(take), encoding="utf-8")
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
        restyled = take.get("style", "original") != old.get("style", "original")
        comparisons = [
            i + 1
            for i, (a, b) in enumerate(zip(old["shots"], take["shots"]))
            if restyled or a != b
        ]
    return {
        "take": take["id"],
        "style": take.get("style", "original"),
        "changed": comparisons,
        "frames": frame_counts(take),
        "locks": db["locks"],
        "shots": take["shots"],
        "treatment": take.get("treatment"),
        "outputs": take["outputs"],
        "asset": take["asset"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "create",
            "write",
            "sample",
            "revise",
            "restyle",
            "render",
            "status",
            "worker",
            "check",
            "lock",
        ],
    )
    parser.add_argument("note", nargs="?", default="")
    parser.add_argument("--asset", default="film")
    parser.add_argument("--style", choices=("auto", *STYLES))
    parser.add_argument("--draft", help="Approved Story text for create")
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--shot", type=int, default=3)
    parser.add_argument(
        "--quality", default=None, choices=["board", "project", "preview", "final"]
    )
    parser.add_argument("--wait", action="store_true")
    a = parser.parse_args()
    if a.action == "write":
        import film

        print(
            json.dumps(
                film.develop(a.note, a.seconds, a.style or "auto"),
                indent=2,
                ensure_ascii=False,
            )
        )
    elif a.action == "worker":
        worker(a.note)
    elif a.action == "check":
        print(json.dumps(check(), indent=2))
    elif a.action == "lock":
        print(locks([int(v) for v in a.note.split()]))
    else:
        if a.action == "status":
            j = status(a.note or state()["last"])
        else:
            base = (
                latest(state())["id"]
                if a.action in ("render", "revise", "restyle")
                else None
            )
            note = a.note
            if not note and a.action in ("create", "sample"):
                if a.asset == "film":
                    import film

                    note = (
                        film.BRIEF
                        if a.action == "sample"
                        else "Invent a fresh short story with an original setting and cast."
                    )
                else:
                    note = SIGNAL_BRIEF if a.asset == "signal" else BRIEF
            j = start(
                a.action,
                note,
                a.shot,
                a.quality,
                a.asset,
                base,
                seconds=a.seconds,
                style=a.style,
                draft=a.draft,
            )
        print(json.dumps(j), flush=True)
        if a.wait:
            while j["state"] == "running":
                time.sleep(1)
                j = status(j["id"])
            print(json.dumps(j))
            if j["state"] != "complete":
                sys.exit(1)
