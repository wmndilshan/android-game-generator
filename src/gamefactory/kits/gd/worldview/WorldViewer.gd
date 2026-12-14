extends Node3D
## World-only FPS walker over baked terrain + buildings + foliage.

const EYE_HEIGHT := 1.62
# Open-world traversal feel (Unity OW / landscape demo inspired speeds).
const MOVE_SPEED := 6.2
const MOVE_ACCEL := 28.0
const MOVE_DECEL := 34.0
const SPRINT_MULT := 2.35
const JUMP_VELOCITY := 5.8
const GRAVITY := 16.0
const MOUSE_SENS := 0.0027

const STREAM_IN := 28.0
const STREAM_OUT := 40.0
const SPAWN_PER_FRAME := 2
const DESPAWN_PER_FRAME := 4
const MAX_ACTIVE_TREES := 12
const MAX_ACTIVE_PROPS := 10
const GRASS_NEAR_LIMIT := 80

var _bake: Dictionary = {}
var _foliage: Dictionary = {}
var _objects: Dictionary = {}
var _factory: VegetationFactory = VegetationFactory.new()
var _arch: ArchitectureFactory = ArchitectureFactory.new()
var _faces: FaceFactory = FaceFactory.new()
var _rng := RandomNumberGenerator.new()
var _heights: PackedFloat32Array = PackedFloat32Array()
var _player: CharacterBody3D
var _camera: Camera3D
var _yaw: float = 0.0
var _pitch: float = -0.12
var _hud: Label
var _mouse_captured: bool = false
var _fly: bool = false
var _veg_root: Node3D
var _build_root: Node3D
var _catalog: Array = []
var _active: Dictionary = {}
var _active_trees: int = 0
var _active_props: int = 0
var _stream_tick: int = 0
var _fps_acc: float = 0.0
var _fps_frames: int = 0
var _fps_shown: int = 0
var _interact: InteractScaffold


func _ready() -> void:
	_register_bindings()
	_load_bake()
	_factory.setup(_foliage)
	_arch.setup(_foliage)
	var humans: Variant = _bake.get("humans", {})
	_faces.setup(humans if typeof(humans) == TYPE_DICTIONARY else {})
	_build_environment()
	_build_terrain()
	_build_water()
	_build_rivers()
	_build_city_infra()
	_setup_player()
	_build_stream_catalog()
	_spawn_people()
	_rebuild_forest_batches()
	_build_hud()
	_interact = InteractScaffold.new()
	_interact.name = "InteractScaffold"
	add_child(_interact)
	_interact.setup(self, _bake, _player, _hud)
	_capture_mouse(true)
	# Fill the near ring immediately so the first view isn't empty.
	_stream_world(true)


func _register_bindings() -> void:
	var bindings: Dictionary = {
		"move_forward": [KEY_W, KEY_UP],
		"move_back": [KEY_S, KEY_DOWN],
		"move_left": [KEY_A, KEY_LEFT],
		"move_right": [KEY_D, KEY_RIGHT],
		"jump": [KEY_SPACE],
		"sprint": [KEY_SHIFT],
		"toggle_mouse": [KEY_ESCAPE, KEY_TAB],
		"toggle_fly": [KEY_F],
		"recenter": [KEY_R],
		"interact": [KEY_E],
	}
	for action: String in bindings.keys():
		if not InputMap.has_action(action):
			InputMap.add_action(action)
		for code: int in bindings[action]:
			var event := InputEventKey.new()
			event.physical_keycode = code as Key
			var exists := false
			for existing in InputMap.action_get_events(action):
				if existing is InputEventKey and (existing as InputEventKey).physical_keycode == code:
					exists = true
					break
			if not exists:
				InputMap.action_add_event(action, event)


func _load_bake() -> void:
	var path := "res://world_bake.json"
	if not FileAccess.file_exists(path):
		push_error("Missing world_bake.json")
		return
	var file := FileAccess.open(path, FileAccess.READ)
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	_bake = parsed if typeof(parsed) == TYPE_DICTIONARY else {}
	var foliage: Variant = _bake.get("foliage", {})
	_foliage = foliage if typeof(foliage) == TYPE_DICTIONARY else {}
	var objects: Variant = _bake.get("objects", {})
	_objects = objects if typeof(objects) == TYPE_DICTIONARY else {}
	_rng.seed = int(_bake.get("seed", 1))
	_heights = _read_floats(str(_bake.get("heights_file", "heights.bin")))


func _tex(key: String) -> Texture2D:
	var path: String = str(_foliage.get(key, ""))
	if path != "" and ResourceLoader.exists(path):
		return load(path) as Texture2D
	return null


func _build_environment() -> void:
	var lighting: String = str(_bake.get("lighting", "golden_hour"))
	var golden := lighting != "overcast"
	var env := Environment.new()
	var sky := Sky.new()
	var hdri_path: String = str(_foliage.get("hdri", ""))
	if hdri_path != "" and ResourceLoader.exists(hdri_path):
		env.background_mode = Environment.BG_SKY
		var pano := PanoramaSkyMaterial.new()
		pano.panorama = load(hdri_path)
		pano.energy_multiplier = 1.22 if golden else 0.92
		sky.sky_material = pano
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.ambient_light_energy = 0.58 if golden else 0.72
	else:
		env.background_mode = Environment.BG_SKY
		var mat := ProceduralSkyMaterial.new()
		# Landscape-demo vibe: deep zenith + warm haze horizon (Compat — no sky sphere mesh).
		mat.sky_top_color = Color(0.08, 0.22, 0.50) if golden else Color(0.32, 0.38, 0.46)
		mat.sky_horizon_color = Color(1.0, 0.68, 0.40) if golden else Color(0.66, 0.70, 0.74)
		mat.ground_horizon_color = Color(0.85, 0.55, 0.32) if golden else Color(0.46, 0.48, 0.44)
		mat.ground_bottom_color = Color(0.07, 0.09, 0.07) if golden else Color(0.11, 0.12, 0.11)
		mat.sky_curve = 0.14 if golden else 0.10
		mat.sun_angle_max = 36.0 if golden else 18.0
		mat.sun_curve = 0.1
		sky.sky_material = mat
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.ambient_light_energy = 0.36 if golden else 0.58
	env.sky = sky
	env.ambient_light_sky_contribution = 1.0
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	# Landscape-demo tonemap ballpark (exposure ~0.82) under Compat ACES.
	env.tonemap_exposure = 0.82 if golden else 0.94
	env.tonemap_white = 1.18 if golden else 1.16
	# Large open-world depth: depth fog stands in for fog_depth_end (no fog_height on Compat).
	env.fog_enabled = true
	var town := typeof(_bake.get("city", {})) == TYPE_DICTIONARY and not (_bake.get("city", {}) as Dictionary).is_empty()
	# Never set fog_height_* — invalid on Environment under gl_compatibility.
	if town:
		# Lower density ≈ longer fog_depth_end so hills stay visible across ~400 m.
		env.fog_light_color = Color(0.78, 0.68, 0.52) if golden else Color(0.62, 0.68, 0.74)
		env.fog_density = 0.0048 if golden else 0.0058
		env.fog_aerial_perspective = 1.0 if golden else 0.94
		env.fog_sky_affect = 0.55 if golden else 0.44
		env.fog_sun_scatter = 0.28 if golden else 0.10
	else:
		env.fog_light_color = Color(0.92, 0.78, 0.55) if golden else Color(0.66, 0.70, 0.74)
		env.fog_density = 0.0042 if golden else 0.0060
		env.fog_aerial_perspective = 0.96 if golden else 0.86
		env.fog_sky_affect = 0.50 if golden else 0.38
		env.fog_sun_scatter = 0.24 if golden else 0.08
	env.glow_enabled = false
	env.adjustment_enabled = true
	env.adjustment_contrast = 1.08 if town else 1.06
	env.adjustment_saturation = (1.02 if town else 1.04) if golden else 0.92
	env.adjustment_brightness = 0.96 if town else 0.98
	# Key light does the work; keep ambient low like landscape demo (ambient_energy ~0.05–0.3).
	if town:
		env.ambient_light_energy = 0.22 if golden else 0.34
	elif env.ambient_light_energy > 0.45:
		env.ambient_light_energy = 0.40 if golden else 0.52
	var holder := WorldEnvironment.new()
	holder.environment = env
	add_child(holder)

	var sun := DirectionalLight3D.new()
	# Landscape-demo sun energy (~2.26) + long shadow reach for open traversal.
	sun.rotation_degrees = Vector3(-28.0 if golden else -48.0, 52.0, 0.0)
	sun.light_energy = 2.26 if golden else 1.15
	sun.light_color = Color(1.0, 0.86, 0.64) if golden else Color(0.86, 0.89, 0.94)
	sun.shadow_enabled = true
	sun.shadow_bias = 0.04
	sun.shadow_normal_bias = 1.2
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	var has_landscape := typeof(_bake.get("landscape", {})) == TYPE_DICTIONARY and bool((_bake.get("landscape", {}) as Dictionary).get("ready", false))
	sun.directional_shadow_max_distance = (180.0 if has_landscape else 120.0) if town else 64.0
	add_child(sun)

	# Cheap fill + cool bounce — plaza grounding without GI (Compat-safe).
	if town:
		var fill := OmniLight3D.new()
		fill.name = "PlazaFill"
		fill.position = Vector3(0.0, 5.0, 0.0)
		fill.light_color = Color(1.0, 0.84, 0.60) if golden else Color(0.82, 0.86, 0.92)
		fill.light_energy = 0.28 if golden else 0.18
		fill.omni_range = 28.0
		fill.omni_attenuation = 1.5
		fill.shadow_enabled = false
		add_child(fill)
		var bounce := DirectionalLight3D.new()
		bounce.rotation_degrees = Vector3(-76.0, -122.0, 0.0)
		bounce.light_energy = 0.18 if golden else 0.12
		bounce.light_color = Color(0.55, 0.68, 0.90) if golden else Color(0.76, 0.80, 0.86)
		bounce.shadow_enabled = false
		add_child(bounce)
	else:
		var bounce2 := DirectionalLight3D.new()
		bounce2.rotation_degrees = Vector3(-70.0, -140.0, 0.0)
		bounce2.light_energy = 0.16 if golden else 0.10
		bounce2.light_color = Color(0.95, 0.82, 0.70) if golden else Color(0.78, 0.82, 0.88)
		bounce2.shadow_enabled = false
		add_child(bounce2)


func _read_floats(rel: String) -> PackedFloat32Array:
	var bytes := FileAccess.get_file_as_bytes("res://" + rel)
	var out := PackedFloat32Array()
	out.resize(bytes.size() / 4)
	for i in out.size():
		out[i] = bytes.decode_float(i * 4)
	return out


func _sample_height(x: float, z: float) -> float:
	if _heights.is_empty() or _bake.is_empty():
		return 0.0
	var res_x: int = int(_bake.get("res_x", 64))
	var res_z: int = int(_bake.get("res_z", 64))
	var size_x: float = float(_bake.get("size_x", 200.0))
	var size_z: float = float(_bake.get("size_z", 200.0))
	var half_x: float = size_x * 0.5
	var half_z: float = size_z * 0.5
	var u: float = clampf((x + half_x) / size_x, 0.0, 1.0)
	var v: float = clampf((z + half_z) / size_z, 0.0, 1.0)
	var fx: float = u * float(res_x)
	var fz: float = v * float(res_z)
	var ix: int = clampi(int(fx), 0, res_x - 1)
	var iz: int = clampi(int(fz), 0, res_z - 1)
	var tx: float = fx - float(ix)
	var tz: float = fz - float(iz)
	var w: int = res_x + 1
	var h00: float = _heights[iz * w + ix]
	var h10: float = _heights[iz * w + ix + 1]
	var h01: float = _heights[(iz + 1) * w + ix]
	var h11: float = _heights[(iz + 1) * w + ix + 1]
	var hx0: float = lerpf(h00, h10, tx)
	var hx1: float = lerpf(h01, h11, tx)
	return lerpf(hx0, hx1, tz)


func _terrain_material() -> StandardMaterial3D:
	## Landscape-demo terrain recipe: albedo + normal, low specular, roughness ~0.84.
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.roughness = 0.84
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	var albedo: Texture2D = _tex("ground_diffuse")
	if albedo == null:
		albedo = _tex("grass_diffuse")
	if albedo != null:
		mat.albedo_texture = albedo
		mat.uv1_scale = Vector3(0.12, 0.12, 0.12)
	var ntex: Texture2D = _tex("ground_normal")
	if ntex == null:
		ntex = _tex("grass_normal")
	if ntex != null:
		mat.normal_enabled = true
		mat.normal_texture = ntex
		mat.normal_scale = 1.0
	return mat


func _pad_circle() -> Vector4:
	# x,z,radius,y — town/city flattened pad. radius=0 means none.
	var city: Variant = _bake.get("city", {})
	if typeof(city) != TYPE_DICTIONARY or city.is_empty():
		return Vector4.ZERO
	var pad: Variant = city.get("pad", {})
	if typeof(pad) == TYPE_DICTIONARY and float(pad.get("radius", 0.0)) > 1.0:
		return Vector4(float(pad.get("x", 0.0)), float(pad.get("z", 0.0)), float(pad.get("radius", 0.0)), float(pad.get("y", city.get("center", {}).get("y", 0.0)) if typeof(city.get("center", {})) == TYPE_DICTIONARY else float(pad.get("y", 0.0))))
	var center: Variant = city.get("center", {})
	if typeof(center) == TYPE_DICTIONARY:
		return Vector4(float(center.get("x", 0.0)), float(center.get("z", 0.0)), 55.0, float(center.get("y", 0.0)))
	return Vector4.ZERO


func _build_terrain() -> void:
	if _bake.is_empty():
		return
	var pad := _pad_circle()
	var used_landscape := _build_landscape_world(pad)
	var res_x: int = int(_bake.get("res_x", 64))
	var res_z: int = int(_bake.get("res_z", 64))
	var size_x: float = float(_bake.get("size_x", 200.0))
	var size_z: float = float(_bake.get("size_z", 200.0))
	var heights: PackedFloat32Array = _heights
	var colors: PackedFloat32Array = _read_floats(str(_bake.get("colors_file", "colors.bin")))
	var w: int = res_x + 1
	var pad_r: float = pad.z
	var pad_r2: float = pad_r * pad_r
	# Hard-flat core under doors; outer ring keeps trimesh so hills are walkable ramps.
	var pad_core_r: float = pad_r * 0.72
	var pad_core_r2: float = pad_core_r * pad_core_r
	var pad_ring: float = maxf(0.001, pad_r - pad_core_r)
	var surface := SurfaceTool.new()
	surface.begin(Mesh.PRIMITIVE_TRIANGLES)
	var collide := SurfaceTool.new()
	collide.begin(Mesh.PRIMITIVE_TRIANGLES)
	var half_x: float = size_x * 0.5
	var half_z: float = size_z * 0.5
	for iz in res_z:
		for ix in res_x:
			var corners: Array[Vector3] = []
			var cols: Array[Color] = []
			var cx_mid: float = 0.0
			var cz_mid: float = 0.0
			for pair in [[0, 0], [1, 0], [0, 1], [1, 1]]:
				var cx: int = ix + int(pair[0])
				var cz: int = iz + int(pair[1])
				var idx: int = cz * w + cx
				var x: float = -half_x + float(cx) / float(res_x) * size_x
				var z: float = -half_z + float(cz) / float(res_z) * size_z
				var y: float = heights[idx] if idx < heights.size() else 0.0
				# Soft pad: flat core for doorways, ramp ring onto surrounding terrain.
				if pad_r > 1.0:
					var dx: float = x - pad.x
					var dz: float = z - pad.y
					var d2: float = dx * dx + dz * dz
					if d2 <= pad_core_r2:
						y = pad.w
					elif d2 <= pad_r2:
						var d: float = sqrt(d2)
						var t: float = 1.0 - (d - pad_core_r) / pad_ring
						var blend: float = t * t * (3.0 - 2.0 * t)
						y = lerpf(y, pad.w, blend)
				corners.append(Vector3(x, y, z))
				cx_mid += x
				cz_mid += z
				var ci: int = idx * 3
				if ci + 2 < colors.size():
					cols.append(Color(colors[ci], colors[ci + 1], colors[ci + 2]))
				else:
					cols.append(Color(0.35, 0.48, 0.25))
			cx_mid *= 0.25
			cz_mid *= 0.25
			# Skip trimesh only in the hard-flat core — ramp ring keeps terrain collision.
			var in_pad_core := false
			if pad_r > 1.0:
				var pdx: float = cx_mid - pad.x
				var pdz: float = cz_mid - pad.y
				in_pad_core = pdx * pdx + pdz * pdz <= pad_core_r2
			for tri in [[0, 1, 2], [1, 3, 2]]:
				for t in tri:
					# When OW landscape mesh is active, bake heightfield is collision-only.
					if not used_landscape:
						surface.set_color(cols[t])
						surface.set_uv(Vector2(corners[t].x, corners[t].z) * 0.06)
						surface.add_vertex(corners[t])
					# Flat pad body covers the core; outside keeps trimesh (no invisible wall).
					if not in_pad_core:
						collide.add_vertex(corners[t])
	if not used_landscape:
		surface.generate_normals()
		var mesh := MeshInstance3D.new()
		mesh.mesh = surface.commit()
		mesh.material_override = _terrain_material()
		mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mesh)
	collide.generate_normals()
	var cmesh: ArrayMesh = collide.commit()
	if cmesh.get_surface_count() > 0:
		var body := StaticBody3D.new()
		body.collision_layer = 1
		body.collision_mask = 0
		var shape := CollisionShape3D.new()
		shape.shape = cmesh.create_trimesh_shape()
		body.add_child(shape)
		add_child(body)
	_build_town_pad_physics(pad)


func _build_landscape_world(pad: Vector4) -> bool:
	## Godot-Open-World-Demo terrain mesh (not the bake heightfield visual).
	var landscape: Variant = _bake.get("landscape", {})
	if typeof(landscape) != TYPE_DICTIONARY or not bool(landscape.get("ready", false)):
		return false
	var path: String = str(landscape.get("terrain", ""))
	if path == "" or not ResourceLoader.exists(path):
		return false
	var packed: Resource = load(path)
	if not (packed is PackedScene):
		return false
	var root := Node3D.new()
	root.name = "OpenWorldLandscape"
	var scale_f: float = float(landscape.get("scale", 0.92))
	var center_y: float = float(landscape.get("center_y", -12.0))
	var y_off: float = float(landscape.get("y_offset", 0.0))
	# Align OW valley near origin to the town pad height.
	var pad_y: float = pad.w if pad.z > 1.0 else 0.0
	root.scale = Vector3.ONE * scale_f
	root.position.y = pad_y - center_y * scale_f + y_off
	var inst: Node = (packed as PackedScene).instantiate()
	root.add_child(inst)
	var mat := _landscape_material(landscape as Dictionary)
	_apply_landscape_material(inst, mat)
	add_child(root)
	_build_landscape_sky(landscape as Dictionary)
	return true


func _landscape_material(landscape: Dictionary) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.roughness = 0.84
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	var albedo_path: String = str(landscape.get("albedo", ""))
	if albedo_path != "" and ResourceLoader.exists(albedo_path):
		mat.albedo_texture = load(albedo_path) as Texture2D
	var normal_path: String = str(landscape.get("normal", ""))
	if normal_path != "" and ResourceLoader.exists(normal_path):
		mat.normal_enabled = true
		mat.normal_texture = load(normal_path) as Texture2D
		mat.normal_scale = 1.0
	return mat


func _apply_landscape_material(node: Node, mat: Material) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for child in node.get_children():
		_apply_landscape_material(child, mat)


func _build_landscape_sky(landscape: Dictionary) -> void:
	var mesh_path: String = str(landscape.get("sky_mesh", ""))
	var tex_path: String = str(landscape.get("sky_tex", ""))
	if mesh_path == "" or not ResourceLoader.exists(mesh_path):
		return
	var mesh_res: Resource = load(mesh_path)
	var mi := MeshInstance3D.new()
	mi.name = "LandscapeSky"
	if mesh_res is Mesh:
		mi.mesh = mesh_res as Mesh
	elif mesh_res is PackedScene:
		var sky_inst: Node = (mesh_res as PackedScene).instantiate()
		add_child(sky_inst)
		_tint_sky_sphere(sky_inst, tex_path)
		return
	else:
		return
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	if tex_path != "" and ResourceLoader.exists(tex_path):
		mat.albedo_texture = load(tex_path) as Texture2D
	else:
		mat.albedo_color = Color(0.55, 0.72, 0.92)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.scale = Vector3.ONE * 40.0
	add_child(mi)


func _tint_sky_sphere(node: Node, tex_path: String) -> void:
	if node is MeshInstance3D:
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		if tex_path != "" and ResourceLoader.exists(tex_path):
			mat.albedo_texture = load(tex_path) as Texture2D
		(node as MeshInstance3D).material_override = mat
		(node as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for child in node.get_children():
		_tint_sky_sphere(child, tex_path)


func _build_water() -> void:
	if _bake.is_empty():
		return
	var level: float = float(_bake.get("water_level", 2.0))
	var size_x: float = float(_bake.get("size_x", 200.0))
	var size_z: float = float(_bake.get("size_z", 200.0))
	var plane := PlaneMesh.new()
	plane.size = Vector2(size_x * 1.05, size_z * 1.05)
	var water := MeshInstance3D.new()
	water.mesh = plane
	water.position.y = level
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.12, 0.34, 0.42, 0.72)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.roughness = 0.04
	mat.metallic = 0.15
	mat.specular_mode = BaseMaterial3D.SPECULAR_SCHLICK_GGX
	water.material_override = mat
	water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(water)


func _build_rivers() -> void:
	var rivers: Variant = _bake.get("rivers", [])
	if typeof(rivers) != TYPE_ARRAY:
		return
	var water_mat := StandardMaterial3D.new()
	water_mat.albedo_color = Color(0.10, 0.32, 0.40, 0.8)
	water_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	water_mat.roughness = 0.05
	water_mat.metallic = 0.14
	var bank_mat := StandardMaterial3D.new()
	bank_mat.albedo_color = Color(0.4, 0.32, 0.22)
	bank_mat.roughness = 0.95
	for river in rivers:
		if typeof(river) != TYPE_DICTIONARY:
			continue
		var pts: Variant = river.get("points", [])
		if typeof(pts) != TYPE_ARRAY or pts.size() < 2:
			continue
		var width: float = float(river.get("width", 8.0))
		var level: float = float(river.get("level", _bake.get("water_level", 2.0)))
		for i in range(1, pts.size()):
			var a: Dictionary = pts[i - 1]
			var b: Dictionary = pts[i]
			var ax := Vector2(float(a.get("x", 0.0)), float(a.get("z", 0.0)))
			var bx := Vector2(float(b.get("x", 0.0)), float(b.get("z", 0.0)))
			var mid: Vector2 = (ax + bx) * 0.5
			var bed_y: float = minf(_sample_height(mid.x, mid.y), level) + 0.05
			var segment := MeshInstance3D.new()
			var box := BoxMesh.new()
			box.size = Vector3(width * 1.05, 0.08, ax.distance_to(bx) + 0.5)
			segment.mesh = box
			segment.material_override = water_mat
			segment.position = Vector3(mid.x, bed_y, mid.y)
			segment.rotation.y = atan2(-(bx - ax).x, -(bx - ax).y)
			segment.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(segment)
			# Mud banks along both sides.
			for side in [-1.0, 1.0]:
				var bank := MeshInstance3D.new()
				var bmesh := BoxMesh.new()
				bmesh.size = Vector3(width * 0.35, 0.12, ax.distance_to(bx) + 0.3)
				bank.mesh = bmesh
				bank.material_override = bank_mat
				var offset: Vector2 = (bx - ax).normalized().orthogonal() * side * width * 0.55
				bank.position = Vector3(mid.x + offset.x, bed_y + 0.08, mid.y + offset.y)
				bank.rotation.y = segment.rotation.y
				add_child(bank)


func _build_stream_catalog() -> void:
	_veg_root = Node3D.new()
	_veg_root.name = "Vegetation"
	add_child(_veg_root)
	_build_root = Node3D.new()
	_build_root.name = "Buildings"
	add_child(_build_root)
	_catalog.clear()
	_active.clear()
	_active_trees = 0
	_active_props = 0
	var uid := 0
	var buildings: Variant = _bake.get("buildings", [])
	if typeof(buildings) == TYPE_ARRAY:
		for item in buildings:
			if typeof(item) != TYPE_DICTIONARY:
				continue
			_catalog.append({
				"id": "b%d" % uid,
				"kind": "building",
				"item": item,
				"pos": Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0))),
				"prio": 0,
			})
			uid += 1
	# Trees are MultiMesh-batched (not per-node) — see _rebuild_forest_batches.
	var vegetation: Variant = _bake.get("vegetation", {})
	if typeof(vegetation) == TYPE_DICTIONARY:
		for item in vegetation.get("bushes", []):
			if typeof(item) != TYPE_DICTIONARY:
				continue
			_catalog.append({
				"id": "u%d" % uid,
				"kind": "bush",
				"item": item,
				"pos": Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0))),
				"prio": 2,
			})
			uid += 1
		for item in vegetation.get("rocks", []):
			if typeof(item) != TYPE_DICTIONARY:
				continue
			_catalog.append({
				"id": "r%d" % uid,
				"kind": "rock",
				"item": item,
				"pos": Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0))),
				"prio": 2,
			})
			uid += 1
	_refresh_near_grass()


func _rebuild_forest_batches() -> void:
	## Industry practice: Multimesh per species for trees in the near ring.
	for child in _veg_root.get_children():
		if str(child.name).begins_with("Forest_"):
			child.queue_free()
	if _player == null:
		return
	var origin := _player.position
	var vegetation: Variant = _bake.get("vegetation", {})
	if typeof(vegetation) != TYPE_DICTIONARY:
		return
	var by_species: Dictionary = {}
	var scored: Array = []
	for item in vegetation.get("trees", []):
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var p := Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0)))
		var d2: float = origin.distance_squared_to(p)
		if d2 > STREAM_OUT * STREAM_OUT:
			continue
		scored.append({"item": item, "d2": d2})
	scored.sort_custom(func(a, b): return float(a.d2) < float(b.d2))
	var kept: int = 0
	for s in scored:
		if kept >= MAX_ACTIVE_TREES:
			break
		var item: Dictionary = s.item
		var sp: String = str(item.get("kind", "oak"))
		if not by_species.has(sp):
			by_species[sp] = []
		by_species[sp].append(item)
		kept += 1
	for sp in by_species.keys():
		var batch: Node3D = _factory.build_tree_batch(str(sp), by_species[sp], _rng)
		batch.name = "Forest_%s" % str(sp)
		_veg_root.add_child(batch)
	_active_trees = kept


func _spawn_people() -> void:
	var people: Variant = _bake.get("people", [])
	if typeof(people) != TYPE_ARRAY or people.is_empty():
		return
	_faces.clear_presence()
	var root := Node3D.new()
	root.name = "People"
	add_child(root)
	for person in people:
		if typeof(person) != TYPE_DICTIONARY:
			continue
		var face: Dictionary = person.get("face", {}) if typeof(person.get("face", {})) == TYPE_DICTIONARY else {}
		if face.is_empty():
			continue
		var node: Node3D = _faces.build_person(person, face)
		node.position = Vector3(float(person.get("x", 0.0)), float(person.get("y", 0.0)), float(person.get("z", 0.0)))
		node.rotation.y = float(person.get("yaw", 0.0))
		root.add_child(node)


func _refresh_near_grass() -> void:
	# Rebuild a cheap grass patch around the player only.
	for child in _veg_root.get_children():
		if str(child.name) == "GrassField":
			child.queue_free()
	var origin := _player.position if _player != null else _spawn_point()
	var grass_items: Variant = _bake.get("grass", [])
	if typeof(grass_items) != TYPE_ARRAY or grass_items.is_empty():
		return
	var near_grass: Array = []
	var in_r2 := STREAM_IN * STREAM_IN
	for g in grass_items:
		if typeof(g) != TYPE_DICTIONARY:
			continue
		var gp := Vector3(float(g.get("x", 0.0)), float(g.get("y", 0.0)), float(g.get("z", 0.0)))
		if origin.distance_squared_to(gp) <= in_r2:
			near_grass.append(g)
		if near_grass.size() >= GRASS_NEAR_LIMIT:
			break
	if near_grass.is_empty():
		return
	var gpath := _factory.pick_recipe_path(_objects, "grass_clump", _rng)
	var grecipe := _factory.load_recipe(gpath)
	var field := _factory.build_grass_field(near_grass, grecipe, _rng, near_grass.size())
	field.name = "GrassField"
	_veg_root.add_child(field)


func _stream_world(bootstrap: bool = false) -> void:
	if _player == null:
		return
	var origin := _player.position
	var in_r2 := STREAM_IN * STREAM_IN
	var out_r2 := STREAM_OUT * STREAM_OUT
	# Despawn anything that left the ring.
	var to_drop: Array = []
	for id in _active.keys():
		var entry: Dictionary = _active[id]
		var pos: Vector3 = entry.pos
		if origin.distance_squared_to(pos) > out_r2:
			to_drop.append(id)
	var dropped := 0
	for id in to_drop:
		if not bootstrap and dropped >= DESPAWN_PER_FRAME:
			break
		_despawn_id(str(id))
		dropped += 1
	# Candidates inside the ring, nearest first.
	var candidates: Array = []
	for job in _catalog:
		var id2: String = str(job.id)
		if _active.has(id2):
			continue
		var d2: float = origin.distance_squared_to(job.pos)
		if d2 > in_r2:
			continue
		candidates.append({"job": job, "d2": d2})
	candidates.sort_custom(func(a, b):
		var ja: Dictionary = a.job
		var jb: Dictionary = b.job
		if int(ja.prio) != int(jb.prio):
			return int(ja.prio) < int(jb.prio)
		return float(a.d2) < float(b.d2)
	)
	var budget: int = 12 if bootstrap else SPAWN_PER_FRAME
	var spawned := 0
	for c in candidates:
		if spawned >= budget:
			break
		var job: Dictionary = c.job
		var kind: String = str(job.kind)
		if kind in ["bush", "rock"] and _active_props >= MAX_ACTIVE_PROPS:
			continue
		if _spawn_stream_item(job):
			spawned += 1
	_refresh_hud()


func _despawn_id(id: String) -> void:
	if not _active.has(id):
		return
	var entry: Dictionary = _active[id]
	var node: Node = entry.node
	var kind: String = str(entry.kind)
	if is_instance_valid(node):
		node.queue_free()
	_active.erase(id)
	if kind in ["bush", "rock"]:
		_active_props = maxi(0, _active_props - 1)


func _spawn_stream_item(job: Dictionary) -> bool:
	var id: String = str(job.id)
	if _active.has(id):
		return false
	var kind: String = str(job.kind)
	var item: Dictionary = job.item
	var node: Node3D
	if kind == "building":
		var recipe: Dictionary = item.get("building", {}) if typeof(item.get("building", {})) == TYPE_DICTIONARY else {}
		if recipe.is_empty():
			return false
		var building: Node3D = _arch.build_building(recipe)
		var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
		var half_w: float = float(fp.get("width", 8.0)) * 0.5
		var half_d: float = float(fp.get("depth", 7.0)) * 0.5
		var pivot := Node3D.new()
		pivot.name = str(recipe.get("id", "house"))
		# Slight lift so door sill clears town-pad / road collision.
		pivot.position = Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)) + 0.08, float(item.get("z", 0.0)))
		pivot.rotation.y = float(item.get("yaw", 0.0))
		building.position = Vector3(-half_w, 0.0, -half_d)
		pivot.add_child(building)
		_build_root.add_child(pivot)
		node = pivot
	else:
		var species := "bush" if kind == "bush" else "rock"
		node = _place_object(item, species)
		_veg_root.add_child(node)
		_active_props += 1
	_active[id] = {"node": node, "pos": job.pos, "kind": kind}
	return true


func _place_object(item: Dictionary, species: String) -> Node3D:
	var path := _factory.pick_recipe_path(_objects, species, _rng)
	var recipe := _factory.load_recipe(path)
	if recipe.is_empty():
		recipe = {"species": species}
	var node: Node3D = _factory.build_from_recipe_path(path, recipe)
	node.position = Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0)))
	node.rotation.y = float(item.get("yaw", 0.0))
	var s: float = float(item.get("scale", 1.0)) * _rng.randf_range(0.9, 1.15)
	node.scale = Vector3.ONE * s
	return node


func _infra_pbr(kind: String, tint: Color, uv: float) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = tint
	mat.roughness = 0.96 if kind == "asphalt" else (0.86 if kind == "paving" or kind == "concrete" else 0.88)
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	var albedo: Texture2D = _tex(kind + "_diffuse")
	if albedo != null:
		mat.albedo_texture = albedo
		mat.uv1_scale = Vector3(uv * 4.0, uv * 4.0, uv * 4.0)
	var ntex: Texture2D = _tex(kind + "_normal")
	if ntex != null:
		mat.normal_enabled = true
		mat.normal_texture = ntex
		mat.normal_scale = 0.85 if kind == "asphalt" else (0.75 if kind == "paving" else 0.55)
	return mat


func _build_town_pad_physics(pad: Vector4) -> void:
	if pad.z <= 1.0:
		return
	# Flat walkable disc sized to bake pad radius so door sills stay supported.
	# Outer ramp ring also has terrain trimesh (overlap is fine; no fall-through).
	var body := StaticBody3D.new()
	body.name = "TownPadPhysics"
	body.collision_layer = 1
	body.collision_mask = 0
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	var span: float = pad.z * 2.0
	box.size = Vector3(span, 0.4, span)
	shape.shape = box
	shape.position = Vector3(pad.x, pad.w - 0.15, pad.y)
	body.add_child(shape)
	add_child(body)


func _build_city_infra() -> void:
	var city: Variant = _bake.get("city", {})
	if typeof(city) != TYPE_DICTIONARY or city.is_empty():
		return
	var root := Node3D.new()
	root.name = "CityInfra"
	add_child(root)
	var y0: float = float(city.get("center", {}).get("y", 0.0)) if typeof(city.get("center", {})) == TYPE_DICTIONARY else 0.0
	# Stronger asphalt vs paving vs park contrast at walking distance.
	var road_mat := _infra_pbr("asphalt", Color(0.32, 0.32, 0.34), 0.14)
	var walk_mat := _infra_pbr("paving", Color(0.92, 0.88, 0.80), 0.40)
	if _tex("paving_diffuse") == null:
		walk_mat = _infra_pbr("concrete", Color(0.86, 0.82, 0.76), 0.46)
	var plaza_mat := _infra_pbr("concrete", Color(0.88, 0.84, 0.78), 0.30)
	var park_mat := StandardMaterial3D.new()
	var grass: Texture2D = _tex("grass_diffuse")
	if grass != null:
		park_mat.albedo_texture = grass
		park_mat.albedo_color = Color(0.78, 0.92, 0.68)
		park_mat.uv1_scale = Vector3(1.0, 1.0, 1.0)
	else:
		park_mat.albedo_color = Color(0.24, 0.46, 0.18)
	park_mat.roughness = 0.97
	park_mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	var stripe_mat := StandardMaterial3D.new()
	stripe_mat.albedo_color = Color(0.96, 0.92, 0.52)
	stripe_mat.roughness = 0.55
	var metal := StandardMaterial3D.new()
	metal.albedo_color = Color(0.22, 0.23, 0.25)
	metal.metallic = 0.7
	metal.roughness = 0.4
	var wood_prop := _infra_pbr("wood", Color(0.55, 0.38, 0.22), 0.6)
	if _tex("wood_floor_diffuse") != null and wood_prop.albedo_texture == null:
		wood_prop = _infra_pbr("wood_floor", Color(0.55, 0.38, 0.22), 0.6)
	var sign_mat := StandardMaterial3D.new()
	sign_mat.albedo_color = Color(0.72, 0.22, 0.18)
	sign_mat.roughness = 0.7
	sign_mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED

	for item in city.get("roads", []):
		if typeof(item) != TYPE_DICTIONARY:
			continue
		_add_infra_box(root, item, y0 + 0.03, road_mat, true)
		# Slightly raised curb edge so asphalt reads against sidewalks.
		var curb := MeshInstance3D.new()
		var curb_box := BoxMesh.new()
		var rw: float = float(item.get("width", 8.0))
		var rd: float = float(item.get("depth", 8.0))
		if rw >= rd:
			curb_box.size = Vector3(rw * 0.98, 0.08, 0.14)
		else:
			curb_box.size = Vector3(0.14, 0.08, rd * 0.98)
		curb.mesh = curb_box
		curb.material_override = walk_mat
		curb.position = Vector3(float(item.get("x", 0.0)), y0 + 0.08, float(item.get("z", 0.0)))
		curb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(curb)
		var stripe := MeshInstance3D.new()
		var box := BoxMesh.new()
		box.size = Vector3(rw * 0.88, 0.02, 0.16) if rw >= rd else Vector3(0.16, 0.02, rd * 0.88)
		stripe.mesh = box
		stripe.material_override = stripe_mat
		stripe.position = Vector3(float(item.get("x", 0.0)), y0 + 0.055, float(item.get("z", 0.0)))
		stripe.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(stripe)
	for item in city.get("sidewalks", []):
		if typeof(item) == TYPE_DICTIONARY:
			_add_infra_box(root, item, y0 + 0.07, walk_mat, true)
	for item in city.get("plazas", []):
		if typeof(item) == TYPE_DICTIONARY:
			_add_infra_box(root, item, y0 + 0.06, plaza_mat, true)
	for item in city.get("parks", []):
		if typeof(item) == TYPE_DICTIONARY:
			_add_infra_box(root, item, y0 + 0.04, park_mat, false)

	# Lamp poles as one MultiMesh; only a few real lights near spawn (cheap).
	var lamps: Variant = city.get("lamps", [])
	if typeof(lamps) == TYPE_ARRAY and not lamps.is_empty():
		var multi := MultiMesh.new()
		multi.transform_format = MultiMesh.TRANSFORM_3D
		var pole_mesh := CylinderMesh.new()
		pole_mesh.top_radius = 0.05
		pole_mesh.bottom_radius = 0.07
		pole_mesh.height = 4.4
		pole_mesh.radial_segments = 6
		multi.mesh = pole_mesh
		multi.instance_count = lamps.size()
		var spawn: Dictionary = city.get("spawn", {}) if typeof(city.get("spawn", {})) == TYPE_DICTIONARY else {}
		var sx: float = float(spawn.get("x", 0.0))
		var sz: float = float(spawn.get("z", 0.0))
		var lit := 0
		for i in lamps.size():
			var lamp: Dictionary = lamps[i]
			var lx: float = float(lamp.get("x", 0.0))
			var lz: float = float(lamp.get("z", 0.0))
			multi.set_instance_transform(i, Transform3D(Basis.IDENTITY, Vector3(lx, y0 + 2.2, lz)))
			# Lamp head cap — reads up close as a real fixture, not a bare pole.
			var head := MeshInstance3D.new()
			var head_mesh := BoxMesh.new()
			head_mesh.size = Vector3(0.28, 0.1, 0.28)
			head.mesh = head_mesh
			head.position = Vector3(lx, y0 + 4.35, lz)
			head.material_override = metal
			head.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(head)
			if lit < 10 and (lx - sx) * (lx - sx) + (lz - sz) * (lz - sz) < 52.0 * 52.0:
				var light := OmniLight3D.new()
				light.position = Vector3(lx, y0 + 4.1, lz)
				light.light_color = Color(1.0, 0.86, 0.62)
				light.light_energy = 1.7
				light.omni_range = 16.0
				light.shadow_enabled = false
				root.add_child(light)
				lit += 1
		var poles := MultiMeshInstance3D.new()
		poles.multimesh = multi
		poles.material_override = metal
		root.add_child(poles)

	_build_near_street_props(root, city, y0, wood_prop, sign_mat, metal)


func _build_near_street_props(
	root: Node3D, city: Dictionary, y0: float, wood: Material, sign_mat: Material, metal: Material
) -> void:
	## A few higher-detail near props the player walks past (benches, signs) — not MultiMesh clutter.
	var spawn: Dictionary = city.get("spawn", {}) if typeof(city.get("spawn", {})) == TYPE_DICTIONARY else {}
	var sx: float = float(spawn.get("x", 0.0))
	var sz: float = float(spawn.get("z", 0.0))
	var sites: Array = []
	for parks in [city.get("parks", []), city.get("plazas", [])]:
		if typeof(parks) != TYPE_ARRAY:
			continue
		for item in parks:
			if typeof(item) == TYPE_DICTIONARY:
				sites.append(Vector2(float(item.get("x", 0.0)), float(item.get("z", 0.0))))
	for item in city.get("sidewalks", []):
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var px: float = float(item.get("x", 0.0))
		var pz: float = float(item.get("z", 0.0))
		if (px - sx) * (px - sx) + (pz - sz) * (pz - sz) < 55.0 * 55.0:
			sites.append(Vector2(px, pz))
	var placed := 0
	for i in mini(sites.size(), 8):
		var p: Vector2 = sites[i]
		if placed >= 6:
			break
		# Bench: seat + back + legs.
		var seat := MeshInstance3D.new()
		var seat_m := BoxMesh.new()
		seat_m.size = Vector3(1.35, 0.1, 0.42)
		seat.mesh = seat_m
		seat.position = Vector3(p.x + 0.8, y0 + 0.48, p.y)
		seat.material_override = wood
		seat.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(seat)
		var back := MeshInstance3D.new()
		var back_m := BoxMesh.new()
		back_m.size = Vector3(1.35, 0.5, 0.08)
		back.mesh = back_m
		back.position = Vector3(p.x + 0.8, y0 + 0.78, p.y - 0.18)
		back.material_override = wood
		back.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(back)
		for leg_x in [-0.55, 0.55]:
			var leg := MeshInstance3D.new()
			var leg_m := BoxMesh.new()
			leg_m.size = Vector3(0.08, 0.42, 0.08)
			leg.mesh = leg_m
			leg.position = Vector3(p.x + 0.8 + leg_x, y0 + 0.24, p.y)
			leg.material_override = metal
			leg.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(leg)
		# Street sign post near every other bench.
		if placed % 2 == 0:
			var post := MeshInstance3D.new()
			var post_m := CylinderMesh.new()
			post_m.top_radius = 0.035
			post_m.bottom_radius = 0.04
			post_m.height = 2.4
			post_m.radial_segments = 6
			post.mesh = post_m
			post.position = Vector3(p.x - 0.6, y0 + 1.2, p.y + 0.5)
			post.material_override = metal
			post.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(post)
			var board := MeshInstance3D.new()
			var board_m := BoxMesh.new()
			board_m.size = Vector3(0.7, 0.45, 0.05)
			board.mesh = board_m
			board.position = Vector3(p.x - 0.6, y0 + 2.15, p.y + 0.5)
			board.material_override = sign_mat
			board.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(board)
		placed += 1


func _add_infra_box(parent: Node3D, item: Dictionary, y: float, mat: Material, with_collision: bool) -> void:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(float(item.get("width", 4.0)), 0.14, float(item.get("depth", 4.0)))
	mesh.mesh = box
	mesh.material_override = mat
	mesh.position = Vector3(float(item.get("x", 0.0)), y, float(item.get("z", 0.0)))
	parent.add_child(mesh)
	if with_collision:
		var body := StaticBody3D.new()
		body.collision_layer = 1
		var shape := CollisionShape3D.new()
		var box_shape := BoxShape3D.new()
		box_shape.size = box.size
		shape.shape = box_shape
		body.add_child(shape)
		mesh.add_child(body)


func _spawn_point() -> Vector3:
	var city: Variant = _bake.get("city", {})
	if typeof(city) == TYPE_DICTIONARY:
		var spawn: Variant = city.get("spawn", {})
		if typeof(spawn) == TYPE_DICTIONARY and spawn.has("x"):
			_yaw = float(spawn.get("yaw", PI))
			return Vector3(float(spawn.get("x", 0.0)), float(spawn.get("y", 0.0)) + 0.25, float(spawn.get("z", 0.0)))
	var buildings: Variant = _bake.get("buildings", [])
	if typeof(buildings) == TYPE_ARRAY and buildings.size() > 0 and typeof(buildings[0]) == TYPE_DICTIONARY:
		var b: Dictionary = buildings[0]
		var yaw: float = float(b.get("yaw", 0.0))
		var front := Vector3(sin(yaw), 0.0, cos(yaw)) * 7.5
		var x: float = float(b.get("x", 0.0)) + front.x
		var z: float = float(b.get("z", 0.0)) + front.z
		return Vector3(x, _sample_height(x, z) + 0.2, z)
	var cam: Variant = _bake.get("camera", {})
	if typeof(cam) == TYPE_DICTIONARY:
		var tgt: Variant = cam.get("target", [0, 4, 0])
		if typeof(tgt) == TYPE_ARRAY and tgt.size() >= 3:
			var x2: float = float(tgt[0])
			var z2: float = float(tgt[2])
			return Vector3(x2, _sample_height(x2, z2) + 0.2, z2)
	return Vector3(0.0, _sample_height(0.0, 0.0) + 0.2, 0.0)


func _setup_player() -> void:
	_player = CharacterBody3D.new()
	_player.name = "Player"
	_player.collision_layer = 2
	_player.collision_mask = 1
	_player.floor_snap_length = 0.35
	_player.floor_max_angle = deg_to_rad(55.0)
	var shape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	# Slimmer than door clearance so walk-in / walk-out stays reliable.
	capsule.radius = 0.26
	capsule.height = 1.45
	shape.shape = capsule
	shape.position.y = 0.95
	_player.add_child(shape)
	_player.position = _spawn_point()
	add_child(_player)

	var head := Node3D.new()
	head.name = "Head"
	head.position.y = EYE_HEIGHT
	_player.add_child(head)
	_camera = Camera3D.new()
	_camera.current = true
	_camera.fov = 72.0
	_camera.near = 0.08
	# Landscape-scale far plane so distant hills read under depth fog.
	_camera.far = 480.0
	head.add_child(_camera)
	_apply_look()


func _apply_look() -> void:
	_player.rotation.y = _yaw
	var head: Node3D = _player.get_node("Head") as Node3D
	head.rotation.x = _pitch


func _capture_mouse(enabled: bool) -> void:
	_mouse_captured = enabled
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if enabled else Input.MOUSE_MODE_VISIBLE
	_refresh_hud()


func _build_hud() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	_hud = Label.new()
	_hud.position = Vector2(14, 10)
	_hud.add_theme_font_size_override("font_size", 15)
	_hud.add_theme_color_override("font_color", Color(1, 1, 1, 0.9))
	_hud.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.75))
	_hud.add_theme_constant_override("outline_size", 4)
	layer.add_child(_hud)
	var cross := ColorRect.new()
	cross.color = Color(1, 1, 1, 0.55)
	cross.size = Vector2(10, 2)
	cross.position = Vector2(635, 359)
	cross.set_anchors_preset(Control.PRESET_CENTER)
	cross.grow_horizontal = Control.GROW_DIRECTION_BOTH
	cross.grow_vertical = Control.GROW_DIRECTION_BOTH
	cross.offset_left = -5
	cross.offset_top = -1
	cross.offset_right = 5
	cross.offset_bottom = 1
	layer.add_child(cross)
	var cross_v := ColorRect.new()
	cross_v.color = Color(1, 1, 1, 0.55)
	cross_v.set_anchors_preset(Control.PRESET_CENTER)
	cross_v.offset_left = -1
	cross_v.offset_top = -5
	cross_v.offset_right = 1
	cross_v.offset_bottom = 5
	layer.add_child(cross_v)
	_refresh_hud()


func _refresh_hud() -> void:
	if _hud == null:
		return
	var mode := "FLY" if _fly else "WALK"
	var mouse := "captured" if _mouse_captured else "free (click to look)"
	var place := "WORLD"
	if typeof(_bake.get("city", {})) == TYPE_DICTIONARY and not (_bake.get("city", {}) as Dictionary).is_empty():
		place = "TOWN" if str(_bake.get("preset", "")) == "town" else "CITY"
	_hud.text = (
		"%d FPS  %s  [%s]  mouse %s  |  near %d/%d\n"
		% [_fps_shown, place, mode, mouse, _active.size(), _catalog.size()]
		+ "WASD move  |  Shift sprint  |  Space jump  |  F fly  |  R respawn  |  E interact  |  Esc/Tab mouse"
	)
	if _interact != null:
		var line: String = _interact.hud_line()
		if line != "":
			_hud.text += "\n" + line


func _input(event: InputEvent) -> void:
	# Use _input (not unhandled) so look stays responsive under load.
	if event is InputEventMouseMotion and _mouse_captured:
		var mm := event as InputEventMouseMotion
		_yaw -= mm.relative.x * MOUSE_SENS
		_pitch = clampf(_pitch - mm.relative.y * MOUSE_SENS, -1.35, 1.35)
		_apply_look()
		get_viewport().set_input_as_handled()
		return
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT and not _mouse_captured:
			_capture_mouse(true)
			get_viewport().set_input_as_handled()


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_mouse"):
		_capture_mouse(not _mouse_captured)
		get_viewport().set_input_as_handled()
		return
	if event.is_action_pressed("toggle_fly"):
		_fly = not _fly
		_refresh_hud()
		get_viewport().set_input_as_handled()
		return
	if event.is_action_pressed("recenter"):
		_player.position = _spawn_point()
		_player.velocity = Vector3.ZERO
		_stream_world(true)
		_refresh_near_grass()
		get_viewport().set_input_as_handled()
		return
	if event.is_action_pressed("interact"):
		if _interact != null:
			_interact.try_interact()
			_refresh_hud()
		get_viewport().set_input_as_handled()
		return


func _process(delta: float) -> void:
	_fps_acc += delta
	_fps_frames += 1
	if _fps_acc >= 0.5:
		_fps_shown = int(round(float(_fps_frames) / _fps_acc))
		_fps_acc = 0.0
		_fps_frames = 0
		_refresh_hud()


func _physics_process(delta: float) -> void:
	if _player == null:
		return
	_faces.tick_presence(_player.global_position, delta)
	_stream_tick += 1
	if _stream_tick % 2 == 0:
		_stream_world(false)
	if _stream_tick % 45 == 0:
		_rebuild_forest_batches()
	if _stream_tick % 90 == 0:
		_refresh_near_grass()

	var input_dir := Vector2(
		Input.get_action_strength("move_right") - Input.get_action_strength("move_left"),
		Input.get_action_strength("move_back") - Input.get_action_strength("move_forward")
	)
	var wish := (_player.transform.basis * Vector3(input_dir.x, 0.0, input_dir.y))
	if wish.length_squared() > 0.0001:
		wish = wish.normalized()
	var speed: float = MOVE_SPEED * (SPRINT_MULT if Input.is_action_pressed("sprint") else 1.0)
	var wishing: bool = wish.length_squared() > 0.0001
	var rate: float = MOVE_ACCEL if wishing else MOVE_DECEL

	if _fly:
		var vertical := 0.0
		if Input.is_action_pressed("jump"):
			vertical += 1.0
		if Input.is_key_pressed(KEY_CTRL) or Input.is_key_pressed(KEY_C):
			vertical -= 1.0
		var fly_target: Vector3 = wish * speed * 1.4 + Vector3.UP * vertical * speed * 1.2
		_player.velocity = _player.velocity.move_toward(fly_target, rate * 1.35 * delta)
		_player.move_and_slide()
		return

	if not _player.is_on_floor():
		_player.velocity.y -= GRAVITY * delta
	elif Input.is_action_just_pressed("jump"):
		_player.velocity.y = JUMP_VELOCITY

	var horiz := Vector3(_player.velocity.x, 0.0, _player.velocity.z)
	var target := Vector3(wish.x * speed, 0.0, wish.z * speed)
	horiz = horiz.move_toward(target, rate * delta)
	_player.velocity.x = horiz.x
	_player.velocity.z = horiz.z
	_player.move_and_slide()
