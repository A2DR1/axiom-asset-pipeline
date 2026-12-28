"""Write portable scenes using sibling paths, independent of the target Godot project."""
from pathlib import Path


def write_scene(folder: Path, info: dict):
    x, z, y = info["metrics"]["blender_xyz_m"]
    collision = info["profile"]["collision"] == "box"
    scene = ['[gd_scene format=3]', '',
             '[ext_resource type="PackedScene" path="model.glb" id="1"]', '']
    if collision:
        if min(x, y, z) <= 0:
            raise ValueError("a box collider requires three nonzero dimensions")
        scene.extend(['[sub_resource type="BoxShape3D" id="Box"]',
                      f'size = Vector3({x}, {y}, {z})', ''])
    kind = "StaticBody3D" if collision else "Node3D"
    scene.extend([f'[node name="{info["asset"]}" type="{kind}"]', '',
                  '[node name="Visual" parent="." instance=ExtResource("1")]', ''])
    if collision:
        scene.extend(['[node name="CollisionShape3D" type="CollisionShape3D" parent="."]',
                      f'position = Vector3(0, {y / 2}, 0)',
                      'shape = SubResource("Box")', ''])
    (folder / "prop.tscn").write_text("\n".join(scene))
