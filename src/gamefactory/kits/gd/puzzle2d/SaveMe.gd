class_name SaveMe
extends Node2D
## Save me / pull the pin mode. Gold coins and lava balls rest on pins above the
## hero; pull pins in the right order so only gold reaches the hero.

signal solved
signal failed
signal changed

const WALL := 40.0
const COIN_RADIUS := 15.0
const HAZARD_RADIUS := 17.0


class Coin extends RigidBody2D:
	func _init() -> void:
		var shape := CollisionShape2D.new()
		var circle := CircleShape2D.new()
		circle.radius = COIN_RADIUS
		shape.shape = circle
		add_child(shape)
		mass = 0.6

	func _draw() -> void:
		VectorArt.ring(self, Vector2.ZERO, COIN_RADIUS - 1.0, Color("#f4c542"), 4.0)
		VectorArt.dot(self, Vector2.ZERO, COIN_RADIUS - 4.0, Color("#ffd76a"))
		VectorArt.dot(self, Vector2(-3.0, -4.0), 2.4, Color(1.0, 1.0, 1.0, 0.6))


class Hazard extends RigidBody2D:
	func _init() -> void:
		var shape := CollisionShape2D.new()
		var circle := CircleShape2D.new()
		circle.radius = HAZARD_RADIUS
		shape.shape = circle
		add_child(shape)
		mass = 0.7

	func _draw() -> void:
		VectorArt.dot(self, Vector2.ZERO, HAZARD_RADIUS, Color("#e5473f"))
		for i in range(8):
			var angle := TAU * i / 8.0
			var tip := Vector2(cos(angle), sin(angle)) * (HAZARD_RADIUS + 5.0)
			var base_a := Vector2(cos(angle + 0.25), sin(angle + 0.25)) * (HAZARD_RADIUS - 6.0)
			var base_b := Vector2(cos(angle - 0.25), sin(angle - 0.25)) * (HAZARD_RADIUS - 6.0)
			draw_polygon(PackedVector2Array([tip, base_a, base_b]), PackedColorArray([Color("#e5473f")]))
		VectorArt.dot(self, Vector2(-4.0, -4.0), 2.2, Color(1.0, 1.0, 1.0, 0.5))


class Pin extends StaticBody2D:
	var width: float = 300.0
	var height: float = 16.0
	var pulled: bool = false

	func setup(w: float, h: float) -> void:
		width = w
		height = h
		var shape := CollisionShape2D.new()
		var box := RectangleShape2D.new()
		box.size = Vector2(width, height)
		shape.shape = box
		add_child(shape)

	func _draw() -> void:
		if pulled:
			return
		var body := Color("#8f97a3").lightened(0.1)
		VectorArt.rounded_rect(self, Rect2(Vector2(-width / 2.0, -height / 2.0), Vector2(width, height)), body, height / 2.0)
		VectorArt.ring(self, Vector2(width / 2.0 - 12.0, 0.0), 12.0, Color("#e8edf2"), 5.0)
		VectorArt.rounded_rect(self, Rect2(Vector2(-width / 2.0, -height / 2.0 - 3.0), Vector2(width, 5.0)), Color(1.0, 1.0, 1.0, 0.28), 2.0)


class Hero extends Area2D:
	var face_colour: Color = Color("#f4d29c")

	func _init() -> void:
		var shape := CollisionShape2D.new()
		var box := RectangleShape2D.new()
		box.size = Vector2(320.0, 120.0)
		shape.shape = box
		shape.position = Vector2(0.0, 40.0)
		add_child(shape)
		monitoring = true
		monitorable = false

	func _draw() -> void:
		# little character waiting at the bottom of the pit
		VectorArt.rounded_rect(self, Rect2(Vector2(-160.0, 10.0), Vector2(320.0, 26.0)), Color(0.1, 0.12, 0.16, 0.4), 12.0)
		VectorArt.face(self, Vector2(0.0, -14.0), 26.0, face_colour)
		VectorArt.rounded_rect(self, Rect2(Vector2(-22.0, 8.0), Vector2(44.0, 34.0)), Color("#3f7ce0"), 12.0)


var view: Vector2 = Vector2(720.0, 1280.0)
var hero: Hero
var total_coins: int = 0
var collected: int = 0
var done: bool = false
var moves: int = 0
var level_data: Dictionary = {}


func setup(data: Dictionary) -> void:
	# Build happens in _ready once the node is inside the tree and has a viewport.
	level_data = data


func _ready() -> void:
	Game.hints()
	total_coins = 0
	collected = 0
	done = false
	moves = 0
	view = get_viewport().get_visible_rect().size
	_rebuild()
	get_viewport().size_changed.connect(_relayout)
	Game.set_objective(objective_text())


func _relayout() -> void:
	view = get_viewport().get_visible_rect().size
	_rebuild()


func _rebuild() -> void:
	for child in get_children():
		child.queue_free()
	total_coins = 0
	collected = 0
	# Level data arrives in design coordinates (720x1280 portrait). Offset only —
	# never scale physics bodies — and clamp so the play area stays on screen.
	position = Vector2(maxf((view.x - 720.0) / 2.0, 0.0), 0.0)
	scale = Vector2.ONE
	_build(level_data)


func _build(data: Dictionary) -> void:
	var hero_data: Dictionary = data.get("hero", {}) if typeof(data.get("hero", {})) == TYPE_DICTIONARY else {}
	var hero_x := float(hero_data.get("x", 360.0))
	var hero_y := float(hero_data.get("y", 1180.0))
	hero = Hero.new()
	hero.position = Vector2(hero_x, hero_y)
	hero.body_entered.connect(_on_hero_body)
	add_child(hero)
	_build_walls()
	var pins: Variant = data.get("pins", [])
	if typeof(pins) == TYPE_ARRAY:
		for entry: Variant in pins:
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var pin_data: Dictionary = entry
			var pin := Pin.new()
			pin.setup(float(pin_data.get("w", 300.0)), float(pin_data.get("h", 16.0)))
			pin.position = Vector2(float(pin_data.get("x", 360.0)), float(pin_data.get("y", 600.0)))
			pin.input_pickable = false
			add_child(pin)
	var coins: Variant = data.get("coins", [])
	if typeof(coins) == TYPE_ARRAY:
		for entry: Variant in coins:
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var coin_data: Dictionary = entry
			var coin := Coin.new()
			coin.position = Vector2(float(coin_data.get("x", 360.0)), float(coin_data.get("y", 200.0)))
			add_child(coin)
			total_coins += 1
	var hazards: Variant = data.get("hazards", [])
	if typeof(hazards) == TYPE_ARRAY:
		for entry: Variant in hazards:
			if typeof(entry) != TYPE_DICTIONARY:
				continue
			var hazard_data: Dictionary = entry
			var hazard := Hazard.new()
			hazard.position = Vector2(float(hazard_data.get("x", 360.0)), float(hazard_data.get("y", 160.0)))
			add_child(hazard)


func _build_walls() -> void:
	for spec in [[Vector2(-WALL / 2.0, 640.0), Vector2(WALL, 1280.0)], [Vector2(720.0 + WALL / 2.0, 640.0), Vector2(WALL, 1280.0)]]:
		var wall := StaticBody2D.new()
		wall.position = spec[0]
		var shape := CollisionShape2D.new()
		var box := RectangleShape2D.new()
		box.size = spec[1]
		shape.shape = box
		wall.add_child(shape)
		add_child(wall)


func objective_hint() -> String:
	return "Pull pins so only the gold reaches the hero"


func objective_text() -> String:
	return "%s — %d / %d" % [objective_hint(), collected, maxi(total_coins, 1)]


func _unhandled_input(event: InputEvent) -> void:
	if done or Game.over:
		return
	if event is InputEventScreenTouch and (event as InputEventScreenTouch).pressed:
		_pull_pin_at((event as InputEventScreenTouch).position)
		get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and (event as InputEventMouseButton).pressed and not DisplayServer.is_touchscreen_available():
		_pull_pin_at((event as InputEventMouseButton).position)
		get_viewport().set_input_as_handled()


func _pull_pin_at(point: Vector2) -> void:
	# The play area is scaled/centred inside this node, so convert the
	# viewport tap into the node's local coordinates first.
	var local := to_local(point)
	var closest: Pin = null
	var closest_distance := 60.0
	for child in get_children():
		if child is Pin and not (child as Pin).pulled:
			var pin := child as Pin
			var distance := (local - pin.position).length()
			if distance < closest_distance:
				closest = pin
				closest_distance = distance
	if closest == null:
		return
	closest.pulled = true
	var tween := create_tween()
	tween.tween_property(closest, "position:x", closest.position.x + 360.0, 0.35).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_IN)
	tween.parallel().tween_property(closest, "modulate:a", 0.0, 0.35)
	tween.tween_callback(closest.queue_free)
	moves += 1
	Sfx.play("jump")
	changed.emit()


func _on_hero_body(body: Node) -> void:
	if done or Game.over:
		return
	if body is Coin:
		collected += 1
		Sfx.play("pickup")
		body.queue_free()
		Game.add_score(10)
		Game.set_objective(objective_text())
		if collected >= total_coins:
			done = true
			solved.emit()
	elif body is Hazard:
		done = true
		Sfx.play("lose")
		failed.emit()


func celebrate() -> void:
	if hero != null and is_instance_valid(hero):
		var tween := create_tween()
		tween.tween_property(hero, "scale", Vector2(1.2, 0.85), 0.12)
		tween.tween_property(hero, "scale", Vector2.ONE, 0.16)
