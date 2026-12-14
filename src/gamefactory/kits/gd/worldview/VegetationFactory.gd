class_name VegetationFactory
extends RefCounted
## Lightweight outdoor foliage tuned for FPS walkers.
## Dense leaf recipes are subsampled at build time; templates are cached and duplicated.

const MAX_LEAF_CARDS := 36
const MAX_BRANCH_SEGS := 48
const LEAF_CROSSES := 2

var _foliage: Dictionary = {}
var _recipe_cache: Dictionary = {}
var _quad_cache: Dictionary = {}
var _glb_cache: Dictionary = {}
var _template_cache: Dictionary = {}
var _bark_mat: StandardMaterial3D
var _leaf_mats: Dictionary = {}


func setup(foliage_manifest: Dictionary) -> void:
	_foliage = foliage_manifest
	_bark_mat = null
	_leaf_mats.clear()
	_template_cache.clear()


func _tex(key: String) -> Texture2D:
	var path: String = str(_foliage.get(key, ""))
	if path != "" and ResourceLoader.exists(path):
		return load(path) as Texture2D
	return null


func _glb_path_for(species: String) -> String:
	var key := ""
	match species:
		"bush":
			key = "bush_model"
		"rock":
			key = "rock_model" if str(_foliage.get("rock_model", "")) != "" else "kenney_rock"
		_:
			return ""
	var path: String = str(_foliage.get(key, ""))
	if path != "" and ResourceLoader.exists(path):
		return path
	if species == "rock":
		var alt: String = str(_foliage.get("kenney_rock", ""))
		if alt != "" and ResourceLoader.exists(alt):
			return alt
	return ""


func _instantiate_glb(path: String) -> Node3D:
	if path == "":
		return null
	if _glb_cache.has(path):
		return (_glb_cache[path] as PackedScene).instantiate() as Node3D
	var scene: Resource = load(path)
	if scene is PackedScene:
		_glb_cache[path] = scene
		return (scene as PackedScene).instantiate() as Node3D
	return null


func _alpha_material(texture: Texture2D, roughness: float, tint: Color) -> StandardMaterial3D:
	var key := "%s:%s:%.2f" % [str(texture), tint.to_html(false), roughness]
	if _leaf_mats.has(key):
		return _leaf_mats[key]
	var mat := StandardMaterial3D.new()
	if texture != null:
		mat.albedo_texture = texture
	# Slightly warmer/richer tint so card leaves don't read as flat green slabs.
	mat.albedo_color = tint.lerp(Color(0.55, 0.72, 0.28), 0.12)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
	mat.alpha_scissor_threshold = 0.32
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.roughness = roughness
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	# Cheap subsurface-ish lift under Compat (no custom shader).
	mat.emission_enabled = true
	mat.emission = tint.lightened(0.15)
	mat.emission_energy_multiplier = 0.06
	_leaf_mats[key] = mat
	return mat


func _bark_material() -> StandardMaterial3D:
	if _bark_mat != null:
		return _bark_mat
	var mat := StandardMaterial3D.new()
	var albedo: Texture2D = _tex("bark_diffuse")
	if albedo != null:
		mat.albedo_texture = albedo
		mat.uv1_scale = Vector3(2.2, 3.2, 2.2)
		mat.albedo_color = Color(0.82, 0.72, 0.58)
	else:
		mat.albedo_color = Color(0.34, 0.22, 0.13)
	var normal: Texture2D = _tex("bark_normal")
	if normal != null:
		mat.normal_enabled = true
		mat.normal_texture = normal
		mat.normal_scale = 1.15
	mat.roughness = 0.96
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	_bark_mat = mat
	return mat


func _rock_material() -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.58, 0.55, 0.50)
	mat.roughness = 0.93
	var ground: Texture2D = _tex("ground_diffuse")
	if ground != null:
		mat.albedo_texture = ground
		mat.uv1_triplanar = true
		mat.uv1_world_triplanar = true
		mat.uv1_scale = Vector3(0.55, 0.55, 0.55)
	var normal: Texture2D = _tex("ground_normal")
	if normal != null:
		mat.normal_enabled = true
		mat.normal_texture = normal
		mat.normal_scale = 1.0
	return mat


func _quad(width: float, height: float) -> ArrayMesh:
	var key := "%.2f:%.2f" % [width, height]
	if _quad_cache.has(key):
		return _quad_cache[key]
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hx := width * 0.5
	var verts := [
		Vector3(-hx, 0, 0), Vector3(hx, 0, 0), Vector3(hx, height, 0),
		Vector3(-hx, 0, 0), Vector3(hx, height, 0), Vector3(-hx, height, 0),
	]
	var uvs := [Vector2(0, 1), Vector2(1, 1), Vector2(1, 0), Vector2(0, 1), Vector2(1, 0), Vector2(0, 0)]
	for i in 6:
		st.set_normal(Vector3.FORWARD)
		st.set_uv(uvs[i])
		st.add_vertex(verts[i])
	var mesh := st.commit()
	_quad_cache[key] = mesh
	return mesh


func load_recipe(path: String) -> Dictionary:
	if _recipe_cache.has(path):
		return _recipe_cache[path]
	if not FileAccess.file_exists(path):
		return {}
	var file := FileAccess.open(path, FileAccess.READ)
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	var recipe: Dictionary = parsed if typeof(parsed) == TYPE_DICTIONARY else {}
	_recipe_cache[path] = recipe
	return recipe


func build_from_recipe(recipe: Dictionary) -> Node3D:
	var species: String = str(recipe.get("species", ""))
	var glb := _instantiate_glb(_glb_path_for(species))
	if glb != null:
		_normalize_glb(glb, species)
		return glb
	match species:
		"rock":
			return _build_rock(recipe)
		"grass_clump":
			return _build_grass_clump(recipe)
		"bush":
			return _build_bush_fallback(recipe)
		_:
			return _build_tree_cached(recipe)


func build_from_recipe_path(path: String, recipe: Dictionary) -> Node3D:
	## Prefer cached templates so each tree isn't rebuilt from scratch.
	if path != "" and _template_cache.has(path):
		return (_template_cache[path] as Node3D).duplicate() as Node3D
	var node := build_from_recipe(recipe)
	if path != "":
		_template_cache[path] = node.duplicate()
	return node


func _normalize_glb(node: Node3D, species: String) -> void:
	var scale := 1.0
	match species:
		"bush":
			scale = 1.25
		"rock":
			scale = 1.4
	node.scale = Vector3.ONE * scale
	for child in node.find_children("*", "GeometryInstance3D", true, false):
		(child as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


func _species_tint(species: String, kind: String, recipe: Dictionary) -> Color:
	var tint_v: Variant = recipe.get("tint", null)
	if typeof(tint_v) == TYPE_ARRAY and tint_v.size() >= 3:
		return Color(float(tint_v[0]), float(tint_v[1]), float(tint_v[2]))
	match species:
		"pine":
			return Color(0.26, 0.44, 0.20)
		"birch":
			return Color(0.62, 0.78, 0.36)
		"willow":
			return Color(0.44, 0.66, 0.28)
		"round":
			return Color(0.48, 0.68, 0.28)
		"bush":
			return Color(0.40, 0.58, 0.24)
		_:
			return Color(0.46, 0.66, 0.26) if kind == "broad" else Color(0.30, 0.48, 0.22)


func _build_tree_cached(recipe: Dictionary) -> Node3D:
	var id: String = str(recipe.get("id", ""))
	if id != "" and _template_cache.has(id):
		return (_template_cache[id] as Node3D).duplicate() as Node3D
	var built := _build_tree(recipe)
	if id != "":
		_template_cache[id] = built.duplicate()
	return built


func _build_tree(recipe: Dictionary) -> Node3D:
	var root := Node3D.new()
	var species: String = str(recipe.get("species", "oak"))
	var bark := _bark_material()
	if species == "birch":
		bark = bark.duplicate() as StandardMaterial3D
		bark.albedo_color = Color(0.9, 0.88, 0.84)

	var branches: Variant = recipe.get("branches", [])
	var trunk_r0: float = 0.18
	if typeof(branches) == TYPE_ARRAY and branches.size() > 0:
		for b0 in branches:
			if typeof(b0) == TYPE_DICTIONARY and int(b0.get("depth", 0)) == 0:
				trunk_r0 = maxf(trunk_r0, float(b0.get("r0", 0.18)))
				break
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var flare := CylinderMesh.new()
		flare.top_radius = trunk_r0 * 0.95
		flare.bottom_radius = trunk_r0 * 1.9
		flare.height = 0.5
		flare.radial_segments = 8
		st.append_from(flare, 0, Transform3D(Basis.IDENTITY, Vector3(0, 0.18, 0)))

		# Keep trunk + a sparse set of limbs — never all 600+ segments.
		var kept: Array = []
		for b in branches:
			if typeof(b) != TYPE_DICTIONARY:
				continue
			var depth: int = int(b.get("depth", 0))
			if depth == 0:
				kept.append(b)
			elif depth == 1 and kept.size() < MAX_BRANCH_SEGS:
				kept.append(b)
		# If still short on canopy limbs, sample deeper branches sparsely.
		if kept.size() < 18:
			var step: int = maxi(1, branches.size() / 24)
			for i in range(0, branches.size(), step):
				if kept.size() >= MAX_BRANCH_SEGS:
					break
				var b2: Variant = branches[i]
				if typeof(b2) == TYPE_DICTIONARY and not kept.has(b2):
					kept.append(b2)

		for b in kept:
			var start := Vector3(float(b.get("sx", 0.0)), float(b.get("sy", 0.0)), float(b.get("sz", 0.0)))
			var endp := Vector3(float(b.get("ex", 0.0)), float(b.get("ey", 1.0)), float(b.get("ez", 0.0)))
			var delta: Vector3 = endp - start
			var length: float = delta.length()
			if length < 0.05:
				continue
			var cyl := CylinderMesh.new()
			cyl.top_radius = maxf(0.02, float(b.get("r1", 0.05)))
			cyl.bottom_radius = maxf(0.03, float(b.get("r0", 0.08)))
			cyl.height = length
			cyl.radial_segments = 5
			var mid: Vector3 = (start + endp) * 0.5
			var basis := Basis()
			var dir: Vector3 = delta / length
			if absf(dir.dot(Vector3.UP)) <= 0.999:
				var axis: Vector3 = Vector3.UP.cross(dir).normalized()
				var angle: float = acos(clampf(Vector3.UP.dot(dir), -1.0, 1.0))
				basis = Basis(axis, angle)
			st.append_from(cyl, 0, Transform3D(basis, mid))
		st.generate_normals()
		var wood := MeshInstance3D.new()
		wood.mesh = st.commit()
		wood.material_override = bark
		wood.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(wood)

	var leaf_tex_key: String = "leaf_card"
	if typeof(recipe.get("materials", {})) == TYPE_DICTIONARY:
		leaf_tex_key = str(recipe.get("materials", {}).get("leaf", "leaf_card"))
	var leaf_tex: Texture2D = _tex(leaf_tex_key)
	if leaf_tex == null:
		leaf_tex = _tex("leaf_card")
	if leaf_tex == null:
		leaf_tex = _tex("pine_card")
	var leaves: Variant = recipe.get("leaves", [])
	if typeof(leaves) == TYPE_ARRAY and leaves.size() > 0 and leaf_tex != null:
		var kind: String = str(leaves[0].get("kind", "broad")) if typeof(leaves[0]) == TYPE_DICTIONARY else "broad"
		# Fewer, larger cards = readable canopy without killing FPS.
		var qw: float = 1.55 if kind == "broad" else 1.05
		var qh: float = 1.35 if kind == "broad" else 1.55
		var step: int = maxi(1, int(ceil(float(leaves.size()) / float(MAX_LEAF_CARDS))))
		var picked: Array = []
		for i in range(0, leaves.size(), step):
			if picked.size() >= MAX_LEAF_CARDS:
				break
			if typeof(leaves[i]) == TYPE_DICTIONARY:
				picked.append(leaves[i])
		var multi := MultiMesh.new()
		multi.transform_format = MultiMesh.TRANSFORM_3D
		multi.mesh = _quad(qw, qh)
		multi.instance_count = picked.size() * LEAF_CROSSES
		for i in picked.size():
			var leaf: Dictionary = picked[i]
			var origin := Vector3(float(leaf.get("x", 0.0)), float(leaf.get("y", 0.0)), float(leaf.get("z", 0.0)))
			origin.y -= qh * 0.25 * float(leaf.get("scale", 1.0))
			var yaw0: float = float(leaf.get("yaw", 0.0))
			var pitch: float = float(leaf.get("pitch", 0.0)) * 0.55
			var s: float = float(leaf.get("scale", 1.0)) * 1.35
			for c in LEAF_CROSSES:
				var basis := Basis.from_euler(Vector3(pitch, yaw0 + float(c) * PI * 0.5, 0.0))
				basis = basis.scaled(Vector3.ONE * s)
				multi.set_instance_transform(i * LEAF_CROSSES + c, Transform3D(basis, origin))
		var node := MultiMeshInstance3D.new()
		node.multimesh = multi
		var tint := _species_tint(species, kind, recipe)
		node.material_override = _alpha_material(leaf_tex, 0.92, tint)
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(node)

	return root


func _build_bush_fallback(recipe: Dictionary) -> Node3D:
	var root := Node3D.new()
	var leaf_tex: Texture2D = _tex("leaf_card")
	if leaf_tex == null:
		return root
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.mesh = _quad(1.0, 0.9)
	multi.instance_count = 14
	for i in 14:
		var az: float = float(i) * 0.9
		var r: float = 0.12 + (float(i % 4) * 0.1)
		var y: float = 0.12 + float(i % 3) * 0.16
		var origin := Vector3(cos(az) * r, y, sin(az) * r)
		var basis := Basis.from_euler(Vector3(0.15, az, 0.05)).scaled(Vector3.ONE * (0.85 + float(i % 3) * 0.12))
		multi.set_instance_transform(i, Transform3D(basis, origin))
	var node := MultiMeshInstance3D.new()
	node.multimesh = multi
	node.material_override = _alpha_material(leaf_tex, 0.92, Color(0.48, 0.66, 0.28))
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(node)
	return root


func _build_grass_clump(recipe: Dictionary) -> Node3D:
	var root := Node3D.new()
	var tex: Texture2D = _tex("grass_card")
	if tex == null:
		tex = _tex("grass_diffuse")
	var blades: Variant = recipe.get("blades", [])
	if typeof(blades) != TYPE_ARRAY or blades.is_empty() or tex == null:
		return root
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.mesh = _quad(0.28, 0.75)
	var count: int = mini(blades.size(), 8)
	multi.instance_count = count
	for i in count:
		var blade: Dictionary = blades[i]
		var h: float = float(blade.get("height", 0.7))
		var origin := Vector3(float(blade.get("x", 0.0)), float(blade.get("y", 0.0)), float(blade.get("z", 0.0)))
		var basis := Basis.from_euler(Vector3(float(blade.get("pitch", 0.0)), float(blade.get("yaw", 0.0)), float(blade.get("roll", 0.0))))
		var s: float = float(blade.get("scale", 1.0))
		basis = basis.scaled(Vector3(s, s * (h / 0.7), s))
		multi.set_instance_transform(i, Transform3D(basis, origin))
	var node := MultiMeshInstance3D.new()
	node.multimesh = multi
	node.material_override = _alpha_material(tex, 0.92, Color(0.6, 0.78, 0.34))
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(node)
	return root


func build_grass_field(items: Array, recipe: Dictionary, rng: RandomNumberGenerator, limit: int = 400) -> MultiMeshInstance3D:
	var tex: Texture2D = _tex("grass_card")
	if tex == null:
		tex = _tex("grass_diffuse")
	var node := MultiMeshInstance3D.new()
	if tex == null or items.is_empty():
		return node
	var blade_count: int = 4
	var count: int = mini(items.size(), limit)
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.mesh = _quad(0.3, 0.8)
	multi.instance_count = count * blade_count
	var idx := 0
	for i in count:
		var item: Dictionary = items[i]
		var base := Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0)))
		var yaw0: float = float(item.get("yaw", 0.0))
		var s0: float = float(item.get("scale", 1.0)) * rng.randf_range(0.9, 1.25)
		for b in blade_count:
			var az: float = yaw0 + float(b) * 2.39996
			var r: float = 0.22 * sqrt(rng.randf())
			var origin := base + Vector3(cos(az) * r, 0.0, sin(az) * r)
			var basis := Basis.from_euler(Vector3(rng.randf_range(-0.08, 0.18), az, 0.0))
			var hs: float = s0 * rng.randf_range(0.85, 1.2)
			basis = basis.scaled(Vector3(hs, hs * rng.randf_range(0.9, 1.2), hs))
			multi.set_instance_transform(idx, Transform3D(basis, origin))
			idx += 1
	multi.instance_count = idx
	node.multimesh = multi
	node.material_override = _alpha_material(tex, 0.92, Color(0.58, 0.76, 0.32))
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return node


func _build_rock(recipe: Dictionary) -> Node3D:
	var root := Node3D.new()
	var verts: Variant = recipe.get("vertices", [])
	var faces: Variant = recipe.get("faces", [])
	if typeof(verts) != TYPE_ARRAY or typeof(faces) != TYPE_ARRAY or verts.is_empty():
		return root
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for face in faces:
		if typeof(face) != TYPE_ARRAY or face.size() < 3:
			continue
		for idx in face:
			var v: Variant = verts[int(idx)]
			if typeof(v) != TYPE_ARRAY or v.size() < 3:
				continue
			var p := Vector3(float(v[0]), float(v[1]), float(v[2]))
			st.set_uv(Vector2(p.x, p.z) * 0.6)
			st.add_vertex(p)
	st.generate_normals()
	var mesh := MeshInstance3D.new()
	mesh.mesh = st.commit()
	mesh.material_override = _rock_material()
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.rotation.y = float(recipe.get("yaw", 0.0))
	root.add_child(mesh)
	return root


func pick_recipe_path(manifest: Dictionary, species: String, rng: RandomNumberGenerator) -> String:
	var objects: Variant = manifest.get("objects", {})
	if typeof(objects) != TYPE_DICTIONARY:
		return ""
	var listed: Variant = objects.get(species, [])
	if typeof(listed) != TYPE_ARRAY or listed.is_empty():
		return ""
	var name: String = str(listed[rng.randi() % listed.size()])
	return "res://assets/objects/" + name


func build_tree_batch(species: String, items: Array, rng: RandomNumberGenerator) -> Node3D:
	## Chunk MultiMesh forest (industry practice: one draw per species×chunk).
	var root := Node3D.new()
	root.name = "Batch_%s" % species
	if items.is_empty():
		return root
	var tint := _species_tint(species, "needle" if species == "pine" else "broad", {"species": species})
	var bark := _bark_material()
	if species == "birch":
		bark = bark.duplicate() as StandardMaterial3D
		bark.albedo_color = Color(0.9, 0.88, 0.84)

	var trunk_mesh := CylinderMesh.new()
	trunk_mesh.top_radius = 0.08 if species != "pine" else 0.07
	trunk_mesh.bottom_radius = 0.18 if species != "pine" else 0.14
	trunk_mesh.height = 1.0
	trunk_mesh.radial_segments = 6
	var trunk_mm := MultiMesh.new()
	trunk_mm.transform_format = MultiMesh.TRANSFORM_3D
	trunk_mm.mesh = trunk_mesh
	trunk_mm.instance_count = items.size()

	var leaf_tex: Texture2D = _tex("pine_card" if species == "pine" else "leaf_card")
	if leaf_tex == null:
		leaf_tex = _tex("leaf_card")
	var qh: float = 2.4 if species != "pine" else 2.8
	var qw: float = 2.2 if species != "pine" else 1.6
	var leaf_mm := MultiMesh.new()
	leaf_mm.transform_format = MultiMesh.TRANSFORM_3D
	leaf_mm.mesh = _quad(qw, qh)
	leaf_mm.instance_count = items.size() * 2

	for i in items.size():
		var item: Dictionary = items[i]
		var pos := Vector3(float(item.get("x", 0.0)), float(item.get("y", 0.0)), float(item.get("z", 0.0)))
		var yaw: float = float(item.get("yaw", 0.0))
		var s: float = float(item.get("scale", 1.0)) * rng.randf_range(0.9, 1.12)
		var trunk_h: float = (3.8 if species == "pine" else 3.2) * s
		var trunk_basis := Basis.from_euler(Vector3(0, yaw, 0)).scaled(Vector3(s, trunk_h, s))
		trunk_mm.set_instance_transform(i, Transform3D(trunk_basis, pos + Vector3(0, trunk_h * 0.5, 0)))
		var crown_y: float = trunk_h * (0.72 if species != "pine" else 0.55)
		for c in 2:
			var lb := Basis.from_euler(Vector3(0.1, yaw + float(c) * PI * 0.5, 0)).scaled(Vector3.ONE * s)
			leaf_mm.set_instance_transform(i * 2 + c, Transform3D(lb, pos + Vector3(0, crown_y, 0)))

	var trunk_node := MultiMeshInstance3D.new()
	trunk_node.multimesh = trunk_mm
	trunk_node.material_override = bark
	trunk_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(trunk_node)
	if leaf_tex != null:
		var leaf_node := MultiMeshInstance3D.new()
		leaf_node.multimesh = leaf_mm
		leaf_node.material_override = _alpha_material(leaf_tex, 0.92, tint)
		leaf_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(leaf_node)
	return root
