class_name Fx
extends RefCounted
## Cheap game-feel effects: particle bursts, dust, camera shake and FOV kicks. CPU particles keep the compatibility renderer happy.

static func _scaled(count: int) -> int:
	return maxi(int(count * float(Looks.tier()["particles"])), 4)


static func burst(parent: Node, position: Vector3, colour: Color, count: int = 16, speed: float = 5.0, life: float = 0.6, gravity: float = 9.0, size: float = 0.14) -> void:
	var particles := CPUParticles3D.new()
	particles.one_shot = true
	particles.emitting = false
	particles.amount = _scaled(count)
	particles.lifetime = life
	particles.explosiveness = 1.0
	particles.direction = Vector3.UP
	particles.spread = 180.0
	particles.initial_velocity_min = speed * 0.4
	particles.initial_velocity_max = speed
	particles.gravity = Vector3(0, -gravity, 0)
	particles.scale_amount_min = 0.6
	particles.scale_amount_max = 1.2
	var mesh := SphereMesh.new()
	mesh.radius = size
	mesh.height = size * 2.0
	mesh.radial_segments = 6
	mesh.rings = 3
	particles.mesh = mesh
	particles.material_override = Looks.emissive(colour, 1.4)
	particles.top_level = true
	parent.add_child(particles)
	particles.global_position = position
	particles.emitting = true
	var tree: SceneTree = parent.get_tree()
	if tree != null:
		tree.create_timer(life + 0.4).timeout.connect(particles.queue_free)


static func dust(parent: Node, position: Vector3, colour: Color = Color(0.8, 0.75, 0.65)) -> void:
	burst(parent, position + Vector3(0, 0.1, 0), colour.darkened(0.25), 5, 1.4, 0.45, -0.5, 0.1)


static func sparks(parent: Node, position: Vector3) -> void:
	burst(parent, position, Color(1.0, 0.8, 0.3), 10, 6.0, 0.35, 12.0, 0.06)


static func shake(camera: Camera3D, amount: float = 0.25, duration: float = 0.25) -> void:
	if camera == null or not camera.is_inside_tree():
		return
	var tween: Tween = camera.create_tween()
	var steps: int = 6
	for i in steps:
		var falloff: float = 1.0 - float(i) / steps
		tween.tween_property(camera, "h_offset", randf_range(-amount, amount) * falloff, duration / steps)
		tween.parallel().tween_property(camera, "v_offset", randf_range(-amount, amount) * falloff, duration / steps)
	tween.tween_property(camera, "h_offset", 0.0, 0.04)
	tween.parallel().tween_property(camera, "v_offset", 0.0, 0.04)


static func fov_kick(camera: Camera3D, extra: float = 8.0, duration: float = 0.3) -> void:
	if camera == null or not camera.is_inside_tree():
		return
	var base: float = camera.fov
	var tween: Tween = camera.create_tween()
	tween.tween_property(camera, "fov", base + extra, duration * 0.4).set_ease(Tween.EASE_OUT)
	tween.tween_property(camera, "fov", base, duration * 0.6).set_ease(Tween.EASE_IN_OUT)


static func squash(node: Node3D, amount: float = 0.2, duration: float = 0.2) -> void:
	if node == null or not node.is_inside_tree():
		return
	var tween: Tween = node.create_tween()
	tween.tween_property(node, "scale", Vector3(1.0 + amount, 1.0 - amount, 1.0 + amount), duration * 0.35)
	tween.tween_property(node, "scale", Vector3.ONE, duration * 0.65).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)


static func flash_material(material: Material, amount: float = 1.0, duration: float = 0.12) -> void:
	if material is ShaderMaterial:
		(material as ShaderMaterial).set_shader_parameter("flash", amount)
		var tree: SceneTree = Engine.get_main_loop() as SceneTree
		if tree != null:
			tree.create_timer(duration).timeout.connect(func() -> void: (material as ShaderMaterial).set_shader_parameter("flash", 0.0))
