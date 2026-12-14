extends Node
## Plays generated sound effects from res://audio/sfx/<name>.wav; silently does nothing when a sound is missing.

var _cache: Dictionary = {}
var _players: Array[AudioStreamPlayer] = []


func play(sound: String, volume_db: float = 0.0) -> void:
	var stream: AudioStream = _stream(sound)
	if stream == null:
		return
	var player: AudioStreamPlayer = _free_player()
	player.stream = stream
	player.volume_db = volume_db
	player.play()


func _stream(sound: String) -> AudioStream:
	if _cache.has(sound):
		return _cache[sound]
	var path := "res://audio/sfx/%s.wav" % sound
	var stream: AudioStream = null
	if ResourceLoader.exists(path):
		stream = load(path) as AudioStream
	_cache[sound] = stream
	return stream


func _free_player() -> AudioStreamPlayer:
	for player in _players:
		if not player.playing:
			return player
	var created := AudioStreamPlayer.new()
	created.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(created)
	_players.append(created)
	return created


var _loops: Dictionary = {}


## Starts a seamless ambient loop (rain, wind, ...) once; calling it again with the same name does nothing.
func loop(sound: String, volume_db: float = -10.0) -> void:
	if _loops.has(sound):
		return
	var stream: AudioStream = _stream(sound)
	if stream == null:
		return
	var looping: AudioStream = stream.duplicate()
	if looping is AudioStreamWAV:
		var wav: AudioStreamWAV = looping as AudioStreamWAV
		wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wav.loop_begin = 0
		wav.loop_end = wav.data.size() / (2 if wav.format == AudioStreamWAV.FORMAT_16_BITS else 1)
	var player := AudioStreamPlayer.new()
	player.process_mode = Node.PROCESS_MODE_ALWAYS
	player.stream = looping
	player.volume_db = volume_db
	add_child(player)
	player.play()
	_loops[sound] = player


func stop_loop(sound: String) -> void:
	if _loops.has(sound):
		(_loops[sound] as AudioStreamPlayer).queue_free()
		_loops.erase(sound)


func stop_all_loops() -> void:
	for sound: String in _loops.keys():
		stop_loop(sound)
