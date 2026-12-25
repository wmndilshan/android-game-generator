extends Node
## Loads res://game_config.json and registers the input actions every kit uses.

var data: Dictionary = {}


func _ready() -> void:
	var file := FileAccess.open("res://game_config.json", FileAccess.READ)
	if file != null:
		var parsed: Variant = JSON.parse_string(file.get_as_text())
		if typeof(parsed) == TYPE_DICTIONARY:
			data = parsed
	_register_actions()


func value(path: String, fallback: Variant = null) -> Variant:
	var current: Variant = data
	for key in path.split("."):
		if typeof(current) == TYPE_DICTIONARY and (current as Dictionary).has(key):
			current = (current as Dictionary)[key]
		else:
			return fallback
	return current


func color(path: String, fallback: Color) -> Color:
	var raw: Variant = value(path, null)
	if typeof(raw) == TYPE_STRING:
		return Color.html(raw as String)
	return fallback


func number(path: String, fallback: float) -> float:
	var raw: Variant = value(path, null)
	if typeof(raw) == TYPE_FLOAT or typeof(raw) == TYPE_INT:
		return float(raw)
	return fallback


func _register_actions() -> void:
	var bindings: Dictionary = {
		"move_left": [KEY_A, KEY_LEFT],
		"move_right": [KEY_D, KEY_RIGHT],
		"move_forward": [KEY_W, KEY_UP],
		"move_back": [KEY_S, KEY_DOWN],
		"fire": [KEY_SPACE, KEY_J],
		"jump": [KEY_SPACE],
		"gas": [KEY_W, KEY_UP],
		"brake": [KEY_S, KEY_DOWN],
		"slide": [KEY_SHIFT],
		"undo": [KEY_Z],
		"pause": [KEY_ESCAPE],
	}
	for action: String in bindings.keys():
		if not InputMap.has_action(action):
			InputMap.add_action(action)
		for code: int in bindings[action]:
			var event := InputEventKey.new()
			event.physical_keycode = code as Key
			InputMap.action_add_event(action, event)
