class_name Actor
extends Node3D
## A story character: a downloaded realistic model (normalised to a human height, feet on the floor, animations mapped by name)
## or, when no model is available, the procedural human.

var char_id: String = ""
var display_name: String = ""
var accent: Color = Color(0.4, 0.6, 0.9)
var scene_path: String = ""
var height: float = 1.72
var model: Node3D
var player: AnimationPlayer
var clips: Dictionary = {}
var current_state: String = ""
var _time: float = 0.0
var _procedural: bool = false

const CLIP_WORDS: Dictionary = {
	"idle": ["idle", "stand", "breath", "rest", "default", "tpose", "t-pose"],
	"talk": ["talk", "speak", "gesture", "conversation", "chat", "explain"],
	"walk": ["walk"],
	"happy": ["happy", "laugh", "cheer", "clap", "wave"],
	"sad": ["sad", "cry", "defeat"],
}


func setup(id: String, label: String, path: String, colour: Color, person_height: float = 1.72) -> Actor:
	char_id = id
	display_name = label
	scene_path = path
	accent = colour
	height = person_height
	return self


func _ready() -> void:
	add_to_group("player")
	var packed: PackedScene = null
	if scene_path != "" and ResourceLoader.exists(scene_path):
		packed = load(scene_path) as PackedScene
	if packed != null:
		model = packed.instantiate() as Node3D
	if model == null:
		_procedural = true
		model = Models.character("hero", accent, abs(hash(char_id)) % 997)
	add_child(model)
	_normalise()
	if not _procedural:
		player = _find_player(model)
		_map_clips()
		play_state("idle")


func _normalise() -> void:
	var box: AABB = _bounds(model)
	if box.size.y <= 0.001:
		return
	var factor: float = height / box.size.y
	model.scale = model.scale * factor
	var feet: float = (box.position.y - model.global_position.y) * factor
	model.position.y -= feet
	var centre: Vector3 = (box.position + box.size / 2.0 - model.global_position) * factor
	model.position.x -= centre.x
	model.position.z -= centre.z


func _bounds(root: Node3D) -> AABB:
	var skeleton: Skeleton3D = _find_skeleton(root)
	if skeleton != null and skeleton.get_bone_count() > 3:
		return _bone_bounds(skeleton)
	var merged := AABB()
	var first: bool = true
	for node in _meshes(root):
		var local: AABB = node.get_aabb()
		var world_box: AABB = node.global_transform * local
		merged = world_box if first else merged.merge(world_box)
		first = false
	return merged


## Skinned meshes report their bind-pose AABB (often in centimetres and rotated), so a rigged person is measured from the skeleton instead.
func _bone_bounds(skeleton: Skeleton3D) -> AABB:
	var low := Vector3(INF, INF, INF)
	var high := Vector3(-INF, -INF, -INF)
	for index in skeleton.get_bone_count():
		var point: Vector3 = skeleton.global_transform * skeleton.get_bone_global_rest(index).origin
		low = low.min(point)
		high = high.max(point)
	var span: float = high.y - low.y
	low.y -= span * 0.045
	high.y += span * 0.075
	return AABB(low, high - low)


func _find_skeleton(root: Node) -> Skeleton3D:
	if root is Skeleton3D:
		return root as Skeleton3D
	for child in root.get_children():
		var found: Skeleton3D = _find_skeleton(child)
		if found != null:
			return found
	return null


func _meshes(root: Node) -> Array[MeshInstance3D]:
	var found: Array[MeshInstance3D] = []
	if root is MeshInstance3D:
		found.append(root as MeshInstance3D)
	for child in root.get_children():
		found.append_array(_meshes(child))
	return found


func _find_player(root: Node) -> AnimationPlayer:
	if root is AnimationPlayer:
		return root as AnimationPlayer
	for child in root.get_children():
		var hit: AnimationPlayer = _find_player(child)
		if hit != null:
			return hit
	return null


func _map_clips() -> void:
	if player == null:
		return
	var names: PackedStringArray = player.get_animation_list()
	for state: String in CLIP_WORDS.keys():
		for clip_name in names:
			var lowered: String = clip_name.to_lower()
			for word: String in CLIP_WORDS[state]:
				if lowered.contains(word):
					clips[state] = clip_name
					break
			if clips.has(state):
				break
	if not clips.has("idle") and names.size() > 0:
		clips["idle"] = names[0]
	for clip_name in names:
		var animation: Animation = player.get_animation(clip_name)
		animation.loop_mode = Animation.LOOP_LINEAR


func play_state(state: String) -> void:
	if state == current_state:
		return
	current_state = state
	if player == null:
		return
	var clip: String = str(clips.get(state, clips.get("idle", "")))
	if clip != "" and player.has_animation(clip):
		player.play(clip, 0.3)


func face(target: Vector3) -> void:
	var direction: Vector3 = target - global_position
	rotation.y = atan2(direction.x, direction.z) + (PI if _procedural else 0.0)


func head_position() -> Vector3:
	return global_position + Vector3(0, height * 0.93, 0)


func _process(delta: float) -> void:
	_time += delta
	if model == null:
		return
	if _procedural:
		Models.animate(model, _time, 0.0 if current_state != "talk" else 0.25, 3.0)
	elif player == null or clips.is_empty():
		model.rotation.z = sin(_time * 1.2) * 0.012
		model.position.y += sin(_time * 1.6) * 0.0004
