"""Shot-local geometry and material adapters. Runs inside Blender."""

import json
from math import cos, radians, sin, tau

from mathutils import Vector

from world_scene import Batch, _mesh


def grove(scene, spec):
    a = spec["art"]
    seed = spec["world"]["seed"]
    g = Batch(seed)
    r = g.rng
    g.box("moss", 0, 8, -0.09, 50, 40, 0.15)
    for j in range(3):
        for i in range(22):
            x = (i - 11) * 1.2 + r.random()
            y = 4.9 + 4 * j + r.random() * 3
            size = r.uniform(0.075, 0.39)
            g.disc("walnut" if j == 0 else "fern", x, y, 4, size, 8, size * 0.52, n=9)
            g.disc("oak", x, y, 0.45, size * 1.8, 0.9, size, n=9)
    _mesh(scene, "Forest • understory", g, spec, "natural")
    for layer in range(4):
        g = Batch(seed + layer + 1)
        r = g.rng
        for i in range(round(110 * a["foliage"])):
            x = r.uniform(-9, 9)
            y = r.uniform(4.2, 12)
            if layer == 0:
                x = r.choice([-1, 1]) * r.uniform(2.95, 6)
                y = r.uniform(-1, 4)
            z = r.uniform(2.35, 5.2) if layer > 1 else 0
            scale = a["plant_scale"] * r.uniform(0.39, 1.65) * (1 if layer < 2 else 1.6)
            for j in range(12):
                ang = tau * (j + r.random()) / 12
                dx, dy = cos(ang), sin(ang)
                size = scale * r.uniform(0.43, 1.12)
                width = size * r.uniform(0.06, 0.24)
                top = size * r.uniform(0.2, 1.28)
                pts = []
                faces = []
                steps = round(6 - 3 * a["faceting"])
                for k in range(steps + 1):
                    t = k / steps
                    w = width * sin(3.14 * t)
                    for side in (-1, 0, 1):
                        pts.append(
                            (
                                x + dx * t * size + dy * w * side,
                                y + dy * t * size - dx * w * side,
                                z
                                + top * (t + 0.3 * sin(t * 3.14))
                                - abs(side) * 0.52 * w,
                            )
                        )
                    if k:
                        b = k * 3
                        faces.extend(
                            [(b - 3, b - 2, b + 1, b), (b - 2, b - 1, b + 2, b + 1)]
                        )
                g.add(r.choice(["leaf", "leaf", "fern", "moss"]), pts, faces)
        ob = _mesh(scene, "Fronds", g, spec, "natural")
        if ob:
            for f in range(1, scene.frame_end + 27, 26):
                ob.rotation_euler.y = a["wind"] * 0.005 * sin(f * 0.05 + layer)
                ob.keyframe_insert("rotation_euler", frame=f, index=1)


def dress(mat, a, pattern):
    tree = mat.node_tree
    if not tree:
        return
    nodes = tree.nodes
    link = tree.links.new
    new = nodes.new
    bs = nodes.get("Principled BSDF")
    if not bs:
        return
    base = bs.inputs["Base Color"]
    if a["clay"]:
        for e in list(base.links):
            tree.links.remove(e)
        base.default_value = (0.44, 0.42, 0.38, 1)
        bs.inputs["Metallic"].default_value = 0
        bs.inputs["Roughness"].default_value = 0.8
        bs.inputs["Emission Strength"].default_value = 0
        return
    # CUDA on GB10 with Blender 5.3 loses skin and occluding geometry with SSS.
    if mat.name.startswith("Tidal water"):
        tex = next((n for n in nodes if n.type == "TEX_NOISE"), None)
        if tex:
            tex.inputs["Scale"].default_value = 1.15 / a["wave_scale"]
    if mat.name.startswith("hair"):
        bs.inputs["Roughness"].default_value = 0.69
    if mat.name.startswith("skin"):
        bs.inputs["Specular IOR Level"].default_value = 0.25
    if mat.name.startswith(("cloth", "Set", "skin")):
        bs.inputs["Roughness"].default_value = a["roughness"]
    src = base.links[0].from_socket if base.is_linked else None
    if src is None:
        color = new("ShaderNodeRGB")
        color.outputs[0].default_value = base.default_value
        src = color.outputs[0]
    if mat.name.startswith("cloth"):
        tex = new("ShaderNodeTexCoord")
        bump = new("ShaderNodeBump")
        noise = new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 540 / a["fabric_scale"]
        link(tex.outputs["Object"], noise.inputs[0])
        link(noise.outputs[0], bump.inputs["Height"])
        bump.inputs["Strength"].default_value = 0.23 + 0.46 * a["wear"]
        bump.inputs["Distance"].default_value = 0.00075
        link(bump.outputs[0], bs.inputs["Normal"])
        if pattern:
            snap = new("ShaderNodeVectorMath")
            snap.operation = "SNAP"
            snap.inputs[1].default_value = (0.004 * a["fabric_scale"],) * 3
            link(tex.outputs["Object"], snap.inputs[0])
            spots = new("ShaderNodeTexNoise")
            spots.inputs["Scale"].default_value = 37 / a["fabric_scale"]
            link(snap.outputs[0], spots.inputs[0])
            ramp = new("ShaderNodeValToRGB")
            ramp.color_ramp.interpolation = "CONSTANT"
            ramp.color_ramp.elements[0].color = (0.22, 0.29, 0.2, 1)
            for stop, rgb in [
                (0.39, (0.56, 0.62, 0.57)),
                (0.5, (1, 1, 1)),
                (0.59, (1.56, 1.4, 1.13)),
            ]:
                ramp.color_ramp.elements.new(stop).color = (*rgb, 1)
            link(spots.outputs[0], ramp.inputs[0])
            tint = new("ShaderNodeMixRGB")
            tint.blend_type = "MULTIPLY"
            tint.inputs[0].default_value = pattern
            link(src, tint.inputs[1])
            link(ramp.outputs[0], tint.inputs[2])
            src = tint.outputs[0]
            link(src, base)
    if not a["graphic"] and not a["outline"]:
        return
    geo = new("ShaderNodeNewGeometry")
    dot = new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    angle = radians(a["light_angle"])
    dot.inputs[1].default_value = (0.8 * sin(angle), -0.8 * cos(angle), 0.6)
    link(geo.outputs["Normal"], dot.inputs[0])
    ramp = new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.25, 0.32, 0.45, 1)
    for pos, col in [
        (0.13, (0.59, 0.63, 0.71)),
        (0.46, (1.23, 1.05, 0.92)),
        (0.78, (1.72, 1.47, 1.2)),
    ]:
        ramp.color_ramp.elements.new(pos).color = (*col, 1)
    link(dot.outputs["Value"], ramp.inputs[0])
    mul = new("ShaderNodeMixRGB")
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1
    link(src, mul.inputs[1])
    link(ramp.outputs[0], mul.inputs[2])
    flat = new("ShaderNodeEmission")
    link(mul.outputs[0], flat.inputs[0])
    mix = new("ShaderNodeMixShader")
    mix.inputs[0].default_value = a["graphic"]
    link(bs.outputs[0], mix.inputs[1])
    link(flat.outputs[0], mix.inputs[2])
    edge = new("ShaderNodeMath")
    edge.operation = "LESS_THAN"
    edge.inputs[1].default_value = 0.29 * a["outline"]
    link(geo.outputs["Incoming"], (view := new("ShaderNodeVectorMath")).inputs[0])
    view.operation = "DOT_PRODUCT"
    link(geo.outputs["Normal"], view.inputs[1])
    absolute = new("ShaderNodeMath")
    absolute.operation = "ABSOLUTE"
    link(view.outputs["Value"], absolute.inputs[0])
    link(absolute.outputs[0], edge.inputs[0])
    ink = new("ShaderNodeEmission")
    ink.inputs[0].default_value = (0.009, 0.012, 0.023, 1)
    final = new("ShaderNodeMixShader")
    link(edge.outputs[0], final.inputs[0])
    link(mix.outputs[0], final.inputs[1])
    link(ink.outputs[0], final.inputs[2])
    link(final.outputs[0], nodes.get("Material Output").inputs[0])


def silhouette(part, colour):
    """Low-detail joint meshes, shared by costumed walkers."""
    b = Batch(1)

    def lathe(surface, profile, x=0, y=0, ratio=0.78):
        points = []
        faces = []
        for j, (z, r) in enumerate(profile):
            for k in range(16):
                t = k * tau / 16
                points.append((x + r * ratio * cos(t), y + r * sin(t), z))
                if j:
                    n = (j - 1) * 16 + k
                    m = (j - 1) * 16 + (k + 1) % 16
                    faces.append((n, m, m + 16, n + 16))
        b.add(surface, points, faces)

    if part == "coat":
        lathe(
            colour,
            [
                (-0.04, 0),
                (-0.03, 0.16),
                (0.08, 0.16),
                (0.2, 0.14),
                (0.38, 0.186),
                (0.47, 0.194),
                (0.53, 0.155),
                (0.56, 0.06),
                (0.56, 0),
            ],
        )
        lathe("cedar", [(0.48, 0.06), (0.62, 0.06)], ratio=1)
        lathe("linen", [(0.53, 0.078), (0.565, 0.071)], ratio=1)
    elif part == "head":
        lathe(
            "cedar",
            [
                (-0.01, 0),
                (0, 0.06),
                (0.06, 0.095),
                (0.15, 0.104),
                (0.21, 0.076),
                (0.24, 0),
            ],
            ratio=1.1,
        )
        lathe(
            "walnut",
            [(0.118, 0.109), (0.167, 0.109), (0.21, 0.089), (0.24, 0.048), (0.247, 0)],
            x=-0.014,
            ratio=1.14,
        )
        lathe("cedar", [(0.062, 0), (0.076, 0.018), (0.117, 0)], x=0.101, ratio=1.45)
        for side in (-1, 1):
            lathe(
                "iron",
                [(0.093, 0), (0.102, 0.012), (0.111, 0)],
                x=0.098,
                y=0.044 * side,
            )
            lathe("oak", [(0.053, 0), (0.09, 0.016), (0.115, 0)], x=-0.02, y=0.1 * side)
    elif part == "thigh":
        lathe(
            "iron",
            [
                (-0.445, 0),
                (-0.422, 0.06),
                (-0.32, 0.071),
                (-0.065, 0.095),
                (0.04, 0.083),
                (0.06, 0),
            ],
            ratio=1,
        )
    elif part == "calf":
        lathe(
            "iron",
            [(-0.4, 0.054), (-0.18, 0.067), (-0.02, 0.063), (0.035, 0.04), (0.045, 0)],
            ratio=0.98,
        )
        lathe(
            "walnut",
            [
                (-0.439, 0),
                (-0.437, 0.064),
                (-0.397, 0.067),
                (-0.354, 0.044),
                (-0.351, 0),
            ],
            x=0.046,
            ratio=1.88,
        )
    else:
        lathe(
            colour,
            [
                (-0.54, 0.045),
                (-0.31, 0.058),
                (-0.084, 0.069),
                (0, 0.068),
                (0.045, 0.046),
                (0.061, 0),
            ],
            ratio=1,
        )
        lathe("cedar", [(-0.668, 0), (-0.625, 0.041), (-0.54, 0.036)], ratio=1.1)
    return b


def extras(scene, spec):
    import bpy

    shapes = {}
    for i in range(round(spec["art"]["extras"])):
        r = Batch(spec["world"]["seed"] + i).rng
        root = bpy.data.objects.new("Background pedestrian", None)
        scene.collection.objects.link(root)
        sign = (-1) ** i
        root.rotation_euler.z = (0 if sign > 0 else tau / 2) + r.uniform(-0.1, 0.1)
        start = sign * (1.04 + 0.77 * (i // 2) + r.uniform(-0.14, 0.14))
        depth = (
            r.uniform(1.5, 3.12) if spec["world"]["interior"] else r.uniform(3.2, 5.3)
        )
        if spec["location"] in ("coast", "city"):
            depth = r.uniform(0.8, 1.5)
        scale = r.uniform(0.85, 1.06)
        root.scale = (scale,) * 3
        phase = r.random() * tau
        cadence = r.uniform(0.17, 0.24)
        costume = r.choice(["accent", "fern", "oak", "leather"])

        def joint(part, parent, y, z, colour="iron"):
            key = (part, colour)
            if key not in shapes:
                g = silhouette(part, colour)
                ob = _mesh(scene, "Walker • " + part, g, spec, "natural")
                shapes[key] = ob.data
                if spec["art"]["faceting"] < 0.65:
                    ob.data.polygons.foreach_set("use_smooth", [True] * len(g.faces))
            else:
                ob = bpy.data.objects.new("Walker • " + part, shapes[key])
                scene.collection.objects.link(ob)
            ob.parent = parent
            ob.location = (0, y, z)
            return ob

        coat = joint("coat", root, 0, 0.85, costume)
        head = joint("head", coat, 0, 0.58)
        head.rotation_euler.z = r.uniform(-0.36, 0.36)
        for side in [-1, 1]:
            leg = joint("thigh", root, 0.086 * side, 0.845)
            knee = joint("calf", leg, 0, -0.409)
            arm = joint("arm", coat, 0.192 * side, 0.453, costume)
            for f in range(1, scene.frame_end + 4, 3):
                angle = phase + f * cadence
                step = side * sin(angle)
                leg.rotation_euler.y = 0.236 * step - 0.052
                knee.rotation_euler.y = 0.064 + 0.41 * max(0, side * cos(angle)) ** 2
                arm.rotation_euler.y = -0.235 * step - 0.1
                for ob in (leg, knee, arm):
                    ob.keyframe_insert("rotation_euler", index=1, frame=f)
                if side == 1:
                    root.location = (
                        start + sign * 0.085 * cadence * scale * f,
                        depth,
                        0.015 * sin(angle) ** 2,
                    )
                    root.keyframe_insert("location", frame=f)


def finish(scene, spec):
    a = spec["art"]
    cache = {}
    extras(scene, spec)
    for ob in scene.objects:
        if ob.type == "LIGHT":
            if ob.name.startswith("Contour strip"):
                ob.data.energy *= a["rim_strength"]
            if ob.name.startswith("Window key"):
                ang = radians(a["light_angle"])
                ob.location.x = 3 * sin(ang)
                ob.location.y = -3 * cos(ang)
                ob.rotation_euler = (
                    (Vector((0, 0, 1.35)) - ob.location)
                    .to_track_quat("-Z", "Y")
                    .to_euler()
                )
            continue
        if ob.type not in ("MESH", "CURVE"):
            continue
        if (
            ob.type == "MESH"
            and ob.parent
            and ob.parent.type == "ARMATURE"
            and a["faceting"] > 0.62
        ):
            ob.data.polygons.foreach_set("use_smooth", [False] * len(ob.data.polygons))
        role = ob.parent.get("Role") if ob.parent else None
        pattern = spec.get("performance", {}).get(role, {}).get("pattern", 0)
        for slot in ob.material_slots:
            m = slot.material
            if m is None or not m.use_nodes:
                continue
            key = (m.name, pattern)
            if key not in cache:
                clone = m.copy()
                dress(clone, a, pattern)
                cache[key] = clone
            slot.link = "OBJECT"
            slot.material = cache[key]
    if a["haze"] and not spec["world"]["interior"]:
        import bpy

        g = Batch(0)
        g.box("distant", 0, 8, 4, 36, 13, 12)
        ob = _mesh(scene, "Air perspective", g, spec, "natural")
        m = bpy.data.materials.new("Aerial depth")
        m.use_nodes = True
        t = m.node_tree
        t.nodes.remove(t.nodes.get("Principled BSDF"))
        fog = t.nodes.new("ShaderNodeVolumeScatter")
        fog.inputs["Density"].default_value = a["haze"] * 0.12
        t.links.new(fog.outputs[0], t.nodes["Material Output"].inputs["Volume"])
        ob.data.materials[0] = m
    inspect(scene, spec)


def inspect(scene, spec):
    from bpy_extras.object_utils import world_to_camera_view

    report = json.loads(scene["Kinetic inspection"])
    samples = []
    contacts = []
    import bpy

    graph = bpy.context.evaluated_depsgraph_get()
    for fraction in (0.05, 0.5, 0.95):
        scene.frame_set(max(1, round(scene.frame_end * fraction)))
        hits = {}
        for ob in scene.objects:
            tag = ob.get("Kinetic instance") or ob.get("Kinetic face")
            if not tag:
                continue
            pt = ob.matrix_world.translation.copy()
            if ob.get("Kinetic prop"):
                pt.z += ob.dimensions.z * 0.5
            x, y, z = world_to_camera_view(scene, scene.camera, pt)
            visible = 0 < x < 1 and 0 < y < 1 and z > 0
            origin = scene.camera.matrix_world.translation
            ray = pt - origin
            if visible and ob.get("Kinetic face"):
                # Only opaque scene geometry between the lens and the actor counts.
                hit, _, _, _, block, _ = scene.ray_cast(
                    graph, origin, ray.normalized(), distance=max(0, ray.length - 0.07)
                )
                if (
                    hit
                    and block.get("Kinetic set")
                    and not block.get("Kinetic atmosphere")
                    and not block.name.startswith("Air perspective")
                ):
                    report["issues"].append(
                        f"Check {tag} behind {block.name} at {scene.frame_current}"
                    )
            if tag.startswith("hand-"):
                grips = [v for v in scene.objects if v.get("Grip") == tag]
                distances = {
                    v.parent.get("Role"): round(
                        (pt - v.matrix_world.translation).length, 4
                    )
                    for v in grips
                }
                contacts.append(
                    {"uid": tag, "frame": scene.frame_current, "distance_m": distances}
                )
                if distances and min(distances.values()) > 0.04:
                    report["issues"].append(
                        f"Check contact for {tag} at {scene.frame_current}"
                    )
            if tag in hits:
                report["issues"].append("Duplicate instance " + tag)
            hits[tag] = [round(x, 3), round(y, 3), visible]
        samples.append(hits)
    report["instances"] = samples
    report["contacts"] = contacts
    for tag in samples[1]:
        if not any(t[tag][2] for t in samples) and (
            tag.startswith("hand-") or tag in ("lead", "partner")
        ):
            report["issues"].append(f"{tag} outside frame")
    scene["Kinetic inspection"] = json.dumps(report)
    scene.frame_set(1)
