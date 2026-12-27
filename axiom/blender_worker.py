"""Run inside Blender's bundled Python. Work only in the isolated build directory."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector


def linear(rgb):
    def channel(i):
        x = int(rgb[i:i+2], 16) / 255
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    return tuple(channel(i) for i in (1, 3, 5))


def style_materials(profile):
    palette = [linear(c) for c in profile["palette"]]
    recolored = 0
    maps = set()
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image:
                maps.add(node.image)
                if profile["nearest"]:
                    node.interpolation = "Closest"
            if node.type == "BSDF_PRINCIPLED" and palette:
                base = node.inputs["Base Color"]
                if not base.is_linked:
                    rgb = base.default_value[:3]
                    base.default_value[:3] = min(
                        palette, key=lambda c: sum((a-b)**2 for a, b in zip(c, rgb)))
                    recolored += 1
    largest = max((max(image.size) for image in maps), default=0)
    if any(min(image.size) == 0 for image in maps):
        raise ValueError("one or more textures failed to decode")
    if largest > profile["max_texture_side"]:
        raise ValueError(f"texture size {largest} exceeds profile budget")
    return {"largest_texture_side": largest, "flat_materials_mapped": recolored}


def process(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    profile = json.loads((folder / "profile.json").read_text())
    bpy.ops.import_scene.gltf(filepath=str(folder / "input.glb"))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes or any(not obj.data.polygons for obj in meshes):
        raise ValueError("expected non-empty triangle meshes")
    triangles = sum(len(obj.data.loop_triangles) for obj in meshes)
    if triangles > profile["max_triangles"]:
        raise ValueError(f"{triangles} triangles exceeds budget {profile['max_triangles']}")
    bounds = [obj.matrix_world @ v.co for obj in meshes for v in obj.data.vertices]
    if not all(math.isfinite(x) for v in bounds for x in v):
        raise ValueError("non-finite vertex")
    lo, hi = (Vector(fn(v[i] for v in bounds) for i in range(3)) for fn in (min, max))
    if hi.z - lo.z < 1e-7:
        raise ValueError("asset has no measurable height")
    scale = profile["height_m"] / (hi.z - lo.z)
    pivot = Vector(((lo.x + hi.x)/2, (lo.y + hi.y)/2, lo.z))
    normalize = Matrix.Scale(scale, 4) @ Matrix.Translation(-pivot)
    transforms = [(obj, obj.matrix_world.copy()) for obj in meshes]
    bpy.ops.object.select_all(action="DESELECT")
    for obj, world in transforms:
        obj.parent = None
        obj.data = obj.data.copy()
        transform = normalize @ world
        obj.data.transform(transform)
        if transform.to_3x3().determinant() < 0:
            obj.data.flip_normals()
        obj.matrix_world = Matrix.Identity(4)
        obj.select_set(True)
    # A static prop is a single placement unit. Do not merge articulated assets.
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    metrics = style_materials(profile)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(folder / "model.glb"), export_format="GLB",
                              use_selection=True, export_animations=False)
    metrics.update(triangles=triangles, input_meshes=len(meshes),
                   blender_xyz_m=[round(x, 6) for x in (hi - lo)*scale],
                   blender=bpy.app.version_string)
    (folder / "metrics.json").write_text(json.dumps(metrics))


process(Path(sys.argv[-1]))
