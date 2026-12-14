class_name Looks
extends RefCounted
## Materials, lighting presets and quality tiers. Kits and agents call these instead of hand-writing materials and environments.

static var _toon_shader: Shader = null
static var _material_cache: Dictionary = {}

const PRESETS: Dictionary = {
	"daylight": {"ambient": 0.45, "sun": 1.1, "sun_pitch": -50.0, "sun_yaw": 38.0, "exposure": 0.95, "white": 6.0, "fog": 0.004, "glow": 0.12, "warmth": 0.0, "shadow_dist": 55.0},
	# Late-afternoon frontier light: long warm shadows, amber haze, soft bloom.
	"golden_hour": {"ambient": 0.38, "sun": 1.15, "sun_pitch": -18.0, "sun_yaw": 48.0, "exposure": 0.9, "white": 4.6, "fog": 0.011, "glow": 0.28, "warmth": 0.48, "shadow_dist": 90.0},
	"sunset": {"ambient": 0.42, "sun": 1.0, "sun_pitch": -16.0, "sun_yaw": 62.0, "exposure": 0.92, "white": 5.0, "fog": 0.01, "glow": 0.22, "warmth": 0.35, "shadow_dist": 70.0},
	"overcast": {"ambient": 0.55, "sun": 0.7, "sun_pitch": -58.0, "sun_yaw": 20.0, "exposure": 0.95, "white": 5.0, "fog": 0.009, "glow": 0.06, "warmth": -0.15, "shadow_dist": 50.0},
	"night": {"ambient": 0.28, "sun": 0.35, "sun_pitch": -40.0, "sun_yaw": 140.0, "exposure": 1.0, "white": 6.0, "fog": 0.012, "glow": 0.4, "warmth": -0.35, "shadow_dist": 45.0},
	"neon": {"ambient": 0.3, "sun": 0.3, "sun_pitch": -35.0, "sun_yaw": 120.0, "exposure": 1.05, "white": 6.0, "fog": 0.01, "glow": 0.6, "warmth": -0.2, "shadow_dist": 40.0},
}

const TIERS: Dictionary = {
	"low": {"shadow_size": 1024, "glow": false, "particles": 0.4, "shadows": true, "wind": false, "grade": false, "ssao": false, "grass": 0.0},
	"standard": {"shadow_size": 2048, "glow": true, "particles": 1.0, "shadows": true, "wind": true, "grade": true, "ssao": false, "grass": 0.6},
	"high": {"shadow_size": 4096, "glow": true, "particles": 1.6, "shadows": true, "wind": true, "grade": true, "ssao": true, "grass": 1.0},
}


static func tier() -> Dictionary:
	return TIERS.get(str(Config.value("look.tier", "low")), TIERS["low"])


static func preset(override: String = "") -> Dictionary:
	var name: String = override if override != "" else str(Config.value("look.preset", "daylight"))
	return PRESETS.get(name, PRESETS["daylight"])


static func toon(colour: Color = Color.WHITE, use_vertex_color: bool = true, steps: int = 3, rim: float = 0.35) -> ShaderMaterial:
	var key := "toon:%s:%s:%d:%.2f" % [colour.to_html(), use_vertex_color, steps, rim]
	if _material_cache.has(key):
		return _material_cache[key]
	if _toon_shader == null:
		_toon_shader = load("res://scripts/common/toon.gdshader") as Shader
	var material := ShaderMaterial.new()
	material.shader = _toon_shader
	material.set_shader_parameter("tint", colour)
	material.set_shader_parameter("use_vertex_color", use_vertex_color)
	material.set_shader_parameter("steps", steps)
	material.set_shader_parameter("rim_strength", rim)
	_material_cache[key] = material
	return material


static func foliage() -> ShaderMaterial:
	"""Vertex-colour toon material whose upper vertices sway in the wind (standard and high tiers)."""
	var key := "foliage"
	if _material_cache.has(key):
		return _material_cache[key]
	var material: ShaderMaterial = toon(Color.WHITE, true, 3, 0.3).duplicate() as ShaderMaterial
	material.set_shader_parameter("wind_strength", 0.16 if bool(tier()["wind"]) else 0.0)
	_material_cache[key] = material
	return material


static func unique_toon(colour: Color = Color.WHITE, use_vertex_color: bool = true) -> ShaderMaterial:
	var material: ShaderMaterial = toon(colour, use_vertex_color).duplicate() as ShaderMaterial
	return material


static func surface(role: String, tile_meters: float = 3.0, fallback: Color = Color(0.5, 0.5, 0.5)) -> Material:
	"""A world-space (triplanar) PBR surface for a role such as ground, road, rock or wall; falls back to generated textures."""
	var key := "surface:%s:%.2f" % [role, tile_meters]
	if _material_cache.has(key):
		return _material_cache[key]
	var material: StandardMaterial3D = null
	var path: String = str(Config.value("surfaces." + role, ""))
	if path != "" and ResourceLoader.exists(path):
		var loaded: StandardMaterial3D = load(path) as StandardMaterial3D
		if loaded != null:
			material = loaded.duplicate() as StandardMaterial3D
	if material == null:
		material = StandardMaterial3D.new()
		material.roughness = 0.95
		var generated_key: String = {"ground": "ground", "road": "asphalt"}.get(role, "accent")
		var generated: String = str(Config.value("textures." + generated_key, ""))
		if generated != "" and ResourceLoader.exists(generated):
			material.albedo_texture = load(generated) as Texture2D
		else:
			material.albedo_color = fallback
	material.uv1_triplanar = true
	material.uv1_world_triplanar = true
	material.uv1_scale = Vector3.ONE / maxf(tile_meters, 0.1)
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	_material_cache[key] = material
	return material


static func matte(colour: Color, roughness: float = 0.92) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = colour
	material.roughness = roughness
	return material


static func emissive(colour: Color, energy: float = 1.6) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = colour
	material.emission_enabled = true
	material.emission = colour
	material.emission_energy_multiplier = energy
	return material


static func shade(colour: Color, amount: float) -> Color:
	return colour.darkened(amount) if amount > 0.0 else colour.lightened(-amount)


static func vary(colour: Color, rng: RandomNumberGenerator, amount: float = 0.1) -> Color:
	return Color.from_hsv(
		fposmod(colour.h + rng.randf_range(-amount, amount) * 0.25, 1.0),
		clampf(colour.s + rng.randf_range(-amount, amount), 0.0, 1.0),
		clampf(colour.v + rng.randf_range(-amount, amount), 0.0, 1.0)
	)


static func build_environment(parent: Node3D, palette: Dictionary, preset_name: String = "") -> Environment:
	var settings: Dictionary = preset(preset_name)
	var level: Dictionary = tier()
	var top: Color = _colour(palette, "sky_top", Color(0.32, 0.5, 0.78))
	var horizon: Color = _colour(palette, "sky_horizon", Color(0.75, 0.82, 0.9))
	var warm: float = float(settings["warmth"])
	if warm > 0.0:
		horizon = horizon.lerp(Color(1.0, 0.62, 0.35), warm)
		top = top.lerp(Color(0.36, 0.3, 0.55), warm * 0.6)
	elif warm < 0.0:
		horizon = horizon.lerp(Color(0.45, 0.55, 0.75), -warm)
	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = top
	sky_material.sky_horizon_color = horizon
	sky_material.ground_horizon_color = horizon
	sky_material.ground_bottom_color = _colour(palette, "ground", Color(0.25, 0.35, 0.2)).darkened(0.5)
	sky_material.sun_angle_max = 25.0
	var sky := Sky.new()
	sky.sky_material = sky_material
	var hdri_path: String = str(Config.value("look.hdri", ""))
	if hdri_path != "" and ResourceLoader.exists(hdri_path):
		var panorama := PanoramaSkyMaterial.new()
		panorama.panorama = load(hdri_path) as Texture2D
		sky.sky_material = panorama
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = Config.number("look.ambient", float(settings["ambient"]))
	environment.tonemap_mode = Environment.TONE_MAPPER_ACES
	environment.tonemap_exposure = Config.number("look.exposure", float(settings["exposure"]))
	environment.tonemap_white = float(settings["white"])
	environment.fog_enabled = bool(Config.value("lighting.fog", true))
	environment.fog_light_color = horizon.lerp(Color(0.95, 0.78, 0.55), maxf(warm, 0.0) * 0.55).darkened(0.05)
	environment.fog_density = Config.number("look.fog", float(settings["fog"]))
	environment.fog_aerial_perspective = 0.55 if warm > 0.2 else 0.25
	environment.fog_sky_affect = 0.65 if warm > 0.2 else 0.4
	environment.adjustment_enabled = true
	environment.adjustment_saturation = Config.number("look.saturation", 1.08 if warm > 0.2 else 1.05)
	environment.adjustment_contrast = Config.number("look.contrast", 1.1 if warm > 0.2 else 1.08)
	if bool(level["glow"]):
		environment.glow_enabled = true
		environment.glow_intensity = float(settings["glow"])
		environment.glow_bloom = 0.08 if warm > 0.2 else 0.0
		environment.glow_hdr_threshold = 1.05 if warm > 0.2 else 1.2
	# SSAO needs Forward+; mobile/kit exports stay on Forward Mobile.
	if bool(level.get("ssao", false)) and str(ProjectSettings.get_setting("rendering/renderer/rendering_method", "")) == "forward_plus":
		environment.ssao_enabled = true
		environment.ssao_radius = 1.4
		environment.ssao_intensity = 0.55
	var holder := WorldEnvironment.new()
	holder.environment = environment
	parent.add_child(holder)

	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(float(settings["sun_pitch"]), float(settings["sun_yaw"]), 0.0)
	sun.light_energy = Config.number("look.sun", float(settings["sun"]))
	sun.light_color = _colour(palette, "sun", Color(1.0, 0.95, 0.85)).lerp(Color(1.0, 0.62, 0.32), maxf(warm, 0.0))
	sun.shadow_enabled = bool(level["shadows"]) and bool(Config.value("lighting.shadows", true))
	sun.shadow_bias = 0.05
	sun.shadow_normal_bias = 1.0
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	sun.directional_shadow_max_distance = float(settings.get("shadow_dist", 55.0))
	parent.add_child(sun)
	RenderingServer.directional_shadow_atlas_set_size(int(level["shadow_size"]), true)
	return environment


static func terrain(base: Color) -> StandardMaterial3D:
	"""Vertex-painted ground: meadows, banks and ridges tint in World; soft mobile PBR."""
	var key := "terrain:%s" % base.to_html()
	if _material_cache.has(key):
		return _material_cache[key]
	var material := StandardMaterial3D.new()
	material.albedo_color = base
	material.vertex_color_use_as_albedo = true
	material.roughness = 0.94
	material.metallic = 0.0
	var generated: String = str(Config.value("textures.ground", ""))
	if generated != "" and ResourceLoader.exists(generated):
		material.albedo_texture = load(generated) as Texture2D
		material.uv1_triplanar = true
		material.uv1_world_triplanar = true
		material.uv1_scale = Vector3(0.28, 0.28, 0.28)
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	_material_cache[key] = material
	return material


static func _colour(palette: Dictionary, key: String, fallback: Color) -> Color:
	var raw: Variant = palette.get(key, null)
	return Color.html(str(raw)) if raw != null else fallback
