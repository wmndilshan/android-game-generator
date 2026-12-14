class_name Inventory
extends Node
## Item bag for deep-mode features. The kit adds one Inventory node and calls add/remove.
## Counts live in the Save autoload under Save.data["inventory"]. This is not an autoload.
## Do not add a second inventory script. Extend this one.

const SAVE_KEY := "inventory"
const DEFAULT_LIMIT := 8

var limit: int = DEFAULT_LIMIT


func counts() -> Dictionary:
	var stored: Variant = Save.data.get(SAVE_KEY, {})
	if typeof(stored) != TYPE_DICTIONARY:
		return {}
	return (stored as Dictionary).duplicate()


func count(item_id: String) -> int:
	return int(counts().get(item_id, 0))


func add(item_id: String, amount: int = 1) -> bool:
	if item_id == "" or amount <= 0:
		return false
	var bag := counts()
	var total := 0
	for key in bag.keys():
		total += int(bag[key])
	if total + amount > limit:
		return false
	bag[item_id] = int(bag.get(item_id, 0)) + amount
	_write(bag)
	return true


func remove(item_id: String, amount: int = 1) -> bool:
	if amount <= 0 or count(item_id) < amount:
		return false
	var bag := counts()
	var left := int(bag[item_id]) - amount
	if left <= 0:
		bag.erase(item_id)
	else:
		bag[item_id] = left
	_write(bag)
	return true


func _write(bag: Dictionary) -> void:
	Save.data[SAVE_KEY] = bag
	Save.save()
