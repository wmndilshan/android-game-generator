shader_type canvas_item;

uniform float vignette : hint_range(0.0, 1.0) = 0.32;
uniform float softness : hint_range(0.1, 1.0) = 0.62;
uniform vec4 tint : source_color = vec4(1.0, 0.97, 0.92, 1.0);
uniform float tint_amount : hint_range(0.0, 0.5) = 0.06;

void fragment() {
	vec2 centred = UV - vec2(0.5);
	float edge = smoothstep(softness, 0.95, length(centred * vec2(1.0, 0.85)) * 1.45);
	COLOR = vec4(mix(vec3(0.0), tint.rgb, tint_amount), edge * vignette);
}
