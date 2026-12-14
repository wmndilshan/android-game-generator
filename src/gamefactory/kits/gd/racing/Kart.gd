class_name Kart
extends Node3D
## An arcade kart moved by simple kinematics; used for the player and the AI opponents.

var heading: float = 0.0
var speed: float = 0.0
var max_speed: float = 24.0
var acceleration: float = 14.0
var turn_rate: float = 1.9
var next_waypoint: int = 1
var laps: int = 0
var visited: int = 0
var finished: bool = false
var tint: Color = Color(0.8, 0.2, 0.2)
var is_player: bool = false
var _wheels: Array[Node3D] = []
var _model: Node3D
var steer_visual: float = 0.0
var boost_timer: float = 0.0


func _ready() -> void:
	_model = Models.kart(tint, int(tint.r * 1000.0))
	add_child(_model)
	for child in _model.get_children():
		if child.name.begins_with("Wheel"):
			_wheels.append(child as Node3D)


func forward() -> Vector3:
	return Vector3(-sin(heading), 0.0, -cos(heading))


func apply_boost(seconds: float = 1.4) -> void:
	boost_timer = maxf(boost_timer, seconds)


func drive(delta: float, steer: float, throttle: float, braking: bool, grip: float) -> void:
	boost_timer = maxf(boost_timer - delta, 0.0)
	var boost_factor: float = 1.35 if boost_timer > 0.0 else 1.0
	var wanted: float = max_speed * throttle * grip * boost_factor
	if braking:
		speed = move_toward(speed, 0.0, acceleration * 2.2 * delta)
	else:
		speed = move_toward(speed, wanted, acceleration * (1.4 if boost_timer > 0.0 else 1.0) * delta)
	var steering: float = steer * turn_rate * clampf(speed / 7.0, 0.0, 1.0)
	heading -= steering * delta
	position += forward() * speed * delta
	rotation.y = heading
	steer_visual = lerpf(steer_visual, steer, clampf(8.0 * delta, 0.0, 1.0))
	_model.rotation.z = lerpf(_model.rotation.z, -steer_visual * clampf(speed / max_speed, 0.0, 1.0) * 0.1, clampf(6.0 * delta, 0.0, 1.0))
	for wheel in _wheels:
		wheel.rotation.x += speed * delta * 2.4
		if wheel.position.z < 0.0:
			wheel.rotation.y = steer_visual * 0.4
