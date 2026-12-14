extends Control
## Title screen: game name, best score, Play, the perk shop and settings. Leads into scenes/main/Main.tscn.

var _backdrop: Control
var _panel_holder: Control
var _shop_panel: PanelContainer
var _settings_panel: PanelContainer
var _shard_label: Label
var _best_label: Label
var _time: float = 0.0
var _orbs: Array[Dictionary] = []


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	get_tree().paused = false
	set_anchors_preset(Control.PRESET_FULL_RECT)
	_build_backdrop()
	_build_menu()
	get_viewport().size_changed.connect(_layout)
	_layout()
	Music.refresh()


func _process(delta: float) -> void:
	_time += delta
	_backdrop.queue_redraw()


func _build_backdrop() -> void:
	_backdrop = Control.new()
	_backdrop.set_anchors_preset(Control.PRESET_FULL_RECT)
	_backdrop.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_backdrop.draw.connect(_draw_backdrop)
	add_child(_backdrop)
	var rng := RandomNumberGenerator.new()
	rng.seed = int(Config.number("seed", 7))
	for i in 18:
		_orbs.append({"x": rng.randf(), "y": rng.randf(), "r": rng.randf_range(24.0, 90.0), "speed": rng.randf_range(0.01, 0.04), "phase": rng.randf() * TAU})


func _draw_backdrop() -> void:
	var size_now: Vector2 = _backdrop.size
	var top: Color = Config.color("palette.sky_top", Color(0.2, 0.3, 0.5)).darkened(0.25)
	var bottom: Color = Config.color("palette.ground", Color(0.2, 0.35, 0.25)).darkened(0.35)
	var steps: int = 24
	for i in steps:
		var t: float = float(i) / steps
		_backdrop.draw_rect(Rect2(0, t * size_now.y, size_now.x, size_now.y / steps + 1.0), top.lerp(bottom, t))
	var accent: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.3))
	for orb: Dictionary in _orbs:
		var x: float = fposmod(float(orb["x"]) + _time * float(orb["speed"]), 1.0) * size_now.x
		var y: float = float(orb["y"]) * size_now.y + sin(_time * 0.6 + float(orb["phase"])) * 18.0
		_backdrop.draw_circle(Vector2(x, y), float(orb["r"]), Color(accent.r, accent.g, accent.b, 0.07))


func _t(key: String, fallback: String) -> String:
	return str(Config.value("ui." + key, fallback))


func _title_text() -> String:
	var title: String = str(Config.value("title", "Game"))
	return title if str(Config.value("language", "en")) != "en" else title.to_upper()


func _has_story_progress() -> bool:
	var saved: Variant = Save.data.get("story", {})
	return str(Config.value("kit", "")) == "story" and typeof(saved) == TYPE_DICTIONARY and (saved as Dictionary).has("node")


func _new_story() -> void:
	Save.data["story"] = {}
	Save.save()
	_play()


func _build_menu() -> void:
	_panel_holder = Control.new()
	_panel_holder.set_anchors_preset(Control.PRESET_FULL_RECT)
	_panel_holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_panel_holder)

	var column := VBoxContainer.new()
	column.name = "Column"
	column.add_theme_constant_override("separation", 18)
	column.alignment = BoxContainer.ALIGNMENT_CENTER
	_panel_holder.add_child(column)
	var heading: String = _title_text()
	var heading_label := UiStyle.label(heading, 64 if heading.length() <= 14 else (50 if heading.length() <= 24 else 40), Color.WHITE)
	heading_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	heading_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	heading_label.custom_minimum_size = Vector2(300, 0)
	column.add_child(heading_label)
	var tagline := UiStyle.label(str(Config.value("objective.intro", "")), 24, Color(1, 1, 1, 0.85))
	tagline.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	tagline.custom_minimum_size = Vector2(300, 0)
	tagline.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	column.add_child(tagline)
	_best_label = UiStyle.label("", 24, Config.color("palette.collectible", Color(1, 0.8, 0.3)))
	column.add_child(_best_label)

	var play := Button.new()
	var resuming: bool = _has_story_progress()
	play.text = _t("continue", "CONTINUE") if resuming else _t("new_game", "PLAY")
	play.custom_minimum_size = Vector2(380, 104)
	UiStyle.button(play, Config.color("palette.player", Color(0.25, 0.55, 0.9)), 42)
	play.pressed.connect(_play)
	column.add_child(play)

	if resuming:
		var restart := Button.new()
		restart.text = _t("new_game", "NEW GAME")
		restart.custom_minimum_size = Vector2(380, 76)
		UiStyle.button(restart, Color(0.25, 0.28, 0.35), 28)
		restart.pressed.connect(_new_story)
		column.add_child(restart)

	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 16)
	column.add_child(row)
	var shop := Button.new()
	shop.visible = typeof(Config.value("perks", [])) == TYPE_ARRAY and not (Config.value("perks", []) as Array).is_empty()
	shop.text = "UPGRADES"
	shop.custom_minimum_size = Vector2(230, 76)
	UiStyle.button(shop, Color(0.25, 0.28, 0.35), 24)
	shop.pressed.connect(_toggle.bind("shop"))
	row.add_child(shop)
	var settings := Button.new()
	settings.text = _t("settings", "SETTINGS")
	settings.custom_minimum_size = Vector2(230, 76)
	UiStyle.button(settings, Color(0.25, 0.28, 0.35), 24)
	settings.pressed.connect(_toggle.bind("settings"))
	row.add_child(settings)
	_shard_label = UiStyle.label("", 22, Color(0.8, 0.95, 1.0))
	column.add_child(_shard_label)

	_shop_panel = _build_shop()
	_settings_panel = _build_settings()
	_panel_holder.add_child(_shop_panel)
	_panel_holder.add_child(_settings_panel)
	_refresh()


func _build_shop() -> PanelContainer:
	var panel := PanelContainer.new()
	panel.visible = false
	panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.07, 0.08, 0.11, 0.94), 22, Color(1, 1, 1, 0.25), 22))
	var box := VBoxContainer.new()
	box.name = "Rows"
	box.add_theme_constant_override("separation", 12)
	panel.add_child(box)
	box.add_child(UiStyle.label("UPGRADES", 34))
	var perks: Variant = Config.value("perks", [])
	if typeof(perks) == TYPE_ARRAY:
		for perk: Variant in perks:
			if typeof(perk) == TYPE_DICTIONARY:
				box.add_child(_perk_row(perk as Dictionary))
	var close := Button.new()
	close.text = _t("back", "BACK")
	close.custom_minimum_size = Vector2(0, 64)
	UiStyle.button(close, Color(0.3, 0.32, 0.4), 24)
	close.pressed.connect(_toggle.bind("none"))
	box.add_child(close)
	return panel


func _perk_row(perk: Dictionary) -> Control:
	var row := HBoxContainer.new()
	row.name = str(perk["id"])
	row.add_theme_constant_override("separation", 14)
	var text := VBoxContainer.new()
	text.name = "Text"
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var title := Label.new()
	title.name = "Title"
	title.add_theme_font_size_override("font_size", 24)
	text.add_child(title)
	var detail := Label.new()
	detail.text = str(perk.get("desc", ""))
	detail.add_theme_font_size_override("font_size", 17)
	detail.modulate = Color(1, 1, 1, 0.65)
	text.add_child(detail)
	row.add_child(text)
	var buy := Button.new()
	buy.name = "Buy"
	buy.custom_minimum_size = Vector2(150, 62)
	UiStyle.button(buy, Config.color("palette.player", Color(0.25, 0.55, 0.9)), 22)
	buy.pressed.connect(_buy.bind(perk))
	row.add_child(buy)
	return row


func _build_settings() -> PanelContainer:
	var panel := PanelContainer.new()
	panel.visible = false
	panel.add_theme_stylebox_override("panel", UiStyle.box(Color(0.07, 0.08, 0.11, 0.94), 22, Color(1, 1, 1, 0.25), 22))
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 14)
	panel.add_child(box)
	box.add_child(UiStyle.label(_t("settings", "SETTINGS"), 34))
	for entry in [[_t("music", "Music"), "music"], [_t("sfx", "Sound effects"), "sfx"]]:
		var label := Label.new()
		label.text = entry[0]
		label.add_theme_font_size_override("font_size", 22)
		box.add_child(label)
		var slider := HSlider.new()
		slider.min_value = 0.0
		slider.max_value = 1.0
		slider.step = 0.05
		slider.value = float(Save.setting(entry[1], 1.0))
		slider.custom_minimum_size = Vector2(420, 40)
		slider.value_changed.connect(_set_volume.bind(entry[1]))
		box.add_child(slider)
	var haptics := CheckButton.new()
	haptics.text = _t("vibration", "Vibration")
	haptics.button_pressed = bool(Save.setting("haptics", true))
	haptics.add_theme_font_size_override("font_size", 22)
	haptics.toggled.connect(func(on: bool) -> void: Save.set_setting("haptics", on))
	box.add_child(haptics)
	var close := Button.new()
	close.text = _t("back", "BACK")
	close.custom_minimum_size = Vector2(0, 64)
	UiStyle.button(close, Color(0.3, 0.32, 0.4), 24)
	close.pressed.connect(_toggle.bind("none"))
	box.add_child(close)
	return panel


func _set_volume(value: float, key: String) -> void:
	Save.set_setting(key, value)
	Music.refresh()


func _buy(perk: Dictionary) -> void:
	var level: int = Save.perk_level(str(perk["id"]))
	var cost: int = int(perk.get("cost", 40)) * (level + 1)
	if Save.buy_perk(str(perk["id"]), cost, int(perk.get("max", 3))):
		Sfx.play("pickup")
	_refresh()


func _refresh() -> void:
	_best_label.text = "%s  %d" % [_t("best", "BEST"), int(Save.best("score"))] if Save.best("score") > 0.0 else ""
	_shard_label.text = "%d %s" % [Save.shards(), _t("shards", "shards")]
	_shard_label.visible = (typeof(Config.value("perks", [])) == TYPE_ARRAY and not (Config.value("perks", []) as Array).is_empty()) or bool(Config.value("story_shards", false))
	var perks: Variant = Config.value("perks", [])
	if typeof(perks) != TYPE_ARRAY:
		return
	var rows: Node = _shop_panel.get_node("Rows")
	for perk: Variant in perks:
		var perk_data: Dictionary = perk
		var row: Node = rows.get_node_or_null(str(perk_data["id"]))
		if row == null:
			continue
		var level: int = Save.perk_level(str(perk_data["id"]))
		var maximum: int = int(perk_data.get("max", 3))
		var cost: int = int(perk_data.get("cost", 40)) * (level + 1)
		(row.get_node("Text/Title") as Label).text = "%s   %s" % [perk_data.get("label", ""), "●".repeat(level) + "○".repeat(maximum - level)]
		var buy: Button = row.get_node("Buy") as Button
		buy.text = "MAX" if level >= maximum else "%d" % cost
		buy.disabled = level >= maximum or Save.shards() < cost


func _toggle(which: String) -> void:
	_shop_panel.visible = which == "shop"
	_settings_panel.visible = which == "settings"
	(_panel_holder.get_node("Column") as Control).visible = which == "none"
	_refresh()


func _play() -> void:
	Sfx.play("pickup")
	get_tree().change_scene_to_file("res://scenes/main/Main.tscn")


func _layout() -> void:
	var view: Vector2 = get_viewport().get_visible_rect().size
	var column := _panel_holder.get_node("Column") as Control
	column.size = Vector2(minf(view.x - 40.0, 640.0), 0)
	column.position = Vector2((view.x - column.size.x) / 2.0, maxf(view.y * 0.12, 24.0))
	for panel: PanelContainer in [_shop_panel, _settings_panel]:
		panel.position = Vector2(view.x / 2.0 - 260.0, maxf(view.y * 0.08, 20.0))
		panel.custom_minimum_size = Vector2(520, 0)
