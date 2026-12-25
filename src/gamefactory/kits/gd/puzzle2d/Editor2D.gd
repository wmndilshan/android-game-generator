class_name Editor2D
extends CanvasLayer
## In-game level editor for the 2D puzzle kit (bottle fill, bus fill, save me).
## Tap the level to edit it directly; TEST plays it instantly; SAVE writes
## user://levels.json which the game loads instead of res://levels.json; JSON
## copies the level to the clipboard for pasting into levels.json on disk.

signal closed(reload_pack: bool)

var pack: Dictionary = {}
var current: int = 0

var _root: Control
var _canvas: Node2D
var _level_label: Label
var _name_edit: LineEdit
var _status: Label
var _tool_bar: HBoxContainer
var _top_bar: HBoxContainer
var _test_bar: HBoxContainer
var _top_panel: PanelContainer
var _tool_panel: PanelContainer
var _test_panel: PanelContainer
var _test_area
var _testing: bool = false
var _dirty: bool = false
var _selection: int = -1
var _tool: String = "pin"
var _colour_cycle: Array[String] = ["red", "blue", "yellow", "green", "purple", "orange", "cyan", "pink"]
var _hit_bottles: Array[Rect2] = []
var _hit_buses: Array[Rect2] = []
var _hit_queues: Array[Rect2] = []
var _hit_items: Array[Rect2] = []  # save_me pins/coins/hazards/hero


func _ready() -> void:
	layer = 20
	var view := get_viewport().get_visible_rect().size
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	var dim := ColorRect.new()
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.color = Color(0.04, 0.05, 0.08, 0.55)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(dim)
	_canvas = Node2D.new()
	_canvas.set_script(null)
	add_child(_canvas)
	_canvas.position = Vector2(maxf((view.x - 720.0) / 2.0, 0.0), 0.0)
	_build_top_bar(view)
	_build_tool_bar(view)
	_build_test_bar(view)
	_status = UiStyle.label("Level editor — tap the level to edit", 18, Color(1.0, 1.0, 1.0, 0.85))
	_status.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status.position = Vector2(view.x / 2.0 - 260.0, view.y - 46.0)
	_status.size = Vector2(520.0, 30.0)
	_root.add_child(_status)
	_rebuild_preview()


func level() -> Dictionary:
	var levels: Variant = pack.get("levels", [])
	if typeof(levels) == TYPE_ARRAY and current >= 0 and current < (levels as Array).size():
		return (levels as Array)[current]
	return {}


func level_data() -> Dictionary:
	var data: Variant = level().get("data", {})
	return data if typeof(data) == TYPE_DICTIONARY else {}


func mode_name() -> String:
	return str(level().get("mode", "water_sort"))


# ---------------------------------------------------------------- UI build


func _build_top_bar(view: Vector2) -> void:
	_top_panel = PanelContainer.new()
	_top_panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.06, 0.07, 0.1, 0.92), 18, Color(1.0, 1.0, 1.0, 0.22), 10))
	_root.add_child(_top_panel)
	_top_panel.position = Vector2(maxf(view.x / 2.0 - 380.0, 10.0), 12.0)
	_top_bar = HBoxContainer.new()
	_top_bar.add_theme_constant_override("separation", 10)
	_top_panel.add_child(_top_bar)
	var prev := _mini_button("◀", _prev_level)
	_top_bar.add_child(prev)
	_level_label = UiStyle.label("", 22)
	_level_label.custom_minimum_size = Vector2(90.0, 0.0)
	_top_bar.add_child(_level_label)
	var next := _mini_button("▶", _next_level)
	_top_bar.add_child(next)
	_name_edit = LineEdit.new()
	_name_edit.custom_minimum_size = Vector2(150.0, 54.0)
	_name_edit.text = str(level().get("name", ""))
	_name_edit.text_changed.connect(_on_name_changed)
	_top_bar.add_child(_name_edit)
	for entry in [["TEST", _start_test, Color(0.2, 0.55, 0.4)], ["SAVE", _save, Color(0.2, 0.4, 0.6)], ["JSON", _copy_json, Color(0.3, 0.32, 0.4)], ["NEW", _new_level, Color(0.3, 0.32, 0.4)], ["DEL", _delete_level, Color(0.55, 0.25, 0.25)], ["EXIT", _exit, Color(0.5, 0.3, 0.15)]]:
		_top_bar.add_child(_mini_button(entry[0], entry[1], entry[2]))
	_refresh_level_label()


func _build_tool_bar(view: Vector2) -> void:
	_tool_panel = PanelContainer.new()
	_tool_panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.06, 0.07, 0.1, 0.92), 18, Color(1.0, 1.0, 1.0, 0.22), 10))
	_root.add_child(_tool_panel)
	_tool_bar = HBoxContainer.new()
	_tool_bar.add_theme_constant_override("separation", 10)
	_tool_panel.add_child(_tool_bar)
	_tool_panel.position = Vector2(maxf(view.x / 2.0 - 340.0, 10.0), view.y - 118.0)
	_tool_panel.custom_minimum_size = Vector2(680.0, 0)


func _build_test_bar(view: Vector2) -> void:
	_test_panel = PanelContainer.new()
	_test_panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.06, 0.07, 0.1, 0.92), 18, Color(1.0, 1.0, 1.0, 0.22), 10))
	_test_panel.visible = false
	_root.add_child(_test_panel)
	_test_bar = HBoxContainer.new()
	_test_bar.add_theme_constant_override("separation", 10)
	_test_panel.add_child(_test_bar)
	_test_bar.add_child(_mini_button("STOP TEST", _stop_test, Color(0.5, 0.3, 0.15)))
	_test_panel.position = Vector2(maxf(view.x / 2.0 - 100.0, 10.0), view.y - 118.0)


func _mini_button(text: String, handler: Callable, colour: Color = Color(0.3, 0.32, 0.4)) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(84.0, 56.0)
	UiStyle.button(button, colour, 20)
	button.pressed.connect(handler)
	return button


func _refresh_level_label() -> void:
	var count := (pack.get("levels") as Array).size() if typeof(pack.get("levels")) == TYPE_ARRAY else 0
	_level_label.text = "%d / %d" % [current + 1, maxi(count, 1)]


# ---------------------------------------------------------------- pack ops


func _prev_level() -> void:
	current = maxi(current - 1, 0)
	_refresh_level_label()
	_name_edit.text = str(level().get("name", ""))
	_selection = -1
	_rebuild_preview()


func _next_level() -> void:
	var count := (pack.get("levels") as Array).size()
	current = mini(current + 1, count - 1)
	_refresh_level_label()
	_name_edit.text = str(level().get("name", ""))
	_selection = -1
	_rebuild_preview()


func _on_name_changed(text: String) -> void:
	level()["name"] = text
	_dirty = true


func _new_level() -> void:
	var copy: Dictionary = level().duplicate(true)
	copy["id"] = str(copy.get("id", "level")) + "-copy"
	(pack["levels"] as Array).append(copy)
	current = (pack["levels"] as Array).size() - 1
	_refresh_level_label()
	_name_edit.text = str(level().get("name", ""))
	_dirty = true
	_rebuild_preview()


func _delete_level() -> void:
	var levels := pack["levels"] as Array
	if levels.size() <= 1:
		_status.text = "Keep at least one level"
		return
	levels.remove_at(current)
	current = clampi(current, 0, levels.size() - 1)
	_refresh_level_label()
	_name_edit.text = str(level().get("name", ""))
	_dirty = true
	_rebuild_preview()


func _save() -> void:
	if Levels.write_user_pack(pack):
		_status.text = "Saved to user://levels.json"
		_dirty = false
		Sfx.play("pickup")
	else:
		_status.text = "Could not write user://levels.json"


func _copy_json() -> void:
	DisplayServer.clipboard_set(JSON.stringify(level(), "\t"))
	_status.text = "Level JSON copied to the clipboard"
	Sfx.play("pickup")


func _exit() -> void:
	closed.emit(_dirty)


# ---------------------------------------------------------------- previews


func _rebuild_preview() -> void:
	for child in _canvas.get_children():
		child.queue_free()
	_hit_bottles.clear()
	_hit_buses.clear()
	_hit_queues.clear()
	_hit_items.clear()
	var mode := mode_name()
	if mode == "water_sort":
		_preview_water_sort()
	elif mode == "bus_fill":
		_preview_bus_fill()
	else:
		_preview_save_me()


func _colour_table() -> Dictionary:
	var table: Dictionary = {}
	for name: String in BottleFill.DEFAULT_COLOURS:
		table[name] = BottleFill.DEFAULT_COLOURS[name]
	return table


func _preview_water_sort() -> void:
	var data := level_data()
	var capacity := clampi(int(data.get("capacity", 4)), 3, 5)
	var table := _colour_table()
	var bottles: Variant = data.get("bottles", [])
	var entries: Array = []
	if typeof(bottles) == TYPE_ARRAY:
		for entry: Variant in bottles:
			entries.append(entry if typeof(entry) == TYPE_ARRAY else [])
	var positions := BottleFill.layout_positions(entries.size(), Vector2(720.0, 1280.0), capacity * 52.0 + 30.0)
	for index in range(entries.size()):
		var node := Bottle.new()
		node.capacity = capacity
		node.colours = table
		var segments := PackedStringArray()
		for colour: Variant in entries[index]:
			segments.append(str(colour))
		node.segments = segments
		node.position = positions[index] + _canvas.position
		node.selected = index == _selection
		_canvas.add_child(node)
		var w := node.width() + 26.0
		var h := node.total_height() + 70.0
		_hit_bottles.append(Rect2(node.position - Vector2(w / 2.0, h), Vector2(w, h)))
	_rebuild_tools_water_sort()


func _preview_bus_fill() -> void:
	var data := level_data()
	var table := _colour_table()
	var buses: Variant = data.get("buses", [])
	var bus_entries: Array = []
	if typeof(buses) == TYPE_ARRAY:
		for entry: Variant in buses:
			if typeof(entry) == TYPE_DICTIONARY:
				bus_entries.append(entry)
	var queue_entries: Array = []
	var queues: Variant = data.get("queues", [])
	if typeof(queues) == TYPE_ARRAY:
		for entry: Variant in queues:
			if typeof(entry) == TYPE_DICTIONARY:
				queue_entries.append(entry)
	var bus_space := 250.0
	for index in range(bus_entries.size()):
		var bus := BusFill.Bus.new()
		var colour_name := str((bus_entries[index] as Dictionary).get("color", "red"))
		bus.colour_name = colour_name
		bus.colour = table.get(colour_name, Color.WHITE)
		bus.capacity = int((bus_entries[index] as Dictionary).get("capacity", 6))
		bus.position = Vector2(360.0 + (float(index) - (float(bus_entries.size()) - 1.0) / 2.0) * bus_space, 340.0) + _canvas.position
		_canvas.add_child(bus)
		var rect := Rect2(bus.position - Vector2(110.0, 60.0), Vector2(220.0, 130.0))
		_hit_buses.append(rect)
	var column_count := 2
	for index in range(queue_entries.size()):
		var queue := BusFill.QueueGroup.new()
		var q_colour := str((queue_entries[index] as Dictionary).get("color", "red"))
		queue.colour_name = q_colour
		queue.colour = table.get(q_colour, Color.WHITE)
		queue.count = int((queue_entries[index] as Dictionary).get("count", 0))
		var row := index / column_count
		var column := index % column_count
		var x := 360.0 + (float(column) - 0.5) * 280.0
		var y := 760.0 + row * 200.0
		queue.position = Vector2(x, y) + _canvas.position
		_canvas.add_child(queue)
		_hit_queues.append(queue.hit_rect().grow(10.0))
	_rebuild_tools_bus_fill()


func _preview_save_me() -> void:
	var data := level_data()
	var pins: Variant = data.get("pins", [])
	if typeof(pins) == TYPE_ARRAY:
		for entry: Variant in pins:
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var pin_data: Dictionary = entry
			var pin := SaveMe.Pin.new()
			pin.setup(float(pin_data.get("w", 300.0)), float(pin_data.get("h", 16.0)))
			pin.position = Vector2(float(pin_data.get("x", 360.0)), float(pin_data.get("y", 600.0))) + _canvas.position
			_canvas.add_child(pin)
			_hit_items.append(Rect2(pin.position - Vector2(70.0, 40.0), Vector2(140.0, 80.0)))
	var coins: Variant = data.get("coins", [])
	if typeof(coins) == TYPE_ARRAY:
		for entry: Variant in coins:
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var coin := SaveMe.Coin.new()
			coin.freeze = true
			coin.freeze_mode = RigidBody2D.FREEZE_MODE_STATIC
			coin.position = Vector2(float((entry as Dictionary).get("x", 360.0)), float((entry as Dictionary).get("y", 300.0))) + _canvas.position
			_canvas.add_child(coin)
			_hit_items.append(Rect2(coin.position - Vector2(30.0, 30.0), Vector2(60.0, 60.0)))
	var hazards: Variant = data.get("hazards", [])
	if typeof(hazards) == TYPE_ARRAY:
		for entry: Variant in hazards:
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var hazard := SaveMe.Hazard.new()
			hazard.freeze = true
			hazard.freeze_mode = RigidBody2D.FREEZE_MODE_STATIC
			hazard.position = Vector2(float((entry as Dictionary).get("x", 360.0)), float((entry as Dictionary).get("y", 200.0))) + _canvas.position
			_canvas.add_child(hazard)
			_hit_items.append(Rect2(hazard.position - Vector2(34.0, 34.0), Vector2(68.0, 68.0)))
	var hero: Variant = data.get("hero", {})
	if typeof(hero) == TYPE_DICTIONARY:
		var hero_node := SaveMe.Hero.new()
		hero_node.position = Vector2(float((hero as Dictionary).get("x", 360.0)), float((hero as Dictionary).get("y", 1180.0))) + _canvas.position
		_canvas.add_child(hero_node)
		_hit_items.append(Rect2(hero_node.position - Vector2(60.0, 40.0), Vector2(120.0, 80.0)))
	_rebuild_tools_save_me()


# ---------------------------------------------------------------- tool bars


func _clear_tools() -> void:
	for child in _tool_bar.get_children():
		child.queue_free()


func _rebuild_tools_water_sort() -> void:
	_clear_tools()
	_tool_bar.add_child(_mini_button("COLOUR", _tool_cycle_colour))
	_tool_bar.add_child(_mini_button("SEG+", _tool_add_segment))
	_tool_bar.add_child(_mini_button("SEG-", _tool_pop_segment))
	_tool_bar.add_child(_mini_button("+BOTTLE", _tool_add_bottle))
	_tool_bar.add_child(_mini_button("-BOTTLE", _tool_remove_bottle))
	_tool_bar.add_child(_mini_button("CAP-", _tool_capacity_down))
	_tool_bar.add_child(_mini_button("CAP+", _tool_capacity_up))


func _rebuild_tools_bus_fill() -> void:
	_clear_tools()
	_tool_bar.add_child(_mini_button("COLOUR", _tool_cycle_colour))
	_tool_bar.add_child(_mini_button("+1", _tool_step_up))
	_tool_bar.add_child(_mini_button("-1", _tool_step_down))
	_tool_bar.add_child(_mini_button("+BUS", _tool_add_bus))
	_tool_bar.add_child(_mini_button("-BUS", _tool_remove_bus))
	_tool_bar.add_child(_mini_button("+QUEUE", _tool_add_queue))
	_tool_bar.add_child(_mini_button("-QUEUE", _tool_remove_queue))


func _rebuild_tools_save_me() -> void:
	_clear_tools()
	for entry in [["PIN", "pin"], ["COIN", "coin"], ["HAZ", "hazard"], ["HERO", "hero"], ["DEL", "delete"]]:
		var button := _mini_button(entry[0], _tool_select.bind(entry[1]))
		if _tool == entry[1]:
			button.modulate = Color(1.4, 1.3, 0.6)
		_tool_bar.add_child(button)


func _tool_select(kind: String) -> void:
	_tool = kind
	_rebuild_tools_save_me()
	_status.text = "Tool: %s — tap the level to place" % kind


# ---------------------------------------------------------------- editing


func _unhandled_input(event: InputEvent) -> void:
	if _testing:
		return
	if event is InputEventScreenTouch and (event as InputEventScreenTouch).pressed:
		_edit_tap((event as InputEventScreenTouch).position)
		get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and (event as InputEventMouseButton).pressed and not DisplayServer.is_touchscreen_available():
		_edit_tap((event as InputEventMouseButton).position)
		get_viewport().set_input_as_handled()


func _edit_tap(point: Vector2) -> void:
	var mode := mode_name()
	if mode == "water_sort":
		_edit_water_sort(point)
	elif mode == "bus_fill":
		_edit_bus_fill(point)
	else:
		_edit_save_me(point)


func _local(point: Vector2) -> Vector2:
	return point - _canvas.position


func _edit_water_sort(point: Vector2) -> void:
	var data := level_data()
	var capacity := clampi(int(data.get("capacity", 4)), 3, 5)
	var bottles: Array = data.get("bottles", []) if typeof(data.get("bottles", [])) == TYPE_ARRAY else []
	for index in range(_hit_bottles.size()):
		if _hit_bottles[index].has_point(point):
			_selection = index if _selection != index else -1
			_rebuild_preview()
			return


func _edit_bus_fill(point: Vector2) -> void:
	var data := level_data()
	for index in range(_hit_buses.size()):
		if _hit_buses[index].has_point(point):
			_selection = index
			_status.text = "Bus %d selected" % (index + 1)
			_rebuild_preview()
			return
	for index in range(_hit_queues.size()):
		if _hit_queues[index].has_point(point):
			_selection = 100 + index
			_status.text = "Queue %d selected" % (index + 1)
			_rebuild_preview()
			return


func _edit_save_me(point: Vector2) -> void:
	var local := _local(point)
	var data := level_data()
	match _tool:
		"pin":
			var pins: Array = data.get("pins", []) if typeof(data.get("pins", [])) == TYPE_ARRAY else []
			pins.append({"x": clampf(local.x, 60.0, 660.0), "y": clampf(local.y, 200.0, 1000.0), "w": 420.0, "h": 16.0})
			data["pins"] = pins
			_dirty = true
			_rebuild_preview()
		"coin":
			var coins: Array = data.get("coins", []) if typeof(data.get("coins", [])) == TYPE_ARRAY else []
			coins.append({"x": clampf(local.x, 30.0, 690.0), "y": clampf(local.y, 80.0, 950.0)})
			data["coins"] = coins
			_dirty = true
			_rebuild_preview()
		"hazard":
			var hazards: Array = data.get("hazards", []) if typeof(data.get("hazards", [])) == TYPE_ARRAY else []
			hazards.append({"x": clampf(local.x, 40.0, 680.0), "y": clampf(local.y, 80.0, 900.0)})
			data["hazards"] = hazards
			_dirty = true
			_rebuild_preview()
		"hero":
			data["hero"] = {"x": clampf(local.x, 60.0, 660.0), "y": clampf(local.y, 1050.0, 1210.0)}
			_dirty = true
			_rebuild_preview()
		"delete":
			_delete_nearest_save_me(local)


func _delete_nearest_save_me(local: Vector2) -> void:
	var data := level_data()
	var best_key := ""
	var best_index := -1
	var best_distance := 60.0
	for key in ["pins", "coins", "hazards"]:
		var entries: Variant = data.get(key, [])
		if typeof(entries) != TYPE_ARRAY:
			continue
		for index in range((entries as Array).size()):
			var entry: Variant = (entries as Array)[index]
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var position := Vector2(float((entry as Dictionary).get("x", 0.0)), float((entry as Dictionary).get("y", 0.0)))
			var distance := (local - position).length()
			if distance < best_distance:
				best_distance = distance
				best_key = key
				best_index = index
	if best_index >= 0:
		(data[best_key] as Array).remove_at(best_index)
		_dirty = true
		_rebuild_preview()


func _tool_cycle_colour() -> void:
	var mode := mode_name()
	var data := level_data()
	if mode == "water_sort":
		var bottles: Array = data.get("bottles", [])
		if _selection < 0 or _selection >= bottles.size() or (bottles[_selection] as Array).is_empty():
			_status.text = "Select a bottle with segments first"
			return
		var bottle: Array = bottles[_selection]
		var index := _colour_cycle.find(str(bottle[bottle.size() - 1]))
		var next_colour: String = _colour_cycle[(index + 1) % _colour_cycle.size()]
		bottle[bottle.size() - 1] = next_colour
	elif mode == "bus_fill":
		if _selection < 0:
			_status.text = "Select a bus or queue first"
			return
		var target: Array = data.get("buses", []) if _selection < 100 else data.get("queues", [])
		var index := mini(_selection if _selection < 100 else _selection - 100, target.size() - 1)
		if index < 0:
			return
		var entry: Dictionary = target[index]
		var colour_index := _colour_cycle.find(str(entry.get("color", "red")))
		entry["color"] = _colour_cycle[(colour_index + 1) % _colour_cycle.size()]
	_dirty = true
	_rebuild_preview()


func _tool_add_segment() -> void:
	var data := level_data()
	var capacity := clampi(int(data.get("capacity", 4)), 3, 5)
	var bottles: Array = data.get("bottles", [])
	if _selection < 0 or _selection >= bottles.size():
		_status.text = "Select a bottle first"
		return
	var bottle: Array = bottles[_selection]
	if bottle.size() >= capacity:
		_status.text = "Bottle is full"
		return
	var next_colour: String = str(bottle[bottle.size() - 1]) if bottle.size() > 0 else "red"
	bottle.append(next_colour)
	_dirty = true
	_rebuild_preview()


func _tool_pop_segment() -> void:
	var data := level_data()
	var bottles: Array = data.get("bottles", [])
	if _selection < 0 or _selection >= bottles.size():
		_status.text = "Select a bottle first"
		return
	var bottle: Array = bottles[_selection]
	if bottle.is_empty():
		return
	bottle.pop_back()
	_dirty = true
	_rebuild_preview()


func _tool_add_bottle() -> void:
	var data := level_data()
	var bottles: Array = data.get("bottles", [])
	if bottles.size() >= 9:
		_status.text = "The layout fits at most 9 bottles"
		return
	bottles.append([])
	_selection = bottles.size() - 1
	_dirty = true
	_rebuild_preview()


func _tool_remove_bottle() -> void:
	var data := level_data()
	var bottles: Array = data.get("bottles", [])
	if bottles.size() <= 2:
		_status.text = "Keep at least 2 bottles"
		return
	bottles.pop_back()
	_selection = -1
	_dirty = true
	_rebuild_preview()


func _tool_capacity_up() -> void:
	var data := level_data()
	var capacity := clampi(int(data.get("capacity", 4)) + 1, 3, 5)
	data["capacity"] = capacity
	_dirty = true
	_rebuild_preview()


func _tool_capacity_down() -> void:
	var data := level_data()
	var capacity := clampi(int(data.get("capacity", 4)) - 1, 3, 5)
	data["capacity"] = capacity
	_dirty = true
	_rebuild_preview()


func _tool_step_up() -> void:
	var data := level_data()
	if _selection < 0:
		_status.text = "Select a bus or queue first"
		return
	if _selection < 100:
		var buses: Array = data.get("buses", [])
		var index := mini(_selection, buses.size() - 1)
		if index < 0:
			return
		var bus: Dictionary = buses[index]
		bus["capacity"] = mini(int(bus.get("capacity", 6)) + 1, 12)
	else:
		var queues: Array = data.get("queues", [])
		var q_index := mini(_selection - 100, queues.size() - 1)
		if q_index < 0:
			return
		var queue: Dictionary = queues[q_index]
		queue["count"] = mini(int(queue.get("count", 0)) + 1, 24)
	_dirty = true
	_rebuild_preview()


func _tool_step_down() -> void:
	var data := level_data()
	if _selection < 0:
		_status.text = "Select a bus or queue first"
		return
	if _selection < 100:
		var buses: Array = data.get("buses", [])
		var index := mini(_selection, buses.size() - 1)
		if index < 0:
			return
		var bus: Dictionary = buses[index]
		bus["capacity"] = maxi(int(bus.get("capacity", 6)) - 1, 1)
	else:
		var queues: Array = data.get("queues", [])
		var q_index := mini(_selection - 100, queues.size() - 1)
		if q_index < 0:
			return
		var queue: Dictionary = queues[q_index]
		queue["count"] = maxi(int(queue.get("count", 0)) - 1, 0)
	_dirty = true
	_rebuild_preview()


func _tool_add_bus() -> void:
	var data := level_data()
	var buses: Array = data.get("buses", [])
	if buses.size() >= 3:
		_status.text = "The layout fits at most 3 buses"
		return
	var colours_used := {}
	for entry: Variant in buses:
		colours_used[(entry as Dictionary).get("color", "")] = true
	for colour in _colour_cycle:
		if not colours_used.has(colour):
			buses.append({"color": colour, "capacity": 6})
			break
	_dirty = true
	_rebuild_preview()


func _tool_remove_bus() -> void:
	var data := level_data()
	var buses: Array = data.get("buses", [])
	if buses.size() <= 1:
		_status.text = "Keep at least 1 bus"
		return
	buses.pop_back()
	_selection = -1
	_dirty = true
	_rebuild_preview()


func _tool_add_queue() -> void:
	var data := level_data()
	var queues: Array = data.get("queues", [])
	if queues.size() >= 6:
		_status.text = "The layout fits at most 6 queues"
		return
	queues.append({"color": "red", "count": 4})
	_dirty = true
	_rebuild_preview()


func _tool_remove_queue() -> void:
	var data := level_data()
	var queues: Array = data.get("queues", [])
	if queues.size() <= 1:
		_status.text = "Keep at least 1 queue"
		return
	queues.pop_back()
	_selection = -1
	_dirty = true
	_rebuild_preview()


# ---------------------------------------------------------------- test play


func _start_test() -> void:
	if _testing:
		return
	_testing = true
	for child in _canvas.get_children():
		child.queue_free()
	_top_panel.visible = false
	_tool_panel.visible = false
	_test_panel.visible = true
	var scripts := {
		"water_sort": preload("res://scripts/kit/BottleFill.gd"),
		"bus_fill": preload("res://scripts/kit/BusFill.gd"),
		"save_me": preload("res://scripts/kit/SaveMe.gd"),
	}
	var script: GDScript = scripts.get(mode_name(), scripts["water_sort"])
	var test_node = (script as GDScript).new()
	if test_node.has_method("setup"):
		test_node.call("setup", level_data())
	_test_area = test_node
	add_child(test_node)
	if test_node.has_signal("solved"):
		test_node.connect("solved", _on_test_done.bind(true))
	if test_node.has_signal("failed"):
		test_node.connect("failed", _on_test_done.bind(false))
	_status.text = "Testing level — tap STOP when done"


func _on_test_done(won: bool) -> void:
	_status.text = "Level %s in test" % ("solved" if won else "failed")


func _stop_test() -> void:
	_testing = false
	if _test_area != null and is_instance_valid(_test_area):
		_test_area.queue_free()
	_test_area = null
	_top_panel.visible = true
	_tool_panel.visible = true
	_test_panel.visible = false
	_rebuild_preview()
