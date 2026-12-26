"""Content-addressed frame cache and editable cut assembly."""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageStat

from director import ASSETS, HOME, ROOT, digest, frame_counts, inspect_asset, validated
from foley import score

BLENDER = ROOT / "blender_scene.py"


def binary():
    native = Path.home() / ".local/share/kinetic-tools/audio/blender-5.3/blender"
    if native.is_file() and "BLENDER" not in os.environ:
        return str(native)
    local = Path.home() / ".local/share/kinetic-tools/blender"
    return os.getenv("BLENDER") or shutil.which("blender") or str(local)


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def scene_script(take):
    if take["asset"].get("film"):
        return ROOT / "film_scene.py"
    return ROOT / "story_scene.py" if take["asset"].get("story") else BLENDER


def soundtrack(folder, take):
    path = folder / "First-Light.wav"
    if take["asset"].get("film"):
        import film

        film.score(path, take["shots"])
    elif take["asset"].get("story"):
        import story

        story.score(path, take["shots"])
    else:
        score(path, take["shots"][2]["hold"], take["asset"]["assembly"])


def prepare(folder, take, quality):
    asset = take["asset"]
    shots = validated(asset, take["shots"])
    if inspect_asset(asset["name"]) != asset:
        raise ValueError("Asset changed. Start a fresh take.")
    width, samples = {
        "preview": (768, 6),
        "final": (1920, 12),
        "board": (768, 6),
        "project": (768, 6),
    }[quality]
    if asset.get("story") and quality != "final":
        samples = 4
    if asset.get("film"):
        samples = 6 if quality == "final" else 2
    style = take.get("style", "original")
    if asset.get("film") and style == "natural":
        samples = 24 if quality == "final" else 8
    job = {
        "style": style,
        "folder": str(folder),
        "shots": shots,
        "renders": [],
        "engine": os.getenv("KINETIC_ENGINE", "CYCLES"),
    }
    job["lengths"] = frame_counts(take)
    job["board"] = (
        [round(n * t) for n, t in zip(job["lengths"], (0.65, 0.68, 0.67, 0.80))]
        if asset.get("story")
        else [72, 1, 48, 70]
    )
    if asset.get("film"):
        job["board"] = [
            max(
                1,
                round(
                    n
                    * (
                        0.8
                        if s["title"]
                        else 0.75
                        if s["subject"] == "beacon"
                        else 0.55
                    )
                ),
            )
            for n, s in zip(job["lengths"], shots)
        ]
        from film import PEOPLE, Actor

        job["cast"] = [
            Actor.model_validate(a).model_dump()
            for a in take.get("treatment", {}).get("cast", [])
        ]
        for s in shots:
            if s["subject"] in PEOPLE and len(job["cast"]) < (
                1 if s["subject"] == "lead" else 2
            ):
                raise ValueError("Select a figure from the story cast")
        # Older boards used implicit scenic extras. Never add characters
        # or foreground props from the demo to a new treatment.
        job["legacy_scenery"] = not take.get("treatment")
        job["imports"] = {}
        for subject in {
            s["subject"] for s in shots if s["subject"].lower().endswith(".glb")
        }:
            actual = inspect_asset(subject)
            if take.get("imports", {}).get(subject) != actual["sha256"]:
                raise ValueError("A story asset has changed. Plan a new storyboard.")
            job["imports"][subject] = str(ASSETS / subject)
    elif asset["name"] not in ("umbra", "signal"):
        job["glb"] = str(ASSETS / asset["name"])
    version = digest(scene_script(take).read_text())
    if asset.get("film"):
        version = digest(
            [
                version,
                style,
                job["legacy_scenery"],
                (ROOT / "film_looks.py").read_text(),
            ]
        )
    keys = []
    for i, (s, n) in enumerate(zip(shots, job["lengths"])):
        fingerprint = digest([i, s, width, samples, asset, version, job["engine"]])
        if asset.get("film"):
            fingerprint = digest(
                [fingerprint, take.get("imports", {}).get(s["subject"])]
            )
        if asset.get("film") and s["subject"] in PEOPLE:
            fingerprint = digest([fingerprint, job["cast"]])
        cache = HOME / "cache" / fingerprint
        cache.mkdir(parents=True, exist_ok=True)
        keys.append(fingerprint)
        frames = {"board": [job["board"][i]], "project": []}.get(
            quality, list(range(1, n + 1))
        )
        job["renders"].append(
            {
                "index": i,
                "width": width,
                "samples": samples,
                "directory": str(cache),
                "frames": frames,
            }
        )
    return job, keys


def run(folder, take, quality, progress=lambda **d: None):
    started = time.monotonic()
    folder.mkdir(parents=True, exist_ok=True)
    job, keys = prepare(folder, take, quality)
    write(folder / "job.json", job)
    progress(phase="Composing soundtrack")
    soundtrack(folder, take)
    total = sum(len(t["frames"]) for t in job["renders"])
    reused = sum(
        (Path(t["directory"]) / f"{i:04}.png").exists()
        for t in job["renders"]
        for i in t["frames"]
    )
    progress(phase="Building Blender project", done=reused, total=total, reused=reused)
    count = reused
    with (folder / "blender.log").open("w") as log:
        cmd = [
            binary(),
            "-b",
            "--factory-startup",
            "-t",
            "8",
            "--python-exit-code",
            "1",
            "-P",
            str(scene_script(take)),
            "--",
            str(folder / "job.json"),
        ]
        with subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        ) as p:
            for line in p.stdout:
                log.write(line)
                log.flush()
                if line.startswith("FRAME "):
                    count += 1
                    progress(
                        phase="Rendering shot " + line.split()[1],
                        done=count,
                        total=total,
                    )
        if p.returncode:
            if (
                "out of memory" in (folder / "blender.log").read_text().lower()
                and os.getenv("KINETIC_DEVICE", "CUDA") != "CPU"
            ):
                progress(phase="GPU memory full · retrying on CPU")
                subprocess.run(
                    cmd,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "KINETIC_DEVICE": "CPU"},
                    check=True,
                )
                progress(done=total)
            else:
                raise RuntimeError(
                    f"Blender exited {p.returncode}. See {folder / 'blender.log'}"
                )
    report = read(folder / "validation.json")
    centers = [v[2:4] for v in report["projection"]]
    if (
        not take["asset"].get("story")
        and max(abs(a - b) for a, b in zip(centers[2], centers[3])) > 0.01
    ):
        raise ValueError("Mismatched camera centers")
    if quality != "project":
        cinematic = take["asset"].get("film")
        cols = (
            min(len(job["board"]), 4 if len(job["board"]) > 9 else 3)
            if cinematic
            else 2
        )
        rows = (len(job["board"]) + cols - 1) // cols
        tw, th = (512, 288) if cols > 2 else (768, 432)
        board = Image.new("RGB", (cols * tw, rows * th), "#101923")
        for i, frame in enumerate(job["board"]):
            with Image.open(HOME / "cache" / keys[i] / f"{frame:04}.png") as im:
                if ImageStat.Stat(im.convert("L")).stddev[0] < 1:
                    raise ValueError(f"Blank frame in shot {i + 1}")
                thumb = im.resize((768, 432), Image.Resampling.LANCZOS)
                board.paste(
                    thumb.resize((tw, th), Image.Resampling.LANCZOS),
                    (i % cols * tw, i // cols * th),
                )
                thumb.save(folder / f"shot-{i + 1}.jpg", quality=94)
        board.save(folder / "board.jpg", quality=95)
        if cinematic:
            from storyboard import publish

            publish(folder, take["shots"], job["style"])
    if quality in ("preview", "final"):
        progress(phase="Encoding film")
        frames = folder / "frames"
        frames.mkdir(exist_ok=True)
        n = 0
        for key, length in zip(keys, job["lengths"]):
            for j in range(1, length + 1):
                n += 1
                dst = frames / f"{n:04}.png"
                if not dst.exists():
                    os.link(HOME / "cache" / key / f"{j:04}.png", dst)
        encode(folder, take)
    result = {
        "backend": report["backend"],
        "keys": keys,
        "quality": quality,
        "frames": total,
        "reused": reused,
        "seconds": round(time.monotonic() - started, 2),
    }
    write(folder / "result.json", result)
    return result


def encode(folder, take):
    frames = folder / "frames"
    if not (folder / "First-Light.wav").exists():
        soundtrack(folder, take)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-framerate",
            "24",
            "-start_number",
            "1",
            "-i",
            str(frames / "%04d.png"),
            "-i",
            str(folder / "First-Light.wav"),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-t",
            str(sum(frame_counts(take)) / 24),
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "16",
            "-movflags",
            "+faststart",
            str(folder / "First-Light.mp4"),
        ],
        check=True,
    )
