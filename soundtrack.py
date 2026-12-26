"""Offline score, foley and speech worker in the isolated sound environment."""

import hashlib
import json
import os
import re
import sys
import wave
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

RATE = 24000
ENGINE = None


def visemes(line, voice, start, duration, count):
    # Prefer timed analysis of the final waveform, including leading silence.
    import shutil
    import subprocess
    import tempfile

    if exe := shutil.which("rhubarb"):
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "speech.wav"
            wavfile.write(wav, RATE, (voice * 30000).astype("<i2"))
            try:
                reply = subprocess.run(
                    [exe, "-f", "json", str(wav)],
                    capture_output=True,
                    timeout=40,
                    check=True,
                )
                data = json.loads(reply.stdout)["mouthCues"]
                return [
                    next(
                        (v["value"] for v in data if v["start"] <= i / 24 < v["end"]),
                        "A",
                    )
                    for i in range(count)
                ]
            except (subprocess.SubprocessError, OSError, ValueError, KeyError):
                pass
    try:
        from kokoro_onnx.tokenizer import Tokenizer

        line = Tokenizer().phonemize(line, lang="en-us")
    except (ImportError, AttributeError, TypeError, RuntimeError):
        pass
    shapes = [
        next(
            (
                k
                for k, v in [
                    ("A", "mbp"),
                    ("F", "uwʊ"),
                    ("E", "oɔə"),
                    ("C", "eiɪɛ"),
                    ("D", "aɑæʌ"),
                    ("G", "fv"),
                    ("H", "l"),
                ]
                if ch in v
            ),
            "B",
        )
        for ch in line.lower()
        if ch.isalpha()
    ] or ["B"]
    return [
        shapes[min(len(shapes) - 1, int((i / 24 - start) * len(shapes) / duration))]
        if start <= i / 24 < start + duration
        else "A"
        for i in range(count)
    ]


def speak(text, voice, emotion, cache):
    global ENGINE
    key = hashlib.sha256(json.dumps([text, voice, emotion, 1]).encode()).hexdigest()
    path = cache / (key + ".wav")
    if path.exists():
        return wavfile.read(path)[1]
    if ENGINE is None:
        import onnxruntime as ort
        from kokoro_onnx import Kokoro

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(
            "kokoro-v1.0.onnx", sess_options=options, providers=["CPUExecutionProvider"]
        )
        ENGINE = Kokoro.from_session(session, "voices-v1.0.bin")
    pace = {"joy": 1.06, "fear": 1.1, "anger": 1.07, "sorrow": 0.90, "calm": 0.95}.get(
        emotion, 1
    )
    line, sr = ENGINE.create(
        text,
        voice=voice,
        lang="en-gb" if voice.startswith("b") else "en-us",
        speed=pace,
        trim=False,
    )
    if sr != RATE or not len(line):
        raise ValueError("Speech synthesis returned no usable audio")
    hit = np.flatnonzero(abs(line) > 0.007)
    if not len(hit):
        raise ValueError("Speech synthesis was silent. Check the line.")
    line = line[max(0, hit[0] - 600) : hit[-1] + 1200]
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    wavfile.write(tmp, RATE, line)
    tmp.replace(path)
    return line


def timecode(t):
    h, ms = divmod(round(t * 1000), 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{sec:02},{ms:03}"


def make_cue(s, i, mood, seed, cache):
    n = s["seconds"] * RATE
    rng = np.random.default_rng(seed + i)
    t = np.arange(n) / RATE
    pan = {"left": -0.28, "right": 0.28}.get(s.get("placement"), 0.0)
    layers = np.zeros((n, 3), dtype="f")
    music, fx, voice = layers.T
    env = s.get("world", {})
    weather = env.get("weather", "clear")
    scene = env.get("name", s["location"])
    expression = s.get("emotion", "neutral")
    sound = s.get("sound", "score")

    def filtered(low, high):
        x = signal.sosfilt(
            signal.butter(2, (low, high), "band", fs=RATE, output="sos"),
            rng.normal(size=n),
        )
        return x / (np.std(x) + 1e-8)

    # A phrase, tempo and tonic derived from the production recur across cuts.
    dark = bool(
        re.search("unease|dark|sorrow|ominous|melanch|suspense|minor|tense", mood)
    )
    pulse = bool(re.search("comedy|playful|bouncy|quick|funny|rhythm|lively", mood))
    bps = (112 if pulse else 65 if dark else 82) / 60
    beat = 1 / bps
    tonic = 110 * 2 ** ((seed % 8 - 5) / 12)
    scale = [0, 2, 3 if dark else 4, 5, 7, 8 if dark else 9, 10 if dark else 11]

    def hz(degree):
        return tonic * 2 ** (degree // 7 + scale[degree % 7] / 12)

    root = [0, 5, 3, 4][i % 4]
    if sound == "score":
        for j in (0, 2, 4):
            ph = 2 * np.pi * hz(root + j) * t
            music += (
                0.032
                * (np.sin(ph) + 0.45 * np.sin(ph * 2.003))
                * (0.7 + 0.25 * np.sin(t * 1.3 + j))
            )
        for step, at in enumerate(np.arange(0.08, s["seconds"], beat)):
            tt = np.maximum(t - at, 0)
            note = hz(root + [0, 4, 2, 7, 4, 2, 1, 4][(step + seed) % 8]) * 2
            envl = (1 - np.exp(-tt * 100)) * np.exp(-tt * (5 if pulse else 2.1))
            music += (
                0.085
                * envl
                * (
                    np.sin(np.pi * 2 * note * tt)
                    + 0.32 * np.sin(np.pi * 4.01 * note * tt)
                )
            )
    if sound != "silence":
        fx += (
            filtered(60, 420)
            * (0.007 if env.get("interior") else 0.012)
            * (0.75 + 0.21 * np.sin(t * 2))
        )
        if weather in ("rain", "storm") or scene == "coast":
            fx += filtered(420, 5500) * 0.019 * (0.72 + 0.25 * np.sin(t * 1.22))
        if scene in ("station", "city", "street"):
            fx += 0.016 * np.sin(t * 2 * np.pi * 64 + 0.6 * np.sin(t * 3))
        steps = s.get("subject") in ("lead", "partner", "pair") and s["action"] in (
            "travel",
            "arrive",
            "depart",
        )
        ticking = any(
            p["id"] == "clock" and p["state"] not in ("broken", "removed", "off")
            for p in env.get("props", [])
        )
        for at in (
            np.arange(0.19, s["seconds"], 0.51 if steps else 1)
            if steps or ticking
            else []
        ):
            start = int(at * RATE)
            u = t[: min(n - start, RATE // 4)]
            fx[start : start + len(u)] += (
                0.11
                * np.exp(-u * (30 if steps else 110))
                * (
                    0.36 * rng.normal(size=len(u))
                    + np.sin(2 * np.pi * (99 if steps else 1470) * u)
                )
            )
        if re.search(
            r"\b(?:drop|clink|break|knock|snap|clap|slam|strike)\w*\b",
            s["beat"].lower(),
        ):
            u = np.maximum(t - s["seconds"] * 0.51, 0)
            fx += 0.15 * np.exp(-u * 13) * np.sin(u * 4390) + 0.08 * filtered(
                180, 2500
            ) * np.exp(-u * 60) * (u > 0)
    meta = {}
    line = s.get("dialogue", "").strip()
    if line and sound != "silence":
        raw = speak(line, s["voice"], expression, cache)
        available = n - 2 * int(0.12 * RATE)
        if len(raw) > available:
            import subprocess

            factor = len(raw) / available
            if factor > 1.65:
                raise ValueError(
                    f"Shot {i + 1} speech needs more time. Shorten the line or extend the shot."
                )
            raw = np.frombuffer(
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-loglevel",
                        "error",
                        "-f",
                        "f32le",
                        "-ar",
                        str(RATE),
                        "-ac",
                        "1",
                        "-i",
                        "-",
                        "-af",
                        f"atempo={factor:.6f}",
                        "-f",
                        "f32le",
                        "-",
                    ],
                    input=raw.astype("<f4").tobytes(),
                    capture_output=True,
                    check=True,
                ).stdout,
                dtype="<f4",
            )[:available]
        a = int((n - len(raw)) * 0.36)
        voice[a : a + len(raw)] = raw * (0.76 / max(0.05, max(abs(raw))))
        mouth = np.sqrt((voice.reshape(-1, RATE // 24) ** 2).mean(axis=1))
        mouth = np.convolve(mouth, [0.12, 0.76, 0.12], mode="same")
        meta = {
            "_visemes": visemes(line, voice, a / RATE, len(raw) / RATE, len(mouth)),
            "_mouth": np.round(
                np.clip(mouth / (np.percentile(mouth[mouth > 0], 90) + 0.001), 0, 1), 3
            ).tolist(),
            "_speech_seconds": len(raw) / RATE,
            "start": a / RATE,
            "text": line,
        }
        duck = 1 - 0.68 * np.minimum(
            1,
            np.maximum(0, 1 - np.maximum(a / RATE - t, t - (a + len(raw)) / RATE) * 6),
        )
        fx *= duck
        music *= duck
    fade = np.minimum(1, np.minimum(t, t[::-1]) / 0.055)
    mix = np.column_stack(
        [
            music + fx * (1 + sign * pan) + voice * (1 + sign * pan * 0.56)
            for sign in (-1, 1)
        ]
    )
    stereo = signal.resample_poly(np.tanh(mix) * fade[:, None], 2, 1, axis=0)
    return np.asarray(np.clip(stereo, -1, 1) * 32750, dtype="<i2"), meta


def compose(folder, cache):
    data = json.loads((folder / "mix.json").read_text())
    seed = int(hashlib.sha256(data["theme"].encode()).hexdigest()[:7], 16)
    cache.mkdir(exist_ok=True, parents=True)
    cues = []
    subtitles = []
    envelope = []
    offset = 0
    with wave.open(str(folder / "First-Light.wav"), "wb") as out:
        out.setparams((2, 2, RATE * 2, 0, "NONE", "NONE"))
        for i, s in enumerate(data["shots"]):
            x, cue = make_cue(s, i, data["theme"].lower(), seed, cache)
            out.writeframesraw(x.tobytes())
            envelope.extend(
                np.round(
                    np.max(abs(x.astype(float).reshape(-1, 4800, 2)), axis=(1, 2))
                    / 32768,
                    3,
                ).tolist()
            )
            if cue:
                at = offset + cue["start"]
                subtitles.append(
                    f"{len(subtitles) + 1}\n{timecode(at)} --> {timecode(at + cue['_speech_seconds'])}\n{cue['text']}\n"
                )
            cues.append(cue)
            offset += s["seconds"]
    (folder / "speech.json").write_text(json.dumps({"cues": cues, "peaks": envelope}))
    (folder / "dialogue.srt").write_text("\n".join(subtitles))


if __name__ == "__main__":
    compose(Path(sys.argv[1]), Path(sys.argv[2]))
