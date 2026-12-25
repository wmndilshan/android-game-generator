class_name Levels
extends Node
## Level pack loader for the 2D puzzle kits.
## A levels.json pack sits at the project root; user://levels.json overrides it so the
## in-game editor (or a player made pack) can replace levels without touching res://.
## Progress (furthest level) is saved in Save.data["levels"].

const PACK_PATHS: Array[String] = ["user://levels.json", "res://levels.json"]

var pack: Dictionary = {}
var current: int = 0


func _ready() -> void:
	reload()


func reload() -> bool:
	for path in PACK_PATHS:
		if not FileAccess.file_exists(path):
			continue
		var file := FileAccess.open(path, FileAccess.READ)
		if file == null:
			continue
		var parsed: Variant = JSON.parse_string(file.get_as_text())
		if typeof(parsed) == TYPE_DICTIONARY and typeof((parsed as Dictionary).get("levels")) == TYPE_ARRAY:
			pack = parsed
			current = clampi(saved_index(), 0, maxi(count() - 1, 0))
			return true
	return false


func count() -> int:
	var levels: Variant = pack.get("levels", [])
	return (levels as Array).size() if typeof(levels) == TYPE_ARRAY else 0


func get_level(index: int) -> Dictionary:
	var levels: Variant = pack.get("levels", [])
	if typeof(levels) == TYPE_ARRAY and index >= 0 and index < (levels as Array).size():
		var entry: Variant = (levels as Array)[index]
		if typeof(entry) == TYPE_DICTIONARY:
			return entry
	return {}


func saved_index() -> int:
	var state: Variant = Save.data.get("levels", {})
	return int((state as Dictionary).get("index", 0)) if typeof(state) == TYPE_DICTIONARY else 0


func save_progress(index: int) -> void:
	var state: Variant = Save.data.get("levels", {})
	var fresh: Dictionary = state if typeof(state) == TYPE_DICTIONARY else {}
	fresh["index"] = clampi(index, 0, maxi(count() - 1, 0))
	Save.data["levels"] = fresh
	Save.save()


func reset_progress() -> void:
	save_progress(0)


func set_pack(data: Dictionary) -> void:
	pack = data
	current = clampi(current, 0, maxi(count() - 1, 0))


static func write_user_pack(data: Dictionary) -> bool:
	var file := FileAccess.open("user://levels.json", FileAccess.WRITE)
	if file == null:
		return false
	file.store_string(JSON.stringify(data, "\t"))
	return true


static func clear_user_pack() -> void:
	var path := "user://levels.json"
	if FileAccess.file_exists(path):
		DirAccess.remove_absolute(path)
