class_name Pickup
extends Area3D
## A collectible: spins and bobs, then scores or heals when the player touches it.

var kind: String = "score"
var value: float = 1.0
var tint: Color = Color(1.0, 0.8, 0.2)
var _age: float = 0.0
var _mesh: MeshInstance3D


func setup(pickup_kind: String, amount: float, colour: Color) -> void:
	kind = pickup_kind
	value = amount
	tint = colour
	collision_layer = 0
	collision_mask = 1 | 4


func _ready() -> void:
	var shape := CollisionShape3D.new()
	var sphere := SphereShape3D.new()
	sphere.radius = 0.9
	shape.shape = sphere
	add_child(shape)
	_mesh = MeshInstance3D.new()
	var mesh: Mesh
	if kind == "heal":
		var box := BoxMesh.new()
		box.size = Vector3(0.5, 0.5, 0.5)
		mesh = box
	else:
		var gem := SphereMesh.new()
		gem.radius = 0.28
		gem.height = 0.56
		mesh = gem
	_mesh.mesh = mesh
	var material := StandardMaterial3D.new()
	material.albedo_color = tint
	material.emission_enabled = true
	material.emission = tint
	material.emission_energy_multiplier = 0.6
	_mesh.material_override = material
	_mesh.position.y = 0.9
	add_child(_mesh)
	body_entered.connect(_on_body)


func _process(delta: float) -> void:
	_age += delta
	_mesh.rotation.y += delta * 2.4
	_mesh.position.y = 0.9 + sin(_age * 3.0) * 0.12


func _on_body(body: Node3D) -> void:
	if not body.is_in_group("player"):
		return
	if kind == "heal":
		Game.heal(value)
		Game.say("+%d health" % int(value))
	else:
		Game.add_score(int(value))
	Sfx.play("pickup")
	queue_free()
