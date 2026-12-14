class_name ArchitectureFactory
extends RefCounted
## Enterable buildings with real StaticBody physics and cheap materials.
## Ground floor has door cutouts; upper stories are simple shells (FPS-friendly).

var _tex: Dictionary = {}
var _mat_cache: Dictionary = {}


func setup(texture_manifest: Dictionary) -> void:
	_tex = texture_manifest
	_mat_cache.clear()


func build_building(recipe: Dictionary) -> Node3D:
	var root := Node3D.new()
	root.name = str(recipe.get("id", "building"))
	var palette: Dictionary = recipe.get("palette", {}) if typeof(recipe.get("palette", {})) == TYPE_DICTIONARY else {}
	var wall_key: String = str(recipe.get("wall_material", "brick" if bool(recipe.get("urban", false)) else "plaster"))
	var roof_key: String = str(recipe.get("roof_material", "roof"))
	var floor_key: String = str(recipe.get("floor_material", "wood"))
	var tint := _html(str(palette.get("exterior", "#ffffff")), Color.WHITE)
	var ext_mat := _cheap_pbr(wall_key, tint)
	# Interior walls deliberately lighter/warmer than exterior so rooms read on entry.
	var int_tint := _html(str(palette.get("interior", "#f2ebe0")), Color(0.95, 0.92, 0.88))
	var int_mat := _cheap_pbr("plaster", int_tint.lightened(0.08))
	var floor_tint := _html(str(palette.get("floor", "#a07850")), Color(0.63, 0.47, 0.31))
	var floor_mat := _cheap_pbr(floor_key, floor_tint.darkened(0.05))
	var roof_mat := _cheap_pbr(roof_key, _html(str(palette.get("roof", "#6b4a3a")), Color(0.42, 0.29, 0.23)))
	var trim_mat := _flat(_html(str(palette.get("trim", "#f4efe6")), Color(0.95, 0.93, 0.9)), 0.72)
	var foundation_mat := _cheap_pbr("concrete", Color(0.75, 0.75, 0.72))

	_build_foundation(root, recipe, foundation_mat)
	if bool(recipe.get("exterior_only", false)):
		_build_shell_floor(root, recipe, floor_mat)
		_build_simple_shell(root, recipe, ext_mat)
	else:
		_build_floors(root, recipe, floor_mat)
		_build_ground_walls(root, recipe, ext_mat, int_mat, trim_mat)
		_build_upper_shell(root, recipe, ext_mat)
		_build_ceilings(root, recipe, int_mat)
		_build_furniture(root, recipe)
		_build_interior_props(root, recipe)
		_build_interior_light(root, recipe)
	_build_roof(root, recipe, roof_mat)
	_build_roof_courses(root, recipe, roof_mat)
	_build_facade_details(root, recipe, trim_mat, tint)
	_build_brick_banding(root, recipe, tint, wall_key)
	_build_window_glow(root, recipe)
	if bool(recipe.get("urban", false)):
		_build_urban_accents(root, recipe, _html(str(palette.get("accent", "#4a6fa5")), Color(0.3, 0.45, 0.65)))
	return root


func _html(value: String, fallback: Color) -> Color:
	if value.begins_with("#") and value.length() >= 7:
		return Color.html(value)
	return fallback


func _load_tex(key: String) -> Texture2D:
	var path: String = str(_tex.get(key, ""))
	if path != "" and ResourceLoader.exists(path):
		return load(path) as Texture2D
	return null


func _flat(colour: Color, roughness: float = 0.88, metallic: float = 0.0) -> StandardMaterial3D:
	var cache_key := "flat:%s:%.2f:%.2f" % [colour.to_html(false), roughness, metallic]
	if _mat_cache.has(cache_key):
		return _mat_cache[cache_key]
	var mat := StandardMaterial3D.new()
	mat.albedo_color = colour
	mat.roughness = roughness
	mat.metallic = metallic
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	_mat_cache[cache_key] = mat
	return mat


func _cheap_pbr(kind: String, tint: Color) -> StandardMaterial3D:
	## Albedo + optional normal/rough maps (still Compat-cheap; no triplanar/GI).
	var cache_key := "cheap2:%s:%s" % [kind, tint.to_html(false)]
	if _mat_cache.has(cache_key):
		return _mat_cache[cache_key]
	var mat := StandardMaterial3D.new()
	# Slight albedo bias so tinted walls don't wash out under Compat ACES.
	mat.albedo_color = tint if kind == "roof" else tint.lerp(Color(0.92, 0.9, 0.86), 0.06)
	mat.roughness = 0.88
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	var diffuse_key := ""
	var normal_key := ""
	var rough_key := ""
	var uv_scale := 2.2
	var n_scale := 0.55
	match kind:
		"brick":
			diffuse_key = "brick_diffuse"
			normal_key = "brick_normal"
			rough_key = "brick_rough"
			uv_scale = 3.0
			mat.roughness = 0.80
			mat.albedo_color = tint.darkened(0.04)
			n_scale = 1.05
		"plaster":
			diffuse_key = "plaster_diffuse"
			normal_key = "plaster_normal"
			rough_key = "plaster_rough"
			uv_scale = 1.5
			mat.roughness = 0.92
			n_scale = 0.45
		"concrete":
			diffuse_key = "concrete_diffuse"
			normal_key = "concrete_normal"
			rough_key = "concrete_rough"
			uv_scale = 1.9
			mat.roughness = 0.9
			n_scale = 0.6
		"asphalt":
			diffuse_key = "asphalt_diffuse"
			normal_key = "asphalt_normal"
			rough_key = "asphalt_rough"
			uv_scale = 3.2
			mat.roughness = 0.96
			mat.albedo_color = tint.darkened(0.08)
			n_scale = 0.7
		"paving":
			diffuse_key = "paving_diffuse"
			normal_key = "paving_normal"
			uv_scale = 2.5
			mat.roughness = 0.88
			n_scale = 0.65
		"roof":
			diffuse_key = "roof_diffuse"
			normal_key = "roof_normal"
			rough_key = "roof_rough"
			uv_scale = 3.6
			mat.roughness = 0.74
			mat.albedo_color = tint.darkened(0.06)
			n_scale = 1.15
		"wood":
			diffuse_key = "wood_floor_diffuse"
			normal_key = "wood_floor_normal"
			uv_scale = 2.0
			mat.roughness = 0.7
			n_scale = 0.7
			if _load_tex(diffuse_key) == null:
				diffuse_key = "bark_diffuse"
				normal_key = ""
		_:
			diffuse_key = "concrete_diffuse"
			normal_key = "concrete_normal"
	var albedo := _load_tex(diffuse_key)
	if albedo != null:
		mat.albedo_texture = albedo
		mat.uv1_scale = Vector3(uv_scale, uv_scale, uv_scale)
	var ntex := _load_tex(normal_key) if normal_key != "" else null
	if ntex != null:
		mat.normal_enabled = true
		mat.normal_texture = ntex
		mat.normal_scale = n_scale
	var rtex := _load_tex(rough_key) if rough_key != "" else null
	if rtex != null:
		mat.roughness_texture = rtex
		mat.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	_mat_cache[cache_key] = mat
	return mat


func _add_box(parent: Node3D, size: Vector3, pos: Vector3, mat: Material, with_collision: bool = false) -> MeshInstance3D:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	mesh.mesh = box
	mesh.position = pos
	mesh.material_override = mat
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mesh)
	if with_collision:
		# StaticBody as mesh child inherits full transform chain (works before parenting completes).
		var body := StaticBody3D.new()
		body.collision_layer = 1
		body.collision_mask = 0
		var shape := CollisionShape3D.new()
		var box_shape := BoxShape3D.new()
		box_shape.size = size
		shape.shape = box_shape
		body.add_child(shape)
		mesh.add_child(body)
	return mesh


func _build_foundation(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var facade: Dictionary = recipe.get("facade", {}) if typeof(recipe.get("facade", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	# Slightly sunk slab — walkable floor sits above this.
	_add_box(root, Vector3(w + 0.3, 0.28, d + 0.3), Vector3(w * 0.5, -0.16, d * 0.5), mat, true)
	var door_x: float = w * 0.5
	for op in recipe.get("openings", []):
		if typeof(op) == TYPE_DICTIONARY and str(op.get("kind", "")) == "door" and str(op.get("wall_id", "")) == "ext-s":
			door_x = float(op.get("offset", w * 0.5))
			break
	# Visual stoop / porch only — never with_collision (TownPadPhysics door clearance).
	_build_porch(root, facade, door_x, mat)


func _build_shell_floor(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	_add_box(root, Vector3(w - 0.1, 0.1, d - 0.1), Vector3(w * 0.5, 0.05, d * 0.5), mat, true)


func _build_simple_shell(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var h: float = float(recipe.get("interior_height", 2.7))
	var t := 0.22
	_add_box(root, Vector3(w, h, t), Vector3(w * 0.5, h * 0.5, -t * 0.5), mat, true)
	_add_box(root, Vector3(w, h, t), Vector3(w * 0.5, h * 0.5, d + t * 0.5), mat, true)
	_add_box(root, Vector3(t, h, d), Vector3(-t * 0.5, h * 0.5, d * 0.5), mat, true)
	_add_box(root, Vector3(t, h, d), Vector3(w + t * 0.5, h * 0.5, d * 0.5), mat, true)


func _build_upper_shell(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var stories: int = int(recipe.get("stories", 1))
	var floor_h: float = float(recipe.get("floor_height", 3.05))
	if stories <= 1:
		return
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var ground_h: float = minf(float(recipe.get("interior_height", floor_h)), floor_h)
	var upper_h: float = maxf(0.5, float(recipe.get("interior_height", floor_h)) - ground_h)
	var t := 0.22
	var y0: float = ground_h
	# Four solid upper walls — no window cutouts (cheap + sealed).
	_add_box(root, Vector3(w, upper_h, t), Vector3(w * 0.5, y0 + upper_h * 0.5, -t * 0.5), mat, true)
	_add_box(root, Vector3(w, upper_h, t), Vector3(w * 0.5, y0 + upper_h * 0.5, d + t * 0.5), mat, true)
	_add_box(root, Vector3(t, upper_h, d), Vector3(-t * 0.5, y0 + upper_h * 0.5, d * 0.5), mat, true)
	_add_box(root, Vector3(t, upper_h, d), Vector3(w + t * 0.5, y0 + upper_h * 0.5, d * 0.5), mat, true)
	# Floor slab between stories.
	_add_box(root, Vector3(w - 0.2, 0.12, d - 0.2), Vector3(w * 0.5, ground_h, d * 0.5), mat, false)
	# Fake upper windows (visual only).
	var win := _flat(Color(0.35, 0.45, 0.55), 0.2)
	for i in 2:
		var x: float = w * (0.3 + float(i) * 0.4)
		_add_box(root, Vector3(0.9, 1.0, 0.04), Vector3(x, y0 + 1.4, -t * 0.5 - 0.02), win, false)
		_add_box(root, Vector3(0.9, 1.0, 0.04), Vector3(x, y0 + 1.4, d + t * 0.5 + 0.02), win, false)


func _build_urban_accents(root: Node3D, recipe: Dictionary, accent: Color) -> void:
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var style: String = str(recipe.get("style", ""))
	if style == "shop":
		_add_box(root, Vector3(w * 0.92, 0.12, 1.0), Vector3(w * 0.5, 2.55, -0.45), _flat(accent, 0.65), false)
		# Signboard for variety.
		_add_box(root, Vector3(w * 0.55, 0.45, 0.08), Vector3(w * 0.5, 2.95, -0.55), _flat(accent.darkened(0.15), 0.7), false)


func _build_floors(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var rooms: Variant = recipe.get("rooms", [])
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	# Always a solid continuous floor so physics works even if rooms are weird.
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	_add_box(root, Vector3(w - 0.05, 0.1, d - 0.05), Vector3(w * 0.5, 0.05, d * 0.5), mat, true)
	if typeof(rooms) != TYPE_ARRAY:
		return
	for room in rooms:
		if typeof(room) != TYPE_DICTIONARY:
			continue
		var rect: Dictionary = room.get("rect", {})
		var finish: String = str(room.get("floor_finish", "wood"))
		var use_mat: Material = mat
		if finish == "tile" or finish == "concrete":
			use_mat = _cheap_pbr("concrete", Color(0.78, 0.78, 0.76))
		_add_box(
			root,
			Vector3(float(rect.get("width", 1.0)), 0.04, float(rect.get("depth", 1.0))),
			Vector3(
				float(rect.get("x", 0.0)) + float(rect.get("width", 1.0)) * 0.5,
				0.1,
				float(rect.get("z", 0.0)) + float(rect.get("depth", 1.0)) * 0.5
			),
			use_mat,
			false
		)


func _build_ceilings(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var h: float = minf(float(recipe.get("interior_height", 2.7)), float(recipe.get("floor_height", 2.7)))
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	_add_box(root, Vector3(w - 0.15, 0.06, d - 0.15), Vector3(w * 0.5, h - 0.03, d * 0.5), mat, false)


func _build_ground_walls(root: Node3D, recipe: Dictionary, exterior: Material, interior: Material, trim: Material) -> void:
	var walls: Variant = recipe.get("walls", [])
	var openings: Variant = recipe.get("openings", [])
	if typeof(walls) != TYPE_ARRAY:
		return
	var ops: Array = openings if typeof(openings) == TYPE_ARRAY else []
	var facade: Dictionary = recipe.get("facade", {}) if typeof(recipe.get("facade", {})) == TYPE_DICTIONARY else {}
	var default_mullion: String = str(facade.get("window_mullion", "cross"))
	var ground_h: float = minf(float(recipe.get("interior_height", 2.7)), float(recipe.get("floor_height", 3.05)))
	for wall in walls:
		if typeof(wall) != TYPE_DICTIONARY:
			continue
		# Only build ground-floor height for cutout walls.
		var wall_copy: Dictionary = wall.duplicate(true)
		wall_copy["height"] = ground_h
		var wall_ops: Array = []
		for op in ops:
			if typeof(op) != TYPE_DICTIONARY:
				continue
			if str(op.get("wall_id", "")) != str(wall.get("id", "")):
				continue
			# Ignore upper-story openings on the ground pass.
			if float(op.get("sill", 0.0)) >= ground_h - 0.05:
				continue
			var op_copy: Dictionary = op.duplicate(true)
			if str(op_copy.get("kind", "")) == "window" and not op_copy.has("mullion"):
				op_copy["mullion"] = default_mullion
			wall_ops.append(op_copy)
		var mat: Material = exterior if str(wall.get("kind", "")) == "exterior" else interior
		root.add_child(_build_wall(wall_copy, wall_ops, mat, trim))


func _build_wall(wall: Dictionary, openings: Array, mat: Material, trim: Material) -> Node3D:
	var group := Node3D.new()
	var x1: float = float(wall.get("x1", 0.0))
	var z1: float = float(wall.get("z1", 0.0))
	var x2: float = float(wall.get("x2", 1.0))
	var z2: float = float(wall.get("z2", 0.0))
	var thickness: float = float(wall.get("thickness", 0.18))
	var height: float = float(wall.get("height", 2.7))
	var vertical: bool = absf(x2 - x1) < 0.01
	var length: float = Vector2(x2 - x1, z2 - z1).length()
	group.position = Vector3(x1, float(wall.get("base_y", 0.0)), z1)
	group.rotation.y = -PI * 0.5 if vertical else 0.0
	if str(wall.get("kind", "")) == "exterior":
		var out: String = str(wall.get("outward", ""))
		if vertical:
			group.position.x += (-thickness * 0.5) if out == "w" else (thickness * 0.5)
		else:
			group.position.z += (thickness * 0.5) if out == "n" else (-thickness * 0.5)

	var pieces: Array = _wall_pieces(length, height, openings)
	for p in pieces:
		var w: float = float(p.x1) - float(p.x0)
		var h: float = float(p.y1) - float(p.y0)
		if w <= 0.001 or h <= 0.001:
			continue
		_add_box(group, Vector3(w, h, thickness), Vector3(float(p.x0) + w * 0.5, float(p.y0) + h * 0.5, 0.0), mat, true)

	for op in openings:
		if typeof(op) != TYPE_DICTIONARY:
			continue
		_add_opening_fill(group, op, thickness, trim)
	return group


func _wall_pieces(length: float, height: float, openings: Array) -> Array:
	var pieces: Array = []
	var sorted_ops: Array = openings.duplicate()
	sorted_ops.sort_custom(func(a, b): return float(a.get("offset", 0.0)) < float(b.get("offset", 0.0)))
	var ys: Array = [0.0, height]
	for op in sorted_ops:
		var sill: float = float(op.get("sill", 0.0))
		var oh: float = float(op.get("height", 1.2))
		ys.append(sill)
		ys.append(minf(height, sill + oh))
	ys.sort()
	var uniq: Array = []
	for y in ys:
		if uniq.is_empty() or absf(float(y) - float(uniq.back())) > 0.02:
			uniq.append(float(y))
	for bi in range(uniq.size() - 1):
		var y0: float = float(uniq[bi])
		var y1: float = float(uniq[bi + 1])
		if y1 - y0 < 0.03:
			continue
		var cursor: float = 0.0
		var band_ops: Array = []
		for op in sorted_ops:
			var sill: float = float(op.get("sill", 0.0))
			var top: float = sill + float(op.get("height", 1.2))
			if sill < y1 - 0.01 and top > y0 + 0.01:
				band_ops.append(op)
		band_ops.sort_custom(func(a, b): return float(a.get("offset", 0.0)) < float(b.get("offset", 0.0)))
		for op in band_ops:
			var pad: float = 0.12 if str(op.get("kind", "")) == "door" else 0.02
			var a: float = clampf(float(op.get("offset", 0.0)) - float(op.get("width", 1.0)) * 0.5 - pad, 0.0, length)
			var b: float = clampf(float(op.get("offset", 0.0)) + float(op.get("width", 1.0)) * 0.5 + pad, 0.0, length)
			if a > cursor + 0.001:
				pieces.append({"x0": cursor, "x1": a, "y0": y0, "y1": y1})
			cursor = maxf(cursor, b)
		if cursor < length - 0.001:
			pieces.append({"x0": cursor, "x1": length, "y0": y0, "y1": y1})
	return pieces


func _build_porch(root: Node3D, facade: Dictionary, door_x: float, mat: Material) -> void:
	# All porch geometry is visual-only (with_collision=false) so TownPadPhysics door clearance stays open.
	var porch_w: float = float(facade.get("porch_width", 1.8))
	var porch_d: float = float(facade.get("porch_depth", 0.9))
	var steps: int = clampi(int(facade.get("porch_steps", 2)), 1, 3)
	var step_h := 0.07
	for i in steps:
		var t: float = 1.0 - float(i) / float(steps) * 0.38
		var sw: float = porch_w * lerpf(0.92, 1.0, t)
		var sd: float = porch_d * t
		var y: float = float(i) * step_h + step_h * 0.5
		var z: float = -sd * 0.5 - float(i) * 0.04
		_add_box(root, Vector3(sw, step_h, sd), Vector3(door_x, y, z), mat, false)
	if not bool(facade.get("porch_posts", true)):
		return
	var post_h: float = 2.05
	var post_s := 0.09
	var post_z: float = -porch_d * 0.72
	var post_y: float = float(steps) * step_h + post_h * 0.5
	var half_w: float = porch_w * 0.42
	var wood := _flat(Color(0.42, 0.3, 0.2), 0.82)
	_add_box(root, Vector3(post_s, post_h, post_s), Vector3(door_x - half_w, post_y, post_z), wood, false)
	_add_box(root, Vector3(post_s, post_h, post_s), Vector3(door_x + half_w, post_y, post_z), wood, false)
	# Beam / lintel across posts — outside the doorway volume.
	var beam_y: float = float(steps) * step_h + post_h + 0.05
	_add_box(root, Vector3(porch_w * 0.9, 0.1, 0.1), Vector3(door_x, beam_y, post_z), wood, false)
	# Small footings under posts (still no collision).
	var foot_y: float = float(steps) * step_h + 0.03
	_add_box(root, Vector3(0.16, 0.06, 0.16), Vector3(door_x - half_w, foot_y, post_z), mat, false)
	_add_box(root, Vector3(0.16, 0.06, 0.16), Vector3(door_x + half_w, foot_y, post_z), mat, false)


func _add_opening_fill(group: Node3D, op: Dictionary, thickness: float, trim: Material) -> void:
	var kind: String = str(op.get("kind", "window"))
	var offset: float = float(op.get("offset", 0.0))
	var width: float = float(op.get("width", 1.0))
	var height: float = float(op.get("height", 1.2))
	var sill: float = float(op.get("sill", 0.0))
	var jam: float = float(op.get("trim", 0.05))
	jam = clampf(jam, 0.03, 0.14)
	_add_box(group, Vector3(jam, height, thickness * 1.05), Vector3(offset - width * 0.5 + jam * 0.5, sill + height * 0.5, 0.0), trim, false)
	_add_box(group, Vector3(jam, height, thickness * 1.05), Vector3(offset + width * 0.5 - jam * 0.5, sill + height * 0.5, 0.0), trim, false)
	_add_box(group, Vector3(width, jam, thickness * 1.05), Vector3(offset, sill + height - jam * 0.5, 0.0), trim, false)
	if kind == "window":
		_add_window_detail(group, op, thickness, trim, offset, width, height, sill, jam)
	else:
		_add_door_detail(group, op, thickness, trim, offset, width, height, sill, jam)


func _add_window_detail(
	group: Node3D, op: Dictionary, thickness: float, trim: Material,
	offset: float, width: float, height: float, sill: float, jam: float
) -> void:
	var pane_w: float = maxf(0.05, width - jam * 2.0)
	var pane_h: float = maxf(0.05, height - jam * 2.0)
	var face_z: float = -thickness * 0.42
	# Projecting exterior sill with real depth.
	if sill > 0.05:
		_add_box(group, Vector3(width, jam, thickness * 1.05), Vector3(offset, sill + jam * 0.5, 0.0), trim, false)
		_add_box(
			group,
			Vector3(width + 0.1, 0.055, thickness * 0.55 + 0.1),
			Vector3(offset, sill - 0.01, face_z - 0.02),
			trim,
			false
		)
	# Recessed glass-like pane with mild emission so windows read at distance.
	# Duplicate so we never mutate a cached _flat material.
	var glass := (_flat(Color(0.22, 0.34, 0.46), 0.08) as StandardMaterial3D).duplicate() as StandardMaterial3D
	glass.emission_enabled = true
	glass.emission = Color(0.55, 0.68, 0.82)
	glass.emission_energy_multiplier = 0.22
	_add_box(
		group,
		Vector3(pane_w, pane_h, 0.03),
		Vector3(offset, sill + height * 0.5, thickness * 0.12),
		glass,
		false
	)
	# Inner reveal lip for depth (reads as recessed wall thickness).
	_add_box(
		group,
		Vector3(pane_w + 0.04, pane_h + 0.04, 0.02),
		Vector3(offset, sill + height * 0.5, thickness * 0.22),
		_flat(Color(0.18, 0.18, 0.2), 0.9),
		false
	)
	# Mullions with depth (facade recipe or width heuristic).
	var mullion: String = str(op.get("mullion", ""))
	if mullion == "":
		mullion = "cross" if width >= 1.05 else "vertical"
	var mull_z: float = face_z + 0.02
	var mull_d := 0.05
	if mullion != "none" and (width >= 0.85 or mullion == "cross"):
		_add_box(group, Vector3(0.045, pane_h, mull_d), Vector3(offset, sill + height * 0.5, mull_z), trim, false)
	if mullion == "cross":
		_add_box(group, Vector3(pane_w, 0.045, mull_d), Vector3(offset, sill + height * 0.5, mull_z), trim, false)
	# Shutters with panel depth (visual only, flanking jambs).
	if bool(op.get("shutters", false)):
		var sh_w := 0.24
		var sh_h: float = height * 0.92
		var sh_mat := _flat(Color(0.45, 0.28, 0.18), 0.85)
		var stile_mat := _flat(Color(0.38, 0.22, 0.14), 0.88)
		var sh_z: float = face_z - 0.02
		for side in [-1.0, 1.0]:
			var sx: float = offset + side * (width * 0.5 + sh_w * 0.55)
			_add_box(group, Vector3(sh_w, sh_h, 0.07), Vector3(sx, sill + height * 0.5, sh_z), sh_mat, false)
			# Center stile for a cheap panel read.
			_add_box(group, Vector3(0.035, sh_h * 0.88, 0.08), Vector3(sx, sill + height * 0.5, sh_z - 0.01), stile_mat, false)


func _add_door_detail(
	group: Node3D, op: Dictionary, thickness: float, trim: Material,
	offset: float, width: float, height: float, sill: float, jam: float
) -> void:
	# Fully open door: leaf swung clear inside — never fill the opening with collision.
	_add_box(
		group,
		Vector3(width * 0.08, height * 0.96, 0.04),
		Vector3(offset + width * 0.5 + 0.06, sill + height * 0.48, thickness * 0.9),
		_flat(Color(0.35, 0.22, 0.12), 0.7),
		false
	)
	# Exterior lintel / header above the opening (not inside the doorway).
	var lintel_h: float = clampf(jam * 1.8, 0.08, 0.16)
	_add_box(
		group,
		Vector3(width + jam * 2.4, lintel_h, thickness * 0.55 + 0.08),
		Vector3(offset, sill + height + lintel_h * 0.55, -thickness * 0.35),
		trim,
		false
	)
	# Doorway threshold marker (visual only).
	_add_box(group, Vector3(width * 0.9, 0.03, thickness * 1.4), Vector3(offset, 0.02, 0.0), _flat(Color(0.25, 0.2, 0.15), 0.9), false)


func _build_roof(root: Node3D, recipe: Dictionary, mat: Material) -> void:
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var roof: Dictionary = recipe.get("roof", {}) if typeof(recipe.get("roof", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var h: float = float(recipe.get("interior_height", 2.7))
	var overhang: float = float(roof.get("overhang", 0.4))
	var pitch: float = float(roof.get("pitch", 0.55))
	var kind: String = str(roof.get("kind", "gable"))
	var roof_h: float = maxf(w, d) * pitch * 0.28
	if kind == "flat":
		_add_box(root, Vector3(w + overhang * 2.0, 0.16, d + overhang * 2.0), Vector3(w * 0.5, h + 0.08, d * 0.5), mat, false)
	elif kind == "hip":
		# Cheap hip: four shallow slopes as boxes.
		var hip_h: float = roof_h * 0.85
		for side in [-1.0, 1.0]:
			var mesh_z := MeshInstance3D.new()
			var box_z := BoxMesh.new()
			var span_z: float = d * 0.5 + overhang
			box_z.size = Vector3(w * 0.72 + overhang, 0.12, span_z / cos(atan2(hip_h, span_z)))
			mesh_z.mesh = box_z
			mesh_z.position = Vector3(w * 0.5, h + hip_h * 0.45, d * 0.5 + side * span_z * 0.45)
			mesh_z.rotation.x = side * -atan2(hip_h, span_z)
			mesh_z.material_override = mat
			mesh_z.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(mesh_z)
		for side in [-1.0, 1.0]:
			var mesh_x := MeshInstance3D.new()
			var box_x := BoxMesh.new()
			var span_x: float = w * 0.5 + overhang
			box_x.size = Vector3(span_x / cos(atan2(hip_h, span_x)), 0.12, d * 0.55 + overhang)
			mesh_x.mesh = box_x
			mesh_x.position = Vector3(w * 0.5 + side * span_x * 0.45, h + hip_h * 0.45, d * 0.5)
			mesh_x.rotation.z = side * atan2(hip_h, span_x)
			mesh_x.material_override = mat
			mesh_x.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(mesh_x)
	else:
		var ridge_y: float = h + roof_h
		for side in [-1.0, 1.0]:
			var mesh := MeshInstance3D.new()
			var box := BoxMesh.new()
			var depth_span: float = d * 0.5 + overhang
			box.size = Vector3(w + overhang * 2.0, 0.12, depth_span / cos(atan2(roof_h, depth_span)))
			mesh.mesh = box
			mesh.position = Vector3(w * 0.5, (h + ridge_y) * 0.5, d * 0.5 + side * depth_span * 0.5)
			mesh.rotation.x = side * -atan2(roof_h, depth_span)
			mesh.material_override = mat
			mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(mesh)
		_add_box(root, Vector3(w + overhang * 2.1, 0.1, 0.2), Vector3(w * 0.5, ridge_y + 0.03, d * 0.5), mat, false)
	if bool(roof.get("chimney", false)):
		var chim := _flat(Color(0.55, 0.48, 0.42), 0.92)
		var cx: float = w * 0.72
		var cz: float = d * 0.35
		var base_y: float = h + (0.1 if kind == "flat" else roof_h * 0.35)
		_add_box(root, Vector3(0.45, 1.15, 0.45), Vector3(cx, base_y + 0.55, cz), chim, false)
		_add_box(root, Vector3(0.55, 0.12, 0.55), Vector3(cx, base_y + 1.15, cz), chim, false)


func _build_facade_details(root: Node3D, recipe: Dictionary, trim: Material, wall_tint: Color) -> void:
	var facade: Dictionary = recipe.get("facade", {}) if typeof(recipe.get("facade", {})) == TYPE_DICTIONARY else {}
	if facade.is_empty():
		return
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var h: float = float(recipe.get("interior_height", 2.7))
	var floor_h: float = float(recipe.get("floor_height", h))
	var t := 0.22
	# Mid-floor belt course — layered profile (visual only).
	if bool(facade.get("belt_course", false)):
		var by: float = minf(floor_h, h) * 0.52
		var belt := _flat(wall_tint.lightened(0.12), 0.8)
		var belt_cap := _flat(wall_tint.lightened(0.2), 0.75)
		_add_belt_ring(root, w, d, t, by, 0.1, 0.06, belt)
		_add_belt_ring(root, w, d, t, by + 0.07, 0.04, 0.1, belt_cap)
	# Corner quoins — simple stacked boxes, no collision.
	if bool(facade.get("quoins", false)):
		var qmat := _flat(wall_tint.darkened(0.08).lerp(Color(0.9, 0.88, 0.82), 0.35), 0.78)
		var qh := 0.42
		var qw := 0.28
		var qd := 0.14
		for i in 4:
			var y: float = 0.2 + float(i) * (qh + 0.06)
			if y + qh > h:
				break
			_add_box(root, Vector3(qw, qh, qd), Vector3(qw * 0.35, y + qh * 0.5, -t * 0.5 - qd * 0.35), qmat, false)
			_add_box(root, Vector3(qw, qh, qd), Vector3(w - qw * 0.35, y + qh * 0.5, -t * 0.5 - qd * 0.35), qmat, false)
			_add_box(root, Vector3(qw, qh, qd), Vector3(qw * 0.35, y + qh * 0.5, d + t * 0.5 + qd * 0.35), qmat, false)
			_add_box(root, Vector3(qw, qh, qd), Vector3(w - qw * 0.35, y + qh * 0.5, d + t * 0.5 + qd * 0.35), qmat, false)
	# Cornice under eaves — stepped profile (2–3 layers).
	if bool(facade.get("cornice", false)):
		var layers: int = clampi(int(facade.get("cornice_layers", 3)), 2, 3)
		var base_y: float = h - 0.06
		var heights := [0.07, 0.1, 0.06]
		var depths := [0.08, 0.14, 0.2]
		var y_cursor: float = base_y
		for li in layers:
			var lh: float = float(heights[li])
			var ld: float = float(depths[li])
			_add_belt_ring(root, w, d, t, y_cursor + lh * 0.5, lh, ld, trim)
			y_cursor += lh * 0.85


func _add_belt_ring(root: Node3D, w: float, d: float, t: float, y: float, thick: float, protrude: float, mat: Material) -> void:
	_add_box(root, Vector3(w + protrude * 0.5, thick, protrude), Vector3(w * 0.5, y, -t * 0.5 - protrude * 0.45), mat, false)
	_add_box(root, Vector3(w + protrude * 0.5, thick, protrude), Vector3(w * 0.5, y, d + t * 0.5 + protrude * 0.45), mat, false)
	_add_box(root, Vector3(protrude, thick, d + protrude * 0.5), Vector3(-t * 0.5 - protrude * 0.45, y, d * 0.5), mat, false)
	_add_box(root, Vector3(protrude, thick, d + protrude * 0.5), Vector3(w + t * 0.5 + protrude * 0.45, y, d * 0.5), mat, false)


func _build_furniture(root: Node3D, recipe: Dictionary) -> void:
	var items: Variant = recipe.get("furniture", [])
	if typeof(items) != TYPE_ARRAY:
		return
	var wood := _cheap_pbr("wood", Color(0.85, 0.75, 0.6))
	for item in items:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var kind: String = str(item.get("kind", "table"))
		var w: float = float(item.get("width", 1.0))
		var d: float = float(item.get("depth", 0.6))
		var h: float = float(item.get("height", 0.5))
		var holder := Node3D.new()
		holder.position = Vector3(float(item.get("x", 0.0)), 0.0, float(item.get("z", 0.0)))
		holder.rotation.y = float(item.get("yaw", 0.0))
		root.add_child(holder)
		match kind:
			"sofa":
				_add_box(holder, Vector3(w, h * 0.55, d), Vector3(0, h * 0.28, 0), _flat(Color(0.32, 0.38, 0.44), 0.9), true)
				_add_box(holder, Vector3(w, h * 0.55, 0.18), Vector3(0, h * 0.55, -d * 0.4), _flat(Color(0.28, 0.34, 0.4), 0.9), false)
			"bed":
				_add_box(holder, Vector3(w, h * 0.45, d), Vector3(0, h * 0.22, 0), wood, true)
			"counter":
				_add_box(holder, Vector3(w, h, d), Vector3(0, h * 0.5, 0), _cheap_pbr("concrete", Color(0.7, 0.7, 0.68)), true)
			_:
				_add_box(holder, Vector3(w, maxf(0.08, h * 0.15), d), Vector3(0, h, 0), wood, true)


func _build_roof_courses(root: Node3D, recipe: Dictionary, roof_mat: Material) -> void:
	## Cheap tile/course strips so roofs aren't a single flat slab.
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var roof: Dictionary = recipe.get("roof", {}) if typeof(recipe.get("roof", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var h: float = float(recipe.get("interior_height", 2.7))
	var kind: String = str(roof.get("kind", "gable"))
	var course := _flat(Color(0.35, 0.22, 0.18), 0.72)
	if roof_mat is StandardMaterial3D:
		course = (roof_mat as StandardMaterial3D).duplicate() as StandardMaterial3D
		course.albedo_color = course.albedo_color.darkened(0.12)
	var rows: int = 3 if kind != "flat" else 2
	for i in rows:
		var t: float = (float(i) + 0.5) / float(rows)
		var y: float = h + 0.08 + t * 0.55
		var span_w: float = w + 0.5 - t * 0.35
		var span_d: float = d * (0.92 - t * 0.12)
		_add_box(root, Vector3(span_w, 0.045, 0.12), Vector3(w * 0.5, y, -0.05 - t * 0.15), course, false)
		_add_box(root, Vector3(span_w, 0.045, 0.12), Vector3(w * 0.5, y, d + 0.05 + t * 0.15), course, false)
		if kind == "hip" or kind == "flat":
			_add_box(root, Vector3(0.12, 0.045, span_d), Vector3(-0.05, y, d * 0.5), course, false)
			_add_box(root, Vector3(0.12, 0.045, span_d), Vector3(w + 0.05, y, d * 0.5), course, false)


func _build_brick_banding(root: Node3D, recipe: Dictionary, tint: Color, wall_key: String) -> void:
	## Horizontal course / stringer so brick/plaster walls don't read as flat tint slabs.
	if wall_key != "brick" and wall_key != "concrete" and wall_key != "plaster":
		return
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var t: float = float(recipe.get("wall_thickness", 0.22))
	var band := _flat(tint.darkened(0.1).lerp(Color(0.55, 0.45, 0.35), 0.25), 0.86)
	var y_levels: Array = [1.05, 2.15]
	if int(recipe.get("stories", 1)) > 1:
		y_levels.append(float(recipe.get("floor_height", 3.05)) + 0.15)
	for y in y_levels:
		_add_box(root, Vector3(w + t * 0.4, 0.07, t * 0.35), Vector3(w * 0.5, float(y), -t * 0.15), band, false)
		_add_box(root, Vector3(w + t * 0.4, 0.07, t * 0.35), Vector3(w * 0.5, float(y), d + t * 0.15), band, false)
		_add_box(root, Vector3(t * 0.35, 0.07, d + t * 0.4), Vector3(-t * 0.15, float(y), d * 0.5), band, false)
		_add_box(root, Vector3(t * 0.35, 0.07, d + t * 0.4), Vector3(w + t * 0.15, float(y), d * 0.5), band, false)


func _build_window_glow(root: Node3D, recipe: Dictionary) -> void:
	## A few warm interior window glows (Omni) — cheap, no shadows, town night/day read.
	if not bool(recipe.get("urban", false)) and str(recipe.get("style", "")) != "shop":
		if hash(str(recipe.get("id", ""))) % 3 != 0:
			return
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var glow := OmniLight3D.new()
	glow.position = Vector3(w * 0.5, 1.6, 0.35)
	glow.light_color = Color(1.0, 0.82, 0.55)
	glow.light_energy = 0.35
	glow.omni_range = 3.5
	glow.shadow_enabled = false
	root.add_child(glow)


func _build_interior_props(root: Node3D, recipe: Dictionary) -> void:
	## Cheap style-driven markers so interiors feel occupied. Never with_collision —
	## floors/walls already block; props must not clog doorways.
	var items: Variant = recipe.get("interior_props", [])
	if typeof(items) != TYPE_ARRAY or items.is_empty():
		items = _default_interior_props(recipe)
	if typeof(items) != TYPE_ARRAY:
		return
	for item in items:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var kind: String = str(item.get("kind", "table"))
		var w: float = float(item.get("width", 1.0))
		var d: float = float(item.get("depth", 0.6))
		var h: float = float(item.get("height", 0.5))
		var x: float = float(item.get("x", 0.0))
		var z: float = float(item.get("z", 0.0))
		var y_base: float = float(item.get("y", 0.0))
		var colour := _html(str(item.get("color", "#a88868")), Color(0.66, 0.53, 0.41))
		match kind:
			"rug":
				_add_box(root, Vector3(w, maxf(0.015, h), d), Vector3(x, 0.12 + h * 0.5, z), _flat(colour, 0.95), false)
			"lamp":
				var ly: float = y_base if y_base > 0.1 else 1.85
				_add_box(root, Vector3(w, h, d), Vector3(x, ly, z), _flat(colour, 0.35), false)
				_add_box(root, Vector3(0.06, maxf(0.4, ly - 0.2), 0.06), Vector3(x, ly * 0.5, z), _flat(Color(0.35, 0.3, 0.25), 0.85), false)
			"shelf":
				var shelf_mat := _flat(colour, 0.82)
				_add_box(root, Vector3(w, h, d), Vector3(x, h * 0.5, z), shelf_mat, false)
				# Two thin shelf boards for a cheap read.
				_add_box(root, Vector3(w * 1.05, 0.04, d * 0.95), Vector3(x, h * 0.35, z), shelf_mat, false)
				_add_box(root, Vector3(w * 1.05, 0.04, d * 0.95), Vector3(x, h * 0.7, z), shelf_mat, false)
			"counter":
				_add_box(root, Vector3(w, h * 0.88, d), Vector3(x, h * 0.44, z), _flat(colour, 0.8), false)
				_add_box(root, Vector3(w * 1.02, 0.06, d * 1.05), Vector3(x, h * 0.91, z), _flat(colour.lightened(0.12), 0.7), false)
			"table":
				_add_box(root, Vector3(w, 0.06, d), Vector3(x, h, z), _flat(colour, 0.75), false)
				var leg := 0.07
				var hx: float = w * 0.38
				var hz: float = d * 0.38
				for sx in [-1.0, 1.0]:
					for sz in [-1.0, 1.0]:
						_add_box(root, Vector3(leg, h, leg), Vector3(x + sx * hx, h * 0.5, z + sz * hz), _flat(colour.darkened(0.1), 0.85), false)
			"chair":
				_add_box(root, Vector3(w, 0.08, d), Vector3(x, h * 0.45, z), _flat(colour, 0.8), false)
				_add_box(root, Vector3(w * 0.9, h * 0.55, 0.08), Vector3(x, h * 0.72, z - d * 0.35), _flat(colour.darkened(0.08), 0.82), false)
				_add_box(root, Vector3(0.07, h * 0.45, 0.07), Vector3(x - w * 0.32, h * 0.22, z - d * 0.3), _flat(colour.darkened(0.12), 0.85), false)
				_add_box(root, Vector3(0.07, h * 0.45, 0.07), Vector3(x + w * 0.32, h * 0.22, z - d * 0.3), _flat(colour.darkened(0.12), 0.85), false)
			"crate":
				_add_box(root, Vector3(w, h, d), Vector3(x, y_base + h * 0.5, z), _flat(colour, 0.88), false)
				_add_box(root, Vector3(w * 1.02, 0.03, d * 1.02), Vector3(x, y_base + h + 0.015, z), _flat(colour.lightened(0.1), 0.75), false)
			_:
				_add_box(root, Vector3(w, h, d), Vector3(x, y_base + h * 0.5, z), _flat(colour, 0.85), false)


func _default_interior_props(recipe: Dictionary) -> Array:
	## Fallback when recipe has no interior_props (non-town placements).
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var w: float = float(fp.get("width", 8.0))
	var d: float = float(fp.get("depth", 7.0))
	var style: String = str(recipe.get("style", ""))
	var props: Array = [
		{"kind": "rug", "x": w * 0.5, "z": d * 0.55, "width": minf(2.2, w * 0.35), "depth": minf(1.6, d * 0.25), "height": 0.02, "color": "#5a3a3a"},
		{"kind": "lamp", "x": w * 0.5, "z": d * 0.4, "width": 0.2, "depth": 0.2, "height": 0.32, "y": 1.85, "color": "#f0e6c8"},
	]
	if style == "shop":
		props.append({"kind": "counter", "x": w * 0.5, "z": 1.2, "width": minf(w * 0.6, 4.0), "depth": 0.6, "height": 0.95, "color": "#c8c4bc"})
		props.append({"kind": "shelf", "x": 0.55, "z": d * 0.5, "width": 0.35, "depth": minf(d * 0.5, 3.0), "height": 1.65, "color": "#8a7058"})
	else:
		props.append({"kind": "table", "x": w * 0.5, "z": d * 0.55, "width": 1.15, "depth": 0.65, "height": 0.72, "color": "#a88868"})
		props.append({"kind": "shelf", "x": w * 0.12, "z": d * 0.55, "width": 0.32, "depth": 1.1, "height": 1.5, "color": "#7a6048"})
	return props


func _build_interior_light(root: Node3D, recipe: Dictionary) -> void:
	var fp: Dictionary = recipe.get("footprint", {}) if typeof(recipe.get("footprint", {})) == TYPE_DICTIONARY else {}
	var h: float = minf(float(recipe.get("interior_height", 2.7)), float(recipe.get("floor_height", 2.7)))
	var light := OmniLight3D.new()
	light.position = Vector3(float(fp.get("width", 8.0)) * 0.5, h * 0.8, float(fp.get("depth", 7.0)) * 0.5)
	light.light_color = Color(1.0, 0.93, 0.8)
	light.light_energy = 0.45
	light.omni_range = maxf(float(fp.get("width", 8.0)), float(fp.get("depth", 7.0))) * 0.5
	light.shadow_enabled = false
	root.add_child(light)
