"""Compile a reproducible on-device production bible from validated creative decisions."""

import json
import os
import subprocess
from copy import deepcopy
from pathlib import Path

import cast
import cinema
import world
from director import ROOT


def kit(name):
    return Path(
        os.environ.get(
            "KINETIC_" + name.upper(), Path.home() / ".local/share/kinetic-tools" / name
        )
    ).resolve()


def ready(name):
    return (kit(name) / ".venv/bin/python").is_file() and all(
        (kit(name) / f).is_file()
        for f in {
            "speech": ["kokoro-v1.0.onnx", "voices-v1.0.bin"],
            "vision": [
                "tokenizer.json",
                "vision_model_quantized.onnx",
                "text_model_quantized.onnx",
            ],
        }[name]
    )


def compile_plan(take, parent=None, edit=None):
    treatment = take["treatment"]
    note = take.get("brief", take.get("note", ""))
    shots = deepcopy(take["shots"])
    data = world.plan(shots, treatment, note)
    cast.plan(shots, treatment, note)
    cinema.plan(
        shots,
        treatment,
        note,
        "natural" if take.get("direction") else take.get("style", "original"),
    )
    if take.get("direction"):
        import art

        art.compile_art(shots, take["direction"], data)
    records = []
    prior = (parent or {}).get("production", {}).get("timeline", [])
    for i, shot in enumerate(shots):
        speaker = shot.get("speaker", "lead")
        people = treatment.get("cast", [])
        who = {"lead": 0, "partner": 1, "narrator": 2}[speaker]
        voice = people[who].get("voice") if who < len(people) else None
        entry = {
            k: shot[k] for k in ("world", "performance", "cinema", "art") if k in shot
        }
        entry["voice"] = voice or ["af_heart", "am_michael", "bm_george"][who]
        # A one-shot revision must not silently re-dress neighbouring sets.
        if edit is not None and i != edit and i < len(prior):
            entry = deepcopy(prior[i])
        records.append(entry)
    return {
        "version": 3 if take.get("direction") else 2,
        **({"research": take["research"]} if take.get("research") else {}),
        "brief": note,
        "treatment": treatment,
        "style": take.get("style", "original"),
        "timeline": records,
        **data,
    }


def apply(job, take):
    book = take.get("production") or compile_plan(take)
    for shot, details in zip(job["shots"], book["timeline"], strict=True):
        shot.update(deepcopy(details))
    return book


def invoke(name, script, *args):
    root = kit(name)
    subprocess.run(
        [str(root / ".venv/bin/python"), str(ROOT / script), *map(str, args)],
        cwd=root,
        env={
            **os.environ,
            "OMP_NUM_THREADS": "2",
            "OPENBLAS_NUM_THREADS": "1",
            "TOKENIZERS_PARALLELISM": "false",
        },
        check=True,
        timeout=900,
    )


def audio(folder, job, book, home):
    if not ready("speech"):
        if any(s.get("dialogue") and s.get("sound") != "silence" for s in job["shots"]):
            raise ValueError(
                "This story has dialogue. Install local voices with scripts/setup-speech."
            )
        return None
    treatment = book["treatment"]
    (folder / "mix.json").write_text(
        json.dumps(
            {
                "shots": job["shots"],
                "theme": treatment.get("sound", "") + " " + book["brief"],
            }
        )
    )
    invoke("speech", "soundtrack.py", folder.resolve(), (home / "voices").resolve())
    cues = json.loads((folder / "speech.json").read_text())
    for shot, cue in zip(job["shots"], cues["cues"], strict=True):
        if cue:
            shot.update({k: v for k, v in cue.items() if k.startswith("_")})
    return cues
