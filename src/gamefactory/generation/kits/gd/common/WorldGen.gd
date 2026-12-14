class_name WorldGen
extends RefCounted
## Owned procedural helpers: constrained scatter and river polylines.
## Inspired by staged world-research ideas; implemented from scratch for Game Factory.

static func recipe() -> Dictionary:
	var raw: Variant = Config.value("world_gen", {})
	return raw if typeof(raw) == TYPE_DICTIONARY else {}


static func enabled() -> bool:
	var world: Dictionary = recipe()
	return bool(world.get("enabled", true))


static func place_points(rng: RandomNumberGenerator, count: int, inner: float, outer: float, min_dist: float, clear_radius: float, max_tries: int = 40) -> Array[Vector2]:
	"""Rejection sampling with minimum distance and a cleared spawn disk (Bridson-lite)."""
	var points: Array[Vector2] = []
	var min_dist_sq: float = min_dist * min_dist
	var clear_sq: float = clear_radius * clear_radius
	var tries_budget: int = maxi(count * max_tries, count)
	var attempts: int = 0
	while points.size() < count and attempts < tries_budget:
		attempts += 1
		var angle: float = rng.randf() * TAU
		var radius: float = lerpf(inner, outer, sqrt(rng.randf()))
		var candidate := Vector2(cos(angle) * radius, sin(angle) * radius)
		if candidate.length_squared() < clear_sq:
			continue
		var ok: bool = true
		for existing in points:
			if candidate.distance_squared_to(existing) < min_dist_sq:
				ok = false
				break
		if ok:
			points.append(candidate)
	return points


static func river_polyline(rng: RandomNumberGenerator, half_size: float, meander: float, samples: int) -> PackedVector2Array:
	"""A horizontal-ish meandering path across the playable area (XZ as Vector2)."""
	var points := PackedVector2Array()
	var start_z: float = rng.randf_range(-half_size * 0.35, half_size * 0.35)
	var amp: float = half_size * clampf(meander, 0.1, 0.8) * 0.45
	for i in samples:
		var t: float = float(i) / float(maxi(samples - 1, 1))
		var x: float = lerpf(-half_size * 0.92, half_size * 0.92, t)
		var z: float = start_z + sin(t * TAU * (1.2 + meander)) * amp + cos(t * 7.0) * amp * 0.25
		points.append(Vector2(x, z))
	return points


static func distance_to_polyline(point: Vector2, poly: PackedVector2Array) -> float:
	if poly.is_empty():
		return 1.0e9
	var best: float = point.distance_to(poly[0])
	for i in range(1, poly.size()):
		var a: Vector2 = poly[i - 1]
		var b: Vector2 = poly[i]
		var ab: Vector2 = b - a
		var length_sq: float = ab.length_squared()
		var t: float = 0.0 if length_sq <= 0.0001 else clampf((point - a).dot(ab) / length_sq, 0.0, 1.0)
		best = minf(best, point.distance_to(a + ab * t))
	return best
