extends SceneTree
## godot --headless --path <project> --script res://headless/build.gd -- <site folder>
## Makes res://site.tscn from the site folder, and the figure that stands for an enemy.

const Site := preload("res://addons/site_editor/site.gd")


func enemy() -> void:
	var root := Node3D.new()
	root.name = "Enemy"
	var colour := StandardMaterial3D.new()
	colour.albedo_color = Color(0.85, 0.15, 0.1)
	for part in [[CapsuleMesh.new(), Vector3(0, 0.9, 0), Vector3(0.6, 1.8, 0.6)],
			[BoxMesh.new(), Vector3(0, 1.45, -0.35), Vector3(0.12, 0.12, 0.5)]]:     # the nose points north
		var mesh := MeshInstance3D.new()
		mesh.mesh = part[0]
		if part[0] is BoxMesh:
			mesh.mesh.size = part[2]
		else:
			mesh.mesh.radius = part[2].x / 2
			mesh.mesh.height = part[2].y
		mesh.position = part[1]
		mesh.material_override = colour
		root.add_child(mesh)
		mesh.owner = root
	var packed := PackedScene.new()
	packed.pack(root)
	ResourceSaver.save(packed, Site.ENEMY)
	root.free()


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var folder := OS.get_cmdline_user_args()[0]
	var started := Time.get_ticks_msec()
	DirAccess.make_dir_recursive_absolute("res://ground")
	enemy()
	var scene := Site.build(folder)
	get_root().add_child(scene)
	await process_frame
	Site.fill_ground(scene)
	var terrain: Terrain3D = scene.get_node("Ground")
	terrain.data.save_directory("res://ground")
	var packed := PackedScene.new()
	packed.pack(scene)
	ResourceSaver.save(packed, "res://site.tscn")
	print("built %d objects in %.1f s" % [scene.get_node("Generated").get_child_count()
		+ scene.get_node("Placed").get_child_count(), (Time.get_ticks_msec() - started) / 1000.0])
	quit()
