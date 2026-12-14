shader_type spatial;
render_mode cull_back;

uniform vec4 tint : source_color = vec4(1.0);
uniform int steps = 3;
uniform float shade_floor = 0.42;
uniform float rim_strength = 0.35;
uniform float rim_power = 2.6;
uniform vec4 rim_color : source_color = vec4(1.0, 0.95, 0.85, 1.0);
uniform float flash : hint_range(0.0, 1.0) = 0.0;
uniform bool use_vertex_color = true;
uniform float wind_strength = 0.0;
uniform float wind_speed = 1.5;

void vertex() {
	if (wind_strength > 0.0) {
		vec3 world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		float sway = sin(TIME * wind_speed + world.x * 0.35 + world.z * 0.27) * wind_strength;
		float height_factor = clamp(VERTEX.y * 0.22, 0.0, 1.0);
		VERTEX.x += sway * height_factor * height_factor;
		VERTEX.z += sway * 0.6 * height_factor * height_factor;
	}
}

void fragment() {
	vec3 base = tint.rgb;
	if (use_vertex_color) {
		base *= COLOR.rgb;
	}
	ALBEDO = mix(base, vec3(1.0), flash);
	ROUGHNESS = 0.9;
	SPECULAR = 0.0;
}

void light() {
	float lambert = clamp(dot(NORMAL, LIGHT), 0.0, 1.0);
	float banded = floor(lambert * float(steps) + 0.5) / float(steps);
	float lit = mix(shade_floor, 1.0, banded);
	DIFFUSE_LIGHT += ALBEDO * LIGHT_COLOR * lit * ATTENUATION / 3.14159;
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), rim_power);
	DIFFUSE_LIGHT += rim_color.rgb * rim * rim_strength * ATTENUATION * clamp(lambert + 0.25, 0.0, 1.0);
}
