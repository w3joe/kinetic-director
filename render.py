"""Content-addressed frame cache and editable cut assembly."""

import json
import os
import shutil
import subprocess
import time
import uuid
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
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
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
        "animatic": (512, 2),
        "draft": (512, 2),
        "final": (1920, 12),
        "board": (768, 6),
        "project": (768, 6),
    }[quality]
    if asset.get("story") and quality != "final":
        samples = 4
    if asset.get("film"):
        samples = 6 if quality == "final" else 2
    style = "natural" if take.get("direction") else take.get("style", "original")
    if take.get("direction") and quality == "draft":
        width = 896
    if asset.get("film") and style == "natural":
        samples = 24 if quality == "final" else 8
    if quality in ("draft", "animatic"):
        if not asset.get("film"):
            raise ValueError("Animatics require Story mode")
        samples = 2 if style == "natural" else 1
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
        if take.get("treatment"):
            import production

            production.apply(job, take)
        if take.get("direction"):
            job["art_version"] = 1
            job["studies"] = (take.get("production") or production.compile_plan(take))[
                "art_report"
            ]["evidence"]
            for s in shots:
                for k, c in zip(("key", "rim", "backdrop"), s["art"]["palette"]):
                    s[k] = c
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
                *[
                    (ROOT / f).read_text()
                    for f in (
                        "shot_worker.py",
                        "atelier.py",
                        "portrait.py",
                        "world_scene.py",
                        "cast_scene.py",
                        "cinema_scene.py",
                        "visual_review.py",
                        "soundtrack.py",
                    )
                ],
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
        if quality == "animatic":
            frames = sorted({*range(1, n + 1, 4), job["board"][i]})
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
    from resources import lease

    with lease(progress):
        return _run(folder, take, quality, progress)


def _run(folder, take, quality, progress):
    started = time.monotonic()
    folder.mkdir(parents=True, exist_ok=True)
    job, keys = prepare(folder, take, quality)
    progress(phase="Composing soundtrack")
    sound = None
    review = None
    if take.get("treatment"):
        import production

        book = take.get("production") or production.compile_plan(take)
        write(folder / "production.json", dict(book, shots=take["shots"]))
        sound = production.audio(folder, job, book, HOME)
    if sound is None:
        soundtrack(folder, take)
    write(folder / "job.json", job)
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
        if job.get("art_version"):
            for r in job["renders"]:
                if all(
                    (Path(r["directory"]) / f"{n:04d}.png").is_file()
                    for n in r["frames"]
                ):
                    continue
                cmd = [
                    binary(),
                    "-b",
                    "--disable-autoexec",
                    str(folder / "First-Light.blend"),
                    "-t",
                    "8",
                    "--python-exit-code",
                    "1",
                    "-P",
                    str(ROOT / "shot_worker.py"),
                    "--",
                    str(folder / "job.json"),
                    str(r["index"]),
                ]
                for attempt in range(2):
                    with subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        env={
                            **os.environ,
                            **({"KINETIC_DEVICE": "CPU"} if attempt else {}),
                        },
                    ) as worker:
                        for line in worker.stdout:
                            log.write(line)
                            if line.startswith("FRAME "):
                                count += 1
                                progress(
                                    phase="Rendering shot " + line.split()[1],
                                    done=count,
                                    total=total,
                                )
                                log.flush()
                    if not worker.returncode:
                        break
                    if attempt:
                        raise RuntimeError(
                            f"Shot worker failed. See {folder / 'blender.log'}"
                        )
                    progress(phase="Retrying remaining frames on CPU")
    report = read(folder / "validation.json")
    centers = [v[2:4] for v in report["projection"]]
    if (
        not take["asset"].get("story")
        and max(abs(a - b) for a, b in zip(centers[2], centers[3])) > 0.01
    ):
        raise ValueError("Mismatched camera centers")
    if take.get("treatment"):
        from visual_review import report as inspect_frames

        review = inspect_frames(folder, job)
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
        if review and review.get("shots") and production.ready("vision"):
            progress(phase="Checking staging with local CLIP")
            try:
                production.invoke("vision", "vision.py", folder.resolve())
                review = read(folder / "review.json")
            except (OSError, subprocess.SubprocessError):
                review["vision"] = "Unavailable. Geometry and image checks only."
                write(folder / "review.json", review)
    if quality in ("preview", "final", "draft", "animatic"):
        progress(phase="Encoding film")
        frames = folder / "frames"
        frames.mkdir(exist_ok=True)
        n = 0
        for key, length in zip(keys, job["lengths"]):
            for j in range(1, length + 1):
                n += 1
                dst = frames / f"{n:04}.png"
                if not dst.exists():
                    src = 1 + ((j - 1) // 4) * 4 if quality == "animatic" else j
                    os.link(HOME / "cache" / key / f"{src:04}.png", dst)
        encode(folder, take)
    result = {
        "backend": report["backend"],
        "keys": keys,
        "quality": quality,
        "frames": total,
        "reused": reused,
        "seconds": round(time.monotonic() - started, 2),
    }
    if review:
        result["inspection"] = {k: v for k, v in review.items() if k != "shots"}
        result["production"] = True
    if sound:
        result["subtitles"] = any(sound["cues"])
        result["waveform"] = True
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
