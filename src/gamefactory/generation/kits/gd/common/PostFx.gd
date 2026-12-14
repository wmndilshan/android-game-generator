class_name PostFx
extends CanvasLayer
## Cheap screen finish: soft vignette and a faint warm grade over the 3D view, below the HUD. Standard and high tiers only.

func _ready() -> void:
	layer = 5
	if not bool(Looks.tier()["grade"]):
		queue_free()
		return
	var rect := ColorRect.new()
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var material := ShaderMaterial.new()
	material.shader = load("res://scripts/common/grade.gdshader") as Shader
	material.set_shader_parameter("vignette", Config.number("look.vignette", 0.34))
	rect.material = material
	add_child(rect)
