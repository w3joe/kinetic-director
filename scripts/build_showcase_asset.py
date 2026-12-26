"""Original example GLB. Run in factory-startup Blender, independently of Kinetic."""

from math import cos, pi, sin
from pathlib import Path

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)


def surface(name, hexcode, metal, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = tuple(
        (x / 255) ** 2.2 for x in bytes.fromhex(hexcode)
    ) + (1,)
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = rough
    return m


blue = surface("Anodised midnight", "273b51", 0.65, 0.32)
bronze = surface("Brushed copper", "dc9960", 0.86, 0.23)
ink = surface("Graphite", "0b1019", 0.25, 0.43)
linen = surface("Titanium", "babfc8", 0.72, 0.25)


def finish(name, m):
    ob = bpy.context.object
    ob.name = name
    ob.data.materials.append(m)
    for f in ob.data.polygons:
        f.use_smooth = True
    return ob


def hoop(name, major, minor, y, m):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major,
        minor_radius=minor,
        major_segments=128,
        minor_segments=16,
        location=(0, y, 0),
        rotation=(pi / 2, 0, 0),
    )
    finish(name, m)


def puck(name, r, y, z, d, m, rot=pi / 2, bevel=0.02):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=128, radius=r, depth=d, location=(0, y, z), rotation=(rot, 0, 0)
    )
    ob = finish(name, m)
    b = ob.modifiers.new("Edge radius", "BEVEL")
    b.width = bevel
    b.segments = 5
    ob.modifiers.new("Surface normals", "WEIGHTED_NORMAL")


puck("Enclosure", 1, 0, 0, 0.64, blue, bevel=0.15)
puck("Backplate", 0.81, 0.31, 0, 0.05, ink)
hoop("Suspension", 1.095, 0.037, 0.04, bronze)
hoop("Baffle", 0.867, 0.019, -0.31, bronze)
puck("Grille", 0.846, -0.323, 0, 0.042, ink)
for i in range(33):
    hoop("Concentric wave", 0.198 + i * 0.0195, 0.005, -0.348, blue if i % 4 else linen)
puck("Dial", 0.19, -0.37, 0, 0.123, bronze, bevel=0.018)
hoop("Dial rim", 0.15, 0.006, -0.435, ink)
puck("Spindle", 0.072, 0.04, -1.12, 0.31, bronze, 0)
puck("Foot", 0.5, 0.04, -1.26, 0.07, blue, 0)
puck("Foot trim", 0.485, 0.04, -1.295, 0.018, bronze, 0, 0.006)
for i in range(11):
    a = i * pi / 24 - pi * 5 / 24
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=12,
        ring_count=6,
        radius=0.012,
        location=(0.938 * sin(a), -0.299, 0.938 * cos(a)),
    )
    finish("Index", bronze)
path = Path(__file__).resolve().parents[1] / "assets" / "halo.glb"
if path.exists():
    raise FileExistsError(path)
bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", export_apply=True)
