extends Node3D
## Endless-runner kit: three lanes, jump/slide/swipe, ramping speed, obstacles and optional collectibles.

const LANE_WIDTH: float = 3.2
const SEGMENT_LENGTH: float = 40.0
const SEGMENTS: int = 7

var world: World
var hud: TouchHud
var rng := RandomNumberGenerator.new()
var player: Node3D
var camera: Camera3D
var lane: int = 0
var velocity_y: float = 0.0
var grounded: bool = true
var sliding: float = 0.0
var speed: float = 14.0
var max_speed: float = 30.0
var distance: float = 0.0
var reported: int = 0
var target_distance: float = 1200.0
var next_obstacle_z: float = -45.0
var next_segment_index: int = SEGMENTS
var segments: Array[Node3D] = []
var obstacles: Array[Node3D] = []
var pickups: Array[Node3D] = []
var shake: float = 0.0
var invulnerable: float = 0.0
var has_collectibles: bool = false
var body_mesh: MeshInstance3D
var model: Node3D
var anim_time: float = 0.0
var dust_timer: float = 0.0
var shield: bool = false
var magnet_timer: float = 0.0
var road_material: Material
var powerups: Array[Node3D] = []


func _ready() -> void:
	rng.seed = int(Config.number("seed", 7))
	Game.reset()
	target_distance = Config.number("objective.target", 1200.0)
	has_collectibles = typeof(Config.value("collectibles", null)) == TYPE_DICTIONARY
	world = World.new()
	add_child(world)
	world.build_environment()
	road_material = Looks.surface("road", 2.5, Color(0.2, 0.2, 0.24))
	for i in SEGMENTS:
		_make_segment(i)
	_build_player()
	camera = Camera3D.new()
	camera.fov = 68.0
	camera.top_level = true
	add_child(camera)
	camera.current = true
	add_child(PostFx.new())
	hud = TouchHud.new()
	add_child(hud)
	hud.swipe.connect(_on_swipe)
	shield = Game.perk("shield") > 0
	if Game.perk("magnet") > 0:
		magnet_timer = 8.0
	Game.hints()
	Game.say(str(Config.value("objective.intro", "Run!")))


func _make_segment(index: int) -> void:
	var segment := Node3D.new()
	segment.position.z = -index * SEGMENT_LENGTH
	var road := MeshInstance3D.new()
	var road_mesh := BoxMesh.new()
	road_mesh.size = Vector3(LANE_WIDTH * 3.0 + 1.2, 0.4, SEGMENT_LENGTH)
	road.mesh = road_mesh
	road.position = Vector3(0, -0.2, -SEGMENT_LENGTH / 2.0)
	road.material_override = road_material
	road.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	segment.add_child(road)
	var verge := MeshInstance3D.new()
	var verge_mesh := BoxMesh.new()
	verge_mesh.size = Vector3(160.0, 0.3, SEGMENT_LENGTH)
	verge.mesh = verge_mesh
	verge.position = Vector3(0, -0.5, -SEGMENT_LENGTH / 2.0)
	verge.material_override = world.ground_material(SEGMENT_LENGTH / 6.0)
	verge.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	segment.add_child(verge)
	var edge_colour: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.2))
	for side_value in [-1.0, 1.0]:
		var edge := MeshInstance3D.new()
		var edge_mesh := BoxMesh.new()
		edge_mesh.size = Vector3(0.35, 0.12, SEGMENT_LENGTH)
		edge.mesh = edge_mesh
		edge.position = Vector3(side_value * (LANE_WIDTH * 1.5 + 0.55), 0.04, -SEGMENT_LENGTH / 2.0)
		edge.material_override = Looks.emissive(edge_colour, 1.2) if str(Config.value("look.preset", "")) in ["neon", "night"] else Looks.matte(edge_colour)
		segment.add_child(edge)
	for lane_line in [-1, 1]:
		for dash_index in 8:
			var dash := MeshInstance3D.new()
			var dash_mesh := BoxMesh.new()
			dash_mesh.size = Vector3(0.14, 0.02, SEGMENT_LENGTH / 16.0)
			dash.mesh = dash_mesh
			dash.position = Vector3(lane_line * LANE_WIDTH * 0.5, 0.01, -SEGMENT_LENGTH / 8.0 * (dash_index + 0.5))
			dash.material_override = Looks.matte(Color(1, 1, 1, 0.6))
			dash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			segment.add_child(dash)
	var palette: Variant = Config.value("palette", {})
	var environment: String = str(Config.value("environment", "forest"))
	for i in 7:
		var prop: Node3D = world.random_prop() if rng.randf() < 0.4 else Models.scenery(environment, palette if typeof(palette) == TYPE_DICTIONARY else {}, rng)
		var side: float = -1.0 if i % 2 == 0 else 1.0
		prop.position = Vector3(side * rng.randf_range(8.5, 30.0), 0.0, -rng.randf() * SEGMENT_LENGTH)
		prop.rotation.y = rng.randf() * TAU
		segment.add_child(prop)
	add_child(segment)
	segments.append(segment)


func _build_player() -> void:
	player = Node3D.new()
	player.add_to_group("player")
	model = Models.character("hero", Config.color("palette.player", Color(0.25, 0.6, 0.95)), 5)
	model.rotation.y = PI
	body_mesh = model.get_child(0) as MeshInstance3D
	player.add_child(model)
	add_child(player)


func _on_swipe(direction: Vector2) -> void:
	if absf(direction.x) > absf(direction.y):
		_change_lane(1 if direction.x > 0.0 else -1)
	elif direction.y < 0.0:
		_jump()
	else:
		_slide()


func _change_lane(step: int) -> void:
	var wanted: int = clampi(lane + step, -1, 1)
	if wanted != lane:
		lane = wanted
		Sfx.play("jump", -10.0)


func _jump() -> void:
	if grounded and sliding <= 0.0:
		velocity_y = 9.5
		grounded = false
		Sfx.play("jump")


func _slide() -> void:
	if grounded:
		sliding = 0.7
	else:
		velocity_y = -14.0


func _physics_process(delta: float) -> void:
	if Game.over:
		return
	if Input.is_action_just_pressed("move_left"):
		_change_lane(-1)
	if Input.is_action_just_pressed("move_right"):
		_change_lane(1)
	if Input.is_action_just_pressed("jump"):
		_jump()
	if Input.is_action_just_pressed("slide"):
		_slide()
	speed = minf(speed + delta * 0.38, max_speed)
	player.position.z -= speed * delta
	distance = -player.position.z
	player.position.x = lerpf(player.position.x, lane * LANE_WIDTH, clampf(14.0 * delta, 0.0, 1.0))
	_update_vertical(delta)
	_update_world()
	_check_collisions(delta)
	_follow_camera(delta)
	var whole: int = int(distance)
	if whole > reported:
		Game.add_score(whole - reported)
		reported = whole
	Game.set_objective("Reach %d m" % int(target_distance))
	if distance >= target_distance:
		Game.win()


func _update_vertical(delta: float) -> void:
	sliding = maxf(sliding - delta, 0.0)
	if not grounded:
		velocity_y -= 26.0 * delta
		player.position.y += velocity_y * delta
		if player.position.y <= 0.0:
			player.position.y = 0.0
			velocity_y = 0.0
			grounded = true
	anim_time += delta
	model.scale = Vector3(1.0, 0.55 if sliding > 0.0 else 1.0, 1.0)
	if grounded:
		Models.animate(model, anim_time, 1.0, 10.0 + speed * 0.25)
		dust_timer -= delta
		if dust_timer <= 0.0:
			dust_timer = 0.14
			Fx.dust(self, player.global_position + Vector3(0, 0, 0.4), Color(0.7, 0.68, 0.62))
	else:
		(model.get_node("LegL") as Node3D).rotation.x = -0.5
		(model.get_node("LegR") as Node3D).rotation.x = 0.7


func _update_world() -> void:
	while player.position.z < segments[0].position.z - SEGMENT_LENGTH * 1.5:
		var old: Node3D = segments.pop_front()
		old.position.z = -next_segment_index * SEGMENT_LENGTH
		segments.append(old)
		next_segment_index += 1
	while next_obstacle_z > player.position.z - 130.0:
		_spawn_pattern(next_obstacle_z)
		var gap: float = lerpf(26.0, 15.0, clampf((speed - 14.0) / (max_speed - 14.0), 0.0, 1.0))
		next_obstacle_z -= gap + rng.randf_range(0.0, 8.0)
	for list in [obstacles, pickups, powerups]:
		for item: Node3D in list.duplicate():
			if item.position.z > player.position.z + 12.0:
				list.erase(item)
				item.queue_free()


func _spawn_pattern(z: float) -> void:
	var colour: Color = Config.color("palette.enemy", Color(0.8, 0.25, 0.25))
	var blocked: int = rng.randi_range(-1, 1)
	var kind: String = ["low", "high", "block"][rng.randi() % 3]
	var obstacle := Node3D.new()
	obstacle.position = Vector3(blocked * LANE_WIDTH, 0.0, z)
	obstacle.set_meta("kind", kind)
	obstacle.set_meta("lane", blocked)
	var stripe_a: Color = colour
	var stripe_b := Color(0.97, 0.97, 0.97)
	var builder := MeshBuilder.new()
	match kind:
		"low":
			for post_x in [-1.25, 1.25]:
				builder.box(Vector3(0.18, 0.75, 0.18), Color(0.25, 0.27, 0.3), Vector3(post_x, 0.375, 0))
			for i in 6:
				builder.box(Vector3(0.46, 0.3, 0.2), stripe_a if i % 2 == 0 else stripe_b, Vector3(-1.15 + i * 0.46, 0.62, 0))
		"high":
			for post_x in [-1.35, 1.35]:
				builder.box(Vector3(0.22, 2.1, 0.22), Color(0.25, 0.27, 0.3), Vector3(post_x, 1.05, 0))
			for i in 6:
				builder.box(Vector3(0.5, 0.45, 0.3), stripe_a.lightened(0.1) if i % 2 == 0 else stripe_b, Vector3(-1.25 + i * 0.5, 1.75, 0))
		_:
			for level in 3:
				builder.box(Vector3(2.4 - level * 0.15, 0.82, 1.5), colour.darkened(0.1 * level), Vector3(0, 0.41 + level * 0.82, 0))
			builder.box(Vector3(2.5, 0.12, 1.6), stripe_b, Vector3(0, 2.46, 0))
	obstacle.add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.25)))
	add_child(obstacle)
	obstacles.append(obstacle)
	if has_collectibles:
		var free_lane: int = (blocked + 1 + rng.randi() % 2) % 3 - 1
		for i in 5:
			var gem := MeshInstance3D.new()
			var gem_mesh := SphereMesh.new()
			gem_mesh.radius = 0.32
			gem_mesh.height = 0.64
			gem.mesh = gem_mesh
			gem.material_override = Looks.emissive(Config.color("palette.collectible", Color(1, 0.8, 0.2)), 1.4)
			gem.position = Vector3(free_lane * LANE_WIDTH, 1.0, z + 8.0 - i * 3.0)
			gem.set_meta("lane", free_lane)
			add_child(gem)
			pickups.append(gem)
	if rng.randf() < 0.28:
		_spawn_powerup(z - 6.0, (blocked + 1) % 3 - 1)


func _spawn_powerup(z: float, free_lane: int) -> void:
	var kind: String = "magnet" if rng.randf() < 0.55 else "shield"
	var power := MeshInstance3D.new()
	if kind == "magnet":
		var torus := TorusMesh.new()
		torus.inner_radius = 0.18
		torus.outer_radius = 0.42
		power.mesh = torus
	else:
		var ball := SphereMesh.new()
		ball.radius = 0.4
		ball.height = 0.8
		power.mesh = ball
	power.material_override = Looks.emissive(Color(0.35, 0.85, 1.0) if kind == "magnet" else Color(0.45, 0.75, 1.0), 1.8)
	power.position = Vector3(free_lane * LANE_WIDTH, 1.2, z)
	power.set_meta("lane", free_lane)
	power.set_meta("kind", kind)
	add_child(power)
	powerups.append(power)


func _check_collisions(delta: float) -> void:
	invulnerable = maxf(invulnerable - delta, 0.0)
	magnet_timer = maxf(magnet_timer - delta, 0.0)
	for obstacle in obstacles:
		if absf(obstacle.position.z - player.position.z) > 1.1 or int(obstacle.get_meta("lane")) != lane:
			continue
		var kind: String = str(obstacle.get_meta("kind"))
		var cleared: bool = (kind == "low" and player.position.y > 0.8) or (kind == "high" and sliding > 0.0)
		if not cleared and invulnerable <= 0.0 and shield:
			shield = false
			invulnerable = 0.8
			Fx.burst(self, player.global_position + Vector3(0, 1.0, 0), Color(0.5, 0.8, 1.0), 20, 6.0, 0.5, 6.0, 0.12)
			Game.say("Shield broken!")
			Sfx.play("hit", -4.0)
		elif not cleared and invulnerable <= 0.0:
			invulnerable = 0.8
			shake = 0.35
			speed = maxf(speed * 0.7, 12.0)
			Game.damage(34.0)
			Sfx.play("hit")
			Fx.burst(self, player.global_position + Vector3(0, 1.0, 0), Color(1.0, 0.45, 0.3), 18, 6.0, 0.5, 10.0, 0.12)
	for gem in pickups.duplicate():
		gem.rotation.y += delta * 4.0
		var pull: bool = magnet_timer > 0.0 and absf(gem.position.z - player.position.z) < 8.0
		if pull:
			gem.position.x = lerpf(gem.position.x, player.position.x, clampf(8.0 * delta, 0.0, 1.0))
			gem.position.z = lerpf(gem.position.z, player.position.z, clampf(6.0 * delta, 0.0, 1.0))
		var same_lane: bool = int(gem.get_meta("lane")) == lane or pull
		if absf(gem.position.z - player.position.z) < 1.2 and same_lane:
			pickups.erase(gem)
			gem.queue_free()
			Game.add_score(25)
			Sfx.play("pickup", -6.0)
			Fx.burst(self, gem.global_position, Config.color("palette.collectible", Color(1, 0.8, 0.2)), 10, 4.0, 0.4, 4.0, 0.08)
	for power in powerups.duplicate():
		power.rotation.y += delta * 3.0
		if absf(power.position.z - player.position.z) < 1.2 and int(power.get_meta("lane")) == lane:
			powerups.erase(power)
			var kind: String = str(power.get_meta("kind"))
			power.queue_free()
			if kind == "magnet":
				magnet_timer = 7.0
				Game.say("Magnet!")
			else:
				shield = true
				Game.say("Shield!")
			Sfx.play("pickup")
			Fx.burst(self, player.global_position + Vector3(0, 1.0, 0), Color(0.4, 0.85, 1.0), 14, 4.0, 0.4, 3.0, 0.1)


func _follow_camera(delta: float) -> void:
	shake = maxf(shake - delta, 0.0)
	var jitter := Vector3(rng.randf_range(-1, 1), rng.randf_range(-1, 1), 0) * shake * 0.4
	var wanted: Vector3 = Vector3(player.position.x * 0.6, 4.6 + player.position.y * 0.4, player.position.z + 8.5) + jitter
	camera.fov = 62.0 + 16.0 * clampf((speed - 14.0) / (max_speed - 14.0), 0.0, 1.0)
	camera.global_position = camera.global_position.lerp(wanted, clampf(10.0 * delta, 0.0, 1.0))
	camera.look_at(Vector3(player.position.x * 0.6, 1.2, player.position.z - 10.0), Vector3.UP)
