"""Kinetic character stage. Builds original rigged puppets inside Blender.

Anatomical coordinates use the actor's height as one unit. The local -Y axis
faces the viewer. Each bone's attached surfaces and curves stay editable in
the .blend, with no handlers, Python drivers or external runtime dependencies.
"""

import itertools
from functools import lru_cache
from math import cos, pi, radians, sin, sqrt, tau
from random import Random

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import film_looks

ZERO = Vector((0, 0, 0))
DOWN = Vector((0, 0, -1))
IDENTITY = Quaternion()
SIDES = ((1, ".L"), (-1, ".R"))
INK = "#201D2B"
IVORY = "#FFF3D3"
GOLD = "#DC9B46"


def clamp(x):
    return min(1, max(0, x))


def ease(x):
    t = clamp(x)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return (
        "#"
        + bytes(
            round(x * (1 - t) + t * y)
            for x, y in zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:]))
        ).hex()
    )


@lru_cache(maxsize=1024)
def material(style, color, finish):
    m = bpy.data.materials.new(f"{finish} | {color}")
    m.use_nodes = True
    t = m.node_tree
    p = t.nodes.get("Principled BSDF")
    rgb = np.array(tuple(bytes.fromhex(color[1:]))) / 255
    m.diffuse_color = (*rgb, 1)
    if style == "natural":
        p.inputs["Base Color"].default_value = (*np.power(rgb, 2.2), 1)
        p.inputs["Roughness"].default_value = {
            "hair": 0.38,
            "skin": 0.53,
            "cloth": 0.79,
            "metal": 0.27,
            "eye": 0.19,
        }.get(finish, 0.49)
        if finish == "metal":
            p.inputs["Metallic"].default_value = 0.74
        if finish == "eye" and color == IVORY:
            p.inputs["Emission Color"].default_value = (*rgb, 1)
            p.inputs["Emission Strength"].default_value = 0.48
        if finish == "cloth":
            p.inputs["Sheen Weight"].default_value = 0.19
        return m
    # World normals update with every joint. A soft penumbra and high key
    # separate profiles even with emission-only paper and painted backgrounds.
    normal = t.nodes.new("ShaderNodeNewGeometry")
    dot = t.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (-0.44, -0.53, 0.716)
    t.links.new(normal.outputs["Normal"], dot.inputs[0])
    light = t.nodes.new("ShaderNodeMath")
    light.operation = "MULTIPLY_ADD"
    light.inputs[1].default_value = 0.5
    light.inputs[2].default_value = 0.5
    t.links.new(dot.outputs["Value"], light.inputs[0])
    ramp = t.nodes.new("ShaderNodeValToRGB")
    cols = rgb**1.65 * np.array(
        [[0.36, 0.36, 0.55], [0.77, 0.72, 0.78], [1.22, 1.16, 1.03]]
    )
    if finish == "eye" and color == IVORY:
        cols[:] = 1
    cols = film_looks.paint(style, "Cast", cols, np.zeros_like(cols))
    for elem, pos, c in zip(
        [
            ramp.color_ramp.elements[0],
            ramp.color_ramp.elements.new(0.46),
            ramp.color_ramp.elements[-1],
        ],
        (0.16, 0.46, 0.92),
        cols,
    ):
        elem.position = pos
        elem.color = (*c, 1)
    if style == "paper":
        ramp.color_ramp.interpolation = "CONSTANT"
    t.links.new(light.outputs[0], ramp.inputs["Fac"])
    emit = t.nodes.new("ShaderNodeEmission")
    t.links.new(ramp.outputs["Color"], emit.inputs[0])
    t.links.new(emit.outputs[0], t.nodes.get("Material Output").inputs["Surface"])
    for i, node in enumerate([normal, dot, light, ramp, emit]):
        node.location = (-1150 + i * 240, 350)
    return m


class Shapes:
    """A single mesh per rigid section, assembled from swept elliptical rings."""

    def __init__(self, rig):
        self.rig = rig
        self.vertices = []
        self.faces = []
        self.indices = []
        self.mats = []

    def loft(self, rows, color, finish="cloth", n=20, origin=ZERO, q=IDENTITY):
        mat = material(self.rig.style, color, finish)
        if mat not in self.mats:
            self.mats.append(mat)
        k = self.mats.index(mat)
        o = Vector(origin)
        a = len(self.vertices)
        for z, rx, ry, *off in rows:
            ox, oy = off or (0, 0)
            for i in range(n):
                phi = tau * i / n
                self.vertices.append(
                    o + q @ Vector((ox + rx * cos(phi), oy + ry * sin(phi), z))
                )
        for j in range(len(rows) - 1):
            p = a + j * n
            for i in range(n):
                self.faces.append(
                    (p + i, p + (i + 1) % n, p + (i + 1) % n + n, p + i + n)
                )
        b = a + (len(rows) - 1) * n
        self.faces.extend([tuple(reversed(range(a, a + n))), tuple(range(b, b + n))])
        self.indices.extend([k] * (len(self.faces) - len(self.indices)))
        return self

    def oval(self, center, r, color, finish="skin", n=14, q=IDENTITY):
        x, y, z = r
        rows = []
        m = max(6, n // 2)
        for i in range(m + 1):
            angle = pi * ((i + 0.04) / (m + 0.08) - 0.5)
            rows.append((z * sin(angle), x * cos(angle), y * cos(angle)))
        return self.loft(rows, color, finish, n, center, q)

    def line(self, a, b, r, color, finish="cloth", r2=None):
        v = Vector(b) - Vector(a)
        return self.loft(
            [(0, r, r), (v.length, r2 or r, r2 or r)],
            color,
            finish,
            10,
            a,
            Vector((0, 0, 1)).rotation_difference(v.normalized()),
        )

    def slab(self, o, size, c, finish="cloth"):
        x, y, z = (v / 2 for v in size)
        start = len(self.vertices)
        self.loft([(-z, 1, 1), (z, 1, 1)], c, finish, 4, o)
        for i in range(8):
            self.vertices[start + i] = Vector(o) + Vector(
                (
                    x if i % 4 in (0, 3) else -x,
                    y if i % 4 < 2 else -y,
                    -z if i < 4 else z,
                )
            )
        return self

    def emit(self, name, bone=None, loc=ZERO):
        data = bpy.data.meshes.new(name)
        data.from_pydata(self.vertices, [], self.faces)
        data.update()
        for mat in self.mats:
            data.materials.append(mat)
        data.polygons.foreach_set("material_index", self.indices)
        data.polygons.foreach_set("use_smooth", [len(face) == 4 for face in self.faces])
        return self.rig.attach(name, data, bone, loc)


def two_bone(origin, end, pole, a, b):
    """Intersect the two reach spheres in the requested bend plane."""
    d = end - origin
    length = max(0.0001, d.length)
    unit = d / length if d.length else DOWN
    distance = max(abs(a - b) + 0.00001, min(length, a + b - 0.00001))
    forward = (distance**2 + a * a - b * b) / (2 * distance)
    bend = Vector(pole) - unit * unit.dot(Vector(pole))
    if bend.length < 0.0001:
        bend = unit.orthogonal()
    middle = (
        origin
        + unit * forward
        + bend.normalized() * sqrt(max(0, a * a - forward * forward))
    )
    return middle, origin + unit * distance


def bones(span):
    # Orientation in Edit mode only. The pose solver keeps each segment rigid.
    result = {
        "pelvis": (None, (0, 0, 0.49), 0.09),
        "chest": ("pelvis", (0, 0, 0.58), 0.2),
        "head": ("chest", (0, 0, 0.807), 0.17),
    }
    for sign, side in SIDES:
        result.update(
            {
                "sleeve" + side: ("chest", (span * sign, 0, 0.729), -0.161),
                "forearm" + side: ("sleeve" + side, (span * sign, 0, 0.568), -0.144),
                "hand" + side: ("forearm" + side, (span * sign, 0, 0.424), -0.079),
                "thigh" + side: ("pelvis", (0.053 * sign, 0, 0.49), -0.23),
                "shin" + side: ("thigh" + side, (0.053 * sign, 0, 0.26), -0.222),
                "shoe" + side: ("shin" + side, (0.053 * sign, 0, 0.038), -0.035),
            }
        )
    return result


class Rig:
    def __init__(self, scene, style, actor, role, cue):
        self.scene, self.style, self.actor, self.role, self.cue = (
            scene,
            style,
            actor,
            role,
            cue,
        )
        self.height = actor["height"]
        self.rng = Random(cue["seed"])
        self.phase = self.rng.uniform(0, tau)
        self.span = self.rng.uniform(0.105, 0.127)
        self.width = self.rng.uniform(0.923, 1.055)
        self.bones = bones(self.span)
        data = bpy.data.armatures.new(actor["name"] + " • armature")
        self.obj = bpy.data.objects.new(actor["name"], data)
        scene.collection.objects.link(self.obj)
        self.obj["Role"] = role
        self.obj["Emotion"] = cue["emotion"]
        self.obj["Wardrobe"] = cue["wardrobe"]
        self.obj["Gesture"] = cue["gesture"]
        layer = bpy.context.view_layer
        layer.objects.active = self.obj
        bpy.ops.object.mode_set(mode="EDIT")
        for name, (parent, anchor, size) in self.bones.items():
            bone = data.edit_bones.new(name)
            bone.head = anchor
            bone.tail = Vector(anchor) + Vector((0, 0, size))
            if parent:
                bone.parent = data.edit_bones[parent]
        bpy.ops.object.mode_set(mode="OBJECT")
        data.display_type = "STICK"
        self.obj.scale = (self.height,) * 3
        self.rest = {n: b.matrix_local.copy() for n, b in data.bones.items()}
        self.eyes = []
        self.brows = []
        self.last = {}
        self.outfit()
        if cue.get("art"):
            import portrait

            portrait.build(self)
        else:
            self.face()

    def attach(self, name, data=None, bone=None, loc=ZERO):
        ob = bpy.data.objects.new(name, data)
        self.scene.collection.objects.link(ob)
        if bone:
            ob.parent = self.obj
            ob.parent_type = "BONE"
            ob.parent_bone = bone
            ob.matrix_parent_inverse = (
                Matrix.Translation((0, -abs(self.bones[bone][2]), 0))
                @ self.rest[bone].to_3x3().inverted().to_4x4()
            )
        ob.location = loc
        return ob

    def pose(self, poses, frame):
        # Convert absolute anatomical orientations into Blender's local FK space.
        world = {}
        for name, (parent, _, _) in self.bones.items():
            point, q = poses[name]
            rest = self.rest[name]
            target = (
                Matrix.Translation(point)
                @ q.to_matrix().to_4x4()
                @ rest.to_3x3().to_4x4()
            )
            world[name] = target
            local = rest.inverted()
            if parent:
                local = local @ self.rest[parent] @ world[parent].inverted()
            basis = local @ target
            pb = self.obj.pose.bones[name]
            rot = basis.to_quaternion()
            if name in self.last and self.last[name].dot(rot) < 0:
                rot.negate()
            self.last[name] = rot
            pb.rotation_quaternion = rot
            pb.keyframe_insert("rotation_quaternion", frame=frame, group=name)
            if name == "pelvis":
                pb.location = basis.to_translation()
                pb.keyframe_insert("location", frame=frame, group=name)

    def outfit(self):
        a = self.actor
        coat = a["costume"]
        skin = a["skin"]
        contrast = mix(coat, IVORY, 0.71)
        denim = mix(coat, INK, 0.69)
        leather = mix(coat, "#492D25", 0.74)
        cut = self.cue["wardrobe"]
        x = self.span
        jacket = Shapes(self)
        jacket.loft(
            [
                (-0.104, x * 0.88, 0.071),
                (-0.087, x * 0.87, 0.074),
                (-0.022, x * 0.79, 0.066),
                (0.035, x * 0.77, 0.063),
                (0.106, x * 0.95, 0.072),
                (0.143, x * 1.14, 0.071),
                (0.171, x * 1.01, 0.064),
                (0.187, 0.068, 0.053),
                (0.193, 0.045, 0.042),
            ],
            coat,
        )
        jacket.loft(
            [(0.178, 0.038, 0.038), (0.218, 0.036, 0.035), (0.257, 0.05, 0.042)],
            skin,
            "skin",
        )
        jacket.loft(
            [(0.181, 0.065, 0.058), (0.2, 0.06, 0.051), (0.203, 0.047, 0.044)], contrast
        )
        if cut in ("coat", "suit"):
            c = mix(coat, INK, 0.28)
            for s in (1, -1):
                jacket.line(
                    (0.057 * s, -0.052, 0.18), (0, -0.076, 0.067), 0.016, c, r2=0.006
                )
                jacket.line(
                    (0.034 * s, -0.063, 0.182),
                    (0, -0.075, 0.092),
                    0.011,
                    contrast,
                    r2=0.004,
                )
            if cut == "suit":
                jacket.line(
                    (0, -0.065, 0.182), (0, -0.079, 0.081), 0.009, "#91364C", r2=0.012
                )
        if cut == "hoodie":
            jacket.oval((0, 0.051, 0.15), (0.102, 0.069, 0.068), coat, "cloth")
            for s in (1, -1):
                jacket.line(
                    (s * 0.03, -0.06, 0.18),
                    (s * 0.017, -0.077, 0.094),
                    0.0021,
                    contrast,
                )
        if self.cue["scarf"]:
            jacket.loft(
                [(0.163, 0.072, 0.069), (0.18, 0.08, 0.075), (0.212, 0.062, 0.059)],
                contrast,
            )
            jacket.line(
                (-0.051, -0.059, 0.187),
                (-0.065, -0.064, 0.009),
                0.022,
                contrast,
                r2=0.016,
            )
        if cut == "apron":
            jacket.loft(
                [(-0.135, 0.1, 0.087), (-0.025, 0.096, 0.075), (0.126, 0.068, 0.083)],
                contrast,
            )
            jacket.slab((0, -0.084, -0.03), (0.088, 0.006, 0.049), coat)
        elif cut == "dress":
            jacket.loft(
                [(-0.212, 0.15, 0.126), (-0.124, 0.112, 0.085), (-0.005, 0.094, 0.073)],
                coat,
            )
            jacket.loft([(-0.21, 0.151, 0.127), (-0.2, 0.148, 0.126)], contrast)
        elif cut != "hoodie":
            for z in (0.069, 0.028, -0.013, -0.054):
                jacket.oval((0, -0.070, z), (0.005, 0.004, 0.005), GOLD, "metal")
            jacket.loft([(-0.081, x * 0.88, 0.076), (-0.067, x * 0.88, 0.075)], leather)
        if self.cue.get("pendant"):
            for s in (-1, 1):
                jacket.line(
                    (s * 0.053, -0.068, 0.185),
                    (0, -0.095, 0.094),
                    0.0023,
                    leather,
                    "leather",
                )
            jacket.oval((0, -0.095, 0.081), (0.018, 0.005, 0.018), GOLD, "metal", 22)
            jacket.oval(
                (0, -0.098, 0.081),
                (0.013, 0.005, 0.013),
                mix(coat, IVORY, 0.35),
                "eye",
                22,
            )
        jacket.emit("Wardrobe • " + cut, "chest")
        for s, side in SIDES:
            if self.cue.get("art"):
                import portrait

                portrait.sleeve(self, s, side, coat)
            else:
                Shapes(self).loft(
                    [
                        (-0.181, 0.024, 0.025),
                        (-0.157, 0.031, 0.033),
                        (-0.074, 0.037, 0.039),
                        (-0.018, 0.042, 0.044),
                        (0.012, 0.041, 0.041),
                        (0.036, 0.027, 0.029),
                        (0.042, 0.009, 0.011),
                    ],
                    coat,
                ).emit("Tailored sleeve", "sleeve" + side)
                Shapes(self).loft(
                    [
                        (-0.144, 0.024, 0.024),
                        (-0.115, 0.023, 0.025),
                        (-0.062, 0.029, 0.032),
                        (-0.022, 0.033, 0.034),
                        (0.007, 0.029, 0.03),
                        (0.024, 0.016, 0.017),
                    ],
                    coat,
                ).loft([(-0.144, 0.026, 0.027), (-0.124, 0.026, 0.026)], contrast).emit(
                    "Cuff", "forearm" + side
                )
            hand = Shapes(self).oval((0, 0, -0.024), (0.022, 0.018, 0.034), skin)
            hand.oval((0, 0, 0), (0.018, 0.016, 0.02), skin)
            hand.line(
                (-s * 0.014, -0.003, -0.017),
                (-s * 0.028, -0.007, -0.046),
                0.009,
                skin,
                "skin",
                0.006,
            )
            for i in range(4):
                dx = (i - 1.5) * 0.0093 * s
                end = (dx, -0.01, -0.074 + 0.004 * abs(i - 1))
                if self.cue["gesture"] == "point" and i:
                    end = (dx, -0.022, -0.052)
                hand.line((dx, 0, -0.041), end, 0.006, skin, "skin", 0.0045)
                hand.oval(end, (0.0045,) * 3, skin, n=8)
            hand.emit("Hand", "hand" + side)
            Shapes(self).loft(
                [
                    (-0.251, 0.028, 0.033),
                    (-0.225, 0.037, 0.039),
                    (-0.103, 0.044, 0.052),
                    (-0.04, 0.049, 0.064),
                    (0, 0.05, 0.059),
                    (0.043, 0.032, 0.036),
                ],
                denim,
            ).emit("Trouser", "thigh" + side)
            Shapes(self).loft(
                [
                    (-0.206, 0.03, 0.031),
                    (-0.117, 0.032, 0.033),
                    (-0.068, 0.039, 0.045),
                    (-0.01, 0.037, 0.038),
                    (0.022, 0.03, 0.035),
                ],
                denim,
            ).emit("Trouser hem", "shin" + side)
            shoe = Shapes(self)
            shoe.loft(
                [
                    (-0.045, 0.036, 0.069, 0, -0.024),
                    (-0.036, 0.037, 0.075, 0, -0.024),
                    (-0.017, 0.036, 0.072, 0, -0.022),
                    (0.002, 0.031, 0.049, 0, -0.008),
                    (0.033, 0.031, 0.032, 0, 0),
                    (0.043, 0.035, 0.036, 0, 0),
                ],
                leather,
                "leather",
            )
            shoe.loft(
                [(-0.048, 0.035, 0.071, 0, -0.024), (-0.04, 0.037, 0.074, 0, -0.024)],
                INK,
            )
            shoe.emit("Oxford", "shoe" + side)

    def face(self):
        a = self.actor
        skin, hair = a["skin"], a["hair_color"]
        hair_light = mix(hair, IVORY, 0.23)
        blush = mix(skin, "#AA4533", 0.41)
        cut = a["hair"]
        w = self.width
        mature = self.cue.get("mature", False)
        size = self.rng.uniform(0.0138, 0.016) * (0.78 if mature else 1)
        eyes = self.rng.uniform(0.029, 0.034) * w
        iris = self.rng.choice(("#5A4033", "#616948", "#526381", "#623930"))
        brow = mix(hair, INK, 0.36)
        head = Shapes(self)
        # Chin, jaw, cheeks and temples curve independently.
        head.loft(
            [
                (0, 0.018, 0.02, 0, -0.036),
                (0.009, 0.039 * w, 0.046, 0, -0.022),
                (0.026, 0.058 * w, 0.061, 0, -0.015),
                (0.054, 0.078 * w, 0.075, 0, -0.005),
                (0.076, 0.083 * w, 0.081),
                (0.103, 0.083 * w, 0.081),
                (0.126, 0.081 * w, 0.078),
                (0.148, 0.071 * w, 0.067),
                (0.166, 0.05 * w, 0.051),
                (0.175, 0.024 * w, 0.023),
                (0.178, 0.007, 0.006),
            ],
            skin,
            "skin",
            32,
        )
        head.oval((0, -0.078, 0.061), (0.011, 0.014, 0.013), mix(skin, blush, 0.28))
        head.oval((0, -0.076, 0.071), (0.008, 0.009, 0.018), skin)
        for s in (-1, 1):
            head.oval((s * 0.08 * w, 0.001, 0.066), (0.014, 0.015, 0.024), skin)
            head.oval((s * 0.085 * w, -0.009, 0.066), (0.008, 0.007, 0.015), blush)
            pivot = (s * eyes, -0.075, 0.082)
            eye = Shapes(self)
            eye.oval((0, 0.001, 0), (0.0175, 0.009, size), IVORY, "eye", 22)
            eye.oval(
                (-0.002 * s, -0.006, 0), (0.0094, 0.004, size * 0.839), iris, "eye", 20
            )
            eye.oval(
                (-0.002 * s, -0.0095, 0), (0.006, 0.0026, size * 0.61), INK, "eye", 18
            )
            eye.oval(
                (-0.005 * s, -0.011, 0.004), (0.00255, 0.0016, 0.0025), IVORY, "eye", 10
            )
            eye.oval(
                (0.0009 * s, -0.011, -0.004), (0.0013, 0.001, 0.0013), IVORY, "eye", 8
            )
            ob = eye.emit("Iris & lids", "head", pivot)
            self.eyes.append((s, ob, pivot))
            brow_mesh = Shapes(self)
            brow_mesh.line(
                (-s * 0.013, -0.003, 0),
                (s * 0.004, 0, 0.002),
                0.0033,
                brow,
                "hair",
                0.0037,
            )
            brow_mesh.line(
                (s * 0.004, 0, 0.002),
                (s * 0.016, 0.006, 0.0003),
                0.0037,
                brow,
                "hair",
                0.0012,
            )
            self.brows.append(
                (s, brow_mesh.emit("Brow", "head", (s * eyes, -0.077, 0.105)))
            )
            if mature:
                crease = mix(skin, "#5F3C35", 0.41)
                head.line(
                    (0.018 * s, -0.079, 0.067),
                    (0.042 * s, -0.07, 0.062),
                    0.0011,
                    crease,
                    "skin",
                    0.00056,
                )
                for z in (0.081, 0.076):
                    head.line(
                        (0.046 * s, -0.07, z),
                        (0.057 * s, -0.061, z - 0.004),
                        0.001,
                        crease,
                        "skin",
                        0.00046,
                    )
                if cut != "bare":
                    head.line(
                        (0.072 * w * s, -0.025, 0.142),
                        (0.078 * w * s, -0.029, 0.076),
                        0.016,
                        hair,
                        "hair",
                        0.006,
                    )
            if self.cue["glasses"]:
                points = [
                    (
                        s * eyes + 0.022 * cos(i * tau / 18),
                        -0.092,
                        0.082 + 0.021 * sin(i * tau / 18),
                    )
                    for i in range(19)
                ]
                for p, q in itertools.pairwise(points):
                    head.line(p, q, 0.0017, INK, "metal")
                head.line(
                    (s * (eyes + 0.022), -0.092, 0.084),
                    (s * 0.082 * w, 0, 0.076),
                    0.0017,
                    INK,
                    "metal",
                )
        if self.cue["glasses"]:
            head.line(
                (-0.013, -0.092, 0.085), (0.013, -0.092, 0.085), 0.0017, INK, "metal"
            )
        if self.cue["beard"]:
            head.oval((0, -0.027, 0.014), (0.056, 0.048, 0.031), hair, "hair")
            for s in (-1, 1):
                head.line(
                    (s * 0.032, -0.037, 0.01),
                    (s * 0.072 * w, -0.029, 0.064),
                    0.024,
                    hair,
                    "hair",
                    0.009,
                )
        if cut != "bare":
            head.oval((0, 0.024, 0.106), (0.09 * w, 0.076, 0.086), hair, "hair", 24)
            head.oval((0, -0.001, 0.145), (0.086 * w, 0.082, 0.054), hair, "hair", 26)
            if cut == "coil":
                for i in range(14):
                    p = i * tau / 14
                    head.oval(
                        (
                            0.074 * w * cos(p),
                            0.069 * sin(p),
                            0.146 + 0.014 * sin(3 * p),
                        ),
                        (0.032, 0.035, 0.036),
                        hair,
                        "hair",
                    )
                head.oval((0, 0, 0.182), (0.083, 0.066, 0.033), hair, "hair", 20)
            elif mature and cut == "short":
                for i in range(5):
                    head.oval(
                        (0.033 - 0.013 * i, -0.047 + 0.003 * i, 0.163 + 0.003 * i),
                        (0.023, 0.029, 0.03),
                        hair,
                        "hair",
                        18,
                        Quaternion((0, 1, 0), -0.46),
                    )
            else:
                # Swept fringe and separate, arcing comb lines.
                for i in range(5):
                    x = (i - 2) * 0.023 * w
                    head.oval(
                        (x, -0.057 + 0.004 * abs(i - 2), 0.151 - 0.006 * abs(i - 2)),
                        (0.022, 0.027, 0.041),
                        hair,
                        "hair",
                        18,
                        Quaternion((0, 1, 0), 0.41),
                    )
                    head.line(
                        (x - 0.011, -0.079, 0.136),
                        (x + 0.009, -0.081, 0.164),
                        0.0014,
                        hair_light,
                        "hair",
                        0.0007,
                    )
            if cut == "bun":
                head.oval((0, 0.081, 0.16), (0.053, 0.057, 0.055), hair, "hair", 20)
                head.oval((0, 0.103, 0.179), (0.041, 0.044, 0.039), hair_light, "hair")
            if cut == "bob":
                head.oval((0, 0.049, 0.073), (0.086, 0.064, 0.085), hair, "hair")
                for s in (-1, 1):
                    head.oval(
                        (s * 0.082 * w, 0.006, 0.082),
                        (0.021, 0.063, 0.086),
                        hair,
                        "hair",
                        20,
                    )
        head.emit("Portrait", "head")
        marker = self.attach("Eye line", None, "head", (0, -0.082, 0.082))
        marker["Kinetic face"] = self.role
        marker.empty_display_size = 0.008
        self.lips = (
            Shapes(self)
            .oval((0, 0, 0), (0.015, 0.004, 0.005), "#502D34", "skin", 20)
            .emit("Speech • mouth", "head", (0, -0.076, 0.034))
        )
        self.corners = []
        for s in (-1, 1):
            corner = Shapes(self).line(
                (0, 0, 0), (s * 0.012, 0.002, 0), 0.00195, "#502D34", "skin", 0.0011
            )
            self.corners.append(
                (s, corner.emit("Smile", "head", (0.009 * s, -0.078, 0.034)))
            )

    def expression(self, shot, frame, t, u):
        emotion = self.cue["emotion"]
        # Brow lift, medial brow angle, mouth curve and eye aperture.
        lift, angle, smile, wide = {
            "joy": (0.003, 0.065, 0.52, 0.8),
            "sorrow": (-0.001, 0.34, -0.41, 0.74),
            "doubt": (0.002, 0.24, -0.14, 0.85),
            "surprise": (0.008, -0.01, -0.05, 1.2),
            "fear": (0.005, 0.34, -0.24, 1.19),
            "anger": (-0.006, -0.4, -0.31, 0.8),
            "calm": (0.0, 0.13, 0.17, 0.84),
        }.get(emotion, (0, 0, 0.065, 1))
        intensity = 0.55 + 0.45 * sin(pi * u)
        if hasattr(self, "cheeks"):
            intensity *= self.cue["art"]["expression"]
            self.cheeks.value = smile * intensity
            self.cheeks.keyframe_insert("value", frame=frame)
        for s, brow in self.brows:
            brow.location.z = 0.105 + intensity * (
                lift + (0.005 * s if emotion == "doubt" else 0)
            )
            brow.rotation_euler.y = s * angle * intensity
            brow.keyframe_insert("location", index=2, frame=frame)
            brow.keyframe_insert("rotation_euler", index=1, frame=frame)
        for s, corner in self.corners:
            corner.rotation_euler.y = -s * smile * intensity
            corner.keyframe_insert("rotation_euler", index=1, frame=frame)
        for s, eye, base in self.eyes:
            if hasattr(self, "pupils"):
                pupil = self.pupils[s]
                scan = sin(self.phase + tau * t)
                pupil.location.x = 0.001 * scan
                if self.cue.get("gaze") == "prop":
                    pupil.location.x += 0.003 * self.cue["grip_side"] + 0.0015 * scan
                    pupil.location.z = -0.0009 * (1 + sin(pi * u))
                pupil.keyframe_insert("location", frame=frame)
            else:
                eye.location.x = base[0] + 0.002 * sin(self.phase + tau * t)
            eye.scale.z = wide
            eye.keyframe_insert("location", index=0, frame=frame)
        if frame == 1:
            n = self.scene.frame_end
            for _, eye, _ in self.eyes:
                eye.scale.z = wide
                eye.keyframe_insert("scale", index=2, frame=1)
                blink = round((0.93 + self.phase * 0.23) * 24)
                while blink < n - 4:
                    for f, k in (
                        (blink - 2, wide),
                        (blink, 0.066),
                        (blink + 1, 0.08),
                        (blink + 4, wide),
                    ):
                        eye.scale.z = k
                        eye.keyframe_insert("scale", index=2, frame=f)
                    blink += round(24 * (2.68 + 0.45 * sin(blink)))
            mouth = shot.get("_mouth") or []
            speaking = (
                bool(shot.get("dialogue"))
                and shot.get("speaker", "lead") == self.role
                and shot.get("sound") != "silence"
            )
            # The soundtrack envelope spans the entire shot, including its
            # leading pause. The spoken duration excludes that pause.
            count = len(mouth) or round(
                24 * shot.get("_speech_seconds", shot["seconds"])
            )
            for f in range(n) if speaking else [0]:
                if f < count and speaking:
                    level = (
                        clamp(mouth[f])
                        if f < len(mouth)
                        else (0 if mouth else 0.7 * sin(f * 0.61) ** 2)
                    )
                else:
                    level = 0
                if hasattr(self, "jaw"):
                    cues = shot.get("_visemes", [])
                    cue = cues[f] if speaking and f < len(cues) else "B"
                    level *= {
                        "A": 0.06,
                        "E": 0.58,
                        "F": 0.53,
                        "G": 0.19,
                        "H": 0.24,
                    }.get(cue, 1)
                    self.lips.scale.x = {"F": 0.48, "E": 0.67, "C": 1.17}.get(cue, 1)
                    self.lips.keyframe_insert("scale", index=0, frame=f + 1)
                    self.jaw.value = level
                    self.jaw.keyframe_insert("value", frame=f + 1)
                self.lips.scale.z = (
                    0.36
                    + 2.22 * level
                    + (0.88 if emotion in ("fear", "surprise") else 0)
                )
                self.lips.location.z = 0.034 - 0.005 * level
                self.lips.keyframe_insert("scale", index=2, frame=f + 1)
                self.lips.keyframe_insert("location", index=2, frame=f + 1)


def prop_mesh(rig, kind):
    prop = Shapes(rig)
    if kind == "watch":
        prop.oval((0, 0, 0), (0.031, 0.009, 0.031), GOLD, "metal", 24)
        prop.oval((0, -0.004, 0), (0.027, 0.008, 0.027), IVORY, "ceramic", 24)
        for x, z in ((-0.009, 0.012), (0.015, 0.014)):
            prop.line((0, -0.012, 0), (x, -0.012, z), 0.0014, INK, "metal")
        prop.oval((0, 0, 0.032), (0.005, 0.004, 0.005), GOLD, "metal")
    elif kind == "key":
        prop.oval((0, 0, 0.015), (0.015, 0.004, 0.016), GOLD, "metal")
        prop.line((0, 0, 0.009), (0, 0, -0.042), 0.003, GOLD, "metal")
        for z in (-0.031, -0.04):
            prop.line((0, 0, z), (0.011, 0, z), 0.003, GOLD, "metal")
    elif kind == "cup":
        prop.loft(
            [(-0.031, 0.023, 0.023), (0.026, 0.03, 0.03), (0.03, 0.03, 0.03)],
            IVORY,
            "ceramic",
        )
        prop.oval((0, 0, 0.03), (0.027, 0.027, 0.001), "#533020", "ceramic")
        prop.oval((0.03, 0, 0.001), (0.017, 0.005, 0.019), IVORY, "ceramic")
    elif kind == "ball":
        prop.oval((0, 0, 0), (0.051,) * 3, "#D04927", "leather", 24)
    elif kind == "letter":
        prop.slab((0, 0, 0), (0.104, 0.004, 0.067), IVORY)
        for s in (-1, 1):
            prop.line((s * 0.051, -0.003, 0.032), (0, -0.003, 0), 0.001, "#B57645")
        prop.oval((0, -0.004, 0), (0.007, 0.002, 0.007), "#AC2E32")
    elif kind == "phone":
        prop.slab((0, 0, 0), (0.043, 0.008, 0.086), INK, "metal")
        prop.slab((0, -0.005, 0), (0.038, 0.002, 0.074), "#80C5DE", "eye")
    elif kind == "book":
        prop.slab((0, 0, 0), (0.083, 0.024, 0.111), IVORY)
        for s in (-1, 1):
            prop.slab((0, s * 0.013, 0), (0.091, 0.003, 0.118), "#6C3428")
        prop.slab((-0.044, 0, 0), (0.006, 0.029, 0.118), "#6C3428")
        prop.slab((0, -0.015, 0.02), (0.053, 0.002, 0.006), GOLD, "metal")
    elif kind == "box":
        prop.slab((0, 0, 0), (0.117, 0.093, 0.103), "#DA7540")
        prop.slab((0, 0, 0), (0.011, 0.095, 0.105), GOLD)
        prop.slab((0, 0, 0), (0.119, 0.095, 0.011), GOLD)
    elif kind == "flower":
        prop.line((0, 0, -0.034), (0.012, 0, 0.075), 0.0025, "#33704B")
        for i in range(8):
            p = tau * i / 8
            prop.oval(
                (0.012 + cos(p) * 0.013, 0, 0.075 + sin(p) * 0.013),
                (0.01, 0.005, 0.01),
                "#EE5F48",
            )
        prop.oval((0.012, -0.004, 0.075), (0.01, 0.007, 0.01), GOLD)
    ob = prop.emit("Hand prop • " + kind)
    if rig.cue.get("prop_id"):
        ob["Kinetic instance"] = rig.cue["prop_id"]
    ob.scale = (rig.height,) * 3
    return ob


def clip_pose(clip, seconds, sign):
    poses = clip["poses"]
    step = min(len(poses) - 1, seconds * clip["fps"])
    a = int(step)
    b = min(a + 1, len(poses) - 1)
    start = 0 if sign == 1 else 6
    points = [
        Vector(poses[a][i]).lerp(Vector(poses[b][i]), step - a)
        for i in range(start, start + 6)
    ]
    return [(points[i + 1] - points[i]).normalized() for i in (0, 1, 3, 4)]


def aim(direction):
    return (
        DOWN.rotation_difference(direction.normalized())
        if direction.length
        else IDENTITY
    )


def key(obj, field, value, f):
    setattr(obj, field, value)
    obj.keyframe_insert(field, frame=f)


def action_position(shot, t):
    timing = shot.get("timing")
    u = 1 - (1 - t) ** 2 if timing == "early" else t * t if timing == "late" else t
    if shot.get("action") == "arrive":
        return 1 - (1 - u) ** 2
    if shot.get("action") == "depart":
        return u * u
    return u


def animate(rig, shot, width, pair, side, partner, prop):
    cue = {
        "front": False,
        "delay": 0,
        "two_arms": False,
        "quick": False,
        "repeated": False,
        **rig.cue,
    }
    h = rig.height
    exchange = bool(cue["exchange"])
    gesture = cue["gesture"]
    seated = cue["gait"] == "sit"
    walk = cue["gait"] in ("walk", "run") and not exchange
    run = cue["gait"] == "run"
    front = cue["front"]
    focus = pair and not front and shot.get("performer") != "both"
    facing = side if focus else (-1 if shot.get("placement") == "right" else 1)
    yaw = radians(
        (85 if walk else 9 if front else 58 if pair else 18)
        * (side if front and not walk else facing)
    )
    orientation = Quaternion((0, 0, 1), yaw)
    rig.obj.rotation_euler.z = yaw
    hand_sign = cue.get("grip_side", -side if pair else facing)
    if cue.get("prop_id"):
        suffix = dict(SIDES)[hand_sign]
        marker = rig.attach("Grip", None, "hand" + suffix, cue["grip_point"])
        marker["Grip"] = cue["prop_id"]
    center = Vector((-0.46 * side if pair else 0, 0, 0))
    distance = min(width * 0.34, 0.46 if focus else 2.5 if pair else 3.2) if walk else 0
    stride = 0.62 if run else 0.49
    cycles = distance / (stride * h)
    if front and pair:
        center.x = -side * min(0.54, width * 0.185)
    if exchange:
        center.x = -side * min(h, partner.height) * 0.255
    if seated:
        chair = Shapes(rig).slab(
            (0, 0.015, 0.241),
            (0.251, 0.182, 0.034),
            mix(rig.actor["costume"], INK, 0.7),
        )
        for sign, _ in SIDES:
            for j in (-1, 1):
                chair.line(
                    (sign * 0.098, 0.015 + j * 0.067, 0),
                    (sign * 0.087, 0.015 + j * 0.06, 0.243),
                    0.009,
                    INK,
                )
        seat = chair.emit("Stool")
        seat.scale = (h,) * 3
        seat.location = center
        seat.rotation_euler.z = yaw
    frames = rig.scene.frame_end
    clip = cue.get("clip")
    if clip:
        rig.obj["Capture"] = clip["name"]
    every = 2 if clip or walk or exchange or front else 4
    for frame in sorted({*range(1, frames + 1, every), frames}):
        t = (frame - 1) / (frames - 1)
        seconds = (frame - 1) / 24
        u = action_position(shot, t)
        delay = cue["delay"]
        u = max(0, (u - delay) / (1 - delay))
        rhythm = (
            tau * max(1, round(shot["seconds"] * (1.45 if cue["quick"] else 0.69))) * u
        )
        speed = cue.get("art", {}).get("gesture_speed", 1)
        if exchange:
            speed = shot.get("art", {}).get("gesture_speed", 1)
        attack = ease((u - 0.43) * speed / 0.32 + 1)
        release = ease((u - 0.63) * speed / 0.32)
        accent = attack - release
        breath = sin(tau * seconds / 3.56 + rig.phase)
        wave = tau * cycles * u
        step = sin(wave)
        shift = sin(tau * seconds / 5.17 + rig.phase)
        x = sin(yaw) * (u - 0.5) * distance
        world = center + Vector((x, -cos(yaw) * (u - 0.5) * distance, 0))
        key(rig.obj, "location", world, frame)
        bob = (0.02 if run else 0.009) * step**2 if walk else 0
        pelvis = Vector(
            (0.005 * shift, 0, 0.31 if seated else 0.49 + 0.0016 * breath - bob)
        )
        bend = 0
        if gesture == "bow":
            bend = ease((u - 0.11) / 0.45)
        elif gesture == "recover":
            bend = 1 - ease(u / 0.53)
        lean = 0.63 * bend + (0.099 if run else 0.042 if gesture == "reach" else 0)
        if gesture in ("conduct", "sweep", "raise"):
            shift += accent * 2.5 * side * sin(rhythm - 0.38)
        torso = Quaternion((1, 0, 0), lean + 0.012 * breath) @ Quaternion(
            (0, 1, 0), 0.017 * shift
        )
        chest = pelvis + Vector((0, 0, 0.09))
        head = chest + torso @ Vector((0, 0, 0.227))
        nod = 0.31 * sin(pi * clamp((u - 0.18) / 0.48)) ** 2 if gesture == "nod" else 0
        pitch = nod + 0.17 * bend + (0.07 * accent if cue["emotion"] == "sorrow" else 0)
        if focus:
            pitch += max(-0.31, min(0.31, (h - partner.height) * 0.7))
        glance = 0.54 * accent * side if gesture == "turn" else 0
        if focus:
            glance += 0.28 * side
        if front and pair and gesture == "recover":
            glance += 0.65 * side * ease((u - 0.4) / 0.45)
        if front and pair and gesture == "conduct":
            glance += side * 0.38 * accent
        if cue.get("gaze") == "prop":
            pitch += 0.21 + 0.085 * accent
            glance += hand_sign * 0.105
        head_rot = (
            torso
            @ Quaternion((0, 0, 1), glance + 0.033 * shift)
            @ Quaternion((1, 0, 0), pitch + 0.024 * breath)
            @ Quaternion((0, 1, 0), 0.055 * accent * side)
        )
        poses = {
            "pelvis": (pelvis, IDENTITY),
            "chest": (chest, torso),
            "head": (head, head_rot),
        }
        for s, suffix in SIDES:
            motion = clip_pose(clip, seconds, s) if clip else None
            hip = pelvis + Vector((0.053 * s, 0, 0))
            # A stance foot moves backward in local coordinates as the actor
            # advances by exactly that distance. The other foot clears the floor.
            along = 0
            lift = 0
            if walk:
                phase = (cycles * u + 0.25 + (0.5 if s < 0 else 0)) % 1
                if phase < 0.5:
                    along = (phase - 0.25) * stride
                else:
                    swing = (phase - 0.5) * 2
                    along = (0.25 - 0.5 * ease(swing)) * stride
                    lift = (0.135 if run else 0.059) * sin(pi * swing) ** 2
            if cue["gait"] == "march":
                lift = 0.165 * accent * max(0, s * sin(rhythm))
                along = -lift * 0.68
            ankle = Vector((0.059 * s, -0.209 if seated else along, 0.048 + lift))
            knee, ankle = two_bone(hip, ankle, (0, -1, 0), 0.23, 0.222)
            if motion and motion[2].length and motion[3].length:
                knee = hip + motion[2] * 0.23
                ankle = knee + motion[3] * 0.222
            poses["thigh" + suffix] = (hip, aim(knee - hip))
            poses["shin" + suffix] = (knee, aim(ankle - knee))
            poses["shoe" + suffix] = (ankle, Quaternion((1, 0, 0), lift * 0.57))
            shoulder = chest + torso @ Vector((s * rig.span, 0, 0.149))
            wrist = shoulder + Vector((s * 0.028, -0.055, -0.296))
            if walk:
                wrist += Vector(
                    (
                        0,
                        -s * step * (0.192 if run else 0.097),
                        0.16 if run else 0.026 * step**2,
                    )
                )
            if seated:
                wrist = Vector((s * 0.119, -0.193, 0.377))
            pole = (s * 0.49, 0.19, -1)
            if gesture == "sleeve":
                goal = Vector(
                    (-0.09 * hand_sign, -0.174, 0.58 if s == hand_sign else 0.66)
                )
                if s == hand_sign:
                    goal.z += accent * 0.04
                wrist = wrist.lerp(goal, accent)
                shoulder.z += 0.018 * accent
            if s == hand_sign:
                if cue.get("gaze") == "prop" and not exchange:
                    wrist = Vector((s * 0.061, -0.218, 0.666 + 0.03 * accent))
                elif exchange and cue.get("art") and cue["exchange"] == "take":
                    wrist = Vector((s * 0.061, -0.218, 0.666))
                elif cue["prop"]:
                    wrist = Vector((s * 0.067, -0.211, 0.569 + 0.066 * accent))
                if exchange:
                    if cue["exchange"] == "take":
                        wrist = Vector((s * 0.119, -0.054, 0.435)).lerp(wrist, attack)
                    else:
                        wrist = wrist.lerp(Vector((s * 0.119, -0.054, 0.435)), release)
                    # Solve toward one world-space grip; both hands rendezvous
                    # during the same short hold, then separate.
                    target = Vector(
                        (
                            0,
                            -0.166 * min(h, partner.height),
                            0.65 * min(h, partner.height),
                        )
                    )
                    target = orientation.inverted() @ (target - world) / h
                    wrist = wrist.lerp(
                        target + (shoulder - target).normalized() * 0.05, accent
                    )
                elif gesture in ("reach", "point"):
                    wrist = wrist.lerp(
                        shoulder
                        + Vector(
                            (-0.044 * s, -0.29, -0.053 if gesture == "reach" else 0.009)
                        ),
                        accent,
                    )
                elif gesture == "wave":
                    wrist = wrist.lerp(
                        shoulder
                        + Vector(
                            (s * (0.108 + 0.041 * sin(4 * tau * u)), -0.102, 0.082)
                        ),
                        accent,
                    )
                    pole = (s * 0.46, 0.12, -1)
            if (s == hand_sign or cue["two_arms"]) and gesture in (
                "sweep",
                "conduct",
                "raise",
                "lower",
            ):
                # Lead with the elbow, then articulate a separate wrist path.
                # Keep the inside hands from crossing the other actor's face.
                swing = (
                    sin(rhythm)
                    if cue["quick"] or cue["repeated"]
                    else sin(pi * (2 * u - 0.5))
                )
                amplitude = 0.095 if pair and s == side else 0.235
                portrait = shot.get("framing") == "close" and not pair
                if portrait:
                    # Keep a sweeping hand in shot on the short side of a
                    # deliberately off-centre portrait.
                    amplitude = 0.073 if s == -facing else 0.158
                if gesture == "sweep":
                    target = Vector(
                        (
                            s
                            * amplitude
                            * (0.76 + 0.24 * cos(rhythm) if cue["repeated"] else 1),
                            -0.131,
                            0.095 + 0.058 * swing if portrait else 0.132 * swing,
                        )
                    )
                elif gesture == "conduct":
                    target = Vector(
                        (
                            s * (0.014 + 0.089 * cos(rhythm)),
                            -0.177 - 0.04 * cos(rhythm),
                            0.091 + 0.061 * swing
                            if portrait
                            else 0.009 + 0.133 * swing,
                        )
                    )
                else:
                    target = Vector((s * 0.053, -0.113, 0.154 + 0.04 * swing))
                strength = 1 - ease(u / 0.85) if gesture == "lower" else accent
                wrist = wrist.lerp(shoulder + target, strength)
            if gesture in ("bow", "recover"):
                wrist += Vector((s * 0.012, -0.036, 0.015)) * bend
            elbow, wrist = two_bone(shoulder, wrist, pole, 0.161, 0.144)
            if motion and motion[0].length and motion[1].length:
                elbow = shoulder + motion[0] * 0.161
                wrist = elbow + motion[1] * 0.144
            arm = aim(elbow - shoulder)
            lower = aim(wrist - elbow)
            hand = lower
            if s == hand_sign and exchange:
                hand = lower.slerp(aim(target - wrist), accent)
            poses["sleeve" + suffix] = (shoulder, arm)
            poses["forearm" + suffix] = (elbow, lower)
            poses["hand" + suffix] = (wrist, hand)
            if prop is not None and s == hand_sign:
                active = not exchange or (
                    u <= 0.52 if cue["exchange"] == "give" else u > 0.52
                )
                if active:
                    hold = wrist + hand @ Vector(
                        cue.get("grip_point", (0, -0.006, -0.05))
                    )
                    key(prop, "location", world + orientation @ hold * h, frame)
                    key(
                        prop,
                        "rotation_euler",
                        (0, 0, yaw * (0.35 if not exchange else 0)),
                        frame,
                    )
        rig.pose(poses, frame)
        rig.expression(shot, frame, t, u)


def build(scene, shot, job, width):
    """Build and key the actors in the current Blender shot scene."""
    roles = ("lead", "partner") if shot["subject"] == "pair" else (shot["subject"],)
    rigs = [
        Rig(
            scene,
            job.get("style", "original"),
            job["cast"][int(role == "partner")],
            role,
            shot["performance"][role],
        )
        for role in roles
    ]
    pair = len(rigs) == 2
    shared = None
    for i, rig in enumerate(rigs):
        kind = rig.cue["prop"]
        prop = None
        if kind:
            if rig.cue["exchange"]:
                if shared is None:
                    shared = prop_mesh(rig, kind)
                prop = shared
            else:
                prop = prop_mesh(rig, kind)
        animate(
            rig,
            shot,
            width,
            pair,
            1 if i == 0 else -1,
            rigs[1 - i] if pair else None,
            prop,
        )
    return [r.obj for r in rigs]
