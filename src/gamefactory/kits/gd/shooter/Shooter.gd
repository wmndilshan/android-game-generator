extends Node3D
## First-person, third-person and top-down shooter/survival kit. Everything is driven by game_config.json.

const GRAVITY: float = 24.0

var camera_mode: String = "third_person"
var world: World
var hud: TouchHud
var player: CharacterBody3D
var camera: Camera3D
var model: Node3D
var anim_time: float = 0.0
var boom: Node3D
var rng := RandomNumberGenerator.new()
var enemies: Array[Enemy] = []
var spawned: int = 0
var killed: int = 0
var total_enemies: int = 12
var max_alive: int = 6
var boss_enabled: bool = false
var boss_spawned: bool = false
var boss_alive: bool = false
var spawn_timer: float = 1.5
var fire_cooldown: float = 0.0
var pitch: float = 0.0
var elapsed: float = 0.0
var objective_type: String = "kill_all"
var objective_target: float = 12.0
var collectible_total: int = 0
var collected_base: int = 0
var arena: float = 60.0
var fire_damage: float = 18.0
var fire_rate: float = 0.22
var move_speed: float = 6.0
var enemy_specs: Array = []
var enemy_colour: Color = Color(0.7, 0.2, 0.2)
var last_health: float = 100.0
var heal_on_kill: float = 0.0
var booted: bool = false


func _ready() -> void:
	rng.seed = int(Config.number("seed", 7))
	camera_mode = str(Config.value("camera", "third_person"))
	Game.reset()
	total_enemies = int(Config.number("enemies.count", 12))
	max_alive = int(Config.number("enemies.max_alive", 6))
	boss_enabled = bool(Config.value("enemies.boss", false))
	fire_damage = Config.number("player.damage", 18.0)
	fire_rate = Config.number("player.fire_rate", 0.22)
	move_speed = Config.number("player.speed", 6.0)
	arena = Config.number("arena", 60.0)
	fire_damage *= 1.0 + 0.2 * Game.perk("damage")
	fire_rate /= 1.0 + 0.15 * Game.perk("fire_rate")
	move_speed *= 1.0 + 0.06 * Game.perk("speed")
	objective_type = str(Config.value("objective.type", "kill_all"))
	objective_target = Config.number("objective.target", float(total_enemies))
	enemy_colour = Config.color("palette.enemy", Color(0.7, 0.2, 0.2))
	var listed: Variant = Config.value("enemies.types", [])
	enemy_specs = listed if typeof(listed) == TYPE_ARRAY else []
	world = World.new()
	add_child(world)
	# Defer heavy world gen so the window paints a frame before terrain work.
	call_deferred("_boot_world")


func _boot_world() -> void:
	if WorldGen.enabled():
		world.build_from_recipe()
	else:
		world.build_environment()
		world.build_ground(arena * 1.4, 0.0, Config.number("look.hills", 2.4))
		world.build_grass(arena * 0.9, 5200)
		world.build_water()
		world.scatter(int(Config.number("props.count", 40)), 10.0, arena)
	_build_arena_walls()
	_build_player()
	add_child(PostFx.new())
	hud = TouchHud.new()
	add_child(hud)
	hud.look.connect(_on_look)
	Game.health_changed.connect(_on_health)
	_spawn_collectibles()
	Game.upgrade_chosen.connect(_apply_upgrade)
	Game.hints()
	Game.say(str(Config.value("objective.intro", "Survive!")))
	booted = true


func _build_arena_walls() -> void:
	for i in 4:
		var wall := StaticBody3D.new()
		var shape := CollisionShape3D.new()
		var box := BoxShape3D.new()
		box.size = Vector3(arena * 2.0 + 4.0, 8.0, 2.0)
		shape.shape = box
		wall.add_child(shape)
		var angle: float = i * PI / 2.0
		wall.position = Vector3(sin(angle), 4.0, cos(angle)) * (arena + 1.0)
		wall.rotation.y = angle
		var cliff := MeshInstance3D.new()
		var cliff_mesh := BoxMesh.new()
		cliff_mesh.size = Vector3(arena * 2.0 + 4.0, 3.4, 2.0)
		cliff.mesh = cliff_mesh
		cliff.position.y = -2.3
		cliff.material_override = Looks.surface("rock", 2.5, Color(0.4, 0.4, 0.42))
		wall.add_child(cliff)
		add_child(wall)
	var palette: Variant = Config.value("palette", {})
	var environment: String = str(Config.value("environment", "forest"))
	for i in 90:
		var angle: float = rng.randf() * TAU
		var radius: float = arena + rng.randf_range(3.0, 16.0)
		var prop: Node3D = Models.scenery(environment, palette if typeof(palette) == TYPE_DICTIONARY else {}, rng)
		prop.position = Vector3(cos(angle) * radius, world.height_at(cos(angle) * radius, sin(angle) * radius), sin(angle) * radius)
		prop.rotation.y = rng.randf() * TAU
		prop.scale = Vector3.ONE * rng.randf_range(1.2, 2.0)
		add_child(prop)


func _build_player() -> void:
	player = CharacterBody3D.new()
	player.add_to_group("player")
	player.collision_layer = 4
	player.collision_mask = 1
	var shape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.4
	capsule.height = 1.7
	shape.shape = capsule
	shape.position.y = 0.85
	player.add_child(shape)
	player.position = Vector3(0, 0.1, 0)
	add_child(player)
	if camera_mode != "first_person":
		model = Models.character("hero", Config.color("palette.player", Color(0.2, 0.5, 0.9)), 3)
		model.rotation.y = PI
		var gun := MeshBuilder.new()
		gun.box(Vector3(0.1, 0.14, 0.5), Color(0.14, 0.15, 0.18), Vector3(0.0, -0.45, -0.3))
		gun.box(Vector3(0.08, 0.2, 0.1), Color(0.14, 0.15, 0.18), Vector3(0.0, -0.55, -0.1))
		var gun_node: MeshInstance3D = gun.instance(Looks.toon(Color.WHITE, true, 2, 0.15))
		(model.get_node("ArmR") as Node3D).add_child(gun_node)
		(model.get_node("ArmR") as Node3D).rotation.x = -1.25
		player.add_child(model)
	boom = Node3D.new()
	player.add_child(boom)
	camera = Camera3D.new()
	camera.fov = 75.0
	camera.current = true
	match camera_mode:
		"first_person":
			boom.position.y = 1.55
			boom.add_child(camera)
		"top_down":
			camera.top_level = true
			add_child(camera)
		_:
			boom.position.y = 1.4
			camera.position = Vector3(0.0, 1.2, 4.6)
			boom.add_child(camera)


func _spawn_collectibles() -> void:
	var spec: Variant = Config.value("collectibles", null)
	if typeof(spec) != TYPE_DICTIONARY:
		return
	collectible_total = int((spec as Dictionary).get("count", 0))
	var colour: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.2))
	for i in collectible_total:
		var pickup := Pickup.new()
		pickup.setup("score", 1.0, colour)
		pickup.position = _random_ring(6.0, arena - 4.0)
		pickup.position.y = world.height_at(pickup.position.x, pickup.position.z)
		add_child(pickup)


func _on_health(value: float, _maximum: float) -> void:
	if value < last_health:
		Fx.shake(camera, 0.22, 0.22)
	last_health = value


func _offer_upgrades() -> void:
	var pool: Array[Dictionary] = [
		{"id": "damage", "label": "Heavy rounds", "desc": "+25% damage"},
		{"id": "fire_rate", "label": "Quick trigger", "desc": "Fire 20% faster"},
		{"id": "health", "label": "Second wind", "desc": "Restore 40 health and +20 max"},
		{"id": "speed", "label": "Light boots", "desc": "Move 10% faster"},
		{"id": "vampire", "label": "Bloodthirst", "desc": "Heal 3 health per kill"},
	]
	pool.shuffle()
	Game.offer_upgrades(pool.slice(0, 3))


func _apply_upgrade(id: String) -> void:
	match id:
		"damage":
			fire_damage *= 1.25
		"fire_rate":
			fire_rate *= 0.8
		"health":
			Game.max_health += 20.0
			Game.heal(40.0)
		"speed":
			move_speed *= 1.1
		"vampire":
			heal_on_kill += 3.0
	Game.say("Upgrade: %s" % id.replace("_", " "))


func _random_ring(inner: float, outer: float) -> Vector3:
	var angle: float = rng.randf() * TAU
	var radius: float = lerpf(inner, outer, sqrt(rng.randf()))
	return Vector3(cos(angle) * radius, 0.0, sin(angle) * radius)


func _on_look(delta: Vector2) -> void:
	if not booted or camera_mode == "top_down" or Game.over:
		return
	player.rotation.y -= delta.x * 0.006
	pitch = clampf(pitch - delta.y * 0.005, -1.1, 1.1)
	boom.rotation.x = pitch


func _physics_process(delta: float) -> void:
	if not booted or Game.over:
		return
	elapsed += delta
	fire_cooldown = maxf(fire_cooldown - delta, 0.0)
	_move_player(delta)
	_update_camera(delta)
	if Input.is_action_pressed("fire") and fire_cooldown <= 0.0:
		_fire()
	_update_spawning(delta)
	_check_objective()


func _move_player(delta: float) -> void:
	var input: Vector2 = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	var direction: Vector3
	if camera_mode == "top_down":
		direction = Vector3(input.x, 0.0, input.y)
		var aim: Enemy = _nearest_enemy(20.0)
		if aim != null:
			var to_enemy: Vector3 = aim.global_position - player.global_position
			player.rotation.y = lerp_angle(player.rotation.y, atan2(-to_enemy.x, -to_enemy.z), 12.0 * delta)
		elif direction.length() > 0.1:
			player.rotation.y = lerp_angle(player.rotation.y, atan2(-direction.x, -direction.z), 10.0 * delta)
	else:
		direction = player.global_transform.basis * Vector3(input.x, 0.0, input.y)
	var horizontal := Vector2(direction.x, direction.z)
	player.velocity.x = move_toward(player.velocity.x, horizontal.x * move_speed, 40.0 * delta)
	player.velocity.z = move_toward(player.velocity.z, horizontal.y * move_speed, 40.0 * delta)
	if not player.is_on_floor():
		player.velocity.y -= GRAVITY * delta
	elif Input.is_action_just_pressed("jump"):
		player.velocity.y = 8.0
	player.move_and_slide()
	if model != null:
		anim_time += delta
		var pace: float = clampf(Vector2(player.velocity.x, player.velocity.z).length() / move_speed, 0.0, 1.0)
		Models.animate(model, anim_time, 0.1 + pace * 0.9, 11.0)
		var arm := model.get_node("ArmR") as Node3D
		arm.rotation.x = -1.25


func _update_camera(delta: float) -> void:
	if camera_mode == "top_down":
		var wanted: Vector3 = player.global_position + Vector3(0.0, 17.0, 7.0)
		camera.global_position = camera.global_position.lerp(wanted, clampf(8.0 * delta, 0.0, 1.0))
		camera.look_at(player.global_position, Vector3.UP)


func _nearest_enemy(max_distance: float) -> Enemy:
	var best: Enemy = null
	var best_distance: float = max_distance
	for enemy in enemies:
		if is_instance_valid(enemy):
			var distance: float = enemy.global_position.distance_to(player.global_position)
			if distance < best_distance:
				best_distance = distance
				best = enemy
	return best


func _fire() -> void:
	fire_cooldown = fire_rate
	var origin: Vector3
	var direction: Vector3
	var target: Enemy = null
	if camera_mode == "top_down":
		target = _nearest_enemy(18.0)
		origin = player.global_position + Vector3(0, 1.1, 0)
		direction = (target.global_position + Vector3(0, 1.0, 0) - origin).normalized() if target != null else -player.global_transform.basis.z
	else:
		origin = camera.global_position
		direction = -camera.global_transform.basis.z
		target = _assisted_target(origin, direction)
		if target != null:
			direction = (target.global_position + Vector3(0, 1.0, 0) - origin).normalized()
	var end: Vector3 = origin + direction * 40.0
	var query := PhysicsRayQueryParameters3D.create(origin, end, 1 | 2)
	query.exclude = [player.get_rid()]
	var hit: Dictionary = get_world_3d().direct_space_state.intersect_ray(query)
	if not hit.is_empty():
		end = hit["position"]
		var collider: Object = hit["collider"]
		if collider != null and collider.has_method("take_damage"):
			collider.call("take_damage", fire_damage)
	Sfx.play("shoot", -4.0)
	var muzzle: Vector3 = (player.global_position + Vector3(0, 1.25, 0) + (-player.global_transform.basis.z) * 0.9) if camera_mode != "first_person" else origin + direction * 0.8
	Fx.sparks(self, muzzle)
	if camera_mode == "first_person":
		Fx.fov_kick(camera, 2.5, 0.12)
	_tracer(player.global_position + Vector3(0, 1.2, 0) if camera_mode != "first_person" else origin + direction * 0.6 + Vector3(0, -0.2, 0), end)


func _assisted_target(origin: Vector3, direction: Vector3) -> Enemy:
	var best: Enemy = null
	var best_angle: float = deg_to_rad(9.0) if camera_mode == "first_person" else deg_to_rad(14.0)
	for enemy in enemies:
		if not is_instance_valid(enemy):
			continue
		var to_enemy: Vector3 = (enemy.global_position + Vector3(0, 1.0, 0)) - origin
		if to_enemy.length() > 40.0:
			continue
		var angle: float = direction.angle_to(to_enemy.normalized())
		if angle < best_angle:
			best_angle = angle
			best = enemy
	return best


func _tracer(from: Vector3, to: Vector3) -> void:
	var length: float = from.distance_to(to)
	if length < 0.5:
		return
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(0.04, 0.04, length)
	mesh.mesh = box
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(1.0, 0.9, 0.5)
	material.emission_enabled = true
	material.emission = Color(1.0, 0.8, 0.3)
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mesh.material_override = material
	add_child(mesh)
	mesh.global_position = (from + to) / 2.0
	mesh.look_at(to, Vector3.UP)
	get_tree().create_timer(0.06).timeout.connect(mesh.queue_free)


func _update_spawning(delta: float) -> void:
	spawn_timer -= delta
	var alive: int = 0
	for enemy in enemies:
		if is_instance_valid(enemy):
			alive += 1
	if spawn_timer <= 0.0 and alive < max_alive and spawned < total_enemies:
		spawn_timer = maxf(0.6, 2.4 - spawned * 0.08)
		_spawn_enemy(false)
	var all_regular_dead: bool = spawned >= total_enemies and alive == 0 and not boss_alive
	if boss_enabled and not boss_spawned and all_regular_dead:
		_spawn_enemy(true)
		Game.say("A boss approaches!")


func _spawn_enemy(boss: bool) -> void:
	var spec: Dictionary = {}
	if not enemy_specs.is_empty():
		var picked: Variant = enemy_specs[rng.randi() % enemy_specs.size()]
		if typeof(picked) == TYPE_DICTIONARY:
			spec = picked
	var enemy := Enemy.new()
	enemy.setup(spec, boss, enemy_colour.lightened(rng.randf_range(-0.1, 0.15)))
	enemy.target = player
	var spawn_point: Vector3 = player.global_position + _random_ring(22.0, 30.0)
	spawn_point.x = clampf(spawn_point.x, -arena + 3.0, arena - 3.0)
	spawn_point.z = clampf(spawn_point.z, -arena + 3.0, arena - 3.0)
	enemy.position = spawn_point + Vector3(0, world.height_at(spawn_point.x, spawn_point.z) + 0.4, 0)
	add_child(enemy)
	enemy.died.connect(_on_enemy_died)
	enemies.append(enemy)
	if boss:
		boss_spawned = true
		boss_alive = true
	else:
		spawned += 1


func _on_enemy_died(enemy: Enemy) -> void:
	killed += 1
	Game.add_score(1)
	if heal_on_kill > 0.0:
		Game.heal(heal_on_kill)
	if killed in [4, 9, 15]:
		_offer_upgrades()
	Sfx.play("hit")
	if enemy.is_boss:
		boss_alive = false
	elif rng.randf() < float(Config.number("enemies.heal_drop", 0.18)):
		var heal := Pickup.new()
		heal.setup("heal", 25.0, Color(0.3, 1.0, 0.45))
		heal.position = enemy.global_position
		add_child.call_deferred(heal)
	enemies.erase(enemy)


func _check_objective() -> void:
	var collected: int = Game.score - killed
	match objective_type:
		"survive":
			var remaining: float = objective_target - elapsed
			Game.set_objective("Survive: %d s" % int(maxf(remaining, 0.0)))
			if remaining <= 0.0:
				Game.win()
		"boss_defeated":
			Game.set_objective("Defeat the boss" if boss_spawned else "Clear the enemies: %d left" % (total_enemies - killed))
			if boss_spawned and not boss_alive:
				Game.win()
		"collect_all":
			Game.set_objective("Collect everything: %d / %d" % [collected, collectible_total])
			if collectible_total > 0 and collected >= collectible_total:
				Game.win()
		_:
			var goal: int = total_enemies + (1 if boss_enabled else 0)
			Game.set_objective("Defeat enemies: %d / %d" % [killed, goal])
			if killed >= goal:
				Game.win()
