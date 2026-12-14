class_name World
extends Node3D
## Procedural scenery: sky, light, rolling terrain, rivers, layered vegetation and props.
## Parameters come from game_config.world_gen (owned Game Factory recipe).

var rng := RandomNumberGenerator.new()
var hill_height: float = 0.0
var _noise: FastNoiseLite
var _macro: FastNoiseLite
var _warp: FastNoiseLite
var _river: PackedVector2Array = PackedVector2Array()
var _river_width: float = 4.0
var _river_depth: float = 1.2
var _half_size: float = 80.0
var _macro_scale: float = 0.4
var _detail_scale: float = 2.0
var _valley_bias: float = 0.4
var _style: String = "natural"
var _terrain_step: float = 2.4


func _ready() -> void:
	var seed_value: int = int(Config.number("world_gen.seed", Config.number("seed", 7)))
	rng.seed = seed_value
	_noise = FastNoiseLite.new()
	_noise.seed = seed_value
	_noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	_noise.frequency = float(Config.number("world_gen.noise_frequency", 0.014))
	_noise.fractal_type = FastNoiseLite.FRACTAL_FBM
	_noise.fractal_octaves = int(Config.number("world_gen.octaves", 4))
	_macro = FastNoiseLite.new()
	_macro.seed = seed_value + 91
	_macro.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	_macro.frequency = float(Config.number("world_gen.noise_frequency", 0.014)) * float(Config.number("world_gen.macro_scale", 0.4))
	_macro.fractal_octaves = 3
	_warp = FastNoiseLite.new()
	_warp.seed = seed_value + 17
	_warp.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	_warp.frequency = float(Config.number("world_gen.noise_frequency", 0.014)) * 0.55
	_half_size = float(Config.number("world_gen.half_size", 80.0))
	_macro_scale = float(Config.number("world_gen.macro_scale", 0.4))
	_detail_scale = float(Config.number("world_gen.detail_scale", 2.0))
	_valley_bias = float(Config.number("world_gen.valley_bias", 0.4))
	_style = str(Config.value("world_gen.style", "natural"))
	_terrain_step = float(Config.number("world_gen.terrain_step", 2.4))


func build_environment() -> void:
	var palette: Variant = Config.value("palette", {})
	Looks.build_environment(self, palette if typeof(palette) == TYPE_DICTIONARY else {})


func ground_material(_tiles: float = 40.0) -> Material:
	if _style == "cinematic":
		return Looks.terrain(Config.color("palette.ground", Color(0.35, 0.48, 0.28)))
	return Looks.surface("ground", 3.5, Config.color("palette.ground", Color(0.3, 0.45, 0.25)))


func height_at(x: float, z: float) -> float:
	var base: float = 0.0
	if hill_height > 0.0 and _noise != null:
		var flatten: float = clampf(Vector2(x, z).length() / maxf(_half_size * 0.2, 8.0), 0.0, 1.0)
		var wx: float = x + (_warp.get_noise_2d(x, z) if _warp != null else 0.0) * 14.0
		var wz: float = z + (_warp.get_noise_2d(z + 40.0, x - 12.0) if _warp != null else 0.0) * 14.0
		var macro: float = _macro.get_noise_2d(wx, wz) if _macro != null else 0.0
		var detail: float = _noise.get_noise_2d(wx * _detail_scale, wz * _detail_scale)
		var ridged: float = 1.0 - absf(_noise.get_noise_2d(wx * 0.5 + 17.0, wz * 0.5 - 9.0))
		var blended: float = macro * 0.62 + detail * 0.28 + (ridged * 2.0 - 1.0) * 0.1
		# Soft valley bias keeps meadows readable while ridges stay dramatic.
		if _valley_bias > 0.0 and blended < 0.0:
			blended *= 1.0 + _valley_bias
		base = blended * hill_height * flatten * flatten
	if not _river.is_empty():
		var dist: float = WorldGen.distance_to_polyline(Vector2(x, z), _river)
		if dist < _river_width:
			var carve: float = (1.0 - dist / _river_width)
			base -= carve * carve * _river_depth
		elif dist < _river_width * 2.4:
			# Gentle bank shelves.
			var shelf: float = 1.0 - (dist - _river_width) / maxf(_river_width * 1.4, 0.1)
			base -= shelf * shelf * _river_depth * 0.22
	return base


func _slope_proxy(x: float, z: float) -> float:
	var eps: float = 1.2
	var dx: float = height_at(x + eps, z) - height_at(x - eps, z)
	var dz: float = height_at(x, z + eps) - height_at(x, z - eps)
	return clampf(sqrt(dx * dx + dz * dz) / (eps * 2.0), 0.0, 1.0)


func _terrain_colour(x: float, z: float, y: float) -> Color:
	var ground: Color = Config.color("palette.ground", Color(0.35, 0.48, 0.28))
	var foliage: Color = Config.color("palette.foliage", Color(0.3, 0.5, 0.25))
	var mud: Color = Config.color("palette.mud", Color(0.42, 0.32, 0.22))
	var rock: Color = Config.color("palette.rock", Color(0.48, 0.46, 0.42))
	var dry: Color = Config.color("palette.dry_grass", Color(0.62, 0.55, 0.32))
	var colour: Color = ground.lerp(foliage.lightened(0.08), 0.35)
	if _noise != null:
		var patch: float = _noise.get_noise_2d(x * 0.08 + 3.0, z * 0.08 - 5.0)
		colour = colour.lerp(dry, clampf(patch * 0.55 + 0.25, 0.0, 0.55))
		colour = colour.lerp(foliage.darkened(0.08), clampf(-patch * 0.4, 0.0, 0.4))
	var slope: float = _slope_proxy(x, z)
	colour = colour.lerp(rock, clampf(slope * 1.6 - 0.15, 0.0, 0.85))
	if y > hill_height * 0.45:
		colour = colour.lerp(rock.lightened(0.05), clampf((y / maxf(hill_height, 0.1)) - 0.35, 0.0, 0.5))
	if not _river.is_empty():
		var dist: float = WorldGen.distance_to_polyline(Vector2(x, z), _river)
		if dist < _river_width * 2.1:
			var wet: float = 1.0 - dist / (_river_width * 2.1)
			colour = colour.lerp(mud, wet * wet * 0.92)
	return colour


func build_from_recipe() -> void:
	"""One-shot outdoor world from world_gen config (preferred entry for 3D exploration kits)."""
	if str(Config.value("world_gen.mode", "")) == "bake":
		build_from_bake()
		return
	if not WorldGen.enabled():
		build_environment()
		build_ground(_half_size)
		return
	var world: Dictionary = WorldGen.recipe()
	_half_size = float(world.get("half_size", _half_size))
	_style = str(world.get("style", _style))
	_macro_scale = float(world.get("macro_scale", _macro_scale))
	_detail_scale = float(world.get("detail_scale", _detail_scale))
	_valley_bias = float(world.get("valley_bias", _valley_bias))
	_terrain_step = float(world.get("terrain_step", _terrain_step))
	if _noise != null:
		_noise.fractal_octaves = int(world.get("octaves", _noise.fractal_octaves))
		_noise.frequency = float(world.get("noise_frequency", _noise.frequency))
	if _macro != null:
		_macro.frequency = float(world.get("noise_frequency", 0.014)) * float(world.get("macro_scale", 0.4))
	build_environment()
	var hills: float = float(world.get("hills", 0.0))
	_prepare_river(world)
	build_ground(_half_size, 0.0, hills)
	if bool(world.get("water_plane", false)):
		build_water(-0.35, _half_size * 2.2)
	build_river_surface()
	var river_cfg: Variant = world.get("river", {})
	if typeof(river_cfg) == TYPE_DICTIONARY and bool(river_cfg.get("banks", false)):
		_build_river_banks()
	var vegetation: Dictionary = world.get("vegetation", {}) if typeof(world.get("vegetation", {})) == TYPE_DICTIONARY else {}
	var grass_radius: float = float(vegetation.get("clear_radius", 8.0)) + _half_size * 0.72
	build_grass(grass_radius, int(vegetation.get("grass", 2000)), false)
	build_grass(grass_radius * 0.92, int(vegetation.get("tall_grass", 0)), true)
	_scatter_trees(int(vegetation.get("trees", 20)), float(vegetation.get("min_dist", 3.2)), float(vegetation.get("clear_radius", 8.0)), float(vegetation.get("tree_band_inner", 0.22)), float(vegetation.get("tree_band_outer", 0.96)))
	_scatter_bushes(int(vegetation.get("bushes", 0)), float(vegetation.get("clear_radius", 8.0)))
	_scatter_ridge_rocks(int(world.get("ridge_rocks", 0)))
	_scatter_clouds(int(world.get("clouds", 0)))
	var props: Dictionary = world.get("props", {}) if typeof(world.get("props", {})) == TYPE_DICTIONARY else {}
	scatter(
		int(props.get("count", Config.number("props.count", 40))),
		float(props.get("inner", 10.0)),
		float(props.get("outer", _half_size)),
		Vector3.ZERO,
		float(props.get("min_dist", 3.8)),
		float(props.get("clear_radius", 8.0)),
	)
	# Dust GPU particles skipped: unstable on some Vulkan software renderers.


func build_from_bake() -> void:
	"""Load a Python-baked heightfield world (same pipeline as the world viewer)."""
	var bake_path: String = str(Config.value("world_gen.bake_path", "res://world_bake.json"))
	if not FileAccess.file_exists(bake_path):
		push_warning("Bake missing at %s — falling back to procedural world" % bake_path)
		# Clear mode so we don't recurse.
		build_environment()
		build_ground(_half_size, 0.0, float(Config.number("world_gen.hills", 8.0)))
		return
	var file := FileAccess.open(bake_path, FileAccess.READ)
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY:
		return
	var bake: Dictionary = parsed
	_half_size = maxf(float(bake.get("size_x", 160.0)), float(bake.get("size_z", 160.0))) * 0.5
	hill_height = float(bake.get("stats", {}).get("max_h", 12.0)) if typeof(bake.get("stats", {})) == TYPE_DICTIONARY else 12.0
	build_environment()

	var factory := VegetationFactory.new()
	var foliage: Dictionary = bake.get("foliage", {}) if typeof(bake.get("foliage", {})) == TYPE_DICTIONARY else {}
	factory.setup(foliage)
	var objects: Dictionary = bake.get("objects", {}) if typeof(bake.get("objects", {})) == TYPE_DICTIONARY else {}
	var rng := RandomNumberGenerator.new()
	rng.seed = int(bake.get("seed", 1))

	_build_bake_terrain(bake, foliage)
	_build_bake_water(bake)
	_build_bake_vegetation(bake, factory, objects, rng)
	_build_bake_buildings(bake, foliage)


func _read_bake_floats(rel: String) -> PackedFloat32Array:
	var bytes := FileAccess.get_file_as_bytes("res://" + rel)
	var out := PackedFloat32Array()
	out.resize(bytes.size() / 4)
	for i in out.size():
		out[i] = bytes.decode_float(i * 4)
	return out


func _build_bake_terrain(bake: Dictionary, foliage: Dictionary) -> void:
	var res_x: int = int(bake.get("res_x", 64))
	var res_z: int = int(bake.get("res_z", 64))
	var size_x: float = float(bake.get("size_x", 200.0))
	var size_z: float = float(bake.get("size_z", 200.0))
	var heights: PackedFloat32Array = _read_bake_floats(str(bake.get("heights_file", "heights.bin")))
	var colors: PackedFloat32Array = _read_bake_floats(str(bake.get("colors_file", "colors.bin")))
	var w: int = res_x + 1
	var surface := SurfaceTool.new()
	surface.begin(Mesh.PRIMITIVE_TRIANGLES)
	var half_x: float = size_x * 0.5
	var half_z: float = size_z * 0.5
	for iz in res_z:
		for ix in res_x:
			var corners: Array[Vector3] = []
			var cols: Array[Color] = []
			for pair in [[0, 0], [1, 0], [0, 1], [1, 1]]:
				var cx: int = ix + int(pair[0])
				var cz: int = iz + int(pair[1])
				var idx: int = cz * w + cx
				var x: float = -half_x + float(cx) / float(res_x) * size_x
				var z: float = -half_z + float(cz) / float(res_z) * size_z
				var y: float = heights[idx] if idx < heights.size() else 0.0
				corners.append(Vector3(x, y, z))
				var ci: int = idx * 3
				if ci + 2 < colors.size():
					cols.append(Color(colors[ci], colors[ci + 1], colors[ci + 2]))
				else:
					cols.append(Color(0.35, 0.48, 0.25))
			for tri in [[0, 1, 2], [1, 3, 2]]:
				for t in tri:
					surface.set_color(cols[t])
					surface.set_uv(Vector2(corners[t].x, corners[t].z) * 0.06)
					surface.add_vertex(corners[t])
	surface.generate_normals()
	surface.generate_tangents()
	var mesh := MeshInstance3D.new()
	mesh.mesh = surface.commit()
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.roughness = 0.9
	var ground_path: String = str(foliage.get("ground_diffuse", foliage.get("grass_diffuse", "")))
	if ground_path != "" and ResourceLoader.exists(ground_path):
		mat.albedo_texture = load(ground_path)
		mat.uv1_triplanar = true
		mat.uv1_world_triplanar = true
		mat.uv1_scale = Vector3(0.085, 0.085, 0.085)
	mesh.material_override = mat
	add_child(mesh)
	var body := StaticBody3D.new()
	body.collision_layer = 1
	var shape := CollisionShape3D.new()
	shape.shape = mesh.mesh.create_trimesh_shape()
	body.add_child(shape)
	add_child(body)


func _build_bake_water(bake: Dictionary) -> void:
	var level: float = float(bake.get("water_level", 2.0))
	var size_x: float = float(bake.get("size_x", 200.0))
	var size_z: float = float(bake.get("size_z", 200.0))
	var plane := PlaneMesh.new()
	plane.size = Vector2(size_x * 1.05, size_z * 1.05)
	var water := MeshInstance3D.new()
	water.mesh = plane
	water.position.y = level
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.12, 0.34, 0.42, 0.72)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.roughness = 0.05
	mat.metallic = 0.12
	water.material_override = mat
	water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(water)


func _build_bake_vegetation(bake: Dictionary, factory: VegetationFactory, objects: Dictionary, rng: RandomNumberGenerator) -> void:
	var vegetation: Variant = bake.get("vegetation", {})
	if typeof(vegetation) != TYPE_DICTIONARY:
		return
	var grass_items: Variant = bake.get("grass", [])
	if typeof(grass_items) == TYPE_ARRAY and not grass_items.is_empty():
		var gpath := factory.pick_recipe_path(objects, "grass_clump", rng)
		var grecipe := factory.load_recipe(gpath)
		add_child(factory.build_grass_field(grass_items, grecipe, rng, mini(grass_items.size(), 1600)))
	for group in ["trees", "bushes", "rocks"]:
		var items: Variant = vegetation.get(group, [])
		if typeof(items) != TYPE_ARRAY:
			continue
		for item in items:
			if typeof(item) != TYPE_DICTIONARY:
				continue
			var species: String = "oak"
			if group == "bushes":
				species = "bush"
			elif group == "rocks":
				species = "rock"
			else:
				species = str(item.get("kind", "oak"))
			var path := factory.pick_recipe_path(objects, species, rng)
			var recipe := factory.load_recipe(path)
			if recipe.is_empty():
				recipe = {"species": species}
			var node: Node3D = factory.build_from_recipe(recipe)
			node.position = Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0)))
			node.rotation.y = float(item.get("yaw", 0.0))
			node.scale = Vector3.ONE * float(item.get("scale", 1.0))
			add_child(node)


func _build_bake_buildings(bake: Dictionary, foliage: Dictionary = {}) -> void:
	var buildings: Variant = bake.get("buildings", [])
	if typeof(buildings) != TYPE_ARRAY or buildings.is_empty():
		return
	var arch := ArchitectureFactory.new()
	arch.setup(foliage)
	var root := Node3D.new()
	root.name = "Buildings"
	add_child(root)
	for item in buildings:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var recipe: Dictionary = item.get("building", {}) if typeof(item.get("building", {})) == TYPE_DICTIONARY else {}
		if recipe.is_empty():
			continue
		var building: Node3D = arch.build_building(recipe)
		var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
		var half_w: float = float(fp.get("width", 8.0)) * 0.5
		var half_d: float = float(fp.get("depth", 7.0)) * 0.5
		var pivot := Node3D.new()
		pivot.position = Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0)))
		pivot.rotation.y = float(item.get("yaw", 0.0))
		building.position = Vector3(-half_w, 0.0, -half_d)
		pivot.add_child(building)
		root.add_child(pivot)


func _prepare_river(world: Dictionary) -> void:
	_river = PackedVector2Array()
	var river: Variant = world.get("river", {})
	if typeof(river) != TYPE_DICTIONARY or not bool(river.get("enabled", false)):
		return
	_river_width = float(river.get("width", 4.0))
	_river_depth = float(river.get("depth", 1.2))
	_river = WorldGen.river_polyline(rng, _half_size, float(river.get("meander", 0.4)), int(river.get("samples", 28)))


func build_ground(half_size: float, y: float = 0.0, hills: float = 0.0) -> StaticBody3D:
	_half_size = half_size
	hill_height = hills
	if WorldGen.enabled() and _river.is_empty():
		_prepare_river(WorldGen.recipe())
	var body := StaticBody3D.new()
	body.position.y = y
	var mesh := MeshInstance3D.new()
	if hills > 0.0 or not _river.is_empty():
		var terrain: ArrayMesh = _terrain_mesh(half_size)
		mesh.mesh = terrain
		var shape := CollisionShape3D.new()
		shape.shape = terrain.create_trimesh_shape()
		body.add_child(shape)
	else:
		var plane := PlaneMesh.new()
		plane.size = Vector2(half_size * 2.0, half_size * 2.0)
		mesh.mesh = plane
		var shape := CollisionShape3D.new()
		var box := BoxShape3D.new()
		box.size = Vector3(half_size * 2.0, 1.0, half_size * 2.0)
		shape.shape = box
		shape.position.y = -0.5
		body.add_child(shape)
	mesh.material_override = ground_material()
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	body.add_child(mesh)
	add_child(body)
	return body


func _terrain_mesh(half_size: float) -> ArrayMesh:
	var step: float = _terrain_step if _terrain_step > 0.5 else (3.0 if half_size < 120.0 else 4.0)
	# Cap density so trimesh collision + paint stay interactive on weak GPUs.
	step = maxf(step, (half_size * 2.0) / 72.0)
	var count: int = int(ceil(half_size * 2.0 / step))
	count = mini(count, 72)
	var origin: float = -half_size
	var surface := SurfaceTool.new()
	surface.begin(Mesh.PRIMITIVE_TRIANGLES)
	var paint: bool = _style == "cinematic"
	for row in count:
		for column in count:
			var x0: float = origin + column * step
			var z0: float = origin + row * step
			var corners: Array[Vector3] = [
				Vector3(x0, height_at(x0, z0), z0),
				Vector3(x0 + step, height_at(x0 + step, z0), z0),
				Vector3(x0, height_at(x0, z0 + step), z0 + step),
				Vector3(x0 + step, height_at(x0 + step, z0 + step), z0 + step),
			]
			for index in [0, 1, 2, 1, 3, 2]:
				var vertex: Vector3 = corners[index]
				surface.set_uv(Vector2(vertex.x, vertex.z) / 3.5)
				if paint:
					surface.set_color(_terrain_colour(vertex.x, vertex.z, vertex.y))
				surface.add_vertex(vertex)
	surface.generate_normals()
	return surface.commit()


func build_river_surface() -> void:
	if _river.size() < 2:
		return
	var colour := Config.color("palette.sky_horizon", Color(0.45, 0.65, 0.75)).lerp(Color(0.25, 0.45, 0.48), 0.55).darkened(0.08)
	for i in range(1, _river.size()):
		var a: Vector2 = _river[i - 1]
		var b: Vector2 = _river[i]
		var mid: Vector2 = (a + b) * 0.5
		var length: float = a.distance_to(b) + 0.5
		var segment := MeshInstance3D.new()
		var box := BoxMesh.new()
		box.size = Vector3(_river_width * 1.75, 0.1, length)
		segment.mesh = box
		# Prefer simple materials — custom water shaders can crash software Vulkan (llvmpipe).
		segment.material_override = Looks.emissive(colour, 0.28) if str(Config.value("look.preset", "")) in ["night", "neon"] else Looks.matte(colour, 0.28)
		segment.position = Vector3(mid.x, height_at(mid.x, mid.y) + 0.05, mid.y)
		segment.rotation.y = atan2(-(b - a).x, -(b - a).y)
		segment.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(segment)


func _build_river_banks() -> void:
	if _river.size() < 2:
		return
	var mud: Color = Config.color("palette.mud", Color(0.42, 0.32, 0.22))
	for i in range(1, _river.size()):
		if i % 2 == 0:
			continue
		var a: Vector2 = _river[i - 1]
		var b: Vector2 = _river[i]
		var mid: Vector2 = (a + b) * 0.5
		var dir: Vector2 = (b - a).normalized()
		var side := Vector2(-dir.y, dir.x)
		for sign_value in [-1.0, 1.0]:
			var p: Vector2 = mid + side * (_river_width * 1.15) * sign_value
			var sand := MeshInstance3D.new()
			var plane := PlaneMesh.new()
			plane.size = Vector2(_river_width * 0.85, a.distance_to(b) * 0.9)
			sand.mesh = plane
			sand.material_override = Looks.matte(Looks.vary(mud, rng, 0.06), 0.98)
			sand.position = Vector3(p.x, height_at(p.x, p.y) + 0.02, p.y)
			sand.rotation.y = atan2(-dir.x, -dir.y)
			sand.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(sand)


func build_grass(radius: float, amount: int, tall: bool = false) -> void:
	"""Wind-swayed grass tufts in one MultiMesh draw call; density scales with the quality tier."""
	var density: float = float(Looks.tier()["grass"])
	var environment: String = str(Config.value("environment", "forest"))
	if density <= 0.0 or amount <= 0 or environment in ["space", "dungeon", "city", "snow"]:
		return
	var palette: Variant = Config.value("palette", {})
	var pal: Dictionary = palette if typeof(palette) == TYPE_DICTIONARY else {}
	var base: Color = Looks._colour(pal, "foliage", Color(0.3, 0.5, 0.25))
	if environment == "desert" or tall:
		base = Looks._colour(pal, "dry_grass", Color(0.62, 0.55, 0.33)).lerp(base, 0.25 if tall else 0.0)
	var tuft := MeshBuilder.new()
	var blades: int = 7 if tall else 5
	for blade in blades:
		var h: float = rng.randf_range(0.28, 0.55) if tall else rng.randf_range(0.14, 0.32)
		tuft.cone(0.028 if tall else 0.035, h, Looks.vary(base.darkened(0.08 if tall else 0.1), rng, 0.1), Vector3(rng.randf_range(-0.12, 0.12), 0.0, rng.randf_range(-0.12, 0.12)), 4)
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.mesh = tuft.build()
	var clear_radius: float = float(Config.number("world_gen.vegetation.clear_radius", 8.0))
	var spacing: float = 0.7 if tall else 0.5
	var candidates: Array[Vector2] = WorldGen.place_points(rng, int(amount * density), clear_radius * (0.75 if tall else 0.55), radius, spacing, clear_radius * 0.45, 10)
	var points: Array[Vector2] = []
	for p in candidates:
		if not _river.is_empty() and WorldGen.distance_to_polyline(p, _river) < _river_width * 0.95:
			continue
		if tall and _slope_proxy(p.x, p.y) > 0.55:
			continue
		points.append(p)
	if points.is_empty():
		return
	multi.instance_count = points.size()
	for i in points.size():
		var p: Vector2 = points[i]
		var scale: float = rng.randf_range(1.05, 1.85) if tall else rng.randf_range(0.8, 1.5)
		var placement := Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * scale), Vector3(p.x, height_at(p.x, p.y), p.y))
		multi.set_instance_transform(i, placement)
	var instance := MultiMeshInstance3D.new()
	instance.multimesh = multi
	instance.material_override = Looks.foliage()
	instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(instance)


func _scatter_trees(count: int, min_dist: float, clear_radius: float, band_inner: float = 0.22, band_outer: float = 0.96) -> void:
	if count <= 0:
		return
	var environment: String = str(Config.value("environment", "forest"))
	if environment in ["space", "dungeon", "city"]:
		return
	var palette: Variant = Config.value("palette", {})
	var inner: float = _half_size * clampf(band_inner, 0.05, 0.8)
	var outer: float = _half_size * clampf(band_outer, 0.5, 1.1)
	var points: Array[Vector2] = WorldGen.place_points(rng, count, clear_radius, outer, min_dist, clear_radius)
	# Prefer mid/outer ring so the playable meadow stays open (frontier composition).
	var filtered: Array[Vector2] = []
	for p in points:
		var d: float = p.length()
		if d < inner and rng.randf() > 0.22:
			continue
		if not _river.is_empty() and WorldGen.distance_to_polyline(p, _river) < _river_width * 1.15:
			continue
		filtered.append(p)
	for p in filtered:
		var tree: Node3D = Models.scenery(environment, palette if typeof(palette) == TYPE_DICTIONARY else {}, rng)
		tree.position = Vector3(p.x, height_at(p.x, p.y), p.y)
		tree.rotation.y = rng.randf() * TAU
		tree.scale = Vector3.ONE * rng.randf_range(0.95, 1.55)
		add_child(tree)


func _scatter_bushes(count: int, clear_radius: float) -> void:
	if count <= 0:
		return
	var environment: String = str(Config.value("environment", "forest"))
	if environment in ["space", "dungeon", "city"]:
		return
	var palette: Variant = Config.value("palette", {})
	var points: Array[Vector2] = WorldGen.place_points(rng, count, clear_radius * 0.7, _half_size * 0.88, 2.4, clear_radius * 0.6)
	for p in points:
		if not _river.is_empty() and WorldGen.distance_to_polyline(p, _river) < _river_width * 0.9:
			continue
		var bush: Node3D = Models.tree("bush", palette if typeof(palette) == TYPE_DICTIONARY else {}, rng.randi())
		bush.position = Vector3(p.x, height_at(p.x, p.y), p.y)
		bush.rotation.y = rng.randf() * TAU
		bush.scale = Vector3.ONE * rng.randf_range(0.85, 1.35)
		add_child(bush)


func _scatter_ridge_rocks(count: int) -> void:
	if count <= 0:
		return
	var palette: Variant = Config.value("palette", {})
	var tries: int = count * 8
	var placed: int = 0
	while placed < count and tries > 0:
		tries -= 1
		var angle: float = rng.randf() * TAU
		var radius: float = rng.randf_range(_half_size * 0.35, _half_size * 0.92)
		var p := Vector2(cos(angle) * radius, sin(angle) * radius)
		if height_at(p.x, p.y) < hill_height * 0.28 and _slope_proxy(p.x, p.y) < 0.28:
			continue
		if not _river.is_empty() and WorldGen.distance_to_polyline(p, _river) < _river_width * 1.2:
			continue
		var rock: Node3D = Models.rock(palette if typeof(palette) == TYPE_DICTIONARY else {}, rng.randi())
		rock.position = Vector3(p.x, height_at(p.x, p.y), p.y)
		rock.rotation.y = rng.randf() * TAU
		rock.scale = Vector3.ONE * rng.randf_range(0.9, 1.8)
		add_child(rock)
		placed += 1


func _scatter_clouds(count: int) -> void:
	if count <= 0 or Looks.tier().get("particles", 0.0) < 0.5:
		return
	for i in count:
		var cloud: Node3D = Models.cloud(rng.randi())
		var angle: float = rng.randf() * TAU
		var radius: float = rng.randf_range(_half_size * 0.2, _half_size * 1.1)
		cloud.position = Vector3(cos(angle) * radius, rng.randf_range(28.0, 48.0), sin(angle) * radius)
		cloud.scale = Vector3.ONE * rng.randf_range(1.2, 2.4)
		add_child(cloud)


func build_water(level: float = -0.45, half_size: float = 400.0) -> void:
	var env: String = str(Config.value("environment", "forest"))
	var force: bool = bool(Config.value("world_gen.water_plane", false))
	if not force and env not in ["island"]:
		return
	if Looks.tier() == Looks.TIERS["low"] and not force:
		return
	var plane := PlaneMesh.new()
	plane.size = Vector2(half_size * 2.0, half_size * 2.0)
	plane.subdivide_width = 48
	plane.subdivide_depth = 48
	var water := MeshInstance3D.new()
	water.mesh = plane
	var material := ShaderMaterial.new()
	material.shader = load("res://scripts/common/water.gdshader") as Shader
	water.material_override = material
	water.position.y = level
	water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(water)


var _scene_cache: Array[PackedScene] = []
var _scenes_loaded: bool = false


func _scenes() -> Array[PackedScene]:
	if not _scenes_loaded:
		_scenes_loaded = true
		var listed: Variant = Config.value("props.scenes", [])
		if typeof(listed) == TYPE_ARRAY:
			for path: Variant in listed:
				if ResourceLoader.exists(str(path)):
					var scene: PackedScene = load(str(path)) as PackedScene
					if scene != null:
						_scene_cache.append(scene)
	return _scene_cache


func random_prop() -> Node3D:
	return _prop(_scenes())


func scatter(count: int, inner: float, outer: float, centre: Vector3 = Vector3.ZERO, min_dist: float = -1.0, clear_radius: float = -1.0) -> void:
	var scenes: Array[PackedScene] = _scenes()
	if min_dist < 0.0:
		min_dist = float(Config.number("world_gen.props.min_dist", 3.5))
	if clear_radius < 0.0:
		clear_radius = float(Config.number("world_gen.props.clear_radius", 8.0))
	var points: Array[Vector2] = WorldGen.place_points(rng, count, inner, outer, min_dist, clear_radius)
	for p in points:
		if not _river.is_empty() and WorldGen.distance_to_polyline(p, _river) < _river_width * 0.9:
			continue
		var prop: Node3D = _prop(scenes)
		prop.position = centre + Vector3(p.x, height_at(centre.x + p.x, centre.z + p.y), p.y)
		prop.rotation.y = rng.randf() * TAU
		add_child(prop)


func _prop(scenes: Array[PackedScene]) -> Node3D:
	var share: float = float(Config.number("world_gen.props.asset_share", Config.number("props.asset_share", 0.6)))
	if not scenes.is_empty() and rng.randf() < share:
		var instance: Node3D = scenes[rng.randi() % scenes.size()].instantiate() as Node3D
		if instance != null:
			instance.scale = Vector3.ONE * rng.randf_range(0.9, 1.35)
			return instance
	var palette: Variant = Config.value("palette", {})
	return Models.scenery(str(Config.value("environment", "forest")), palette if typeof(palette) == TYPE_DICTIONARY else {}, rng)
