"""Editable procedural art department for Blender. All dimensions are in metres.

Primitive batches are independent of bpy. They are also used in the geometry
tests and converted into one named mesh per prop when a shot is staged.
"""

import hashlib
import itertools
import json
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random


class Batch:
    """Polygon soup with a symbolic surface per face. Local origin = mounting point."""

    def __init__(self, seed):
        self.rng = Random(seed)
        self.vertices = []
        self.faces = []
        self.surfaces = []

    def add(self, surface, coords, polygons):
        start = len(self.vertices)
        self.vertices.extend(coords)
        for polygon in polygons:
            self.faces.append(tuple(i + start for i in polygon))
            self.surfaces.append(surface)

    def box(self, surface, x, y, z, w, d, h):
        self.add(
            surface,
            [
                (x + i * w / 2, y + j * d / 2, z + k * h / 2)
                for k in (-1, 1)
                for j in (-1, 1)
                for i in (-1, 1)
            ],
            [
                (0, 2, 3, 1),
                (4, 5, 7, 6),
                (0, 1, 5, 4),
                (1, 3, 7, 5),
                (3, 2, 6, 7),
                (2, 0, 4, 6),
            ],
        )

    def disc(self, surface, x, y, z, r, h, top=None, front=False, n=24):
        coords = []
        for height, radius in ((-h / 2, r), (h / 2, r if top is None else top)):
            for i in range(n):
                dx, dy = radius * cos(tau * i / n), radius * sin(tau * i / n)
                coords.append(
                    (x + dx, y - height, z + dy)
                    if front
                    else (x + dx, y + dy, z + height)
                )
        faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        self.add(
            surface, coords, faces + [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
        )

    def stroke(self, surface, x, y, z, a, b, r):
        """A flat strip in the XZ plane, ending at (x+a,z+b)."""
        norm = max(0.00001, (a * a + b * b) ** 0.5)
        dx, dz = -r * b / norm, r * a / norm
        self.add(
            surface,
            [
                (x + dx, y, z + dz),
                (x - dx, y, z - dz),
                (x + a - dx, y, z + b - dz),
                (x + a + dx, y, z + b + dz),
            ],
            [(0, 1, 2, 3)],
        )


def furniture(data, seed):
    asset = data["id"]
    live = data["state"] not in ("broken", "off")
    broken = data["state"] == "broken"
    g = Batch(seed)
    box, disc, rng = g.box, g.disc, g.rng
    if asset in ("bowl", "bottle", "vase"):
        profile = {
            "bowl": [
                (0.051, 0),
                (0.055, 0.009),
                (0.079, 0.026),
                (0.102, 0.057),
                (0.115, 0.107),
                (0.113, 0.112),
                (0.108, 0.112),
                (0.098, 0.065),
                (0.077, 0.033),
                (0.05, 0.016),
                (0.001, 0.016),
            ],
            "vase": [
                (0.072, 0),
                (0.115, 0.14),
                (0.11, 0.22),
                (0.04, 0.31),
                (0.04, 0.39),
                (0.052, 0.4),
                (0.03, 0.4),
                (0.03, 0.28),
            ],
            "bottle": [
                (0.045, 0),
                (0.045, 0.23),
                (0.018, 0.26),
                (0.018, 0.31),
                (0.012, 0.31),
                (0.012, 0.24),
            ],
        }[asset]
        for j, ((r, z), (t, h)) in enumerate(itertools.pairwise(profile)):
            g.add(
                "brass" if j == 4 else "glaze",
                [
                    (a * cos(i * tau / 48), a * sin(i * tau / 48), b)
                    for a, b in ((r, z), (t, h))
                    for i in range(48)
                ],
                [(i, (i + 1) % 48, (i + 1) % 48 + 48, i + 48) for i in range(48)],
            )
        disc("glaze", 0, 0, 0.006, profile[0][0], 0.012)
    elif asset == "tent":
        for s in (-1, 1):
            g.add(
                "moss",
                [
                    (x, y, z)
                    for y in (-1.15, 1.15)
                    for x, z in ((0, 1.55), (s * 1.1, 0))
                ],
                [(0, 1, 3, 2)],
            )
            g.add(
                "fern",
                [(0, -1.14, 1.55), (s * 1.1, -1.14, 0), (s * 0.49, -1.14, 0)],
                [(0, 1, 2)],
            )
            g.add(
                "iron", [(0, 1.14, 1.55), (s * 1.1, 1.14, 0), (0, 1.14, 0)], [(0, 1, 2)]
            )
            g.stroke("reed", 0, -1.151, s * 0 + 1.55, s * 1.1, -1.55, 0.013)
            disc("oak", 0, s * 1.15, 0.78, 0.02, 1.56)
    elif asset == "stool":
        disc("oak", 0, 0, 0.44, 0.225, 0.04)
        for i in range(3):
            disc(
                "iron",
                0.157 * cos(i * tau / 3),
                0.157 * sin(i * tau / 3),
                0.21,
                0.024,
                0.42,
            )
    elif asset == "stone":
        disc("rock", 0, 0, 0.12, 0.174, 0.24, 0.105, n=8)
    elif asset in ("bench", "chair", "desk"):
        w, d, h = {
            "bench": (2.32, 0.56, 0.46),
            "chair": (0.53, 0.51, 0.46),
            "desk": (2.14, 0.78, 0.78),
        }[asset]
        for i in range(5):
            box(
                "oak" if i % 2 else "cedar",
                0,
                -0.4 * d + d * 0.2 * i,
                h - 0.028,
                w,
                d * 0.19,
                0.052,
            )
        for side in (-1, 1):
            x = side * w * 0.395
            for s in (-1, 1):
                box("iron", x, s * d * 0.38, (h - 0.053) / 2, 0.047, 0.05, h - 0.053)
                box("brass", x, s * d * 0.38, 0.035, 0.052, 0.052, 0.07)
            box("iron", x, 0, h - 0.075, 0.067, d * 0.88, 0.048)
            if asset != "desk":
                box("iron", x, d * 0.43, h + 0.23, 0.043, 0.04, 0.52)
        box("iron", 0, 0, 0.19, 0.82 * w, 0.04, 0.045)
        if asset != "desk":
            for i in range(3):
                if not (broken and i == 1):
                    box(
                        "oak",
                        0,
                        d * 0.43 - 0.043,
                        h + 0.18 + i * 0.122,
                        w,
                        0.056,
                        0.107,
                    )
        else:
            for i in range(3):
                x = -0.53 + i * 0.53
                box("walnut", x, -0.16, 0.65, 0.515, 0.39, 0.138)
                box("brass", x, -0.366, 0.65, 0.11, 0.025, 0.025)
            if data.get("clear_top"):
                return g
            for i in range(6):
                box(
                    "paper" if i % 2 else "linen",
                    0.44 + rng.uniform(-0.07, 0.07),
                    -0.03,
                    0.78 + 0.008 * i,
                    0.34,
                    0.29,
                    0.008,
                )
            # Machined task lamp with a flared reflector.
            disc("iron", -0.75, 0.12, 0.79, 0.117, 0.024)
            disc("brass", -0.75, 0.12, 1, 0.014, 0.414)
            box("brass", -0.63, 0.12, 1.204, 0.27, 0.018, 0.018)
            disc("accent", -0.5, 0.12, 1.141, 0.128, 0.14, 0.044)
            disc("bulb" if live else "paper", -0.5, 0.12, 1.064, 0.123, 0.016)
    elif asset == "shelf":
        for x in (-0.79, 0.79):
            box("walnut", x, 0, 1.2, 0.063, 0.38, 2.4)
        box("iron", 0, 0.17, 1.19, 1.55, 0.034, 2.34)
        for row in range(7):
            z = 0.102 + row * 0.38
            box("oak", 0, 0, z, 1.63, 0.408, 0.05)
            if row == 6:
                continue
            x = -0.755
            while x < 0.61:
                if rng.random() < 0.11 and x < 0.53:
                    height = rng.uniform(0.13, 0.25)
                    disc(
                        "glaze",
                        x + 0.11,
                        -0.04,
                        z + 0.025 + height / 2,
                        0.089,
                        height,
                        0.063,
                        n=12,
                    )
                    disc(
                        "brass", x + 0.11, -0.04, z + 0.029 + height, 0.068, 0.018, n=12
                    )
                    x += 0.228
                else:
                    width = rng.uniform(0.042, 0.104)
                    height = rng.uniform(0.18, 0.321)
                    box(
                        rng.choice(
                            ("accent", "paper", "fern", "leather", "linen", "cedar")
                        ),
                        x + width / 2,
                        -0.015,
                        z + 0.025 + height / 2,
                        width - 0.005,
                        0.253,
                        height,
                    )
                    box(
                        "brass",
                        x + width / 2,
                        -0.144,
                        z + 0.74 * height,
                        width * 0.79,
                        0.009,
                        0.009,
                    )
                    x += width
    elif asset == "clock":
        disc("iron", 0, 0, 0, 0.4, 0.087, front=True, n=48)
        disc("brass", 0, -0.049, 0, 0.385, 0.021, front=True, n=48)
        disc("paper", 0, -0.063, 0, 0.345, 0.009, front=True, n=48)
        for i in range(60):
            a = tau * i / 60
            r = 0.291 if i % 5 == 0 else 0.315
            g.stroke(
                "iron",
                r * sin(a),
                -0.069,
                r * cos(a),
                (0.33 - r) * sin(a),
                (0.33 - r) * cos(a),
                0.011 if i % 5 == 0 else 0.003,
            )

        disc("brass", 0, -0.075, 0, 0.026, 0.008, front=True)
        if broken:
            for i in range(7):
                a = i * tau / 7
                g.stroke("iron", 0, -0.08, 0, 0.338 * cos(a), 0.338 * sin(a), 0.006)
    elif asset == "counter":
        box("walnut", 0, 0, 0.494, 2.6, 0.72, 0.988)
        for i in range(34):
            box(
                "cedar" if i % 2 else "oak",
                -0.78 * 1.6 + i * 0.0756,
                -0.365,
                0.52,
                0.053,
                0.05,
                0.94,
            )
        box("brass", 0, -0.39, 0.084, 2.66, 0.02, 0.04)
        box("stone", 0, 0, 1.011, 2.74, 0.816, 0.067)
        for i in range(5):
            x = -1.15 + i * 0.156
            disc("glaze", x, 0.09, 1.114, 0.053, 0.138, 0.045)
            disc("brass", x, 0.09, 1.193, 0.048, 0.024)
    elif asset == "bed":
        box("walnut", 0, 0, 0.228, 2.09, 1.39, 0.456)
        box("oak", 0.97, 0, 0.55, 0.115, 1.41, 1.1)
        box("linen", 0, 0, 0.509, 2.02, 1.36, 0.18)
        box("accent", -0.332, 0, 0.618, 1.458, 1.421, 0.105)
        box("paper", 0.671, 0, 0.659, 0.43, 1.13, 0.15)
        for i in range(3):
            box("linen", -0.87 + 0.048 * i, 0, 0.675, 0.022, 1.422, 0.012)
    elif asset == "plant":
        disc("leather", 0, 0, 0.201, 0.158, 0.402, 0.24)
        disc("glaze", 0, 0, 0.394, 0.25, 0.061)
        disc("walnut", 0, 0, 0.428, 0.221, 0.007)
        for i in range(37):
            angle = rng.uniform(0, tau)
            radius = rng.uniform(0.068, 0.45)
            h = rng.uniform(0.55, 1.36) - radius * 0.56
            coords = []
            for j in range(9):
                t = j / 8
                a = radius * t
                b = 0.002 + 0.061 * sin(pi * t) ** 0.71
                z = 0.429 + h * (t - 0.25 * t**5)
                for k in (-1, 0, 1):
                    coords.append(
                        (
                            a * cos(angle) + k * b * sin(angle),
                            a * sin(angle) - k * b * cos(angle),
                            z - (0.02 if k else 0),
                        )
                    )
            g.add(
                rng.choice(("fern", "leaf")),
                coords,
                [
                    (q, q + 1, q + 4, q + 3)
                    for j in range(8)
                    for q in (j * 3, j * 3 + 1)
                ],
            )
    elif asset == "luggage":
        box("leather", 0, 0, 0.281, 0.687, 0.316, 0.562)
        for x in (-0.215, 0.215):
            box("walnut", x, 0, 0.28, 0.046, 0.323, 0.566)
            box("brass", x, -0.164, 0.375, 0.061, 0.008, 0.044)
        for x in (-0.095, 0.095):
            box("brass", x, 0, 0.601, 0.015, 0.027, 0.081)
        box("iron", 0, 0, 0.644, 0.22, 0.04, 0.04)
    elif asset == "light":
        disc("iron", 0, 0, 0.884, 0.008, 1.316)
        disc("brass", 0, 0, 0.24, 0.058, 0.133)
        disc("accent", 0, 0, 0.115, 0.3, 0.218, 0.066)
        disc("bulb" if live else "linen", 0, 0, 0.005, 0.272, 0.015)
    elif asset in ("art", "screen", "board"):
        w, h = {"art": (1.46, 0.95), "screen": (1.64, 0.92), "board": (2.78, 1.15)}[
            asset
        ]
        box("walnut" if asset == "art" else "iron", 0, 0, 0, w, 0.071, h)
        if asset == "art":
            box("paper", 0, -0.041, 0, w - 0.063, 0.02, h - 0.064)
            box("accent", 0, -0.053, 0, w - 0.207, 0.008, h - 0.194)
            disc("brass", 0.242, -0.06, 0.081, 0.186, 0.006, front=True)
            for i, s in enumerate(("fern", "cedar", "iron")):
                x = -0.61 + 0.292 * i
                g.add(
                    s,
                    [
                        (x, -0.075, -0.368),
                        (x + 0.664, -0.075, -0.368),
                        (x + 0.32, -0.076, 0.155 - 0.108 * i),
                    ],
                    [(0, 1, 2)],
                )
        elif live:
            for j in range(6):
                for i in range(17):
                    if rng.random() < 0.21:
                        continue
                    box(
                        "bulb" if i < 4 else "glass",
                        w * (i - 8) * 0.054,
                        -0.04,
                        (j - 2.5) * h * 0.146,
                        w * 0.04,
                        0.017,
                        0.039,
                    )
    elif asset == "streetlight":
        for z, r, h in (
            (0.21, 0.14, 0.42),
            (1.56, 0.048, 2.84),
            (2.895, 0.154, 0.072),
            (2.967, 0.268, 0.062),
        ):
            disc("iron", 0, 0, z, r, h)
        disc("bulb" if live else "iron", 0, 0, 3.174, 0.185, 0.366, 0.217)
        disc("iron", 0, 0, 3.46, 0.306, 0.212, 0.074)
        for s in (-1, 1):
            box("iron", s * 0.198, 0, 3.174, 0.027, 0.035, 0.401)
    elif asset == "crate":
        for i in range(6):
            box(
                "cedar" if i % 2 else "oak", 0, 0, 0.065 + 0.119 * i, 0.821, 0.67, 0.113
            )
        for x in (-0.36, 0.36):
            box("walnut", x, 0, 0.38, 0.113, 0.723, 0.76)
        g.stroke("oak", -0.36, -0.365, 0.093, 0.72, 0.572, 0.05)
    elif asset == "fence":
        for i in range(17):
            box("iron", 0.2 * (i - 8), 0, 0.52, 0.041, 0.046, 1.04)
        box("oak", 0, 0, 1.01, 3.29, 0.139, 0.098)
        box("iron", 0, 0, 0.17, 3.29, 0.07, 0.045)
    elif asset == "rails":
        for i in range(53):
            box("walnut", (i - 26) * 0.65, 0, 0.061, 0.208, 2.4, 0.122)
        for y in (-0.743, 0.743):
            box("iron", 0, y, 0.182, 35, 0.067, 0.14)
            box("brass", 0, y, 0.258, 35, 0.108, 0.036)
    else:
        raise ValueError(f"Unknown procedural asset {asset}")
    return g


def _terrain(g, data):
    """Broad level centre for the walk cycle, weathered rings taper into the terrain."""
    rng = g.rng
    coast = data["name"] == "coast"
    n = 42
    angles = [tau * (i + rng.uniform(-0.28, 0.28)) / n for i in range(n)]
    radius = [rng.uniform(0.91, 1.08) for _ in angles]
    # Staggered rings form an eroded rim rather than a straight platform.
    rings = []
    for scale, z, rough in (
        (1, 0, 0),
        (1.12, -0.027, 0.02),
        (1.19, -0.098, 0.027),
        (1.23, -0.56, 0.12),
    ):
        rings.append(
            [
                (
                    scale * 4.73 * r * cos(a),
                    scale * 2.52 * r * sin(a),
                    z + rng.uniform(-rough, rough),
                )
                for a, r in zip(angles, radius)
            ]
        )
    g.add("loam", rings[0], [tuple(range(n))])
    for a, b in itertools.pairwise(rings):
        for i in range(n):
            j = (i + 1) % n
            g.add(
                rng.choice(("loam", "shale", "rock")),
                [a[i], b[i], b[j], a[j]],
                [(0, 1, 2), (0, 2, 3)],
            )
    for _ in range(115):
        a = rng.uniform(0, tau)
        r = rng.uniform(0.67, 1.18) if coast else rng.uniform(0.62, 1.32)
        x, y = r * 4.42 * cos(a), r * 2.31 * sin(a)
        h = rng.uniform(0.042, 0.37) * (0.25 if y < 0 else 1)
        if not coast:
            h *= 0.53
        if rng.random() < 0.47:
            g.disc(
                rng.choice(("rock", "shale", "loam")),
                x,
                y,
                h / 2 - 0.205,
                h + 0.4,
                h * 1.42,
                h * 0.62,
                n=7,
            )
        if r < 0.94 or not coast:
            for j in range(rng.randint(4, 10)):
                g.stroke(
                    "reed" if j % 2 else "moss",
                    x + rng.uniform(-0.104, 0.104),
                    y,
                    -0.044,
                    rng.uniform(0.072, 0.216) if coast else rng.uniform(-0.09, 0.09),
                    rng.uniform(0.126, 0.47) * (0.28 if y < 0 else 1),
                    0.009,
                )


def architecture(data, footing):
    name = data["name"]
    g = Batch(data["seed"])
    box, rng = g.box, g.rng
    if data["interior"]:
        # The window is an opening, with a recessed sill and a separate exterior.
        # The front stays open to the camera so telephoto shots can pull back.
        station = name == "station"
        y = 3.86
        box("iron", 0, -3.17, -0.117, 26, 14, 0.171)
        for i in range(53):
            box(
                rng.choice(("oak", "cedar", "oak"))
                if name not in ("station", "lab", "warehouse", "kitchen", "garage")
                else "stone",
                0,
                3.66 - 0.261 * i,
                -0.023,
                26,
                0.257,
                0.046,
            )
        if station:
            # Riveted columns support an open train shed. The track bed and
            # opposite platform remain visible through the trusses.
            for x in (-8, -4.66, -2.91, 2.91, 4.66, 8):
                box("iron", x, 3.75, 2.09, 0.126, 0.149, 4.18)
                box("iron", x, 3.75, 0.239, 0.334, 0.306, 0.478)
                box("brass", x, 3.75, 0.458, 0.364, 0.321, 0.045)
                for side in (-1, 1):
                    g.stroke("iron", x, 3.681, 2.75, side * 0.773, 0.74, 0.042)
                    g.stroke("brass", x, 3.68, 2.999, side * 0.51, 0.49, 0.013)
                for z in (0.53, 0.64, 0.75):
                    g.disc("brass", x, 3.665, z, 0.023, 0.031, front=True, n=8)
            for prop in data["props"]:
                if prop["id"] in ("clock", "board", "art", "screen"):
                    for dx in (-0.87, 0.87) if prop["id"] == "board" else (0,):
                        box("iron", prop["x"] + dx, 3.731, 2.627, 0.057, 0.078, 1.737)
            box("stone", 0, 8.75, -0.18, 32, 1.62, 0.45)
            box("accent", 0, 8.01, 0.02, 32, 0.026, 0.068)
            for i in range(-9, 10):
                x = 1.524 * i
                h = rng.uniform(1.85, 4.4)
                box("distant", x, 10.8, h / 2, 1.495, 1.9, h)
                for j in range(4):
                    if rng.random() < 0.64:
                        box(
                            "glass",
                            x - 0.49 + j * 0.32,
                            9.818,
                            h - 0.63,
                            0.219,
                            0.038,
                            0.62,
                        )
            box("glass", 0, 12.5, 3, 37, 0.18, 15)
            for y in (7.95, 8.035, 8.15):
                box("iron", 0, y, 3.19, 32, 0.036, 0.046)
            for i in range(-3, 4):
                box("iron", i * 4.9, 8.31, 1.59, 0.084, 0.09, 3.27)
        elif not data["window"]:
            box("plaster", 0, y, 2.9, 26, 0.16, 5.8)
        else:
            for left, right in [(-13, -2.78), (-0.12, 13)]:
                box("plaster", (left + right) / 2, y, 2.9, right - left, 0.16, 5.8)
            ledge = 0.025 if station else 0.742
            box("plaster", -1.45, y, ledge / 2, 2.66, 0.16, ledge)
            box("plaster", -1.45, y, 4.5, 2.66, 0.16, 2.6)
            box("oak", -1.45, 3.74, ledge, 2.91, 0.364, 0.046)
            for i in range(5):
                box(
                    "iron",
                    -2.78 + 0.665 * i,
                    3.75,
                    (3.2 + ledge) / 2,
                    0.053,
                    0.123,
                    3.2 - ledge,
                )
            for z in (2.57, 3.2):
                box("iron", -1.45, 3.75, z, 2.8, 0.123, 0.067)
            box("glass", 0, 11.8, 3, 35, 0.124, 12)
            for i in range(19):
                h = rng.uniform(1.3, 3.44)
                x = (i - 9) * 1.088
                box("distant", x, 9.1, h / 2, 1.038, 0.61, h)
                for j in range(4):
                    if rng.random() < 0.42:
                        box(
                            "glass",
                            x - 0.33 + j * 0.216,
                            8.769,
                            h - 0.35,
                            0.128,
                            0.033,
                            0.27,
                        )
        for x in () if station else (-7.8, -4.9, 5.38, 8.28):
            box("walnut", x, 3.693, 2.2, 0.192, 0.177, 4.4)
        for z in (0.135, 3.34, 3.46):
            if station and z < 0.6:
                continue
            box("walnut", 0, 3.74, z, 26, 0.093, 0.114)
        box("plaster", 0, -0.15, 4.38, 26, 8.2, 0.14)
        for i in range(-6, 7):
            box("oak", i * 1.97, -0.15, 4.136, 0.157, 8.2, 0.36)
        if name in ("lab", "warehouse", "station"):
            for z in (3.63, 3.81):
                box("iron", 0, 3.48, z, 24, 0.102, 0.127)
                for x in (-5, -2, 1, 4):
                    box("brass", x, 3.48, z, 0.078, 0.123, 0.144)
        if station:
            box("accent", 0, 3.32, 0.006, 26, 0.132, 0.012)
            box("stone", 0, 6.24, -0.496, 35, 5.12, 0.3)
    elif footing and name in ("coast", "forest", "mountains", "desert"):
        _terrain(g, data)
    elif name in ("street", "pier", "park") or footing:
        deck = name == "pier"
        width = 22 if name in ("street", "park") else 8
        box("stone" if not deck else "walnut", 0, 0.19, -0.134, width, 8.9, 0.218)
        for i in range(27):
            box(
                rng.choice(("cedar", "oak")) if deck else "stone",
                0,
                -4.07 + i * 0.327,
                -0.013,
                width,
                0.319,
                0.026,
            )
        if name == "street":
            for i in range(-4, 5):
                x = i * 3.8
                height = rng.uniform(4.8, 10)
                box(
                    rng.choice(("cedar", "plaster", "stone")),
                    x,
                    6.56,
                    height / 2,
                    3.774,
                    4.6,
                    height,
                )
                for row in range(int((height - 1.2) / 2.3)):
                    z = row * 2.3 + 1.52
                    for sign in (-1, 1):
                        a = x + sign * 0.83
                        box("iron", a, 4.21, z, 1.367, 0.118, 1.82)
                        box(
                            "glass" if rng.random() < 0.45 else "distant",
                            a,
                            4.14,
                            z,
                            1.205,
                            0.05,
                            1.665,
                        )
                        box("iron", a, 4.09, z, 0.044, 0.068, 1.71)
                        box("stone", a, 4.09, z - 0.906, 1.555, 0.36, 0.095)
                box("accent", x, 3.974, 2.739, 3.569, 0.856, 0.146)
                box("brass", x, 3.552, 2.624, 3.57, 0.033, 0.087)
    if name in ("park", "forest", "mountains") and not data["interior"]:
        for _ in range(82):
            x = rng.choice((-1, 1)) * rng.uniform(2.8, 9)
            y = rng.uniform(-1.5, 4)
            for j in range(12):
                g.stroke(
                    "fern" if j % 2 else "leaf",
                    x + rng.uniform(-0.134, 0.134),
                    y,
                    -0.058,
                    rng.uniform(-0.112, 0.112),
                    rng.uniform(0.138, 0.454),
                    0.012,
                )
    return g


def _palette(data, shot):
    # Base pigments are sRGB. Lighting and emission are in linear scene units.
    night = shot["time"] == "night"
    c = {
        "plaster": "9C887B",
        "stone": "61656B",
        "walnut": "532E22",
        "oak": "A1663D",
        "cedar": "81432F",
        "accent": "266467",
        "leather": "B04528",
        "linen": "B3A893",
        "paper": "F5DCB8",
        "iron": "26303B",
        "brass": "D99F4C",
        "glaze": "DBCEAE",
        "leaf": "62893D",
        "fern": "275F49",
        "distant": "192337" if night else "7895AA",
        "glass": "4482AC" if night else "CFEBF3",
        "bulb": "FFCB74",
    }
    c.update(loam="584F3E", shale="51483D", rock="615E58", reed="B9A469", moss="66603E")
    if data["name"] in ("forest", "mountains", "desert"):
        key = bytes.fromhex(shot.get("key", "#FFEAD8")[1:])
        shadow = bytes.fromhex(shot.get("backdrop", "#493926")[1:])
        ground = bytes(int(0.29 * v + 0.084 * k) for v, k in zip(shadow, key)).hex()
        c.update(loam=ground, shale=ground, rock="514F46", reed="727438", moss="455B36")
    if data["name"] in ("lab", "office", "station", "warehouse"):
        c.update(
            plaster="A3B1B4",
            oak="59636F",
            cedar="565C62",
            walnut="343F49",
            accent="BB5F39",
        )
    elif data["name"] in ("apartment", "bedroom", "gallery"):
        c.update(plaster="88A09C", accent="AF5041")
    elif data["name"] in ("workshop", "library", "cafe"):
        c.update(plaster="49595A", accent="963C25")
    if data["weather"] == "fog":
        c.update(glass="B4C5CA", distant="8398A6")
    if shot["time"] in ("dawn", "dusk"):
        c.update(glass="FFD5A1", distant="826179")
    return c


def _material(surface, pigment, data):
    import bpy

    aged = data["aged"]
    name = f"Set • {surface} {pigment} {int(aged)}"
    if mat := bpy.data.materials.get(name):
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    new, connect = tree.nodes.new, tree.links.new
    bs = tree.nodes.get("Principled BSDF")
    color = tuple((v / 255) ** 2.2 for v in bytes.fromhex(pigment)) + (1,)
    mat.diffuse_color = bs.inputs["Base Color"].default_value = color
    if surface in ("bulb", "glass", "distant"):
        bs.inputs["Emission Color"].default_value = color
        bs.inputs["Emission Strength"].default_value = {
            "bulb": 4,
            "glass": 1.24,
            "distant": 0.44,
        }[surface]
        mat.cycles.emission_sampling = "NONE"
        return mat
    metal = surface in ("brass", "iron")
    timber = surface in ("cedar", "walnut", "oak")
    bs.inputs["Roughness"].default_value = (
        0.29 if metal or surface == "glaze" else 0.49 if timber else 0.72
    ) + 0.15 * aged
    bs.inputs["Metallic"].default_value = 0.86 if metal else 0
    coords = new("ShaderNodeTexCoord")
    coords.location = (-1150, -85)
    stretch = new("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    stretch.location = (-939, -85)
    stretch.inputs[1].default_value = (0.38, 5.8, 8) if timber else (1, 1, 1)
    tex = new("ShaderNodeTexNoise")
    tex.location = (-720, -80)
    tex.inputs["Scale"].default_value = 3.5 if timber else (38 if metal else 7.4)
    tex.inputs["Detail"].default_value = 3
    mix = new("ShaderNodeMixRGB")
    mix.location = (-464, 343)
    mix.inputs[1].default_value = tuple(
        t * (0.22 if aged else 0.51) for t in color[:3]
    ) + (1,)
    mix.inputs[2].default_value = tuple(min(1, t * 1.32) for t in color[:3]) + (1,)
    bump = new("ShaderNodeBump")
    bump.location = (-427, -98)
    bump.inputs["Strength"].default_value = 0.55 if aged else 0.24
    bump.inputs["Distance"].default_value = 0.001 if metal else 0.006
    for output, input_ in (
        (coords.outputs["Object"], stretch.inputs[0]),
        (stretch.outputs[0], tex.inputs["Vector"]),
        (tex.outputs["Fac"], mix.inputs[0]),
        (mix.outputs[0], bs.inputs["Base Color"]),
        (tex.outputs["Fac"], bump.inputs["Height"]),
        (bump.outputs[0], bs.inputs["Normal"]),
    ):
        connect(output, input_)
    return mat


def _paint(mesh, surfaces, palette, shot, style):
    import bpy
    import numpy as np

    import film_looks

    mat = bpy.data.materials.get("Set • painted scenery")
    if mat is None:
        mat = bpy.data.materials.new("Set • painted scenery")
        mat.use_nodes = True
        mat.cycles.emission_sampling = "NONE"
        tree = mat.node_tree
        tree.nodes.clear()
        colors = tree.nodes.new("ShaderNodeVertexColor")
        colors.layer_name = "Paint"
        colors.location = (-530, 0)
        emit = tree.nodes.new("ShaderNodeEmission")
        emit.location = (-261, 0)
        tree.links.new(colors.outputs[0], emit.inputs[0])
        tree.links.new(
            emit.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0]
        )
    mesh.materials.append(mat)
    rgb = {k: film_looks.color(v) for k, v in palette.items()}
    normals = np.empty((len(surfaces), 3), np.float32)
    mesh.polygons.foreach_get("normal", normals.ravel())
    light = np.maximum(0, normals @ np.array([-0.51, -0.426, 0.719], np.float32))
    colors = np.array([rgb[s] for s in surfaces])
    colors *= np.where(
        np.isin(surfaces, ("glass", "bulb", "distant")),
        1.16,
        (0.555 + 0.599 * light) * (0.74 if shot["time"] == "night" else 1.06),
    )[:, None]
    colors = film_looks.paint(style, "Dressing | set", colors, normals)
    layer = mesh.color_attributes.new(name="Paint", type="FLOAT_COLOR", domain="CORNER")
    rgba = np.ones((len(surfaces), 4), np.float32)
    rgba[:, :3] = np.maximum(colors, 0) ** 2.2
    layer.data.foreach_set(
        "color",
        np.repeat(rgba, [len(p.vertices) for p in mesh.polygons], axis=0).ravel(),
    )


def _mesh(scene, name, g, shot, style, pos=(0, 0, 0), bevel=False, colour=None):
    import bpy

    if not g.faces:
        return
    d = shot["world"]
    palette = _palette(d, shot)
    colours = shot.get("art", {}).get("palette", [])
    if len(colours) > 3:
        palette.update(leaf=colours[3][1:], fern=colours[2][1:])
    if colour:
        palette.update(
            {s: colour[1:] for s in g.surfaces if s not in ("brass", "iron")}
        )
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(g.vertices, [], g.faces)
    mesh.update()
    if style == "natural":
        slots = {}
        for s in dict.fromkeys(g.surfaces):
            slots[s] = len(slots)
            mesh.materials.append(_material(s, palette[s], d))
        mesh.polygons.foreach_set("material_index", [slots[s] for s in g.surfaces])
    else:
        _paint(mesh, g.surfaces, palette, shot, style)
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    ob.location = pos
    ob["Kinetic set"] = True
    if bevel and style == "natural":
        mod = ob.modifiers.new("Machined edges", "BEVEL")
        mod.width = 0.004
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return ob


def _key(scene, name, pos, color, energy, size):
    import bpy
    from mathutils import Vector

    dat = bpy.data.lights.new(name, "AREA" if size > 1 else "POINT")
    dat.energy = energy
    dat.color = color
    ob = bpy.data.objects.new(name, dat)
    scene.collection.objects.link(ob)
    ob.location = pos
    if size > 1:
        dat.size = size
        ob.rotation_euler = (
            (Vector((0, 0, 1)) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        )
    else:
        dat.shadow_soft_size = size


def _weather(scene, shot, style):
    import bpy

    data = shot["world"]
    weather = data["weather"]
    if weather == "clear" or data["interior"] and not data["window"]:
        return
    g = Batch(data["seed"])
    if weather == "fog":
        ys = (4.5, 6, 8) if data["interior"] else (3.5, 8, 16, 24, 44)
        for y in ys:
            g.add(
                "glass",
                [(-160, y, -25), (160, y, -25), (160, y, 98), (-160, y, 98)],
                [(0, 1, 2, 3)],
            )
        ob = _mesh(scene, "Air perspective", g, shot, style)
        ob.visible_shadow = False
        ob["Kinetic atmosphere"] = True
        mat = bpy.data.materials.new("Haze")
        mat.use_nodes = True
        mat.cycles.emission_sampling = "NONE"
        tree = mat.node_tree
        new, connect = tree.nodes.new, tree.links.new
        transparent = new("ShaderNodeBsdfTransparent")
        fog = new("ShaderNodeEmission")
        fog.inputs[0].default_value = (
            (0.31, 0.33, 0.38, 1) if style != "noir" else (0.38, 0.38, 0.38, 1)
        )
        fog.inputs[1].default_value = 0.4 if shot["time"] == "night" else 1
        mix = new("ShaderNodeMixShader")
        mix.inputs[0].default_value = 0.142
        connect(transparent.outputs[0], mix.inputs[1])
        connect(fog.outputs[0], mix.inputs[2])
        connect(mix.outputs[0], tree.nodes.get("Material Output").inputs["Surface"])
        ob.data.materials.clear()
        ob.data.materials.append(mat)
        return
    snow = weather == "snow"
    speed = 1.12 if snow else 6.5
    art = shot.get("art", {})
    wind = art.get("wind", 1)
    density = art.get("rain_density", 1)
    if not density:
        return
    height = 13 + speed * scene.frame_end / 24
    for _ in range(max(1, int(height * density * (19 if data["interior"] else 89)))):
        y = g.rng.uniform(4.16, 8) if data["interior"] else g.rng.uniform(-1.67, 13)
        x = g.rng.uniform(-6, 6) if data["interior"] else g.rng.uniform(-21, 21)
        z = g.rng.uniform(-0.31, height)
        x -= wind * z / speed * (0.23 if snow else 1.24)
        r = g.rng.uniform(0.01, 0.024) if snow else g.rng.uniform(0.0023, 0.006)
        g.stroke(
            "glass", x, y, z, -0.004 if snow else -0.033, 2 * r if snow else 0.168, r
        )
    ob = _mesh(scene, weather.title(), g, shot, style)
    ob.visible_shadow = False
    ob["Kinetic atmosphere"] = True
    # Straight, deterministic trajectories even when rendering isolated frames.
    for frame in range(1, scene.frame_end + 1):
        t = (frame - 1) / 24
        ob.location = (
            wind * (0.23 * t + 0.36 * sin(1.43 * t) if snow else 1.24 * t),
            0,
            -t * speed,
        )
        ob.keyframe_insert(data_path="location", frame=frame)


def _local(scene, prop):
    import bpy
    from mathutils import Vector

    base = Path(__file__).resolve().parent / "assets"
    path = (base / prop["file"]).resolve()
    if path.parent != base or path.suffix != ".glb":
        raise ValueError("Invalid local world file")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != prop["sha256"]:
            raise ValueError("World asset changed after planning")
    before = set(scene.objects)
    camera = scene.camera
    bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
    scene.camera = camera
    objects = list(set(scene.objects) - before)
    bpy.context.view_layer.update()
    points = [
        o.matrix_world @ Vector(v)
        for o in objects
        if o.type == "MESH"
        for v in o.bound_box
    ]
    if not points:
        raise ValueError("Missing world asset geometry")
    low = Vector(min(v[i] for v in points) for i in range(3))
    high = Vector(max(v[i] for v in points) for i in range(3))
    scale = min(n / max(0.0001, a) for n, a in zip(prop["size"], high - low))
    root = bpy.data.objects.new(prop["id"], None)
    scene.collection.objects.link(root)
    for o in objects:
        if not o.parent:
            o.parent = root
        o["Kinetic set"] = True
        o["Kinetic prop"] = prop["id"]
        if o.type in ("CAMERA", "LIGHT"):
            o.hide_render = True
        o.animation_data_clear()
    center = (low + high) / 2
    center.z = low.z
    root.scale = (scale,) * 3
    root.location = Vector((prop["x"], prop["y"], prop["z"])) - center * scale
    return root


def _hands(scene, shot, style, prop, clock):
    for name, length, width, depth, period in (
        ("Hour", 0.17, 0.013, -0.07, 43200),
        ("Minute", 0.28, 0.009, -0.071, 3600),
        ("Second", 0.304, 0.004, -0.072, 60),
    ):
        batch = Batch(0)
        batch.stroke(
            "leather" if name == "Second" else "iron",
            0,
            depth,
            -0.03,
            0,
            length + 0.03,
            width,
        )
        hand = _mesh(scene, name + " hand", batch, shot, style)
        hand.parent = clock
        rate = prop.get("rate", 0)
        for t in range(scene.frame_end // 24 + 1):
            hand.rotation_euler.y = tau * (prop.get("dial", 36600) + rate * t) / period
            if rate:
                hand.keyframe_insert(data_path="rotation_euler", frame=1 + 24 * t)
            else:
                break


def build(scene, shot, job):
    """Stage one resolved shot. A legacy job keeps its original scenery."""
    data = shot.get("world")
    if not data:
        return
    scene["Set identity"] = data["id"]
    scene["Set continuity"] = json.dumps(data, ensure_ascii=False)
    style = job.get("style", "original")
    natural = style == "natural"
    foot = shot["subject"] in ("lead", "partner", "pair") or bool(data["props"])
    structure = architecture(data, foot)
    if shot.get("art") and not data["interior"]:
        structure.vertices = [
            (x, y, z * shot["art"]["relief"] if z < 0 else z)
            for x, y, z in structure.vertices
        ]
    _mesh(
        scene,
        data["name"].title() + " • structure",
        structure,
        shot,
        style,
    )
    if natural and data["interior"] and data["window"]:
        dark = shot["time"] == "night"
        tint = (
            (0.37, 0.62, 1)
            if dark
            else (
                (1, 0.7, 0.43) if shot["time"] in ("dawn", "dusk") else (0.9, 0.96, 1)
            )
        )
        _key(scene, "Window", (-1.43, 3.54, 2.18), tint, 89 if dark else 318, 2.22)
    for index, prop in enumerate(data["props"]):
        asset = prop["id"]
        state = prop["state"]
        if state == "removed":
            continue
        x, y, z = prop["x"], prop["y"], prop["z"]
        if "file" in prop:
            ob = _local(scene, prop)
        else:
            geom = furniture(prop, data["seed"] + index)
            ob = _mesh(
                scene,
                "Set • " + asset.title(),
                geom,
                shot,
                style,
                (x, y, z),
                asset not in ("plant", "clock", "rails", "bowl", "vase", "bottle"),
                prop.get("colour"),
            )
            if state == "broken" and asset not in (
                "clock",
                "board",
                "bench",
                "chair",
                "screen",
                "light",
                "streetlight",
            ):
                ob.rotation_euler.z = -0.122
        if asset == "clock":
            _hands(scene, shot, style, prop, ob)
        if "uid" in prop:
            ob["Kinetic instance"] = prop["uid"]
        ob["Kinetic prop"] = asset
        ob["State"] = state
        if (
            natural
            and state not in ("broken", "off")
            and not prop.get("clear_top")
            and asset in ("light", "streetlight", "desk")
        ):
            dx, dz, energy = {
                "light": (0, -0.143, 96),
                "streetlight": (0, 2.77, 103),
                "desk": (-0.5, 1.018, 8),
            }[asset]
            _key(
                scene,
                "Practical • " + asset,
                (x + dx, y, z + dz),
                (1, 0.512, 0.199),
                energy,
                0.174,
            )
    _weather(scene, shot, style)
