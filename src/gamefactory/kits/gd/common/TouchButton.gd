class_name TouchButton
extends Control
## Round on-screen button holding an input action while touched. Multi-touch safe.

var action: String = "fire"
var caption: String = ""
var tint: Color = Color(0.25, 0.55, 0.9)
var _touch: int = -1
var _held: bool = false


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		var touch := event as InputEventScreenTouch
		if touch.pressed and _touch == -1 and _inside(touch.position):
			_touch = touch.index
			_set_held(true)
			get_viewport().set_input_as_handled()
		elif not touch.pressed and touch.index == _touch:
			_touch = -1
			_set_held(false)


func _inside(point: Vector2) -> bool:
	return get_global_rect().get_center().distance_to(point) <= size.x * 0.6


func _set_held(value: bool) -> void:
	_held = value
	if value:
		Input.action_press(action)
	else:
		Input.action_release(action)
	queue_redraw()


func _draw() -> void:
	var centre: Vector2 = size / 2.0
	var radius: float = size.x * 0.5
	var fill: Color = tint.darkened(0.35) if not _held else tint
	fill.a = 0.55 if not _held else 0.85
	draw_circle(centre + Vector2(0, 4), radius, Color(0, 0, 0, 0.25))
	draw_circle(centre, radius, fill)
	draw_arc(centre, radius - 2.0, 0.0, TAU, 48, Color(1, 1, 1, 0.85 if _held else 0.6), 3.0)
	draw_arc(centre, radius * 0.78, PI * 1.1, PI * 1.9, 20, Color(1, 1, 1, 0.22), 6.0)
	var font: Font = ThemeDB.fallback_font
	var font_size: int = 24 if size.x > 130.0 else 20
	var text_size: Vector2 = font.get_string_size(caption, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size)
	draw_string_outline(font, centre + Vector2(-text_size.x / 2.0, font_size * 0.33), caption, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, 5, Color(0, 0, 0, 0.7))
	draw_string(font, centre + Vector2(-text_size.x / 2.0, font_size * 0.33), caption, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, Color.WHITE)
