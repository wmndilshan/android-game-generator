class_name Models
extends RefCounted
## Procedural low-poly models with real structure and colour variation. Every builder returns a Node3D sitting on y = 0
## and uses one shared vertex-colour toon material, so a whole object costs one draw call (characters: six).

static func _material() -> ShaderMaterial:
	return Looks.toon(Color.WHITE, true, 3, 0.32)


static func _rng(seed_value: int) -> RandomNumberGenerator:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	return rng


static func _single(builder: MeshBuilder, shadows: bool = true, windy: bool = false) -> Node3D:
	var root := Node3D.new()
	root.add_child(builder.instance(Looks.foliage() if windy else _material(), shadows))
	return root


static func character(kind: String = "hero", main: Color = Color(0.25, 0.55, 0.9), seed_value: int = 1) -> Node3D:
	var rng: RandomNumberGenerator = _rng(seed_value)
	var skin := Color(0.93, 0.74, 0.58)
	var pants := main.darkened(0.45)
	var accent := main.lightened(0.35)
	var arms_forward: bool = false
	var head_scale: float = 1.0
	match kind:
		"zombie":
			skin = Color(0.52, 0.68, 0.45)
			pants = Color(0.25, 0.27, 0.3)
			arms_forward = true
		"robot":
			skin = Color(0.62, 0.66, 0.72)
			pants = Color(0.3, 0.33, 0.38)
		"alien":
			skin = Color(0.45, 0.82, 0.55)
			head_scale = 1.45
		"skeleton":
			skin = Color(0.92, 0.9, 0.82)
			pants = Color(0.8, 0.78, 0.7)
			main = Color(0.85, 0.83, 0.75)
		"monster":
			skin = main.darkened(0.15)
			pants = main.darkened(0.5)
			head_scale = 1.2
	skin = Looks.vary(skin, rng, 0.05)

	var body := MeshBuilder.new()
	body.box(Vector3(0.62, 0.72, 0.36), main, Vector3(0, 1.18, 0))
	body.box(Vector3(0.66, 0.16, 0.4), pants, Vector3(0, 0.84, 0))
	body.sphere(0.25 * head_scale, skin, Vector3(0, 1.72 + 0.04 * head_scale, 0), Vector3(1.0, 1.05, 1.0))
	match kind:
		"hero":
			body.sphere(0.27, accent, Vector3(0, 1.82, 0.0), Vector3(1.0, 0.55, 1.05))
			body.box(Vector3(0.34, 0.1, 0.03), Color(0.1, 0.12, 0.16), Vector3(0, 1.76, -0.225))
			body.box(Vector3(0.4, 0.5, 0.18), main.darkened(0.3), Vector3(0, 1.2, 0.26))
		"zombie":
			body.box(Vector3(0.64, 0.2, 0.38), Color(0.35, 0.18, 0.18), Vector3(0.05, 1.1, 0.0), Vector3(0, 0, 8))
			body.sphere(0.05, Color(0.95, 0.9, 0.5), Vector3(-0.09, 1.76, -0.22))
			body.sphere(0.05, Color(0.95, 0.9, 0.5), Vector3(0.09, 1.76, -0.22))
		"robot":
			body.box(Vector3(0.36, 0.1, 0.05), Color(1.0, 0.35, 0.2), Vector3(0, 1.76, -0.24))
			body.cylinder(0.02, 0.02, 0.35, Color(0.7, 0.7, 0.75), Vector3(0.1, 2.1, 0))
			body.sphere(0.06, Color(1.0, 0.4, 0.2), Vector3(0.1, 2.3, 0))
		"alien":
			body.sphere(0.05, Color(0.05, 0.05, 0.08), Vector3(-0.12, 1.8, -0.3), Vector3(1.6, 1.0, 0.6))
			body.sphere(0.05, Color(0.05, 0.05, 0.08), Vector3(0.12, 1.8, -0.3), Vector3(1.6, 1.0, 0.6))
		"skeleton":
			body.box(Vector3(0.5, 0.06, 0.04), Color(0.2, 0.2, 0.2), Vector3(0, 1.74, -0.24))
			for i in 3:
				body.box(Vector3(0.5, 0.04, 0.3), Color(0.75, 0.73, 0.65), Vector3(0, 1.0 + i * 0.16, 0.0))
		"monster":
			body.cone(0.09, 0.3, Color(0.95, 0.9, 0.8), Vector3(-0.18, 2.0, 0.0))
			body.cone(0.09, 0.3, Color(0.95, 0.9, 0.8), Vector3(0.18, 2.0, 0.0))
			body.sphere(0.05, Color(1.0, 0.8, 0.1), Vector3(-0.1, 1.78, -0.23))
			body.sphere(0.05, Color(1.0, 0.8, 0.1), Vector3(0.1, 1.78, -0.23))

	var root := Node3D.new()
	root.name = "Character"
	root.add_child(body.instance(_material()))
	for side in [-1.0, 1.0]:
		var label: String = "L" if side < 0.0 else "R"
		var leg := Node3D.new()
		leg.name = "Leg" + label
		leg.position = Vector3(0.17 * side, 0.82, 0)
		var leg_mesh := MeshBuilder.new()
		leg_mesh.cylinder(0.11, 0.1, 0.82, pants, Vector3(0, -0.41, 0))
		leg_mesh.box(Vector3(0.2, 0.1, 0.3), pants.darkened(0.3), Vector3(0, -0.8, -0.05))
		leg.add_child(leg_mesh.instance(_material()))
		root.add_child(leg)
		var arm := Node3D.new()
		arm.name = "Arm" + label
		arm.position = Vector3(0.43 * side, 1.46, 0)
		var arm_mesh := MeshBuilder.new()
		arm_mesh.box(Vector3(0.14, 0.6, 0.14), main, Vector3(0, -0.28, 0))
		arm_mesh.sphere(0.09, skin, Vector3(0, -0.62, 0))
		arm.add_child(arm_mesh.instance(_material()))
		if arms_forward:
			arm.rotation.x = -1.35
		root.add_child(arm)
	return root


static func animate(character_node: Node3D, time: float, amount: float = 1.0, speed: float = 9.0) -> void:
	"""Swing limbs for a walk or run cycle; amount 0 settles into a gentle idle."""
	var swing: float = sin(time * speed) * 0.75 * amount
	var arms_forward: bool = (character_node.get_node_or_null("ArmL") as Node3D) != null and absf((character_node.get_node("ArmL") as Node3D).rotation.x) > 1.0
	var legs: Dictionary = {"LegL": swing, "LegR": -swing}
	for limb_name: String in legs.keys():
		var limb := character_node.get_node_or_null(limb_name) as Node3D
		if limb != null:
			limb.rotation.x = float(legs[limb_name])
	if not arms_forward:
		var left := character_node.get_node_or_null("ArmL") as Node3D
		var right := character_node.get_node_or_null("ArmR") as Node3D
		if left != null:
			left.rotation.x = -swing * 0.8 + sin(time * 2.0) * 0.03
		if right != null:
			right.rotation.x = swing * 0.8 - sin(time * 2.0) * 0.03
	character_node.position.y = absf(sin(time * speed)) * 0.06 * amount


static func tree(kind: String = "pine", palette: Dictionary = {}, seed_value: int = 1) -> Node3D:
	var rng: RandomNumberGenerator = _rng(seed_value)
	var leaf: Color = Looks._colour(palette, "foliage", Looks._colour(palette, "ground", Color(0.3, 0.5, 0.28))).darkened(0.05)
	var bark: Color = Looks._colour(palette, "accent", Color(0.45, 0.32, 0.22)).darkened(0.25)
	var builder := MeshBuilder.new()
	var height: float = rng.randf_range(3.6, 5.6)
	match kind:
		"round":
			builder.cylinder(0.16, 0.26, height * 0.55, bark, Vector3(0, height * 0.275, 0))
			for i in 4:
				var offset := Vector3(rng.randf_range(-0.7, 0.7), height * 0.62 + rng.randf_range(-0.2, 0.9), rng.randf_range(-0.7, 0.7))
				builder.sphere(rng.randf_range(0.9, 1.4), Looks.vary(leaf.lightened(0.05), rng, 0.08), offset, Vector3(1, 0.85, 1))
		"oak":
			# Broad canopy for frontier meadows — denser silhouette than pine.
			height = rng.randf_range(4.4, 6.8)
			builder.cylinder(0.22, 0.38, height * 0.55, bark, Vector3(0, height * 0.28, 0))
			for i in 6:
				var offset := Vector3(rng.randf_range(-1.2, 1.2), height * 0.58 + rng.randf_range(-0.3, 1.1), rng.randf_range(-1.2, 1.2))
				builder.sphere(rng.randf_range(1.1, 1.8), Looks.vary(leaf.lerp(Color(0.45, 0.55, 0.22), 0.25), rng, 0.1), offset, Vector3(1.15, 0.78, 1.1))
		"dead":
			builder.cylinder(0.1, 0.28, height, bark.darkened(0.15), Vector3(0, height / 2.0, 0))
			for i in 4:
				var y: float = height * rng.randf_range(0.45, 0.9)
				builder.cylinder(0.03, 0.09, 1.3, bark.darkened(0.1), Vector3(rng.randf_range(-0.4, 0.4), y, 0), Vector3(0, rng.randf() * 360.0, rng.randf_range(35.0, 65.0) * (1 if i % 2 == 0 else -1)))
		"palm":
			builder.cylinder(0.12, 0.2, height, Color(0.55, 0.4, 0.26), Vector3(0, height / 2.0, 0), Vector3(0, 0, rng.randf_range(-6.0, 6.0)))
			for i in 7:
				builder.box(Vector3(0.28, 0.05, 2.0), Looks.vary(Color(0.25, 0.6, 0.3), rng, 0.06), Vector3(0, height, 0) + Vector3(cos(i), 0, sin(i)) * 0.9, Vector3(-18.0, i * 51.0, 0))
		"bush":
			for i in 3:
				builder.sphere(rng.randf_range(0.5, 0.8), Looks.vary(leaf, rng, 0.08), Vector3(rng.randf_range(-0.5, 0.5), 0.45, rng.randf_range(-0.5, 0.5)), Vector3(1, 0.75, 1))
		"cactus":
			builder.cylinder(0.3, 0.34, 2.6, Color(0.3, 0.55, 0.32), Vector3(0, 1.3, 0))
			builder.cylinder(0.16, 0.18, 1.0, Color(0.32, 0.58, 0.34), Vector3(0.55, 1.55, 0))
			builder.cylinder(0.16, 0.18, 0.8, Color(0.32, 0.58, 0.34), Vector3(-0.5, 1.2, 0))
		_:
			builder.cylinder(0.14, 0.24, height * 0.28, bark, Vector3(0, height * 0.14, 0))
			var tiers: int = 4
			for i in tiers:
				var t: float = float(i) / tiers
				var radius: float = lerpf(1.55, 0.55, t)
				builder.cone(radius, height * 0.36, Looks.vary(leaf.lightened(0.04 * i), rng, 0.05), Vector3(0, height * 0.22 + t * height * 0.5, 0), 8)
	return _single(builder, true, true)


static func rock(palette: Dictionary = {}, seed_value: int = 1) -> Node3D:
	var rng: RandomNumberGenerator = _rng(seed_value)
	var base: Color = Looks._colour(palette, "accent", Color(0.5, 0.5, 0.52)).lerp(Color(0.5, 0.5, 0.52), 0.6)
	var builder := MeshBuilder.new()
	for i in 4:
		builder.sphere(rng.randf_range(0.5, 1.0), Looks.vary(base, rng, 0.08), Vector3(rng.randf_range(-0.6, 0.6), rng.randf_range(0.2, 0.5), rng.randf_range(-0.6, 0.6)), Vector3(rng.randf_range(0.9, 1.5), rng.randf_range(0.6, 0.9), rng.randf_range(0.9, 1.4)), 5, 7)
	return _single(builder)


static func crystal(colour: Color = Color(0.4, 0.8, 1.0), seed_value: int = 1) -> Node3D:
	var rng: RandomNumberGenerator = _rng(seed_value)
	var builder := MeshBuilder.new()
	for i in 5:
		var height: float = rng.randf_range(0.8, 2.2)
		builder.cone(rng.randf_range(0.18, 0.34), height, Looks.vary(colour, rng, 0.1), Vector3(rng.randf_range(-0.5, 0.5), height / 2.0, rng.randf_range(-0.5, 0.5)), 5)
	var root := _single(builder)
	return root


static func building(width: float = 6.0, height: float = 12.0, depth: float = 6.0, palette: Dictionary = {}, seed_value: int = 1) -> Node3D:
	var rng: RandomNumberGenerator = _rng(seed_value)
	var wall: Color = Looks.vary(Looks._colour(palette, "accent", Color(0.5, 0.5, 0.55)).lerp(Color(0.35, 0.37, 0.42), 0.7), rng, 0.08)
	var glass: Color = Color(0.95, 0.85, 0.5) if rng.randf() < 0.6 else Color(0.5, 0.75, 0.95)
	var builder := MeshBuilder.new()
	builder.box(Vector3(width, height, depth), wall, Vector3(0, height / 2.0, 0))
	builder.box(Vector3(width * 1.04, 0.5, depth * 1.04), wall.darkened(0.2), Vector3(0, height + 0.25, 0))
	var floors: int = int(height / 2.2)
	var columns: int = maxi(int(width / 1.6), 2)
	for floor_index in range(1, floors):
		for column in columns:
			if rng.randf() < 0.72:
				var x: float = -width / 2.0 + (column + 0.5) * width / columns
				var window_colour: Color = glass.lightened(0.1) if rng.randf() < 0.5 else glass
				builder.box(Vector3(width / columns * 0.5, 0.9, 0.06), window_colour, Vector3(x, floor_index * 2.2, depth / 2.0 + 0.03))
	var root := _single(builder)
	return root


static func lamp(colour: Color = Color(1.0, 0.85, 0.5)) -> Node3D:
	var builder := MeshBuilder.new()
	builder.cylinder(0.07, 0.1, 3.6, Color(0.2, 0.22, 0.26), Vector3(0, 1.8, 0))
	builder.box(Vector3(0.6, 0.08, 0.2), Color(0.2, 0.22, 0.26), Vector3(0.25, 3.6, 0))
	var root := _single(builder)
	var bulb := MeshInstance3D.new()
	var mesh := SphereMesh.new()
	mesh.radius = 0.16
	mesh.height = 0.32
	bulb.mesh = mesh
	bulb.position = Vector3(0.45, 3.5, 0)
	bulb.material_override = Looks.emissive(colour, 2.2)
	root.add_child(bulb)
	return root


static func crate(size: float = 1.0, colour: Color = Color(0.62, 0.45, 0.28)) -> Node3D:
	var builder := MeshBuilder.new()
	builder.box(Vector3(size, size, size), colour, Vector3(0, size / 2.0, 0))
	for corner in [Vector3(1, 0, 1), Vector3(-1, 0, 1), Vector3(1, 0, -1), Vector3(-1, 0, -1)]:
		builder.box(Vector3(size * 0.12, size * 1.02, size * 0.12), colour.darkened(0.3), Vector3(corner.x, 0, corner.z) * size * 0.46 + Vector3(0, size / 2.0, 0))
	builder.box(Vector3(size * 1.02, size * 0.1, size * 1.02), colour.darkened(0.25), Vector3(0, size * 0.5, 0))
	return _single(builder)


static func cloud(seed_value: int = 1) -> Node3D:
	var rng: RandomNumberGenerator = _rng(seed_value)
	var builder := MeshBuilder.new()
	for i in 5:
		builder.sphere(rng.randf_range(1.8, 3.2), Color(0.97, 0.97, 1.0).darkened(rng.randf_range(0.0, 0.08)), Vector3(i * 2.6 - 5.0, rng.randf_range(-0.4, 0.6), rng.randf_range(-1.0, 1.0)), Vector3(1.4, 0.7, 1.0), 5, 8)
	return _single(builder, false)


static func kart(main: Color = Color(0.85, 0.2, 0.2), seed_value: int = 1) -> Node3D:
	var dark := Color(0.12, 0.12, 0.14)
	var body := MeshBuilder.new()
	body.box(Vector3(1.6, 0.34, 3.0), main, Vector3(0, 0.5, 0))
	body.box(Vector3(1.3, 0.28, 1.2), main.lightened(0.08), Vector3(0, 0.62, -1.0), Vector3(-10, 0, 0))
	body.box(Vector3(1.1, 0.42, 1.0), main.darkened(0.25), Vector3(0, 0.82, 0.35))
	body.sphere(0.27, Color(0.95, 0.95, 0.98), Vector3(0, 1.28, 0.42), Vector3(1, 1.05, 1))
	body.box(Vector3(0.4, 0.1, 0.05), Color(0.1, 0.12, 0.16), Vector3(0, 1.3, 0.18))
	body.box(Vector3(1.8, 0.07, 0.5), main.darkened(0.1), Vector3(0, 1.15, 1.45))
	body.box(Vector3(0.08, 0.5, 0.08), dark, Vector3(-0.55, 0.9, 1.45))
	body.box(Vector3(0.08, 0.5, 0.08), dark, Vector3(0.55, 0.9, 1.45))
	body.box(Vector3(0.5, 0.1, 0.05), Color(1.0, 0.9, 0.5), Vector3(0, 0.55, -1.52))
	var root := Node3D.new()
	root.add_child(body.instance(_material()))
	for x in [-0.88, 0.88]:
		for z in [-1.0, 1.0]:
			var wheel := Node3D.new()
			wheel.name = "Wheel"
			wheel.position = Vector3(x, 0.38, z)
			var tyre := MeshBuilder.new()
			tyre.cylinder(0.4, 0.4, 0.34, dark, Vector3.ZERO, Vector3(0, 0, 90))
			tyre.cylinder(0.22, 0.22, 0.36, Color(0.75, 0.77, 0.82), Vector3.ZERO, Vector3(0, 0, 90))
			wheel.add_child(tyre.instance(_material()))
			root.add_child(wheel)
	return root


static func scenery(environment: String, palette: Dictionary, rng: RandomNumberGenerator) -> Node3D:
	"""A fitting random prop for the setting."""
	var seed_value: int = rng.randi()
	var roll: float = rng.randf()
	match environment:
		"desert":
			return tree("cactus", palette, seed_value) if roll < 0.45 else (rock(palette, seed_value) if roll < 0.85 else tree("dead", palette, seed_value))
		"city":
			return building(rng.randf_range(4.0, 8.0), rng.randf_range(8.0, 22.0), rng.randf_range(4.0, 8.0), palette, seed_value) if roll < 0.55 else (lamp() if roll < 0.75 else crate(rng.randf_range(0.9, 1.6)))
		"space":
			return crystal(Color(0.4, 0.85, 1.0), seed_value) if roll < 0.55 else rock(palette, seed_value)
		"dungeon":
			return crate(rng.randf_range(0.9, 1.4)) if roll < 0.35 else rock(palette, seed_value)
		"island":
			return tree("palm", palette, seed_value) if roll < 0.55 else (rock(palette, seed_value) if roll < 0.8 else tree("bush", palette, seed_value))
		"snow":
			return tree("pine", palette, seed_value) if roll < 0.6 else rock(palette, seed_value)
		_:
			if roll < 0.34:
				return tree("oak", palette, seed_value)
			if roll < 0.58:
				return tree("pine", palette, seed_value)
			if roll < 0.74:
				return tree("round", palette, seed_value)
			if roll < 0.86:
				return tree("bush", palette, seed_value)
			if roll < 0.95:
				return rock(palette, seed_value)
			return tree("dead", palette, seed_value)
