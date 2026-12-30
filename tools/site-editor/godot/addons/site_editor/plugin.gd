@tool
extends EditorPlugin
## The whole editor a person needs: a palette with pictures, click to place on the ground,
## sculpt, and one Export button. Moving and turning are Godot's own W and E.

const Site := preload("res://addons/site_editor/site.gd")
const KEPT := "res://palette.json"      # favourites and recently placed
const MOST := 400                       # pictures shown at once; a subfolder or a search narrows it
const PER_FRAME := 6                    # pictures read from disk each frame

var dock: VBoxContainer
var search: LineEdit
var folders: Tree
var list: ItemList
var count: Label
var library: Array = []
var by_form := {}
var kept := {"favourites": [], "recent": []}
var chosen := "favourites"
var waiting: Array = []                 # [row, path] of pictures still to read
var pictures := {}
var blank: ImageTexture
var turn: CheckBox
var status: Label
var items: Array = []
var armed = null              # library entry being placed
var ghost: Node3D
var yaw := 0.0
var scenes := {}


func _enter_tree() -> void:
	dock = VBoxContainer.new()
	dock.name = "Palette"
	dock.custom_minimum_size = Vector2(320, 0)
	search = LineEdit.new()
	search.placeholder_text = "Search all pieces: car, sofa, wall brick..."
	search.clear_button_enabled = true
	var split := VSplitContainer.new()
	split.size_flags_vertical = Control.SIZE_EXPAND_FILL
	folders = Tree.new()
	folders.hide_root = true
	folders.custom_minimum_size = Vector2(0, 180)
	count = Label.new()
	list = ItemList.new()
	list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	list.max_columns = 0
	list.same_column_width = true
	list.fixed_column_width = 96
	list.icon_mode = ItemList.ICON_MODE_TOP
	list.fixed_icon_size = Vector2i(88, 88)
	turn = CheckBox.new()
	turn.text = "Random turn"
	turn.button_pressed = true
	split.add_child(folders)
	split.add_child(list)
	split.split_offset = 220
	for node in [search, split, count, turn]:
		dock.add_child(node)
	for pair in [["★ Favourite on/off", _favourite], ["Sculpt the ground", _sculpt],
			["Drop selected to ground", _drop], ["EXPORT", _export]]:
		var button := Button.new()
		button.text = pair[0]
		button.pressed.connect(pair[1])
		dock.add_child(button)
	status = Label.new()
	status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status.text = "Fly: hold right mouse, WASD.\nPick a piece, click the ground. R turns it, Esc stops.\nMove: W. Turn: E. Delete: Del."
	dock.add_child(status)
	add_control_to_dock(DOCK_SLOT_LEFT_UL, dock)
	search.text_changed.connect(func(_t): _fill())
	folders.item_selected.connect(_folder_picked)
	list.item_selected.connect(func(i): _arm(items[i]))
	set_input_event_forwarding_always_enabled()
	_load_library.call_deferred()
	_open_site.call_deferred()


func _exit_tree() -> void:
	_disarm()
	remove_control_from_docks(dock)
	dock.queue_free()


func _open_site() -> void:
	var editor := get_editor_interface()
	if ResourceLoader.exists("res://site.tscn") and not editor.get_edited_scene_root():
		editor.open_scene_from_path("res://site.tscn")
	await get_tree().create_timer(1.0).timeout
	var tabbed := dock.get_parent() as TabContainer
	if tabbed:
		tabbed.current_tab = tabbed.get_tab_idx_from_control(dock)
	if not _root() or not _root().has_node("Start"):
		return
	# Look at the arrival spot: the editor's own camera starts under the hills.
	editor.set_main_screen_editor("3D")
	var selection := editor.get_selection()
	selection.clear()
	selection.add_node(_root().get_node("Start"))
	await get_tree().create_timer(0.5).timeout
	var view := editor.get_editor_viewport_3d(0)
	var surface := view.get_parent().get_parent() as Control
	for child in surface.find_children("*", "Control", true, false):
		if child.focus_mode == Control.FOCUS_ALL:
			child.grab_focus()
			break
	var key := InputEventKey.new()
	key.keycode = KEY_F
	key.physical_keycode = KEY_F
	key.pressed = true
	Input.parse_input_event(key)

func _load_library() -> void:
	var placeholder := Image.create_empty(88, 88, false, Image.FORMAT_RGBA8)
	placeholder.fill(Color(0.3, 0.3, 0.33))
	blank = ImageTexture.create_from_image(placeholder)
	library = Site.library().values()
	library.sort_custom(func(a, b): return a.edid.naturalnocasecmp_to(b.edid) < 0)
	for item in library:
		by_form[item.form] = item
		if not item.has("folder"):          # a library made before there were folders
			item.folder = item.tab
	kept.merge(Site.read_json(KEPT, {}), true)
	_build_folders()
	if kept.favourites.is_empty():
		chosen = "recent" if not kept.recent.is_empty() else ""
	_fill()


## The model folders of the game as a tree, with how many pieces each holds.
func _build_folders() -> void:
	folders.clear()
	var root := folders.create_item()
	for pair in [["★ Favourites", "favourites"], ["Recent", "recent"], ["Used on this site", "used"]]:
		var row := folders.create_item(root)
		row.set_text(0, pair[0])
		row.set_metadata(0, pair[1])
	var total := {}
	var shown := {}
	for item in library:
		var path := ""
		for part in item.folder.split("/"):
			path = (path + "/" + part.to_lower()) if path else part.to_lower()
			total[path] = total.get(path, 0) + 1
			if not shown.has(path):
				shown[path] = part
	var paths := total.keys()
	paths.sort()
	var rows := {}
	for path in paths:
		var above: String = path.get_base_dir()
		var row := folders.create_item(rows.get(above, root))
		row.set_text(0, "%s (%d)" % [shown[path], total[path]])
		row.set_metadata(0, "folder:" + path)
		row.collapsed = true
		rows[path] = row


func _folder_picked() -> void:
	chosen = folders.get_selected().get_metadata(0)
	search.text = ""
	_fill()


func _matching() -> Array:
	var words := search.text.to_lower().split(" ", false)
	if not words.is_empty():
		return library.filter(func(item):
			var text: String = (item.edid + " " + item.folder + " " + item.get("dlc", "")).to_lower()
			for word in words:
				if not text.contains(word):
					return false
			return true)
	if chosen == "favourites" or chosen == "recent":
		return kept[chosen].filter(func(f): return by_form.has(f)).map(func(f): return by_form[f])
	if chosen == "used":
		var used := {}
		if _root():
			for node in _root().get_node("Placed").get_children() + _root().get_node("Generated").get_children():
				used[node.get_meta("base", "")] = true
		return library.filter(func(item): return used.has(item.form))
	if chosen.begins_with("folder:"):
		var want := chosen.substr(7)
		return library.filter(func(item):
			var folder: String = item.folder.to_lower()
			return folder == want or folder.begins_with(want + "/"))
	return []


func _fill() -> void:
	list.clear()
	waiting.clear()
	var found := _matching()
	items = found.slice(0, MOST)
	for item in items:
		var i := list.add_item(item.edid)
		list.set_item_tooltip(i, "%s\n%s%s" % [item.edid, item.folder,
			"\n" + item.dlc if item.get("dlc", "") else ""])
		if pictures.has(item.edid):
			list.set_item_icon(i, pictures[item.edid])
		else:
			list.set_item_icon(i, blank)
			waiting.append([i, "res://library/thumbs/" + item.edid + ".png"])
	if found.size() > MOST:
		count.text = "First %d of %d. Open a subfolder or search." % [MOST, found.size()]
	elif found.is_empty():
		count.text = "No match." if search.text else ("Pick a folder, or search." if chosen == "" else "Nothing here yet.")
	else:
		count.text = "%d pieces" % found.size()


func _process(_delta: float) -> void:
	for n in mini(PER_FRAME, waiting.size()):
		var next: Array = waiting.pop_front()
		var path: String = next[1]
		if next[0] < items.size() and FileAccess.file_exists(path):
			var picture := ImageTexture.create_from_image(Image.load_from_file(path))
			pictures[items[next[0]].edid] = picture
			list.set_item_icon(next[0], picture)


func _remember() -> void:
	FileAccess.open(KEPT, FileAccess.WRITE).store_string(JSON.stringify(kept))


func _favourite() -> void:
	if not armed:
		status.text = "Pick a piece in the palette first."
		return
	var form: String = armed.form
	if kept.favourites.has(form):
		kept.favourites.erase(form)
		status.text = armed.edid + " is no longer a favourite."
	else:
		kept.favourites.append(form)
		status.text = armed.edid + " added to Favourites."
	_remember()
	if chosen == "favourites" and not search.text:
		_fill.call_deferred()


func _root() -> Node:
	var root := get_editor_interface().get_edited_scene_root()
	return root if root and root.has_meta("site_folder") else null


func _arm(item: Dictionary) -> void:
	_disarm()
	if not _root():
		status.text = "Open site.tscn first."
		return
	armed = item
	ghost = Site.make(item, scenes)
	_root().add_child(ghost)        # no owner, so it is never saved
	ghost.visible = false
	yaw = randf() * TAU if turn.button_pressed else 0.0


func _disarm() -> void:
	armed = null
	if is_instance_valid(ghost):
		ghost.queue_free()
	ghost = null
	if list:
		list.deselect_all()


func _on_ground(camera: Camera3D, mouse: Vector2):
	var terrain: Terrain3D = _root().get_node("Ground")
	var hit := terrain.get_intersection(camera.project_ray_origin(mouse), camera.project_ray_normal(mouse), false)
	return null if is_nan(hit.y) or hit.z > 3.0e38 else hit


func _forward_3d_gui_input(camera: Camera3D, event: InputEvent) -> int:
	if not armed or not _root():
		return AFTER_GUI_INPUT_PASS
	if event is InputEventKey and event.pressed:
		if event.keycode == KEY_ESCAPE:
			_disarm()
			return AFTER_GUI_INPUT_STOP
		if event.keycode == KEY_R and not Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
			yaw += deg_to_rad(15)
			ghost.basis = Basis(Vector3.UP, yaw)
			return AFTER_GUI_INPUT_STOP
	if event is InputEventMouse and not Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
		var hit = _on_ground(camera, event.position)
		ghost.visible = hit != null
		if hit != null:
			ghost.transform = Transform3D(Basis(Vector3.UP, yaw), hit)
		if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
			if event.pressed and hit != null:
				_put(Transform3D(Basis(Vector3.UP, yaw), hit))
			return AFTER_GUI_INPUT_STOP
	return AFTER_GUI_INPUT_PASS


func _put(at: Transform3D) -> void:
	var root := _root()
	var node := Site.make(armed, scenes)
	var parent := root.get_node("Placed")
	var undo := get_undo_redo()
	undo.create_action("Place " + armed.edid)
	undo.add_do_method(parent, "add_child", node, true)
	undo.add_do_method(node, "set_owner", root)
	undo.add_do_property(node, "transform", at)
	undo.add_do_reference(node)
	undo.add_undo_method(parent, "remove_child", node)
	undo.commit_action()
	kept.recent.erase(armed.form)
	kept.recent.push_front(armed.form)
	kept.recent = kept.recent.slice(0, 40)
	_remember()
	if turn.button_pressed:
		yaw = randf() * TAU


func _sculpt() -> void:
	_disarm()
	if _root():
		var selection := get_editor_interface().get_selection()
		selection.clear()
		selection.add_node(_root().get_node("Ground"))
		get_editor_interface().edit_node(_root().get_node("Ground"))
		status.text = "Raise and lower are in the toolbar on the left of the view. Hold Ctrl to do the opposite."


func _drop() -> void:
	if not _root():
		return
	var terrain: Terrain3D = _root().get_node("Ground")
	var undo := get_undo_redo()
	undo.create_action("Drop to ground")
	for node in get_editor_interface().get_selection().get_selected_nodes():
		if node is Node3D and node != terrain:
			var at: Vector3 = node.position
			at.y = Site.ground_height(terrain, at)
			undo.add_do_property(node, "position", at)
			undo.add_undo_property(node, "position", node.position)
	undo.commit_action()


func _export() -> void:
	if not _root():
		status.text = "Open site.tscn first."
		return
	_disarm()
	var started := Time.get_ticks_msec()
	var said := Site.export(_root())
	get_editor_interface().save_scene()
	# after-export.json: commands that turn the site folder into the plugin.
	for command in Site.read_json("res://after-export.json", []):
		status.text = "Saved: %s. Building the plugin..." % said
		await get_tree().process_frame
		await get_tree().process_frame
		var output := []
		if OS.execute(command[0], command.slice(1), output, true) != 0:
			status.text = "Saved: %s. The plugin did NOT build, see Output." % said
			push_error("\n".join(output))
			return
	status.text = "Exported: %s (%.1f s)" % [said, (Time.get_ticks_msec() - started) / 1000.0]
