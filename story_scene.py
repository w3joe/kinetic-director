"""LAST SIGNAL. Procedural four-shot observatory short for Blender 5.3.

This script runs inside Blender. All scene geometry, sky textures, instrument
motion and the editable sequencer are generated locally from the job file.
"""

import itertools
import json
import os
import random
import sys
from math import cos, exp, pi, radians, sin
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
folder = Path(job["folder"])
lengths = job["lengths"]
bpy.ops.wm.read_factory_settings(use_empty=True)
master = bpy.context.scene
master.name = "00 • Last Signal | Edit"
prefs = bpy.context.preferences.addons["cycles"].preferences
bpy.context.preferences.filepaths.save_version = 0
backend = os.environ.get("KINETIC_DEVICE", "CUDA")
if backend != "CPU":
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        for d in prefs.devices:
            d.use = d.type == backend
        if not any(d.use for d in prefs.devices):
            backend = "CPU"
    except TypeError:
        backend = "CPU"
print("Kinetic device", backend, flush=True)
PULSES = (0.20, 0.32, 0.44, 0.68, 0.80)


def setup(sc, frames):
    sc.frame_start = 1
    sc.frame_end = frames
    sc.render.engine = "CYCLES"
    sc.render.fps = 24
    sc.render.resolution_x = 1920
    sc.render.resolution_y = 1080
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.compression = 15
    sc.render.use_persistent_data = True
    sc.cycles.device = "CPU" if backend == "CPU" else "GPU"
    sc.cycles.samples = 8
    sc.cycles.max_bounces = 0
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = False
    sc.cycles.use_animated_seed = False
    sc.world = bpy.data.worlds.new("Deep space")
    sc.world.color = (0.003, 0.005, 0.012)
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"


def at(t):
    return 1 + round(t * (length - 1))


def key(ob, prop, value, t):
    setattr(ob, prop, value)
    ob.keyframe_insert(data_path=prop, frame=at(t))


def rgb(c):
    if isinstance(c, str):
        return np.array(tuple(bytes.fromhex(c[1:])), dtype=np.float32) / 255
    return np.array(c, dtype=np.float32)


def linear(c):
    return tuple(float(x) for x in np.maximum(0, rgb(c)) ** 2.2) + (1,)


def link(name, data=None, loc=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    return ob


def mesh(name, vs, fs, material, parent=None):
    m = bpy.data.meshes.new(name)
    m.from_pydata(vs, [], fs)
    m.update()
    if material:
        m.materials.append(material)
    return link(name, m, parent=parent)


def emission(name, c, strength=1, shade=False):
    """A camera-only, normal-shaded finish gives stable detail at low sample counts."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    tree = m.node_tree
    ns = tree.nodes
    ns.clear()
    out = ns.new("ShaderNodeOutputMaterial")
    out.location = (460, 0)
    e = ns.new("ShaderNodeEmission")
    e.location = (220, 0)
    e.inputs["Color"].default_value = linear(c)
    e.inputs["Strength"].default_value = strength
    tree.links.new(e.outputs[0], out.inputs[0])
    if shade:
        geo = ns.new("ShaderNodeNewGeometry")
        geo.location = (-730, 80)
        dot = ns.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.location = (-510, 80)
        dot.inputs[1].default_value = (0.73, -0.17, 0.66)
        tree.links.new(geo.outputs["Normal"], dot.inputs[0])
        mul = ns.new("ShaderNodeMath")
        mul.operation = "MULTIPLY_ADD"
        mul.location = (-230, 80)
        mul.inputs[1].default_value = 0.49 * strength
        mul.inputs[2].default_value = 0.51 * strength
        tree.links.new(dot.outputs["Value"], mul.inputs[0])
        tree.links.new(mul.outputs[0], e.inputs["Strength"])
    m.diffuse_color = linear(c)
    m.cycles.emission_sampling = "NONE"
    return m


def material_strength(m):
    return next(n for n in m.node_tree.nodes if n.type == "EMISSION").inputs["Strength"]


def pulse(m, low, high):
    a = material_strength(m)
    key(a, "default_value", low, 0)
    for t in PULSES:
        for dt, mult in [(-0.016, low), (0, high), (0.026, high * 0.65), (0.082, low)]:
            key(a, "default_value", mult, t + dt)
    key(a, "default_value", low, 1)


def block(name, pos, size, m, parent=None):
    x, y, z = size
    vs = [
        (i * x * 0.5, j * y * 0.5, k * z * 0.5)
        for k in [-1, 1]
        for j in [-1, 1]
        for i in [-1, 1]
    ]
    faces = [
        (0, 2, 3, 1),
        (4, 5, 7, 6),
        (0, 1, 5, 4),
        (1, 3, 7, 5),
        (3, 2, 6, 7),
        (2, 0, 4, 6),
    ]
    ob = mesh(name, vs, faces, m, parent)
    ob.location = pos
    return ob


def label(body, pos, size, m, parent=None, billboard=False):
    dat = bpy.data.curves.new(body, "FONT")
    dat.body = body
    dat.align_x = dat.align_y = "CENTER"
    dat.size = size
    dat.materials.append(m)
    ob = link(body, dat, pos, parent)
    if not billboard:
        ob.rotation_euler.x = pi / 2
    return ob


class Tubes:
    """One mesh per material and rigid assembly, including the trusses and cable runs."""

    def __init__(self):
        self.v = []
        self.f = []

    def add(self, a, b, r, n=7, r2=None):
        a, b = Vector(a), Vector(b)
        if (a - b).length < 1e-6:
            return
        axis = (b - a).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        start = len(self.v)
        for p, radius in [(a, r), (b, r2 if r2 is not None else r)]:
            for i in range(n):
                t = 2 * pi * i / n
                self.v.append(tuple(p + radius * (u * cos(t) + v * sin(t))))
        for i in range(n):
            k = (i + 1) % n
            self.f.append((start + i, start + k, start + n + k, start + n + i))
        self.f.extend(
            [
                tuple(range(start + n - 1, start - 1, -1)),
                tuple(range(start + n, start + 2 * n)),
            ]
        )

    def path(self, pts, r, n=6):
        for a, b in itertools.pairwise(pts):
            self.add(a, b, r, n)

    def finish(self, name, m, parent=None):
        return mesh(name, self.v, self.f, m, parent)


def plate(name, image, w, h, y, parent=None, glow=None):
    # Generated sky and phosphor textures pack into the .blend itself.
    mat = emission(name, "#ffffff")
    tree = mat.node_tree
    nodes = tree.nodes
    shader = next(n for n in nodes if n.type == "EMISSION")

    def tex(pixels, desc, dy):
        ny, nx = pixels.shape[:2]
        im = bpy.data.images.new(desc, width=nx, height=ny, alpha=False)
        rgba = np.empty((ny, nx, 4), dtype=np.float32)
        rgba[:, :, :3] = np.clip(pixels, 0, 1)
        rgba[:, :, 3] = 1
        im.pixels.foreach_set(rgba.ravel())
        im.update()
        im.pack()
        t = nodes.new("ShaderNodeTexImage")
        t.image = im
        t.location = (-520, dy)
        return t.outputs["Color"]

    src = tex(image, name, 120)
    if glow is not None:
        combine = nodes.new("ShaderNodeMixRGB")
        combine.location = (-120, 0)
        tree.links.new(src, combine.inputs[1])
        tree.links.new(tex(glow, name + " | return", -210), combine.inputs[2])
        response = combine.inputs[0]
        key(response, "default_value", 0, 0)
        for i, t in enumerate(PULSES):
            for dt, a in [
                (-0.02, 0.07 * i),
                (0, 0.65 + 0.085 * i),
                (0.07, 0.17 + 0.09 * i),
            ]:
                key(response, "default_value", a, t + dt)
        key(response, "default_value", 0.22, 1)
        src = combine.outputs[0]
    tree.links.new(src, shader.inputs["Color"])
    ob = mesh(
        name,
        [
            (-w / 2, y, -h / 2),
            (w / 2, y, -h / 2),
            (w / 2, y, h / 2),
            (-w / 2, y, h / 2),
        ],
        [(0, 1, 2, 3)],
        mat,
        parent,
    )
    uv = ob.data.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    return ob


def noise(rng, w, h, p):
    """Interpolated value noise on a local film plate."""
    grid = rng.random((h // p + 2, w // p + 2), dtype=np.float32) - 0.5
    gx, gy = np.arange(w, dtype=np.float32) / p, np.arange(h, dtype=np.float32) / p
    ix, iy = gx.astype(int), gy.astype(int)
    fx, fy = (gx % 1), (gy % 1)[:, None]
    rows = grid[:, ix] * (1 - fx) + grid[:, ix + 1] * fx
    return rows[iy] * (1 - fy) + rows[iy + 1] * fy


def night_sky():
    w, h = 1856, 1044
    rng = np.random.default_rng(824)
    x = np.arange(w, dtype=np.float32)[None, :] / w - 0.5
    z = (np.arange(h, dtype=np.float32)[:, None] - h * 0.5) / w
    # The brightest portion of the Milky Way lies on a diagonal behind the dish.
    cloud = sum(
        noise(rng, w, h, k) * f
        for k, f in [
            (128, 0.74),
            (64, 0.52),
            (32, 0.31),
            (16, 0.22),
            (8, 0.16),
            (4, 0.11),
            (2, 0.09),
        ]
    )
    dust = noise(rng, w, h, 3)
    dist = x - 1.28 * z + 0.07 + 0.08 * cloud
    horizon = np.clip(0.85 - 3.95 * (z + 0.068) + 0.15 * cloud, 0, 1)
    base = space * 0.64 + np.array([0.005, 0.012, 0.022], np.float32)
    sky = base + (moon * 0.77 + signal * 0.05 - base) * horizon[:, :, None] ** 2
    sky += (
        signal * 0.47 * np.exp(-(((z + 0.13 + 0.012 * cloud) / 0.048) ** 2))[:, :, None]
    )
    belt = (
        np.exp(-(((dist + 0.075) / 0.125) ** 2))
        * np.maximum(0.0, 0.34 + 0.84 * cloud + 0.18 * dust) ** 1.5
    )
    sky += belt[:, :, None] * (moon * 0.6 + signal * 0.13)
    sky += np.exp(-(((dist - 0.03) / 0.091) ** 2))[:, :, None] * moon * 0.087
    sky += (dust * 0.013 + cloud * 0.028)[:, :, None]
    for count, power, spread in [(9000, 0.34, 1), (1800, 0.72, 2), (125, 1.05, 4)]:
        px = rng.integers(5, w - 5, count)
        py = rng.integers(5, h - 5, count)
        strength = (
            (0.2 + 0.8 * rng.random(count))
            * (0.5 + np.minimum(1, belt[py, px] * 3))
            * power
        )
        for j in range(-spread, spread + 1):
            for i in range(-spread, spread + 1):
                a = exp(-(i * i + j * j) / (spread * 0.31)) + 0.052 * exp(
                    -(i * i + j * j) / (spread * 2.3)
                )
                sky[py + j, px + i] += a * strength[:, None] * np.array([0.83, 0.93, 1])
    if idx != 3:
        mx, mz = (0.185, 0.055) if idx == 0 else (0.27, 0.044)
        radius = 0.047 if idx == 0 else 0.067
        d = np.sqrt((x - mx) ** 2 + (z - mz) ** 2) / radius
        sky += moon * (0.15 * np.exp(-d * 0.6) + 0.52 * np.exp(-d * 1.62))[:, :, None]
        lunar = np.clip(
            0.83 + cloud * 0.44 + dust * 0.065 + 0.21 * (x - mx) / radius - 0.05 * d,
            0.31,
            1,
        )
        sky = np.where(
            (d < 1)[:, :, None], lunar[:, :, None] * (moon * 0.32 + 0.78), sky
        )
        sky += moon * (0.12 * np.exp(-80 * abs(d - 1)))[:, :, None]
        echo = None
    else:
        # A returning signal changes the entire atmosphere, including a flared core.
        dx = x - 0.185
        dz = z - 0.058
        d = np.sqrt(dx * dx + dz * dz)
        halo = np.exp(-d * 12) * 0.36 + np.exp(-d * 45) * 0.8
        for radius in [0.027, 0.054, 0.103]:
            halo += np.exp(-np.abs(d - radius) * 730) * (0.32 + 0.6 * cloud)
        ray = np.exp(-abs(dx) * 11 - abs(dz) * 650) + 0.23 * np.exp(
            -abs(dx) * 380 - abs(dz) * 9
        )
        sky += moon * (0.20 * np.exp(-d * 14))[:, :, None]
        echo = sky + signal * (halo + ray * 1.7)[:, :, None] * power
        echo += np.exp(-d * 185)[:, :, None] * np.array([3.0, 3.0, 3.0])
    # Frame the plate behind the geometric layers, outside the far range of the hills.
    extent = depth * 36 / focal * 1.09
    ob = plate(
        "Atacama | Sidereal sky", sky, extent, extent * 9 / 16, 0, parent=cam, glow=echo
    )
    ob.rotation_euler.x = -pi / 2
    ob.location = (0, 0, -depth)
    if spec["move"] != "static":
        key(ob, "location", (-0.008 * extent, 0, -depth), 0)
        key(ob, "location", (0.008 * extent, 0, -depth), 1)


def mountains():
    """Layered, independently triangulated desert mesas in long atmospheric perspective."""
    rng = random.Random(65)
    for n, (span, top) in enumerate(
        [(148, -0.034), (103, -0.064), (68, -0.083), (46, -0.109), (29, -0.142)]
    ):
        dist = max(D * 1.15, D + span * 0.82)
        y = dist - D
        world = dist * 36 / focal
        top = top if idx != 2 else top - 0.018
        tint = (moon * 0.45 + signal * 0.041) * (1 - n / 5) ** 1.35 + space * 0.52
        mats = [
            emission(f"Canyon {n} | facet {j}", tint * (0.75 + 0.072 * j))
            for j in range(6)
        ]
        vs = []
        fs = []
        mi = []
        cols = 350
        for k in range(cols):
            u = (k / (cols - 1) - 0.5) * 2.15
            x = u * world + center[0]
            amp = (
                0.021 * sin(18 * u + n * 4)
                + 0.013 * sin(41 * u + n)
                + 0.006 * sin(89 * u + 3 * n)
                + rng.uniform(-0.006, 0.006)
            )
            amp -= 0.036 * exp(-(((u - 0.17) / 0.15) ** 2))
            if idx == 3:
                amp -= 0.03 * exp(-(((u - 0.17) / 0.28) ** 2))
            ridge = (top + amp) * world + eye_z + (center[2] - eye_z) * dist / D
            vs.extend(
                [
                    (x, y, ridge),
                    (
                        x + world * (0.025 + amp) * 0.48,
                        y - 1.8,
                        ridge - world * rng.uniform(0.009, 0.043),
                    ),
                    (x + world * 0.06, y - 3, ridge - world * 0.138),
                    (x, y, -100),
                ]
            )
            if k:
                i = 4 * k
                for j in range(3):
                    fs.extend(
                        [
                            (i - 4 + j, i + j, i + 1 + j),
                            (i - 4 + j, i + 1 + j, i - 3 + j),
                        ]
                    )
                    side = int((vs[i][2] - vs[i - 4][2]) < 0)
                    base = (
                        min(4, side * 2 + rng.randint(0, 2))
                        if j == 0
                        else side + rng.randint(0, 2)
                    )
                    mi.extend([base, min(5, base + rng.randint(0, 1))])
        ob = mesh("Serrated ridge", vs, fs, mats[0])
        for m in mats[1:]:
            ob.data.materials.append(m)
        ob.data.polygons.foreach_set("material_index", np.array(mi, dtype=np.int32))
    # Low road beacons recede towards the valley floor.
    glow = emission("Distant lamps", signal * 0.93, power)
    for row in range(2):
        t = Tubes()
        for k in range(38):
            x = rng.uniform(-29, 45)
            y = 13 + 7 * row
            z = 0.02 + sin(x * 0.22) * 0.10 + rng.random() * 0.13
            t.add(
                (x, y, z),
                (x + rng.uniform(0.04, 0.29), y, z),
                rng.uniform(0.012, 0.036),
                4,
            )
        t.finish("Valley | survey lights", glow)


def landscape():
    rng = random.Random(47)
    block("Salt pan", (0, 0, -0.51), (230, 150, 0.9), dark)
    vs = []
    fs = []
    mi = []
    mats = [
        emission("Regolith", rgb(c))
        for c in ["#060A13", "#0B111E", "#101827", "#182133", "#1F2C3D"]
    ]
    n = 119
    for row in range(32):
        y = (row - 23) * 0.9
        for col in range(n):
            x = (col - 55) * 0.55
            z = -0.012 + 0.12 * sin(x * 0.66 + y * 0.15) + rng.uniform(-0.09, 0.14)
            if abs(x) < 3:
                z *= 0.24
            if y < -7:
                z += 0.23 * (1 + sin(0.83 * x + y * 0.25))
            vs.append((x + rng.random() * 0.27, y + rng.random() * 0.55, z))
            if row and col:
                j = len(vs) - 1
                fs.extend([(j - n - 1, j - n, j), (j - n - 1, j, j - 1)])
                mi.extend([rng.randrange(4), rng.randrange(2, 5)])
    land = mesh("Salt pan | wind-carved dunes", vs, fs, mats[0])
    for m in mats[1:]:
        land.data.materials.append(m)
    land.data.polygons.foreach_set("material_index", np.array(mi, dtype=np.int32))
    # Faceted foreground boulders give a strong displacement cue when the camera trucks.
    rocks = Tubes()
    for _ in range(360):
        x = rng.uniform(-22, 26)
        y = rng.uniform(-16, 8)
        r = rng.uniform(0.025, 0.49)
        rocks.add((x, y, -0.16), (x + 0.07, y + 0.05, 0.045 + r * 0.59), r, 5, r * 0.5)
    rocks.finish("Basalt", rock)


def station():
    pos = link("Radio observatory")
    block("Footing", (0, 0, 0.14), (3.6, 2.8, 0.35), rig, pos)
    block("Turntable plinth", (0, 0, 0.45), (2.98, 2.25, 0.38), dark, pos)
    structural = Tubes()
    braces = Tubes()
    structural.add((0, 0, 0.6), (0, 0, 1.67), 1.02, 24, 0.82)
    structural.add((0, 0, 1.61), (0, 0, 1.87), 1.19, 24)
    structural.add((0, 0, 1.88), (0, 0, 2.13), 0.99, 24)
    structural.add((0, 0, 2.13), (0, 0, 2.37), 1.33, 24)
    pivot = 4.98
    for s in [-1, 1]:
        for a in [-1, 1]:
            start = (a * 1.19, s * 0.86, 2.2)
            end = (a * 0.15, s * 0.73, pivot)
            structural.add(start, end, 0.125)
            for k in range(3):
                x = (1.18 - 0.34 * k) * a
                braces.add(
                    (x, 0.83 * s, 2.24 + 0.84 * k),
                    (a * (-x * a + 0.32), 0.82 * s, 3.04 + 0.84 * k),
                    0.045,
                )
        structural.add((0, 0.73 * s, pivot), (0, 1.05 * s, pivot), 0.464, 26)
    structural.add((0, -1.05, pivot), (0, 1.05, pivot), 0.34, 26)
    structural.finish("Azimuth carriage", rig, pos)
    for k in range(13):
        braces.add(
            (-1.26, -0.9, k * 0.18 + 0.34), (-0.83, -1.04, k * 0.18 + 0.34), 0.018
        )
    for a in [0, 1]:
        braces.add(
            (-1.26 + a * 0.43, -0.9 - a * 0.14, 0.29),
            (-1.26 + a * 0.43, -0.9 - a * 0.14, 2.7),
            0.026,
        )
    for a in range(12):
        b = 2 * pi * a / 12
        t = b + pi / 6
        braces.add(
            (1.57 * cos(b), 1.57 * sin(b), 2.15),
            (1.57 * cos(b), 1.57 * sin(b), 2.72),
            0.018,
        )
        braces.add(
            (1.57 * cos(b), 1.57 * sin(b), 2.72),
            (1.57 * cos(t), 1.57 * sin(t), 2.72),
            0.019,
        )
    braces.finish("Ladder and safety railing", alloy, pos)
    rotator = link("Servo | altitude and azimuth", loc=(0, 0, pivot), parent=pos)
    target = 55 + spec["angle"] * 0.27
    if idx == 2:
        for t, a, z in [
            (0, 31, -36),
            (0.1, 31, -36),
            (0.4, 58, -12),
            (0.7, 64, 6),
            (0.9, target, 17),
            (1, target, 17),
        ]:
            key(rotator, "rotation_euler", (0, radians(a), radians(z)), t)
    else:
        rotator.rotation_euler = (
            0,
            radians(target if idx == 3 else 31),
            radians(17 if idx == 3 else -36),
        )
    # Paraboloid z = r² / (4f). The feed is at the focal point.
    R = 3.86
    f = 3.4

    def point(r, a, dz=0):
        return (r * cos(a), r * sin(a), 0.59 + r * r / (4 * f) + dz)

    rings = 14
    segments = 72
    verts = [
        point(R * j / rings, 2 * pi * k / segments)
        for j in range(rings + 1)
        for k in range(segments)
    ]
    faces = []
    mi = []
    for j in range(rings):
        for k in range(segments):
            i = j * segments + k
            ii = j * segments + (k + 1) % segments
            faces.append((i, ii, ii + segments, i + segments))
            mi.append((k // 3 + j // 5) % 2)
    coating = [
        emission("Brushed aluminium", moon * 0.8, 0.85 * power, True),
        emission("Brushed aluminium • alternate", moon * 0.76, 0.85 * power, True),
    ]
    dish = mesh("26 m parabolic reflector", verts, faces, coating[0], rotator)
    dish.data.materials.append(coating[1])
    dish.data.polygons.foreach_set("material_index", np.array(mi, dtype=np.int32))
    ribs = Tubes()
    web = Tubes()
    rim = Tubes()
    for i in range(24):
        a = i * pi / 12
        b = a + pi / 12
        back = [point(r, a, -0.18 - 0.36 * (1 - r / R)) for r in (0.22, 1, 2, 3, R)]
        ribs.path(back, 0.045)
        web.path([point(r, a, 0.012) for r in (0.3, 1, 2, 3, R)], 0.009)
        for j, r in enumerate([1, 2, 3, R]):
            web.add(back[j], point(r, a, -0.022), 0.024)
            web.add(back[j + 1], point(r, a, -0.022), 0.022)
            web.add(back[j + 1], point(r, b, -0.18 - 0.36 * (1 - r / R)), 0.026)
        if i % 6 == 0:
            ribs.add(point(R * 0.83, a), (0, 0, 0.59 + f), 0.044)
            ribs.add(point(R * 0.85, b), (0, 0, 0.59 + f), 0.026)
    for r, dz, size in [(R, -0.02, 0.073), (R, -0.17, 0.038), (0.57, -0.53, 0.13)]:
        ribs.path([point(r, i * pi / 64, dz) for i in range(129)], size)
    rim.path([point(R, i * pi / 64, 0.045) for i in range(129)], 0.036)
    ribs.add((0, 0, -0.06), (0, 0, 0.57), 0.49, 24)
    ribs.add((0, 0, f + 0.34), (0, 0, f + 0.75), 0.19, 18)
    ribs.add((0, 0, f + 0.7), (0, 0, f + 1.11), 0.077, 12)
    ribs.finish("Radial spars and feed horn", steel, rotator)
    web.finish("Cross braces", rig, rotator)
    rim.finish(
        "Polished reflector lip", emission("Edge light", moon, 0.84 * power), rotator
    )
    status = emission("Feed carrier", signal, power * 2)
    if idx == 3:
        pulse(status, 0.16, power * 5)
    block("Feed tip", (0, 0, f + 1.11), (0.15, 0.15, 0.19), status, rotator)
    # Control hut and service gantry
    block("Field laboratory", (3.6, 0.25, 0.78), (3.35, 1.9, 1.56), rig, pos)
    block("Aluminium awning", (3.6, 0.25, 1.59), (3.63, 2.13, 0.16), alloy, pos)
    for i in range(6):
        block(
            "Lit windows",
            (2.33 + 0.28 * i, -0.726, 0.92),
            (0.22, 0.046, 0.38),
            light,
            pos,
        )
    block("Hatch", (4.65, -0.724, 0.64), (0.68, 0.052, 1.23), dark, pos)
    block("Entrance light", (4.65, -0.766, 1.33), (0.69, 0.04, 0.055), light, pos)
    poles = Tubes()
    for x, z in [(5.07, 3.74), (2.48, 2.34), (3.7, 2.56), (-3.7, 3.16)]:
        poles.add((x, 0.15, 0.12), (x, 0.15, z), 0.032)
        poles.add((x - 0.18, 0.15, z - 0.24), (x + 0.18, 0.15, z - 0.24), 0.02)
        block("Mast lamp", (x, 0.15, z), (0.08, 0.08, 0.1), light, pos)
    poles.finish("Yagi aerials", rig, pos)
    cables = Tubes()
    for x, y in [(-3.7, 2.48), (5.07, 11.9)]:
        for a in [0, 0.13]:
            cables.path(
                [
                    (
                        x + (y - x) * i / 24,
                        0.32,
                        (3.16 if x < 0 else 3.74)
                        - a
                        - (0.92 if x < 0 else 1.1) * sin(pi * i / 24)
                        - (0.9 if x < 0 else 1.2) * i / 24,
                    )
                    for i in range(25)
                ],
                0.012,
            )
    cables.finish("Overhead lines", dark, pos)


def console():
    # Local engineering units, x across, z up, negative y towards the operator.
    block("Receiver body", (0, 0.24, 0), (13, 0.58, 5.8), rig)
    block("Black enamel panel", (0, -0.072, 0), (12.94, 0.066, 5.68), steel)
    block("Scope bezel", (0, -0.157, 0), (6.8, 0.136, 3.54), alloy)
    block("Scope recess", (0, -0.224, 0), (6.68, 0.061, 3.43), dark)
    grid = Tubes()
    width, height = 1216, 592
    x = np.arange(width, dtype=np.float32)[None, :] / width - 0.5
    z = np.arange(height, dtype=np.float32)[:, None] / height - 0.5
    coating = (
        0.07 + 0.115 * np.exp(-7 * (x * x + z * z)) + 0.01 * np.sin(2 * pi * 155 * z)
    )
    tex = space * 0.62 + coating[:, :, None] * (
        moon * 0.63 + np.array([0.0, 0.21, 0.08], np.float32)
    )
    glow = (
        tex
        + signal
        * (
            0.079 * np.exp(-7 * z * z)
            + 0.22 * np.exp(-7 * x * x - 32 * z * z)
            + 0.11 * np.exp(-abs(z) * 53)
        )[:, :, None]
    )
    plate("Oscilloscope glass", tex, 6.33, 3.12, -0.273, glow=glow)
    for i in range(-14, 15):
        grid.add((i * 0.213, -0.281, -1.04), (i * 0.213, -0.281, 1.04), 0.004, 4)
    for j in range(-5, 6):
        grid.add((-2.99, -0.281, j * 0.208), (2.99, -0.281, j * 0.208), 0.005, 4)
    grid.finish("Frequency graticule", emission("Trace grid", moon * 0.36))
    label("D S N     /     R X    -    0 7", (-2.07, -0.303, 1.277), 0.172, ink)
    label("1420.405  MHz", (2.21, -0.303, 1.277), 0.209, ink)
    label("T +  0 3   :   1 7   :   4 2", (-2.17, -0.303, -1.29), 0.14, ink)
    label("C A R R I E R    L O C K", (2.01, -0.303, -1.29), 0.14, light)
    status = emission("Carrier lock indicator", signal)
    pulse(status, 0.06, power * 3)
    block("Lock", (0.83, -0.319, -1.28), (0.106, 0.032, 0.106), status)
    # Intrinsic curve of the received waveform, keyed amplitude and expansion.
    rng = random.Random(23)
    points = []
    for n in range(681):
        x = (n / 680 - 0.5) * 5.98
        env = exp(-2.7 * x * x) + 0.32 * exp(-8 * (abs(x) - 1.34) ** 2)
        a = (
            env * (0.72 * sin(x * 51) + 0.19 * sin(34 * x) + 0.16 * sin(x * 97))
            + 0.015 * sin(x * 26)
            + rng.uniform(-0.021, 0.021)
        )
        points.append((x, -0.328, a))
    envs = [(0, 0.035)]
    for t in PULSES:
        envs.extend(
            [(t - 0.025, 0.07), (t, 0.96), (t + 0.045, 0.47), (t + 0.088, 0.11)]
        )
    envs.append((1, 0.29))
    for dy, r, c in [
        (0, 0.018, light),
        (0.017, 0.038, emission("Signal persistence", signal * 0.69)),
    ]:
        wave = Tubes()
        wave.path([(x, y + dy, z) for x, y, z in points], r, 5)
        trace = wave.finish("Incoming transmission", c)
        for t, v in envs:
            key(trace, "scale", (1, 1, v), t)
    scope = Tubes()
    scope.add((-2.99, -0.321, 0), (2.99, -0.321, 0), 0.006, 5)
    scope.finish("Trace baseline", light)
    glow = emission("Dial edge", moon * 0.52)
    for sign in [-1, 1]:
        x = sign * 4.13
        block("Control strip", (x, -0.16, 0), (1.2, 0.13, 4.86), rig)
        for i in range(3):
            z = 1.29 - 1.26 * i
            scale = Tubes()
            knob = Tubes()
            edge = Tubes()
            for j in range(31):
                t = -2.48 + 4.96 * j / 30
                r = 0.53 if j % 5 == 0 else 0.492
                scale.add(
                    (x + 0.447 * sin(t), -0.239, z + 0.447 * cos(t)),
                    (x + r * sin(t), -0.239, z + r * cos(t)),
                    0.009,
                    4,
                )
            scale.finish("Graduations", ink)
            knob.add((x, -0.235, z), (x, -0.535, z), 0.395, 40, 0.364)
            knob.finish("Machined dial", alloy)
            edge.add((x, -0.54, z), (x, -0.586, z), 0.319, 40)
            edge.finish("Knob face", dark)
            tick = Tubes()
            a = sign * (i * 0.81 - 0.92)
            tick.add(
                (x + 0.16 * sin(a), -0.594, z + 0.16 * cos(a)),
                (x + 0.313 * sin(a), -0.594, z + 0.313 * cos(a)),
                0.017,
            )
            tick.finish("Index mark", light)
        for i in range(11):
            block(
                "Stack",
                (sign * 5.13, -0.24, 1.24 - i * 0.243),
                (0.42, 0.15, 0.088),
                status if i < 3 else light if i < 7 else glow,
            )
        for j in [-1, 1]:
            a = Tubes()
            a.add(
                (sign * 3.282, -0.225, j * 1.653),
                (sign * 3.282, -0.282, j * 1.653),
                0.037,
                8,
            )
            a.finish("Bezel hardware", steel)
    for i in range(-14, 15):
        block(
            "Meter",
            (i * 0.207, -0.224, -2.04),
            (0.16, 0.24, 0.142),
            light if i < 6 else status,
        )
        block("Vent", (i * 0.217, -0.16, 2.08), (0.09, 0.15, 0.303), dark)


def camera():
    global D, center, eye_z, depth, focal
    focal = spec["lens"]
    depth = 430
    cam.data.lens = focal
    cam.data.sensor_width = 36
    cam.data.clip_start = 0.01
    cam.data.clip_end = 850
    width = [26.2, 11.35, 21.6, 33.7][idx]
    D = width * focal / 36
    center = Vector(
        [(4.22, 0, 4.61), (0, -0.25, 0), (0.36, 0, 5.31), (5.85, 0, 5.5)][idx]
    )
    eye_z = [1.8, 0.82, 3.19, 1.58][idx]
    mode = spec["move"]
    sign = 1 if spec["angle"] >= 0 else -1
    for step in range(13):
        t = step / 12
        u = (0.32 * t + 0.68 * t * t * (3 - 2 * t)) if mode != "static" else 0.45
        truck = 0
        if mode == "track":
            truck = (u - 0.5) * width * (0.168 if idx == 1 else 0.18) * sign
        elif mode == "dolly":
            truck = (u - 0.5) * width * 0.035 * sign
        a = spec["angle"]
        if mode == "orbit":
            a = a * (1.35 * u - 0.35)
        else:
            a *= 0.26
        if idx == 1:
            a = min(12, max(-12, a))
        if idx == 2:
            a = max(-21, min(21, a))
        if idx != 2:
            a = max(-12, min(12, a))
        pull = (0.245 if idx == 1 else 0.17) if mode == "dolly" or idx == 1 else 0.045
        distance = D * (1 + (0.5 - u) * pull)
        if idx == 3:
            distance = D * (1 + (u - 0.5) * pull)
        pos = center + Vector(
            (distance * sin(radians(a)) + truck, -distance * cos(radians(a)), 0)
        )
        pos.z = eye_z + (u - 0.5) * width * (0.016 if idx == 1 else 0.035)
        look = center + Vector((truck * 0.57, 0, (u - 0.5) * width * 0.012))
        key(cam, "location", pos, t)
        key(cam, "rotation_euler", (look - pos).to_track_quat("-Z", "Y").to_euler(), t)
    # Real camera gates retained in viewport and renders. Safe picture width 2.39:1.
    gate = 36 / focal
    black = emission("Gate | velvet", "#000000")
    for sign in [-1, 1]:
        block(
            "Scope matte",
            (0, sign * gate * (0.5 / 2.39 + 0.052), -1),
            (gate * 1.1, gate * 0.104, 0.0001),
            black,
            cam,
        )
    if idx == 3:
        title = spec.get("title") or "LAST SIGNAL"
        m = emission("Title | winter white", "#F8F6EE")
        stroke = material_strength(m)
        display = " ".join(title.upper())
        title_size = min(0.046, 0.39 / max(1, len(display) * 0.51))
        ob = label(
            display,
            (0.194 * gate * 2, -0.027 * gate * 2, -2),
            title_size * gate * 2,
            m,
            cam,
            True,
        )
        for t, v in [(0, 0), (0.52, 0.22), (0.74, 1), (0.96, 1), (1, 0.9)]:
            key(stroke, "default_value", v, t)
        for t, v in [(0, 0), (0.51, 0), (0.52, 0.96), (1, 1)]:
            key(ob, "scale", (v,) * 3, t)


def make_set():
    global moon, signal, space, power, rig, steel, dark, rock, alloy, light, ink
    moon = rgb(spec["key"])
    signal = rgb(spec["rim"])
    space = rgb(spec["backdrop"])
    power = spec["power"]
    rig = emission("Cold steel", moon * 0.26, power, True)
    steel = emission("Graphite", moon * 0.19, power, True)
    dark = emission("Deep shadow", "#060912")
    rock = emission("Basalt", moon * 0.13, 1, True)
    alloy = emission("Silver edge", moon * 0.52, power, True)
    light = emission("Warm practical", signal, power * 1.65)
    ink = emission("Ice white", moon * 1.05, power)
    camera()
    if idx == 1:
        console()
    else:
        night_sky()
        mountains()
        landscape()
        station()


setup(master, sum(lengths))
seq = master.sequence_editor_create()
offset = 1
cuts = []
for idx, (spec, length) in enumerate(zip(job["shots"], lengths, strict=True)):
    name = ["Listening post", "Carrier lock", "Acquisition", "Reply"][idx]
    scene = bpy.data.scenes.new(f"{idx + 1:02} • {name}")
    cuts.append(scene)
    bpy.context.window.scene = scene
    setup(scene, length)
    cam = link(name + " | camera", bpy.data.cameras.new(name))
    scene.camera = cam
    scene["Direction"] = spec.get("beat", "")
    make_set()
    scene.frame_set(1)
    seq.strips.new_scene(name, scene, 1, offset)
    master.timeline_markers.new(name, frame=offset)
    offset += length

bpy.context.window.scene = master
master.frame_set(1 + lengths[0] // 2)
wav = folder / "First-Light.wav"
packed = False
if wav.exists():
    snd = seq.strips.new_sound("Last Signal | Original score", str(wav), 2, 1)
    bpy.ops.file.pack_all()
    snd.sound.filepath = "//First-Light.wav"
    packed = snd.sound.packed_file is not None
for area in bpy.context.screen.areas:
    if area.type == "VIEW_3D":
        area.type = "SEQUENCE_EDITOR"
        area.spaces.active.view_type = "SEQUENCER_PREVIEW"
        area.spaces.active.show_region_ui = False
bpy.context.workspace.name = "Film edit"
master.render.filepath = "//last-signal-"
(folder / "validation.json").write_text(
    json.dumps(
        {
            "backend": backend,
            "projection": [],
            "lengths": lengths,
            "packed_audio": packed,
        }
    )
)
bpy.ops.wm.save_as_mainfile(
    filepath=str(folder / "First-Light.blend"), check_existing=False
)
for render in job["renders"]:
    sc = cuts[render["index"]]
    bpy.context.window.scene = sc
    sc.render.resolution_x = render["width"]
    sc.render.resolution_y = render["width"] * 9 // 16
    sc.cycles.samples = render["samples"]
    for frame in render["frames"]:
        dst = Path(render["directory"]) / f"{frame:04d}.png"
        if dst.exists():
            continue
        sc.frame_set(frame)
        sc.render.filepath = str(dst.with_suffix(".tmp.png"))
        bpy.ops.render.render(write_still=True, scene=sc.name)
        dst.with_suffix(".tmp.png").replace(dst)
        print("FRAME", render["index"] + 1, frame, flush=True)
