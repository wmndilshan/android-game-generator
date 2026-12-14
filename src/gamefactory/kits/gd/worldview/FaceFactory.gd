class_name FaceFactory
extends RefCounted
## Town people: real modular human GLBs (Body + Outfit_Top/Bottom/Footwear) when available.
## Falls back to procedural shells only if human assets are missing.
## Idle presence: root-yaw look-at / drift (no full IK cloth).

const LOOK_RANGE := 18.0
const LOOK_RANGE_SQ := LOOK_RANGE * LOOK_RANGE
const DRIFT_AMP := 0.32
const DRIFT_SPEED := 0.62
const LOOK_BLEND := 3.8
## Ready Player Me / Wolf3D bodies are ~1.7 m; nudge so feet sit on ground.
const HUMAN_Y_OFFSET := 0.0
const HUMAN_UNIFORM_SCALE := 1.0

var _mat_cache: Dictionary = {}
var _people: Array = []
var _humans: Dictionary = {}
var _human_scene_cache: Dictionary = {}


func setup(humans_manifest: Dictionary) -> void:
	_humans = humans_manifest
	_human_scene_cache.clear()


func clear_presence() -> void:
	_people.clear()


func tick_presence(player_pos: Vector3, delta: float = 0.016) -> void:
	if _people.is_empty():
		return
	var dt: float = clampf(delta, 0.0, 0.05)
	var look_t: float = clampf(LOOK_BLEND * dt, 0.0, 1.0)
	var alive: Array = []
	for node in _people:
		if node == null or not is_instance_valid(node) or not (node is Node3D):
			continue
		var person := node as Node3D
		alive.append(person)
		var base_yaw: float = float(person.get_meta("base_yaw", person.rotation.y))
		var pose: String = str(person.get_meta("pose", "idle"))
		var activity: String = str(person.get_meta("activity", "idle_stand"))
		var to := player_pos - person.global_position
		to.y = 0.0
		var d2: float = to.length_squared()
		var phase: float = float(person.get_meta("drift_phase", 0.0)) + dt * DRIFT_SPEED
		person.set_meta("drift_phase", phase)
		var sway_amp: float = 0.055 if pose == "shift" else (0.032 if pose == "lean" else 0.022)
		if activity == "sit":
			sway_amp *= 0.35
		person.rotation.z = sin(phase * 0.85) * sway_amp
		person.rotation.x = sin(phase * 0.55) * (0.018 if pose == "lean" else 0.01)
		_tick_activity_bones(person, activity, phase, dt)
		# Sitters / workers keep facing their activity; others glance at the player.
		var can_look: bool = activity in ["idle_stand", "look_around", "wave", "watch"]
		if can_look and d2 < LOOK_RANGE_SQ and d2 > 0.04:
			var target_yaw: float = atan2(-to.x, -to.z)
			person.rotation.y = lerp_angle(person.rotation.y, target_yaw, look_t)
			person.rotation.x = lerpf(person.rotation.x, -0.04, look_t * 0.6)
		elif activity == "look_around":
			person.rotation.y = base_yaw + sin(phase * 0.55) * 0.85
		elif activity == "talk":
			person.rotation.y = base_yaw + sin(phase * 1.4) * 0.08
		else:
			var amp: float = DRIFT_AMP * (1.35 if pose == "lean" else (1.15 if pose == "shift" else 1.0))
			if activity == "sit" or activity == "work":
				amp *= 0.25
			person.rotation.y = base_yaw + sin(phase) * amp
	_people = alive


func build_person(person: Dictionary, face: Dictionary) -> Node3D:
	var root := Node3D.new()
	root.name = str(person.get("id", "person"))
	var body_scale: float = float(person.get("body_scale", 1.0))
	root.scale = Vector3.ONE * body_scale
	var base_yaw: float = float(person.get("yaw", 0.0))
	root.set_meta("base_yaw", base_yaw)
	var phase_src: int = int(face.get("seed", 0)) if typeof(face.get("seed", null)) == TYPE_INT else hash(str(person.get("id", "0")))
	root.set_meta("drift_phase", float(absi(phase_src) % 628) * 0.01)
	var pose: String = str(person.get("pose", "idle"))
	var activity: String = str(person.get("activity", ""))
	if activity == "":
		activity = _activity_from_pose(pose)
	root.set_meta("pose", pose)
	root.set_meta("activity", activity)
	_people.append(root)
	var hero := _is_hero(person, face)

	var mats: Dictionary = face.get("materials", {}) if typeof(face.get("materials", {})) == TYPE_DICTIONARY else {}
	var rough: Dictionary = face.get("roughness", {}) if typeof(face.get("roughness", {})) == TYPE_DICTIONARY else {}
	var skin_c := _arr_color(mats.get("skin", [0.86, 0.68, 0.52]), Color(0.86, 0.68, 0.52))
	var hair_c := _arr_color(mats.get("hair", [0.15, 0.1, 0.08]), Color(0.15, 0.1, 0.08))

	var sex: String = str(person.get("sex", face.get("sex", "male")))
	var human := _instantiate_human(sex)
	if human != null:
		human.name = "Human"
		human.position.y = HUMAN_Y_OFFSET
		if activity == "sit":
			human.position.y -= 0.42
		human.scale = Vector3.ONE * HUMAN_UNIFORM_SCALE * (1.04 if hero else 1.0)
		_apply_activity_pose(human, activity, pose)
		_tint_human(human, person, skin_c, hair_c)
		_disable_shadows(human)
		root.add_child(human)
	else:
		# Last-resort procedural shells if GLBs failed to import.
		var skin := _skin_mat(skin_c, float(rough.get("skin", 0.5)))
		_build_body_and_clothes(root, person, skin, pose, hero)
		var head := Node3D.new()
		head.name = "Head"
		head.position = Vector3(0, 1.58 if activity != "sit" else 1.12, 0)
		head.scale = Vector3.ONE * 1.15
		root.add_child(head)
		var mesh_data: Dictionary = face.get("mesh", {}) if typeof(face.get("mesh", {})) == TYPE_DICTIONARY else {}
		if mesh_data.has("positions") and mesh_data.has("indices"):
			head.add_child(_build_head_mesh(mesh_data, skin_c, _arr_color(mats.get("lip", [0.75, 0.4, 0.4]), Color(0.75, 0.4, 0.4)), float(rough.get("skin", 0.5)), hero))

	var body := StaticBody3D.new()
	body.collision_layer = 1
	var shape := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.28
	cap.height = 1.0 if activity == "sit" else 1.4
	shape.shape = cap
	shape.position.y = 0.55 if activity == "sit" else 0.9
	body.add_child(shape)
	root.add_child(body)
	return root


func _instantiate_human(sex: String) -> Node3D:
	var key := "female" if sex == "female" else "male"
	var path: String = str(_humans.get(key, ""))
	if path == "":
		path = str(_humans.get("fallback", ""))
	if path == "" or not ResourceLoader.exists(path):
		return null
	var packed: PackedScene = null
	if _human_scene_cache.has(path):
		packed = _human_scene_cache[path]
	else:
		var res: Resource = load(path)
		if res is PackedScene:
			packed = res as PackedScene
			_human_scene_cache[path] = packed
	if packed == null:
		return null
	return packed.instantiate() as Node3D


func _activity_from_pose(pose: String) -> String:
	match pose:
		"sit":
			return "sit"
		"wave":
			return "wave"
		"talk":
			return "talk"
		"lean":
			return "watch"
		"shift":
			return "look_around"
		_:
			return "idle_stand"


func _find_skeleton(root: Node) -> Skeleton3D:
	if root is Skeleton3D:
		return root as Skeleton3D
	for child in root.get_children():
		var found := _find_skeleton(child)
		if found != null:
			return found
	return null


func _bone_rot(sk: Skeleton3D, bone: String, euler: Vector3) -> void:
	var idx: int = sk.find_bone(bone)
	if idx < 0:
		return
	sk.set_bone_pose_rotation(idx, Quaternion.from_euler(euler))


func _apply_activity_pose(human: Node3D, activity: String, pose: String) -> void:
	var sk := _find_skeleton(human)
	if sk == null:
		# Node-transform fallback for non-skinned imports.
		var spine: Node = _find_named(human, "Spine")
		if spine != null and spine is Node3D:
			var s := spine as Node3D
			if pose == "lean" or activity == "work" or activity == "watch":
				s.rotation.x = 0.12
				s.rotation.z = 0.08
			elif pose == "shift":
				s.rotation.z = -0.06
		return
	match activity:
		"sit":
			_bone_rot(sk, "Hips", Vector3(-0.55, 0.0, 0.0))
			_bone_rot(sk, "Spine", Vector3(0.18, 0.0, 0.0))
			_bone_rot(sk, "Spine1", Vector3(0.08, 0.0, 0.0))
			_bone_rot(sk, "LeftUpLeg", Vector3(1.35, 0.08, 0.05))
			_bone_rot(sk, "RightUpLeg", Vector3(1.35, -0.08, -0.05))
			_bone_rot(sk, "LeftLeg", Vector3(-1.25, 0.0, 0.0))
			_bone_rot(sk, "RightLeg", Vector3(-1.25, 0.0, 0.0))
			_bone_rot(sk, "LeftArm", Vector3(0.15, 0.0, 0.55))
			_bone_rot(sk, "RightArm", Vector3(0.15, 0.0, -0.55))
			_bone_rot(sk, "LeftForeArm", Vector3(0.35, 0.0, 0.0))
			_bone_rot(sk, "RightForeArm", Vector3(0.35, 0.0, 0.0))
		"wave":
			_bone_rot(sk, "Spine", Vector3(0.04, 0.05, 0.0))
			_bone_rot(sk, "RightShoulder", Vector3(0.1, 0.0, -0.2))
			_bone_rot(sk, "RightArm", Vector3(-0.2, 0.35, -2.0))
			_bone_rot(sk, "RightForeArm", Vector3(0.0, 0.4, -0.35))
			_bone_rot(sk, "RightHand", Vector3(0.0, 0.0, -0.2))
			_bone_rot(sk, "LeftArm", Vector3(0.1, 0.0, 0.35))
		"talk":
			_bone_rot(sk, "Spine", Vector3(0.06, 0.0, 0.0))
			_bone_rot(sk, "Spine1", Vector3(0.04, 0.0, 0.0))
			_bone_rot(sk, "LeftArm", Vector3(0.25, 0.15, 0.55))
			_bone_rot(sk, "RightArm", Vector3(0.35, -0.2, -0.7))
			_bone_rot(sk, "LeftForeArm", Vector3(0.55, 0.0, 0.15))
			_bone_rot(sk, "RightForeArm", Vector3(0.85, 0.1, -0.2))
			_bone_rot(sk, "Head", Vector3(0.05, 0.08, 0.0))
		"work":
			_bone_rot(sk, "Spine", Vector3(0.35, 0.0, 0.05))
			_bone_rot(sk, "Spine1", Vector3(0.22, 0.0, 0.0))
			_bone_rot(sk, "Neck", Vector3(0.2, 0.0, 0.0))
			_bone_rot(sk, "LeftArm", Vector3(0.55, 0.1, 0.4))
			_bone_rot(sk, "RightArm", Vector3(0.7, -0.15, -0.55))
			_bone_rot(sk, "LeftForeArm", Vector3(0.4, 0.0, 0.0))
			_bone_rot(sk, "RightForeArm", Vector3(0.55, 0.0, 0.0))
			_bone_rot(sk, "Hips", Vector3(0.08, 0.0, 0.0))
		"watch":
			_bone_rot(sk, "Spine", Vector3(0.08, 0.0, 0.06))
			_bone_rot(sk, "Spine1", Vector3(0.05, 0.0, 0.0))
			_bone_rot(sk, "LeftArm", Vector3(0.05, 0.0, 0.45))
			_bone_rot(sk, "RightArm", Vector3(0.05, 0.0, -0.45))
			_bone_rot(sk, "Head", Vector3(0.12, 0.15, 0.0))
		"look_around":
			_bone_rot(sk, "Spine", Vector3(0.02, 0.0, -0.04))
			_bone_rot(sk, "Neck", Vector3(0.0, 0.25, 0.0))
			_bone_rot(sk, "Head", Vector3(0.0, 0.2, 0.0))
			_bone_rot(sk, "LeftArm", Vector3(0.05, 0.0, 0.3))
			_bone_rot(sk, "RightArm", Vector3(0.05, 0.0, -0.3))
		_:
			# idle_stand + pose variants
			if pose == "lean":
				_bone_rot(sk, "Spine", Vector3(0.1, 0.0, 0.08))
				_bone_rot(sk, "Hips", Vector3(0.0, 0.0, 0.06))
				_bone_rot(sk, "LeftArm", Vector3(0.05, 0.0, 0.4))
				_bone_rot(sk, "RightArm", Vector3(0.05, 0.0, -0.25))
			elif pose == "shift":
				_bone_rot(sk, "Hips", Vector3(0.0, 0.0, -0.08))
				_bone_rot(sk, "Spine", Vector3(0.0, 0.0, -0.05))
				_bone_rot(sk, "LeftUpLeg", Vector3(0.08, 0.0, 0.0))
			else:
				_bone_rot(sk, "LeftArm", Vector3(0.05, 0.0, 0.28))
				_bone_rot(sk, "RightArm", Vector3(0.05, 0.0, -0.28))


func _tick_activity_bones(person: Node3D, activity: String, phase: float, _dt: float) -> void:
	var human: Node = person.get_node_or_null("Human")
	if human == null:
		return
	var sk := _find_skeleton(human)
	if sk == null:
		return
	match activity:
		"wave":
			_bone_rot(sk, "RightForeArm", Vector3(0.0, 0.35 + sin(phase * 6.0) * 0.45, -0.35))
			_bone_rot(sk, "RightHand", Vector3(0.0, sin(phase * 6.0) * 0.25, -0.2))
		"talk":
			_bone_rot(sk, "RightArm", Vector3(0.35 + sin(phase * 2.2) * 0.12, -0.2, -0.7))
			_bone_rot(sk, "RightForeArm", Vector3(0.75 + sin(phase * 3.1) * 0.2, 0.1, -0.2))
			_bone_rot(sk, "Head", Vector3(0.05, sin(phase * 1.6) * 0.12, 0.0))
		"work":
			_bone_rot(sk, "RightArm", Vector3(0.65 + sin(phase * 3.4) * 0.18, -0.15, -0.55))
			_bone_rot(sk, "RightForeArm", Vector3(0.5 + sin(phase * 3.4 + 0.6) * 0.22, 0.0, 0.0))
		"look_around":
			_bone_rot(sk, "Neck", Vector3(0.0, sin(phase * 0.7) * 0.55, 0.0))
			_bone_rot(sk, "Head", Vector3(sin(phase * 0.45) * 0.08, sin(phase * 0.7) * 0.35, 0.0))
		"watch":
			_bone_rot(sk, "Head", Vector3(0.1, 0.12 + sin(phase * 0.4) * 0.08, 0.0))
		"sit":
			_bone_rot(sk, "Spine", Vector3(0.18 + sin(phase * 0.9) * 0.03, 0.0, sin(phase * 0.7) * 0.02))
		_:
			_bone_rot(sk, "Spine", Vector3(sin(phase * 0.9) * 0.02, 0.0, sin(phase * 1.15) * 0.03))


func _tint_human(human: Node3D, person: Dictionary, skin_c: Color, hair_c: Color) -> void:
	var outfit := _resolve_outfit(person)
	var primary := _arr_color(outfit.get("primary", [0.28, 0.38, 0.55]), Color(0.28, 0.38, 0.55))
	var secondary := _arr_color(outfit.get("secondary", [0.16, 0.18, 0.24]), Color(0.16, 0.18, 0.24))
	var shoe_c := secondary.darkened(0.25).lerp(Color(0.1, 0.08, 0.07), 0.45)
	_walk_tint(human, primary, secondary, shoe_c, skin_c, hair_c)


func _walk_tint(
	node: Node, top_c: Color, bottom_c: Color, shoe_c: Color, skin_c: Color, hair_c: Color
) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		var n: String = mi.name.to_lower()
		var tint: Color = Color(1, 1, 1)
		var apply := false
		if "outfit_top" in n:
			tint = top_c
			apply = true
		elif "outfit_bottom" in n:
			tint = bottom_c
			apply = true
		elif "outfit_footwear" in n or "footwear" in n:
			tint = shoe_c
			apply = true
		elif "hair" in n:
			tint = hair_c
			apply = true
		elif "body" in n or "skin" in n:
			# Mild skin variation without nuking albedo textures.
			tint = Color(1, 1, 1).lerp(skin_c, 0.35)
			apply = true
		if apply:
			_modulate_mesh(mi, tint)
	for child in node.get_children():
		_walk_tint(child, top_c, bottom_c, shoe_c, skin_c, hair_c)


func _modulate_mesh(mi: MeshInstance3D, tint: Color) -> void:
	## Duplicate surface materials so each person can have unique outfit colors.
	if mi.mesh == null:
		return
	var surfaces: int = mi.mesh.get_surface_count()
	for i in surfaces:
		var base: Material = mi.get_active_material(i)
		if base == null:
			base = mi.mesh.surface_get_material(i)
		if base == null:
			continue
		var dup: Material = base.duplicate()
		if dup is StandardMaterial3D:
			var sm := dup as StandardMaterial3D
			sm.albedo_color = sm.albedo_color * tint
		elif dup is ORMMaterial3D:
			var om := dup as ORMMaterial3D
			om.albedo_color = om.albedo_color * tint
		mi.set_surface_override_material(i, dup)


func _disable_shadows(node: Node) -> void:
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for child in node.get_children():
		_disable_shadows(child)


func _find_named(root: Node, want: String) -> Node:
	if root.name == want:
		return root
	for child in root.get_children():
		var found := _find_named(child, want)
		if found != null:
			return found
	return null


func _is_hero(person: Dictionary, face: Dictionary) -> bool:
	if bool(person.get("hero", false)):
		return true
	var q := str(face.get("mesh_quality", ""))
	if q == "hero":
		return true
	var mesh_data: Dictionary = face.get("mesh", {}) if typeof(face.get("mesh", {})) == TYPE_DICTIONARY else {}
	return str(mesh_data.get("quality", "")) == "hero"


func _resolve_outfit(person: Dictionary) -> Dictionary:
	var raw: Variant = person.get("outfit", {})
	if typeof(raw) == TYPE_DICTIONARY and not (raw as Dictionary).is_empty():
		return raw as Dictionary
	var label: String = str(raw) if typeof(raw) == TYPE_STRING else "shirt"
	var top := "shirt"
	match label:
		"tshirt", "shirt", "jacket":
			top = label
		"coat":
			top = "jacket"
		"vest", "apron":
			top = "shirt"
	return {
		"top_style": top,
		"bottom_style": "pants",
		"primary": [0.28, 0.38, 0.55],
		"secondary": [0.16, 0.18, 0.24],
		"accessory": "collar",
		"roughness": 0.82,
		"label": top,
	}


func _arr_color(v: Variant, fallback: Color) -> Color:
	if typeof(v) == TYPE_ARRAY and v.size() >= 3:
		return Color(float(v[0]), float(v[1]), float(v[2]))
	return fallback


func _mat(colour: Color, roughness: float) -> StandardMaterial3D:
	var key := "%s:%.2f:%s" % [colour.to_html(true), roughness, str(colour.a)]
	if _mat_cache.has(key):
		return _mat_cache[key]
	var mat := StandardMaterial3D.new()
	mat.albedo_color = colour
	mat.roughness = roughness
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	if colour.a < 0.99:
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_mat_cache[key] = mat
	return mat


func _skin_mat(colour: Color, roughness: float) -> StandardMaterial3D:
	return _mat(colour, roughness)


func _box(pos: Vector3, size: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = size
	mi.mesh = mesh
	mi.position = pos
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


func _build_head_mesh(mesh_data: Dictionary, skin_c: Color, lip_c: Color, skin_rough: float, hero: bool) -> MeshInstance3D:
	## Fallback only — preferred path is the human GLB head.
	var positions: Array = mesh_data.get("positions", [])
	var normals: Array = mesh_data.get("normals", [])
	var uvs: Array = mesh_data.get("uvs", [])
	var indices: Array = mesh_data.get("indices", [])
	var ao: Array = mesh_data.get("ao", [])
	var lip_mask: Array = mesh_data.get("lip_mask", [])
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var vcount: int = positions.size() / 3
	for i in vcount:
		var p := Vector3(float(positions[i * 3]), float(positions[i * 3 + 1]), float(positions[i * 3 + 2]))
		var n := Vector3.UP
		if normals.size() >= (i + 1) * 3:
			n = Vector3(float(normals[i * 3]), float(normals[i * 3 + 1]), float(normals[i * 3 + 2]))
		var uv := Vector2.ZERO
		if uvs.size() >= (i + 1) * 2:
			uv = Vector2(float(uvs[i * 2]), float(uvs[i * 2 + 1]))
		var shade: float = float(ao[i]) if i < ao.size() else 1.0
		var lip: float = float(lip_mask[i]) if i < lip_mask.size() else 0.0
		var col := skin_c.lerp(lip_c, lip) * shade
		st.set_normal(n)
		st.set_uv(uv)
		st.set_color(col)
		st.add_vertex(p)
	for i in range(0, indices.size(), 3):
		st.add_index(int(indices[i]))
		st.add_index(int(indices[i + 1]))
		st.add_index(int(indices[i + 2]))
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.roughness = skin_rough
	mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


func _build_body_and_clothes(root: Node3D, person: Dictionary, skin: Material, pose: String, hero: bool) -> void:
	## Emergency box fallback only — not used when human GLBs are present.
	var outfit := _resolve_outfit(person)
	var primary := _arr_color(outfit.get("primary", [0.28, 0.38, 0.55]), Color(0.28, 0.38, 0.55))
	var secondary := _arr_color(outfit.get("secondary", [0.16, 0.18, 0.24]), Color(0.16, 0.18, 0.24))
	var top_mat := _mat(primary, 0.8)
	var bottom_mat := _mat(secondary, 0.88)
	var torso_x: float = 0.03 if pose == "lean" else 0.0
	root.add_child(_box(Vector3(torso_x, 1.05, 0), Vector3(0.38, 0.5, 0.22), top_mat))
	root.add_child(_box(Vector3(-0.12, 0.4, 0), Vector3(0.12, 0.7, 0.12), bottom_mat))
	root.add_child(_box(Vector3(0.12, 0.4, 0), Vector3(0.12, 0.7, 0.12), bottom_mat))
	root.add_child(_box(Vector3(0, 1.32, 0), Vector3(0.18, 0.1, 0.14), skin))
	if hero:
		root.add_child(_box(Vector3(0, 0.78, 0.11), Vector3(0.4, 0.05, 0.04), _mat(primary.darkened(0.2), 0.7)))
