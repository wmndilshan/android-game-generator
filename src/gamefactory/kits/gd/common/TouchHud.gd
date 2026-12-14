class_name TouchHud
extends CanvasLayer
## Builds the whole touch interface from game_config.json: stick, buttons, health, score, objective and the end screen.

signal look(delta: Vector2)
signal swipe(direction: Vector2)

var _root: Control
var _health_bar: ProgressBar
var _score_label: Label
var _objective_label: Label
var _message_label: Label
var _pause_button: Button
var _joystick: Joystick
var _buttons: Array[TouchButton] = []
var _end_panel: PanelContainer
var _end_title: Label
var _end_stats: Label
var _pause_panel: PanelContainer
var _upgrade_panel: PanelContainer
var _upgrade_box: VBoxContainer
var _look_touch: int = -1
var _swipe_start: Vector2 = Vector2.ZERO
var _swipe_time: float = 0.0
var _message_time: float = 0.0
var score_label: String = "Score"
var _flash_rect: ColorRect


func _ready() -> void:
	layer = 10
	process_mode = Node.PROCESS_MODE_ALWAYS
	score_label = str(Config.value("hud.score_label", "Score"))
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_build_status()
	_build_controls()
	_build_end_screen()
	_build_pause_panel()
	_build_upgrade_panel()
	_flash_rect = ColorRect.new()
	_flash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_flash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_flash_rect.color = Color(1, 0.1, 0.1, 0.0)
	_root.add_child(_flash_rect)
	Game.health_changed.connect(_on_damage_flash)
	get_viewport().size_changed.connect(_layout)
	Game.score_changed.connect(_on_score)
	Game.health_changed.connect(_on_health)
	Game.objective_changed.connect(_on_objective)
	Game.message.connect(_on_message)
	Game.finished.connect(_on_finished)
	Game.upgrade_offer.connect(_on_upgrade_offer)
	_on_score(Game.score)
	_on_health(Game.health, Game.max_health)
	_on_objective(Game.objective)
	_layout()


func _process(delta: float) -> void:
	if _message_time > 0.0:
		_message_time -= delta
		_message_label.modulate.a = clampf(_message_time, 0.0, 1.0)
		if _message_time <= 0.0:
			_message_label.text = ""


func _style(colour: Color, radius: int = 12, border: Color = Color(1, 1, 1, 0.0)) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = colour
	box.set_corner_radius_all(radius)
	box.border_color = border
	box.set_border_width_all(2 if border.a > 0.0 else 0)
	box.content_margin_left = 14
	box.content_margin_right = 14
	return box


func _build_status() -> void:
	var accent: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.3))
	_health_bar = ProgressBar.new()
	_health_bar.show_percentage = false
	_health_bar.custom_minimum_size = Vector2(250, 26)
	_health_bar.add_theme_stylebox_override("background", _style(Color(0, 0, 0, 0.45), 13, Color(1, 1, 1, 0.35)))
	_health_bar.add_theme_stylebox_override("fill", _style(Color(0.34, 0.86, 0.46).lerp(accent, 0.1), 13))
	_health_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_health_bar)
	_score_label = _label(30)
	_objective_label = _label(20)
	_message_label = _label(34)
	_pause_button = Button.new()
	_pause_button.text = "II"
	_pause_button.custom_minimum_size = Vector2(72, 72)
	_pause_button.add_theme_stylebox_override("normal", _style(Color(0, 0, 0, 0.4), 36, Color(1, 1, 1, 0.5)))
	_pause_button.add_theme_stylebox_override("hover", _style(Color(0, 0, 0, 0.55), 36, Color(1, 1, 1, 0.7)))
	_pause_button.add_theme_stylebox_override("pressed", _style(Color(0, 0, 0, 0.7), 36, Color(1, 1, 1, 0.9)))
	_pause_button.add_theme_font_size_override("font_size", 26)
	_pause_button.pressed.connect(_toggle_pause)
	_root.add_child(_pause_button)


func _label(font_size: int) -> Label:
	var label := Label.new()
	label.add_theme_font_size_override("font_size", font_size)
	label.add_theme_color_override("font_color", Color.WHITE)
	label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	label.add_theme_constant_override("outline_size", 6)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(label)
	return label


func _build_controls() -> void:
	if bool(Config.value("controls.joystick", true)):
		_joystick = Joystick.new()
		_joystick.custom_minimum_size = Vector2(240, 240)
		_joystick.size = Vector2(240, 240)
		_root.add_child(_joystick)
	var specs: Variant = Config.value("controls.buttons", [])
	if typeof(specs) == TYPE_ARRAY:
		for spec: Variant in specs:
			if typeof(spec) != TYPE_DICTIONARY:
				continue
			var button := TouchButton.new()
			button.tint = Config.color("palette.player", Color(0.25, 0.55, 0.9)) if _buttons.is_empty() else Color(0.9, 0.9, 0.95)
			button.action = str((spec as Dictionary).get("action", "fire"))
			button.caption = str((spec as Dictionary).get("label", ""))
			var diameter: float = 150.0 if _buttons.is_empty() else 112.0
			button.custom_minimum_size = Vector2(diameter, diameter)
			button.size = Vector2(diameter, diameter)
			_root.add_child(button)
			_buttons.append(button)


func _build_end_screen() -> void:
	_end_panel = PanelContainer.new()
	_end_panel.add_theme_stylebox_override("panel", _style(Color(0.06, 0.07, 0.1, 0.88), 24, Config.color("palette.collectible", Color(1.0, 0.8, 0.3))))
	_end_panel.visible = false
	_end_panel.process_mode = Node.PROCESS_MODE_ALWAYS
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 18)
	_end_panel.add_child(box)
	_end_title = Label.new()
	_end_title.add_theme_font_size_override("font_size", 52)
	_end_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(_end_title)
	_end_stats = Label.new()
	_end_stats.add_theme_font_size_override("font_size", 24)
	_end_stats.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(_end_stats)
	var again := Button.new()
	again.text = "Play again"
	again.custom_minimum_size = Vector2(280, 84)
	again.add_theme_font_size_override("font_size", 30)
	again.add_theme_stylebox_override("normal", _style(Config.color("palette.player", Color(0.25, 0.55, 0.9)), 18))
	again.add_theme_stylebox_override("hover", _style(Config.color("palette.player", Color(0.25, 0.55, 0.9)).lightened(0.15), 18))
	again.add_theme_stylebox_override("pressed", _style(Config.color("palette.player", Color(0.25, 0.55, 0.9)).darkened(0.2), 18))
	again.pressed.connect(Game.restart)
	box.add_child(again)
	var menu := Button.new()
	menu.text = "Menu"
	menu.custom_minimum_size = Vector2(280, 72)
	UiStyle.button(menu, Color(0.3, 0.32, 0.4), 26)
	menu.pressed.connect(_to_title)
	box.add_child(menu)
	_root.add_child(_end_panel)


func _layout() -> void:
	var view: Vector2 = get_viewport().get_visible_rect().size
	var margin: float = 28.0
	_health_bar.position = Vector2(margin, margin)
	_score_label.position = Vector2(view.x / 2.0 - 250.0, margin - 6.0)
	_score_label.size = Vector2(500, 40)
	_objective_label.position = Vector2(view.x / 2.0 - 320.0, margin + 40.0)
	_objective_label.size = Vector2(640, 30)
	_message_label.position = Vector2(view.x / 2.0 - 360.0, view.y * 0.32)
	_message_label.size = Vector2(720, 50)
	_pause_button.position = Vector2(view.x - margin - 72.0, margin)
	if _joystick != null:
		_joystick.position = Vector2(margin + 20.0, view.y - 240.0 - margin)
	var anchor := Vector2(view.x - margin - 150.0, view.y - 150.0 - margin)
	for i in _buttons.size():
		var button: TouchButton = _buttons[i]
		match i:
			0:
				button.position = anchor
			1:
				button.position = anchor + Vector2(-button.size.x - 24.0, 38.0)
			2:
				button.position = anchor + Vector2(8.0, -button.size.y - 20.0)
			_:
				button.position = anchor + Vector2(-button.size.x - 24.0, -button.size.y)
	_end_panel.size = Vector2(440, 0)
	_end_panel.position = Vector2(view.x / 2.0 - 220.0, view.y / 2.0 - 230.0)
	_pause_panel.position = Vector2(view.x / 2.0 - 190.0, view.y / 2.0 - 250.0)
	_upgrade_panel.position = Vector2(view.x / 2.0 - 240.0, view.y / 2.0 - 260.0)


func _build_pause_panel() -> void:
	_pause_panel = PanelContainer.new()
	_pause_panel.visible = false
	_pause_panel.process_mode = Node.PROCESS_MODE_ALWAYS
	_pause_panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.06, 0.07, 0.1, 0.92), 24, Color(1, 1, 1, 0.3), 24))
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 14)
	_pause_panel.add_child(box)
	box.add_child(UiStyle.label("PAUSED", 44))
	for entry in [["Resume", _toggle_pause], ["Restart", Game.restart], ["Menu", _to_title]]:
		var button := Button.new()
		button.text = entry[0]
		button.custom_minimum_size = Vector2(300, 72)
		UiStyle.button(button, Config.color("palette.player", Color(0.25, 0.55, 0.9)) if entry[0] == "Resume" else Color(0.3, 0.32, 0.4), 28)
		button.pressed.connect(entry[1])
		box.add_child(button)
	var music := CheckButton.new()
	music.text = "Music"
	music.button_pressed = float(Save.setting("music", 0.7)) > 0.0
	music.add_theme_font_size_override("font_size", 22)
	music.toggled.connect(func(on: bool) -> void:
		Save.set_setting("music", 0.7 if on else 0.0)
		Music.refresh())
	box.add_child(music)
	_root.add_child(_pause_panel)


func _build_upgrade_panel() -> void:
	_upgrade_panel = PanelContainer.new()
	_upgrade_panel.visible = false
	_upgrade_panel.process_mode = Node.PROCESS_MODE_ALWAYS
	_upgrade_panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.06, 0.07, 0.1, 0.94), 24, Config.color("palette.collectible", Color(1, 0.8, 0.3)), 22))
	_upgrade_box = VBoxContainer.new()
	_upgrade_box.add_theme_constant_override("separation", 12)
	_upgrade_panel.add_child(_upgrade_box)
	_root.add_child(_upgrade_panel)


func _on_upgrade_offer(options: Array) -> void:
	for child in _upgrade_box.get_children():
		child.queue_free()
	_upgrade_box.add_child(UiStyle.label("CHOOSE AN UPGRADE", 32, Config.color("palette.collectible", Color(1, 0.8, 0.3))))
	for option: Variant in options:
		var data: Dictionary = option
		var button := Button.new()
		button.text = "%s\n%s" % [data.get("label", ""), data.get("desc", "")]
		button.custom_minimum_size = Vector2(420, 92)
		UiStyle.button(button, Config.color("palette.player", Color(0.25, 0.55, 0.9)), 24)
		button.pressed.connect(_pick_upgrade.bind(str(data.get("id", ""))))
		_upgrade_box.add_child(button)
	_upgrade_panel.visible = true
	get_tree().paused = true
	_layout()


func _pick_upgrade(id: String) -> void:
	_upgrade_panel.visible = false
	get_tree().paused = false
	Sfx.play("pickup")
	Game.upgrade_chosen.emit(id)


func _to_title() -> void:
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/main/Title.tscn")


func _toggle_pause() -> void:
	if Game.over:
		return
	get_tree().paused = not get_tree().paused
	_pause_panel.visible = get_tree().paused
	_pause_button.text = ">" if get_tree().paused else "II"
	_layout()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		var touch := event as InputEventScreenTouch
		if touch.pressed:
			if _look_touch == -1:
				_look_touch = touch.index
				_swipe_start = touch.position
				_swipe_time = Time.get_ticks_msec() / 1000.0
		elif touch.index == _look_touch:
			_look_touch = -1
			var travelled: Vector2 = touch.position - _swipe_start
			var elapsed: float = Time.get_ticks_msec() / 1000.0 - _swipe_time
			if travelled.length() > 70.0 and elapsed < 0.45:
				swipe.emit(travelled.normalized())
	elif event is InputEventScreenDrag:
		var drag := event as InputEventScreenDrag
		if drag.index == _look_touch and bool(Config.value("controls.look_drag", false)):
			look.emit(drag.relative)


var _last_health: float = -1.0


func _on_damage_flash(value: float, _maximum: float) -> void:
	if _last_health > 0.0 and value < _last_health:
		if bool(Save.setting("haptics", true)):
			Input.vibrate_handheld(40)
		_flash_rect.color = Color(0.9, 0.05, 0.05, 0.38)
		create_tween().tween_property(_flash_rect, "color:a", 0.0, 0.35)
	_last_health = value


func _on_score(value: int) -> void:
	_score_label.text = "%s %d" % [score_label, value]


func _on_health(value: float, maximum: float) -> void:
	_health_bar.max_value = maximum
	_health_bar.value = value
	_health_bar.visible = bool(Config.value("hud.show_health", true))


func _on_objective(text: String) -> void:
	_objective_label.text = text


func _on_message(text: String) -> void:
	_message_label.text = text
	_message_label.modulate.a = 1.0
	_message_time = 2.5


func _on_finished(won: bool) -> void:
	_end_title.text = str(Config.value("hud.win_text", "VICTORY")) if won else str(Config.value("hud.lose_text", "GAME OVER"))
	var lines: PackedStringArray = []
	var summary: Dictionary = Game.summary
	if not summary.is_empty():
		lines.append("Score %d   (best %d)%s" % [int(summary["score"]), int(summary["best"]), "  NEW BEST!" if bool(summary["new_best"]) else ""])
		lines.append("+%d shards" % int(summary["shards"]))
		for extra: Variant in summary.get("lines", []):
			lines.append(str(extra))
	_end_stats.text = "\n".join(lines)
	_end_panel.visible = true
	_pause_button.visible = false
	get_tree().paused = true
	Sfx.play("win" if won else "lose")
