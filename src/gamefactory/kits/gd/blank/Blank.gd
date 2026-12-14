extends Node3D
## Toolkit baseline for puzzle / adventure / sim prompts: lit world, roaming player, interactables with a win goal.

var world: World
var hud: TouchHud
var player: CharacterBody3D
var camera: Camera3D
var model: Node3D
var anim_time: float = 0.0
var interactables: Array[Node3D] = []
var collected: int = 0
var target_count: int = 5
var fail_timer: float = 0.0
var time_limit: float = 0.0


func _ready() -> void:
	Game.reset()
	world = World.new()
	add_child(world)
	target_count = maxi(3, int(Config.number("objective.target", 5)))
	time_limit = Config.number("objective.time_limit", 0.0)
	call_deferred("_boot_world")


func _boot_world() -> void:
	if WorldGen.enabled():
		world.build_from_recipe()
	else:
		world.build_environment()
		world.build_ground(80.0, 0.0, 1.6)
		world.build_grass(60.0, 3000)
		world.scatter(int(Config.number("props.count", 40)), 8.0, 70.0)
	_build_player()
	_spawn_interactables()
	camera = Camera3D.new()
	camera.top_level = true
	add_child(camera)
	camera.current = true
	add_child(PostFx.new())
	hud = TouchHud.new()
	add_child(hud)
	Game.hints()
	Game.set_objective(str(Config.value("objective.intro", "Collect the glowing orbs")))


func _build_player() -> void:
	player = CharacterBody3D.new()
	player.add_to_group("player")
	var shape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.4
	capsule.height = 1.7
	shape.shape = capsule
	shape.position.y = 0.85
	player.add_child(shape)
	model = Models.character("hero", Config.color("palette.player", Color(0.25, 0.6, 0.95)), 2)
	player.add_child(model)
	add_child(player)


func _spawn_interactables() -> void:
	var colour: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.2))
	var rng := RandomNumberGenerator.new()
	rng.seed = int(Config.number("seed", 7))
	for i in target_count:
		var orb := Area3D.new()
		orb.monitoring = true
		orb.monitorable = false
		orb.collision_layer = 0
		orb.collision_mask = 4
		var shape := CollisionShape3D.new()
		var sphere := SphereShape3D.new()
		sphere.radius = 1.1
		shape.shape = sphere
		orb.add_child(shape)
		var mesh := MeshInstance3D.new()
		var ball := SphereMesh.new()
		ball.radius = 0.45
		ball.height = 0.9
		mesh.mesh = ball
		mesh.material_override = Looks.emissive(colour, 1.6)
		orb.add_child(mesh)
		var angle: float = TAU * float(i) / float(target_count) + rng.randf() * 0.4
		var radius: float = rng.randf_range(10.0, 28.0)
		orb.position = Vector3(cos(angle) * radius, 1.1, sin(angle) * radius)
		orb.set_meta("index", i)
		add_child(orb)
		interactables.append(orb)


func _physics_process(delta: float) -> void:
	if Game.over or player == null or camera == null:
		return
	var input: Vector2 = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
	player.velocity.x = input.x * 6.0
	player.velocity.z = input.y * 6.0
	if not player.is_on_floor():
		player.velocity.y -= 24.0 * delta
	player.move_and_slide()
	anim_time += delta
	Models.animate(model, anim_time, clampf(input.length(), 0.0, 1.0) * 0.9 + 0.1, 10.0)
	if input.length() > 0.2:
		model.rotation.y = lerp_angle(model.rotation.y, atan2(input.x, input.y), 10.0 * delta)
	camera.global_position = camera.global_position.lerp(player.global_position + Vector3(0, 9, 9), clampf(6.0 * delta, 0.0, 1.0))
	camera.look_at(player.global_position, Vector3.UP)
	_check_pickups()
	if time_limit > 0.0:
		fail_timer += delta
		if fail_timer >= time_limit:
			Game.say("Time's up!")
			Game.lose()
			return
	Game.set_objective("Collect orbs  %d / %d" % [collected, target_count])
	if Input.is_action_just_pressed("fire"):
		Game.say("Find the glowing orbs")


func _check_pickups() -> void:
	for orb in interactables.duplicate():
		if not is_instance_valid(orb):
			continue
		if player.global_position.distance_to(orb.global_position) > 1.6:
			continue
		interactables.erase(orb)
		orb.queue_free()
		collected += 1
		Game.add_score(10)
		Sfx.play("pickup")
		Fx.burst(self, orb.global_position, Config.color("palette.collectible", Color(1, 0.8, 0.2)), 12, 4.0, 0.4, 5.0, 0.1)
		if collected >= target_count:
			Game.win()
