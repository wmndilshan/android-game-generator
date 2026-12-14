class_name InteractScaffold
extends Node
## Minimal interact / quest scaffolding for the baked town viewer.
## Optional and non-blocking — WorldViewer keeps owning movement.

const RANGE := 3.6
const MESSAGE_SECS := 4.0

var _player: Node3D
var _hud: Label
var _flags: Dictionary = {}
var _targets: Array = []
var _message: String = ""
var _message_until_ms: int = 0
var _root: Node3D


func setup(host: Node3D, bake: Dictionary, player: Node3D, hud: Label) -> void:
	_player = player
	_hud = hud
	_flags = {}
	_targets.clear()
	if _root != null and is_instance_valid(_root):
		_root.queue_free()
	_root = Node3D.new()
	_root.name = "Interactables"
	host.add_child(_root)
	_build_targets(bake)


func try_interact() -> void:
	if _player == null:
		return
	var best: Dictionary = {}
	var best_d2: float = RANGE * RANGE
	var origin: Vector3 = _player.global_position
	for item in _targets:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var pos: Vector3 = item.get("pos", Vector3.ZERO)
		var d2: float = origin.distance_squared_to(pos)
		if d2 <= best_d2:
			best_d2 = d2
			best = item
	if best.is_empty():
		_flash("Nothing nearby. Walk closer and press E.")
		return
	var flag: String = str(best.get("flag", ""))
	if flag != "":
		_flags[flag] = true
	_flash(str(best.get("message", "Done.")))


func hud_line() -> String:
	if _message == "":
		return ""
	if Time.get_ticks_msec() > _message_until_ms:
		_message = ""
		return ""
	return _message


func get_flags() -> Dictionary:
	return _flags


func _flash(text: String) -> void:
	_message = text
	_message_until_ms = Time.get_ticks_msec() + int(MESSAGE_SECS * 1000.0)


func _build_targets(bake: Dictionary) -> void:
	if typeof(bake) != TYPE_DICTIONARY or bake.is_empty():
		return
	_add_notice_board(bake)
	_add_hero_guide(bake)
	_add_shop_doorway(bake)
	_add_house_doorway(bake)
	_add_park_bench(bake)
	_add_mountain_viewpoint(bake)


func _add_notice_board(bake: Dictionary) -> void:
	var city: Variant = bake.get("city", {})
	if typeof(city) != TYPE_DICTIONARY or city.is_empty():
		return
	var plazas: Variant = city.get("plazas", [])
	var pos := Vector3.ZERO
	var found := false
	if typeof(plazas) == TYPE_ARRAY and not plazas.is_empty() and typeof(plazas[0]) == TYPE_DICTIONARY:
		var plaza: Dictionary = plazas[0]
		var y0: float = float(plaza.get("y", 0.0))
		if not plaza.has("y"):
			var center: Variant = city.get("center", {})
			if typeof(center) == TYPE_DICTIONARY:
				y0 = float(center.get("y", 0.0))
		# Slightly off-center so the board sits on plaza edge, not in traffic.
		pos = Vector3(float(plaza.get("x", 0.0)) + 1.2, y0, float(plaza.get("z", 0.0)) - 1.2)
		found = true
	elif typeof(city.get("lamps", [])) == TYPE_ARRAY and not (city.get("lamps", []) as Array).is_empty():
		var lamp: Variant = (city.get("lamps", []) as Array)[0]
		if typeof(lamp) == TYPE_DICTIONARY:
			pos = Vector3(float(lamp.get("x", 0.0)), float(lamp.get("y", 0.0)), float(lamp.get("z", 0.0)))
			found = true
	if not found:
		return
	var marker := _make_marker(pos + Vector3(0.0, 1.05, 0.0), Color(0.92, 0.72, 0.22), Vector3(0.55, 1.1, 0.08))
	marker.name = "NoticeBoard"
	_root.add_child(marker)
	_targets.append({
		"id": "town_notice",
		"pos": pos,
		"flag": "read_notice",
		"message": "Town notice: Welcome. Press E near the guide for a tip.",
	})


func _add_hero_guide(bake: Dictionary) -> void:
	var people: Variant = bake.get("people", [])
	if typeof(people) != TYPE_ARRAY:
		return
	for person in people:
		if typeof(person) != TYPE_DICTIONARY:
			continue
		if not bool(person.get("hero", false)):
			continue
		var pos := Vector3(
			float(person.get("x", 0.0)),
			float(person.get("y", 0.0)),
			float(person.get("z", 0.0))
		)
		var marker := _make_marker(pos + Vector3(0.0, 2.15, 0.0), Color(0.25, 0.85, 0.95), Vector3(0.22, 0.22, 0.22))
		marker.name = "GuideMarker"
		_root.add_child(marker)
		_targets.append({
			"id": "hero_guide",
			"pos": pos,
			"flag": "met_guide",
			"message": "Guide: Explore the plaza, then check the notice board.",
		})
		return


func _add_shop_doorway(bake: Dictionary) -> void:
	## Marker at the front of the first enterable building (prefers a shop).
	var buildings: Variant = bake.get("buildings", [])
	if typeof(buildings) != TYPE_ARRAY or buildings.is_empty():
		return
	var chosen: Dictionary = {}
	for item in buildings:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var recipe: Variant = item.get("building", {})
		if typeof(recipe) != TYPE_DICTIONARY or recipe.is_empty():
			continue
		if bool(recipe.get("exterior_only", false)):
			continue
		# Prefer shop / market styles when present.
		var style: String = str(item.get("style", recipe.get("style", ""))).to_lower()
		if style.find("shop") >= 0 or style.find("market") >= 0 or style.find("store") >= 0:
			chosen = item
			break
		if chosen.is_empty():
			chosen = item
	if chosen.is_empty():
		return
	var recipe2: Dictionary = chosen.get("building", {})
	var fp: Dictionary = recipe2.get("footprint", {}) if typeof(recipe2.get("footprint", {})) == TYPE_DICTIONARY else {}
	var half_d: float = float(fp.get("depth", 7.0)) * 0.5
	var yaw: float = float(chosen.get("yaw", 0.0))
	# South wall is the front; stand just outside the doorway (porch side).
	var front_dist: float = -(half_d + 1.35)
	var offset := Vector3(front_dist * sin(yaw), 0.0, front_dist * cos(yaw))
	var pos := Vector3(
		float(chosen.get("x", 0.0)) + offset.x,
		float(chosen.get("y", 0.0)),
		float(chosen.get("z", 0.0)) + offset.z
	)
	var marker := _make_marker(pos + Vector3(0.0, 1.35, 0.0), Color(0.35, 0.78, 0.42), Vector3(0.42, 1.4, 0.14))
	marker.name = "ShopDoorway"
	_root.add_child(marker)
	_targets.append({
		"id": "shop_door",
		"pos": pos,
		"flag": "visited_shop",
		"message": "Shop doorway — step inside to browse.",
	})


func _add_house_doorway(bake: Dictionary) -> void:
	## Second enterable residential doorway (cottage / townhouse / cabin).
	var buildings: Variant = bake.get("buildings", [])
	if typeof(buildings) != TYPE_ARRAY:
		return
	var chosen: Dictionary = {}
	for item in buildings:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var recipe: Variant = item.get("building", {})
		if typeof(recipe) != TYPE_DICTIONARY or recipe.is_empty():
			continue
		if bool(recipe.get("exterior_only", false)):
			continue
		var style: String = str(item.get("style", recipe.get("style", ""))).to_lower()
		if style.find("shop") >= 0 or style.find("market") >= 0:
			continue
		if style.find("cottage") >= 0 or style.find("townhouse") >= 0 or style.find("cabin") >= 0 or style.find("farm") >= 0 or style.find("house") >= 0:
			chosen = item
			break
		if chosen.is_empty():
			chosen = item
	if chosen.is_empty():
		return
	var recipe2: Dictionary = chosen.get("building", {})
	var fp: Dictionary = recipe2.get("footprint", {}) if typeof(recipe2.get("footprint", {})) == TYPE_DICTIONARY else {}
	var half_d: float = float(fp.get("depth", 7.0)) * 0.5
	var yaw: float = float(chosen.get("yaw", 0.0))
	var front_dist: float = -(half_d + 1.35)
	var offset := Vector3(front_dist * sin(yaw), 0.0, front_dist * cos(yaw))
	var pos := Vector3(
		float(chosen.get("x", 0.0)) + offset.x,
		float(chosen.get("y", 0.0)),
		float(chosen.get("z", 0.0)) + offset.z
	)
	var marker := _make_marker(pos + Vector3(0.0, 1.25, 0.0), Color(0.55, 0.62, 0.88), Vector3(0.4, 1.25, 0.12))
	marker.name = "HouseDoorway"
	_root.add_child(marker)
	_targets.append({
		"id": "house_door",
		"pos": pos,
		"flag": "visited_home",
		"message": "Home doorway — go inside; interiors have tables and shelves.",
	})


func _add_park_bench(bake: Dictionary) -> void:
	var city: Variant = bake.get("city", {})
	if typeof(city) != TYPE_DICTIONARY or city.is_empty():
		return
	var parks: Variant = city.get("parks", [])
	var pos := Vector3.ZERO
	var found := false
	if typeof(parks) == TYPE_ARRAY and not parks.is_empty() and typeof(parks[0]) == TYPE_DICTIONARY:
		var park: Dictionary = parks[0]
		var y0: float = float(park.get("y", 0.0))
		if not park.has("y"):
			var center: Variant = city.get("center", {})
			if typeof(center) == TYPE_DICTIONARY:
				y0 = float(center.get("y", 0.0))
		pos = Vector3(float(park.get("x", 0.0)), y0, float(park.get("z", 0.0)))
		found = true
	if not found:
		return
	var seat := _make_marker(pos + Vector3(0.0, 0.45, 0.0), Color(0.45, 0.32, 0.18), Vector3(1.2, 0.18, 0.4))
	seat.name = "ParkBench"
	_root.add_child(seat)
	var back := _make_marker(pos + Vector3(0.0, 0.75, -0.18), Color(0.4, 0.28, 0.15), Vector3(1.2, 0.45, 0.08))
	_root.add_child(back)
	_targets.append({
		"id": "park_bench",
		"pos": pos,
		"flag": "rested_park",
		"message": "Park bench — a quiet spot before the hills.",
	})


func _add_mountain_viewpoint(bake: Dictionary) -> void:
	## Elevated marker outside the town pad toward the highest nearby terrain.
	var city: Variant = bake.get("city", {})
	var cx: float = 0.0
	var cz: float = 0.0
	var cy: float = 0.0
	var pad_r: float = 0.0
	if typeof(city) == TYPE_DICTIONARY and not city.is_empty():
		var pad: Variant = city.get("pad", {})
		if typeof(pad) == TYPE_DICTIONARY and float(pad.get("radius", 0.0)) > 1.0:
			cx = float(pad.get("x", 0.0))
			cz = float(pad.get("z", 0.0))
			cy = float(pad.get("y", 0.0))
			pad_r = float(pad.get("radius", 0.0))
		else:
			var center: Variant = city.get("center", {})
			if typeof(center) == TYPE_DICTIONARY:
				cx = float(center.get("x", 0.0))
				cz = float(center.get("z", 0.0))
				cy = float(center.get("y", 0.0))
				pad_r = 55.0
	var size_x: float = float(bake.get("size_x", 200.0))
	var size_z: float = float(bake.get("size_z", 200.0))
	var half_x: float = size_x * 0.5
	var half_z: float = size_z * 0.5
	# Prefer a height sample from bake heights when present; else walk a coarse grid.
	var best := Vector3(cx, cy, cz)
	var best_h: float = -1.0e9
	var heights: PackedFloat32Array = PackedFloat32Array()
	var hfile: String = str(bake.get("heights_file", ""))
	if hfile != "" and FileAccess.file_exists("res://" + hfile):
		var bytes := FileAccess.get_file_as_bytes("res://" + hfile)
		heights.resize(bytes.size() / 4)
		for i in heights.size():
			heights[i] = bytes.decode_float(i * 4)
	var res_x: int = int(bake.get("res_x", 64))
	var res_z: int = int(bake.get("res_z", 64))
	var w: int = res_x + 1
	var pad_r2: float = pad_r * pad_r
	if not heights.is_empty() and heights.size() >= w * (res_z + 1):
		var step: int = maxi(1, mini(res_x, res_z) / 24)
		for iz in range(0, res_z + 1, step):
			for ix in range(0, res_x + 1, step):
				var x: float = -half_x + float(ix) / float(res_x) * size_x
				var z: float = -half_z + float(iz) / float(res_z) * size_z
				if pad_r > 1.0:
					var dx: float = x - cx
					var dz: float = z - cz
					if dx * dx + dz * dz <= pad_r2:
						continue
				var idx: int = iz * w + ix
				var h: float = heights[idx]
				if h > best_h:
					best_h = h
					best = Vector3(x, h, z)
	else:
		# Fallback: push past pad radius toward map corner / uphill guess.
		var dir := Vector3(1.0, 0.0, -1.0).normalized()
		var dist: float = pad_r + 18.0 if pad_r > 1.0 else 40.0
		best = Vector3(cx + dir.x * dist, cy + 8.0, cz + dir.z * dist)
		best.x = clampf(best.x, -half_x + 4.0, half_x - 4.0)
		best.z = clampf(best.z, -half_z + 4.0, half_z - 4.0)
		best_h = best.y
	if best_h <= -1.0e8:
		return
	# Nudge slightly outside pad if the peak somehow sat on the rim.
	if pad_r > 1.0:
		var from_pad := Vector2(best.x - cx, best.z - cz)
		if from_pad.length() < pad_r + 6.0:
			if from_pad.length_squared() < 0.01:
				from_pad = Vector2(1.0, -1.0)
			from_pad = from_pad.normalized() * (pad_r + 10.0)
			best.x = cx + from_pad.x
			best.z = cz + from_pad.y
			if not heights.is_empty() and heights.size() >= w * (res_z + 1):
				var u: float = clampf((best.x + half_x) / size_x, 0.0, 1.0)
				var v: float = clampf((best.z + half_z) / size_z, 0.0, 1.0)
				var ix2: int = clampi(int(u * float(res_x)), 0, res_x)
				var iz2: int = clampi(int(v * float(res_z)), 0, res_z)
				best.y = heights[iz2 * w + ix2]
	var pos := Vector3(best.x, best.y, best.z)
	var marker := _make_marker(pos + Vector3(0.0, 1.6, 0.0), Color(0.95, 0.45, 0.28), Vector3(0.5, 1.7, 0.5))
	marker.name = "Viewpoint"
	_root.add_child(marker)
	_targets.append({
		"id": "mountain_viewpoint",
		"pos": pos,
		"flag": "reached_viewpoint",
		"message": "Viewpoint — the town looks small from up here.",
	})


func _make_marker(pos: Vector3, colour: Color, size: Vector3) -> MeshInstance3D:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	mesh.mesh = box
	var mat := StandardMaterial3D.new()
	mat.albedo_color = colour
	mat.roughness = 0.55
	mat.emission_enabled = true
	mat.emission = colour
	mat.emission_energy_multiplier = 0.35
	mesh.material_override = mat
	mesh.position = pos
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mesh
