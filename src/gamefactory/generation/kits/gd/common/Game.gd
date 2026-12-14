extends Node
## Shared game state: score, health and the win/lose flow. Kits call reset() when a level starts.

signal score_changed(value: int)
signal health_changed(value: float, maximum: float)
signal objective_changed(text: String)
signal message(text: String)
signal finished(won: bool)
signal settled(summary: Dictionary)
signal upgrade_offer(options: Array)
signal upgrade_chosen(id: String)

var score: int = 0
var max_health: float = 100.0
var health: float = 100.0
var over: bool = false
var objective: String = ""
var score_key: String = "score"
var lower_is_better: bool = false
var bonus_lines: Array[String] = []
var summary: Dictionary = {}


func reset() -> void:
	over = false
	score = 0
	max_health = Config.number("player.health", 100.0) + perk("health") * Config.number("player.health_perk", 25.0)
	bonus_lines.clear()
	summary = {}
	health = max_health
	get_tree().paused = false
	score_changed.emit(score)
	health_changed.emit(health, max_health)


func add_score(amount: int) -> void:
	if over:
		return
	score += amount
	score_changed.emit(score)


func damage(amount: float) -> void:
	if over:
		return
	health = maxf(health - amount, 0.0)
	health_changed.emit(health, max_health)
	if health <= 0.0:
		lose()


func heal(amount: float) -> void:
	if over:
		return
	health = minf(health + amount, max_health)
	health_changed.emit(health, max_health)


func set_objective(text: String) -> void:
	if text != objective:
		objective = text
		objective_changed.emit(text)


func say(text: String) -> void:
	message.emit(text)


func win() -> void:
	if not over:
		over = true
		_settle(true)
		finished.emit(true)


func lose() -> void:
	if not over:
		over = true
		_settle(false)
		finished.emit(false)


func restart() -> void:
	get_tree().paused = false
	get_tree().reload_current_scene()


func perk(id: String) -> int:
	return Save.perk_level(id)


func offer_upgrades(options: Array) -> void:
	upgrade_offer.emit(options)


func hints() -> void:
	"""Show the first-run hints once, one after another."""
	var listed: Variant = Config.value("hints", [])
	if typeof(listed) != TYPE_ARRAY:
		return
	var delay: float = 0.6
	for hint: Variant in listed:
		var id: String = "%s:%s" % [str(Config.value("title", "game")), str(hint)]
		if Save.hint_seen(id):
			continue
		Save.mark_hint(id)
		get_tree().create_timer(delay).timeout.connect(say.bind(str(hint)))
		delay += 3.0


func _settle(won: bool) -> void:
	var earned: int = int(score * float(Config.number("economy.score_to_shards", 0.5))) + (40 if won else 10)
	Save.add_shards(earned)
	var value: float = float(score)
	var new_best: bool = Save.submit_best(score_key, value, lower_is_better)
	summary = {"won": won, "score": score, "best": Save.best(score_key), "new_best": new_best, "shards": earned, "total_shards": Save.shards(), "lines": bonus_lines}
	settled.emit(summary)
