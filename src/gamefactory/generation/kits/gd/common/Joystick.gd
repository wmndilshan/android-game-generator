class_name Joystick
extends Control
## On-screen thumb stick. Feeds the move_* input actions so keyboard and touch share one code path.

var vector: Vector2 = Vector2.ZERO
var _touch: int = -1
var _radius: float = 90.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		var touch := event as InputEventScreenTouch
		if touch.pressed and _touch == -1 and get_global_rect().has_point(touch.position):
			_touch = touch.index
			_move_to(touch.position)
			get_viewport().set_input_as_handled()
		elif not touch.pressed and touch.index == _touch:
			_touch = -1
			_set_vector(Vector2.ZERO)
	elif event is InputEventScreenDrag:
		var drag := event as InputEventScreenDrag
		if drag.index == _touch:
			_move_to(drag.position)
			get_viewport().set_input_as_handled()


func _move_to(point: Vector2) -> void:
	var centre: Vector2 = get_global_rect().get_center()
	_set_vector(((point - centre) / _radius).limit_length(1.0))


func _set_vector(value: Vector2) -> void:
	vector = value
	_drive("move_left", maxf(-value.x, 0.0))
	_drive("move_right", maxf(value.x, 0.0))
	_drive("move_forward", maxf(-value.y, 0.0))
	_drive("move_back", maxf(value.y, 0.0))
	queue_redraw()


func _drive(action: String, strength: float) -> void:
	if strength > 0.08:
		Input.action_press(action, strength)
	else:
		Input.action_release(action)


func _draw() -> void:
	var centre: Vector2 = size / 2.0
	draw_circle(centre, _radius, Color(1, 1, 1, 0.12))
	draw_arc(centre, _radius, 0.0, TAU, 48, Color(1, 1, 1, 0.35), 3.0)
	draw_circle(centre + vector * _radius * 0.6, _radius * 0.38, Color(1, 1, 1, 0.55))
