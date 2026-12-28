"""Blender-only static mesh conversion. The caller supplies a private staging directory."""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector


def linear(rgb):
    def channel(i):
        x = int(rgb[i:i+2], 16) / 255
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    return tuple(channel(i) for i in (1, 3, 5))


def pixel_map(image, side, palette, folder, index):
    # Work on a separate image so shared normal/roughness inputs stay untouched.
    width, height = image.size
    scale = min(1, side / max(width, height))
    w, h = (max(1, round(n * scale)) for n in (width, height))
    copy = image.copy()
    if (w, h) != (width, height):
        copy.scale(w, h)
    if palette:
        pixels = np.empty(w*h*4, dtype=np.float32)
        copy.pixels.foreach_get(pixels)
        rgb = pixels.reshape(-1, 4)[:, :3]
        colors = np.asarray(palette, dtype=np.float32)
        # Avoid a full width x height x palette distance matrix.
        for start in range(0, len(rgb), 4096):
            block = rgb[start:start+4096]
            dist = ((block[:, None, :] - colors) ** 2).sum(axis=2)
            block[:] = colors[dist.argmin(axis=1)]
        copy.pixels.foreach_set(pixels)
        copy.update()
    copy.name = f"Axiom_color_{index}"
    copy.filepath_raw = str(folder / (copy.name + ".png"))
    copy.file_format = "PNG"
    copy.save()
    # Reload the saved PNG so the exporter cannot reuse the original packed bytes.
    new = bpy.data.images.load(copy.filepath_raw, check_existing=False)
    new.pack()
    return new


def style_materials(profile, folder):
    palette = [linear(c) for c in profile["palette"]]
    recolored = 0
    remapped = {}
    nodes = [n for m in bpy.data.materials if m.use_nodes for n in m.node_tree.nodes]
    textures = [n for n in nodes if n.type == "TEX_IMAGE" and n.image]
    if any(min(n.image.size) == 0 for n in textures):
        raise ValueError("one or more textures failed to decode")
    before = max((max(n.image.size) for n in textures), default=0)
    for node in textures:
        if profile["nearest"]:
            node.interpolation = "Closest"
    skipped = 0
    for node in nodes:
        if node.type != "BSDF_PRINCIPLED":
            continue
        base = node.inputs["Base Color"]
        if not base.is_linked:
            if palette:
                rgb = base.default_value[:3]
                base.default_value[:3] = min(
                    palette, key=lambda c: sum((a-b)**2 for a, b in zip(c, rgb)))
                recolored += 1
        elif profile["pixel_side"]:
            source = base.links[0].from_node
            if (source not in textures or source.image.colorspace_settings.name != "sRGB"
                    or len(source.outputs["Color"].links) != 1):
                skipped += 1
                continue
            image = source.image
            if image not in remapped:
                remapped[image] = pixel_map(image, profile["pixel_side"], palette,
                                            folder, len(remapped))
            source.image = remapped[image]
    largest = max((max(n.image.size) for n in textures), default=0)
    if largest > profile["max_texture_side"]:
        raise ValueError(f"texture size {largest} exceeds profile budget")
    return dict(largest_texture_side=largest, input_texture_side=before,
                flat_materials_mapped=recolored, textures_mapped=len(remapped),
                complex_base_colors_skipped=skipped)


def reduce_mesh(obj, profile):
    original = count = len(obj.data.loop_triangles)
    limit = profile["max_triangles"]
    if count > limit and profile["decimate"]:
        mod = obj.modifiers.new("Triangle budget", "DECIMATE")
        mod.ratio = limit / count
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        count = len(obj.data.loop_triangles)
    if count > limit or count == 0:
        raise ValueError(f"{count} triangles exceeds budget {limit} or mesh is empty")
    return original, count


def normalize(obj, height):
    vertices = obj.data.vertices
    coords = np.empty(len(vertices)*3, dtype=np.float32)
    vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    if not np.isfinite(coords).all():
        raise ValueError("non-finite vertex")
    lo, hi = Vector(coords.min(0)), Vector(coords.max(0))
    if hi.z - lo.z < 1e-7:
        raise ValueError("asset has no measurable height")
    scale = height / (hi.z - lo.z)
    pivot = Vector(((lo.x + hi.x)/2, (lo.y + hi.y)/2, lo.z))
    obj.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation(-pivot))
    return [round(x, 7) for x in (hi - lo)*scale]


def process(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    profile = json.loads((folder / "profile.json").read_text())
    bpy.ops.import_scene.gltf(filepath=str(folder / "input.glb"))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes or any(not obj.data.polygons for obj in meshes):
        raise ValueError("expected non-empty triangle meshes")
    transforms = [(obj, obj.matrix_world.copy()) for obj in meshes]
    bpy.ops.object.select_all(action="DESELECT")
    for obj, world in transforms:
        obj.parent = None
        obj.data = obj.data.copy()
        obj.data.transform(world)
        if world.to_3x3().determinant() < 0:
            obj.data.flip_normals()
        obj.matrix_world = Matrix.Identity(4)
        obj.select_set(True)
    obj = meshes[0]
    bpy.context.view_layer.objects.active = obj
    if len(meshes) > 1:
        bpy.ops.object.join()
    original, triangles = reduce_mesh(obj, profile)
    dims = normalize(obj, profile["height_m"])
    metrics = style_materials(profile, folder)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(folder / "model.glb"), export_format="GLB",
                              use_selection=True, export_animations=False)
    metrics.update(triangles=triangles, input_triangles=original, input_meshes=len(meshes),
                   blender_xyz_m=dims, blender=bpy.app.version_string)
    (folder / "metrics.json").write_text(json.dumps(metrics))


process(Path(sys.argv[-1]))
