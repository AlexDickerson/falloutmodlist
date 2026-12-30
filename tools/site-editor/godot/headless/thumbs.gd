extends SceneTree
## godot --path <project> --script res://headless/thumbs.gd
## A small picture of every piece for the palette. Needs a window. Only missing ones are drawn.

const Site := preload("res://addons/site_editor/site.gd")
const FOLDER := "res://library/thumbs"


func _initialize() -> void:
	DisplayServer.window_set_flag(DisplayServer.WINDOW_FLAG_NO_FOCUS, true)     # stay out of the way
	_run.call_deferred()


## Bounds of everything drawn under a node.
func box_of(node: Node, at := Transform3D()) -> AABB:
	var out := AABB()
	if node is Node3D:
		at = at * node.transform
	if node is MeshInstance3D:
		out = at * node.mesh.get_aabb()
	for child in node.get_children():
		var inner := box_of(child, at)
		if inner.has_surface():
			out = out.merge(inner) if out.has_surface() else inner
	return out


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(FOLDER)
	FileAccess.open(FOLDER + "/.gdignore", FileAccess.WRITE)     # read straight from disk, never imported
	var view := SubViewport.new()
	view.size = Vector2i(176, 176)
	view.own_world_3d = true
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	get_root().add_child(view)
	var camera := Camera3D.new()
	camera.fov = 35
	camera.far = 4000
	view.add_child(camera)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-40, 35, 0)
	view.add_child(sun)
	var sky := WorldEnvironment.new()
	sky.environment = Environment.new()
	sky.environment.background_mode = Environment.BG_COLOR
	sky.environment.background_color = Color(0.32, 0.35, 0.4)
	sky.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	sky.environment.ambient_light_color = Color(0.8, 0.8, 0.85)
	view.add_child(sky)
	var drawn := 0
	for item in Site.library().values():
		var path: String = FOLDER + "/" + item.edid + ".png"
		if FileAccess.file_exists(path):
			continue
		var scene: PackedScene = load(Site.ENEMY) if item.type == "NPC_" else ResourceLoader.load(
			"res://library/" + item.model, "", ResourceLoader.CACHE_MODE_IGNORE)
		if not scene:
			print("no picture for ", item.edid)
			continue
		var node: Node3D = scene.instantiate()
		view.add_child(node)
		var box := box_of(node)
		var away := maxf(box.size.length(), 0.5) * 1.45
		camera.position = box.get_center() + Vector3(0.55, 0.45, 0.7).normalized() * away
		camera.look_at(box.get_center())
		await process_frame
		await process_frame
		view.get_texture().get_image().save_png(path)
		node.free()
		drawn += 1
		if drawn % 500 == 0:
			print("drew %d so far" % drawn)
	print("drew %d pictures" % drawn)
	quit()
