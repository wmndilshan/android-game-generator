class_name BottleFill
extends Node2D
## Bottle fill / water sort mode. Tap one bottle, tap another to pour; pour only
## onto an empty bottle or the same top colour. Merge every colour to win.

signal solved
signal stuck
signal changed

const DEFAULT_COLOURS := {
	"red": Color("#e8433a"),
	"blue": Color("#3a6df0"),
	"yellow": Color("#f5c518"),
	"green": Color("#3fb95a"),
	"purple": Color("#9a5ce6"),
	"orange": Color("#f28a26"),
	"cyan": Color("#22c1e8"),
	"pink": Color("#ee6fa8"),
}


class Droplet extends Node2D:
	var colour: Color = Color.WHITE

	func _draw() -> void:
		VectorArt.circle(self, Vector2.ZERO, 13.0, colour)
		VectorArt.circle(self, Vector2(4.0, -4.0), 4.0, Color(1.0, 1.0, 1.0, 0.55))


var capacity: int = 4
var bottles: Array[PackedStringArray] = []  # colour names, bottom -> top
var selected: int = -1
var history: Array[Array] = []
var moves: int = 0
var busy: bool = false
var view: Vector2 = Vector2(720.0, 1280.0)
var _nodes: Array[Bottle] = []
var _undo_button: Button


func setup(data: Dictionary) -> void:
	capacity = clampi(int(data.get("capacity", 4)), 3, 5)
	var raw: Variant = data.get("bottles", [])
	bottles.clear()
	if typeof(raw) == TYPE_ARRAY:
		for entry: Variant in raw:
			if typeof(entry) == TYPE_ARRAY:
				var bottle: PackedStringArray = PackedStringArray()
				for colour: Variant in entry:
					bottle.append(str(colour))
				bottles.append(bottle)
	if bottles.is_empty():
		bottles = [PackedStringArray(["red", "blue"]), PackedStringArray(["red", "blue"])]
	history.clear()
	moves = 0
	selected = -1


func _ready() -> void:
	Game.hints()
	view = get_viewport().get_visible_rect().size
	_build()
	get_viewport().size_changed.connect(_relayout)
	Game.set_objective(objective_text())


func colours() -> Dictionary:
	"""colour name -> display Colour, overridable through game_config.json gameplay.colours."""
	var table: Dictionary = {}
	for name: String in DEFAULT_COLOURS:
		table[name] = Config.color("gameplay.colours." + name, DEFAULT_COLOURS[name])
	return table


func objective_hint() -> String:
	return "Pour to merge every colour"


func objective_text() -> String:
	return "%s — %d / %d" % [objective_hint(), _merged_colours(), _colour_count()]


static func layout_positions(count: int, view: Vector2, total_height: float) -> Array[Vector2]:
	"""Grid positions (bottom centre of each bottle) for `count` bottles in a portrait view."""
	var positions: Array[Vector2] = []
	var columns := 2 if count <= 6 else 3
	var rows := ceili(float(count) / columns)
	var spacing_x := minf(view.x / (columns + 0.6), 250.0)
	var band_top := 210.0
	var band_bottom := maxf(view.y - 230.0, band_top + total_height)
	var band := band_bottom - band_top
	var spacing_y := minf((band - total_height) / maxf(rows - 1.0, 1.0), total_height + 130.0)
	var grid_height := (rows - 1) * spacing_y + total_height
	var base_y := (band_top + band_bottom) / 2.0 - grid_height / 2.0 + total_height
	for index in range(count):
		var row := index / columns
		var column := index % columns
		var in_row := mini(columns, count - row * columns)
		var x := view.x / 2.0 + (float(column) - (float(in_row) - 1.0) / 2.0) * spacing_x
		var y := base_y + (rows - 1 - row) * spacing_y
		positions.append(Vector2(x, y))
	return positions


func _build() -> void:
	for node in _nodes:
		if is_instance_valid(node):
			node.queue_free()
	_nodes.clear()
	var table := colours()
	var positions := layout_positions(bottles.size(), view, capacity * 52.0 + 30.0)
	for index in range(bottles.size()):
		var node := Bottle.new()
		node.capacity = capacity
		node.segments = bottles[index]
		node.colours = table
		node.position = positions[index]
		add_child(node)
		_nodes.append(node)
	if _undo_button == null:
		var layer := CanvasLayer.new()
		layer.layer = 5
		add_child(layer)
		_undo_button = Button.new()
		_undo_button.text = "UNDO"
		_undo_button.custom_minimum_size = Vector2(150.0, 84.0)
		UiStyle.button(_undo_button, Color(0.3, 0.32, 0.4), 26)
		_undo_button.pressed.connect(_undo)
		layer.add_child(_undo_button)
	_undo_button.position = Vector2(24.0, view.y - 120.0)
	_undo_button.disabled = history.is_empty()
	_refresh()


func _relayout() -> void:
	view = get_viewport().get_visible_rect().size
	_build()


func _refresh() -> void:
	for index in range(_nodes.size()):
		if is_instance_valid(_nodes[index]):
			_nodes[index].segments = bottles[index]
			_nodes[index].selected = index == selected
			_nodes[index].queue_redraw()
	if _undo_button != null:
		_undo_button.disabled = history.is_empty()
	Game.set_objective(objective_text())


func _colour_count() -> int:
	var seen := {}
	for bottle in bottles:
		for colour in bottle:
			seen[colour] = true
	return seen.size()


func _totals() -> Dictionary:
	var totals := {}
	for bottle in bottles:
		for colour in bottle:
			totals[colour] = totals.get(colour, 0) + 1
	return totals


func _uniform(bottle: PackedStringArray) -> bool:
	if bottle.is_empty():
		return false
	for colour in bottle:
		if colour != bottle[0]:
			return false
	return true


func _merged_colours() -> int:
	var totals := _totals()
	var placed := 0
	for colour in totals:
		for bottle in bottles:
			if _uniform(bottle) and bottle[0] == colour and bottle.size() == int(totals[colour]):
				placed += 1
				break
	return placed


func _top_run(index: int) -> int:
	var bottle := bottles[index]
	if bottle.is_empty():
		return 0
	var run := 0
	for i in range(bottle.size() - 1, -1, -1):
		if bottle[i] != bottle[bottle.size() - 1]:
			break
		run += 1
	return run


func _pour_allowed(source: int, target: int) -> int:
	"""Return the amount a legal pour moves, or 0 when illegal."""
	if source == target:
		return 0
	var from_bottle := bottles[source]
	var into_bottle := bottles[target]
	if from_bottle.is_empty():
		return 0
	var free := capacity - into_bottle.size()
	if free <= 0:
		return 0
	if not into_bottle.is_empty() and into_bottle[into_bottle.size() - 1] != from_bottle[from_bottle.size() - 1]:
		return 0
	return mini(_top_run(source), free)


func _unhandled_input(event: InputEvent) -> void:
	if busy or Game.over:
		return
	if event is InputEventScreenTouch and (event as InputEventScreenTouch).pressed:
		_tap((event as InputEventScreenTouch).position)
		get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and (event as InputEventMouseButton).pressed and not DisplayServer.is_touchscreen_available():
		_tap((event as InputEventMouseButton).position)
		get_viewport().set_input_as_handled()
	elif event is InputEventKey and event.is_action("undo") and event.is_pressed():
		_undo()


func _tap(position: Vector2) -> void:
	var index := _bottle_at(position)
	if index == -1:
		if selected != -1:
			selected = -1
			_refresh()
		return
	if selected == -1:
		if bottles[index].is_empty():
			_reject(index, "That bottle is empty")
			return
		selected = index
		Sfx.play("pickup")
		if is_instance_valid(_nodes[index]):
			var bounce := create_tween()
			bounce.tween_property(_nodes[index], "scale", Vector2(1.08, 1.08), 0.09)
			bounce.tween_property(_nodes[index], "scale", Vector2(1.04, 1.04), 0.07)
			bounce.tween_property(_nodes[index], "scale", Vector2.ONE, 0.07)
		_refresh()
		return
	if selected == index:
		selected = -1
		_refresh()
		return
	var amount := _pour_allowed(selected, index)
	if amount == 0:
		_reject(index, "Only pour onto empty or the same colour")
		return
	_pour(selected, index, amount)


func _bottle_at(position: Vector2) -> int:
	for index in range(_nodes.size()):
		if not is_instance_valid(_nodes[index]):
			continue
		var node := _nodes[index]
		var w := node.width() + 26.0
		var h := node.total_height() + 70.0
		var rect := Rect2(node.position - Vector2(w / 2.0, h), Vector2(w, h))
		if rect.has_point(position):
			return index
	return -1


func _reject(index: int, message: String) -> void:
	Sfx.play("hit")
	Game.say(message)
	if is_instance_valid(_nodes[index]):
		var node := _nodes[index]
		var start := node.position
		var tween := create_tween()
		tween.tween_property(node, "position:x", start.x + 10.0, 0.06)
		tween.tween_property(node, "position:x", start.x - 10.0, 0.06)
		tween.tween_property(node, "position:x", start.x, 0.06)


func _pour(source: int, target: int, amount: int) -> void:
	history.append(_snapshot())
	moves += 1
	busy = true
	var colour: String = bottles[source][bottles[source].size() - 1]
	var from_node: Bottle = _nodes[source]
	var into_node: Bottle = _nodes[target]
	var droplet := Droplet.new()
	droplet.colour = colours().get(colour, Color.WHITE)
	add_child(droplet)
	droplet.position = from_node.position + Vector2(0.0, -from_node.total_height() - 40.0)
	var into_top: Vector2 = into_node.position + Vector2(0.0, -into_node.total_height() - 40.0)
	var flight := create_tween()
	flight.tween_property(droplet, "position", into_top, 0.26).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
	flight.parallel().tween_property(droplet, "scale", Vector2(0.6, 1.3), 0.26)
	flight.tween_callback(_apply_pour.bind(source, target, amount, colour))
	flight.tween_callback(droplet.queue_free)
	if is_instance_valid(from_node):
		var squash := create_tween()
		squash.tween_property(from_node, "scale", Vector2(0.92, 1.05), 0.1)
		squash.tween_property(from_node, "scale", Vector2.ONE, 0.14)


func _apply_pour(source: int, target: int, amount: int, colour: String) -> void:
	for i in range(amount):
		bottles[source].remove_at(bottles[source].size() - 1)
		bottles[target].append(colour)
	selected = -1
	busy = false
	Sfx.play("pickup")
	if is_instance_valid(_nodes[target]):
		_nodes[target].flash = 1.0
		_nodes[target].queue_redraw()
	_refresh()
	changed.emit()
	_check_state()


func _snapshot() -> Array:
	var copy: Array = []
	for bottle in bottles:
		copy.append(bottle.duplicate())
	return copy


func _undo() -> void:
	if history.is_empty() or busy:
		return
	var restore: Array = history.pop_back()
	moves = maxi(moves - 1, 0)
	bottles.clear()
	for bottle in restore:
		bottles.append(PackedStringArray(bottle))
	selected = -1
	Sfx.play("hit")
	_build()
	changed.emit()


func _check_state() -> void:
	if _is_solved():
		solved.emit()
		return
	if not _any_move():
		stuck.emit()
		Game.say("No moves left — UNDO or restart")


func _is_solved() -> bool:
	var total := _colour_count()
	return total > 0 and _merged_colours() >= total


func _any_move() -> bool:
	for source in range(bottles.size()):
		for target in range(bottles.size()):
			if _pour_allowed(source, target) > 0:
				return true
	return false


func celebrate() -> void:
	for node in _nodes:
		if not is_instance_valid(node):
			continue
		var tween := create_tween()
		tween.tween_property(node, "scale", Vector2(1.12, 0.9), 0.12)
		tween.tween_property(node, "scale", Vector2(0.94, 1.08), 0.12)
		tween.tween_property(node, "scale", Vector2.ONE, 0.16)
