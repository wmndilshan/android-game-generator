extends Node3D
## Side-view 3D platformer baseline: coyote jump, checkpoints, ice, movers, crumbles, patrols, goal.

const GRAVITY := 30.0
const KILL_HEIGHT := -16.0
const ICE_FRICTION := 0.18
const GROUND_FRICTION := 0.85

var world: World
var hud: TouchHud
var rng := RandomNumberGenerator.new()
var player: CharacterBody3D
var camera: Camera3D
var platforms: Array[Dictionary] = []
var patrols: Array[Dictionary] = []
var ice_patches: Array = []
var flags: Array = []
var movers: Array = []
var crumbles: Array[Dictionary] = []
var clouds: Array[Node3D] = []
var checkpoint: Vector3 = Vector3(0, 1.2, 0)
var coyote: float = 0.0
var jump_buffer: float = 0.0
var invulnerable: float = 0.0
var reached: int = 0
var collectibles_total: int = 0
var goal_x: float = 0.0
var move_speed: float = 7.5
var model: Node3D
var anim_time: float = 0.0
var was_grounded: bool = true
var air_jumps: int = 0
var on_ice: bool = false
var carry_velocity: Vector3 = Vector3.ZERO


func _ready() -> void:
	rng.seed = int(Config.number("seed", 7))
	Game.reset()
	move_speed = Config.number("player.speed", 6.0) * 1.2
	world = World.new()
	add_child(world)
	world.build_environment()
	_build_level()
	_build_backdrop()
	_build_player()
	camera = Camera3D.new()
	camera.fov = 60.0
	camera.top_level = true
	add_child(camera)
	camera.current = true
	add_child(PostFx.new())
	hud = TouchHud.new()
	add_child(hud)
	# Deep features only. Create the node in _ready, then call it from the gameplay event:
	#   var bag := Inventory.new()
	#   add_child(bag)
	#   bag.add("star") / bag.count("star")
	#   var quest := QuestLog.new()
	#   add_child(quest)
	#   quest.start("Title", PackedStringArray(["first step", "second step"]))
	#   quest.advance() when that step is done (it calls Game.set_objective)
	# Do not put those calls after an early return that can skip them.
	# Both persist through the Save autoload. Do not write a second copy.
	Game.hints()
	Game.say(str(Config.value("objective.intro", "Reach the flag!")))


func _build_level() -> void:
	var ground: Color = Config.color("palette.ground", Color(0.35, 0.5, 0.3))
	var accent: Color = Config.color("palette.accent", Color(0.6, 0.45, 0.3))
	var snowy := _looks_snowy()
	var x := 0.0
	var y := 0.0
	var count := 20
	var collectible_spec: Variant = Config.value("collectibles", null)
	if typeof(collectible_spec) == TYPE_DICTIONARY:
		collectibles_total = int((collectible_spec as Dictionary).get("count", 12))
	var enemy_budget: int = 6 if typeof(Config.value("enemies.types", null)) == TYPE_ARRAY else 0

	for i in count:
		var width: float = 12.0 if i == 0 else rng.randf_range(5.5, 10.0)
		var gap: float = 0.0 if i == 0 else rng.randf_range(2.8, 5.2)
		var rise: float = 0.0 if i == 0 else rng.randf_range(-1.6, 2.0)
		x += gap + width * 0.5 + (0.0 if i == 0 else float(platforms[i - 1]["width"]) * 0.5)
		y = clampf(y + rise, -2.0, 9.0)
		var kind := "static"
		if i > 2 and i < count - 2 and i % 5 == 0:
			kind = "moving"
		elif i > 2 and i < count - 2 and i % 5 == 2:
			kind = "crumble"
		var top: Node3D = _platform(width, x, y, ground, accent, i, kind, snowy)
		platforms.append({"x": x, "y": y, "width": width, "node": top, "kind": kind})
		if kind == "crumble":
			crumbles.append({"node": top, "timer": 0.0, "active": false, "fallen": false})
		if snowy and kind == "static" and i > 0 and i % 4 == 1:
			_add_ice(width * 0.55, x, y)
		if i > 0 and i % 5 == 0:
			_add_checkpoint(x, y, i)
		if i > 1 and i < count - 1:
			if enemy_budget > 0 and i % 3 == 0:
				_add_patrol(x, y, width)
				enemy_budget -= 1
			_add_collectibles(x, y, width, i)
		if i > 0 and i < count - 1 and i % 4 == 0:
			_prop_on(x + width * 0.3, y)

	var last: Dictionary = platforms[count - 1]
	goal_x = float(last["x"])
	_add_goal(goal_x, float(last["y"]))


func _looks_snowy() -> bool:
	var env := str(Config.value("environment", "")).to_lower()
	return env in ["snow", "mountain", "alpine"] or str(Config.value("look.preset", "")).to_lower() in ["overcast", "sunset"]


func _platform(width: float, x_pos: float, y_pos: float, grass: Color, stone: Color, index: int, kind: String, snowy: bool) -> Node3D:
	if kind == "moving":
		var mover := MovingPlatform.new()
		var travel := Vector3(minf(width * 0.35, 3.2), 0.0, 0.0)
		if index % 10 == 0:
			travel = Vector3(0.0, 1.8, 0.0)
		var top_col: Color = grass.lightened(0.1) if not snowy else Color(0.92, 0.94, 0.98)
		mover.setup(Vector3(x_pos, y_pos - 0.8, 0), travel, 5.5 + rng.randf() * 2.0, rng.randf(), width, 8.0, stone, top_col, index + 11)
		add_child(mover)
		movers.append(mover)
		return mover

	var body := StaticBody3D.new()
	body.position = Vector3(x_pos, y_pos - 0.8, 0)
	var shape := CollisionShape3D.new()
	var collider := BoxShape3D.new()
	collider.size = Vector3(width, 1.6, 8.0)
	shape.shape = collider
	body.add_child(shape)
	var top_colour: Color = grass if not snowy else Color(0.93, 0.95, 0.98)
	if kind == "crumble":
		top_colour = stone.darkened(0.1).lerp(Color(0.55, 0.35, 0.25), 0.4)
	var builder := MeshBuilder.new()
	builder.box(Vector3(width * 0.96, 0.6, 7.9), Looks.vary(stone.darkened(0.05), rng, 0.05), Vector3(0, -0.8, 0))
	builder.box(Vector3(width + 0.3, 0.42, 8.2), Looks.vary(top_colour, rng, 0.05), Vector3(0, 0.62, 0))
	body.add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.2)))
	if kind == "crumble":
		var crack := MeshInstance3D.new()
		var crack_mesh := BoxMesh.new()
		crack_mesh.size = Vector3(width * 0.7, 0.06, 0.2)
		crack.mesh = crack_mesh
		crack.position = Vector3(0, 0.85, 0)
		crack.material_override = Looks.matte(Color(0.15, 0.1, 0.08))
		body.add_child(crack)
	add_child(body)
	return body


func _add_ice(width: float, x_pos: float, y_pos: float) -> void:
	var patch := IcePatch.new()
	patch.setup(width, 6.5, y_pos, int(x_pos * 10.0))
	patch.position = Vector3(x_pos, y_pos + 0.02, 0)
	add_child(patch)
	ice_patches.append(patch)


func _add_checkpoint(x_pos: float, y_pos: float, seed_value: int) -> void:
	var flag := CheckpointFlag.new()
	flag.setup(Config.color("palette.collectible", Color(1.0, 0.55, 0.25)), seed_value)
	flag.position = Vector3(x_pos, y_pos + 0.2, -0.4)
	add_child(flag)
	flags.append(flag)


func _build_backdrop() -> void:
	var haze: Color = Config.color("palette.sky_horizon", Color(0.75, 0.82, 0.9))
	var mountains := MeshBuilder.new()
	for layer in 3:
		var distance: float = 70.0 + layer * 45.0
		var tint: Color = Config.color("palette.sky_top", Color(0.3, 0.45, 0.65)).darkened(0.35 - layer * 0.1).lerp(haze, 0.15 + layer * 0.3)
		for k in 14:
			var height: float = rng.randf_range(24.0, 60.0) * (1.0 + layer * 0.3)
			mountains.cone(rng.randf_range(16.0, 30.0), height, Looks.vary(tint, rng, 0.05), Vector3(k * 36.0 - 40.0 + rng.randf_range(-8.0, 8.0), height * 0.5 - 6.0, -distance), 7)
	add_child(mountains.instance(Looks.toon(Color.WHITE, true, 2, 0.0), false))
	for i in 8:
		var cloud: Node3D = Models.cloud(i + 3)
		cloud.position = Vector3(i * 55.0 - 20.0, rng.randf_range(24.0, 44.0), -rng.randf_range(40.0, 90.0))
		cloud.scale = Vector3.ONE * rng.randf_range(1.2, 2.2)
		add_child(cloud)
		clouds.append(cloud)


func _prop_on(x_pos: float, y_pos: float) -> void:
	var prop: Node3D = world.random_prop()
	prop.position = Vector3(x_pos, y_pos, -2.5)
	add_child(prop)


func _add_collectibles(x_pos: float, y_pos: float, width: float, index: int) -> void:
	if collectibles_total <= 0 or index % 2 == 0:
		return
	var colour: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.2))
	for k in 3:
		var pickup := Pickup.new()
		pickup.setup("score", 1.0, colour)
		pickup.position = Vector3(x_pos - width * 0.25 + k * width * 0.25, y_pos + 0.4, 0)
		add_child(pickup)


func _add_patrol(x_pos: float, y_pos: float, width: float) -> void:
	var enemy: Node3D = Models.character("monster", Config.color("palette.enemy", Color(0.75, 0.25, 0.25)), 20 + patrols.size())
	enemy.scale = Vector3.ONE * 0.75
	enemy.position = Vector3(x_pos, y_pos, 0)
	add_child(enemy)
	patrols.append({"node": enemy, "origin": x_pos, "range": width * 0.35, "phase": rng.randf() * TAU, "alive": true, "base_y": y_pos})


func _add_goal(x_pos: float, y_pos: float) -> void:
	var builder := MeshBuilder.new()
	builder.cylinder(0.09, 0.11, 5.0, Color(0.92, 0.92, 0.95), Vector3(0, 2.5, 0))
	builder.sphere(0.2, Color(1.0, 0.85, 0.3), Vector3(0, 5.1, 0))
	builder.box(Vector3(1.8, 1.1, 0.06), Config.color("palette.collectible", Color(1.0, 0.7, 0.2)), Vector3(1.0, 4.4, 0))
	var flag := Node3D.new()
	flag.position = Vector3(x_pos, y_pos + 0.4, 0)
	flag.add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.5)))
	flag.name = "GoalFlag"
	add_child(flag)
	var beacon := OmniLight3D.new()
	beacon.position = Vector3(x_pos, y_pos + 5.0, 1.5)
	beacon.light_color = Config.color("palette.collectible", Color(1.0, 0.8, 0.3))
	beacon.omni_range = 9.0
	beacon.light_energy = 1.4
	beacon.shadow_enabled = false
	add_child(beacon)


func _build_player() -> void:
	player = CharacterBody3D.new()
	player.add_to_group("player")
	player.collision_layer = 4
	player.collision_mask = 1
	player.axis_lock_linear_z = true
	var shape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.4
	capsule.height = 1.5
	shape.shape = capsule
	shape.position.y = 0.75
	player.add_child(shape)
	model = Models.character("hero", Config.color("palette.player", Color(0.25, 0.6, 0.95)), 9)
	player.add_child(model)
	player.position = checkpoint
	add_child(player)


func _physics_process(delta: float) -> void:
	if Game.over or player == null:
		return
	_update_surface_state()
	_apply_movement(delta)
	_apply_jump(delta)
	player.position.z = 0.0
	player.velocity += carry_velocity
	player.move_and_slide()
	_animate_player(delta)
	invulnerable = maxf(invulnerable - delta, 0.0)
	_update_crumbles(delta)
	_update_progress()
	_update_patrols(delta)
	_check_checkpoints()
	_check_fall()
	_follow_camera(delta)
	_update_objective()
	if player.position.x >= goal_x - 0.5 and player.position.y > float(platforms[platforms.size() - 1]["y"]) - 1.0:
		Game.win()


func _process(delta: float) -> void:
	for cloud in clouds:
		cloud.position.x += delta * 0.8


func _update_surface_state() -> void:
	on_ice = false
	carry_velocity = Vector3.ZERO
	for patch in ice_patches:
		if is_instance_valid(patch) and patch.contains(player.global_position):
			on_ice = true
			break
	if player.is_on_floor():
		for mover in movers:
			if is_instance_valid(mover) and absf(player.global_position.x - mover.global_position.x) < 5.0:
				var top_y: float = mover.global_position.y + 0.85
				if absf(player.global_position.y - top_y) < 1.2:
					carry_velocity = mover.platform_velocity()
					carry_velocity.y = 0.0
					break


func _apply_movement(delta: float) -> void:
	var axis: float = Input.get_axis("move_left", "move_right")
	var target: float = axis * move_speed
	var accel: float = (18.0 if on_ice else 60.0) * delta
	var friction: float = ICE_FRICTION if on_ice else GROUND_FRICTION
	if absf(axis) < 0.05 and player.is_on_floor():
		player.velocity.x = move_toward(player.velocity.x, 0.0, move_speed * friction * delta * 8.0)
	else:
		player.velocity.x = move_toward(player.velocity.x, target, accel)
	if absf(axis) > 0.05:
		model.rotation.y = lerp_angle(model.rotation.y, PI * 0.5 * signf(axis) + PI, 14.0 * delta)


func _apply_jump(delta: float) -> void:
	if player.is_on_floor():
		coyote = 0.12
		air_jumps = Game.perk("double_jump")
	else:
		coyote = maxf(coyote - delta, 0.0)
		player.velocity.y -= GRAVITY * delta
	jump_buffer = maxf(jump_buffer - delta, 0.0)
	if Input.is_action_just_pressed("jump"):
		jump_buffer = 0.12
	if jump_buffer > 0.0 and coyote <= 0.0 and air_jumps > 0:
		air_jumps -= 1
		player.velocity.y = 11.0
		jump_buffer = 0.0
		Fx.burst(self, player.global_position, Color(1, 1, 1), 8, 3.0, 0.3, 1.0, 0.08)
		Sfx.play("jump")
	elif jump_buffer > 0.0 and coyote > 0.0:
		player.velocity.y = 12.5
		jump_buffer = 0.0
		coyote = 0.0
		Fx.dust(self, player.global_position)
		Sfx.play("jump")
	if Input.is_action_just_released("jump") and player.velocity.y > 4.0:
		player.velocity.y *= 0.5


func _animate_player(delta: float) -> void:
	anim_time += delta
	var running: float = clampf(absf(player.velocity.x) / move_speed, 0.0, 1.0)
	if player.is_on_floor():
		Models.animate(model, anim_time, 0.15 + running * 0.9, 12.0)
		if not was_grounded:
			Fx.squash(model, 0.18, 0.2)
			Fx.dust(self, player.global_position)
	else:
		var leg_l: Node = model.get_node_or_null("LegL")
		var leg_r: Node = model.get_node_or_null("LegR")
		if leg_l is Node3D:
			(leg_l as Node3D).rotation.x = -0.6
		if leg_r is Node3D:
			(leg_r as Node3D).rotation.x = 0.5
	was_grounded = player.is_on_floor()


func _update_crumbles(delta: float) -> void:
	for crumble in crumbles:
		var node: Node3D = crumble["node"]
		if not is_instance_valid(node) or bool(crumble["fallen"]):
			continue
		var on_top := player.is_on_floor() and absf(player.position.x - node.position.x) < 4.5 and absf(player.position.y - (node.position.y + 1.6)) < 1.4
		if on_top:
			crumble["active"] = true
		if not bool(crumble["active"]):
			continue
		crumble["timer"] = float(crumble["timer"]) + delta
		node.position.y -= delta * 0.15 * float(crumble["timer"])
		node.rotation.z = sin(float(crumble["timer"]) * 18.0) * 0.04
		if float(crumble["timer"]) > 0.85:
			crumble["fallen"] = true
			Fx.dust(self, node.global_position + Vector3(0, 1.0, 0), Color(0.45, 0.35, 0.28))
			Sfx.play("hit", -10.0)
			node.queue_free()


func _update_progress() -> void:
	for i in range(reached, platforms.size()):
		var platform: Dictionary = platforms[i]
		if player.position.x > float(platform["x"]) - float(platform["width"]) * 0.3 and absf(player.position.y - float(platform["y"])) < 1.2:
			if i + 1 > reached:
				reached = i + 1
				checkpoint = Vector3(float(platform["x"]), float(platform["y"]) + 1.4, 0)
				if collectibles_total == 0:
					Game.add_score(10)


func _check_checkpoints() -> void:
	for flag in flags:
		if not is_instance_valid(flag) or flag.raised:
			continue
		if flag.contains_player(player.global_position):
			flag.raise_flag()
			checkpoint = Vector3(flag.global_position.x, flag.global_position.y + 1.4, 0)
			Game.say("Checkpoint!")


func _update_patrols(delta: float) -> void:
	for patrol in patrols:
		if not patrol["alive"]:
			continue
		var node: Node3D = patrol["node"]
		var previous_x: float = node.position.x
		patrol["phase"] = float(patrol["phase"]) + delta * 1.4
		node.position.x = float(patrol["origin"]) + sin(float(patrol["phase"])) * float(patrol["range"])
		node.rotation.y = PI * 0.5 * signf(node.position.x - previous_x + 0.0001)
		Models.animate(node, anim_time + float(patrol["phase"]), 0.9, 8.0)
		node.position.y = float(patrol["base_y"]) + absf(sin(anim_time * 8.0)) * 0.08
		var offset: Vector3 = player.position + Vector3(0, 0.75, 0) - (node.position + Vector3(0, 0.6, 0))
		if absf(offset.x) < 0.95 and absf(offset.y) < 1.15:
			if player.velocity.y < -1.0 and offset.y > 0.2:
				patrol["alive"] = false
				Fx.burst(self, node.global_position + Vector3(0, 0.7, 0), Config.color("palette.enemy", Color(0.75, 0.25, 0.25)), 16, 5.0, 0.5, 9.0, 0.12)
				node.queue_free()
				player.velocity.y = 10.0
				Game.add_score(5)
				Sfx.play("hit")
			elif invulnerable <= 0.0:
				invulnerable = 1.0
				player.velocity = Vector3(-signf(offset.x) * 8.0, 7.0, 0)
				Game.damage(20.0)
				Sfx.play("hit")


func _check_fall() -> void:
	if player.position.y < KILL_HEIGHT:
		Game.damage(34.0)
		player.position = checkpoint
		player.velocity = Vector3.ZERO
		Sfx.play("lose", -8.0)


func _follow_camera(delta: float) -> void:
	var wanted := Vector3(player.position.x + 2.5, player.position.y + 3.2, 17.0)
	camera.global_position = camera.global_position.lerp(wanted, clampf(5.0 * delta, 0.0, 1.0))
	camera.look_at(Vector3(player.position.x + 2.0, player.position.y + 1.4, 0.0), Vector3.UP)


func _update_objective() -> void:
	var meters := int(maxf(goal_x - player.position.x, 0.0))
	if collectibles_total == 0:
		Game.set_objective("Reach the flag    %d m to go" % meters)
	else:
		Game.set_objective("Reach the flag    %d / %d collected" % [Game.score, collectibles_total])
