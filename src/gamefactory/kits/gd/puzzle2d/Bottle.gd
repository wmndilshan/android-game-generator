class_name Bottle
extends Node2D
## One bottle in the bottle-fill (water sort) mode. Pure vector drawing: glass
## outline, stacked colour segments, a neck and a selection highlight.

const GLASS := Color(0.86, 0.92, 0.98, 0.24)
const GLASS_EDGE := Color(1.0, 1.0, 1.0, 0.62)
const SHINE := Color(1.0, 1.0, 1.0, 0.30)

var capacity: int = 4
var segments: PackedStringArray = []  # colour names, bottom -> top
var colours: Dictionary = {}  # colour name -> Color
var selected: bool = false
var flash: float = 0.0  # 1.0 right after a pour lands; fades in _process


func _ready() -> void:
	set_process(true)


func _process(delta: float) -> void:
	if flash > 0.0:
		flash = maxf(flash - delta * 2.5, 0.0)
		queue_redraw()


func segment_height() -> float:
	return 52.0


func width() -> float:
	return 150.0


func total_height() -> float:
	return capacity * segment_height() + 30.0


func _draw() -> void:
	var w := width()
	var total_h := total_height()
	var seg_h := segment_height()
	var body := Rect2(Vector2(-w / 2.0, -total_h), Vector2(w, total_h))
	var accent: Color = Config.color("palette.collectible", Color(1.0, 0.8, 0.3))
	# glass body
	VectorArt.rounded_rect(self, body, GLASS, 26.0)
	VectorArt.rounded_outline(self, body, accent if selected else GLASS_EDGE, 26.0, 7.0 if selected else 5.0)
	# neck and cap
	VectorArt.rounded_rect(self, Rect2(-28.0, -total_h - 28.0, 56.0, 30.0), GLASS, 12.0)
	VectorArt.rounded_rect(self, Rect2(-33.0, -total_h - 42.0, 66.0, 16.0), Config.color("palette.player", Color(0.3, 0.6, 0.9)), 8.0)
	# colour segments from the bottom up
	var y := -26.0
	for i in segments.size():
		var name := segments[i]
		var colour: Color = colours.get(name, Color(1.0, 1.0, 1.0))
		if flash > 0.0 and i == segments.size() - 1:
			colour = colour.lerp(Color.WHITE, flash * 0.35)
		VectorArt.rounded_rect(self, Rect2(-w / 2.0 + 8.0, y - seg_h + 4.0, w - 16.0, seg_h - 5.0), colour, 10.0)
		VectorArt.rounded_rect(self, Rect2(-w / 2.0 + 8.0, y - seg_h + 4.0, w - 16.0, 10.0), colour.lightened(0.28), 5.0)
		y -= seg_h
	# glass shine
	VectorArt.rounded_rect(self, Rect2(-w / 2.0 + 16.0, -total_h + 16.0, 14.0, total_h - 32.0), SHINE, 7.0)
	if selected:
		VectorArt.ring(self, Vector2(0.0, -total_h / 2.0), 36.0, accent, 5.0)
		VectorArt.dot(self, Vector2(0.0, -total_h / 2.0), 7.0, accent)
