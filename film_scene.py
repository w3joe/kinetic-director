"""Kinetic's multi-scene 3D film stage. Run inside Blender on the render node.

Every shot starts from its own validated direction. Sets, skies and geometry are
shared by design, with motion and editability local to the shot. Flat-shaded,
baked colour keys keep even the wide landscapes inexpensive to render.
"""

import json
import os
import sys
from functools import lru_cache
from itertools import pairwise
from math import cos, exp, pi, radians, sin, tau
from pathlib import Path
from random import Random

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cast_scene
import cinema_scene
import film_looks
import world_scene

job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
folder = Path(job["folder"])
lengths = job["lengths"]
style = job.get("style", "original")
natural = style == "natural"
bpy.ops.wm.read_factory_settings(use_empty=True)
master = bpy.context.scene
master.name = "00 • Film edit"
bpy.context.preferences.filepaths.save_version = 0
backend = os.getenv("KINETIC_DEVICE", "CUDA")
if backend != "CPU":
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        for d in prefs.devices:
            d.use = d.type == backend
        if not any(d.use for d in prefs.devices):
            backend = "CPU"
    except TypeError:
        backend = "CPU"
print("Kinetic device", backend, flush=True)


def setup(sc, frames):
    sc.frame_start = 1
    sc.frame_end = frames
    r = sc.render
    r.fps = 24
    r.resolution_x = 1920
    r.resolution_y = 1080
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.compression = 4
    r.engine = "CYCLES"
    sc.cycles.device = "CPU" if backend == "CPU" else "GPU"
    sc.cycles.max_bounces = 0
    sc.cycles.transparent_max_bounces = 6
    sc.cycles.samples = 8
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = False
    sc.cycles.use_animated_seed = False
    sc.world = bpy.data.worlds.new("Atmosphere")
    sc.world.color = (0.002, 0.004, 0.01)
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    if natural:
        sc.cycles.samples = 24
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
        sc.cycles.max_bounces = 3
        sc.cycles.diffuse_bounces = 2
        sc.cycles.glossy_bounces = 2
        sc.cycles.sample_clamp_indirect = 5
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
        sc.view_settings.exposure = 0.4


def frame(t):
    return 1 + round(t * (length - 1))


def key(ob, prop, value, t):
    setattr(ob, prop, value)
    ob.keyframe_insert(data_path=prop, frame=frame(t))


def link(name, data=None, loc=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    if natural and name in {"Bloom", "Sky", "2.39:1", "Title"}:
        ob.visible_shadow = False
        ob.visible_diffuse = False
        ob.visible_glossy = name == "Sky"
    ob.parent = parent
    ob.location = loc
    return ob


@lru_cache(maxsize=4096)
def rgb(c):
    if isinstance(c, str):
        return np.array(tuple(bytes.fromhex(c[1:])), dtype=np.float32) / 255
    return np.asarray(c, dtype=np.float32)


def mix(a, b, t):
    return a + (b - a) * t


def material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.cycles.emission_sampling = "NONE"
    tree = m.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.location = (-220, 0)
    tree.links.new(emit.outputs[0], out.inputs[0])
    return m, emit


def mesh(name, vs, fs, m):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vs, [], fs)
    data.update()
    data.materials.append(m)
    return data


def texture(name, pixels):
    pixels = film_looks.texture(style, name, pixels)
    h, w = pixels.shape[:2]
    image = bpy.data.images.new(name, width=w, height=h, alpha=False)
    rgba = np.empty((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(pixels, 0, 1)
    rgba[:, :, 3] = 1
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def card(name, m):
    data = mesh(
        name,
        [(-0.5, 0, -0.5), (0.5, 0, -0.5), (0.5, 0, 0.5), (-0.5, 0, 0.5)],
        [(0, 1, 2, 3)],
        m,
    )
    uv = data.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    return data


def image_card(name, image, additive=False):
    m, e = material(name)
    t = m.node_tree
    if natural:
        e.inputs[1].default_value = 2.5 if not additive else 1.65
    tex = t.nodes.new("ShaderNodeTexImage")
    tex.location = (-540, 40)
    tex.image = image
    t.links.new(tex.outputs[0], e.inputs[0])
    if additive:
        tr = t.nodes.new("ShaderNodeBsdfTransparent")
        tr.location = (-220, -210)
        blend = t.nodes.new("ShaderNodeAddShader")
        blend.location = (0, 0)
        t.links.new(tr.outputs[0], blend.inputs[0])
        t.links.new(e.outputs[0], blend.inputs[1])
        out = t.nodes.get("Material Output")
        out.location = (200, 0)
        t.links.new(blend.outputs[0], out.inputs[0])
    return card(name, m)


@lru_cache(maxsize=48)
def glow_data(color):
    u = np.arange(193, dtype=np.float32) / 192 - 0.5
    d = np.sqrt(u[:, None] ** 2 + u[None, :] ** 2)
    falloff = np.maximum(0, np.exp(-d * 11) + 0.55 * np.exp(-d * 35) - 0.005)
    return image_card(
        "Optical bloom", texture("Halo", falloff[:, :, None] * rgb(color)), True
    )


def glow(parent, pos, r, color, anamorphic=1):
    ob = link("Bloom", glow_data(tuple(color)), pos, parent)
    ob.scale = (2 * r * anamorphic, 1, 2 * r)
    return ob


def print_on_lens(body):
    m, e = material("Title ink")
    e.inputs[0].default_value = (
        (1, 1, 1, 1) if style == "noir" else (0.98, 0.93, 0.85, 1)
    )
    a = e.inputs[1]
    data = bpy.data.curves.new("Caption", "FONT")
    data.body = " ".join(body.upper())
    data.align_x = data.align_y = "CENTER"
    data.size = min(0.038, 0.61 / (max(1, len(data.body)) * 0.55)) * gate * 1.35
    data.materials.append(m)
    ob = link(
        "Title",
        data,
        (
            0.051 * gate * 1.35 if subject == "beacon" else 0,
            -0.153 * gate * 1.35,
            -1.35,
        ),
        cam,
    )
    if natural:
        # A narrow shadow keeps lettering readable over moving sun glitter.
        shadow = data.copy()
        shadow.materials[0] = MATTE[0]
        pad = data.size * 0.032
        shadow.offset = pad * 0.52
        link("Title", shadow, (pad, -pad, -0.00023), ob)
    for t, v in [(0, 0), (0.11, 0), (0.18, 0.99), (0.83, 1), (1, 1.025)]:
        key(ob, "scale", (v,) * 3, t)
    for t, v in [(0, 0.2), (0.3, 1), (0.9, 1), (1, 0.85)]:
        key(a, "default_value", v * (2.1 if natural else 1), t)


def surface_material():
    m, e = material("Paint | baked sky and bounce")
    attr = m.node_tree.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "Paint"
    attr.location = (-480, 0)
    m.node_tree.links.new(attr.outputs[0], e.inputs[0])
    return m


def physical_surface(name, roughness, metal=0.0, waves=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if waves:
        shader.inputs["Base Color"].default_value = (0.009, 0.064, 0.092, 1)
        shader.inputs["IOR"].default_value = 1.333
        coords = tree.nodes.new("ShaderNodeTexCoord")
        coords.location = (-1100, 0)
        stretch = tree.nodes.new("ShaderNodeVectorMath")
        stretch.location = (-880, 0)
        stretch.operation = "MULTIPLY"
        stretch.inputs[1].default_value = (0.91, 5.2, 1)
        tex = tree.nodes.new("ShaderNodeTexNoise")
        tex.location = (-650, 0)
        tex.inputs["Scale"].default_value = 1.15
        tex.inputs["Detail"].default_value = 2.8
        bump = tree.nodes.new("ShaderNodeBump")
        bump.location = (-365, -85)
        bump.inputs["Strength"].default_value = 0.46
        bump.inputs["Distance"].default_value = 0.043
        tree.links.new(coords.outputs["Object"], stretch.inputs[0])
        tree.links.new(stretch.outputs[0], tex.inputs["Vector"])
        tree.links.new(tex.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    else:
        attr = tree.nodes.new("ShaderNodeVertexColor")
        attr.layer_name = "Paint"
        attr.location = (-400, 100)
        tree.links.new(attr.outputs[0], shader.inputs["Base Color"])
    return mat


def daylight():
    # Global key and fill are fixed in world space, so camera travel and
    # moving subjects cast and receive consistent light throughout a take.
    light, strength, ambient, elevation = {
        "dawn": ("#FFD29F", 5.1, 0.53, 0.46),
        "day": ("#FFF1D5", 5.4, 0.65, 0.94),
        "dusk": ("#FFA562", 5.9, 0.38, 0.36),
        "night": ("#9BC8FF", 2.8, 0.19, 0.55),
    }[hour]
    if place == "space":
        ambient = 0.09
    if place == "studio":
        ambient = 0.38
    scene.world.color = tuple(ambient * mix(rgb("#688AC8"), key_light, 0.34))
    for name, tint, energy, source, angle in [
        (
            "Low sun" if hour != "night" else "Moonlight",
            rgb(light),
            strength,
            (0.33, 1, elevation),
            2.7,
        ),
        (
            "Skylight",
            mix(rgb("#BBD4FF"), key_light, 0.32),
            ambient * 3.2,
            (-0.68, -1, 0.85),
            24,
        ),
    ]:
        data = bpy.data.lights.new(name, "SUN")
        data.energy = energy * power**0.48
        data.color = tint
        data.angle = radians(angle)
        ob = link(name, data)
        ob.rotation_euler = (-Vector(source)).to_track_quat("-Z", "Y").to_euler()


if natural:
    TERRAIN = physical_surface("Mineral and timber", 0.78)
    ENAMEL = physical_surface("Satin enamel", 0.25, 0.28)
    SURF = physical_surface("Tidal water", 0.076, 0.12, True)

PAINT = surface_material()
MATTE = material("Scope matte")
MATTE[1].inputs[0].default_value = (0, 0, 0, 1)
GATE = card("2.39:1 matte", MATTE[0])


class Geo:
    """Rigid set or moving assembly. Per-face colour is stored on its mesh."""

    def __init__(self):
        self.v = []
        self.f = []
        self.colors = []
        self.shade = []
        self.smooth = []

    def add(self, vertices, faces, c, shade=1):
        i = len(self.v)
        self.v.extend(vertices)
        self.f.extend(tuple(i + j for j in f) for f in faces)
        self.colors.extend([c] * len(faces))
        self.shade.extend([shade] * len(faces))

    def face(self, vs, c, shade=0):
        self.add(vs, [tuple(range(len(vs)))], c, shade)

    def box(self, pos, size, c, shade=1):
        x, y, z = pos
        w, d, h = size
        vs = [
            (x + i * w / 2, y + j * d / 2, z + k * h / 2)
            for k in (-1, 1)
            for j in (-1, 1)
            for i in (-1, 1)
        ]
        self.add(
            vs,
            [
                (0, 2, 3, 1),
                (4, 5, 7, 6),
                (0, 1, 5, 4),
                (1, 3, 7, 5),
                (3, 2, 6, 7),
                (2, 0, 4, 6),
            ],
            c,
            shade,
        )

    def tube(self, a, b, r, c, n=8, end=None, shade=1):
        a, b = Vector(a), Vector(b)
        axis = (b - a).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        vs = []
        for p, size in [(a, r), (b, r if end is None else end)]:
            vs.extend(
                tuple(p + size * (u * cos(i * tau / n) + v * sin(i * tau / n)))
                for i in range(n)
            )
        fs = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
        fs += [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
        if natural and n >= 16:
            self.smooth.extend(range(len(self.f), len(self.f) + n))
        self.add(vs, fs, c, shade)

    def pipe(self, pts, r, c, shade=1):
        for a, b in pairwise(pts):
            self.tube(a, b, r, c, 5, shade=shade)

    def sphere(self, pos, size, c, n=16, shade=1):
        x, y, z = pos
        w, d, h = size
        vs = []
        fs = []
        m = n // 2
        for j in range(m + 1):
            a = pi * j / m - pi / 2
            for i in range(n):
                b = tau * i / n
                vs.append(
                    (x + w * cos(a) * cos(b), y + d * cos(a) * sin(b), z + h * sin(a))
                )
                if j:
                    k = i + (j - 1) * n
                    l = (i + 1) % n + (j - 1) * n
                    fs.append((k, l, l + n, k + n))
        if natural:
            self.smooth.extend(range(len(self.f), len(self.f) + len(fs)))
        self.add(vs, fs, c, shade)

    def ring(self, pos, r, width, c, plane="xy", n=48, shade=0):
        x, y, z = pos
        vs = []
        for i in range(n):
            a = i * tau / n
            for q in [r - width / 2, r + width / 2]:
                dx = q * cos(a)
                dy = q * sin(a)
                vs.append((x + dx, y + dy, z) if plane == "xy" else (x + dx, y, z + dy))
        self.add(
            vs,
            [
                (i, i + 1, (i + 3) % (n * 2), (i + 2) % (n * 2))
                for i in range(0, n * 2, 2)
            ],
            c,
            shade,
        )

    def build(self, name):
        data = mesh(name, self.v, self.f, PAINT)
        normals = np.empty((len(self.f), 3), np.float32)
        data.polygons.foreach_get("normal", normals.ravel())
        # A warm grazing edge and a cool skylight separate silhouettes.
        direct = np.maximum(0, normals @ np.array([0.65, -0.26, 0.715], np.float32))
        amount = np.asarray(self.shade, np.float32)[:, None]
        colors = np.asarray(self.colors, np.float32)
        skylight = (0.4 + 0.63 * direct[:, None]) * (0.62 + key_light * 0.38)
        colors *= 1 + amount * (skylight - 1)
        colors += np.maximum(0, normals[:, 0:1]) ** 6 * amount * rim * 0.085
        if natural:
            data.materials.append(ENAMEL if name in {"Drone", "Ship"} else TERRAIN)
            ids = np.asarray(self.shade, np.float32) > 0
            data.polygons.foreach_set("material_index", ids.astype(np.int32))
            smooth = np.zeros(len(self.f), dtype=bool)
            smooth[self.smooth] = True
            data.polygons.foreach_set("use_smooth", smooth)
            colors = np.asarray(self.colors, np.float32)
            colors[~ids] *= 1.82
            colors[ids] = np.minimum(0.98, colors[ids])
        if style in ("noir", "neon", "paper"):
            colors = film_looks.paint(style, name, colors, normals)
        rgba = np.ones((len(self.f), 4), np.float32)
        rgba[:, :3] = np.maximum(0, colors) ** 2.2
        attr = data.color_attributes.new(
            name="Paint", type="FLOAT_COLOR", domain="CORNER"
        )
        counts = np.asarray([len(f) for f in self.f], dtype=np.int32)
        attr.data.foreach_set("color", np.repeat(rgba, counts, axis=0).ravel())
        data.update()
        return data


def noise(rng, w, h, p):
    grid = rng.random((h // p + 2, w // p + 2), dtype=np.float32) - 0.5
    gx, gy = np.arange(w, dtype=np.float32) / p, np.arange(h, dtype=np.float32) / p
    ix, iy = gx.astype(int), gy.astype(int)
    fx, fy = gx % 1, (gy % 1)[:, None]
    rows = grid[:, ix] * (1 - fx) + grid[:, ix + 1] * fx
    return rows[iy] * (1 - fy) + rows[iy + 1] * fy


TIMES = {
    "dawn": ("#183664", "#55A0B9", "#FFB681", "#FFE691"),
    "day": ("#0F637E", "#52BACE", "#FFF0C5", "#FFE5C7"),
    "dusk": ("#211638", "#986073", "#FF8A56", "#FFDD88"),
    "night": ("#060B1E", "#18325E", "#456B91", "#D5E6FE"),
}


@lru_cache(maxsize=48)
def backdrop(location, time):
    """Packed film plate. Use shared instances for all cuts in this biome."""
    w, h = 1344, 756
    rng = np.random.default_rng(543)
    x = np.arange(w, dtype=np.float32)[None, :] / w - 0.5
    z = (np.arange(h, dtype=np.float32)[:, None] - h * 0.5) / w
    top, mid, haze, sun = map(rgb, TIMES[time])
    if location == "space":
        top, mid, haze = map(rgb, ["#030514", "#0C0D28", "#190F23"])
    if location == "studio":
        pixels = top * 0.19 + mid * 0.62 * np.exp(-6 * (x * x + z * z))[:, :, None]
        return image_card("Cyclorama", texture("Cyclorama", pixels))
    clouds = sum(
        noise(rng, w, h, k) * f
        for k, f in [
            (128, 0.74),
            (64, 0.46),
            (32, 0.37),
            (16, 0.22),
            (8, 0.15),
            (4, 0.1),
            (2, 0.054),
        ]
    )
    high = np.clip((z + 0.068) * 3.25, 0, 1)
    field = mix(mid, top, high[:, :, None] ** 0.73)
    field = mix(field, haze, np.exp(-(((z + 0.093) * 9) ** 2))[:, :, None])
    pixels = field + clouds[:, :, None] * 0.062
    if time in ("night", "dusk") or location == "space":
        band = np.exp(-(((x - z * 1.34 + 0.09 * clouds + 0.15) / 0.135) ** 2))
        nebula = band * np.maximum(0.0, 0.36 + 0.88 * clouds) ** 1.5
        pixels += (
            nebula[:, :, None]
            * rgb("#6D789B")
            * (0.3 if time == "dusk" and location != "space" else 0.94)
        )
        for n, spread, power in [(5100, 1, 0.55), (650, 2, 0.78), (52, 3, 1.3)]:
            px = rng.integers(4, w - 4, n)
            py = rng.integers(4, h - 4, n)
            amount = (0.3 + 0.6 * rng.random(n)) * power
            if location != "space":
                amount *= np.clip((py / h - 0.42) * 4, 0, 1)
            for i in range(-spread, spread + 1):
                for j in range(-spread, spread + 1):
                    gain = exp(-(i * i + j * j) / (0.39 * spread)) + 0.04 * exp(
                        -(i * i + j * j) / spread**2
                    )
                    pixels[py + j, px + i] += gain * amount[:, None] * rgb("#DFEDFF")
    if location != "space":
        zz = 0.063 if time != "day" else 0.12
        d = np.sqrt((x - 0.212) ** 2 + (z - zz) ** 2)
        r = 0.036 if time == "night" else 0.055
        if natural:
            r *= 0.52
        pixels += sun * (np.exp(-d * 7) * 0.4 + np.exp(-d * 25) * 0.48)[:, :, None]
        pixels = np.where(
            (d < r)[:, :, None], sun * (1.03 + clouds * 0.13)[:, :, None], pixels
        )
        if time != "night":
            streaks = sum(
                noise(rng, w, h, k) * f for k, f in [(32, 0.63), (8, 0.25), (3, 0.09)]
            )
            stretch = (
                np.clip(
                    (np.arange(h)[:, None] * 2.6 + clouds * 26).astype(int), 0, 4 * h
                )
                % h
            )
            wisps = streaks[stretch, np.arange(w)]
            layers = np.maximum(
                0,
                0.20
                + np.sin((z + 0.012 * clouds) * 51) * 0.22
                + clouds * 0.38
                + wisps * 0.27,
            )
            pixels = mix(
                pixels,
                0.73 * haze + 0.36 * sun,
                np.clip(layers * 0.95, 0, 0.64)[:, :, None],
            )
    return image_card("Sky | " + location, texture("Weather | " + time, pixels))


def sky():
    sky = link("Sky", backdrop(place, hour), parent=cam)
    sky.rotation_euler.x = -pi / 2
    d = 750
    sky.scale = (d * gate * 1.10, 1, d * gate * 1.10 * 9 / 16)
    drift = 0 if move == "static" else -0.025 * gate * d * direction
    key(sky, "location", (-drift * 0.5, 0, -d), 0)
    key(sky, "location", (drift * 0.5, 0, -d), 1)
    # Keep the full 16:9 gate consistent between background CUDA renders
    # and project playback. Legacy boards keep their in-camera matte.
    if spec.get("cinema"):
        return
    for side in [-1, 1]:
        ob = link("2.39:1", (GATE), (0, side * gate * (0.5 / 2.39 + 0.052), -1), cam)
        ob.rotation_euler.x = -pi / 2
        ob.scale = (gate * 1.1, 1, gate * 0.104)


def pine(g, x, y, z, h, c, rng):
    g.tube((x, y, z), (x, y, z + h * 0.85), h * 0.024, c * 0.62, 5, 0.01)
    for i in range(3):
        zz = 0.18 + i * 0.214
        w = h * (0.19 - 0.035 * i)
        vs = [(x, y, z + h * (0.65 + 0.177 * i))]
        for j in range(9):
            t = j * tau / 9 + 0.3 * i
            vs.append(
                (
                    x + w * sin(t),
                    y + w * cos(t),
                    z + h * (zz + rng.uniform(-0.07, 0.05)),
                )
            )
        g.add(
            vs,
            [(0, 1 + (j + 1) % 9, 1 + j) for j in range(9)],
            c * (0.86 + 0.09 * i),
            0.84,
        )


def hills(g, rng):
    # Five depth layers built from triangulated ridges; the peaks are actual meshes.
    colors = {
        "forest": ("#062523", "#407D71"),
        "mountains": ("#1C2F4B", "#8DADBE"),
        "coast": ("#182A40", "#548CA1"),
        "city": ("#171934", "#806D9F"),
        "desert": ("#672E27", "#F99855"),
    }
    dark, horizon = map(rgb, colors[place])
    if hour == "night":
        horizon = horizon * 0.48 + key_light * 0.18
    for n, depth in enumerate([100, 74, 53, 37, 23]):
        t = n / 4
        c = mix(horizon, dark, t * 0.90) * exposure
        npoints = 170
        y = depth
        vs = []
        fs = []
        amplitude = 1.28 if place == "mountains" else 0.67
        for j in range(npoints):
            x = (j / npoints - 0.5) * (depth * 3.4 + 65)
            u = x / (depth + 22)
            ridge = (
                0.065
                + 0.036 * sin(u * 21 + n * 3)
                + 0.024 * sin(u * 44 + n * 7)
                + 0.011 * sin(u * 98 + n)
                + rng.uniform(-0.01, 0.01)
            )
            hh = (depth + 14) * (ridge + 0.021 * (1 - t)) * amplitude
            if place == "desert":
                hh = (depth + 5) * (0.028 + 0.12 * max(0, abs(sin(u * 10 + n)) - 0.38))
            if place == "coast":
                hh = hh * 0.90 - 6.3 * exp(-(((u - 0.09) / 0.29) ** 2))
            if place == "mountains":
                hh += (depth + 10) * 0.079 * exp(-(((u + 0.18) / 0.15) ** 2))
            if place == "forest":
                hh += 3
            vs.extend(
                [
                    (x, y, hh),
                    (x + depth * 0.018, y - depth * 0.04, hh - depth * 0.019),
                    (x - depth * 0.022, y - depth * 0.095, hh - depth * 0.067),
                    (x, y - 0.17 * depth, -5),
                ]
            )
            if j:
                a = 4 * j
                for k in range(3):
                    b = a + k
                    fs.extend([(b - 4, b - 3, b), (b, b - 3, b + 1)])
        for f in fs:
            height = sum(vs[i][2] for i in f) / 3
            snow = place == "mountains" and height > (depth + 9) * 0.115 + rng.uniform(
                -1, 0.85
            )
            tint = (key_light * 0.32 + rgb("#DFF0FF") * 0.47) * exposure if snow else c
            g.face(
                [vs[i] for i in f],
                tint * rng.uniform(0.87, 1.12),
                0.68 if snow else 0.42,
            )


def water(g, rng):
    deep = rgb("#0D3255" if hour == "night" else "#124764") * exposure
    horizon = (rgb("#297F97") * 0.67 + key_light * 0.13) * exposure

    if natural:
        return

    # Long strips of water catch more sky near the horizon.
    def sea(y):
        return mix(deep, horizon, max(0, min(1, (y + 12) / 88)))

    for y in range(-80, 160, 2):
        g.face(
            [
                (-180, y, -0.13),
                (180, y, -0.13),
                (180, y + 2, -0.13),
                (-180, y + 2, -0.13),
            ],
            sea(y),
        )
    for _ in range(1270):
        x = rng.uniform(-44, 44)
        y = rng.uniform(-14, 83)
        w = rng.uniform(0.07, 1.1) * (0.85 + y * 0.015)
        z = rng.uniform(-0.115, -0.025)
        reflection = exp(-(((x - 0.202 * (y + 25)) / (3 + 0.055 * y)) ** 2))
        c = mix(sea(y) * rng.uniform(0.55, 1.88), rim * 1.54, reflection * rng.random())
        g.face(
            [
                (x - w, y, z),
                (x + w, y, z),
                (x + w * 0.43, y + 0.11, z),
                (x - 0.84 * w, y + 0.13, z),
            ],
            c,
        )


def boulders(g, rng, c, count=120):
    for _ in range(count):
        x = rng.uniform(-27, 27)
        y = rng.uniform(-11, 22)
        r = rng.uniform(0.1, 1)
        if abs(x) < 4:
            r *= 0.22
        g.tube(
            (x, y, -0.35),
            (x + r * 0.22, y, 0.46 * r),
            r,
            c * rng.uniform(0.65, 1.2),
            6,
            0.5 * r,
        )


def skyline(g, rng):
    for layer, y in enumerate([54, 34, 19, 10]):
        step = 3.25 - layer * 0.41
        start = (layer % 2) * 1.4
        for j in range(-19, 20):
            x = start + step * j
            top = rng.uniform(0.15, 1) * (8 - 0.95 * layer) + 2
            if abs(x) > 5:
                top += rng.uniform(1.3, 6.7)
            else:
                top *= 0.53
            w = step * rng.uniform(0.52, 0.97)
            d = rng.uniform(1.12, 2.5)
            c = mix(
                base_shadow * 0.77, key_light * 0.55, (3.3 - layer) / 4.3
            ) * rng.uniform(0.68, 1.14)
            g.box((x, y, top * 0.5), (w, d, top), c)
            g.box((x, y, top + 0.19), (w * 0.7, d * 0.84, 0.38), c * 0.8)
            g.box((x, y, top + 0.43), (w * 0.5, d * 0.65, 0.11), c * 1.15)
            window = rng.choice([rim, key_light, rgb("#FFE8B5")])
            face = y - d / 2 - 0.012
            if j % 3 == 0:
                g.box((x, y, top + 1), (0.037, 0.037, 1.55), c, 0.3)
                g.box((x, y, top + 1.8), (0.091, 0.091, 0.086), rim * 1.32, 0)
                g.face(
                    [
                        (x - w * 0.34, face, 0.4),
                        (x - w * 0.30, face, 0.4),
                        (x - w * 0.30, face, top),
                        (x - w * 0.34, face, top),
                    ],
                    window * 0.88,
                )
            for row in range(int(top / 0.51)):
                if rng.random() < 0.56:
                    continue
                z = 0.3 + row * 0.51
                for col in range(4):
                    if rng.random() < 0.43:
                        continue
                    dx = x - w * 0.42 + col * w * 0.22
                    g.face(
                        [
                            (dx, face, z),
                            (dx + w * 0.133, face, z),
                            (dx + w * 0.133, face, z + 0.112),
                            (dx, face, z + 0.112),
                        ],
                        window * rng.uniform(0.46, 1.22),
                    )
    # A bridge and suspended power cables read cleanly against the high-rises.
    g.box((0, 5, 1.14), (52, 1.6, 0.39), base_shadow)
    g.box((0, 4.17, 1.22), (52, 0.045, 0.055), rim * 1.23, 0)
    for x in [-18, -6, 6, 18]:
        g.box((x, 5, 3), (0.46, 1, 6.3), base_shadow)
        g.box((x, 5, 6.18), (0.5, 1, 0.06), rim * 1.35, 0)
        pts = []
        for j in range(21):
            z = 6.11 - 3.91 * sin(j * pi / 20)
            pts.append((x + 12 * j / 20, 4.49, z))
            if j % 2 == 1:
                g.tube((pts[-1][0], 4.49, 1.23), pts[-1], 0.021, base_shadow, 4)
        g.pipe(pts, 0.046, base_shadow)


def dunes(g, rng):
    c = mix(rgb("#BF5A34"), rim, 0.38) * exposure
    for n, y in enumerate([18, 12, 7, 2, -3, -8, -13]):
        vs = []
        fs = []
        for j in range(111):
            x = (j - 55) * 0.56
            h = 0.48 + 0.72 * sin(0.28 * x + 1.33 * n) + 0.32 * sin(0.51 * x + n * 0.3)
            if abs(x) < 4 and y <= 2:
                h *= 0.21
            vs.extend([(x, y, h), (x + 1.9, y - 6, h - 1), (x + 2, y - 7, -3)])
            if j:
                i = 3 * j
                fs.extend(
                    [
                        (i - 3, i - 2, i),
                        (i, i - 2, i + 1),
                        (i - 2, i - 1, i + 1),
                        (i + 1, i - 1, i + 2),
                    ]
                )
        g.add(vs, fs, c * (1.15 - 0.09 * n), 0.75)
    for x, y, h in [(-13, 10, 8.2), (-9, 10, 5), (17, 6, 7), (12, 13, 3.8)]:
        for i in range(8):
            r = 1.33 - 0.095 * i
            g.tube(
                (x, y, h * i / 8),
                (x + 0.1, y, h * (i + 1) / 8),
                r * 1.15,
                c * (0.86 + 0.04 * i),
                7,
                r,
            )


def pines(g, rng):
    for layer, (y, n) in enumerate([(21, 76), (15, 63), (9, 46), (4, 25), (-2, 14)]):
        for _ in range(n):
            x = rng.uniform(-25, 25)
            if layer >= 2 and abs(x) < 4.3:
                continue
            h = rng.uniform(4, 14)
            if abs(x) < 7:
                h *= 0.43
            tint = mix(rgb("#08202B"), key_light * 0.42, (4.8 - layer) / 6.2)
            pine(
                g,
                x,
                y + rng.uniform(-2, 2),
                0.04,
                h,
                tint * rng.uniform(0.74, 1.18),
                rng,
            )
    for x, y, h in [(-11, -2, 18), (12, -3, 19), (-8, 0, 14), (9, 1, 16)]:
        g.tube((x, y, -1), (x + 0.36, y, h), 0.37, base_shadow * 0.61, 8, 0.16)


def planet(g, pos, r, c, tilted=True):
    g.sphere(pos, (r, r, r), c, 44)
    if tilted:
        for j in range(9):
            radius = r * (1.27 + j * 0.086)
            rr = r * (0.029 if j % 3 else 0.048)
            vs = []
            fs = []
            for i in range(128):
                a = i * tau / 128
                for d in [radius - rr, radius + rr]:
                    x, y = d * cos(a), d * sin(a)
                    vs.append((pos[0] + x, pos[1] + y, pos[2] + x * 0.28 - y * 0.16))
                k = i * 2
                fs.append((k, k + 1, (k + 3) % 256, (k + 2) % 256))
            g.add(vs, fs, mix(c, rim, 0.12 * j) * (0.88 if j % 3 else 1.18), 0.27)


def world_set():
    rng = Random(421)
    g = Geo()
    if place == "studio":
        for z, r, th in [(-0.44, 4, 0.53), (-0.12, 3, 0.16), (-0.035, 2.91, 0.035)]:
            g.tube((0, 0, z - th * 0.5), (0, 0, z + th * 0.5), r, base_shadow, 72)
        for i in range(4):
            g.ring(
                (0, 0, 0.003), 2 + 0.28 * i, 0.024, key_light if i == 0 else rim * 0.78
            )
        for i in [0, 1]:
            g.ring(
                (0, 4 + i * 0.43, 3.2),
                4.14 + i * 0.25,
                0.046,
                key_light * 0.67 if i else rim,
                "xz",
                112,
            )
    elif place == "space":
        if subject != "planet":
            planet(g, (-14, 32, 8), 7.54, key_light * 0.93)
        for _ in range(108):
            x = rng.uniform(-47, 47)
            y = rng.uniform(4, 38)
            z = rng.uniform(-11, 20)
            if abs(x) < 5:
                continue
            r = rng.uniform(0.046, 0.62)
            g.sphere(
                (x, y, z),
                (r, r * 0.8, r * 1.16),
                key_light * rng.uniform(0.21, 0.44),
                6,
            )
    else:
        hills(g, rng)
        if place in ("coast", "city"):
            water(g, rng)
        else:
            g.box((0, 10, -0.43), (260, 210, 0.8), base_shadow)
            if place == "forest":
                pines(g, rng)
            elif place == "desert":
                dunes(g, rng)
            if place != "desert":
                boulders(g, rng, base_shadow * 0.87)
        if place == "city":
            skyline(g, rng)
        if place == "mountains":
            for n in range(92):
                x = rng.uniform(-24, 24)
                y = rng.uniform(4, 19)
                if abs(x) < 3:
                    continue
                pine(g, x, y, -0.1, rng.uniform(0.6, 3.4), base_shadow * 1.28, rng)
        if place == "coast":
            for x, y in [(-16, 7), (19, 15), (29, 21), (-10, 19)]:
                g.tube((x, y, -0.6), (x + 0.55, y, 0.84), 2.45, base_shadow, 8, 1.2)
    return g.build(place.title() + " | set")


def birds():
    # A small coordinated flock offsets the foreground movement.
    flock = link("Crosswind")
    g = Geo()
    for i in range(8):
        x = i * 0.51
        y = i * 0.18
        z = 0.25 * sin(i * 1.21) + i * 0.11
        g.face(
            [
                (x - 0.29, y, z + 0.1),
                (x - 0.08, y, z + 0.057),
                (x, y, z),
                (x + 0.18, y, z + 0.14),
                (x + 0.33, y, z + 0.16),
                (x, y, z - 0.062),
            ],
            base_shadow * 0.7,
        )
    link("Migrating flock", g.build("Swifts"), parent=flock)
    for t in [0, 0.5, 1]:
        key(
            flock,
            "location",
            (
                (-1.1 + t * 1.6) * width,
                14,
                center.z + width * (0.17 + 0.055 * sin(t * pi)),
            ),
            t,
        )


def drone(g):
    # An ivory gimballed courier with a copper-ribbed seed lantern.
    g.sphere((0, 0, 0.30), (1.06, 0.61, 0.41), ivory, 32)
    g.sphere((0.56, -0.11, 0.24), (0.62, 0.55, 0.27), charcoal, 24)
    g.sphere((0.77, -0.58, 0.24), (0.21, 0.075, 0.075), key_light * 1.35, 16, 0)
    g.sphere((-0.32, 0, 0.02), (0.58, 0.49, 0.23), charcoal)
    g.sphere((-0.25, 0, 0.55), (0.58, 0.40, 0.19), copper)
    for side in [-1, 1]:
        y = side * 0.49
        for i in range(5):
            g.box((-0.74 + i * 0.104, y, 0.30), (0.048, 0.055, 0.128), charcoal)
        g.tube(
            (-0.2, y * 0.68, 0.44), (-0.91, y * 2.18, 0.26), 0.13, charcoal, 8, 0.075
        )
        g.tube((-0.91, y * 2.18, 0.26), (-1.24, y * 2.18, 0.26), 0.25, copper, 24, 0.19)
        g.tube(
            (-1.24, y * 2.18, 0.26),
            (-1.34, y * 2.18, 0.26),
            0.21,
            rim * 1.47,
            24,
            0.15,
            0,
        )
        g.tube(
            (-0.98, y * 2.18, 0.26), (-0.22, y * 2.18, 0.26), 0.266, ivory, 24, 0.158
        )
        g.tube(
            (-0.3, y * 2.18, 0.26), (-0.07, y * 2.18, 0.26), 0.195, charcoal, 20, 0.05
        )
        g.box((-0.6, y * 2.18, 0.522), (0.32, 0.09, 0.04), rim, 0.1)
        g.tube((-0.35, -0.20 * side, 0.64), (-0.73, -0.31 * side, 1.0), 0.021, charcoal)
        g.sphere((-0.73, -0.31 * side, 1.0), (0.048, 0.048, 0.048), rim * 1.47, 8, 0)
        g.pipe(
            [(0.57 * side, 0, 0.13), (0.57 * side, 0, -0.5), (0.32 * side, 0, -0.99)],
            0.051,
            charcoal,
        )
    g.ring((0, -0.03, -0.48), 0.506, 0.084, copper, "xz")
    for z in [-0.97, -0.054]:
        g.tube((0, 0, z), (0, 0, z + 0.101), 0.26, charcoal, 20, 0.22)
    for i in range(3):
        g.ring((0, 0, -0.44 + i * 0.086), 0.428, 0.022, rim, "xy", 40)


def beacon(g):
    g.tube((0, 0, -0.46), (-0.46, 0, 0.72), 4.82, base_shadow, 13, 2.04)
    g.tube((0, 0, 0.72), (0, 0, 0.89), 1.51, charcoal, 24)
    for j, c in enumerate([ivory, copper, ivory, copper, ivory]):
        r = 1.044 - 0.079 * j
        g.tube(
            (0, 0, 0.89 + j * 0.944),
            (0, 0, 0.89 + (j + 1) * 0.944),
            r,
            c,
            32,
            r - 0.079,
        )
    g.tube((0, 0, 5.61), (0, 0, 5.88), 0.70, charcoal, 32, 1.19)
    g.tube((0, 0, 5.88), (0, 0, 5.99), 1.2, ivory, 32)
    for j in range(16):
        t = j * tau / 16
        x, y = cos(t), sin(t)
        g.tube(
            (1.13 * x, 1.13 * y, 5.99), (1.13 * x, 1.13 * y, 6.38), 0.019, charcoal, 5
        )
        if j % 2 == 1:
            g.tube(
                (0.72 * x, 0.72 * y, 5.99),
                (0.72 * x, 0.72 * y, 7.06),
                0.039,
                charcoal,
                6,
            )
    g.ring((0, 0, 6.38), 1.13, 0.046, charcoal)
    g.tube((0, 0, 7.02), (0, 0, 7.64), 1.02, copper, 24, 0.08)
    g.tube((0, 0, 7.61), (0, 0, 8.23), 0.034, charcoal)
    for i in range(3):
        g.box(
            (0, -1.01 + i * 0.10, 1.48 + 1.47 * i), (0.28, 0.044, 0.47), charcoal, 0.1
        )
        g.box(
            (0, -1.04 + i * 0.10, 1.48 + 1.47 * i), (0.184, 0.032, 0.33), rim * 1.14, 0
        )
    g.box((-1.77, -0.06, 1.25), (1.45, 1.32, 1.13), ivory)
    g.box((-1.77, -0.06, 1.85), (1.62, 1.52, 0.17), charcoal)
    g.box((-2.21, 0.25, 2.04), (0.24, 0.23, 0.6), copper)
    g.box((-1.75, -0.736, 1.33), (0.79, 0.023, 0.31), rim * 1.25, 0)
    rng = Random(420)
    for i in range(27):
        a = i * 2.4
        r = rng.uniform(2.2, 4.4)
        x, y = r * cos(a), r * sin(a)
        g.tube(
            (x, y, -0.42),
            (x - 0.23, y, 0.47),
            rng.uniform(0.45, 1.12),
            base_shadow * 1.6,
            6,
            0.23,
        )


def boat(g):
    for y in [-0.51, 0.51]:
        g.face(
            [(-1.57, y, 0.06), (1.44, y, 0.06), (2.05, y, 0.74), (-1.98, y, 0.74)],
            charcoal,
        )
        g.face(
            [(-1.8, y, 0.58), (1.92, y, 0.58), (1.82, y, 0.51), (-1.72, y, 0.51)],
            copper,
        )
    g.box((0, 0, 0.69), (3.92, 1.08, 0.12), ivory)
    g.box((-0.67, 0.04, 1), (0.76, 0.86, 0.62), copper)
    g.box((-0.68, -0.409, 1.059), (0.53, 0.044, 0.22), rim * 1.34, 0)
    g.tube((0, 0, 0.74), (0, 0, 5.11), 0.053, charcoal, 7, 0.025)
    for side in [-1, 1]:
        scale = 1 if side == -1 else 0.83
        for i in range(12):
            for j in range(4):

                def point(a, b, side=side, scale=scale):
                    return (
                        side * (1.74 * (1 - a) * b + 0.075),
                        -0.025 - 0.36 * sin(b * pi) * (1 - a),
                        1.06 + 3.84 * a * scale + 0.22 * b,
                    )

                g.face(
                    [
                        point(i / 12, j / 4),
                        point(i / 12, (j + 1) / 4),
                        point((i + 1) / 12, (j + 1) / 4),
                        point((i + 1) / 12, j / 4),
                    ],
                    mix(ivory, rim, 0.11 + 0.08 * side)
                    * (0.79 + 0.2 * sin(pi * j / 4)),
                    0.13,
                )
        g.tube((0, 0, 4.995), (1.9 * side, 0, 0.72), 0.014, charcoal, 5)
        for i in range(3):
            g.pipe(
                [
                    (1.51, 0, 0.055),
                    (-1, side * (0.63 + i * 0.15), 0.031),
                    (-3 - i, side * (1.3 + i * 0.28), 0.01),
                ],
                0.026,
                key_light,
                0.1,
            )


def spacecraft(g):
    g.sphere((0, 0, 0.02), (2.12, 0.63, 0.61), ivory, 24)
    g.sphere((0.8, -0.16, 0.3), (0.88, 0.57, 0.39), charcoal, 20)
    for side in [-1, 1]:
        g.face([(0.92, 0, 0), (-1.5, side * 2.4, 0.25), (-1.07, 0, 0)], copper)
        for i in range(4):
            r = 0.32 - 0.04 * i
            g.tube(
                (-1.5 - 0.14 * i, 0.74 * side, 0),
                (-1.62 - 0.14 * i, 0.74 * side, 0),
                r,
                ivory if i % 2 else rim,
                16,
                r * 1.05,
            )
    for j in range(6):
        g.box((-1.15 + j * 0.24, -0.55, 0.12), (0.116, 0.12, 0.09), key_light * 1.4, 0)


def cabin(g):
    g.box((0, 0, 1.3), (4, 3, 2.68), copper)
    g.box((0, -0.1, 0.1), (4.75, 4.6, 0.31), charcoal)
    for side in [-1, 1]:
        g.face(
            [
                (0, -1.83, 4.29),
                (0, 1.83, 4.29),
                (side * 2.39, 1.83, 2.53),
                (side * 2.39, -1.83, 2.53),
            ],
            key_light * 0.64,
        )
        g.face(
            [(0, -1.54, 4.29), (side * 2.3, -1.54, 2.49), (0, -1.54, 2.49)],
            copper * 0.7,
        )
        for i in range(3):
            for j in range(3):
                g.box(
                    ((0.78 + 0.29 * i) * side, -1.541, 1.22 + j * 0.34),
                    (0.25, 0.061, 0.31),
                    rim * 1.31,
                    0,
                )
    g.box((0, -1.54, 1.07), (0.78, 0.08, 2.02), charcoal)
    g.box((1.39, 1, 3.69), (0.53, 0.51, 1.9), base_shadow)


def imported(parent):
    path = Path(job["imports"][subject])
    old = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
    objs = [o for o in scene.objects if o not in old]
    bpy.context.view_layer.update()
    pts = [
        ob.matrix_world @ Vector(p)
        for ob in objs
        if ob.type == "MESH"
        for p in ob.bound_box
    ]
    low = Vector(min(p[i] for p in pts) for i in range(3))
    high = Vector(max(p[i] for p in pts) for i in range(3))
    group = link("Imported model", parent=parent)
    for ob in objs:
        if ob.type in ("CAMERA", "LIGHT"):
            ob.hide_render = True
        if not ob.parent:
            ob.parent = group
    scale = 3.34 / max(0.0001, max(high - low))
    group.scale = (scale,) * 3
    group.location = -(high + low) * scale * 0.5
    for s, position, tint in [(610, (3, -3, 4), key_light), (390, (-3, 2, 1), rim)]:
        dat = bpy.data.lights.new("Softbox", "AREA")
        dat.energy = s * power
        dat.color = tint
        dat.size = 4
        ob = link("Softbox", dat, position, parent)
        ob.rotation_euler = (-Vector(position)).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam


def shape(kind):
    g = Geo()
    if kind == "drone":
        drone(g)
    elif kind == "beacon":
        beacon(g)
    elif kind == "ship":
        (boat if place == "coast" else spacecraft)(g)
    elif kind == "cabin":
        cabin(g)
    elif kind == "tree":
        rng = Random(58)
        g.tube((0, 0, 0), (0, 0, 4.3), 0.37, base_shadow, 11, 0.19)
        for j in range(19):
            a = j * 2.4
            x, y = 2.32 * cos(a), 1.57 * sin(a)
            z = 3.28 + rng.random() * 2
            g.tube((0, 0, 1.42), (x, y, z), 0.14, base_shadow, 6, 0.032)
            g.sphere(
                (x, y, z),
                (1.36, 1.14, 1.23),
                mix(rgb("#41A97D"), key_light, rng.random() * 0.46),
                9,
            )
        g.sphere((0, 0, 5.16), (2.11, 2.04, 1.42), rgb("#70C581"), 11)
    elif kind == "planet":
        planet(g, (0, 0, 0), 2.28, key_light)
    return g.build(kind.title())


def practical(parent, pos, kind):
    lamp = link(
        "Luminous seed" if kind == "drone" else "Fresnel lens", loc=pos, parent=parent
    )
    g = Geo()
    r = 0.361 if kind == "drone" else 0.41
    g.sphere((0, 0, 0), (r, r, r), rim * 1.36, 20, 0)
    g.sphere((0, -0.13, 0), (0.72 * r,) * 3, ivory * 1.52, 18, 0)
    link("Arc core", g.build("Pulse"), parent=lamp)
    glow(lamp, (0, -0.51, 0), r * 5.2, rim * 1.4)
    streak = glow(
        lamp, (0, -0.55, 0), r * 0.84, rim * 1.45, 19 if kind == "beacon" else 7
    )
    if kind == "beacon":
        if action == "pulse":
            steps = [
                (0, 0.01),
                (0.34, 0.01),
                (0.37, 1.29),
                (0.45, 0.16),
                (0.58, 0.01),
                (0.63, 1.18),
                (0.74, 0.88),
                (1, 1),
            ]
        elif hour in ("dawn", "day"):
            steps = [(0, 0.97), (0.5, 1.13), (1, 1)]
        else:
            steps = [(0, 0.015), (1, 0.015)]
        for t, k in [
            (0, 0.12),
            (0.37, 1),
            (0.5, 0.23),
            (0.63, 0.56),
            (0.8, 0.98),
            (1, 0.18),
        ]:
            key(streak, "scale", (17.8 * k, 1, 0.73), t)
    else:
        steps = [(0, 0.77)]
        for t in [0.25, 0.5, 0.75]:
            steps += [
                (t - 0.07, 0.71),
                (t, 1.29 if action == "pulse" else 0.99),
                (t + 0.11, 0.83),
            ]
        steps.append((1, 0.79))
    if natural:
        bulb = bpy.data.lights.new("Lantern spill", "POINT")
        bulb.color = rim
        bulb.shadow_soft_size = r * 0.9
        link("Lantern spill", bulb, (0, -r - 0.12, 0.07), lamp)
        for t, k in steps:
            key(bulb, "energy", (68 if kind == "drone" else 380) * power * k * k, t)
    for t, k in steps:
        key(lamp, "scale", (k,) * 3, t)


def progress_time(t):
    """Redistribute an action without changing its endpoints or the edit."""
    timing = spec.get("timing")
    return 1 - (1 - t) ** 2 if timing == "early" else t * t if timing == "late" else t


def performers():
    if subject == "pair":
        return job["cast"][:2]
    if subject in ("lead", "partner"):
        return [job["cast"][int(subject == "partner")]]
    return []


def block_cast(actors):
    # Normalized to one metre. Segment pivots belong to the individual rig,
    # so the pose and timing remain editable even when two people share a shot.
    stage = Geo()
    stage.box((0, 0, -0.065), (5.8, 2.45, 0.13), base_shadow + 0.035)
    link("Blocking floor", stage.build("Deck"))
    for index, actor in enumerate(actors):
        scale = actor["height"]
        costume, hair, skin = [rgb(actor[k]) for k in ("costume", "hair_color", "skin")]
        ink = rgb("#222437")
        trim = mix(costume, rgb("#F3EBD3"), 0.64)
        side = 1 if index == 0 else -1
        pair = len(actors) == 2
        role = spec.get("performer", "lead")
        acting = not pair or role in ("both", ("lead", "partner")[index])
        moving = acting and action in ("travel", "arrive", "depart")
        exchange = pair and role != "both"
        root = link(actor["name"])
        root.scale = (scale,) * 3
        facing = -1 if spec.get("placement") == "right" else 1
        if exchange:
            facing = side
        root.rotation_euler.z = radians(
            68 * facing if moving else (side * 58 if pair else facing * 22)
        )
        body = Geo()
        body.tube((0, 0, 0.463), (0, 0, 0.73), 0.094, costume, 24, 0.109)
        body.sphere((0, 0, 0.725), (0.125, 0.093, 0.065), costume, 24)
        body.tube((0, 0, 0.471), (0, 0, 0.49), 0.096, trim, 24)
        body.tube((0, 0, 0.765), (0, 0, 0.842), 0.043, skin, 20)
        body.tube((0, 0, 0.766), (0, 0, 0.793), 0.064, trim, 24)
        for z in (0.706, 0.665, 0.624):
            body.sphere((0, -0.109, z), (0.006, 0.004, 0.006), trim, 10)
        link("Costume", body.build("Costume"), parent=root)
        face = Geo()
        face.sphere((0, 0, 0.077), (0.081, 0.082, 0.099), skin, 28)
        face.sphere((0, -0.081, 0.059), (0.011, 0.013, 0.013), skin, 16)
        face.sphere((0, -0.077, 0.034), (0.016, 0.003, 0.003), ink, 12)
        for sign in (-1, 1):
            face.sphere((0.078 * sign, 0, 0.063), (0.013, 0.012, 0.021), skin, 12)
            face.sphere((0.032 * sign, -0.076, 0.075), (0.008, 0.006, 0.011), ink, 16)
            face.sphere(
                (0.032 * sign - 0.002, -0.082, 0.079),
                (0.002, 0.002, 0.002),
                rgb("#FFFFFF"),
                8,
                0,
            )
            face.tube(
                (0.022 * sign, -0.078, 0.095),
                (0.044 * sign, -0.065, 0.096),
                0.003,
                hair,
                10,
            )
        cut = actor["hair"]
        if cut != "bare":
            face.sphere((0, 0.017, 0.126), (0.089, 0.086, 0.062), hair, 24)
            face.sphere((0, 0.049, 0.081), (0.081, 0.05, 0.085), hair, 20)
            if cut == "bun":
                face.sphere((0, 0.089, 0.151), (0.056, 0.055, 0.053), hair, 20)
            if cut == "bob":
                for sign in (-1, 1):
                    face.sphere(
                        (0.078 * sign, 0.014, 0.08), (0.023, 0.064, 0.082), hair, 20
                    )
            if cut == "coil":
                for i in range(13):
                    a = tau * i / 13
                    face.sphere(
                        (0.073 * sin(a), 0.073 * cos(a), 0.136 + 0.012 * sin(3 * a)),
                        (0.036, 0.036, 0.037),
                        hair,
                        14,
                    )
        head = link("Gaze", face.build("Face"), (0, -0.005, 0.818), root)
        limbs = []
        for sign in (-1, 1):
            arm = Geo()
            arm.tube((0, 0, 0), (0, 0, -0.157), 0.046, costume, 16, 0.032)
            arm.sphere((0, 0, 0), (0.046,) * 3, costume, 16)
            shoulder = link(
                "Shoulder", arm.build("Sleeve"), (0.119 * sign, 0, 0.72), root
            )
            sleeve = Geo()
            sleeve.sphere((0, 0, 0), (0.033,) * 3, costume)
            sleeve.tube((0, 0, 0), (0, 0, -0.136), 0.033, costume, 16, 0.024)
            sleeve.tube((0, 0, -0.136), (0, 0, -0.147), 0.025, trim, 16)
            sleeve.sphere((0, 0, -0.178), (0.023, 0.028, 0.042), skin)
            fore = link("Elbow", sleeve.build("Forearm"), (0, 0, -0.157), shoulder)
            leg = Geo()
            leg.tube((0, 0, 0), (0, 0, -0.216), 0.052, ink, 16, 0.039)
            leg.sphere((0, 0, 0), (0.052,) * 3, ink)
            hip = link("Hip", leg.build("Thigh"), (0.054 * sign, 0, 0.47), root)
            calf = Geo()
            calf.sphere((0, 0, 0), (0.039,) * 3, ink)
            calf.tube((0, 0, 0), (0, 0, -0.212), 0.039, ink, 16, 0.028)
            calf.sphere((0, -0.019, -0.222), (0.035, 0.068, 0.032), costume)
            knee = link("Knee", calf.build("Shin"), (0, 0, -0.216), hip)
            limbs.append((sign, shoulder, fore, hip, knee))
        gesture = spec.get("gesture", "rest") if acting else "rest"
        distance = min(width * 0.34, 2.45 if pair else 3.2) if moving else 0
        if exchange:
            distance = min(distance, 0.54)
        steps = distance / (0.56 * scale)
        keys = min(length - 1, max(24, round(steps * 20)))
        for k in range(keys + 1):
            t = k / keys
            u = progress_time(t)
            if action == "arrive":
                u = 1 - (1 - u) ** 2
            elif action == "depart":
                u = u * u
            wave = sin(tau * steps * u)
            lift = sin(pi * u) ** 2
            delay = 0.15 if pair and index and role == "both" else 0
            response = sin(pi * max(0, u - delay) / (1 - delay)) ** 2
            x = (-0.47 * side if pair else 0) + facing * (u - 0.5) * distance
            z = -0.02 * wave**2 if moving else 0.002 * sin(tau * length * t / 81)
            key(root, "location", (x, 0, scale * z), t)
            nod = 0.31 * response if gesture == "nod" else 0
            turn = 0.62 * response * side if gesture == "turn" else 0
            if exchange or (pair and not moving):
                nod += 0.65 * (scale - actors[1 - index]["height"])
            key(head, "rotation_euler", (nod, 0.035 * lift, turn), t)
            for sign, shoulder, fore, hip, knee in limbs:
                swing = sign * wave
                reach = response if gesture == "reach" and sign == side else 0
                bend = 0.36 * max(0, sign * cos(tau * steps * u)) if moving else 0
                key(hip, "rotation_euler", (-0.335 * swing - bend * 0.5, 0, 0), t)
                key(knee, "rotation_euler", (bend, 0, 0), t)
                key(
                    shoulder,
                    "rotation_euler",
                    (0.26 * swing - reach * 0.93, -sign * 0.113, 0),
                    t,
                )
                key(fore, "rotation_euler", (-0.14 - 0.63 * reach, 0, 0), t)


def fly(parent):
    distance = width * (
        0.52 if framing == "wide" else 0.35 if framing == "medium" else 0.11
    )
    for i in range(17):
        t = i / 16
        phase = progress_time(t)
        u = phase * phase * (3 - 2 * phase)
        x, z = 0, 0
        if action == "travel":
            x = (phase - 0.5) * distance
        elif action == "arrive":
            x = -distance * 0.84 * (1 - phase) ** 2.55
        elif action == "depart":
            x = distance * 0.925 * phase**2
        elif action == "rise":
            z = width * 0.175 * (u - 0.5)
        if subject == "drone":
            z += 0.117 * sin(tau * 2 * t) + 0.042 * sin(tau * 4 * t)
            key(
                parent,
                "rotation_euler",
                (
                    0.04 * cos(5 * t),
                    0.055 * sin(tau * t) - 0.04,
                    -0.33 + 0.19 * sin(3 * t),
                ),
                t,
            )
        elif subject == "ship" and place == "coast":
            z = 0.082 * sin(tau * t * 1.55)
            key(
                parent,
                "rotation_euler",
                (0.07 * sin(12 * t), 0.055 * cos(11 * t), -0.19 + 0.06 * t),
                t,
            )
        else:
            key(parent, "rotation_euler", (0, 0, -0.22 + t * 0.46), t)
        key(parent, "location", (x, 0.0, altitude + z), t)


def draw_subject():
    if subject == "none":
        return
    if actors := performers():
        if spec.get("performance"):
            cast_scene.build(scene, spec, job, width)
        else:
            block_cast(actors)
        return
    parent = link(subject.title())
    if subject in job.get("imports", {}):
        imported(parent)
    else:
        obj = link(
            subject.title() + " | body", instance("prop", subject), parent=parent
        )
        if subject == "drone":
            practical(parent, (0, 0, -0.51), "drone")
            for s in [-1, 1]:
                glow(parent, (-1.45, s * 1.06, 0.265), 0.36, rim, 2.7)
        if subject == "beacon":
            practical(parent, (0, 0, 6.51), "beacon")
        if subject == "cabin":
            glow(obj, (0, -1.69, 1.5), 1.96, rim * 0.60)
    if subject not in {"tree", "cabin", "beacon"}:
        fly(parent)
    if not job.get("legacy_scenery", True):
        return
    if place == "coast" and subject in {"ship", "drone"} and action == "arrive":
        perch = link("Headland", instance("prop", "beacon"), (width * 0.37, 5, 0))
        perch.scale = (0.82,) * 3
    if place == "coast" and subject == "beacon" and framing == "wide":
        boat_ob = link("Passing sail", instance("prop", "ship"))
        for t in [0, 1]:
            key(boat_ob, "location", (width * (0.19 + 0.21 * t), 8, 0.0), t)


meshes = {}


def instance(group, kind):
    # Cache keys include every input that affects baked vertex colors.
    signature = (
        group,
        kind,
        place,
        hour,
        tuple(key_light),
        tuple(rim),
        tuple(base_shadow),
        exposure,
    )
    if kind == "space":
        signature += (subject == "planet",)
    if signature not in meshes:
        meshes[signature] = world_set() if group == "set" else shape(kind)
    return meshes[signature]


def camera():
    global gate, width, center, altitude
    focal = spec["lens"]
    cam.data.lens = focal
    cam.data.sensor_width = 36
    cam.data.clip_start = 0.02
    cam.data.clip_end = 1100
    gate = 36 / focal
    size = ["wide", "medium", "close"].index(framing)
    airborne = subject == "drone" or subject == "ship" and place != "coast"
    altitude = 5.15 if place == "city" else 3.57
    if place == "studio":
        altitude = 1.8
    if subject == "ship" and place == "coast":
        altitude = 0
    if subject in {"drone", "none"} or airborne:
        width = [27.4, 10.7, 6.52][size]
        aim_z = altitude
    elif subject == "beacon":
        width = [32, 24.9, 6.74][size]
        aim_z = [4.29, 4.13, 6.46][size]
    elif subject == "tree":
        width = [26.8, 21, 8.4][size]
        aim_z = 3.32
    elif subject == "cabin":
        width = [23, 15, 7][size]
        aim_z = 2.25
    elif subject == "ship":
        width = [28.6, 16.6, 8.42][size]
        aim_z = 2.51
    else:
        width = [25, 14.5, 9.9][size]
        aim_z = altitude
    if subject == "none":
        width = [30, 23, 16][size]
        if place == "city":
            aim_z = 4.47
        if place == "coast":
            aim_z = 1.6
    if place == "studio" and subject == "none":
        aim_z = 2
    interior_insert = subject == "none" and spec.get("world", {}).get("interior")
    if interior_insert:
        width = [9, 5, 2.5][size]
        aim_z = 1.45
    if subject in job.get("imports", {}) and spec.get("cinema"):
        width = [9, 6.4, 3.7][size]
    offset = 0.145 if size == 0 and subject != "none" else 0
    if subject in ("drone", "ship") and action in ("travel", "arrive", "depart"):
        offset = 0
    actors = performers()
    if actors:
        tallest = max(a["height"] for a in actors)
        shortest = min(a["height"] for a in actors)
        aim_z = [tallest * 0.53, tallest * 0.734, (shortest + tallest) * 0.436][size]
        width = max(tallest * [3.29, 1.96, 0.87][size], 2.22 if len(actors) > 1 else 0)
        width = max(width, (tallest - aim_z + 0.105) * 5.1)
        if spec.get("art") and size == 2 and len(actors) == 1:
            width = tallest * 0.64
            aim_z = tallest * 0.856
        offset = 0
    placement = spec.get("placement")
    if placement and subject != "none":
        shift = 0.072 if action in ("arrive", "depart", "travel") else 0.146
        offset = {"left": shift, "center": 0, "right": -shift}[placement]
    center = Vector((offset * width, 2 if interior_insert else 0, aim_z))
    distance = width / gate
    for i in range(13):
        t = i / 12
        phase = progress_time(t)
        u = 0.25 * phase + 0.75 * phase * phase * (3 - 2 * phase)
        if move == "static":
            u = 0.5
        target = center.copy()
        angle = radians(
            spec["angle"] * (0.24 if move != "orbit" else 1.28 * (u - 0.42))
        )
        radius = distance * (1 + (0.5 - u) * (0.28 if move == "dolly" else 0.044))
        x = radius * sin(angle)
        y = -radius * cos(angle)
        if move == "track":
            dx = (u - 0.5) * width * (0.29 if action == "travel" else 0.23 * direction)
            if spec.get("placement") == "right" and subject in (
                "lead",
                "partner",
                "pair",
            ):
                dx = -dx
            x += dx
            target.x += dx * 0.59
        if move == "crane":
            path = (u - 0.5) * (0.195 if size == 0 else 0.124)
            dz = path * width * (direction if action != "rise" else 1)
            target.z += dz * 0.33
        else:
            dz = width * (0.018 * u - 0.009)
        if place == "coast":
            dz += 0.059 * width
        if subject == "beacon":
            dz -= 0.022 * width
        if subject == "drone" and action == "depart":
            target.x += u * width * 0.082
        pos = Vector((center.x + x, y, max(0.45, aim_z + dz)))
        if natural and size > 0 and subject != "none" and not spec.get("title"):
            # Keep the principal action sharp on a dolly. In-camera titles
            # are mounted near the lens and require deep focus.
            cam.data.dof.use_dof = True
            cam.data.dof.aperture_fstop = 2.8 if size == 2 else 5.6
            key(cam.data.dof, "focus_distance", (pos - target).length, t)
        key(cam, "location", pos, t)
        key(
            cam, "rotation_euler", (target - pos).to_track_quat("-Z", "Y").to_euler(), t
        )


def make_set():
    global place, hour, move, framing, action, subject, direction
    global rim, key_light, power, base_shadow, exposure, ivory, charcoal, copper
    place = spec["location"]
    hour = spec["time"]
    move = spec["move"]
    framing = spec["framing"]
    action = spec["action"]
    subject = spec["subject"]
    direction = 1 if spec["angle"] >= 0 else -1
    power = spec["power"]
    rim = rgb(spec["rim"]) * power**0.49
    key_light = rgb(spec["key"])
    exposure = {"night": 0.69, "day": 1.21, "dawn": 1.02, "dusk": 0.94}[hour]
    base_shadow = rgb(spec["backdrop"]) * 0.29 + key_light * 0.084
    ivory = rgb("#F8E8D1") * 0.64 + key_light * 0.45
    charcoal = base_shadow * 0.83 + rgb("#14203D") * 0.71
    copper = rim * 0.73 + rgb("#852E1A") * 0.36
    camera()
    sky()
    if natural:
        daylight()
        if place in {"coast", "city"}:
            water_plane = mesh(
                "Sea",
                [(-180, -80, 0), (180, -80, 0), (180, 160, 0), (-180, 160, 0)],
                [(0, 1, 2, 3)],
                SURF,
            )
            ocean = link("Tide", water_plane)
            for t in [0, 1]:
                key(
                    ocean,
                    "location",
                    (
                        t * 0.055 * length / 24 * spec.get("art", {}).get("wind", 1),
                        t * 0.035 * length / 24 * spec.get("art", {}).get("wind", 1),
                        -0.13,
                    ),
                    t,
                )
    if spec.get("art") and place == "forest":
        import atelier

        atelier.grove(scene, spec)
    elif not spec.get("world", {}).get("interior"):
        link(place.title(), instance("set", place))
    if spec.get("world"):
        world_scene.build(scene, spec, job)
    draw_subject()
    if (
        job.get("legacy_scenery", True)
        and place in {"mountains", "coast", "forest", "desert"}
        and framing != "close"
    ):
        birds()
    if spec.get("title"):
        print_on_lens(spec["title"])
    cinema_scene.build(scene, spec, job)
    if spec.get("art"):
        import atelier

        atelier.finish(scene, spec)


setup(master, sum(lengths))
seq = master.sequence_editor_create()
offset = 1
cuts = []
for idx, (spec, length) in enumerate(zip(job["shots"], lengths, strict=True)):
    name = f"{idx + 1:02} • {spec['chapter'][:26]} | {spec['subject'][:20]}"
    scene = bpy.data.scenes.new(name)
    cuts.append(scene)
    bpy.context.window.scene = scene
    setup(scene, length)
    cam = link("Camera | " + name, bpy.data.cameras.new(name))
    scene.camera = cam
    scene["Direction"] = spec["beat"]
    scene["Chapter"] = spec["chapter"]
    scene["Preview limitations"] = spec.get("stand_in", "")
    scene["Visual style"] = style
    make_set()
    scene.frame_set(1)
    seq.strips.new_scene(name, scene, 1, offset)
    master.timeline_markers.new(name, frame=offset)
    offset += length
    print(f"SET {idx + 1} {name}", flush=True)

bpy.context.window.scene = master
master.frame_set(max(1, lengths[0] // 2))
wav = folder / "First-Light.wav"
packed = False
if wav.exists():
    snd = seq.strips.new_sound("Film score", str(wav), 2, 1)
    bpy.ops.file.pack_all()
    snd.sound.filepath = "//First-Light.wav"
    packed = snd.sound.packed_file is not None
for area in bpy.context.screen.areas:
    if area.type == "VIEW_3D":
        area.type = "SEQUENCE_EDITOR"
        area.spaces.active.view_type = "SEQUENCER_PREVIEW"
        area.spaces.active.show_region_ui = False
bpy.context.workspace.name = "Film edit"
master.render.filepath = "//film-"
(folder / "validation.json").write_text(
    json.dumps(
        {
            "backend": backend,
            "projection": [],
            "lengths": lengths,
            "packed_audio": packed,
            "sets": len(meshes),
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
    sc.render.use_persistent_data = not job.get("art_version")
    cinema_scene.check(sc, job, render)
    if job.get("art_version"):
        continue
    for frame_number in render["frames"]:
        dst = Path(render["directory"]) / f"{frame_number:04d}.png"
        if dst.exists():
            continue
        sc.frame_set(frame_number)
        sc.render.filepath = str(dst.with_suffix(".tmp.png"))
        bpy.ops.render.render(write_still=True, scene=sc.name)
        dst.with_suffix(".tmp.png").replace(dst)
        print("FRAME", render["index"] + 1, frame_number, flush=True)
    sc.render.use_persistent_data = False

cinema_scene.finish(cuts, job)
