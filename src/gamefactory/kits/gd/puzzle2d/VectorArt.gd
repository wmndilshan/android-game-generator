class_name VectorArt
extends RefCounted
## Flat "vector style" drawing helpers for the 2D puzzle kit.
## Every shape is drawn from polygons and circles, so the whole game keeps the
## clean flat look of hyper-casual fill games without a single texture.

static func rounded_points(rect: Rect2, radius: float = 12.0) -> PackedVector2Array:
	var r := clampf(radius, 0.0, minf(rect.size.x, rect.size.y) / 2.0)
	var points: PackedVector2Array = PackedVector2Array()
	var steps := 5
	var centers := [
		Vector2(rect.position.x + r, rect.position.y + r),
		Vector2(rect.end.x - r, rect.position.y + r),
		Vector2(rect.end.x - r, rect.end.y - r),
		Vector2(rect.position.x + r, rect.end.y - r),
	]
	var arcs := [
		[PI, 1.5 * PI],
		[1.5 * PI, TAU],
		[0.0, 0.5 * PI],
		[0.5 * PI, PI],
	]
	for corner in range(4):
		var center: Vector2 = centers[corner]
		for i in range(steps + 1):
			var t := float(i) / steps
			var angle: float = arcs[corner][0] + (arcs[corner][1] - arcs[corner][0]) * t
			points.append(center + Vector2(cos(angle), sin(angle)) * r)
	return points


static func rounded_rect(item: CanvasItem, rect: Rect2, colour: Color, radius: float = 12.0) -> void:
	item.draw_polygon(rounded_points(rect, radius), PackedColorArray([colour]))


static func rounded_outline(item: CanvasItem, rect: Rect2, colour: Color, radius: float = 12.0, width: float = 6.0) -> void:
	var points := rounded_points(rect, radius)
	var closed: PackedVector2Array = points.duplicate()
	closed.append(points[0])
	item.draw_polyline(closed, colour, width, true)


static func circle(item: CanvasItem, center: Vector2, radius: float, colour: Color) -> void:
	item.draw_circle(center, radius, colour)


static func ring(item: CanvasItem, center: Vector2, radius: float, colour: Color, width: float = 6.0) -> void:
	item.draw_arc(center, radius, 0.0, TAU, 24, colour, width, true)


static func dot(item: CanvasItem, center: Vector2, radius: float, colour: Color, outline: Color = Color(0, 0, 0, 0.0)) -> void:
	item.draw_circle(center, radius, colour)
	if outline.a > 0.0:
		item.draw_arc(center, radius, 0.0, TAU, 20, outline, 2.5, true)


static func pill(item: CanvasItem, center: Vector2, size: Vector2, colour: Color) -> void:
	rounded_rect(item, Rect2(center - size / 2.0, size), colour, size.y / 2.0)


static func face(item: CanvasItem, center: Vector2, radius: float, skin: Color) -> void:
	"""A simple vector face: circle head, two eyes and a smile, used for passengers and the hero."""
	item.draw_circle(center, radius, skin)
	var eye := Color(0.12, 0.12, 0.16)
	item.draw_circle(center + Vector2(-radius * 0.34, -radius * 0.18), radius * 0.13, eye)
	item.draw_circle(center + Vector2(radius * 0.34, -radius * 0.18), radius * 0.13, eye)
	item.draw_arc(center + Vector2(0.0, radius * 0.22), radius * 0.42, 0.2, PI - 0.2, 8, eye, 2.0, true)
