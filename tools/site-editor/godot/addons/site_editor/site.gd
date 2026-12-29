@tool
extends RefCounted
## Turns a site folder into a Godot scene and back. The scene is only a view: hand work is saved
## in the site folder as plan.json and terrain_hand.bin, which the generator never writes.

const UNITS := 70.0          # game units per metre
const STEP := 128            # game units between ground points
const SPACING := STEP / UNITS
const ENEMY := "res://library/enemy.tscn"


static func read_json(path: String, otherwise = {}):
	if not FileAccess.file_exists(path):
		return otherwise
	return JSON.parse_string(FileAccess.get_file_as_string(path))


static func library() -> Dictionary:
	var out := {}
	for item in read_json("res://library/library.json").items:
		out[item.form] = item
	return out


# Game (x east, y north, z up, angles clockwise) <-> Godot (x east, y up, z south).
static func place(pos: Array, rot: Array, scale: float) -> Transform3D:
	var basis := Basis(Vector3.RIGHT, -rot[0]) * Basis(Vector3.BACK, rot[1]) * Basis(Vector3.UP, -rot[2])
	return Transform3D(basis.scaled_local(Vector3.ONE * scale), Vector3(pos[0], pos[2], -pos[1]) / UNITS)


static func game_values(t: Transform3D) -> Dictionary:
	var e := t.basis.orthonormalized().get_euler(EULER_ORDER_XZY)
	var p := t.origin * UNITS
	return {"pos": [snappedf(p.x, 0.1), snappedf(-p.z, 0.1), snappedf(p.y, 0.1)],
		"rot": [snappedf(wrapf(-e.x, 0.0, TAU), 0.0001), snappedf(wrapf(e.z, 0.0, TAU), 0.0001),
			snappedf(wrapf(-e.y, 0.0, TAU), 0.0001)],
		"scale": snappedf(t.basis.get_scale().x, 0.001)}


static func scene_of(item: Dictionary) -> PackedScene:
	return load(ENEMY if item.type == "NPC_" else "res://library/" + item.model)


static func make(item: Dictionary, scenes: Dictionary) -> Node3D:
	if not scenes.has(item.form):
		scenes[item.form] = scene_of(item)
	var node: Node3D = scenes[item.form].instantiate()
	node.name = item.edid
	node.set_meta("base", item.form)
	return node


static func add(root: Node, parent: Node, node: Node3D, at: Transform3D) -> void:
	parent.add_child(node, true)
	node.owner = root
	node.transform = at


## A box for a generated object whose base is not in the library.
static func stand_in(base: Dictionary) -> Node3D:
	var box := MeshInstance3D.new()
	box.mesh = BoxMesh.new()
	var b: Array = base.bounds
	box.mesh.size = Vector3(b[3] - b[0], b[5] - b[2], b[4] - b[1]) / UNITS
	var node := Node3D.new()
	node.add_child(box)
	box.position.y = (b[5] + b[2]) / 2.0 / UNITS
	node.name = base.edid if base.edid else "thing"
	return node


static func heights_file(folder: String) -> String:
	var hand := folder + "/terrain_hand.bin"
	return hand if FileAccess.file_exists(hand) else folder + "/terrain_near.bin"


static func ground_of(folder: String) -> Terrain3D:
	var grid: Dictionary = read_json(folder + "/terrain.json").near
	var cols := int(grid.cols)
	var rows := int(grid.rows)
	var raw := FileAccess.get_file_as_bytes(heights_file(folder))
	var image := Image.create_empty(cols, rows, false, Image.FORMAT_RF)
	for r in rows:
		for c in cols:
			# Image rows run north to south, the file's run south to north.
			image.set_pixel(c, rows - 1 - r, Color(raw.decode_s16((r * cols + c) * 2) / UNITS, 0, 0))
	var terrain := Terrain3D.new()
	terrain.name = "Ground"
	terrain.vertex_spacing = SPACING
	terrain.region_size = 256
	terrain.data_directory = "res://ground"
	terrain.free_editor_textures = false
	terrain.material = Terrain3DMaterial.new()
	terrain.assets = Terrain3DAssets.new()
	terrain.material.world_background = 0
	terrain.material.show_checkered = not FileAccess.file_exists("res://library/ground.dds")
	if not terrain.material.show_checkered:
		var texture := Terrain3DTextureAsset.new()
		texture.albedo_texture = load("res://library/ground.dds")
		texture.uv_scale = 0.3
		terrain.assets.set_texture_asset(0, texture)
	terrain.set_meta("import_images", image)
	terrain.set_meta("import_at", Vector3(grid.origin[0] / UNITS, 0,
		-(grid.origin[1] + (rows - 1) * STEP) / UNITS))
	return terrain


static func build(folder: String) -> Node3D:
	var root := Node3D.new()
	root.name = "Site"
	root.set_meta("site_folder", folder)
	var objects: Dictionary = read_json(folder + "/objects.json")
	var plan: Dictionary = read_json(folder + "/plan.json")
	var lib := library()
	var scenes := {}
	var terrain := ground_of(folder)
	root.add_child(terrain)
	terrain.owner = root
	var groups := {}
	for name in ["Generated", "Placed"]:
		var group := Node3D.new()
		group.name = name
		root.add_child(group)
		group.owner = root
		groups[name] = group
	var removed := {}
	for id in plan.get("remove", []):
		removed[id] = true
	for ref in objects.refs:
		if removed.has(ref.id):
			continue
		var item = lib.get(ref.base)
		var node: Node3D = make(item, scenes) if item else stand_in(objects.bases[ref.base])
		node.set_meta("base", ref.base)
		node.set_meta("site_id", ref.id)
		var at := place(ref.pos, ref.rot, ref.get("scale", 1.0))
		node.set_meta("home", at)
		add(root, groups.Generated, node, at)
	for ref in plan.get("refs", []):
		var item = lib.get(ref.base)
		var node: Node3D = make(item, scenes) if item else stand_in(plan.bases[ref.base])
		node.set_meta("base", ref.base)
		node.set_meta("site_id", ref.id)
		add(root, groups.Placed, node, place(ref.pos, ref.rot, ref.get("scale", 1.0)))
	# Where the game puts you; the editor opens looking here.
	var start := Marker3D.new()
	start.name = "Start"
	var arrival: Array = read_json(folder + "/site.json").arrival.pos
	start.set_meta("arrival", Vector2(arrival[0], arrival[1]))
	root.add_child(start)
	start.owner = root
	var sun := DirectionalLight3D.new()
	sun.name = "Sun"
	sun.rotation_degrees = Vector3(-50, 40, 0)
	root.add_child(sun)
	sun.owner = root
	return root


## Terrain3D takes heights only once it is in the tree.
static func fill_ground(root: Node) -> void:
	var terrain: Terrain3D = root.get_node("Ground")
	if not terrain.has_meta("import_images"):
		return
	var images: Array[Image] = [terrain.get_meta("import_images"), null, null]
	terrain.data.import_images(images, terrain.get_meta("import_at"), 0.0, 1.0)
	terrain.remove_meta("import_images")
	var start: Marker3D = root.get_node("Start")
	var at: Vector2 = start.get_meta("arrival")
	var spot := vertex(at.x, at.y)
	spot.y = ground_height(terrain, spot) + 2.0
	start.position = spot


## Where to ask Terrain3D for a ground point: a hair inside it, or rounding picks the neighbour.
static func vertex(x: float, y: float) -> Vector3:
	return Vector3((x + 0.05) / UNITS, 0, -(y - 0.05) / UNITS)


static func ground_height(terrain: Terrain3D, at: Vector3) -> float:
	var h := terrain.data.get_height(at)
	return at.y if is_nan(h) else h


## Write the hand work into the site folder. Returns a line saying what was written.
static func export(root: Node) -> String:
	var folder: String = root.get_meta("site_folder")
	var terrain: Terrain3D = root.get_node("Ground")
	var lib := library()
	var objects: Dictionary = read_json(folder + "/objects.json")
	var plan: Dictionary = read_json(folder + "/plan.json")

	var present := {}
	var refs: Array = []
	var bases := {}
	var used := {}
	for node in root.get_node("Placed").get_children() + root.get_node("Generated").get_children():
		var id: String = node.get_meta("site_id", "")
		if node.has_meta("home") and id != "" and not used.has(id):
			present[id] = true
			used[id] = true
			if node.transform.is_equal_approx(node.get_meta("home")):
				continue
			present.erase(id)       # moved: the generator's copy goes, this one is ours
			id = ""
		if id == "" or (used.has(id) and node.has_meta("home")) or (used.has(id) and refs.any(func(r): return r.id == id)):
			id = "h:%d" % ResourceUID.create_id()
		used[id] = true
		var form: String = node.get_meta("base")
		var ref := game_values(node.transform)
		ref.merge({"id": id, "base": form, "source": "hand"})
		refs.append(ref)
		if not node.has_meta("home"):
			node.set_meta("site_id", id)
		var item = lib.get(form)
		if item:
			bases[form] = {"edid": item.edid, "type": item.type, "model": item.model,
				"bounds": item.bounds, "category": item.tab}
		else:
			bases[form] = objects.bases[form]

	var remove: Array = []
	for id in plan.get("remove", []):
		if not present.has(id):
			remove.append(id)
	for ref in objects.refs:
		if not present.has(ref.id) and not remove.has(ref.id):
			remove.append(ref.id)
	plan.merge({"refs": refs, "remove": remove, "bases": bases}, true)
	var file := FileAccess.open(folder + "/plan.json", FileAccess.WRITE)
	file.store_string(JSON.stringify(plan, " "))
	file.close()

	var grid: Dictionary = read_json(folder + "/terrain.json").near
	var cols := int(grid.cols)
	var rows := int(grid.rows)
	var was := FileAccess.get_file_as_bytes(folder + "/terrain_near.bin")
	var raw := PackedByteArray()
	raw.resize(cols * rows * 2)
	var changed := 0
	for r in rows:
		for c in cols:
			var i := (r * cols + c) * 2
			var h := terrain.data.get_height(vertex(grid.origin[0] + c * STEP, grid.origin[1] + r * STEP))
			var units := was.decode_s16(i) if is_nan(h) else int(round(h * UNITS))
			if units != was.decode_s16(i):
				units = clampi(roundi(units / 8.0) * 8, -30000, 30000)     # LAND stores steps of 8
				if units != was.decode_s16(i):
					changed += 1
			raw.encode_s16(i, units)
	if changed > 0 or FileAccess.file_exists(folder + "/terrain_hand.bin"):
		file = FileAccess.open(folder + "/terrain_hand.bin", FileAccess.WRITE)
		file.store_buffer(raw)
		file.close()
	return "%d placed, %d of the generator's removed, %d ground points sculpted" % [refs.size(), remove.size(), changed]
