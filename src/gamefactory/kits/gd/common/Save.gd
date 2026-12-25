extends Node
## Persistent player data in user://save.json.
## Owned keys: settings, best, shards, perks, hints, story, endings, levels.
## Systems may write only Save.data["inventory"] and Save.data["quest"]. Do not reuse the owned keys.

const PATH: String = "user://save.json"

var data: Dictionary = {
	"settings": {"music": 0.7, "sfx": 1.0, "haptics": true},
	"best": {},
	"shards": 0,
	"perks": {},
	"hints": [],
	"story": {},
	"endings": [],
	"levels": {},
}


func _ready() -> void:
	if FileAccess.file_exists(PATH):
		var file := FileAccess.open(PATH, FileAccess.READ)
		if file != null:
			var parsed: Variant = JSON.parse_string(file.get_as_text())
			if typeof(parsed) == TYPE_DICTIONARY:
				for key: String in (parsed as Dictionary).keys():
					data[key] = parsed[key]
	_apply_audio()


func save() -> void:
	var file := FileAccess.open(PATH, FileAccess.WRITE)
	if file != null:
		file.store_string(JSON.stringify(data))


func setting(key: String, fallback: Variant = null) -> Variant:
	return (data["settings"] as Dictionary).get(key, fallback)


func set_setting(key: String, value: Variant) -> void:
	(data["settings"] as Dictionary)[key] = value
	_apply_audio()
	save()


func _apply_audio() -> void:
	var bus: int = AudioServer.get_bus_index("Master")
	AudioServer.set_bus_volume_db(bus, linear_to_db(maxf(float(setting("sfx", 1.0)), 0.001)))


func best(key: String) -> float:
	return float((data["best"] as Dictionary).get(key, 0.0))


func submit_best(key: String, value: float, lower_is_better: bool = false) -> bool:
	var current: float = best(key)
	var improved: bool = (current == 0.0) or (value < current if lower_is_better else value > current)
	if improved:
		(data["best"] as Dictionary)[key] = value
		save()
	return improved


func shards() -> int:
	return int(data["shards"])


func add_shards(amount: int) -> void:
	data["shards"] = shards() + amount
	save()


func spend(amount: int) -> bool:
	if shards() < amount:
		return false
	data["shards"] = shards() - amount
	save()
	return true


func perk_level(id: String) -> int:
	return int((data["perks"] as Dictionary).get(id, 0))


func buy_perk(id: String, cost: int, maximum: int) -> bool:
	if perk_level(id) >= maximum or shards() < cost:
		return false
	data["shards"] = shards() - cost
	(data["perks"] as Dictionary)[id] = perk_level(id) + 1
	save()
	return true


func hint_seen(id: String) -> bool:
	return (data["hints"] as Array).has(id)


func mark_hint(id: String) -> void:
	if not hint_seen(id):
		(data["hints"] as Array).append(id)
		save()
