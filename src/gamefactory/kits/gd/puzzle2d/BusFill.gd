class_name BusFill
extends Node2D
## Colour bus fill mode: tap a waiting queue and its riders walk onto the bus of
## the same colour. A full bus drives off; empty every queue to win.

signal solved
signal stuck
signal changed


class Bus extends Node2D:
	var colour: Color = Color.WHITE
	var colour_name: String = "red"
	var capacity: int = 6
	var boarded: int = 0
	var departed: bool = false

	func size_vec() -> Vector2:
		return Vector2(210.0, 116.0)

	func _draw() -> void:
		var s := size_vec()
		var body := Rect2(-s.x / 2.0, -s.y / 2.0, s.x, s.y)
		VectorArt.rounded_rect(self, body, colour.darkened(0.05), 26.0)
		VectorArt.rounded_outline(self, body, Color(1.0, 1.0, 1.0, 0.5), 26.0, 4.0)
		# window band
		VectorArt.rounded_rect(self, Rect2(-s.x / 2.0 + 16.0, -s.y / 2.0 + 14.0, s.x - 32.0, 34.0), Color(0.92, 0.97, 1.0, 0.85), 12.0)
		# wheels
		VectorArt.dot(self, Vector2(-s.x * 0.3, s.y / 2.0 - 4.0), 16.0, Color(0.16, 0.16, 0.2), Color(1.0, 1.0, 1.0, 0.35))
		VectorArt.dot(self, Vector2(s.x * 0.3, s.y / 2.0 - 4.0), 16.0, Color(0.16, 0.16, 0.2), Color(1.0, 1.0, 1.0, 0.35))
		# boarded rider dots on the side
		var seats := mini(boarded, capacity)
		var dot_space := 22.0
		var start_x := -dot_space * (mini(capacity, 8) - 1) / 2.0
		for i in range(mini(capacity, 8)):
			var filled := i < mini(seats, 8)
			VectorArt.dot(self, Vector2(start_x + i * dot_space, 26.0), 7.5, colour.lightened(0.25) if filled else Color(1.0, 1.0, 1.0, 0.35), Color(0.1, 0.1, 0.14, 0.4))
		if boarded > 8:
			VectorArt.dot(self, Vector2(start_x + 8 * dot_space, 26.0), 7.5, colour.lightened(0.25), Color(0.1, 0.1, 0.14, 0.4))


class QueueGroup extends Node2D:
	var colour: Color = Color.WHITE
	var colour_name: String = "red"
	var count: int = 0

	func panel_size() -> Vector2:
		return Vector2(190.0, 150.0)

	func _draw() -> void:
		var s := panel_size()
		var body := Rect2(-s.x / 2.0, -s.y / 2.0, s.x, s.y)
		VectorArt.rounded_rect(self, body, Color(0.1, 0.12, 0.16, 0.55), 24.0)
		VectorArt.rounded_outline(self, body, colour.lightened(0.2), 24.0, 5.0)
		var shown := mini(count, 8)
		var dot_space := 21.0
		var start_x := -dot_space * (shown - 1) / 2.0 if shown > 0 else 0.0
		for i in range(shown):
			VectorArt.dot(self, Vector2(start_x + i * dot_space, -12.0), 8.0, colour, Color(0.1, 0.1, 0.14, 0.45))
		if count > 8:
			var extra := "+%d" % (count - 8)
			draw_string(ThemeDB.fallback_font, Vector2(-30.0, 48.0), extra, HORIZONTAL_ALIGNMENT_CENTER, 60.0, 22, Color.WHITE)
		# small colour tag
		VectorArt.rounded_rect(self, Rect2(-26.0, s.y / 2.0 - 34.0, 52.0, 22.0), colour, 10.0)

	func hit_rect() -> Rect2:
		var s := panel_size()
		return Rect2(position - s / 2.0, s)


class Walker extends Node2D:
	var colour: Color = Color.WHITE

	func _draw() -> void:
		VectorArt.dot(self, Vector2.ZERO, 13.0, colour, Color(0.1, 0.1, 0.14, 0.5))
		VectorArt.dot(self, Vector2(-3.5, -2.0), 1.8, Color(0.12, 0.12, 0.16))
		VectorArt.dot(self, Vector2(3.5, -2.0), 1.8, Color(0.12, 0.12, 0.16))


var buses: Array[Dictionary] = []  # {colour_name, colour, capacity, node, boarded, departed}
var queues: Array[Dictionary] = []  # {colour_name, colour, count, node}
var view: Vector2 = Vector2(720.0, 1280.0)
var busy: bool = false
var _boarding: int = 0


func setup(data: Dictionary) -> void:
	buses.clear()
	queues.clear()
	var colours := colour_table()
	var raw_buses: Variant = data.get("buses", [])
	if typeof(raw_buses) == TYPE_ARRAY:
		for entry: Variant in raw_buses:
			if typeof(entry) == TYPE_DICTIONARY:
				var name := str((entry as Dictionary).get("color", "red"))
				buses.append({
					"colour_name": name,
					"colour": colours.get(name, Color.WHITE),
					"capacity": int((entry as Dictionary).get("capacity", 6)),
					"boarded": 0,
					"departed": false,
					"node": null,
				})
	var raw_queues: Variant = data.get("queues", [])
	if typeof(raw_queues) == TYPE_ARRAY:
		for entry: Variant in raw_queues:
			if typeof(entry) == TYPE_DICTIONARY:
					var qname := str((entry as Dictionary).get("color", "red"))
					queues.append({
						"colour_name": qname,
						"colour": colours.get(qname, Color.WHITE),
						"count": int((entry as Dictionary).get("count", 0)),
						"node": null,
					})
	if buses.is_empty():
		buses.append({"colour_name": "red", "colour": colours["red"], "capacity": 4, "boarded": 0, "departed": false, "node": null})
	if queues.is_empty():
		queues.append({"colour_name": "red", "colour": colours["red"], "count": 4, "node": null})


func _ready() -> void:
	Game.hints()
	view = get_viewport().get_visible_rect().size
	_build()
	get_viewport().size_changed.connect(_relayout)
	Game.set_objective(objective_text())


func colour_table() -> Dictionary:
	var table: Dictionary = {}
	for name: String in BottleFill.DEFAULT_COLOURS:
		table[name] = Config.color("gameplay.colours." + name, BottleFill.DEFAULT_COLOURS[name])
	return table


func objective_hint() -> String:
	return "Fill every bus"


func objective_text() -> String:
	return "%s — %d riders waiting" % [objective_hint(), _riders_left()]


func _riders_left() -> int:
	var total := 0
	for queue in queues:
		total += int(queue["count"])
	return total


func _build() -> void:
	for entry in buses + queues:
		var node: Node2D = entry.get("node")
		if node != null and is_instance_valid(node):
			node.queue_free()
		entry["node"] = null
	for entry in buses:
		var bus := Bus.new()
		bus.colour = entry["colour"]
		bus.colour_name = entry["colour_name"]
		bus.capacity = int(entry["capacity"])
		bus.boarded = int(entry["boarded"])
		entry["node"] = bus
		add_child(bus)
	for entry in queues:
		var queue := QueueGroup.new()
		queue.colour = entry["colour"]
		queue.colour_name = entry["colour_name"]
		queue.count = int(entry["count"])
		entry["node"] = queue
		add_child(queue)
	_layout()


func _layout() -> void:
	# buses across the top
	var bus_count := buses.size()
	var bus_space := minf(view.x / (bus_count + 0.4), 250.0)
	for index in range(bus_count):
		var bus: Bus = buses[index]["node"]
		if bus == null:
			continue
		var x := view.x / 2.0 + (float(index) - (float(bus_count) - 1.0) / 2.0) * bus_space
		bus.position = Vector2(x, 340.0)
		bus.queue_redraw()
	# queues in rows below
	var column_count := 2
	var queue_count := queues.size()
	var row_height := 190.0
	for index in range(queue_count):
		var queue: QueueGroup = queues[index]["node"]
		if queue == null:
			continue
		var row := index / column_count
		var column := index % column_count
		var in_row := mini(column_count, queue_count - row * column_count)
		var x := view.x / 2.0 + (float(column) - (float(in_row) - 1.0) / 2.0) * (view.x / 2.6)
		var y := 760.0 + row * row_height
		queue.position = Vector2(x, y)
		queue.queue_redraw()


func _relayout() -> void:
	view = get_viewport().get_visible_rect().size
	_layout()


func _refresh() -> void:
	for entry in buses:
		var bus: Bus = entry["node"]
		if bus != null and is_instance_valid(bus):
			bus.boarded = int(entry["boarded"])
			bus.departed = bool(entry["departed"])
			bus.queue_redraw()
	for entry in queues:
		var queue: QueueGroup = entry["node"]
		if queue != null and is_instance_valid(queue):
			queue.count = int(entry["count"])
			queue.queue_redraw()
	Game.set_objective(objective_text())


func _unhandled_input(event: InputEvent) -> void:
	if busy or Game.over:
		return
	if event is InputEventScreenTouch and (event as InputEventScreenTouch).pressed:
		_tap((event as InputEventScreenTouch).position)
		get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and (event as InputEventMouseButton).pressed:
		_tap((event as InputEventMouseButton).position)
		get_viewport().set_input_as_handled()


func _tap(position: Vector2) -> void:
	for entry in queues:
		var queue: QueueGroup = entry["node"]
		if queue == null or not is_instance_valid(queue) or int(entry["count"]) <= 0:
			continue
		if queue.hit_rect().has_point(position):
			_board(entry)
			return


class Walker2 extends Node2D:
	pass


func _board(queue: Dictionary) -> void:
	var colour_name: String = queue["colour_name"]
	var bus_entry: Dictionary = {}
	var free := 0
	for entry in buses:
		if str(entry["colour_name"]) != colour_name or bool(entry["departed"]):
			continue
		var seats := int(entry["capacity"]) - int(entry["boarded"])
		if seats > free:
			free = seats
			bus_entry = entry
	if free <= 0:
		_reject(queue, "No seats left for that colour")
		return
	var riders := mini(int(queue["count"]), free)
	var queue_node: QueueGroup = queue["node"]
	var bus: Bus = bus_entry["node"]
	_boarding += riders
	for i in range(riders):
		var walker := Walker.new()
		walker.colour = queue["colour"]
		add_child(walker)
		var start := queue_node.position + Vector2(-60.0 + 18.0 * (i % 8), -12.0)
		var door := bus.position + Vector2(0.0, 30.0)
		walker.position = start
		var walk := create_tween()
		walk.tween_property(walker, "position", Vector2(start.x, start.y - 90.0), 0.22).set_trans(Tween.TRANS_SINE)
		walk.tween_property(walker, "position", Vector2(door.x, door.y - 6.0 + 14.0 * (i % 3)), 0.3).set_trans(Tween.TRANS_SINE)
		walk.tween_callback(_rider_arrived.bind(queue, bus_entry, walker))
		if i == 0:
			Sfx.play("pickup", -6.0)


class WalkerX extends Node2D:
	pass


func _rider_arrived(queue: Dictionary, bus_entry: Dictionary, walker: Walker) -> void:
	if is_instance_valid(walker):
		walker.queue_free()
	_boarding -= 1
	bus_entry["boarded"] = int(bus_entry["boarded"]) + 1
	queue["count"] = int(queue["count"]) - 1
	if is_instance_valid(bus_entry["node"]):
		(bus_entry["node"] as Bus).queue_redraw()
	if is_instance_valid(queue["node"]):
		(queue["node"] as QueueGroup).queue_redraw()
	Game.set_objective(objective_text())
	changed.emit()
	if int(bus_entry["boarded"]) >= int(bus_entry["capacity"]):
		_depart(bus_entry)
	_check_stuck()
	if _riders_left() == 0 and _boarding == 0:
		busy = true
		await get_tree().create_timer(0.55).timeout
		busy = false
		solved.emit()


class WalkerY extends Node2D:
	pass


func _depart(bus_entry: Dictionary) -> void:
	if bool(bus_entry["departed"]):
		return
	bus_entry["departed"] = true
	var bus: Bus = bus_entry["node"]
	if bus == null or not is_instance_valid(bus):
		return
	Sfx.play("boost")
	var drive := create_tween()
	drive.tween_property(bus, "position:x", bus.position.x + 640.0, 0.7).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	drive.parallel().tween_property(bus, "rotation", -0.08, 0.7)
	drive.tween_callback(bus.queue_free)
	bus_entry["node"] = null


func _reject(queue: Dictionary, message: String) -> void:
	Sfx.play("hit")
	Game.say(message)
	var node: QueueGroup = queue["node"]
	if node != null and is_instance_valid(node):
		var start := node.position
		var tween := create_tween()
		tween.tween_property(node, "position:x", start.x + 12.0, 0.07)
		tween.tween_property(node, "position:x", start.x - 12.0, 0.07)
		tween.tween_property(node, "position:x", start.x, 0.07)


func _check_stuck() -> void:
	# A colour can dead-end when every bus of that colour is gone and riders still wait.
	var remaining := _riders_left()
	if remaining == 0:
		return
	for queue in queues:
		if int(queue["count"]) <= 0:
			continue
		var seats := 0
		for entry in buses:
			if str(entry["colour_name"]) == str(queue["colour_name"]) and not bool(entry["departed"]):
				seats += int(entry["capacity"]) - int(entry["boarded"])
		if seats == 0:
			stuck.emit()
			Game.say("Those riders have no bus left — restart")
			return


func celebrate() -> void:
	for entry in queues:
		var node: QueueGroup = entry["node"]
		if node != null and is_instance_valid(node):
			var tween := create_tween()
			tween.tween_property(node, "scale", Vector2(1.1, 0.92), 0.12)
			tween.tween_property(node, "scale", Vector2.ONE, 0.14)
