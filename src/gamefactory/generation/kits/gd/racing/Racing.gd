extends Node3D
## Arcade racing kit: a procedural looped track, AI opponents, laps and positions. Driven by game_config.json.

const WAYPOINTS: int = 56
const ROAD_HALF_WIDTH: float = 9.0

var world: World
var hud: TouchHud
var rng := RandomNumberGenerator.new()
var waypoints: Array[Vector3] = []
var karts: Array[Kart] = []
var player_kart: Kart
var camera: Camera3D
var lap_target: int = 3
var started: bool = false
var countdown: float = 3.5
var finish_announced: bool = false
var dust_timer: float = 0.0
var race_time: float = 0.0
var boost_pads: Array[Node3D] = []
var boost_cooldown: float = 0.0


func _ready() -> void:
	rng.seed = int(Config.number("seed", 7))
	Game.reset()
	lap_target = int(Config.number("objective.target", 3))
	world = World.new()
	add_child(world)
	world.build_environment()
	# Keep the racing bowl mostly flat so the procedural track stays readable.
	world.build_ground(260.0, 0.0, 0.0)
	if bool(Config.value("world_gen.water_plane", false)):
		world.build_water(-0.6, 500.0)
	_build_track()
	world.scatter(int(Config.number("props.count", 40)) + 30, 105.0, 200.0)
	_build_karts()
	camera = Camera3D.new()
	camera.fov = 72.0
	camera.top_level = true
	add_child(camera)
	camera.current = true
	add_child(PostFx.new())
	hud = TouchHud.new()
	add_child(hud)
	Game.hints()
	Game.set_objective("Get ready…")


func _build_track() -> void:
	var rx: float = rng.randf_range(80.0, 96.0)
	var rz: float = rng.randf_range(48.0, 60.0)
	var wobble: float = rng.randf_range(0.0, TAU)
	for i in WAYPOINTS:
		var t: float = float(i) / WAYPOINTS * TAU
		var radius_scale: float = 1.0 + 0.16 * sin(t * 3.0 + wobble) + 0.08 * sin(t * 5.0)
		waypoints.append(Vector3(cos(t) * rx, 0.0, sin(t) * rz) * radius_scale)
	var asphalt: Material = Looks.surface("road", 3.0, Color(0.17, 0.18, 0.2))
	var kerb_red := Looks.matte(Color(0.85, 0.15, 0.15))
	var kerb_white := Looks.matte(Color(0.95, 0.95, 0.95))
	var line_material := Looks.matte(Color(0.95, 0.95, 0.9))
	var palette: Variant = Config.value("palette", {})
	var environment: String = str(Config.value("environment", "forest"))
	for i in WAYPOINTS:
		var a: Vector3 = waypoints[i]
		var b: Vector3 = waypoints[(i + 1) % WAYPOINTS]
		var middle: Vector3 = (a + b) / 2.0
		var length: float = a.distance_to(b) + 1.2
		var segment := MeshInstance3D.new()
		var mesh := BoxMesh.new()
		mesh.size = Vector3(ROAD_HALF_WIDTH * 2.0, 0.06, length)
		segment.mesh = mesh
		segment.material_override = asphalt
		segment.position = middle + Vector3(0, 0.03, 0)
		segment.rotation.y = atan2(-(b - a).x, -(b - a).z)
		segment.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(segment)
		var side: Vector3 = Vector3(cos(segment.rotation.y), 0.0, -sin(segment.rotation.y))
		if i % 2 == 0:
			var dash := MeshInstance3D.new()
			var dash_mesh := BoxMesh.new()
			dash_mesh.size = Vector3(0.35, 0.02, length * 0.45)
			dash.mesh = dash_mesh
			dash.material_override = line_material
			dash.position = middle + Vector3(0, 0.07, 0)
			dash.rotation.y = segment.rotation.y
			dash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(dash)
		for sign_value in [-1.0, 1.0]:
			var kerb := MeshInstance3D.new()
			var kerb_mesh := BoxMesh.new()
			kerb_mesh.size = Vector3(0.9, 0.18, length * 0.98)
			kerb.mesh = kerb_mesh
			kerb.material_override = kerb_red if i % 2 == 0 else kerb_white
			kerb.position = middle + side * sign_value * (ROAD_HALF_WIDTH + 0.4) + Vector3(0, 0.09, 0)
			kerb.rotation.y = segment.rotation.y
			add_child(kerb)
			if i % 2 == 1 and rng.randf() < 0.8:
				var prop: Node3D = Models.scenery(environment, palette if typeof(palette) == TYPE_DICTIONARY else {}, rng)
				prop.position = middle + side * sign_value * (ROAD_HALF_WIDTH + rng.randf_range(7.0, 26.0))
				prop.rotation.y = rng.randf() * TAU
				prop.scale = Vector3.ONE * rng.randf_range(1.1, 1.7)
				add_child(prop)
		if i % 7 == 3:
			_add_boost_pad(middle, segment.rotation.y)
	_build_start_gate()


func _add_boost_pad(middle: Vector3, yaw: float) -> void:
	var pad := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = Vector3(ROAD_HALF_WIDTH * 1.1, 0.08, 4.2)
	pad.mesh = mesh
	pad.material_override = Looks.emissive(Config.color("palette.collectible", Color(0.3, 0.9, 1.0)), 2.2)
	pad.position = middle + Vector3(0, 0.08, 0)
	pad.rotation.y = yaw
	pad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	pad.set_meta("yaw", yaw)
	add_child(pad)
	boost_pads.append(pad)


func _build_start_gate() -> void:
	var direction: Vector3 = (waypoints[1] - waypoints[0]).normalized()
	var yaw: float = atan2(-direction.x, -direction.z)
	var gate := Node3D.new()
	gate.position = waypoints[0]
	gate.rotation.y = yaw
	var frame := MeshBuilder.new()
	var post := Color(0.9, 0.9, 0.95)
	frame.box(Vector3(0.7, 7.0, 0.7), post, Vector3(-ROAD_HALF_WIDTH - 1.0, 3.5, 0))
	frame.box(Vector3(0.7, 7.0, 0.7), post, Vector3(ROAD_HALF_WIDTH + 1.0, 3.5, 0))
	frame.box(Vector3(ROAD_HALF_WIDTH * 2.0 + 3.0, 1.6, 0.5), Config.color("palette.player", Color(0.2, 0.5, 0.9)), Vector3(0, 6.6, 0))
	for column in 12:
		for row in 2:
			if (column + row) % 2 == 0:
				frame.box(Vector3(1.3, 0.45, 0.55), Color(0.05, 0.05, 0.07), Vector3(-ROAD_HALF_WIDTH - 0.2 + column * 1.55, 5.5 + row * 0.45, 0))
	gate.add_child(frame.instance(Looks.toon(Color.WHITE, true, 3, 0.2)))
	var label := Label3D.new()
	label.text = "START / FINISH"
	label.font_size = 96
	label.pixel_size = 0.014
	label.outline_size = 18
	label.position = Vector3(0, 6.6, 0.4)
	label.no_depth_test = false
	gate.add_child(label)
	var back := label.duplicate() as Label3D
	back.position = Vector3(0, 6.6, -0.4)
	back.rotation.y = PI
	gate.add_child(back)
	add_child(gate)


func _build_karts() -> void:
	var colours: Array[Color] = [Config.color("palette.player", Color(0.2, 0.5, 0.95)), Color(0.9, 0.25, 0.2), Color(0.95, 0.8, 0.2), Color(0.3, 0.8, 0.4)]
	var direction: Vector3 = (waypoints[1] - waypoints[0]).normalized()
	var side: Vector3 = Vector3(direction.z, 0.0, -direction.x)
	var base_speed: float = Config.number("player.speed", 6.0) * 4.2 * (1.0 + 0.06 * Game.perk("top_speed"))
	for i in colours.size():
		var kart := Kart.new()
		kart.tint = colours[i]
		kart.is_player = i == 0
		kart.max_speed = base_speed if i == 0 else base_speed * rng.randf_range(0.86, 0.96)
		if i == 0:
			kart.acceleration *= 1.0 + 0.12 * Game.perk("acceleration")
		var row: int = i / 2
		var column: float = -1.0 if i % 2 == 0 else 1.0
		kart.position = waypoints[0] - direction * (6.0 + row * 7.0) + side * column * 3.4
		kart.heading = atan2(-direction.x, -direction.z)
		kart.rotation.y = kart.heading
		add_child(kart)
		karts.append(kart)
	player_kart = karts[0]
	player_kart.add_to_group("player")


func _physics_process(delta: float) -> void:
	if Game.over:
		return
	if not started:
		countdown -= delta
		Game.set_objective("Starting in %d…" % int(ceilf(maxf(countdown, 0.0))))
		if countdown <= 0.0:
			started = true
			Game.say("GO!")
			Sfx.play("pickup")
		_follow_camera(delta)
		return
	race_time += delta
	boost_cooldown = maxf(boost_cooldown - delta, 0.0)
	_drive_player(delta)
	for kart in karts:
		if not kart.is_player:
			_drive_ai(kart, delta)
		_advance_waypoints(kart)
	_check_boost_pads()
	_follow_camera(delta)
	_update_status()


func _check_boost_pads() -> void:
	for pad in boost_pads:
		if player_kart.position.distance_to(pad.position) > ROAD_HALF_WIDTH * 0.95:
			continue
		if boost_cooldown > 0.0:
			continue
		player_kart.apply_boost(1.5)
		boost_cooldown = 1.8
		Sfx.play("boost", -6.0)
		Fx.sparks(self, player_kart.position + Vector3(0, 0.4, 0))
		Game.say("Boost!")
		break


func _grip(position_value: Vector3) -> float:
	var nearest: float = 1.0e9
	for point in waypoints:
		nearest = minf(nearest, point.distance_to(position_value))
	return 1.0 if nearest < ROAD_HALF_WIDTH * 1.55 else 0.55


func _drive_player(delta: float) -> void:
	var steer: float = Input.get_axis("move_left", "move_right")
	var throttle: float = 1.0 if Input.is_action_pressed("gas") else 0.72
	var grip: float = _grip(player_kart.position)
	player_kart.drive(delta, steer, throttle, Input.is_action_pressed("brake"), grip)
	dust_timer -= delta
	if dust_timer <= 0.0 and player_kart.speed > 6.0:
		dust_timer = 0.09 if grip < 1.0 else 0.35
		Fx.dust(self, player_kart.position - player_kart.forward() * 1.6, Color(0.55, 0.5, 0.4) if grip < 1.0 else Color(0.8, 0.8, 0.82))
	camera.fov = lerpf(camera.fov, 66.0 + 20.0 * clampf(player_kart.speed / player_kart.max_speed, 0.0, 1.0) + (4.0 if Input.is_action_pressed("gas") else 0.0), clampf(4.0 * delta, 0.0, 1.0))


func _drive_ai(kart: Kart, delta: float) -> void:
	var target: Vector3 = waypoints[kart.next_waypoint]
	var to_target: Vector3 = target - kart.position
	var wanted_heading: float = atan2(-to_target.x, -to_target.z)
	var difference: float = wrapf(wanted_heading - kart.heading, -PI, PI)
	var steer: float = clampf(-difference * 2.2, -1.0, 1.0)
	var corner_slow: float = 1.0 - clampf(absf(difference) * 0.5, 0.0, 0.35)
	kart.drive(delta, steer, corner_slow, false, _grip(kart.position))


func _advance_waypoints(kart: Kart) -> void:
	if kart.position.distance_to(waypoints[kart.next_waypoint]) < ROAD_HALF_WIDTH * 1.3:
		kart.visited += 1
		kart.next_waypoint = (kart.next_waypoint + 1) % WAYPOINTS
		if kart.next_waypoint == 1 and kart.visited >= WAYPOINTS - 4:
			kart.laps += 1
			kart.visited = 0
			if kart == player_kart:
				Game.add_score(1)
				Sfx.play("pickup")


func _progress(kart: Kart) -> float:
	var next: Vector3 = waypoints[kart.next_waypoint]
	return kart.laps * 1000.0 + kart.visited * 10.0 - kart.position.distance_to(next) * 0.01


func _rank_of_player() -> int:
	var rank: int = 1
	for kart in karts:
		if kart != player_kart and _progress(kart) > _progress(player_kart):
			rank += 1
	return rank


func _update_status() -> void:
	var rank: int = _rank_of_player()
	var lap_now: int = mini(player_kart.laps + 1, lap_target)
	Game.set_objective("Lap %d / %d    Position %d / %d" % [lap_now, lap_target, rank, karts.size()])
	if player_kart.laps >= lap_target and not finish_announced:
		finish_announced = true
		var best: bool = Save.submit_best("race_time", race_time, true)
		Game.bonus_lines.append("Time %.1fs%s" % [race_time, "  (best!)" if best else "  (best %.1fs)" % Save.best("race_time")])
		if rank <= 2:
			Game.say("Finished P%d!" % rank)
			Game.win()
		else:
			Game.say("Finished P%d" % rank)
			Game.lose()


func _follow_camera(delta: float) -> void:
	var back: Vector3 = -player_kart.forward() * 7.5
	var wanted: Vector3 = player_kart.position + back + Vector3(0, 3.6, 0)
	camera.global_position = camera.global_position.lerp(wanted, clampf(6.0 * delta, 0.0, 1.0))
	camera.look_at(player_kart.position + player_kart.forward() * 6.0 + Vector3(0, 0.8, 0), Vector3.UP)
