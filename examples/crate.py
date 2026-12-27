"""Procedural field box. Build off-center in arbitrary units to exercise normalization."""
import sys
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
materials = {}


def box(name, loc, size, rgb):
    if rgb not in materials:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*rgb, 1.0)
        shader.inputs["Roughness"].default_value = 0.85
        materials[rgb] = mat
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    obj.data.materials.append(materials[rgb])


steel, dark, brass = (.135,.16,.18), (.019,.022,.037), (.8,.32,.027)
wood, pine, oak = (.42,.17,.07), (.64,.33,.14), (.24,.09,.04)
box("Case", (0,0,1), (3.1,2,1.9), oak)
for i in range(5):
    box("Lid plank", (0,(i-2)*.4,2), (3.14,.385,.12), [wood,pine,wood,wood,pine][i])
for sign in (-1,1):
    for i in range(4):
        box("Slat", (0,sign*1.025,.32+i*.45), (3.1,.075,.43), [wood,pine,wood,pine][i])
    box("Runner", (sign*1.15,0,.03), (.24,2.18,.26), dark)
    box("Strap", (sign*1.15,0,2.08), (.21,2.22,.08), steel)
    for side in (-1,1):
        box("Band", (sign*1.15,side*1.09,1.05), (.21,.06,2.03), steel)
        for z in (.24,1.82):
            box("Stud", (sign*1.15,side*1.13,z), (.09,.035,.09), brass)
    for z in (.22,1.8):
        box("Rail", (sign*1.58,0,z), (.1,2.13,.19), pine)
    box("Handle mount", (sign*1.59,0,1.2), (.12,.82,.33), dark)
    box("Handle", (sign*1.68,0,1.23), (.14,.66,.12), steel)
    box("Label", (0,sign*1.085,1.1), (1.04,.035,.65), dark)
    for i in range(3):
        box("Route mark", ((i-1)*.22,sign*1.115,1.03+.075*i),
            (.14,.035,.17+.15*i), brass)
for obj in bpy.context.scene.objects:
    obj.location.x += 5
    obj.location.z += 3
bpy.ops.export_scene.gltf(filepath=sys.argv[-1], export_format="GLB")
