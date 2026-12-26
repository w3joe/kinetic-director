"""Run with Blender 5.1, never with the MCP interpreter."""

import json
import os
import random
import sys
from math import cos, pi, sin
from math import radians as rad
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
folder = Path(job["folder"])
bpy.ops.wm.read_factory_settings(use_empty=True)
master = bpy.context.scene
master.name = "00 • First Light | Edit"
prefs = bpy.context.preferences.addons["cycles"].preferences
bpy.context.preferences.filepaths.save_version = 0
backend = os.getenv("KINETIC_DEVICE", "CUDA")
if backend != "CPU":
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        for gpu in prefs.devices:
            gpu.use = gpu.type == backend
        if not any(g.use for g in prefs.devices):
            backend = "CPU"
    except TypeError:
        backend = "CPU"
print("Kinetic device", backend, flush=True)


def setup(sc, length):
    sc.frame_start = 1
    sc.frame_end = length
    r = sc.render
    r.fps = 24
    r.resolution_x = 1920
    r.resolution_y = 1080
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.engine = job.get("engine", "CYCLES")
    sc.cycles.device = "CPU" if backend == "CPU" else "GPU"
    sc.cycles.samples = 32
    sc.cycles.max_bounces = 4
    sc.cycles.use_denoising = False
    sc.cycles.use_adaptive_sampling = True
    sc.render.use_persistent_data = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.world = bpy.data.worlds.new(sc.name)
    sc.world.color = (0.055, 0.066, 0.097)
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"


def rgb(v):
    if isinstance(v, str):
        return tuple((i / 255) ** 2.2 for i in bytes.fromhex(v[1:]))
    return v


def mat(name, color, metal=0, rough=0.34, emit=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    c = (*rgb(color), 1)
    m.diffuse_color = c
    bs.inputs["Base Color"].default_value = c
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = rough
    if emit:
        bs.inputs["Emission Color"].default_value = c
        bs.inputs["Emission Strength"].default_value = emit
    return m


def link(name, data=None, loc=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    return ob


def mesh(name, verts, faces, m, parent=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    data.materials.append(m)
    return link(name, data, parent=parent)


def revolve(name, profile, m, parent=None, count=112):
    verts = []
    faces = []
    for i in range(count):
        a = i * 2 * pi / count
        for r, z in profile:
            verts.append((r * cos(a), r * sin(a), z))
    n = len(profile)
    for i in range(count):
        j = (i + 1) % count
        for k in range(n):
            h = (k + 1) % n
            faces.append((i * n + k, j * n + k, j * n + h, i * n + h))
    ob = mesh(name, verts, faces, m, parent)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def ring(name, r, z, w, m, parent=None, inner=0.0001, b=0.008):
    b = min(w * 0.24, (r - inner) * 0.24, b)
    lo = z - w * 0.5
    hi = z + w * 0.5
    return revolve(
        name,
        [
            (inner, lo + b),
            (inner + b, lo),
            (r - b, lo),
            (r, lo + b),
            (r, lo + 2 * b),
            (r, hi - 2 * b),
            (r, hi - b),
            (r - b, hi),
            (r - 2 * b, hi),
            (inner + 2 * b, hi),
            (inner + b, hi),
            (inner, hi - b),
        ],
        m,
        parent,
    )


def box(name, loc, size, m, parent=None):
    verts = [
        (x * size[0] / 2, y * size[1] / 2, z * size[2] / 2)
        for z in (-1, 1)
        for y in (-1, 1)
        for x in (-1, 1)
    ]
    ob = mesh(
        name,
        verts,
        [
            (0, 2, 3, 1),
            (4, 5, 7, 6),
            (0, 1, 5, 4),
            (1, 3, 7, 5),
            (3, 2, 6, 7),
            (2, 0, 4, 6),
        ],
        m,
        parent,
    )
    ob.location = loc
    return ob


def key(ob, prop, v, f):
    setattr(ob, prop, v)
    ob.keyframe_insert(data_path=prop, frame=f)


def text(name, body, size, loc, m, parent=None):
    font = bpy.data.curves.new(name, "FONT")
    font.body = body
    font.size = size
    font.align_x = "CENTER"
    font.align_y = "CENTER"
    font.materials.append(m)
    return link(name, font, loc, parent)


def aim(obj, target):
    back = (obj.location - Vector(target)).normalized()
    right = Vector((0, 1, 0)).cross(back).normalized()
    obj.rotation_euler = (
        Matrix([right, back.cross(right), back]).transposed().to_euler()
    )


def light(name, loc, color, power, size, h):
    d = bpy.data.lights.new(name, "AREA")
    d.energy = power * spec["power"]
    d.color = rgb(color)
    d.shape = "RECTANGLE"
    d.size = size
    d.size_y = h
    o = link(name, d, loc)
    aim(o, (0, 0, 0))
    return o


def plate(color, z, glow=False):
    m = mat("Corona" if glow else "Seamless", color)
    nt = m.node_tree
    n = nt.nodes
    tex = n.new("ShaderNodeTexCoord")
    dist = n.new("ShaderNodeVectorMath")
    dist.operation = "LENGTH"
    nt.links.new(tex.outputs["Object"], dist.inputs[0])
    mul = n.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 1 / (4 if glow else 8)
    nt.links.new(dist.outputs["Value"], mul.inputs[0])
    ramp = n.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements.remove(cr.elements[1])
    cr.elements[0].color = (0, 0, 0, 1)
    stops = (
        [
            (0.24, 12),
            (0.265, 6),
            (0.28, 2),
            (0.31, 0.62),
            (0.38, 0.19),
            (0.56, 0.041),
            (1, 0.005),
        ]
        if glow
        else [(0, 3), (0.24, 1.9), (0.75, 0.14), (1, 0.05)]
    )
    for t, v in stops:
        e = cr.elements.new(t)
        e.color = tuple(c * v * spec["power"] + 0.003 for c in rgb(color)) + (1,)
    nt.links.new(mul.outputs[0], ramp.inputs[0])
    em = n.new("ShaderNodeEmission")
    nt.links.new(ramp.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], n["Material Output"].inputs["Surface"])
    ob = mesh(
        "Infinite cyclorama",
        [(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)],
        [(0, 1, 2, 3)],
        m,
    )
    ob.location.z = z
    return ob


def eclipse():
    plate(spec["rim"], -0.14, True)
    void = mat("Umbra", (0.002, 0.003, 0.005), 0.9)
    ring("Occulter", 1, 0, 0.04, void)
    box("Core", (0, 0, 0), (0.02, 0.02, 0.01), void)
    ring(
        "Solar limb",
        1.009,
        0,
        0.018,
        mat("Corona rim", spec["rim"], emit=9),
        inner=0.996,
    )
    star = mat("Starlight", "#FFEDCE", emit=2.2)
    rng = random.Random(22)
    vs = []
    fs = []
    for _ in range(360):
        x = rng.uniform(-4, 4)
        y = rng.uniform(-2, 2)
        r = rng.uniform(0.001, 0.005)
        if x * x + y * y < 1.28:
            continue
        i = len(vs)
        vs.extend([(x - r, y, -0.06), (x + r, y, -0.06), (x, y + 2 * r, -0.06)])
        fs.append((i, i + 1, i + 2))
    mesh("Dust", vs, fs, star)
    # Block the initial sightline with a physical bulkhead. Place the edge on the
    # apparent right limb at the requested reveal frame using similar triangles.
    D = spec["lens"] / 36 / 0.19
    start = -5.35
    pos = (start, 0, D)
    if spec["move"] == "dolly":
        pos = (start, 0, D * 1.18)
    for f, x, z in [(1, pos[0], pos[2]), (spec["reveal"], -3.5, D), (72, 0, D)]:
        key(cam, "location", (x, 0, z), f)
    edge = (-3.5 + 1.009) / 2
    wall = mat("Window trim", "#182230", 0.72)
    box("Observation shutter", (edge - 4, 0, D / 2 - 0.03), (8, 9, 0.06), wall)
    box(
        "Window seam",
        (edge - 0.018, 0, D / 2 + 0.005),
        (0.012, 9, 0.005),
        mat("Amber edge", spec["rim"], emit=1.6),
    )
    for j in range(4):
        box("Baffle", (edge - 0.1 - 0.06 * j, 0, D / 2 + 0.02), (0.022, 9, 0.04), void)
    light("Window bounce", (-3.8, 1.6, D * 0.78), spec["key"], 180, 1, 3)
    edge_light = mat("Running lights", spec["rim"], emit=2.4)
    white = mat("Markings", spec["key"], emit=0.85)
    for x in [-6.7, -3.88, -2.25]:
        box("Hull channel", (x, 0, D / 2 + 0.01), (0.09, 8, 0.02), void)
        box("Guide rail", (x + 0.028, 0, D / 2 + 0.021), (0.009, 8, 0.003), edge_light)
        for i in range(31):
            box(
                "Track scale",
                (x + 0.09, i * 0.09 - 1.35, D / 2 + 0.012),
                (0.08 if i % 5 == 0 else 0.031, 0.006, 0.003),
                white,
            )
    text(
        "Opening slate",
        "F I R S T    L I G H T",
        0.172,
        (-5.32, 0.052, D / 2 + 0.02),
        white,
    )
    text(
        "Scene id",
        "0 1     /     O R B I T",
        0.056,
        (-5.32, -0.17, D / 2 + 0.021),
        edge_light,
    )
    cam.data.dof.use_dof = False


def lens():
    metal = mat(
        "Anodized",
        {"graphite": "#353843", "silver": "#ABB2C0", "bronze": "#966345"}[
            spec["finish"]
        ],
        0.88,
        0.26,
    )
    black = mat("Vulcanized rubber", "#171A20", 0.21, 0.46)
    chrome = mat("Machined chamfer", "#9CA1A8", 0.96, 0.21)
    paint = mat("Ivory ink", "#EEEDE6", 0.08, 0.34, 0.34)
    copper = mat("Index", spec["rim"], 0.58, 0.27, 0.35)
    glass = mat("Multi-coated glass", "#142F46", 0.66, 0.135)
    bs = glass.node_tree.nodes["Principled BSDF"]
    bs.inputs["Coat Weight"].default_value = 0.68
    bs.inputs["Coat Roughness"].default_value = 0.09
    barrel = link("Barrel")
    front = link("Front bezel")
    optics = link("Front element")
    inner = link("Floating group")
    mount = link("Bayonet")
    ring("Housing", 0.91, -0.08, 1.54, metal, barrel, 0.67, 0.04)
    for r, z, w, m in [
        (0.82, -0.91, 0.16, black),
        (0.74, -1.04, 0.13, chrome),
        (0.72, -1.13, 0.06, metal),
        (0.87, -0.83, 0.055, copper),
    ]:
        ring("Mount", r, z, w, m, mount, 0.53)
    for r, z, w, m in [
        (0.935, 0.53, 0.17, black),
        (0.943, 0.42, 0.035, copper),
        (0.933, -0.28, 0.16, metal),
        (0.942, -0.39, 0.026, chrome),
        (0.93, -0.66, 0.28, black),
    ]:
        ring("Collar", r, z, w, m, barrel, 0.77)
    for z, w, count in [(0.12, 0.49, 128), (-0.65, 0.24, 96)]:
        ring("Focus band", 0.959, z, w, black, barrel, 0.81)
        verts = []
        faces = []
        for i in range(count):
            a = 2 * pi * i / count
            for b in [-0.33, 0.33]:
                t = a + b * 2 * pi / count
                u = len(verts)
                verts.extend(
                    [
                        (r * cos(t), r * sin(t), z + dz)
                        for r, dz in [
                            (0.95, -w * 0.46),
                            (0.976, -w * 0.43),
                            (0.976, w * 0.43),
                            (0.95, w * 0.46),
                        ]
                    ]
                )
            faces.extend([(u - 4 + j, u + j, u + j + 1, u - 3 + j) for j in range(3)])
        mesh("Knurled grip", verts, faces, black, barrel)
    ring("Bezel", 1, 0.84, 0.34, metal, front, 0.72, 0.025)
    ring("Trim", 1.003, 0.95, 0.025, chrome, front, 0.92)
    ring("Rim", 1.001, 1.009, 0.012, copper, front, 0.988)
    ring("Filter thread", 0.759, 0.885, 0.23, black, front, 0.691)
    for i in range(5):
        ring("Groove", 0.73, 0.85 + i * 0.031, 0.011, metal, front, 0.679)
    for i in range(72):
        t = 2 * pi * i / 72
        ob = box(
            "Barrel scale",
            (0.934 * sin(t), 0.934 * cos(t), -0.26),
            (0.011, 0.007, 0.090 if i % 6 == 0 else 0.036),
            paint,
            barrel,
        )
        ob.rotation_euler.z = -t
    for label, center in [("U M B R A    /    5 0", 0), ("1 : 1 . 4      Ø  8 2", pi)]:
        for j, ch in enumerate(label):
            if ch == " ":
                continue
            a = (j - (len(label) - 1) / 2) * 0.071 + center
            ob = text(
                "Engraving",
                ch,
                0.093,
                (0.865 * sin(a), 0.865 * cos(a), 1.013),
                paint,
                front,
            )
            ob.rotation_euler.z = -a
    for side in [-1, 1]:
        box("Index mark", (0.865 * side, 0, 1.014), (0.11, 0.019, 0.004), copper, front)
    for grp, z, r in [(optics, 0.77, 0.66), (inner, 0.39, 0.61), (barrel, 0.05, 0.6)]:
        ring("Retainer", r + 0.031, z, 0.067, chrome, grp, r - 0.01)
        revolve(
            "Optical glass",
            [
                (0.001, z - 0.09),
                (r * 0.78, z - 0.055),
                (r, z - 0.02),
                (r, z + 0.01),
                (r * 0.77, z + 0.06),
                (r * 0.45, z + 0.1),
                (0.001, z + 0.122),
            ],
            glass,
            grp,
        )
    # Iris is mounted just above the inner glass, visible in the exploded shot.
    for i in range(10):
        a = i * 2 * pi / 10
        blade = mesh(
            "Iris blade",
            [
                (0, 0, 0),
                (-0.25, 0.19, 0),
                (-0.49, 0.06, 0),
                (-0.39, -0.12, 0),
                (-0.14, -0.17, 0),
            ],
            [(0, 1, 2, 3, 4)],
            metal,
            barrel,
        )
        blade.location = (0.54 * cos(a), 0.54 * sin(a), 0.24 + 0.001 * i)
        for f, rot in [(1, 0.7), (min(40, length), 0.12)]:
            key(blade, "rotation_euler", (0, 0, a + rot), f)
    if idx == 2:
        hold = spec["hold"]
        end = (length - hold) // 2
        for group, extent in [
            (mount, -0.91),
            (barrel, -0.48),
            (inner, 0.47),
            (optics, 1.05),
            (front, 1.9),
        ]:
            for f, x in [(1, 0), (end + 1, 1), (end + hold, 1), (length, 0)]:
                key(group, "location", (0, 0, x * extent * spec["travel"]), f)
    if idx == 1:
        key(front, "rotation_euler", (0, 0, -0.2), 1)
        key(front, "rotation_euler", (0, 0, 0), length)
        strength = copper.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        key(strength, "default_value", 5.0, 1)
        key(strength, "default_value", 0.35, 22)


def imported():
    bpy.ops.import_scene.gltf(filepath=job["glb"], import_pack_images=True)
    objs = [o for o in scene.objects if o != scene.camera]
    meshes = [o for o in objs if o.type == "MESH"]
    pts = [o.matrix_world @ Vector(p) for o in meshes for p in o.bound_box]
    lo = Vector(min(p[i] for p in pts) for i in range(3))
    hi = Vector(max(p[i] for p in pts) for i in range(3))
    group = link("Product")
    for o in objs:
        if o.type in ("LIGHT", "CAMERA"):
            o.hide_render = True
        if o.parent is None and o.type not in ("LIGHT", "CAMERA"):
            o.parent = group
    scale = 2 / max(0.001, max(hi - lo))
    group.scale = (scale,) * 3
    group.location = -(hi + lo) * 0.5 * scale


def validate_framing(sc, cam, length, index):
    # A point on each axis of the opening and the bezel defines the match cut.
    # Project actual geometry bounds at multiple instants, including full travel.
    def screen(p):
        return world_to_camera_view(sc, cam, Vector(p))

    if index == 0:
        sc.frame_set(length)
        return {"radius": round(screen((1.009, 0, 0.009)).x - 0.5, 5)}
    visible = [
        o
        for o in sc.objects
        if o.type == "MESH"
        and not o.name.startswith("Infinite cyclorama")
        and not o.hide_render
    ]
    bounds = []
    for f in sorted({1, length // 4, length // 2, length * 3 // 4, length}):
        sc.frame_set(f)
        bpy.context.view_layer.update()
        pts = [screen(o.matrix_world @ Vector(p)) for o in visible for p in o.bound_box]
        if not pts or min(p.z for p in pts) <= 0:
            raise RuntimeError("Product outside camera frustum")
        x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
        y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
        bounds.append([f, *[round(v, 4) for v in (x0, y0, x1, y1)]])
        if x1 < 0.1 or x0 > 0.9 or y1 < 0.1 or y0 > 0.9:
            raise RuntimeError(f"Shot {index + 1} has lost the product at frame {f}")
    report = {"bounds": bounds}
    if index == 1 and not job.get("glb"):
        sc.frame_set(1)
        report["radius"] = round(screen((1.001, 0, 1.009)).x - 0.5, 5)
    if index == 2 and not job.get("glb"):
        parts = [o for o in sc.objects if o.type == "EMPTY"]
        for f in (1, length):
            sc.frame_set(f)
            if any(o.location.length > 0.0001 for o in parts):
                raise RuntimeError("Incomplete reassembly")
        report["assembled"] = True
    return report


def product():
    if job.get("glb"):
        imported()
    else:
        lens()
    plate(spec["backdrop"], -4)
    keylight = light("Softbox", (-3, 4, 3), spec["key"], 620, 5, 2)
    light("Strip", (3.2, 0.8, -2), spec["rim"], 470, 0.62, 5)
    light("Kicker", (-3, -2, -1.5), spec["key"], 365, 1, 4)
    light("Face card", (2, -1, 5), spec["key"], 125, 3, 0.65)
    key(keylight, "location", (-3, 3, 3), 1)
    key(keylight, "location", (-0.7, 4, 3), length)
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = 5.6
    end = length - 24 if idx == 3 else length
    for step in range(9):
        f = round(1 + (end - 1) * step / 8)
        u = step / 8
        u = u * u * (3 - 2 * u)
        a = spec["angle"]
        if idx == 1:
            angle = a * u
        elif idx == 2:
            angle = (1 if a >= 0 else -1) * (53 + min(30, abs(a)) * (u - 0.35))
        else:
            angle = a + 12 * (1 - u)
        if spec["move"] == "static":
            angle = a
        if spec["move"] == "track":
            angle = a * (u - 0.5) * 1.5
        d0 = spec["lens"] / 36 / 0.19
        d = [0, 1.01 + d0 + u * 0.65, d0 * 1.61, d0 * 1.35][idx]
        if spec["move"] == "dolly":
            d += 0.9 * u if idx == 1 else 1.6 * (1 - u)
        if idx == 1:
            angle *= min(1, u * 4)
        if idx == 3 and spec["move"] == "dolly":
            angle = a
        loc = Vector(
            (
                sin(rad(angle)) * d,
                d * 0.22 * (u if idx == 1 else 1),
                cos(rad(angle)) * d,
            )
        )
        key(cam, "location", loc, f)
        aim(cam, (0, -0.26 if idx == 3 else 0, 0))
        cam.keyframe_insert(data_path="rotation_euler", frame=f)
        focus = {"pull": u, "front": 1, "barrel": 0}[spec["focus"]]
        key(cam.data.dof, "focus_distance", (loc - Vector((0, 0, focus))).length, f)
    if idx == 3 and spec["title"]:
        ink = mat("Type", "#FFF7EC", emit=1.65)
        depth = cam.data.dof.focus_distance
        width = depth * 36 / spec["lens"]
        ob = text(
            "End title",
            spec["title"],
            width * min(0.029, 0.59 / max(len(spec["title"]), 1)),
            (0, -width * 0.21, -depth),
            ink,
            cam,
        )
        for f, v in [(1, 0), (24, 0), (46, 1)]:
            key(ob, "scale", (v,) * 3, f)
        ob.visible_shadow = False


setup(master, 288)
seq = master.sequence_editor_create()
cuts = []
offset = 1
checks = []
framing = []
for idx, (spec, length) in enumerate(zip(job["shots"], [72, 48, 96, 72])):
    name = ["First light", "Match cut", "Assembly", "Hero"][idx]
    scene = bpy.data.scenes.new(f"{idx + 1:02} • {name}")
    cuts.append(scene)
    bpy.context.window.scene = scene
    setup(scene, length)
    cam = link("Camera | " + name, bpy.data.cameras.new(name))
    scene.camera = cam
    cam.data.lens = spec["lens"]
    cam.data.sensor_width = 36
    if idx == 0:
        eclipse()
    else:
        product()
    scene.frame_set(1)
    seq.strips.new_scene(name, scene, 1, offset)
    master.timeline_markers.new(name, frame=offset)
    offset += length
    for f in [1, length // 2, length]:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        pt = world_to_camera_view(scene, cam, Vector((0, 0, 0)))
        if pt.z <= 0:
            raise RuntimeError("Camera pointing away from subject")
        checks.append([idx + 1, f, *[round(v, 5) for v in pt]])
    framing.append(validate_framing(scene, cam, length, idx))
    scene.frame_set(1)
if "radius" in framing[1] and abs(framing[0]["radius"] - framing[1]["radius"]) > 0.01:
    raise RuntimeError("Match-cut radius mismatch")
bpy.context.window.scene = master
master.frame_set(168)
score = folder / "First-Light.wav"
if score.is_file() and bpy.app.build_options.audaspace:
    snd = seq.strips.new_sound("First Light | Score", str(score), 2, 1)
    bpy.ops.file.pack_all()
    snd.sound.filepath = "//First-Light.wav"
# The master is an edit. Start on the timeline and leave Modeling available for 3D.
for area in bpy.context.screen.areas:
    if area.type == "VIEW_3D":
        area.type = "SEQUENCE_EDITOR"
        area.spaces.active.view_type = "SEQUENCER_PREVIEW"
        area.spaces.active.show_region_ui = False
bpy.context.workspace.name = "Film edit"
for sc in cuts:
    sc.cycles.use_denoising = True
master.render.filepath = "//first-light-"
(folder / "validation.json").write_text(
    json.dumps({"backend": backend, "projection": checks, "framing": framing})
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
    sc.cycles.use_denoising = render["samples"] >= 4
    for frame in render["frames"]:
        dst = Path(render["directory"]) / f"{frame:04d}.png"
        if dst.exists():
            continue
        sc.frame_set(frame)
        sc.render.filepath = str(dst.with_suffix(".tmp.png"))
        bpy.ops.render.render(write_still=True, scene=sc.name)
        dst.with_suffix(".tmp.png").replace(dst)
        print("FRAME", render["index"] + 1, frame, flush=True)
