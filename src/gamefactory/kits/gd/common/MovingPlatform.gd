class_name MovingPlatform
extends AnimatableBody3D
## Sine-looping AnimatableBody3D that carries the player. Call `platform_velocity()` for carry.

var origin: Vector3 = Vector3.ZERO
var travel: Vector3 = Vector3(3.0, 0.0, 0.0)
var period: float = 6.0
var phase: float = 0.0
var _last_position: Vector3 = Vector3.ZERO


func setup(
	origin_point: Vector3,
	travel_vector: Vector3,
	loop_period: float,
	start_phase: float,
	width: float,
	depth: float,
	stone: Color,
	snow: Color,
	seed_value: int = 1
) -> void:
	origin = origin_point
	travel = travel_vector
	period = maxf(loop_period, 1.0)
	phase = fposmod(start_phase, 1.0)
	position = origin
	_last_position = origin
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var shape := CollisionShape3D.new()
	var collider := BoxShape3D.new()
	collider.size = Vector3(width, 1.6, depth)
	shape.shape = collider
	shape.position = Vector3(0, -0.8, 0)
	add_child(shape)
	var builder := MeshBuilder.new()
	builder.box(Vector3(width * 0.94, 0.7, depth * 0.94), Looks.vary(stone.darkened(0.08), rng, 0.05), Vector3(0, -0.75, 0))
	builder.box(Vector3(width, 0.34, depth), Looks.vary(snow, rng, 0.04), Vector3(0, -0.17, 0))
	add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.3)))
	var rune := MeshInstance3D.new()
	var rune_mesh := BoxMesh.new()
	rune_mesh.size = Vector3(width * 0.45, 0.05, 0.14)
	rune.mesh = rune_mesh
	rune.material_override = Looks.emissive(Color(1.0, 0.72, 0.42), 1.4)
	rune.position = Vector3(0, 0.02, depth * 0.28)
	rune.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(rune)


func _physics_process(delta: float) -> void:
	_last_position = position
	phase = fposmod(phase + delta / period, 1.0)
	position = origin + travel * sin(phase * TAU)


func platform_velocity() -> Vector3:
	return (position - _last_position) / maxf(get_physics_process_delta_time(), 0.0001)
