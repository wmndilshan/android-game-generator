class_name UiStyle
extends RefCounted
## Shared look for menus and HUD panels so every screen feels like the same game.

static func box(colour: Color, radius: int = 14, border: Color = Color(1, 1, 1, 0.0), margin: int = 14) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = colour
	style.set_corner_radius_all(radius)
	style.border_color = border
	style.set_border_width_all(2 if border.a > 0.0 else 0)
	style.content_margin_left = margin
	style.content_margin_right = margin
	style.content_margin_top = margin * 0.6
	style.content_margin_bottom = margin * 0.6
	style.shadow_color = Color(0, 0, 0, 0.3)
	style.shadow_size = 6
	return style


static func button(target: Button, colour: Color, font_size: int = 28) -> void:
	target.add_theme_stylebox_override("normal", box(colour, 18, Color(1, 1, 1, 0.25)))
	target.add_theme_stylebox_override("hover", box(colour.lightened(0.12), 18, Color(1, 1, 1, 0.45)))
	target.add_theme_stylebox_override("pressed", box(colour.darkened(0.18), 18, Color(1, 1, 1, 0.6)))
	target.add_theme_stylebox_override("disabled", box(colour.darkened(0.5).lerp(Color(0.2, 0.2, 0.22), 0.6), 18))
	target.add_theme_font_size_override("font_size", font_size)
	target.add_theme_color_override("font_color", Color.WHITE)
	target.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.6))
	target.add_theme_constant_override("outline_size", 4)


static func label(text: String, font_size: int, colour: Color = Color.WHITE) -> Label:
	var node := Label.new()
	node.text = text
	node.add_theme_font_size_override("font_size", font_size)
	node.add_theme_color_override("font_color", colour)
	node.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.8))
	node.add_theme_constant_override("outline_size", maxi(font_size / 8, 3))
	node.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	return node
