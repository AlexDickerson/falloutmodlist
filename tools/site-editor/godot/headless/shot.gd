extends SceneTree
## godot --path <project> --script res://headless/shot.gd -- <views.json> <out folder>
## Pictures of the built scene from the same places and angles as in the game. Needs a window.

const Site := preload("res://addons/site_editor/site.gd")


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	var want: Dictionary = Site.read_json(args[0])
	get_root().size = Vector2i(1280, 720)
	var scene: Node3D = load("res://site.tscn").instantiate()
	get_root().add_child(scene)
	var camera := Camera3D.new()
	camera.keep_aspect = Camera3D.KEEP_WIDTH
	camera.fov = want.fov
	camera.far = 2000.0
	get_root().add_child(camera)
	camera.make_current()
	var sky := WorldEnvironment.new()
	sky.environment = Environment.new()
	sky.environment.background_mode = Environment.BG_COLOR
	sky.environment.background_color = Color(0.55, 0.63, 0.72)
	sky.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	sky.environment.ambient_light_color = Color(0.75, 0.75, 0.8)
	sky.environment.ambient_light_energy = 0.7
	get_root().add_child(sky)
	var terrain: Terrain3D = scene.get_node("Ground")
	terrain.set_camera(camera)
	for view in want.views:
		var at := Vector3(view.pos[0] / Site.UNITS, 0, -view.pos[1] / Site.UNITS)
		at.y = Site.ground_height(terrain, at) + view.up / Site.UNITS
		camera.position = at
		camera.rotation = Vector3(-deg_to_rad(view.pitch), -deg_to_rad(view.heading), 0)
		var started := Time.get_ticks_usec()
		for i in 60:
			await process_frame
		var seconds := (Time.get_ticks_usec() - started) / 1000000.0
		get_root().get_texture().get_image().save_png(args[1] + "/" + view.name + ".png")
		print("%s: %.0f fps, %d draw calls" % [view.name, 60 / seconds,
			Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)])
	quit()
