class_name Enemy
extends CharacterBody3D
## Chasing enemies with distinct behaviours: melee, ranged, tank (also used for bosses).

signal died(enemy: Enemy)

var health: float = 30.0
var max_health: float = 30.0
var speed: float = 3.0
var damage: float = 8.0
var attack_range: float = 1.7
var is_boss: bool = false
var size_factor: float = 1.0
var target: Node3D
var tint: Color = Color(0.7, 0.2, 0.2)
var behaviour: String = "melee"
var _attack_timer: float = 0.8
var _flash: float = 0.0
var kind: String = "monster"
var _model: Node3D
var _material: ShaderMaterial
var _time: float = 0.0
var _strafe_sign: float = 1.0


func setup(spec: Dictionary, boss: bool, colour: Color) -> void:
	is_boss = boss
	tint = colour
	kind = _kind_for(str(spec.get("id", "")))
	behaviour = _behaviour_for(str(spec.get("behaviour", "")), str(spec.get("id", "")), boss)
	max_health = float(spec.get("health", 30.0)) * (12.0 if boss else 1.0)
	health = max_health
	speed = float(spec.get("speed", 3.0)) * (0.8 if boss else 1.0)
	damage = float(spec.get("damage", 8.0)) * (2.0 if boss else 1.0)
	match behaviour:
		"tank":
			max_health *= 1.8
			health = max_health
			speed *= 0.65
			damage *= 1.35
			size_factor = 2.6 if boss else 1.35
			attack_range = 2.0
		"ranged":
			speed *= 0.9
			attack_range = 11.0
			size_factor = 2.1 if boss else 0.95
		_:
			attack_range = 1.7
			size_factor = 2.3 if boss else 1.0
	collision_layer = 2
	collision_mask = 1
	_strafe_sign = 1.0 if int(tint.g * 100.0) % 2 == 0 else -1.0


func _behaviour_for(declared: String, identifier: String, boss: bool) -> String:
	var lowered: String = (declared + " " + identifier).to_lower()
	if "tank" in lowered or "brute" in lowered or "ogre" in lowered or "heavy" in lowered:
		return "tank"
	if "ranged" in lowered or "shoot" in lowered or "archer" in lowered or "gun" in lowered or "sniper" in lowered or "drone" in lowered:
		return "ranged"
	if "melee" in lowered or "zombie" in lowered or "chaser" in lowered:
		return "melee"
	if boss:
		return "tank"
	# Stable variety from id hash when behaviour not declared.
	var digest: int = 0
	for i in identifier.length():
		digest = (digest * 31 + identifier.unicode_at(i)) % 97
	return ["melee", "ranged", "tank"][digest % 3]


func _kind_for(identifier: String) -> String:
	var lowered: String = identifier.to_lower()
	for candidate in ["zombie", "robot", "alien", "skeleton", "monster"]:
		if lowered.contains(candidate):
			return candidate
	for hint in ["drone", "android", "mech", "soldier"]:
		if lowered.contains(hint):
			return "robot"
	for hint in ["ghost", "undead", "ghoul", "bandit"]:
		if lowered.contains(hint):
			return "skeleton" if lowered.contains("ghost") else "zombie"
	return "monster"


func _ready() -> void:
	var shape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.45 * size_factor
	capsule.height = 1.8 * size_factor
	shape.shape = capsule
	shape.position.y = 0.9 * size_factor
	add_child(shape)
	_model = Models.character(kind, tint, int(tint.r * 977.0) + int(size_factor * 31.0))
	_model.scale = Vector3.ONE * size_factor
	_material = Looks.unique_toon(Color.WHITE, true)
	for child in _model.get_children():
		_apply_material(child)
	add_child(_model)
	if behaviour == "ranged":
		var marker := MeshInstance3D.new()
		var tip := SphereMesh.new()
		tip.radius = 0.18
		tip.height = 0.36
		marker.mesh = tip
		marker.position = Vector3(0.35, 1.2, -0.4) * size_factor
		marker.material_override = Looks.emissive(tint.lightened(0.3), 1.4)
		_model.add_child(marker)


func _apply_material(node: Node) -> void:
	if node is MeshInstance3D:
		(node as MeshInstance3D).material_override = _material
	for child in node.get_children():
		_apply_material(child)


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y -= 24.0 * delta
	_time += delta
	if _flash > 0.0:
		_flash -= delta
		_material.set_shader_parameter("flash", clampf(_flash / 0.09, 0.0, 1.0) * 0.8)
	var moving: float = clampf(Vector2(velocity.x, velocity.z).length() / maxf(speed, 0.1), 0.0, 1.0)
	Models.animate(_model, _time + float(get_instance_id() % 7), 0.25 + moving * 0.85, 5.0 + speed)
	if target == null or not is_instance_valid(target) or Game.over:
		velocity.x = move_toward(velocity.x, 0.0, 20.0 * delta)
		velocity.z = move_toward(velocity.z, 0.0, 20.0 * delta)
		move_and_slide()
		return
	var to_target: Vector3 = target.global_position - global_position
	to_target.y = 0.0
	var distance: float = to_target.length()
	_attack_timer -= delta
	match behaviour:
		"ranged":
			_act_ranged(delta, to_target, distance)
		"tank":
			_act_tank(delta, to_target, distance)
		_:
			_act_melee(delta, to_target, distance)
	move_and_slide()


func _act_melee(delta: float, to_target: Vector3, distance: float) -> void:
	if distance > attack_range * size_factor:
		var direction: Vector3 = to_target / maxf(distance, 0.001)
		velocity.x = direction.x * speed
		velocity.z = direction.z * speed
		rotation.y = lerp_angle(rotation.y, atan2(-direction.x, -direction.z), 8.0 * delta)
	else:
		velocity.x = 0.0
		velocity.z = 0.0
		if _attack_timer <= 0.0:
			_attack_timer = 1.1
			Game.damage(damage)
			Sfx.play("hit", -6.0)


func _act_ranged(delta: float, to_target: Vector3, distance: float) -> void:
	var preferred: float = 8.5
	var direction: Vector3 = to_target / maxf(distance, 0.001)
	rotation.y = lerp_angle(rotation.y, atan2(-direction.x, -direction.z), 6.0 * delta)
	if distance > preferred + 2.0:
		velocity.x = direction.x * speed
		velocity.z = direction.z * speed
	elif distance < preferred - 2.5:
		velocity.x = -direction.x * speed * 0.85
		velocity.z = -direction.z * speed * 0.85
	else:
		var side := Vector3(-direction.z, 0.0, direction.x) * _strafe_sign
		velocity.x = side.x * speed * 0.55
		velocity.z = side.z * speed * 0.55
	if distance <= attack_range and _attack_timer <= 0.0:
		_attack_timer = 1.35
		Game.damage(damage * 0.85)
		Fx.burst(get_parent(), global_position + Vector3(0, 1.2 * size_factor, 0) + direction * 0.8, tint.lightened(0.25), 8, 5.0, 0.35, 6.0, 0.08)
		Sfx.play("shoot", -8.0)


func _act_tank(delta: float, to_target: Vector3, distance: float) -> void:
	if distance > attack_range * size_factor:
		var direction: Vector3 = to_target / maxf(distance, 0.001)
		velocity.x = direction.x * speed
		velocity.z = direction.z * speed
		rotation.y = lerp_angle(rotation.y, atan2(-direction.x, -direction.z), 5.0 * delta)
	else:
		velocity.x = 0.0
		velocity.z = 0.0
		if _attack_timer <= 0.0:
			_attack_timer = 1.45
			Game.damage(damage)
			Fx.burst(get_parent(), global_position + Vector3(0, 0.4, 0), tint.darkened(0.1), 10, 3.0, 0.4, 4.0, 0.1)
			Sfx.play("hit", -4.0)


func take_damage(amount: float) -> void:
	var mitigated: float = amount * (0.65 if behaviour == "tank" else 1.0)
	health -= mitigated
	_flash = 0.09
	Fx.burst(get_parent(), global_position + Vector3(0, 1.1 * size_factor, 0), tint.lightened(0.2), 7, 3.5, 0.4, 8.0, 0.08)
	if health <= 0.0:
		Fx.burst(get_parent(), global_position + Vector3(0, 1.0 * size_factor, 0), tint, 22, 6.5, 0.7, 9.0, 0.16)
		died.emit(self)
		queue_free()
