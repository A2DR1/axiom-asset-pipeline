extends Node3D

var model: Node3D
var spinning := true
var camera: Camera3D
var diameter := 1.0

func _ready() -> void:
    var verify := "--verify" in OS.get_cmdline_user_args()
    var filename := "res://assets/prop.tscn"
    if not ResourceLoader.exists(filename):
        push_error("Run python3 -m axiom demo --preview from the repository root.")
        get_tree().quit(1)
        return
    var manifest = JSON.parse_string(FileAccess.get_file_as_string("res://assets/manifest.json"))
    model = load(filename).instantiate()
    add_child(model)
    var bounds := AABB()
    var count := 0
    for obj in model.find_children("*", "MeshInstance3D", true, false):
        var box: AABB = obj.global_transform * obj.get_aabb()
        bounds = box if count == 0 else bounds.merge(box)
        count += 1
        if manifest.profile.nearest:
            for i in obj.mesh.get_surface_count():
                var mat = obj.get_active_material(i)
                if mat is BaseMaterial3D:
                    mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST_WITH_MIPMAPS
    var center := bounds.get_center()
    var tol := 0.0001
    if count == 0 or abs(bounds.size.y - float(manifest.profile.height_m)) > tol \
            or abs(bounds.position.y) > tol or abs(center.x) > tol or abs(center.z) > tol:
        push_error("Unexpected model bounds: " + str(bounds))
        get_tree().quit(1)
        return
    var collider = model.get_node_or_null("CollisionShape3D")
    if manifest.profile.collision == "box":
        if not model is StaticBody3D or not collider is CollisionShape3D \
                or not collider.shape is BoxShape3D or collider.disabled \
                or collider.shape.size.distance_to(bounds.size) > tol \
                or collider.position.distance_to(center) > tol:
            push_error("Collider does not match visual bounds")
            get_tree().quit(1)
            return
    elif collider != null:
        push_error("Unexpected collider")
        get_tree().quit(1)
        return
    if verify:
        print("AXIOM_OK  ", count, " meshes  ", bounds.size, " m")
        get_tree().quit(0)
        return
    diameter = bounds.size.length()
    camera = Camera3D.new()
    add_child(camera)
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    camera.size = diameter * 1.2
    camera.position = center + Vector3(1.2, 0.9, 1.65) * diameter
    camera.look_at(center)
    for side in [1, -1]:
        var sun := DirectionalLight3D.new()
        sun.rotation_degrees = Vector3(-42, side * 53, 0)
        sun.light_color = Color("ffdeb0") if side == 1 else Color("cee1ff")
        sun.light_energy = 1.6 if side == 1 else 0.75
        add_child(sun)
    var label := Label.new()
    label.position = Vector2(24, 22)
    label.text = "%s    /    %d triangles    /    %.2f m high\nSpace  pause     ← →  turn     ↑ ↓  zoom" % [
        manifest.asset, manifest.metrics.triangles, bounds.size.y]
    label.modulate = Color("ffe9bc")
    add_child(label)

func _process(delta: float) -> void:
    if not model or not camera:
        return
    if Input.is_action_just_pressed("ui_select"):
        spinning = not spinning
    var turn := Input.get_axis("ui_left", "ui_right")
    model.rotate_y(delta * (turn * 2.0 if turn else (0.38 if spinning else 0.0)))
    camera.size = clampf(camera.size + Input.get_axis("ui_up","ui_down") * delta * diameter,
        diameter * 0.2, diameter * 3)
