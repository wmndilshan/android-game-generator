extends Node
## Developer-only screenshot mode: `godot --path <project> -- --gf-capture=<dir>` renders a few camera shots and quits.
## Does nothing in a normal run, so it is harmless inside the APK.

var _out_dir: String = ""


func _ready() -> void:
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--gf-capture="):
			_out_dir = argument.trim_prefix("--gf-capture=")
	if _out_dir == "":
		return
	process_mode = Node.PROCESS_MODE_ALWAYS
	_run()


func _run() -> void:
	DirAccess.make_dir_recursive_absolute(_out_dir)
	await get_tree().process_frame
	if get_tree().current_scene != null and get_tree().current_scene.scene_file_path.ends_with("Title.tscn"):
		get_tree().change_scene_to_file("res://scenes/main/Main.tscn")
	await get_tree().create_timer(3.5).timeout
	await _save("gameplay")
	var subject: Node3D = _subject()
	if subject != null:
		var camera := Camera3D.new()
		camera.fov = 55.0
		get_tree().root.add_child(camera)
		camera.current = true
		var base: Vector3 = subject.global_position
		var shots: Dictionary = {
			"hero": [base + Vector3(3.2, 2.0, 4.6), base + Vector3(0, 1.0, 0)],
			"wide": [base + Vector3(0, 13.0, 17.0), base + Vector3(0, 0.5, 0)],
		}
		for shot_name: String in shots.keys():
			var pair: Array = shots[shot_name]
			camera.global_position = pair[0]
			camera.look_at(pair[1], Vector3.UP)
			await get_tree().create_timer(0.7).timeout
			await _save(shot_name)
	get_tree().quit()


func _subject() -> Node3D:
	var players: Array[Node] = get_tree().get_nodes_in_group("player")
	if players.is_empty():
		return null
	return players[0] as Node3D


func _save(shot_name: String) -> void:
	await RenderingServer.frame_post_draw
	var image: Image = get_viewport().get_texture().get_image()
	image.save_png("%s/%s.png" % [_out_dir, shot_name])
