extends Node3D
## Episode-style interactive drama: cinematic 3D dialogue scenes with realistic characters, branching choices,
## relationship meters, premium choices paid with shards, chapters and multiple endings. Content lives in res://story.json.

const TYPE_SPEED: float = 55.0

var story: Dictionary = {}
var nodes: Dictionary = {}
var characters: Dictionary = {}
var locations: Dictionary = {}
var endings: Array = []
var actors: Dictionary = {}
var variables: Dictionary = {}
var defs: Dictionary = {}
var items_def: Dictionary = {}
var inventory: Array = []
var used: Array = []
var journal: Array = []
var flags: Array = []
var rng := RandomNumberGenerator.new()

var camera: Camera3D
var actor_root: Node3D
var set_root: Node3D
var key_light: SpotLight3D
var rim_light: OmniLight3D
var current_location: String = ""
var node_data: Dictionary = {}
var line_index: int = 0
var typing: bool = false
var choosing: bool = false
var finished: bool = false
var camera_target: Transform3D = Transform3D.IDENTITY
var _sway: float = 0.0

var ui: CanvasLayer
var tap_area: Control
var top_label: Label
var shard_label: Label
var panel: PanelContainer
var name_tag: PanelContainer
var name_label: Label
var text_label: RichTextLabel
var next_marker: Label
var choice_box: VBoxContainer
var toast: Label
var overlay: PanelContainer
var fade: ColorRect
var flash: ColorRect
var _thunder_timer: float = 12.0
var _weather: String = "clear"


func _ready() -> void:
	rng.seed = int(Config.number("seed", 7))
	Game.reset()
	var file := FileAccess.open("res://story.json", FileAccess.READ)
	if file != null:
		var parsed: Variant = JSON.parse_string(file.get_as_text())
		if typeof(parsed) == TYPE_DICTIONARY:
			story = parsed
	for node: Variant in story.get("nodes", []):
		nodes[str((node as Dictionary)["id"])] = node
	for character: Variant in story.get("characters", []):
		characters[str((character as Dictionary)["id"])] = character
	for location: Variant in story.get("locations", []):
		locations[str((location as Dictionary)["id"])] = location
	endings = story.get("endings", [])
	for variable: Variant in story.get("variables", []):
		defs[str((variable as Dictionary)["id"])] = variable
	for item: Variant in story.get("items", []):
		items_def[str((item as Dictionary)["id"])] = item
	_reset_state()
	actor_root = Node3D.new()
	add_child(actor_root)
	camera = Camera3D.new()
	camera.fov = 45.0
	add_child(camera)
	camera.current = true
	key_light = SpotLight3D.new()
	key_light.light_color = Color(1.0, 0.92, 0.82)
	key_light.light_energy = 3.0
	key_light.spot_range = 12.0
	key_light.spot_angle = 38.0
	key_light.shadow_enabled = bool(Looks.tier()["shadows"])
	add_child(key_light)
	rim_light = OmniLight3D.new()
	rim_light.light_color = Color(0.6, 0.75, 1.0)
	rim_light.light_energy = 1.4
	rim_light.omni_range = 6.0
	add_child(rim_light)
	add_child(PostFx.new())
	_build_ui()
	if nodes.is_empty():
		_toast("…")
		return
	_resume_or_start()


func _exit_tree() -> void:
	Sfx.stop_all_loops()


func _process(delta: float) -> void:
	_sway += delta
	if _weather == "rain" or _weather == "storm":
		_thunder_timer -= delta
		if _thunder_timer <= 0.0 and not finished:
			_thunder_timer = rng.randf_range(7.0, 15.0) if _weather == "storm" else rng.randf_range(14.0, 28.0)
			_lightning()
	if camera != null and not finished:
		camera.global_transform = camera.global_transform.interpolate_with(camera_target, clampf(4.5 * delta, 0.0, 1.0))
		camera.h_offset = sin(_sway * 0.7) * 0.012
		camera.v_offset = cos(_sway * 0.9) * 0.008
	shard_label.text = "◆ %d" % Save.shards()
	shard_label.visible = bool(Config.value("story_shards", false))
	next_marker.visible = not typing and not choosing and not finished and fmod(_sway, 1.0) < 0.7


# ---------------------------------------------------------------- UI

func _style(colour: Color, radius: int = 22, border: Color = Color(1, 1, 1, 0.0)) -> StyleBoxFlat:
	return UiStyle.box(colour, radius, border, 22)


func _build_ui() -> void:
	ui = CanvasLayer.new()
	ui.layer = 10
	ui.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(ui)
	tap_area = Control.new()
	tap_area.set_anchors_preset(Control.PRESET_FULL_RECT)
	tap_area.gui_input.connect(_on_tap)
	ui.add_child(tap_area)
	top_label = UiStyle.label("", 22, Color(1, 1, 1, 0.9))
	top_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(top_label)
	shard_label = UiStyle.label("", 26, Config.color("palette.collectible", Color(1, 0.8, 0.3)))
	shard_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(shard_label)
	var menu := Button.new()
	menu.text = "☰"
	menu.custom_minimum_size = Vector2(68, 68)
	UiStyle.button(menu, Color(0, 0, 0, 0.45), 28)
	menu.pressed.connect(_pause_menu)
	menu.name = "Menu"
	ui.add_child(menu)

	panel = PanelContainer.new()
	panel.add_theme_stylebox_override("panel", _style(Color(0.04, 0.05, 0.08, 0.82), 26, Color(1, 1, 1, 0.18)))
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var inner := VBoxContainer.new()
	inner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	panel.add_child(inner)
	text_label = RichTextLabel.new()
	text_label.bbcode_enabled = true
	text_label.fit_content = true
	text_label.scroll_active = false
	text_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	text_label.add_theme_font_size_override("normal_font_size", 30)
	text_label.add_theme_font_size_override("italics_font_size", 30)
	text_label.custom_minimum_size = Vector2(0, 150)
	inner.add_child(text_label)
	next_marker = Label.new()
	next_marker.text = "▼"
	next_marker.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	next_marker.mouse_filter = Control.MOUSE_FILTER_IGNORE
	inner.add_child(next_marker)
	ui.add_child(panel)

	name_tag = PanelContainer.new()
	name_tag.mouse_filter = Control.MOUSE_FILTER_IGNORE
	name_label = UiStyle.label("", 26)
	name_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	name_tag.add_child(name_label)
	ui.add_child(name_tag)

	choice_box = VBoxContainer.new()
	choice_box.add_theme_constant_override("separation", 16)
	choice_box.visible = false
	ui.add_child(choice_box)

	toast = UiStyle.label("", 30, Color(1, 0.85, 0.95))
	toast.mouse_filter = Control.MOUSE_FILTER_IGNORE
	toast.modulate.a = 0.0
	ui.add_child(toast)

	overlay = PanelContainer.new()
	overlay.visible = false
	overlay.add_theme_stylebox_override("panel", _style(Color(0.04, 0.05, 0.08, 0.93), 28, Config.color("palette.collectible", Color(1, 0.8, 0.3))))
	ui.add_child(overlay)

	fade = ColorRect.new()
	fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	fade.color = Color(0, 0, 0, 1)
	fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(fade)
	flash = ColorRect.new()
	flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	flash.color = Color(0.85, 0.9, 1.0, 0.0)
	flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(flash)
	get_viewport().size_changed.connect(_layout)
	_layout()


func _layout() -> void:
	var view: Vector2 = get_viewport().get_visible_rect().size
	top_label.position = Vector2(24, 30)
	top_label.size = Vector2(view.x - 200, 40)
	top_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
	shard_label.position = Vector2(view.x - 320, 30)
	shard_label.size = Vector2(190, 40)
	shard_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	(ui.get_node("Menu") as Control).position = Vector2(view.x - 90, 18)
	panel.position = Vector2(28, view.y - 340)
	panel.size = Vector2(view.x - 56, 300)
	name_tag.position = Vector2(48, view.y - 392)
	choice_box.position = Vector2(40, view.y * 0.34)
	choice_box.size = Vector2(view.x - 80, 0)
	toast.position = Vector2(20, view.y * 0.22)
	toast.size = Vector2(view.x - 40, 50)
	overlay.position = Vector2(40, view.y * 0.14)
	overlay.size = Vector2(view.x - 80, 0)


func _pause_menu() -> void:
	if finished:
		return
	_overlay([UiStyle.label(_t("pause", "Pause"), 38)], [[_t("resume", "Resume"), _close_overlay], [_t("evidence", "Evidence"), _evidence_screen], [_t("journal", "Journal"), _journal_screen], [_t("main_menu", "Menu"), _to_title]])


func _close_overlay() -> void:
	overlay.visible = false


func _evidence_screen() -> void:
	var rows: Array = [UiStyle.label(_t("evidence", "Evidence"), 38)]
	if inventory.is_empty():
		rows.append(UiStyle.label(_t("empty", "Nothing yet"), 24))
	for id: Variant in inventory:
		var item: Dictionary = items_def.get(str(id), {})
		var title := UiStyle.label(str(item.get("name", id)), 26, Config.color("palette.collectible", Color(1, 0.8, 0.3)))
		title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		rows.append(title)
		var detail := UiStyle.label(str(item.get("description", "")), 21, Color(1, 1, 1, 0.88))
		detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		detail.custom_minimum_size = Vector2(get_viewport().get_visible_rect().size.x - 160, 0)
		rows.append(detail)
	_overlay(rows, [[_t("close", "Close"), _pause_menu]])


func _journal_screen() -> void:
	var rows: Array = [UiStyle.label(_t("journal", "Journal"), 38)]
	if journal.is_empty():
		rows.append(UiStyle.label(_t("empty", "Nothing yet"), 24))
	for entry: Variant in journal.slice(maxi(journal.size() - 6, 0)):
		var label := UiStyle.label("• " + str(entry), 21, Color(1, 1, 1, 0.88))
		label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		label.custom_minimum_size = Vector2(get_viewport().get_visible_rect().size.x - 160, 0)
		rows.append(label)
	_overlay(rows, [[_t("close", "Close"), _pause_menu]])


func _to_title() -> void:
	get_tree().change_scene_to_file("res://scenes/main/Title.tscn")


# ---------------------------------------------------------------- state rules

func _t(key: String, fallback: String = "") -> String:
	return str((story.get("ui", {}) as Dictionary).get(key, fallback))


func _reset_state() -> void:
	variables = {}
	for id: String in defs.keys():
		variables[id] = int((defs[id] as Dictionary).get("initial", 0))
	inventory = []
	used = []
	journal = []
	flags = []


func _holds(condition: Dictionary) -> bool:
	var expected: bool = bool(condition.get("is_true", true))
	if str(condition.get("flag", "")) != "":
		return flags.has(str(condition["flag"])) == expected
	if str(condition.get("item", "")) != "":
		return inventory.has(str(condition["item"])) == expected
	if str(condition.get("var", "")) != "":
		var have: int = int(variables.get(str(condition["var"]), 0))
		var want: int = int(condition.get("value", 0))
		match str(condition.get("op", ">=")):
			">=": return have >= want
			"<=": return have <= want
			"==": return have == want
			"!=": return have != want
			">": return have > want
			"<": return have < want
	return true


func _all_hold(conditions: Variant) -> bool:
	if typeof(conditions) != TYPE_ARRAY:
		return true
	for condition: Variant in conditions:
		if not _holds(condition as Dictionary):
			return false
	return true


func _apply(effects: Variant) -> void:
	if typeof(effects) != TYPE_ARRAY:
		return
	for entry: Variant in effects:
		var effect: Dictionary = entry
		var item_id: String = str(effect.get("give", ""))
		if item_id != "" and not inventory.has(item_id):
			inventory.append(item_id)
			var item: Dictionary = items_def.get(item_id, {})
			_toast("%s  %s" % [_t("collected", "+"), str(item.get("name", item_id))])
			_apply(item.get("effects", []))
		var flag: String = str(effect.get("flag", ""))
		if flag != "" and not flags.has(flag):
			flags.append(flag)
		var name: String = str(effect.get("var", ""))
		if name != "" and defs.has(name):
			var definition: Dictionary = defs[name]
			var before: int = int(variables.get(name, 0))
			var target: int = int(effect["set"]) if effect.get("set", null) != null else before + int(effect.get("add", 0))
			variables[name] = clampi(target, int(definition.get("min", 0)), int(definition.get("max", 5)))
			if bool(definition.get("meter", false)) and int(variables[name]) != before:
				var delta: int = int(variables[name]) - before
				_toast("%s %s %s" % ["♥" if delta > 0 else "▽", str(definition.get("label", name)), ("+%d" % delta) if delta > 0 else str(delta)])


func _pick_ending(requested: String) -> Dictionary:
	if requested != "" and requested != "auto":
		for ending: Variant in endings:
			if str((ending as Dictionary).get("id", "")) == requested:
				return ending
	var best: Dictionary = {}
	for ending: Variant in endings:
		var data: Dictionary = ending
		if _all_hold(data.get("requires", [])) and (best.is_empty() or int(data.get("priority", 0)) > int(best.get("priority", 0))):
			best = data
	if best.is_empty() and not endings.is_empty():
		best = endings[endings.size() - 1]
	return best


func _score() -> Dictionary:
	var scoring: Dictionary = story.get("scoring", {})
	var total: float = 0.0
	for term: Variant in scoring.get("terms", []):
		var top: float = 0.0
		var have: float = 0.0
		for id: Variant in (term as Dictionary).get("vars", []):
			if defs.has(str(id)):
				top += float((defs[str(id)] as Dictionary).get("max", 5))
				have += float(variables.get(str(id), 0))
		if top > 0.0:
			total += have / top * float((term as Dictionary).get("weight", 0))
	var label: String = ""
	var best_min: int = -1
	for entry: Variant in scoring.get("labels", []):
		var minimum: int = int((entry as Dictionary).get("min", 0))
		if roundi(total) >= minimum and minimum > best_min:
			best_min = minimum
			label = str((entry as Dictionary).get("label", ""))
	return {"value": roundi(total), "label": label}


# ---------------------------------------------------------------- flow

func _resume_or_start() -> void:
	var saved: Variant = Save.data.get("story", {})
	var start: String = str(story.get("start", nodes.keys()[0]))
	if typeof(saved) == TYPE_DICTIONARY and (saved as Dictionary).has("node") and nodes.has(str(saved["node"])):
		for key: String in (saved.get("vars", {}) as Dictionary).keys():
			variables[key] = int(saved["vars"][key])
		flags = (saved.get("flags", []) as Array).duplicate()
		inventory = (saved.get("items", []) as Array).duplicate()
		used = (saved.get("used", []) as Array).duplicate()
		journal = (saved.get("journal", []) as Array).duplicate()
		start = str(saved["node"])
	else:
		_apply(nodes[start].get("on_enter", []))
	await _enter(start)


func _enter(node_id: String) -> void:
	if not nodes.has(node_id):
		_show_ending(node_id)
		return
	node_data = nodes[node_id]
	line_index = 0
	choosing = false
	choice_box.visible = false
	var first: Variant = (node_data.get("lines", [{}]) as Array)[0] if not (node_data.get("lines", []) as Array).is_empty() else {}
	var entry: String = str((first as Dictionary).get("text", ""))
	if entry != "" and not journal.has(entry):
		journal.append(entry)
		if journal.size() > 40:
			journal.pop_front()
	_save_progress(node_id)
	var location_id: String = str(node_data.get("location", ""))
	if location_id != current_location:
		await _change_location(location_id)
	_arrange(node_data.get("present", []))
	for cue: Variant in node_data.get("sfx", []):
		Sfx.play(str(cue), -3.0)
	top_label.text = str(node_data.get("chapter", story.get("title", "")))
	_show_line()


func _lightning() -> void:
	var tween: Tween = create_tween()
	tween.tween_property(flash, "color:a", 0.55, 0.05)
	tween.tween_property(flash, "color:a", 0.0, 0.12)
	tween.tween_property(flash, "color:a", 0.35, 0.05)
	tween.tween_property(flash, "color:a", 0.0, 0.4)
	Sfx.play("thunder", -4.0)


func _set_ambience(weather: String) -> void:
	_weather = weather
	if weather == "rain" or weather == "storm":
		Sfx.loop("rain", -9.0 if weather == "rain" else -6.0)
	else:
		Sfx.stop_loop("rain")


func _save_progress(node_id: String) -> void:
	Save.data["story"] = {"node": node_id, "vars": variables, "flags": flags, "items": inventory, "used": used, "journal": journal}
	Save.save()


func _change_location(location_id: String) -> void:
	var tween: Tween = create_tween()
	tween.tween_property(fade, "color:a", 1.0, 0.25)
	await tween.finished
	if set_root != null:
		set_root.queue_free()
	var location: Dictionary = locations.get(location_id, {"id": location_id, "kind": "interior", "time": "day"})
	set_root = Sets.build(location, self, rng)
	_set_ambience(str(location.get("weather", "clear")))
	current_location = location_id
	camera_target = Transform3D(Basis.looking_at(Vector3(0, -0.2, -6.0), Vector3.UP), Vector3(0, 1.7, 5.5))
	camera.global_transform = camera_target
	var reveal: Tween = create_tween()
	reveal.tween_property(fade, "color:a", 0.0, 0.5)


func _arrange(present: Array) -> void:
	for id: String in actors.keys():
		(actors[id] as Actor).visible = false
	var spacing: Dictionary = {1: [0.0], 2: [-0.85, 0.85], 3: [-1.5, 0.0, 1.5], 4: [-2.0, -0.7, 0.7, 2.0]}
	var slots: Array = spacing.get(clampi(present.size(), 1, 4), [0.0])
	for index in present.size():
		var id: String = str(present[index])
		var actor: Actor = _actor(id)
		actor.visible = true
		actor.position = Vector3(float(slots[index % slots.size()]), 0.0, -0.3)
		actor.face(Vector3(actor.position.x * 0.3, 0.0, 6.0))
		actor.play_state("idle")


func _actor(id: String) -> Actor:
	if actors.has(id):
		return actors[id]
	var data: Dictionary = characters.get(id, {"name": id})
	var path: String = str(Config.value("actors." + id, ""))
	var colour: Color = Color.html(str(data.get("accent", "#6aa6ff")))
	var actor := Actor.new().setup(id, str(data.get("name", id)), path, colour, float(data.get("height", 1.72)))
	actor_root.add_child(actor)
	actors[id] = actor
	return actor


func _show_line() -> void:
	var lines: Array = node_data.get("lines", [])
	if line_index >= lines.size():
		_after_lines()
		return
	var line: Dictionary = lines[line_index]
	var speaker: String = str(line.get("speaker", "narrator"))
	var protagonist: String = str(story.get("protagonist_name", "You"))
	var shown_name: String = ""
	var colour: Color = Color(0.5, 0.5, 0.55)
	if speaker == "you":
		shown_name = protagonist
		colour = Config.color("palette.player", Color(0.3, 0.55, 0.95))
	elif characters.has(speaker):
		shown_name = str((characters[speaker] as Dictionary).get("name", speaker))
		colour = Color.html(str((characters[speaker] as Dictionary).get("accent", "#6aa6ff")))
	name_tag.visible = shown_name != ""
	name_label.text = shown_name
	name_tag.add_theme_stylebox_override("panel", _style(colour.darkened(0.2), 18, Color(1, 1, 1, 0.5)))
	for id: String in actors.keys():
		var other: Actor = actors[id]
		other.play_state("talk" if id == speaker else "idle")
	_frame_shot(str(line.get("shot", node_data.get("shot", "two_shot"))), speaker)
	var text: String = str(line.get("text", "")).replace("{name}", protagonist)
	text_label.text = ("[i]%s[/i]" % text) if shown_name == "" else text
	text_label.visible_characters = 0
	typing = true
	var duration: float = maxf(float(text.length()) / TYPE_SPEED, 0.3)
	var tween: Tween = create_tween()
	tween.tween_property(text_label, "visible_ratio", 1.0, duration)
	tween.finished.connect(func() -> void: typing = false)
	Sfx.play("ui", -14.0)


func _frame_shot(kind: String, speaker: String) -> void:
	var present: Array = node_data.get("present", [])
	var speaking: Actor = actors.get(speaker, null) as Actor
	var focus: Vector3 = Vector3(0, 1.3, -0.3)
	var eye: Vector3 = Vector3(0, 1.62, 3.6)
	var fov: float = 40.0
	match kind:
		"wide":
			eye = Vector3(0, 1.9, 6.4)
			fov = 52.0
		"close":
			if speaking != null and speaking.visible:
				focus = speaking.head_position() + Vector3(0, -0.04, 0)
				eye = focus + Vector3(0.32, 0.03, 1.35)
				fov = 30.0
		"over_shoulder":
			if speaking != null and speaking.visible and present.size() > 1:
				var listener: Actor = null
				for id: Variant in present:
					if str(id) != speaker:
						listener = _actor(str(id))
						break
				focus = speaking.head_position()
				eye = (listener.head_position() if listener != null else focus) + Vector3(-0.45, 0.12, 1.1)
				fov = 34.0
		_:
			if present.size() == 1 and speaking != null:
				focus = speaking.head_position() + Vector3(0, -0.15, 0)
				eye = focus + Vector3(0.0, 0.1, 2.6)
				fov = 36.0
	camera_target = Transform3D(Basis.looking_at(focus - eye, Vector3.UP), eye)
	var tween: Tween = create_tween()
	tween.tween_property(camera, "fov", fov, 0.7).set_trans(Tween.TRANS_SINE)
	if speaking != null and speaking.visible:
		key_light.global_position = speaking.global_position + Vector3(-1.6, 2.6, 2.4)
		key_light.look_at(speaking.head_position(), Vector3.UP)
		rim_light.global_position = speaking.global_position + Vector3(1.2, 2.2, -1.6)


func _on_tap(event: InputEvent) -> void:
	var pressed: bool = (event is InputEventMouseButton and (event as InputEventMouseButton).pressed) or (event is InputEventScreenTouch and (event as InputEventScreenTouch).pressed)
	if not pressed or finished:
		return
	if choosing or overlay.visible:
		return
	if typing:
		text_label.visible_ratio = 1.0
		typing = false
		return
	line_index += 1
	_show_line()


func _after_lines() -> void:
	var choices: Array = node_data.get("choices", [])
	if not choices.is_empty():
		var open_choices: Array = _visible_choices(choices)
		if not open_choices.is_empty():
			_show_choices(open_choices)
			return
		if str(node_data.get("next", "")) == "" and str(node_data.get("ending", "")) == "":
			_show_ending("auto")
			return
	if bool(node_data.get("chapter_end", false)):
		_chapter_card(str(node_data.get("next", "")))
		return
	if node_data.has("ending") and str(node_data["ending"]) != "":
		_show_ending(str(node_data["ending"]))
		return
	await _enter(str(node_data.get("next", "")))


func _visible_choices(choices: Array) -> Array:
	var visible_choices: Array = []
	for index in choices.size():
		var choice: Dictionary = choices[index]
		if _all_hold(choice.get("requires", [])) and not (bool(choice.get("once", false)) and used.has(_choice_key(choice))):
			visible_choices.append(choice)
	return visible_choices


func _choice_key(choice: Dictionary) -> String:
	return str(choice.get("id", "")) if str(choice.get("id", "")) != "" else str(choice.get("text", ""))


func _show_choices(choices: Array) -> void:
	choosing = true
	panel.visible = false
	name_tag.visible = false
	for child in choice_box.get_children():
		child.queue_free()
	var prompt: Label = UiStyle.label(str(node_data.get("prompt", "")) if str(node_data.get("prompt", "")) != "" else _t("decide", "What do you do?"), 30, Color(1, 1, 1, 0.9))
	prompt.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	choice_box.add_child(prompt)
	for choice: Variant in choices:
		var data: Dictionary = choice
		var premium: bool = bool(data.get("premium", false))
		var cost: int = int(data.get("cost", 0)) if premium else 0
		var button := Button.new()
		button.text = ("◆ %d   " % cost if premium else "") + str(data.get("text", ""))
		button.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		button.custom_minimum_size = Vector2(0, 108)
		var base: Color = Color(0.12, 0.13, 0.18, 0.92)
		if premium:
			base = Color(0.24, 0.17, 0.05, 0.94)
		UiStyle.button(button, base, 26)
		if premium:
			button.add_theme_stylebox_override("normal", _style(base, 20, Color(1.0, 0.8, 0.3, 0.9)))
		button.pressed.connect(_choose.bind(data))
		choice_box.add_child(button)
	choice_box.visible = true


func _choose(choice: Dictionary) -> void:
	var cost: int = int(choice.get("cost", 0)) if bool(choice.get("premium", false)) else 0
	if cost > 0 and not Save.spend(cost):
		_toast("%s (%d)" % [_t("need_shards", "Not enough shards"), cost])
		return
	choice_box.visible = false
	panel.visible = true
	choosing = false
	if bool(choice.get("once", false)) and not used.has(_choice_key(choice)):
		used.append(_choice_key(choice))
	_apply(choice.get("effects", []))
	Sfx.play("pickup", -6.0)
	var destination: String = str(choice.get("next", node_data.get("next", "")))
	if nodes.has(destination):
		_apply(nodes[destination].get("on_enter", []))
	await _enter(destination)


func _toast(text: String) -> void:
	toast.text = text
	toast.modulate.a = 1.0
	var tween: Tween = create_tween()
	tween.tween_interval(1.6)
	tween.tween_property(toast, "modulate:a", 0.0, 0.6)


func _chapter_card(next_id: String) -> void:
	if bool(Config.value("story_shards", false)):
		Save.add_shards(25)
	if nodes.has(next_id):
		_apply(nodes[next_id].get("on_enter", []))
	_overlay([UiStyle.label(_t("chapter_complete", "CHAPTER COMPLETE"), 40, Config.color("palette.collectible", Color(1, 0.8, 0.3))), _relationship_summary()], [[_t("continue", "Continue"), func() -> void:
		overlay.visible = false
		await _enter(next_id)]])


func _show_ending(ending_id: String) -> void:
	finished = true
	panel.visible = false
	name_tag.visible = false
	choice_box.visible = false
	var chosen: Dictionary = _pick_ending(ending_id)
	var seen: Array = Save.data.get("endings", [])
	if not seen.has(str(chosen.get("id", ""))):
		seen.append(str(chosen.get("id", "")))
		Save.data["endings"] = seen
	Save.data["story"] = {}
	Save.save()
	if bool(Config.value("story_shards", false)):
		Save.add_shards(60)
	var result: Dictionary = _score()
	var accent: Color = Config.color("palette.collectible", Color(1, 0.8, 0.3))
	var content: Array = [UiStyle.label(str(chosen.get("title", "")), 38, accent)]
	var body := UiStyle.label(str(chosen.get("text", "")), 24, Color(1, 1, 1, 0.92))
	body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	body.custom_minimum_size = Vector2(get_viewport().get_visible_rect().size.x - 160, 0)
	content.append(body)
	if not (story.get("scoring", {}) as Dictionary).get("terms", []).is_empty():
		content.append(UiStyle.label("%s: %d / 100" % [_t("final_score", "Score"), int(result["value"])], 34, accent))
		content.append(UiStyle.label(str(result["label"]), 28, Color(1, 1, 1, 0.95)))
	content.append(UiStyle.label("%s: %d / %d" % [_t("clues", "Clues"), inventory.size(), items_def.size()], 24))
	content.append(_relationship_summary())
	_overlay(content, [[_t("play_again", "Play again"), _restart], [_t("main_menu", "Menu"), _to_title]])


func _restart() -> void:
	Save.data["story"] = {}
	Save.save()
	get_tree().reload_current_scene()


func _relationship_summary() -> Control:
	var box := VBoxContainer.new()
	for id: String in defs.keys():
		var definition: Dictionary = defs[id]
		var row := HBoxContainer.new()
		var label := Label.new()
		label.text = str(definition.get("label", id))
		label.custom_minimum_size = Vector2(190, 0)
		label.add_theme_font_size_override("font_size", 22)
		row.add_child(label)
		var bar := ProgressBar.new()
		bar.min_value = int(definition.get("min", 0))
		bar.max_value = maxi(int(definition.get("max", 5)), bar.min_value + 1)
		bar.value = int(variables.get(id, 0))
		bar.show_percentage = false
		bar.custom_minimum_size = Vector2(260, 22)
		row.add_child(bar)
		box.add_child(row)
	return box


func _overlay(content: Array, buttons: Array) -> void:
	for child in overlay.get_children():
		child.queue_free()
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 18)
	for item: Variant in content:
		box.add_child(item)
	for entry: Variant in buttons:
		var button := Button.new()
		button.text = str(entry[0])
		button.custom_minimum_size = Vector2(0, 78)
		UiStyle.button(button, Config.color("palette.player", Color(0.3, 0.55, 0.95)), 28)
		button.pressed.connect(entry[1])
		box.add_child(button)
	overlay.add_child(box)
	overlay.visible = true
