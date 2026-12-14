class_name QuestLog
extends Node
## One short quest. The kit adds one QuestLog node, calls start(), then advance() on each step.
## State lives in the Save autoload under Save.data["quest"]. This is not an autoload.
## Do not add a second quest script. Extend this one. Story games keep using story.json instead.

const SAVE_KEY := "quest"

var title: String = ""
var steps: PackedStringArray = PackedStringArray()
var index: int = 0
var done: bool = false


func _ready() -> void:
	var stored: Variant = Save.data.get(SAVE_KEY, {})
	if typeof(stored) != TYPE_DICTIONARY:
		return
	var data := stored as Dictionary
	title = str(data.get("title", ""))
	index = int(data.get("index", 0))
	done = bool(data.get("done", false))
	var raw: Variant = data.get("steps", [])
	if typeof(raw) == TYPE_ARRAY:
		var names := PackedStringArray()
		var items: Array = raw
		for step in items:
			names.append(str(step))
		steps = names
	if title != "":
		_show()


func start(quest_title: String, quest_steps: PackedStringArray) -> void:
	title = quest_title
	steps = quest_steps
	index = 0
	done = quest_steps.is_empty()
	_persist()
	_show()


func current() -> String:
	if done or index < 0 or index >= steps.size():
		return ""
	return steps[index]


func advance() -> bool:
	if done:
		return true
	index += 1
	if index >= steps.size():
		done = true
	_persist()
	_show()
	return done


func _persist() -> void:
	var names: Array = []
	for step in steps:
		names.append(step)
	Save.data[SAVE_KEY] = {"title": title, "steps": names, "index": index, "done": done}
	Save.save()


func _show() -> void:
	if title == "":
		return
	if done:
		Game.set_objective("%s complete" % title)
		return
	Game.set_objective("%s: %s" % [title, current()])
