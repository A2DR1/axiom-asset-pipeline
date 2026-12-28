extends Control

var base := ProjectSettings.globalize_path("res://").get_base_dir().path_join("..").simplify_path()
var picker := FileDialog.new()
var source := OptionButton.new()
var profile := OptionButton.new()
var height := SpinBox.new()
var asset := LineEdit.new()
var report := TextEdit.new()
var submit := Button.new()
var open_folder := Button.new()
var play := Button.new()
var worker := Thread.new()
var selected := ""
var destination := ""
var form := VBoxContainer.new()
var smoke := "--smoke" in OS.get_cmdline_user_args()

func label(text: String, size := 15, color := "bad5cd") -> Label:
    var item := Label.new()
    item.text = text
    item.add_theme_font_size_override("font_size", size)
    item.add_theme_color_override("font_color", Color(color))
    return item

func row(title: String, field: Control) -> HBoxContainer:
    var line := HBoxContainer.new()
    var heading := label(title)
    heading.custom_minimum_size.x = 155
    line.add_child(heading)
    field.size_flags_horizontal = SIZE_EXPAND_FILL
    field.custom_minimum_size.y = 40
    line.add_child(field)
    form.add_child(line)
    return line

func _ready() -> void:
    var pad := MarginContainer.new()
    add_child(pad)
    pad.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    for side in ["left", "right", "top", "bottom"]:
        pad.add_theme_constant_override("margin_" + side, 32)
    pad.add_child(form)
    form.add_theme_constant_override("separation", 13)
    form.add_child(label("A X I O M    /    S T U D I O", 14, "f2af57"))
    form.add_child(label("Build a game prop", 31, "ffedcb"))
    form.add_child(label("Choose a sample or drop a GLB here. All processing stays on this computer."))
    source.add_item("Field kit   ·   textured sample")
    source.add_item("Supply crate   ·   sample")
    source.item_selected.connect(select_sample)
    var browse := Button.new()
    browse.text = " Choose GLB… "
    browse.pressed.connect(func(): picker.popup_centered_ratio(0.75))
    row("Source", source).add_child(browse)
    add_child(picker)
    picker.access = FileDialog.ACCESS_FILESYSTEM
    picker.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    picker.filters = PackedStringArray(["*.glb ; Binary glTF"])
    picker.file_selected.connect(load_file)
    get_window().files_dropped.connect(func(files): load_file(files[0]))
    row("Output name", asset)
    profile.add_item("Stylized   /   128 px, mesh reduction, box collision")
    profile.add_item("Classic   /   keep textures, strict geometry budget")
    row("Profile", profile)
    height.min_value = 0.01
    height.max_value = 100
    height.step = 0.01
    height.suffix = "m"
    row("Height", height)
    submit.text = "Build and verify in Godot"
    submit.modulate = Color("ffdb98")
    submit.custom_minimum_size.y = 48
    submit.pressed.connect(start_build)
    form.add_child(submit)
    report.editable = false
    report.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
    report.size_flags_vertical = SIZE_EXPAND_FILL
    report.text = "Ready. Builds are saved under build/ with the name above."
    form.add_child(report)
    var actions := HBoxContainer.new()
    form.add_child(actions)
    for button in [open_folder, play]:
        button.disabled = true
        button.size_flags_horizontal = SIZE_EXPAND_FILL
        button.custom_minimum_size.y = 40
        actions.add_child(button)
    open_folder.text = "Show output folder"
    open_folder.pressed.connect(func(): OS.shell_open(destination))
    play.text = "Open turntable"
    play.pressed.connect(show_preview)
    select_sample(0)
    if smoke:
        call_deferred("start_build")

func select_sample(index: int) -> void:
    var stem: String = ["kit", "crate", "custom"][index]
    if index == 2:
        stem = selected.get_file().get_basename().to_lower().replace(" ", "-")
    asset.text = stem
    var i := 1
    while DirAccess.dir_exists_absolute(base.path_join("build").path_join(asset.text)):
        i += 1
        asset.text = stem + "-" + str(i)
    height.value = 0.44 if index == 0 else 0.8

func load_file(path: String) -> void:
    if worker.is_started():
        return
    if path.get_extension().to_lower() != "glb":
        report.text = "Please choose a self-contained GLB."
        return
    selected = path
    if source.item_count > 2:
        source.remove_item(2)
    source.add_item(path.get_file())
    source.select(2)
    select_sample(2)

func start_build() -> void:
    if worker.is_started():
        return
    var python := OS.get_environment("AXIOM_PYTHON")
    if python.is_empty():
        python = "python3"
    var cmd := PackedStringArray([base.path_join("studio/run.py"), ["kit", "demo", "build"][source.selected]])
    if source.selected == 2:
        cmd.append(selected)
    var preset := "stylized.json" if profile.selected == 0 else "pixel.json"
    var key := asset.text.strip_edges()
    cmd.append_array(["--name", key, "--profile", base.path_join("profiles/" + preset),
        "--height", str(height.value), "--verify"])
    destination = base.path_join("build").path_join(key)
    submit.disabled = true
    open_folder.disabled = true
    play.disabled = true
    report.text = "Building %s with Blender and checking the scene in Godot…" % key
    if worker.start(run_worker.bind(python, cmd)) != OK:
        report.text = "Could not start the build."
        submit.disabled = false

func run_worker(python: String, cmd: PackedStringArray) -> Array:
    var output := []
    var status := OS.execute(python, cmd, output, true)
    return [status, "\n".join(output)]

func _process(_delta: float) -> void:
    if not worker.is_started() or worker.is_alive():
        return
    var result = worker.wait_to_finish()
    submit.disabled = false
    var success: bool = result[0] == 0 and "AXIOM_OK" in result[1]
    if success:
        var data = JSON.parse_string(FileAccess.get_file_as_string(destination.path_join("manifest.json")))
        report.text = "Verified   /   %s   •   %d triangles   •   %.2f m\n%s" % [
            data.asset, data.metrics.triangles, data.profile.height_m, destination]
        open_folder.disabled = false
        play.disabled = false
    else:
        report.text = result[1] if result[1] else "Python failed to start. Run python3 -m axiom studio."
    if smoke:
        print(report.text)
        get_tree().quit(0 if success else 1)

func show_preview() -> void:
    var path := base.path_join("preview")
    if OS.execute(OS.get_executable_path(), ["--headless", "--path", path, "--import"]) != 0:
        report.text = "Godot could not import the preview."
        return
    OS.create_process(OS.get_executable_path(), ["--path", path])

func _exit_tree() -> void:
    if worker.is_started():
        worker.wait_to_finish()
