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

import art
import research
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


def load_plan(document):
    """Rebuild derived data locally. A JSON file provides direction, never execution instructions."""
    import film

    if not isinstance(document, dict) or not isinstance(
        document.get("treatment"), dict
    ):
        raise TypeError("Choose a Kinetic production JSON file")
    raw = document["treatment"].copy()
    title = raw.pop("title", "")
    look = raw.pop("look", "original")
    style = document.get("style", look)
    if (
        style not in STYLES
        or look not in STYLES
        or not isinstance(title, str)
        or len(title) > 28
    ):
        raise ValueError("Invalid production look or title")
    treatment = film.Treatment.model_validate(raw).model_dump(exclude_unset=True)
    treatment.update(title=title, look=look)
    shots = film.validate(document.get("shots"))
    brief = document.get("brief", treatment["story"])
    if not isinstance(brief, str) or len(brief) > 4000:
        raise ValueError("Invalid brief")
    result = {"shots": shots, "brief": brief, "treatment": treatment, "style": style}
    if document.get("direction"):
        result["direction"] = art.validate(document["direction"])
    if document.get("research"):
        packet = dict(document["research"])
        choice = packet.pop("selected", None)
        if type(choice) != int or choice not in (1, 2, 3):
            raise ValueError("Choose research idea 1, 2 or 3")
        result["research"] = {
            **research.Research.model_validate(packet).model_dump(),
            "selected": choice,
        }
    return result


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
    research_id=None,
    idea=None,
    direction=None,
):
    if direction is not None:
        if action not in ("create", "restyle") or asset != "film":
            raise ValueError("Visual direction requires a new or restyled Story")
        direction = art.validate(direction)
        if not direction:
            raise ValueError("Add a visual brief or controls")
    if (research_id is not None or idea is not None) and (
        action != "create" or asset != "film"
    ):
        raise ValueError("Attach research to a new Story")
    packet = research.select(research_id, idea)
    if action == "stage":
        controls = load_plan(controls)
        direction = controls.get("direction")
        note = controls["brief"]
        packet = controls.get("research")
        seconds = sum(s["seconds"] for s in controls["shots"])
        asset, style = "film", controls["style"]
        quality = quality or "board"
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
    if controls is not None and (
        action not in ("revise", "edit", "stage") or not isinstance(controls, dict)
    ):
        raise ValueError("Controls require a shot revision")
    if action not in (
        "create",
        "stage",
        "revise",
        "render",
        "sample",
        "restyle",
        "edit",
    ):
        raise ValueError("Invalid action")
    if quality is None:
        quality = (
            "board" if action in ("create", "sample", "restyle", "edit") else "preview"
        )
    if action == "restyle" and quality != "board":
        raise ValueError("Restyle creates a storyboard. Review it before exporting.")
    if quality not in ("preview", "board", "final", "project", "draft", "animatic"):
        raise ValueError("Invalid quality")
    if not isinstance(note, str) or len(note) > 4000:
        raise ValueError("Maximum 4000 characters")
    if action in ("revise", "create") and not note.strip():
        raise ValueError("Add a direction")
    with mutex():
        db = state()
        if active(db):
            raise ValueError("A job is already running")
        if action in ("revise", "render", "restyle", "edit"):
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
                if (
                    style == inherited
                    and not direction
                    and not current.get("direction")
                ):
                    raise ValueError("Choose a different style")
                note = current["note"]
                seconds = sum(s["seconds"] for s in current["shots"])
            else:
                style = inherited
            if action == "edit":
                if not current.get("treatment") or db["locks"]:
                    raise ValueError(
                        "Editing the full production requires an unlocked Story"
                    )
                if quality != "board":
                    raise ValueError("Review the new storyboard before rendering")
                edit_plan(current, controls)
                note = current["note"]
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
            "direction": direction,
            **({"research": packet} if packet else {}),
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


def edit_plan(parent, controls):
    """A non-destructive recut or recast of a developed Story."""
    import film

    if not isinstance(controls, dict) or set(controls) not in ({"order"}, {"cast"}):
        raise ValueError("Choose either a shot order or a revised cast")
    treatment = parent["treatment"].copy()
    shots = parent["shots"]
    if "cast" in controls:
        actors = controls["cast"]
        if not isinstance(actors, list) or len(actors) != len(treatment["cast"]):
            raise ValueError("Keep the same number of cast members")
        actors = [
            film.Actor.model_validate(a).model_dump(exclude_unset=True) for a in actors
        ]
        if [a["name"] for a in actors] != [a["name"] for a in treatment["cast"]]:
            raise ValueError("Keep character names consistent with the story")
        treatment["cast"] = actors
    else:
        order = controls["order"]
        if (
            not isinstance(order, list)
            or not 1 <= len(order) <= 40
            or any(type(k) != int or not 1 <= k <= len(shots) for k in order)
        ):
            raise ValueError("Use a list of 1–40 valid one-based shot numbers")
        shots = [shots[k - 1] for k in order]
    return film.validate(shots), treatment


def worker(key):
    with mutex():
        j = status(key)
        db = state()

    def progress(**kw):
        j.update(kw)
        write(jobfile(key), j)

    try:
        action = j["action"]
        if action in ("revise", "render", "restyle", "edit"):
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
            packet = parent.get("research") if shots else j.get("research")
            if asset.get("film"):
                import film
            elif asset.get("story"):
                import story
            if action == "stage":
                designs = j["controls"]["shots"]
                treatment = j["controls"]["treatment"]
            elif action == "edit":
                designs, treatment = edit_plan(parent, j["controls"])
            elif action == "restyle":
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
                        **({"direction": j["direction"]} if j.get("direction") else {}),
                        **({"packet": packet} if packet else {}),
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
            if shots and action != "edit":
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
                **({"research": packet} if packet else {}),
            }
        if action != "render":
            direction = (
                j.get("direction")
                if action in ("create", "stage", "restyle")
                else parent.get("direction")
                if shots
                else None
            )
            if direction and action == "edit" and "order" in j["controls"]:
                direction = dict(direction)
                for field in ("shots", "changes"):
                    old = direction.get(field, {})
                    direction[field] = {
                        str(i): old[str(n)]
                        for i, n in enumerate(j["controls"]["order"], 1)
                        if str(n) in old
                    }
            if direction:
                if not take.get("treatment"):
                    raise ValueError("Develop a story before art direction")
                take.update(direction=direction, style="natural")
        if take["asset"].get("film") and action != "render":
            if take.get("treatment"):
                import production

                take["brief"] = (
                    parent.get("brief", parent["note"]) if shots else j["note"]
                )
                take["production"] = production.compile_plan(
                    take,
                    parent if shots else None,
                    j["shot"] - 1 if action == "revise" else None,
                )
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
        restyled = take.get("style", "original") != old.get(
            "style", "original"
        ) or take.get("direction") != old.get("direction")
        comparisons = [
            i + 1
            for i, (a, b) in enumerate(zip(old["shots"], take["shots"]))
            if restyled or a != b or take.get("treatment") != old.get("treatment")
        ]
        if len(old["shots"]) != len(take["shots"]):
            comparisons = list(range(1, len(take["shots"]) + 1))
    return {
        "take": take["id"],
        "style": take.get("style", "original"),
        "changed": comparisons,
        "direction": take.get("direction"),
        "frames": frame_counts(take),
        "locks": db["locks"],
        "shots": take["shots"],
        "treatment": take.get("treatment"),
        "outputs": take["outputs"],
        "production": take.get("production"),
        "research": take.get("research"),
        "asset": take["asset"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "create",
            "stage",
            "research",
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
    parser.add_argument("--research-id")
    parser.add_argument("--idea", type=int, choices=(1, 2, 3))
    parser.add_argument("--draft", help="Approved Story text for create")
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--shot", type=int, default=3)
    parser.add_argument(
        "--quality",
        default=None,
        choices=["board", "project", "draft", "animatic", "preview", "final"],
    )
    parser.add_argument("--wait", action="store_true")
    a = parser.parse_args()
    if a.action == "research":
        print(json.dumps(research.research_story(a.note), indent=2, ensure_ascii=False))
    elif a.action == "write":
        import film

        print(
            json.dumps(
                film.develop(
                    a.note,
                    a.seconds,
                    a.style or "auto",
                    packet=research.select(a.research_id, a.idea),
                ),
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
        if a.action == "stage":
            j = start(
                "stage",
                controls=json.loads(Path(a.note).read_text()),
                quality=a.quality,
            )
        elif a.action == "status":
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
                research_id=a.research_id,
                idea=a.idea,
            )
        print(json.dumps(j), flush=True)
        if a.wait:
            while j["state"] == "running":
                time.sleep(1)
                j = status(j["id"])
            print(json.dumps(j))
            if j["state"] != "complete":
                sys.exit(1)
