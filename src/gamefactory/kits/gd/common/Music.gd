extends Node
## Loops the generated background track at the player's music volume.

var _player: AudioStreamPlayer


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var path := "res://audio/music/loop.wav"
	if not ResourceLoader.exists(path):
		return
	var stream: AudioStreamWAV = load(path) as AudioStreamWAV
	if stream == null:
		return
	stream.loop_mode = AudioStreamWAV.LOOP_FORWARD
	stream.loop_begin = 0
	stream.loop_end = stream.data.size() / 2
	_player = AudioStreamPlayer.new()
	_player.stream = stream
	_player.bus = "Master"
	_player.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(_player)
	refresh()
	_player.play()


func refresh() -> void:
	if _player != null:
		_player.volume_db = linear_to_db(maxf(float(Save.setting("music", 0.7)) * 0.45, 0.001))
