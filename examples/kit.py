"""Original field kit with raised hardware and a UV-mapped pulse display."""
import sys
from pathlib import Path

import bpy
import numpy as np

bpy.ops.wm.read_factory_settings(use_empty=True)
out = Path(sys.argv[-1])


def paint(name, color):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = 0.78
    return material


def part(name, pos, size, mat, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    obj.data.materials.append(mat)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        edge = obj.modifiers.new("Edge", "BEVEL")
        edge.width = bevel
        edge.segments = 1
        bpy.ops.object.modifier_apply(modifier=edge.name)


ink = paint("Graphite", (.014, .021, .035))
teal = paint("Enamel", (.073, .159, .113))
mint = paint("Foam", (.49, .61, .42))
ivory = paint("Canvas", (.98, .81, .46))
brass = paint("Latch", (.8, .29, .02))
steel = paint("Steel", (.13, .17, .18))
part("Shell", (0, 0, .84), (2.65, 1.22, 1.55), teal, .12)
part("Gasket", (0, 0, 1.39), (2.68, 1.25, .115), ink, .025)
part("Lid", (0, 0, 1.63), (2.7, 1.28, .38), mint, .08)
part("Grip", (0, 0, 2.135), (1.05, .22, .17), ink, .035)
part("Grip insert", (0, 0, 2.22), (.71, .17, .036), steel, .012)
for sign in (-1, 1):
    part("Handle root", (sign*.44, 0, 1.97), (.17, .22, .39), ink, .03)
    part("Handle bracket", (sign*.44, 0, 1.846), (.36, .34, .09), brass, .02)
    part("Foot", (sign*.96, 0, .115), (.47, 1.3, .23), ink, .035)
    for j in range(4):
        part("Vent", (sign*1.33, 0, .56+.15*j), (.06, .66, .072), ink, .018)
    for end in (-1, 1):
        part("Guard", (sign*1.18, end*.56, .81), (.22, .17, 1.22), steel, .036)
        part("Lock", (sign*.9, end*.64, 1.41), (.29, .13, .54), ink, .035)
        part("Tongue", (sign*.9, end*.722, 1.42), (.18, .077, .31), brass, .018)
        part("Rivet", (sign*.9, end*.769, 1.47), (.085, .025, .055), ivory)
        for j in range(3):
            part("Chevron", (sign*(.64+.14*j), end*.619, .43),
                 (.07, .04, .12+.07*j), mint)
    part("Badge", (0, sign*.61, .85), (.93, .1, .9), ink, .06)
    part("Marker", (0, sign*.68, .85), (.65, .07, .205), ivory)
    part("Marker", (0, sign*.686, .85), (.205, .07, .65), ivory)
part("Display rim", (0, -.64, 1.626), (1.28, .075, .29), ink, .02)

# Original 4:1 diagnostic strip, drawn in a coarse pixel grid.
y, x = np.indices((128, 512))
u, v = x // 8, y // 8
pulse = np.interp(u, [0, 12, 16, 20, 23, 26, 31, 37, 41, 63],
                  [7, 7, 10, 7, 1, 14, 7, 7, 10, 10])
data = np.ones((128, 512, 4), dtype=np.float32)
data[:, :, :3] = (.028, .071, .057)
data[:, :, 1] += v*.004
data[np.abs(v-pulse) <= 1.3, :3] = (.88, .47, .05)
screen = paint("Pulse", (1, 1, 1))
image = bpy.data.images.new("Pulse", width=512, height=128)
image.pixels.foreach_set(data.ravel())
image.filepath_raw = str(out.with_suffix(".png"))
image.file_format = "PNG"
image.save()
image.pack()
tree = screen.node_tree
tex = tree.nodes.new("ShaderNodeTexImage")
tex.image = image
tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -.682, 1.626), rotation=(1.57079633, 0, 0))
obj = bpy.context.object
obj.scale = (1.18, .225, 1)
obj.data.materials.append(screen)
bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB")
