class_name IcePatch
extends Node3D
## Glossy ice footprint. Platformer reads `contains()` to lower ground friction.

var half_width: float = 2.0
var half_depth: float = 3.0


func setup(width: float, depth: float, _top: float = 0.0, seed_value: int = 1) -> void:
	half_width = width * 0.5
	half_depth = depth * 0.5
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var ice := Color(0.74, 0.88, 0.97)
	var builder := MeshBuilder.new()
	builder.box(Vector3(width, 0.1, depth), ice, Vector3(0, 0.05, 0))
	for _i in 3:
		builder.box(
			Vector3(rng.randf_range(0.4, 1.0), 0.08, rng.randf_range(0.4, 1.0)),
			ice.lightened(0.08),
			Vector3(rng.randf_range(-half_width + 0.4, half_width - 0.4), 0.1, rng.randf_range(-half_depth + 0.4, half_depth - 0.4))
		)
	add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.45)))
	var sheen := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(width * 0.92, depth * 0.92)
	sheen.mesh = plane
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.78, 0.92, 1.0, 0.5)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.roughness = 0.08
	mat.metallic = 0.2
	sheen.material_override = mat
	sheen.position.y = 0.11
	sheen.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(sheen)


func contains(point: Vector3) -> bool:
	return absf(point.x - global_position.x) <= half_width and absf(point.z - global_position.z) <= half_depth
