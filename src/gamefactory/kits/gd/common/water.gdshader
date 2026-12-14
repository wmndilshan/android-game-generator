shader_type spatial;
render_mode cull_disabled, specular_schlick_ggx;

uniform vec4 shallow : source_color = vec4(0.12, 0.55, 0.62, 1.0);
uniform vec4 deep : source_color = vec4(0.03, 0.2, 0.34, 1.0);
uniform float wave_height = 0.05;
uniform float wave_scale = 0.25;

float wave(vec2 p, float t) {
	return sin(p.x * wave_scale + t) * cos(p.y * wave_scale * 0.8 + t * 0.7) + 0.5 * sin((p.x + p.y) * wave_scale * 1.7 - t * 1.3);
}

void vertex() {
	VERTEX.y += wave(VERTEX.xz, TIME) * wave_height;
}

void fragment() {
	vec2 p = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
	float eps = 0.2;
	float dx = wave(p + vec2(eps, 0.0), TIME) - wave(p - vec2(eps, 0.0), TIME);
	float dz = wave(p + vec2(0.0, eps), TIME) - wave(p - vec2(0.0, eps), TIME);
	NORMAL = normalize(NORMAL + vec3(dx, 0.0, dz) * 0.6);
	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	ALBEDO = mix(shallow.rgb, deep.rgb, clamp(fresnel * 0.8 + 0.2, 0.0, 1.0));
	ROUGHNESS = 0.08;
	SPECULAR = 0.9;
	METALLIC = 0.0;
	ALPHA = mix(0.78, 0.95, fresnel);
}
