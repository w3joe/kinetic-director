"""Blender 5 camera, light rig, grading and in-render inspection.

Invoked for V2 shots only. All adjustments are ordinary editable keyframes,
lights, compositor nodes and view settings saved in the film's Blender file.
"""

import json
import math
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

from cinema import LIGHTING, checked_map, validate
from visual_review import adjustment, inspect_luma, warnings


def _tint(value, amount):
    return tuple((1 - amount) + amount * c / 255 for c in bytes.fromhex(value[1:]))


def _area(scene, name, pos, aim, width, height, watts, rgb):
    light = bpy.data.lights.new(name, "AREA")
    light.shape = "RECTANGLE"
    light.size, light.size_y = width, height
    light.energy = watts
    light.color = rgb
    ob = bpy.data.objects.new(name, light)
    scene.collection.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def _environment(scene, hdri):
    root = LIGHTING
    if hdri["builtin"]:
        root = Path(
            bpy.utils.system_resource("DATAFILES", path="studiolights/world")
        ).resolve()
    path = checked_map(root, hdri["file"], hdri["sha256"])
    world = scene.world
    ambient = max(world.color)
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()
    tex = tree.nodes.new("ShaderNodeTexEnvironment")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    if not tex.image.packed_file:
        tex.image.pack()
    tex.location = (-600, 0)
    sky = tree.nodes.new("ShaderNodeBackground")
    sky.location = (-170, 0)
    sky.inputs["Strength"].default_value = min(0.85, max(0.18, ambient))
    out = tree.nodes.new("ShaderNodeOutputWorld")
    out.location = (120, 0)
    tree.links.new(tex.outputs["Color"], sky.inputs["Color"])
    tree.links.new(sky.outputs["Background"], out.inputs["Surface"])
    # The art-directed plate remains visible to the lens. Reflections and
    # indirect rays see the environment behind it.
    for obj in scene.objects:
        if obj.parent == scene.camera and obj.name.split(".")[0] == "Sky":
            obj.visible_glossy = False
    world["Lighting source"] = hdri["source"]
    world["Lighting license"] = hdri["license"]
    world["Lighting digest"] = hdri["sha256"]


def _lights(scene, spec, p):
    inside = spec.get("world", {}).get("interior", False)
    people = spec["subject"] in ("lead", "partner", "pair")
    # Existing skylight is a broad sun. Dim it for low-key light ratios so
    # local sources have room to model faces without blowing out the walls.
    for ob in scene.objects:
        if ob.type == "LIGHT" and ob.data.type == "SUN":
            sky = ob.name.startswith("Skylight")
            ob.data.energy *= ((0.38 + p["fill"]) if sky else 0.89) * (
                0.2 if inside else 1
            )
            if not sky:
                ob.data.angle = math.radians(0.7 + p["softness"] ** 2 * 7.5)
    if not (
        people
        or inside
        or spec["location"] == "studio"
        or spec["subject"].endswith(".glb")
    ):
        return
    # Sources are in world space, never camera-parented. Light the left
    # window side, with a separate strip light to separate the silhouette.
    top = 1.44 if people else 1.9
    aim = (0, 0 if people else 1.2, top)
    power = 235 * spec["power"] ** 0.42
    if spec["time"] == "night":
        power *= 0.53
    if not inside and spec["location"] != "studio":
        power *= 0.63
    width = 0.34 + 2.5 * p["softness"]
    _area(
        scene,
        "Window key",
        (-2.25, -2.0, 3.22),
        aim,
        width,
        width * 1.12,
        power,
        _tint(spec["key"], 0.49),
    )
    _area(
        scene,
        "Bounce fill",
        (2.15, -2.2, 2.2),
        aim,
        3.2,
        2.6,
        power * p["fill"],
        _tint(spec["backdrop"], 0.32),
    )
    _area(
        scene,
        "Contour strip",
        (1.55, 1.48, 2.95),
        aim,
        0.48,
        2.14,
        power * 0.74,
        _tint(spec["rim"], 0.68),
    )


def _grade(scene, spec, p, natural):
    """Use an explicit scene source. The film contains many separate scenes."""
    scene.view_settings.exposure += p["exposure"]
    tree = bpy.data.node_groups.new("Finishing • " + scene.name, "CompositorNodeTree")
    scene.compositing_node_group = tree
    tree.interface.new_socket(
        name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
    )
    scene.render.use_compositing = True
    source = tree.nodes.new("CompositorNodeRLayers")
    source.scene = scene
    source.location = (-950, 0)
    prev = source

    def add(kind, name):
        nonlocal prev
        node = tree.nodes.new(kind)
        node.label = name
        node.location = (prev.location.x + 265, 0)
        tree.links.new(prev.outputs["Image"], node.inputs["Image"])
        prev = node
        return node

    if natural:
        glow = add("CompositorNodeGlare", "Highlight diffusion")
        glow.inputs["Type"].default_value = "Fog Glow"
        glow.inputs["Threshold"].default_value = 1.65
        glow.inputs["Strength"].default_value = 0.046
        glow.inputs["Size"].default_value = 0.28
    if p["contrast"] or p["warmth"]:
        curves = add("CompositorNodeCurveRGB", "Tone and print colour")
        # Offset lower and upper midtones. Leave optical black and specular
        # white anchored. Split warm and cool channels in opposite directions.
        for i, weight in enumerate((1, 0.04, -1)):
            bias = weight * p["warmth"]
            curve = curves.mapping.curves[i]
            curve.points.new(0.08, 0.08 - p["contrast"] * 0.028 + bias * 0.009)
            curve.points.new(0.48, 0.48 + p["contrast"] * 0.039 + bias * 0.061)
            curve.points.new(0.88, 0.88 + p["contrast"] * 0.024 + bias * 0.03)
        curves.mapping.update()
    sat = add("CompositorNodeHueSat", "Chroma")
    sat.inputs["Saturation"].default_value = p["saturation"]
    add("NodeGroupOutput", "Graded image")


def _insert(scene, spec):
    """Resolve the actual mesh at its continuity position, including local props."""
    world = spec.get("world", {})
    if spec["subject"] != "none" or spec["framing"] == "wide":
        return None
    target = next((item for item in world.get("props", []) if item.get("focus")), None)
    if target is None:
        return None
    root = next(
        (
            o
            for o in scene.objects
            if o.get("Kinetic prop") == target["id"]
            and o.get("Kinetic instance") == target.get("uid")
        ),
        None,
    )
    if root is None:
        return None
    scene.frame_set(1)
    corners = [
        mesh.matrix_world @ Vector(p)
        for mesh in (root, *root.children_recursive)
        if mesh.type == "MESH"
        for p in mesh.bound_box
    ]
    if not corners:
        return None
    centre = Vector(
        (max(c[i] for c in corners) + min(c[i] for c in corners)) / 2 for i in range(3)
    )
    dimensions = [
        max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3)
    ]
    width = max(dimensions[0] * 1.55, dimensions[2] * 2.98, dimensions[1] * 1.42)
    if spec["framing"] == "medium":
        width *= 1.64
    return centre, max(0.8, min(width, 10)), root


def _clear_insert(scene, insert, poses, issues, fixes):
    """Try a small set of sightlines around a blocked object. Preserve set continuity."""
    point, _, root = insert
    graph = bpy.context.evaluated_depsgraph_get()

    def visible(camera):
        direction = point - camera
        hit, _, _, _, obj, _ = scene.ray_cast(
            graph, camera, direction.normalized(), distance=direction.length
        )
        return (
            not hit
            or obj == root
            or obj in root.children_recursive
            or obj.get("Kinetic atmosphere")
        )

    mid = len(poses) // 2
    if visible(poses[mid][1]):
        return poses
    for angle, rise in ((0, 0.26), (-26, 0.12), (26, 0.12), (-48, 0.24), (48, 0.24)):
        rotation = Matrix.Rotation(math.radians(angle), 3, "Z")
        trial = []
        for frame, pos, aim, eyes in poses:
            camera = aim + rotation @ (pos - aim)
            camera.z = min(3.76, camera.z + (aim - pos).length * rise)
            trial.append((frame, camera, aim, eyes))
        if all(visible(trial[i][1]) for i in (mid, 0, -1)):
            fixes.append(
                f"Changed sightline for {root.name} to clear foreground scenery"
            )
            return trial
    issues.append(f"Check for foreground scenery covering {root.name}")
    return poses


def _poses(scene, spec, p, markers, insert):
    """Read all poses before writing any, to avoid perturbing interpolation."""
    output = []
    cam = scene.camera
    original_focus = cam.data.dof.use_dof
    for k in range(13):
        t = k / 12
        scene.frame_set(1 + round(t * (scene.frame_end - 1)))
        pos = cam.location.copy()
        rot = cam.rotation_euler.copy()
        axis = rot.to_matrix() @ Vector((0, 0, -1))
        eyes = {
            name: ob.matrix_world.translation.copy() for name, ob in markers.items()
        }
        if eyes:
            depth = (sum(eyes.values(), Vector()) / len(eyes) - pos).dot(axis)
        elif original_focus:
            depth = cam.data.dof.focus_distance
        else:
            depth = Vector((0, 2 if spec.get("world", {}).get("interior") else 0, 0)).xy
            depth = (depth - pos.xy).length
        depth = max(0.3, depth)
        aim = pos + axis * depth
        if insert:
            point, width, _ = insert
            moves = 1 + (0.5 - t) * 0.23 if spec["move"] == "dolly" else 1
            depth = width * spec["lens"] / 36 * moves
            aim = point.copy()
            if spec["move"] == "track":
                aim.x += (t - 0.5) * width * 0.19
            pos = aim - axis * depth
            # Lift the camera slightly over work surfaces and chair seats.
            if aim.z < 1 and p["viewpoint"] == "eye":
                pos.z += min(1.2, 0.16 * depth)
            pos.z = max(0.28, pos.z)
        seated = sum(
            cue.get("gait") == "sit"
            for cue in spec.get("performance", {}).values()
            if isinstance(cue, dict)
        )
        if seated and eyes:
            desired = sum(pt.z for pt in eyes.values()) / len(eyes)
            adjust = (
                desired
                - aim.z
                - depth
                * 36
                / spec["lens"]
                * (0.09 if spec["framing"] != "close" else 0.044)
            )
            aim.z += adjust
            pos.z = max(0.24, pos.z + adjust)
        if p["viewpoint"] != "eye":
            dz = min(depth * 0.42, 3.8) if p["viewpoint"] == "high" else -depth * 0.21
            pos.z = max(0.18, pos.z + dz)
        if p["handheld"]:
            sec = t * spec["seconds"]
            amp = p["handheld"] * depth * 36 / spec["lens"]
            pos.x += amp * (0.005 * math.sin(sec * 4.5) + 0.003 * math.sin(sec * 2.8))
            aim.z += amp * 0.004 * math.sin(sec * 4.7)
        if spec.get("world", {}).get("interior"):
            pos.z = min(pos.z, 3.76)
        output.append((scene.frame_current, pos, aim, eyes))
    return output


def _camera(scene, spec, p):
    """Keep both performers visible without introducing reframing jitter."""
    cam = scene.camera
    markers = {ob["Kinetic face"]: ob for ob in scene.objects if ob.get("Kinetic face")}
    issues, fixes = [], []
    insert = _insert(scene, spec)
    focus = p["focus"] != "deep"
    if not (markers or p["handheld"] or p["viewpoint"] != "eye" or focus or insert):
        cam.data.dof.use_dof = False
        return issues, fixes
    poses = _poses(scene, spec, p, markers, insert)
    if insert:
        poses = _clear_insert(scene, insert, poses, issues, fixes)
    cam.data.dof.use_dof = focus
    cam.data.dof.aperture_fstop = p["aperture"]
    cam.data.dof.aperture_blades = 7
    # Compute ONE pull-back for the entire shot, never a frame-by-frame zoom.
    # Arrivals and departures deliberately cross the edge of frame.
    shift = 0
    if markers and spec["action"] not in ("arrive", "depart"):
        for _, pos, target, eyes in poses:
            rotation = (target - pos).to_track_quat("-Z", "Y").inverted()
            for point in eyes.values():
                x, y, z = rotation @ (point - pos)
                margin = (
                    0.38 if len(markers) > 1 and spec["framing"] != "close" else 0.425
                )
                safe = max(abs(x) / margin, abs(y) / 0.163)
                shift = max(shift, min(-z * 0.68, safe * spec["lens"] / 36 + z))
        if shift > 0.015:
            fixes.append(f"Moved camera back {shift:.2f} m to protect eyelines")
        else:
            shift = 0
    for frame, pos, aim, eyes in poses:
        t = (frame - 1) / (scene.frame_end - 1)
        axis = (aim - pos).normalized()
        cam.location = pos - axis * shift
        if spec.get("world", {}).get("interior"):
            cam.location.z = max(0.16, min(cam.location.z, 3.76))
            axis = (aim - cam.location).normalized()
        cam.rotation_euler = axis.to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert(data_path="location", frame=frame)
        cam.keyframe_insert(data_path="rotation_euler", frame=frame)
        if cam.data.dof.use_dof:
            depth = (aim - cam.location).dot(axis)
            hero = eyes.get(
                spec.get("performer", "lead"), next(iter(eyes.values()), aim)
            )
            if eyes and spec.get("performer") != "both":
                depth = (hero - cam.location).dot(axis)
            if p["focus"] == "rack":
                start = next(
                    (v for v in eyes.values() if v != hero), aim + axis * depth * 0.65
                )
                u = min(1, max(0, (t - 0.27) / 0.41))
                depth += (start - hero).dot(axis) * (1 - u * u * (3 - 2 * u))
            dof = cam.data.dof
            dof.focus_distance = max(0.1, depth)
            dof.keyframe_insert(data_path="focus_distance", frame=frame)
    for frame, *_ in poses[::6]:
        if not markers:
            break
        if spec["action"] in ("arrive", "depart") and frame in (1, scene.frame_end):
            continue
        scene.frame_set(frame)
        for role, ob in markers.items():
            point = ob.matrix_world.translation
            x, y, depth = world_to_camera_view(scene, cam, point)
            if depth <= cam.data.clip_start or not (
                0.03 < x < 0.97 and 0.135 < y < 0.865
            ):
                issues.append(f"Frame {frame}: {role} eyes outside safe picture area")
                continue
            direction = point - cam.matrix_world.translation
            hit, _, _, _, obj, _ = scene.ray_cast(
                bpy.context.evaluated_depsgraph_get(),
                cam.matrix_world.translation,
                direction.normalized(),
                distance=max(0, direction.length - 0.16),
            )
            if hit and obj.get("Kinetic set") and not obj.get("Kinetic atmosphere"):
                issues.append(f"Frame {frame}: {obj.name} may obscure {role}")
    return issues, fixes


def build(scene, spec, job):
    if not spec.get("cinema"):
        return
    p = dict(spec["cinema"])
    hdri = p.pop("environment", None)
    validate(p)
    natural = job.get("style") == "natural"
    if natural:
        _lights(scene, spec, p)
        if hdri:
            _environment(scene, hdri)
    # On the GB10 CUDA build of Blender 5.3, shutter sampling of a scene
    # with animated armatures can silently omit entire performers. Apply
    # this to resolved plans too, including those created before the fix.
    if spec["subject"] in ("lead", "partner", "pair"):
        p["shutter"] = 0
    scene.render.use_motion_blur = bool(p["shutter"])
    scene.render.motion_blur_shutter = p["shutter"] / 360
    _grade(scene, spec, p, natural)
    issues, fixes = _camera(scene, spec, p)
    scene["Kinetic camera"] = json.dumps(p)
    scene["Kinetic inspection"] = json.dumps({"issues": issues, "corrections": fixes})


def _sample(path):
    # Load the actual display-referred PNG without decoding its transfer curve.
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        width, height = image.size
        rgba = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(rgba)
        data = rgba.reshape(height, width, 4)
        stride = max(1, round(width / 160))
        pixels = data[::stride, ::stride, :3]
        y = pixels @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        return inspect_luma(np.rint(y * 255).astype(int).tolist())
    finally:
        bpy.data.images.remove(image)


def _write(path, review):
    tmp = path.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(review))
    tmp.replace(path)


def _draft(scene, enabled):
    """Spend sparse animatic samples on direct light. Preserve the full edited project."""
    scene.render.use_motion_blur = (
        False if enabled else bool(json.loads(scene["Kinetic camera"])["shutter"])
    )
    if scene.cycles.use_denoising:
        scene.cycles.max_bounces = 1 if enabled else 3
        scene.cycles.denoising_prefilter = "FAST" if enabled else "ACCURATE"
        scene.cycles.denoising_quality = "FAST" if enabled else "HIGH"
        for node in scene.compositing_node_group.nodes:
            if node.bl_idname == "CompositorNodeGlare":
                node.mute = enabled


def check(scene, job, render):
    """Meter one required board frame before the remaining frames hit cache."""
    i = render["index"]
    spec = job["shots"][i]
    if not spec.get("cinema"):
        return
    if render.get("width") in (512, 896):
        _draft(scene, True)
    directory = Path(render["directory"])
    path = directory / "inspection.json"
    review = json.loads(scene["Kinetic inspection"])
    frame = job["board"][i]
    dst = directory / f"{frame:04d}.png"
    if dst.exists() and path.exists():
        prior = json.loads(path.read_text())
        if prior.get("metrics"):
            scene.view_settings.exposure += prior["delta_ev"]
            scene["Kinetic metering"] = prior["delta_ev"]
            return
    if not render["frames"]:
        # A project-only job never renders. Save geometry inspection only.
        _write(path, {**review, "metrics": {}, "delta_ev": 0.0})
        return
    scene.frame_set(frame)
    tmp = dst.with_suffix(".qa.png")
    scene.render.filepath = str(tmp)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    metrics = _sample(tmp)
    delta = adjustment(metrics, spec)
    if delta:
        review["original"] = metrics
        scene.view_settings.exposure += delta
        scene["Kinetic metering"] = delta
        bpy.ops.render.render(write_still=True, scene=scene.name)
        metrics = _sample(tmp)
        review["corrections"].append(
            f"Adjusted exposure {delta:+.2f} EV and re-rendered"
        )
    review["issues"].extend(warnings(metrics))
    _write(path, {**review, "metrics": metrics, "delta_ev": delta})
    tmp.replace(dst)
    print("FRAME", i + 1, frame, flush=True)


def finish(cuts, job):
    if not any(sc.get("Kinetic metering") for sc in cuts):
        return
    bpy.context.window.scene = bpy.data.scenes["00 • Film edit"]
    for sc, render in zip(cuts, job["renders"], strict=True):
        if render.get("width") in (512, 896) and sc.get("Kinetic camera"):
            _draft(sc, False)
        sc.frame_set(1)
        sc.render.resolution_x = 1920
        sc.render.resolution_y = 1080
        sc.render.filepath = "//film-"
        sc.cycles.samples = 24 if job.get("style") == "natural" else 8
    bpy.ops.wm.save_as_mainfile(
        filepath=str(Path(job["folder"]) / "First-Light.blend"), check_existing=False
    )
