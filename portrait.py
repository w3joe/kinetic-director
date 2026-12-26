"""Original human adapter. All lengths are fractions of standing height."""

import itertools
from math import cos, exp, pi, sin, tau

import bpy

from cast_scene import INK, IVORY, Shapes, mix


def sleeve(rig, s, side, coat):
    # One continuous weighted tube. Dual quaternion skinning preserves elbow volume.
    rings = [
        (0.424, 0.025),
        (0.429, 0.027),
        (0.446, 0.027),
        (0.45, 0.024),
        (0.49, 0.03),
        (0.533, 0.034),
        (0.545, 0.033),
        (0.557, 0.036),
        (0.568, 0.035),
        (0.577, 0.037),
        (0.59, 0.034),
        (0.601, 0.036),
        (0.655, 0.037),
        (0.707, 0.044),
        (0.73, 0.044),
        (0.749, 0.038),
        (0.764, 0.023),
        (0.767, 0.005),
    ]
    g = Shapes(rig)
    g.loft([(z, r, r * 1.08, s * rig.span, 0) for z, r in rings], coat)
    ob = g.emit("Sleeve • weighted" + side)
    ob.parent = rig.obj
    for name in ("sleeve", "forearm"):
        group = ob.vertex_groups.new(name=name + side)
        for v in ob.data.vertices:
            f = min(1, max(0, (v.co.z - 0.536) / 0.064))
            group.add([v.index], f if name == "sleeve" else 1 - f, "REPLACE")
    mod = ob.modifiers.new("Elbow volume", "ARMATURE")
    mod.object = rig.obj
    mod.use_deform_preserve_volume = True


def kit(r):
    c = r.actor["costume"]
    trim = mix(c, INK, 0.39)
    g = Shapes(r)
    if r.cue["pack"]:
        g.slab((0, 0.101, 0.058), (0.192, 0.107, 0.254), trim)
        g.slab((0, 0.16, 0.038), (0.154, 0.025, 0.121), c)
        for s in (-1, 1):
            x = 0.078 * s
            for y, z, a, b in [
                (0.12, 0.165, 0, 0.187),
                (0, 0.187, -0.059, 0.166),
                (-0.059, 0.166, -0.067, 0.097),
                (-0.067, 0.097, -0.054, 0.015),
                (-0.054, 0.015, 0.082, -0.027),
            ]:
                g.line((x, y, z), (x, a, b), 0.014, trim)
            g.slab((x, -0.079, 0.093), (0.027, 0.009, 0.024), INK, "metal")
            g.slab((x, -0.084, 0.093), (0.02, 0.003, 0.01), trim)
            g.slab((x * 0.49, -0.07, 0.071), (0.052, 0.008, 0.057), c)
            g.slab((x * 0.49, -0.075, 0.092), (0.055, 0.006, 0.017), trim)
        g.emit("Webbing and pack", "chest")


def groom(r, w, hair):
    a = r.cue["art"]
    length = a["hair_length"]
    cap = r.cue["cap"]
    g = Shapes(r)
    if not length and not cap:
        return
    # Contoured hairline with a lower nape and swept, tapered guide curves.
    g.loft(
        [
            (0.057, 0.067 * w, 0.047, 0, 0.035),
            (0.093, 0.081 * w, 0.066, 0, 0.021),
            (0.126, 0.081 * w, 0.083, 0, 0.005),
            (0.149, 0.074 * w, 0.078, 0, 0.006),
            (0.17, 0.053 * w, 0.059, 0, 0.006),
            (0.181, 0.027 * w, 0.03, 0, 0.006),
            (0.185, 0.003, 0.004),
        ],
        hair,
        "hair",
        48,
    )
    if not cap:
        for p in g.vertices:
            if p.y < 0 and 0.09 < p.z < 0.15:
                p.z += 0.008 * (1 - abs(p.x) / 0.082) + 0.003 * sin(p.x * 90)
    if cap:
        c = r.actor["costume"]
        g.loft(
            [
                (0.115, 0.086 * w, 0.091),
                (0.125, 0.087 * w, 0.092),
                (0.165, 0.083 * w, 0.088),
                (0.177, 0.069 * w, 0.073),
                (0.181, 0.008, 0.01),
            ],
            c,
            "cloth",
            48,
        )
        g.oval(
            (0, -0.081, 0.119),
            (0.075 * w, 0.057, 0.006),
            mix(c, INK, 0.24),
            "cloth",
            42,
        )
        g.slab((0, -0.092, 0.143), (0.029, 0.003, 0.022), mix(c, INK, 0.45))
    g.emit("Crown", "head")
    if cap or not length:
        return
    for j in range(3):
        curve = bpy.data.curves.new("Groom", "CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = 0.0017 + length * 0.007
        curve.bevel_resolution = 2
        from cast_scene import material

        curve.materials.append(material(r.style, mix(hair, IVORY, 0.067 * j), "hair"))
        for i in range(55):
            ang = tau * (i + r.rng.random()) / 55
            strand = curve.splines.new("NURBS")
            strand.points.add(5)
            bend = length * r.rng.uniform(0.65, 1.05)
            for k, p in enumerate(strand.points):
                u = k / 5
                v = 0.42 + u * (0.78 + 0.17 * sin(ang) + bend * 0.42)
                # Sweep across the crown, then fall behind the ears as length increases.
                flow = max(0, length - 0.18)
                curl = flow * (0.45 + 0.55 * abs(cos(ang)))
                v -= curl * u * (0.49 + 0.44 * sin(ang))
                fall = flow * u * u * max(0, sin(ang)) ** 2
                p.co = (
                    w * (0.083 * cos(ang + curl * u) * cos(v) + 0.062 * bend * u),
                    0.089 * sin(ang) * cos(v) + 0.003 + 0.029 * bend * u + 0.027 * fall,
                    0.092
                    + 0.091 * sin(v)
                    + bend * (0.044 * sin(pi * u) + 0.024 * u)
                    - 0.145 * fall
                    - 0.06 * flow * u * u,
                    1,
                )
                p.radius = (1 - u**3) * r.rng.uniform(0.83, 1.1) + 0.02
            strand.order_u = 3
            strand.use_endpoint_u = True
        r.attach("Swept locks", curve, "head")


def build(r):
    a = r.cue["art"]
    skin = r.actor["skin"]
    hair = r.actor["hair_color"]
    w = r.width * a["head_width"]
    jaw = a["jaw"]
    eye = 0.029 * w
    size = min(0.021 * w, 0.016 * a["eye_size"]) * r.rng.uniform(0.95, 1.03)

    def bump(x, z, c, h):
        return exp(-((x / c) ** 2) - (z / h) ** 2)

    g = Shapes(r)
    sections = [
        (0, 0.013, 0.021, -0.039),
        (0.006, 0.029, 0.035, -0.032),
        (0.014, 0.039 + 0.009 * jaw, 0.048, -0.025),
        (0.032, 0.049 + 0.015 * jaw, 0.062, -0.014),
        (0.06, 0.071, 0.078, 0),
        (0.083, 0.077, 0.082, 0.002),
        (0.112, 0.079, 0.082, 0.004),
        (0.138, 0.074, 0.076, 0.006),
        (0.156, 0.062, 0.068, 0.006),
        (0.172, 0.038, 0.044, 0.007),
        (0.178, 0.01, 0.015, 0.008),
    ]
    rows = []
    for start, end in itertools.pairwise(sections):
        for i in range(8):
            z, x, y, off = [l + (b - l) * i / 8 for l, b in zip(start, end)]
            rows.append((z, x * w, y, 0, off))
    g.loft(rows, skin, "skin", 96)
    for p in g.vertices:
        x, y, z = p
        if y < -0.02:
            p.y -= (
                0.013 * bump(x, z - 0.06, 0.012, 0.009)
                + 0.01 * bump(x, z - 0.073, 0.009, 0.023)
                + 0.006 * bump(abs(x) - 0.009, z - 0.057, 0.005, 0.005)
                + 0.005 * bump(x, z - 0.034, 0.024, 0.012)
                + 0.004 * bump(abs(x) - 0.04, z - 0.059, 0.019, 0.014)
                + 0.004 * bump(abs(x) - eye, z - 0.101, 0.022, 0.009)
                - 0.004 * bump(abs(x) - eye, z - 0.082, 0.018, 0.011)
            )
    head = g.emit("Portrait", "head")
    head.shape_key_add(name="Basis")
    r.jaw = head.shape_key_add(name="Speech")
    r.cheeks = head.shape_key_add(name="Smile")
    r.cheeks.slider_min = -1
    for v, c in zip(r.jaw.data, r.cheeks.data):
        x, y, z = v.co
        if y < 0:
            v.co.z -= 0.011 * bump(x, z - 0.019, 0.036, 0.021)
            c.co.z += 0.006 * bump(abs(x) - 0.023, z - 0.04, 0.021, 0.021)
            c.co.y -= 0.002 * bump(abs(x) - 0.036, z - 0.054, 0.016, 0.016)
    detail = Shapes(r)
    blush = mix(skin, "#962F24", 0.34)
    dark = mix(skin, "#521D18", 0.85)
    iris = r.rng.choice(("#573B2C", "#583728", "#654234", "#514532"))
    r.corners = []
    r.pupils = {}
    for s in (-1, 1):
        detail.oval((s * 0.076 * w, 0, 0.071), (0.014, 0.014, 0.026), skin, "skin", 24)
        detail.oval(
            (s * 0.079 * w, -0.01, 0.071), (0.009, 0.005, 0.018), blush, "skin", 20
        )
        detail.oval((s * 0.007, -0.091, 0.0565), (0.0028, 0.0014, 0.0015), dark, "skin")
        x = s * eye
        pivot = (x, -0.074, 0.082)
        e = Shapes(r)
        e.oval((0, 0, 0), (size, 0.007, size * 0.59), IVORY, "eye", 36)
        pupil = Shapes(r)
        dx = -s * 0.001
        dz = -size * 0.1 if r.cue.get("gaze") == "prop" else 0
        for y, rad, color in [
            (-0.0059, 0.52, INK),
            (-0.0068, 0.46, iris),
            (-0.0077, 0.32, INK),
        ]:
            pupil.oval((dx, y, dz), (size * rad, 0.0018, size * rad), color, "eye", 32)
        pupil.oval(
            (dx - 0.0027, -0.0097, dz + 0.0033),
            (0.00186, 0.0009, 0.00186),
            IVORY,
            "eye",
        )
        for upper in (1, -1):
            for i in range(12):

                def lid(k, upper=upper):
                    v = k * pi / 12
                    return (
                        size * cos(v),
                        -0.001 - 0.004 * sin(v),
                        upper * size * (0.57 if upper > 0 else 0.48) * sin(v),
                    )

                e.line(
                    lid(i),
                    lid(i + 1),
                    0.00155 if upper == 1 else 0.001,
                    hair if upper == 1 else blush,
                    "skin",
                )
        ob = e.emit("Lids and cornea", "head", pivot)
        ob.rotation_euler.z = 0.3 * s
        r.eyes.append((s, ob, pivot))
        iris_group = pupil.emit("Gaze")
        iris_group.parent = ob
        r.pupils[s] = iris_group
        b = Shapes(r)
        b.line(
            (-0.016 * s, -0.003, 0),
            (0.003 * s, -0.002, 0.003),
            0.0033,
            hair,
            "hair",
            0.004,
        )
        b.line(
            (0.003 * s, -0.002, 0.003),
            (0.02 * s, 0.005, -0.002),
            0.004,
            hair,
            "hair",
            0.001,
        )
        r.brows.append((s, b.emit("Brow", "head", (x, -0.078, 0.105))))
        corner = Shapes(r).line(
            (0, 0, 0), (0.012 * s, 0.002, 0), 0.0017, dark, "skin", 0.0006
        )
        r.corners.append(
            (s, corner.emit("Lip corner", "head", (0.009 * s, -0.081, 0.034)))
        )
    detail.emit("Ears and nostrils", "head")
    lip = Shapes(r).oval((0, 0, 0), (0.014, 0.003, 0.0046), "#491C20", "skin", 32)
    lip.oval((0, -0.0005, -0.004), (0.012, 0.0022, 0.0016), blush, "skin", 24)
    r.lips = lip.emit("Visemes", "head", (0, -0.081, 0.034))
    groom(r, w, hair)
    kit(r)
    r.attach("Eye line", None, "head", (0, -0.082, 0.082))["Kinetic face"] = r.role
