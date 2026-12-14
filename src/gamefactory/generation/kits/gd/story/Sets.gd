class_name Sets
extends RefCounted
## Builds the 3D set for a story location: a furnished interior, a street, a park or a rooftop, lit for its time of day.

const PRESET_FOR_TIME: Dictionary = {"day": "daylight", "morning": "daylight", "evening": "sunset", "dusk": "sunset", "night": "night"}


const FURNITURE_HEIGHT := {"sofa": 0.9, "table": 0.75, "lamp": 1.6, "plant": 1.1, "bookshelf": 1.9, "counter": 1.0, "bed": 0.6, "desk": 0.75}


static func build(location: Dictionary, parent: Node3D, rng: RandomNumberGenerator) -> Node3D:
	var root := Node3D.new()
	root.name = "Set_%s" % str(location.get("id", "set"))
	parent.add_child(root)
	var palette: Variant = Config.value("palette", {})
	var palette_dict: Dictionary = palette if typeof(palette) == TYPE_DICTIONARY else {}
	var time: String = str(location.get("time", "day"))
	var preset: String = str(PRESET_FOR_TIME.get(time, "daylight"))
	var environment: Environment = Looks.build_environment(root, palette_dict, preset)
	var weather: String = str(location.get("weather", "clear"))
	_weather(root, environment, weather)
	root.set_meta("wet", weather == "rain" or weather == "storm")
	match str(location.get("kind", "interior")):
		"street":
			_street(root, location, palette_dict, rng, time)
		"nature":
			_nature(root, palette_dict, rng)
		"rooftop":
			_rooftop(root, palette_dict, rng, time)
		_:
			_interior(root, location, palette_dict, rng, time)
	return root


## Rain, storm and fog: denser cool fog, falling rain streaks and (in the street and on roofs) wet, glossy ground.
static func _weather(root: Node3D, environment: Environment, weather: String) -> void:
	if weather == "clear" or environment == null:
		return
	environment.fog_enabled = true
	environment.fog_light_color = Color(0.36, 0.43, 0.52)
	environment.fog_density = {"fog": 0.055, "rain": 0.032, "storm": 0.04}.get(weather, 0.03)
	environment.fog_sky_affect = 0.6
	environment.ambient_light_energy = environment.ambient_light_energy * 0.8
	if weather == "fog":
		return
	var rain := CPUParticles3D.new()
	rain.name = "Rain"
	var heavy: bool = weather == "storm"
	rain.amount = (900 if heavy else 600) if bool(Looks.tier()["shadows"]) else (350 if heavy else 240)
	rain.lifetime = 0.9
	rain.preprocess = 1.0
	rain.local_coords = false
	rain.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	rain.emission_box_extents = Vector3(10.0, 0.1, 4.5)
	rain.position = Vector3(0, 8.0, -3.5)
	rain.direction = Vector3(0.12, -1, 0)
	rain.spread = 2.0
	rain.gravity = Vector3(0, -22.0, 0)
	rain.initial_velocity_min = 10.0
	rain.initial_velocity_max = 13.0
	var drop := BoxMesh.new()
	drop.size = Vector3(0.006, 0.34, 0.006)
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.albedo_color = Color(0.75, 0.82, 0.95, 0.5)
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	drop.material = material
	rain.mesh = drop
	rain.rotation_degrees = Vector3(0, 0, 0)
	root.add_child(rain)


static func _wet(material: Material) -> Material:
	if material is BaseMaterial3D:
		var wet: BaseMaterial3D = material as BaseMaterial3D
		wet.roughness = 0.18
		wet.metallic_specular = 0.9
		wet.albedo_color = wet.albedo_color.darkened(0.25)
	return material


static func _box(root: Node3D, size: Vector3, position: Vector3, material: Material, shadows: bool = true) -> MeshInstance3D:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	mesh.mesh = box
	mesh.position = position
	mesh.material_override = material
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(mesh)
	return mesh


static func _light(root: Node3D, position: Vector3, colour: Color, energy: float, light_range: float) -> void:
	var light := OmniLight3D.new()
	light.position = position
	light.light_color = colour
	light.light_energy = energy
	light.omni_range = light_range
	light.shadow_enabled = false
	root.add_child(light)


static func _interior(root: Node3D, location: Dictionary, palette: Dictionary, rng: RandomNumberGenerator, time: String) -> void:
	var accent: Color = Looks._colour(palette, "accent", Color(0.6, 0.45, 0.3))
	var floor_material: Material = Looks.surface("floor", 2.0, Color(0.55, 0.42, 0.3))
	var wall_material: Material = Looks.surface("wall", 2.5, Color(0.82, 0.8, 0.76))
	_box(root, Vector3(9.4, 0.2, 8.4), Vector3(0, -0.1, -0.2), floor_material, false)
	_box(root, Vector3(9.4, 3.4, 0.2), Vector3(0, 1.6, -4.3), wall_material, false)
	_box(root, Vector3(0.2, 3.4, 8.4), Vector3(-4.7, 1.6, -0.2), wall_material, false)
	_box(root, Vector3(0.2, 3.4, 8.4), Vector3(4.7, 1.6, -0.2), wall_material, false)
	_box(root, Vector3(9.4, 0.2, 8.4), Vector3(0, 3.3, -0.2), Looks.matte(Color(0.93, 0.92, 0.9)), false)
	for side in [-1.0, 1.0]:
		_box(root, Vector3(0.12, 0.25, 8.4), Vector3(side * 4.6, 0.12, -0.2), Looks.matte(Color(0.95, 0.95, 0.93)), false)
	_box(root, Vector3(9.4, 0.25, 0.12), Vector3(0, 0.12, -4.2), Looks.matte(Color(0.95, 0.95, 0.93)), false)
	var sky: Color = Color(1.0, 0.82, 0.6) if time in ["evening", "dusk"] else (Color(0.25, 0.32, 0.55) if time == "night" else Color(0.85, 0.93, 1.0))
	var window := _box(root, Vector3(2.6, 1.7, 0.06), Vector3(2.4, 1.9, -4.17), Looks.emissive(sky, 1.1), false)
	window.name = "Window"
	_box(root, Vector3(2.8, 0.1, 0.1), Vector3(2.4, 1.02, -4.15), Looks.matte(Color(0.92, 0.92, 0.9)), false)
	_box(root, Vector3(0.08, 1.8, 0.1), Vector3(2.4, 1.9, -4.15), Looks.matte(Color(0.92, 0.92, 0.9)), false)
	var warm: Color = Color(1.0, 0.82, 0.58) if time != "day" else Color(1.0, 0.95, 0.86)
	_light(root, Vector3(0, 3.0, -1.0), warm, 1.1 if time != "night" else 0.9, 9.0)
	var beam := SpotLight3D.new()
	beam.position = Vector3(2.4, 2.4, -3.6)
	beam.rotation_degrees = Vector3(-40, 0, 0)
	beam.light_color = sky
	beam.light_energy = 2.2 if time != "night" else 1.0
	beam.spot_range = 8.0
	beam.spot_angle = 60.0
	root.add_child(beam)
	var furniture: Variant = location.get("furniture", [])
	var items: Array = furniture if typeof(furniture) == TYPE_ARRAY else []
	var slot: int = 0
	for item: Variant in items:
		_furnish(root, str(item).to_lower(), slot, accent, rng)
		slot += 1
	if items.is_empty():
		_furnish(root, "sofa", 0, accent, rng)
		_furnish(root, "table", 1, accent, rng)
		_furnish(root, "lamp", 2, accent, rng)
		_furnish(root, "plant", 3, accent, rng)


static func _furnish(root: Node3D, name: String, slot: int, accent: Color, rng: RandomNumberGenerator) -> void:
	var asset_path: Variant = Config.value("furniture." + name, "")
	var spots: Array[Vector3] = [Vector3(-1.4, 0, -3.3), Vector3(0.2, 0, -1.6), Vector3(-3.6, 0, -3.5), Vector3(3.7, 0, -2.2), Vector3(-3.7, 0, -0.8), Vector3(3.5, 0, -3.6), Vector3(1.6, 0, -3.4), Vector3(-2.2, 0, 1.4)]
	var position: Vector3 = spots[slot % spots.size()]
	var node: Node3D = null
	if str(asset_path) != "" and ResourceLoader.exists(str(asset_path)):
		var packed: PackedScene = load(str(asset_path)) as PackedScene
		if packed != null:
			node = packed.instantiate() as Node3D
	if node == null:
		node = _procedural_furniture(name, accent, rng)
	node.position = position
	if position.z < -3.0:
		node.rotation.y = 0.0
	root.add_child(node)
	if str(asset_path) != "" and node.get_child_count() > 0 and name in FURNITURE_HEIGHT:
		_fit(node, float(FURNITURE_HEIGHT[name]))


static func _fit(node: Node3D, target: float) -> void:
	var box: AABB = _bounds(node)
	if box.size.y <= 0.001:
		return
	var factor: float = clampf(target / box.size.y, 0.01, 100.0)
	node.scale = Vector3.ONE * factor
	box = _bounds(node)
	node.position.y -= box.position.y - node.get_parent_node_3d().global_position.y
	var centre: Vector3 = box.position + box.size / 2.0
	node.position.x -= centre.x - node.global_position.x
	node.position.z -= centre.z - node.global_position.z


static func _bounds(node: Node) -> AABB:
	var merged := AABB()
	var first: bool = true
	for mesh in _meshes(node):
		var world_box: AABB = mesh.global_transform * mesh.get_aabb()
		merged = world_box if first else merged.merge(world_box)
		first = false
	return merged


static func _meshes(node: Node) -> Array[MeshInstance3D]:
	var found: Array[MeshInstance3D] = []
	if node is MeshInstance3D:
		found.append(node as MeshInstance3D)
	for child in node.get_children():
		found.append_array(_meshes(child))
	return found


static func _procedural_furniture(name: String, accent: Color, rng: RandomNumberGenerator) -> Node3D:
	var builder := MeshBuilder.new()
	var wood := Color(0.42, 0.3, 0.2)
	var node := Node3D.new()
	if name.contains("sofa") or name.contains("couch"):
		var fabric: Color = accent.darkened(0.15)
		builder.box(Vector3(2.2, 0.45, 0.95), fabric, Vector3(0, 0.3, 0))
		builder.box(Vector3(2.2, 0.6, 0.25), fabric.darkened(0.08), Vector3(0, 0.75, -0.35))
		builder.box(Vector3(0.25, 0.65, 0.95), fabric.darkened(0.12), Vector3(-1.1, 0.5, 0))
		builder.box(Vector3(0.25, 0.65, 0.95), fabric.darkened(0.12), Vector3(1.1, 0.5, 0))
		for k in 2:
			builder.box(Vector3(0.95, 0.18, 0.8), fabric.lightened(0.1), Vector3(-0.5 + k * 1.0, 0.58, 0.05))
	elif name.contains("table") or name.contains("desk"):
		builder.box(Vector3(1.4, 0.07, 0.8), wood.lightened(0.1), Vector3(0, 0.55, 0))
		for x in [-0.6, 0.6]:
			for z in [-0.32, 0.32]:
				builder.box(Vector3(0.07, 0.55, 0.07), wood.darkened(0.2), Vector3(x, 0.27, z))
		if name.contains("desk"):
			builder.box(Vector3(0.6, 0.38, 0.04), Color(0.08, 0.09, 0.11), Vector3(0, 0.88, -0.2))
	elif name.contains("shelf") or name.contains("book"):
		builder.box(Vector3(1.6, 2.3, 0.35), wood, Vector3(0, 1.15, 0))
		for row in 5:
			builder.box(Vector3(1.5, 0.04, 0.37), wood.lightened(0.15), Vector3(0, 0.3 + row * 0.45, 0.01))
			for book in 6:
				builder.box(Vector3(0.12, 0.34, 0.24), Looks.vary(Color(0.6, 0.3, 0.3), rng, 0.2), Vector3(-0.65 + book * 0.2, 0.52 + row * 0.45, 0.05))
	elif name.contains("lamp"):
		return Models.lamp(Color(1.0, 0.85, 0.55))
	elif name.contains("plant"):
		builder.cylinder(0.2, 0.15, 0.4, Color(0.7, 0.45, 0.3), Vector3(0, 0.2, 0))
		for k in 5:
			builder.sphere(rng.randf_range(0.2, 0.34), Looks.vary(Color(0.2, 0.5, 0.25), rng, 0.1), Vector3(rng.randf_range(-0.2, 0.2), 0.7 + k * 0.1, rng.randf_range(-0.2, 0.2)), Vector3(1, 0.8, 1))
	elif name.contains("bar") or name.contains("counter"):
		builder.box(Vector3(3.0, 1.0, 0.7), wood, Vector3(0, 0.5, 0))
		builder.box(Vector3(3.1, 0.07, 0.8), wood.lightened(0.25), Vector3(0, 1.03, 0))
		for k in 3:
			builder.cylinder(0.18, 0.18, 0.06, Color(0.15, 0.15, 0.17), Vector3(-1.0 + k, 0.7, 0.75))
			builder.cylinder(0.04, 0.04, 0.7, Color(0.6, 0.6, 0.65), Vector3(-1.0 + k, 0.35, 0.75))
	elif name.contains("bed"):
		builder.box(Vector3(2.0, 0.4, 1.6), wood, Vector3(0, 0.2, 0))
		builder.box(Vector3(1.9, 0.25, 1.5), Color(0.9, 0.9, 0.95), Vector3(0, 0.5, 0.02))
		builder.box(Vector3(1.9, 0.6, 0.1), wood.darkened(0.1), Vector3(0, 0.6, -0.8))
	else:
		builder.box(Vector3(0.9, 0.9, 0.9), wood, Vector3(0, 0.45, 0))
	node.add_child(builder.instance(Looks.toon(Color.WHITE, true, 3, 0.25)))
	return node


static func _street(root: Node3D, _location: Dictionary, palette: Dictionary, rng: RandomNumberGenerator, time: String) -> void:
	var road: Material = Looks.surface("road", 3.0, Color(0.2, 0.2, 0.23))
	if bool(root.get_meta("wet", false)):
		road = _wet(road)
	_box(root, Vector3(40.0, 0.2, 18.0), Vector3(0, -0.1, -2.0), road, false)
	_box(root, Vector3(40.0, 0.3, 4.0), Vector3(0, 0.0, -6.2), Looks.surface("ground", 2.5, Color(0.5, 0.5, 0.5)), false)
	for i in 8:
		var x: float = -17.0 + i * 5.0
		var building: Node3D = Models.building(rng.randf_range(4.0, 6.0), rng.randf_range(9.0, 18.0), 5.0, palette, rng.randi())
		building.position = Vector3(x, 0.0, -11.5)
		root.add_child(building)
	for i in 5:
		var lamp: Node3D = Models.lamp()
		lamp.position = Vector3(-9.0 + i * 4.5, 0.0, -4.4)
		root.add_child(lamp)
		_light(root, Vector3(-9.0 + i * 4.5 + 0.4, 3.4, -4.4), Color(1.0, 0.85, 0.55), 1.4 if time == "night" else 0.5, 7.0)
	_box(root, Vector3(0.3, 0.02, 12.0), Vector3(2.0, 0.02, 1.5), Looks.matte(Color(0.9, 0.85, 0.5)), false).rotation_degrees.y = 90.0


static func _nature(root: Node3D, palette: Dictionary, rng: RandomNumberGenerator) -> void:
	_box(root, Vector3(70.0, 0.2, 60.0), Vector3(0, -0.1, -15.0), Looks.surface("ground", 3.0, Looks._colour(palette, "ground", Color(0.3, 0.45, 0.25))), false)
	_box(root, Vector3(2.4, 0.04, 40.0), Vector3(0, 0.01, -10.0), Looks.matte(Color(0.62, 0.55, 0.42)), false)
	for i in 36:
		var tree: Node3D = Models.scenery("forest", palette, rng)
		var side: float = -1.0 if i % 2 == 0 else 1.0
		tree.position = Vector3(side * rng.randf_range(5.0, 20.0), 0.0, -rng.randf_range(2.0, 30.0))
		tree.scale = Vector3.ONE * rng.randf_range(1.1, 1.8)
		root.add_child(tree)
	var bench := MeshBuilder.new()
	bench.box(Vector3(1.6, 0.08, 0.5), Color(0.45, 0.32, 0.2), Vector3(0, 0.45, 0))
	bench.box(Vector3(1.6, 0.5, 0.06), Color(0.45, 0.32, 0.2), Vector3(0, 0.75, -0.24))
	for x in [-0.7, 0.7]:
		bench.box(Vector3(0.06, 0.45, 0.45), Color(0.2, 0.2, 0.22), Vector3(x, 0.22, 0))
	var holder := Node3D.new()
	holder.add_child(bench.instance(Looks.toon(Color.WHITE, true, 3, 0.25)))
	holder.position = Vector3(2.2, 0, -3.0)
	holder.rotation.y = -0.5
	root.add_child(holder)


static func _rooftop(root: Node3D, palette: Dictionary, rng: RandomNumberGenerator, time: String) -> void:
	var deck: Material = Looks.surface("floor", 2.0, Color(0.4, 0.4, 0.42))
	if bool(root.get_meta("wet", false)):
		deck = _wet(deck)
	_box(root, Vector3(14.0, 0.3, 10.0), Vector3(0, -0.15, -2.0), deck, false)
	for side in [-1.0, 1.0]:
		_box(root, Vector3(0.3, 1.0, 10.0), Vector3(side * 7.0, 0.5, -2.0), Looks.matte(Color(0.35, 0.35, 0.38)), false)
	_box(root, Vector3(14.3, 1.0, 0.3), Vector3(0, 0.5, -7.0), Looks.matte(Color(0.35, 0.35, 0.38)), false)
	for i in 14:
		var height: float = rng.randf_range(10.0, 36.0)
		var tower: Node3D = Models.building(rng.randf_range(5.0, 9.0), height, 6.0, palette, rng.randi())
		tower.position = Vector3(-34.0 + i * 5.2, -height * 0.35, -26.0 - rng.randf() * 18.0)
		root.add_child(tower)
	for i in 9:
		var bulb := MeshInstance3D.new()
		var mesh := SphereMesh.new()
		mesh.radius = 0.1
		mesh.height = 0.2
		bulb.mesh = mesh
		bulb.position = Vector3(-6.0 + i * 1.5, 2.6 - 0.15 * sin(i * 0.9), -6.4)
		bulb.material_override = Looks.emissive(Color(1.0, 0.85, 0.55), 2.5)
		root.add_child(bulb)
	_light(root, Vector3(0, 2.6, -5.0), Color(1.0, 0.8, 0.55), 1.4 if time != "day" else 0.4, 12.0)
