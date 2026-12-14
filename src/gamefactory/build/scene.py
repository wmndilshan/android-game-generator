"""SCENE Tool Registry"""
from pathlib import Path

from gamefactory.core.config import WORKSPACE


def _resolve(path: str) -> Path:
    p = Path(path)
    if not p.is_absolute():
        p = WORKSPACE / p
    return p

def create_scene(path: str, root_type: str = "Node3D", content: str = None) -> str:
    """
    Create a Godot scene file .tscn
    If content is provided, use it. Otherwise create minimal scene.
    """
    p = _resolve(path)
    p.parent.mkdir(parents=True, exist_ok=True)

    if content:
        p.write_text(content)
        return str(p)

    if root_type in ["Node2D", "Node3D", "Control"]:
        tscn = f"""[gd_scene load_steps=2 format=3 uid="uid://b{abs(hash(str(p)))%100000000}"]

[ext_resource type="Script" path="res://scripts/core/{p.stem.lower()}.gd" id="1_abc"]

[node name="{p.stem}" type="{root_type}"]
script = ExtResource("1_abc")
"""
    else:
        tscn = f"""[gd_scene format=3 uid="uid://b{abs(hash(str(p)))%100000000}"]

[node name="{p.stem}" type="{root_type}"]
"""
    p.write_text(tscn)
    return str(p)

def inspect_scene(path: str) -> dict:
    p = _resolve(path)
    if not p.exists():
        return {"exists": False, "path": str(p)}
    content = p.read_text()[:5000]
    lines = content.splitlines()
    nodes = [l for l in lines if l.startswith("[node")]
    return {
        "exists": True,
        "path": str(p),
        "node_count": len(nodes),
        "preview": content[:2000]
    }

def modify_scene(path: str, new_content: str) -> str:
    p = _resolve(path)
    if not p.exists():
        raise FileNotFoundError(f"Scene not found: {path}")
    p.write_text(new_content)
    return str(p)

def instantiate_scene(scene_path: str, parent_path: str) -> str:
    """
    Adds an instance of scene_path to parent_path scene
    Simple textual insertion for .tscn
    """
    parent = _resolve(parent_path)
    child = _resolve(scene_path)
    if not parent.exists():
        raise FileNotFoundError(f"Parent scene not found: {parent_path}")
    if not child.exists():
        raise FileNotFoundError(f"Child scene not found: {scene_path}")

    content = parent.read_text()
    rel_path = f"res://{child.relative_to(WORKSPACE / 'project')}" if "project" in str(child) else str(child)
    instance_name = child.stem
    addition = f'\n[ext_resource type="PackedScene" path="{rel_path}" id="{abs(hash(rel_path))%10000}"]\n[node name="{instance_name}" parent="." instance=ExtResource("{abs(hash(rel_path))%10000}")]\n'
    content += "\n" + addition
    parent.write_text(content)
    return str(parent)

def create_script_template(script_path: str, template_type: str = "node3d") -> str:
    p = _resolve(script_path)
    p.parent.mkdir(parents=True, exist_ok=True)

    templates = {
        "player_3d": """extends CharacterBody3D

@export var speed: float = 5.0
@export var jump_velocity: float = 4.5
@export var mouse_sensitivity: float = 0.003
@export var health: int = 100

var gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")

@onready var camera_pivot: Node3D = $CameraPivot
@onready var camera: Camera3D = $CameraPivot/Camera3D

func _ready():
    Input.set_mouse_mode(Input.MOUSE_MODE_CAPTURED)

func _unhandled_input(event):
    if event is InputEventMouseMotion and Input.get_mouse_mode() == Input.MOUSE_MODE_CAPTURED:
        rotate_y(-event.relative.x * mouse_sensitivity)
        camera_pivot.rotate_x(-event.relative.y * mouse_sensitivity)
        camera_pivot.rotation.x = clamp(camera_pivot.rotation.x, -PI/2 + 0.1, PI/2 - 0.1)
    if event.is_action_pressed("ui_cancel"):
        Input.set_mouse_mode(Input.MOUSE_MODE_VISIBLE)

func _physics_process(delta):
    if not is_on_floor():
        velocity.y -= gravity * delta

    var input_dir = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
    var direction = (transform.basis * Vector3(input_dir.x, 0, input_dir.y)).normalized()

    if direction:
        velocity.x = direction.x * speed
        velocity.z = direction.z * speed
    else:
        velocity.x = move_toward(velocity.x, 0, speed)
        velocity.z = move_toward(velocity.z, 0, speed)

    if Input.is_action_just_pressed("jump") and is_on_floor():
        velocity.y = jump_velocity

    move_and_slide()

func take_damage(amount: int):
    health -= amount
    if health <= 0:
        get_tree().reload_current_scene()
""",
        "enemy_chase": """extends CharacterBody3D

@export var speed: float = 2.5
@export var health: int = 50
@export var damage: int = 10
@export var chase_range: float = 15.0

var player: Node3D = null
var gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")

func _ready():
    # Find player in group
    var players = get_tree().get_nodes_in_group("player")
    if players.size() > 0:
        player = players[0]

func _physics_process(delta):
    if not is_on_floor():
        velocity.y -= gravity * delta

    if player and global_position.distance_to(player.global_position) < chase_range:
        var dir = (player.global_position - global_position).normalized()
        dir.y = 0
        velocity.x = dir.x * speed
        velocity.z = dir.z * speed
        look_at(player.global_position, Vector3.UP)
    else:
        velocity.x = move_toward(velocity.x, 0, speed)
        velocity.z = move_toward(velocity.z, 0, speed)

    move_and_slide()

func take_damage(amount: int):
    health -= amount
    if health <= 0:
        queue_free()
""",
        "coin": """extends Area3D

@export var value: int = 1
@export var rotation_speed: float = 2.0

func _ready():
    body_entered.connect(_on_body_entered)

func _process(delta):
    rotate_y(rotation_speed * delta)

func _on_body_entered(body):
    if body.is_in_group("player"):
        # Assuming GameManager exists
        var gm = get_tree().get_first_node_in_group("game_manager")
        if gm and gm.has_method("add_coin"):
            gm.add_coin(value)
        queue_free()
""",
        "game_manager": """extends Node

signal coin_collected(total: int)
signal health_changed(new_health: int)
signal game_won
signal game_over

var coins: int = 0
var total_coins: int = 10

func add_coin(amount: int = 1):
    coins += amount
    coin_collected.emit(coins)
    if coins >= total_coins:
        game_won.emit()

func _ready():
    add_to_group("game_manager")
"""
    }

    content = templates.get(template_type, f"extends {template_type.capitalize()}\n\nfunc _ready():\n    pass\n")
    p.write_text(content)
    return str(p)
