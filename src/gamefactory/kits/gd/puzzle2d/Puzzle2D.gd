extends Node2D
## 2D fill/puzzle kit root. One levels.json pack drives the whole game; each
## level names its mode (bottle fill, bus fill or save me) and the kit builds it.
## The in-game level editor (debug builds) opens from the EDIT button or by
## launching with: godot --path . -- --level-editor

const MODE_SCRIPTS := {
	"water_sort": preload("res://scripts/kit/BottleFill.gd"),
	"bus_fill": preload("res://scripts/kit/BusFill.gd"),
	"save_me": preload("res://scripts/kit/SaveMe.gd"),
}

const EDITOR_SCRIPT := preload("res://scripts/kit/Editor2D.gd")


class Confetti extends Node2D:
	var colour: Color = Color.WHITE

	func _draw() -> void:
		draw_rect(Rect2(-5.0, -7.0, 10.0, 14.0), colour)
		draw_rect(Rect2(-5.0, -7.0, 10.0, 4.0), colour.lightened(0.35))

var levels: Levels
var mode: Node
var mode_name: String = "water_sort"
var hud: TouchHud
var advance_lock: bool = false
var _editor
var _edit_button: Button
var _backdrop: Node2D
var _moves_label: Label


func _ready() -> void:
	Game.reset()
	Game.score_key = "levels"
	_build_backdrop()
	levels = Levels.new()
	add_child(levels)
	hud = TouchHud.new()
	add_child(hud)
	_build_moves_label()
	var level_count: int = levels.count()
	if level_count == 0:
		levels.set_pack(_fallback_pack())
	Game.add_score(levels.current + 1)
	Game.hints()
	if _editor_requested():
		_open_editor()
		return
	_load_level()
	_add_edit_button()


func _build_moves_label() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 5
	add_child(layer)
	_moves_label = Label.new()
	_moves_label.add_theme_font_size_override("font_size", 22)
	_moves_label.add_theme_color_override("font_color", Color.WHITE)
	_moves_label.add_theme_color_override("font_outline_color", Color(0.0, 0.0, 0.0, 0.85))
	_moves_label.add_theme_constant_override("outline_size", 6)
	_moves_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_moves_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(_moves_label)
	_layout_moves_label()
	get_viewport().size_changed.connect(_layout_moves_label)


func _layout_moves_label() -> void:
	if _moves_label == null:
		return
	var view: Vector2 = get_viewport().get_visible_rect().size
	_moves_label.position = Vector2(view.x / 2.0 - 160.0, 102.0)
	_moves_label.size = Vector2(320.0, 30.0)


func _update_moves_label() -> void:
	if _moves_label == null:
		return
	if mode == null or not is_instance_valid(mode):
		_moves_label.text = ""
		return
	var value: Variant = mode.get("moves")
	if value == null:
		_moves_label.text = ""
	else:
		_moves_label.text = "Moves %d" % [int(value)]


func _editor_requested() -> bool:
	for arg in OS.get_cmdline_user_args():
		if "level-editor" in str(arg):
			return true
	return false


func _editor_available() -> bool:
	# editor.enabled: true/false/auto — auto shows it in debug builds only.
	var setting: Variant = Config.value("editor.enabled", "auto")
	if setting is bool:
		return bool(setting)
	return OS.is_debug_build()


func _build_backdrop() -> void:
	_backdrop = Node2D.new()
	_backdrop.set_script(null)
	add_child(_backdrop)
	var draw := func() -> void:
		var view: Vector2 = _backdrop.get_viewport().get_visible_rect().size
		var top: Color = Config.color("palette.sky_top", Color("#4a6fa3")).darkened(0.12)
		var bottom: Color = Config.color("palette.ground", Color("#5a7340")).darkened(0.3)
		var steps := 30
		for i in steps:
			var t := float(i) / steps
			_backdrop.draw_rect(Rect2(0.0, t * view.y, view.x, view.y / steps + 1.0), top.lerp(bottom, t))
	_backdrop.draw.connect(draw)
	_backdrop.queue_redraw()


func _fallback_pack() -> Dictionary:
	return {
		"version": 1,
		"levels": [
			{"id": "pour-01", "name": "First Pour", "mode": "water_sort", "data": {"capacity": 3, "bottles": [["red", "red", "blue"], ["blue", "blue"], []]}},
			{"id": "route-01", "name": "First Route", "mode": "bus_fill", "data": {"buses": [{"color": "red", "capacity": 4}], "queues": [{"color": "red", "count": 4}]}},
			{"id": "rescue-01", "name": "First Rescue", "mode": "save_me", "data": {"pins": [{"x": 360.0, "y": 620.0, "w": 500.0, "h": 16.0}], "coins": [{"x": 260.0, "y": 300.0}, {"x": 460.0, "y": 300.0}], "hazards": [], "hero": {"x": 360.0, "y": 1180.0}}},
		],
	}


func _load_level() -> void:
	if mode != null and is_instance_valid(mode):
		mode.queue_free()
	mode = null
	var level := levels.get_level(levels.current)
	if level.is_empty():
		level = _fallback_pack()["levels"][0]
	mode_name = str(level.get("mode", "water_sort"))
	var forced := str(Config.value("gameplay.mode", "auto"))
	if forced != "auto" and MODE_SCRIPTS.has(forced):
		mode_name = forced
	var script: GDScript = MODE_SCRIPTS.get(mode_name, MODE_SCRIPTS["water_sort"])
	mode = (script as GDScript).new()
	if mode.has_method("setup"):
		mode.call("setup", level.get("data", {}))
	add_child(mode)
	if mode.has_signal("solved"):
		mode.connect("solved", _on_solved)
	if mode.has_signal("failed"):
		mode.connect("failed", _on_failed)
	if mode.has_signal("stuck"):
		mode.connect("stuck", _on_stuck)
	if mode.has_method("objective_text"):
		Game.set_objective(str(mode.call("objective_text")))
	if mode.has_signal("changed"):
		mode.connect("changed", _update_moves_label)
	_update_moves_label()


func _add_edit_button() -> void:
	if not _editor_available():
		return
	var layer := CanvasLayer.new()
	layer.layer = 6
	add_child(layer)
	_edit_button = Button.new()
	_edit_button.text = "EDIT"
	_edit_button.custom_minimum_size = Vector2(150.0, 84.0)
	UiStyle.button(_edit_button, Color(0.3, 0.32, 0.4), 26)
	_edit_button.pressed.connect(_open_editor)
	layer.add_child(_edit_button)
	_layout_edit_button()
	get_viewport().size_changed.connect(_layout_edit_button)


func _layout_edit_button() -> void:
	if _edit_button == null:
		return
	var view: Vector2 = get_viewport().get_visible_rect().size
	_edit_button.position = Vector2(24.0, view.y - 100.0)


func _open_editor() -> void:
	if mode != null and is_instance_valid(mode):
		mode.queue_free()
	mode = null
	if _edit_button != null:
		_edit_button.visible = false
	_editor = (EDITOR_SCRIPT as GDScript).new()
	_editor.pack = levels.pack
	_editor.current = levels.current
	_editor.closed.connect(_close_editor)
	add_child(_editor)


func _close_editor(reload_pack: bool) -> void:
	if _editor != null and is_instance_valid(_editor):
		_editor.queue_free()
	_editor = null
	if reload_pack:
		levels.reload()
		levels.current = clampi(levels.current, 0, maxi(levels.count() - 1, 0))
	if _edit_button != null:
		_edit_button.visible = true
	_load_level()


func _celebrate_confetti() -> void:
	var rng := RandomNumberGenerator.new()
	rng.randomize()
	var view: Vector2 = get_viewport().get_visible_rect().size
	var palette := [Color("#e8433a"), Color("#f5c518"), Color("#3fb95a"), Color("#3a6df0"), Color("#9a5ce6"), Color("#ee6fa8")]
	for i in range(26):
		var piece := Confetti.new()
		piece.colour = palette[i % palette.size()]
		add_child(piece)
		piece.position = Vector2(rng.randf_range(40.0, maxf(view.x - 40.0, 80.0)), rng.randf_range(80.0, 220.0))
		piece.rotation = rng.randf_range(-0.6, 0.6)
		var fall := create_tween()
		fall.tween_property(piece, "position:y", view.y + 40.0, rng.randf_range(1.4, 2.2)).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
		fall.parallel().tween_property(piece, "rotation", piece.rotation + rng.randf_range(-3.5, 3.5), 1.8)
		fall.parallel().tween_property(piece, "modulate:a", 0.0, 1.0).set_delay(1.0)
		fall.tween_callback(piece.queue_free)


func _on_solved() -> void:
	if advance_lock or Game.over:
		return
	advance_lock = true
	Game.add_score(1)
	Sfx.play("win")
	if mode != null and mode.has_method("celebrate"):
		mode.call("celebrate")
	_celebrate_confetti()
	var next := levels.current + 1
	levels.save_progress(mini(next, levels.count() - 1))
	var timer := get_tree().create_timer(1.1)
	timer.timeout.connect(_advance.bind(next))


func _advance(next: int) -> void:
	advance_lock = false
	if next >= levels.count():
		Game.bonus_lines.append("Levels cleared: %d / %d" % [levels.count(), levels.count()])
		Game.win()
		return
	levels.current = next
	_load_level()


func _on_failed() -> void:
	if Game.over:
		return
	Game.lose()


func _on_stuck() -> void:
	Game.say("Stuck? Restart from the pause menu or undo")
