extends SceneTree
## godot --headless --path <project> --script res://headless/check.gd
## Opens the built scene, makes hand edits, exports and reads them back, and times it all.

const Site := preload("res://addons/site_editor/site.gd")

var failed := 0


func ok(name: String, good: bool, note := "") -> void:
	print(("PASS " if good else "FAIL ") + name + (" " + note if note else ""))
	if not good:
		failed += 1


func ms(since: int) -> String:
	return "%.0f ms" % ((Time.get_ticks_usec() - since) / 1000.0)


func open_site() -> Node3D:
	var scene: Node3D = load("res://site.tscn").instantiate()
	get_root().add_child(scene)
	return scene


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var t := Time.get_ticks_usec()
	var scene := open_site()
	await process_frame
	print("TIME open ", ms(t))
	var folder: String = scene.get_meta("site_folder")
	var terrain: Terrain3D = scene.get_node("Ground")
	var placed := scene.get_node("Placed")
	var generated := scene.get_node("Generated")
	var keep := {}
	for name in ["plan.json", "terrain_hand.bin"]:
		if FileAccess.file_exists(folder + "/" + name):
			keep[name] = FileAccess.get_file_as_bytes(folder + "/" + name)

	t = Time.get_ticks_usec()
	var said := Site.export(scene)
	print("TIME export untouched ", ms(t), " - ", said)
	var plan: Dictionary = Site.read_json(folder + "/plan.json")
	ok("nothing changed, nothing written", plan.refs.is_empty() and plan.remove.is_empty()
		and not FileAccess.file_exists(folder + "/terrain_hand.bin"))

	# Rotation: what goes in comes out, for tilted things too.
	var worst := 0.0
	for i in 500:
		var rot := [randf() * TAU, randf_range(-1.4, 1.4), randf() * TAU]
		var at := Site.place([randf_range(-9000, 9000), randf_range(-9000, 9000), 50.0], rot, 0.7)
		var back := Site.game_values(at)
		var again := Site.place(back.pos, back.rot, back.scale)
		for k in 3:
			worst = max(worst, (at.basis[k] - again.basis[k]).length())
	ok("rotation round trip", worst < 0.002, "worst %.5f" % worst)

	# A rise 6 m across and 2 m high, sculpted on the grid.
	var mid := Vector3(2048 / Site.UNITS, 0, -2048 / Site.UNITS)
	for j in range(-6, 7):
		for i in range(-6, 7):
			var at := Site.vertex((16 + i) * Site.STEP, (16 + j) * Site.STEP)
			var lift := 140.0 / Site.UNITS * maxf(0.0, 1.0 - Vector2(i, j).length() / 6.0)
			terrain.data.set_height(at, Site.ground_height(terrain, at) + lift)

	var lib := Site.library()
	var scenes := {}
	var forms := lib.keys()
	forms.sort()
	var rocks: Array = forms.filter(func(f): return "rocks" in lib[f].get("folder", lib[f].tab).to_lower())
	var wanted := [rocks[0], rocks[1], forms.filter(func(f): return lib[f].tab == "enemies")[0]]
	t = Time.get_ticks_usec()
	for i in wanted.size():
		var node := Site.make(lib[wanted[i]], scenes)
		var at := mid + Vector3(i * 4.0 - 4.0, 0, 0)
		at.y = Site.ground_height(terrain, at)
		var basis := Basis(Vector3.UP, 0.5 * (i + 1)).scaled_local(Vector3.ONE * (1.0 + 0.25 * i))
		Site.add(scene, placed, node, Transform3D(basis, at))
	print("TIME place 3 (first of each kind) ", ms(t))
	var moved: Node3D = generated.get_child(10)
	var moved_id: String = moved.get_meta("site_id")
	moved.position += Vector3(1, 0, 0)
	var gone: Node3D = generated.get_child(20)
	var gone_id: String = gone.get_meta("site_id")
	gone.free()

	t = Time.get_ticks_usec()
	said = Site.export(scene)
	print("TIME export with edits ", ms(t), " - ", said)
	plan = Site.read_json(folder + "/plan.json")
	ok("four hand objects", plan.refs.size() == 4, str(plan.refs.size()))
	ok("moved and deleted are removed", plan.remove.has(moved_id) and plan.remove.has(gone_id) and plan.remove.size() == 2)
	ok("sculpted heights written", FileAccess.file_exists(folder + "/terrain_hand.bin"))
	var first := JSON.stringify(plan, " ", true)
	var hand := FileAccess.get_file_as_bytes(folder + "/terrain_hand.bin")

	# Rebuilt from the site folder, the same hand work is there and exports the same.
	var rebuilt := Site.build(folder)
	rebuilt.get_node("Ground").data_directory = ""
	get_root().remove_child(scene)
	get_root().add_child(rebuilt)
	await process_frame
	Site.fill_ground(rebuilt)
	Site.export(rebuilt)
	var second := JSON.stringify(Site.read_json(folder + "/plan.json"), " ", true)
	ok("rebuild keeps the objects", second == first)
	ok("rebuild keeps the ground", FileAccess.get_file_as_bytes(folder + "/terrain_hand.bin") == hand)

	# Placing and moving at scale.
	placed = rebuilt.get_node("Placed")
	for count in [300, 3000]:
		for node in placed.get_children():
			node.free()
		t = Time.get_ticks_usec()
		for i in count:
			var node := Site.make(lib[rocks[i % 8]], scenes)
			Site.add(rebuilt, placed, node, Transform3D(Basis(), Vector3(randf() * 80, 0, -randf() * 80)))
		print("TIME place %d " % count, ms(t))
		t = Time.get_ticks_usec()
		for node in placed.get_children():
			node.position += Vector3(0.5, 0, 0)
		print("TIME move %d " % count, ms(t))
		t = Time.get_ticks_usec()
		Site.export(rebuilt)
		print("TIME export %d placed " % count, ms(t))
		t = Time.get_ticks_usec()
		var packed := PackedScene.new()
		packed.pack(rebuilt)
		ResourceSaver.save(packed, "res://scale.tscn")
		print("TIME save scene with %d placed " % count, ms(t))
		t = Time.get_ticks_usec()
		var again: Node = load("res://scale.tscn").instantiate()
		print("TIME reopen with %d placed " % count, ms(t))
		again.free()

	for name in ["plan.json", "terrain_hand.bin"]:
		if keep.has(name):
			FileAccess.open(folder + "/" + name, FileAccess.WRITE).store_buffer(keep[name])
		else:
			DirAccess.remove_absolute(folder + "/" + name)
	print("failed: ", failed)
	quit(1 if failed else 0)
