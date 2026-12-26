"""Generate an original stereo bed and mechanical cues on the 24 fps timeline."""

import sys
import wave
from array import array
from math import exp, sin, tanh, tau
from random import Random

RATE = 24000


def score(path, hold=24, assembly=True):
    # A fixed seed keeps unchanged sections of the mix repeatable across takes.
    rng = Random(50)
    samples = array("h")
    low = prev = 0.0
    stops = [3, 3.064, 4.24, 8.93, 9, 9.08]
    if assembly:
        stops.extend([7 - hold / 48, 7 + hold / 48])
    transients = {}
    for n, at in enumerate(stops):
        hit = int(at * RATE)
        for i in range(int(0.7 * RATE)):
            t = i / RATE
            click = rng.uniform(-0.5, 0.5) * exp(-t * 200) + 0.22 * sin(
                tau * (920 + 90 * n) * t
            ) * exp(-t * 110)
            if at in (3, 9):
                click += (
                    0.41 * exp(-t * 6) * sin(tau * (48 * t + 1.25 * (1 - exp(-t * 85))))
                )
            transients[hit + i] = transients.get(hit + i, 0) + click
    for i in range(12 * RATE):
        t = i / RATE
        fade = min(1, t * 1.8, (12 - t) * 0.85)
        swells = sum(
            exp(-(((t - mid) / width) ** 2))
            for mid, width in [(2.82, 0.67), (5.36, 0.65), (8.75, 0.52)]
        )
        amplitude = (0.55 + 0.45 * swells) * fade
        low += 0.037 * (rng.uniform(-1, 1) - low)
        air = (low - prev) * swells * 1.3
        prev += 0.006 * (low - prev)
        drone = (
            0.155 * sin(tau * 55 * t)
            + 0.075 * sin(tau * 82.41 * t)
            + 0.045 * sin(tau * 110.22 * t)
        )
        wash = 0.045 * sin(tau * 164.81 * t + 0.9 * sin(t)) + 0.034 * sin(
            tau * 246.94 * t
        )
        pan = 0.43 * sin(t * 1.9)
        hit = transients.get(i, 0)
        for side in (-1, 1):
            tone = drone + wash * (1 + side * pan) + air * (1 - side * pan)
            samples.append(round(30000 * tanh(tone * amplitude + hit)))
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, RATE, 0, "NONE", "NONE"))
        f.writeframes(samples.tobytes())
