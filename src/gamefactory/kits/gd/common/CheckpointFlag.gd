class_name CheckpointFlag
extends Node3D
## Pole + cloth flag. `raise_flag()` marks the checkpoint with a short tween and chime.

signal activated

var raised: bool = false
var _cloth: Node3D


func setup(colour: Color, seed_value: int = 1) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var wood := Color(0.42, 0.3, 0.22)
	var snow := Color(0.96, 0.94, 0.98)
	var builder := MeshBuilder.new()
	builder.cylinder(0.07, 0.1, 3.2, wood, Vector3(0, 1.6, 0))
	builder.box(Vector3(0.85, 0.14, 0.85), snow, Vector3(0, 0.07, 0))
	add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.35)))
	_cloth = Node3D.new()
	_cloth.position = Vector3(0, 3.05, 0)
	add_child(_cloth)
	var cloth := MeshBuilder.new()
	cloth.box(Vector3(0.05, 0.85, 1.15), colour, Vector3(0, -0.4, 0.6))
	_cloth.add_child(cloth.instance(Looks.toon(Color.WHITE, true, 3, 0.5)))
	_cloth.scale = Vector3(1.0, 0.15, 0.15)
	var lantern := MeshInstance3D.new()
	var sphere := SphereMesh.new()
	sphere.radius = 0.14
	sphere.height = 0.28
	lantern.mesh = sphere
	lantern.position = Vector3(0, 0.5, 0.2)
	lantern.material_override = Looks.emissive(Color(1.0, 0.72, 0.4), 0.7)
	lantern.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(lantern)


func raise_flag() -> void:
	if raised:
		return
	raised = true
	var tween := create_tween()
	tween.tween_property(_cloth, "scale", Vector3.ONE, 0.35).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	Sfx.play("pickup", -6.0)
	activated.emit()


func contains_player(point: Vector3, radius: float = 1.6) -> bool:
	return point.distance_to(global_position) <= radius
