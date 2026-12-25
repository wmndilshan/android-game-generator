"""Build game_config.json and scaffold a Godot project from a Game IR."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.content.ambience import AMBIENCE
from gamefactory.content.music import write_music
from gamefactory.content.story import fallback_story, normalize_story
from gamefactory.content.textures import write_textures
from gamefactory.kits.catalog import (
    ENVIRONMENT_ALIASES,
    KIT_DIR,
    KITS,
    PALETTES,
    _actors,
    _entities,
    _furniture,
    _hdri,
    _material,
    _palette,
    _plural,
    _scene_paths,
    _surfaces,
    _text,
    choose_kit,
)
from gamefactory.content.worldgen import build_world_recipe
from gamefactory.kits.look import _look
from gamefactory.pipeline.tools.generate import SFX, write_wav


def _guess_fill_mode(ir: Dict[str, Any]) -> str:
    """Pick the puzzle2d pack mode from the idea's own words."""
    game = ir.get("game", {})
    genre = game.get("genre", [])
    genre = " ".join(genre) if isinstance(genre, list) else str(genre)
    text = (genre + " " + " ".join(ir.get("mechanics", [])) + " " + str(game.get("title", ""))).lower()
    if any(word in text for word in ("bottle", "water sort", "water_sort", "liquid", "pour", "sort")):
        return "water_sort"
    if any(word in text for word in ("bus", "bus_fill", "boarding", "seats", "crowd", "queue")):
        return "bus_fill"
    if any(word in text for word in ("save me", "save_me", "pull the pin", "pull pin", "pull_pin", "rescue", "pin")):
        return "save_me"
    return "auto"


def build_config(ir: Dict[str, Any], assets: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    assets = assets or []
    choice = choose_kit(ir)
    kit = choice["kit"]
    game, world, player = ir.get("game", {}), ir.get("world", {}), ir.get("player", {})
    environment = world.get("environment", "forest")
    enemies = _entities(ir, ("enemy", "boss"))
    collectible_entities = _entities(ir, ("collectible",))
    mechanics = " ".join(ir.get("mechanics", [])).lower()
    wants_collectibles = bool(collectible_entities) or any(word in mechanics for word in ("coin", "collect", "gem", "star"))
    collectibles: Optional[Dict[str, Any]] = None
    if wants_collectibles:
        name = collectible_entities[0].get("id", "coin") if collectible_entities else "coin"
        collectibles = {"id": name, "label": _plural(name), "count": 14}

    win = (ir.get("win_condition") or {}).get("type", "")
    win = win.lower() if isinstance(win, str) else ""
    if kit == "racing":
        objective = {"type": "laps", "target": 3, "intro": "Race! Finish 3 laps."}
    elif kit == "runner":
        objective = {"type": "distance", "target": 1200, "intro": "Run as far as you can!"}
    elif kit == "story":
        objective = {"type": "story", "target": 1, "intro": "Make your choices - they change the ending."}
    elif kit == "puzzle2d":
        objective = {"type": "levels", "target": 12, "intro": "Solve every level to finish the pack."}
    elif kit == "blank":
        objective = {"type": "collect_all", "target": 5, "intro": "Collect the glowing orbs to win."}
    elif kit == "platformer":
        objective = {"type": "reach_goal", "target": 1, "intro": "Reach the flag!"}
    elif "boss" in win:
        objective = {"type": "boss_defeated", "target": 1, "intro": "Defeat the boss to win."}
    elif "surviv" in win or "time" in win:
        objective = {"type": "survive", "target": 90, "intro": "Survive until the timer ends."}
    elif "collect" in win and collectibles:
        objective = {"type": "collect_all", "target": collectibles["count"], "intro": f"Collect every {collectibles['id'].replace('_', ' ')}."}
    else:
        objective = {"type": "kill_all", "target": 12, "intro": "Eliminate every enemy."}

    controls: Dict[str, Any]
    if kit == "racing":
        controls = {"joystick": True, "look_drag": False, "buttons": [{"action": "gas", "label": "GAS"}, {"action": "brake", "label": "BRAKE"}]}
    elif kit == "runner":
        controls = {"joystick": False, "look_drag": False, "buttons": [{"action": "jump", "label": "JUMP"}, {"action": "slide", "label": "SLIDE"}]}
    elif kit == "platformer":
        controls = {"joystick": True, "look_drag": False, "buttons": [{"action": "jump", "label": "JUMP"}]}
    elif kit == "story":
        controls = {"joystick": False, "look_drag": False, "buttons": []}
    elif kit == "puzzle2d":
        controls = {"joystick": False, "look_drag": False, "buttons": []}
    elif kit == "blank":
        controls = {"joystick": True, "look_drag": False, "buttons": [{"action": "fire", "label": "ACT"}]}
    elif choice["camera"] == "top_down":
        controls = {"joystick": True, "look_drag": False, "buttons": [{"action": "fire", "label": "FIRE"}]}
    else:
        controls = {"joystick": True, "look_drag": True, "buttons": [{"action": "fire", "label": "FIRE"}, {"action": "jump", "label": "JUMP"}]}

    score_label = {"racing": "Lap", "runner": "Distance", "blank": "Score", "puzzle2d": "Level"}.get(kit)
    if score_label is None:
        score_label = collectibles["label"] if (collectibles and objective["type"] in ("collect_all",) or kit == "platformer" and collectibles) else ("Kills" if kit == "shooter" else "Score")

    behaviours = ("melee", "ranged", "tank")
    enemy_types = [
        {
            "id": e.get("id", "enemy"),
            "health": e.get("health", 40),
            "speed": 2.6 + 0.6 * (index % 3),
            "damage": 8 + 2 * (index % 3),
            "behaviour": e.get("behaviour") or behaviours[index % 3],
        }
        for index, e in enumerate(enemies)
        if e.get("type") != "boss"
    ] or [
        {"id": "grunt", "health": 40, "speed": 3.0, "damage": 9, "behaviour": "melee"},
        {"id": "gunner", "health": 32, "speed": 2.8, "damage": 8, "behaviour": "ranged"},
        {"id": "brute", "health": 70, "speed": 2.2, "damage": 14, "behaviour": "tank"},
    ]

    seed = abs(hash(game.get("title", "game"))) % 10000
    look = {**_look(ir, environment, kit), "hdri": _hdri(assets)}
    prop_count = 40
    arena = 60.0
    half_size = None
    if kit == "shooter":
        half_size = arena * 1.4
    elif kit == "racing":
        half_size = 260.0
        prop_count = 70
    elif kit == "blank":
        half_size = 80.0
    if kit == "puzzle2d":
        world_gen = {"enabled": False, "props": {"count": 0}}
    else:
        world_gen = build_world_recipe(
            seed=seed,
            environment=environment,
            kit=kit,
            half_size=half_size,
            prop_count=prop_count,
            look_tier=str(look.get("tier", "standard")),
        )

    return {
        "title": game.get("title", "Game"),
        "kit": kit,
        "camera": choice["camera"],
        "environment": environment,
        "seed": seed,
        "palette": _palette(environment),
        "lighting": {"fog": environment not in ("space",), "fog_density": 0.012 if environment in ("forest", "dungeon", "snow") else 0.005, "shadows": True},
        "player": {"health_perk": 34.0 if kit == "runner" else 25.0, "health": float(player.get("health", 100)), "speed": max(5.0, min(float(player.get("speed", 5.0)) * 1.25, 9.0)), "damage": 18, "fire_rate": 0.22},
        "enemies": {"count": 12, "max_alive": 6, "boss": any(e.get("type") == "boss" for e in enemies) or "boss" in win, "types": enemy_types, "heal_drop": 0.18},
        "collectibles": collectibles,
        "objective": objective,
        "hud": {"score_label": score_label, "show_health": kit in ("shooter", "runner", "platformer"), "win_text": "FINISHED!" if kit in ("racing", "puzzle2d") else "VICTORY", "lose_text": "GAME OVER"},
        "controls": controls,
        "props": {"scenes": [] if kit == "puzzle2d" else _scene_paths(assets), "count": 0 if kit == "puzzle2d" else int(world_gen["props"]["count"])},
        "ground_material": None if kit == "puzzle2d" else _material(assets),
        "surfaces": {} if kit == "puzzle2d" else _surfaces(assets),
        "look": look,
        "world_gen": world_gen,
        "arena": int(arena),
        "orientation": KITS[kit]["orientation"],
        "perks": PERKS[kit],
        "hints": HINTS[kit],
        "actors": {} if kit == "puzzle2d" else _actors(assets),
        "furniture": {} if kit == "puzzle2d" else _furniture(assets),
        **({"gameplay": {"mode": _guess_fill_mode(ir)}} if kit == "puzzle2d" else {}),
        **({"editor": {"enabled": "auto"}} if kit == "puzzle2d" else {}),
    }


TITLE_SCENE = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://scripts/common/Title.gd" id="1"]

[node name="Title" type="Control"]
layout_mode = 3
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
script = ExtResource("1")
"""

MAIN_SCENE = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://scripts/kit/{script}" id="1"]

[node name="Main" type="Node3D"]
script = ExtResource("1")
"""

MAIN_SCENE_2D = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://scripts/kit/{script}" id="1"]

[node name="Main" type="Node2D"]
script = ExtResource("1")
"""

PERKS: Dict[str, List[Dict[str, Any]]] = {
    "shooter": [
        {"id": "damage", "label": "Heavy rounds", "desc": "+20% weapon damage per level", "max": 3, "cost": 40},
        {"id": "health", "label": "Tough skin", "desc": "+25 max health per level", "max": 3, "cost": 40},
        {"id": "speed", "label": "Light boots", "desc": "+6% move speed per level", "max": 3, "cost": 30},
        {"id": "fire_rate", "label": "Quick trigger", "desc": "+15% fire rate per level", "max": 3, "cost": 50},
    ],
    "racing": [
        {"id": "top_speed", "label": "Tuned engine", "desc": "+6% top speed per level", "max": 3, "cost": 50},
        {"id": "acceleration", "label": "Launch control", "desc": "+12% acceleration per level", "max": 3, "cost": 40},
    ],
    "runner": [
        {"id": "shield", "label": "Starting shield", "desc": "Begin each run with a shield", "max": 1, "cost": 60},
        {"id": "magnet", "label": "Coin magnet", "desc": "Start runs with a magnet that pulls gems", "max": 1, "cost": 55},
        {"id": "health", "label": "Extra life", "desc": "+34 max health per level", "max": 2, "cost": 50},
    ],
    "platformer": [
        {"id": "double_jump", "label": "Double jump", "desc": "Jump again in mid-air", "max": 1, "cost": 80},
        {"id": "health", "label": "Extra heart", "desc": "+25 max health per level", "max": 2, "cost": 40},
    ],
    "blank": [{"id": "health", "label": "Tough skin", "desc": "+25 max health per level", "max": 3, "cost": 40}],
    "story": [],
    "puzzle2d": [],
}

HINTS: Dict[str, List[str]] = {
    "shooter": ["Left stick moves", "Drag the right side to look around", "Hold FIRE - auto-aim helps", "Watch for melee, ranged and tank foes"],
    "racing": ["Steer with the left stick", "Hold GAS to accelerate", "Drive over glowing pads for a speed boost"],
    "runner": ["Swipe left or right to change lanes", "Swipe up to jump, down to slide", "Grab shields and magnets"],
    "platformer": ["Left stick runs", "Tap JUMP - hold for a higher jump", "Watch moving and crumbling platforms", "Stomp enemies from above"],
    "blank": ["Left stick moves", "Collect the glowing orbs", "Tap ACT for a hint"],
    "story": ["Tap to advance the dialogue", "Your choices change how people feel about you", "Gold choices cost shards but open special paths"],
    "puzzle2d": ["Tap one bottle, then another to pour", "Only pour onto empty or the same colour", "UNDO when you pour wrong", "Stuck? Restart from the pause menu"],
}

PROJECT_GODOT = """config_version=5

[application]

config/name="{title}"
run/main_scene="res://scenes/main/Title.tscn"
config/features=PackedStringArray("4.4", "Mobile")
config/icon="res://icon.svg"
boot_splash/bg_color=Color(0.09, 0.1, 0.12, 1)

[autoload]

Config="*res://scripts/common/Config.gd"
Game="*res://scripts/common/Game.gd"
Sfx="*res://scripts/common/Sfx.gd"
Save="*res://scripts/common/Save.gd"
Music="*res://scripts/common/Music.gd"
Capture="*res://scripts/common/Capture.gd"

[display]

window/size/viewport_width={width}
window/size/viewport_height={height}
window/stretch/mode="canvas_items"
window/stretch/aspect="expand"
window/handheld/orientation={orientation}

[input_devices]

pointing/emulate_touch_from_mouse=true

[rendering]

renderer/rendering_method="mobile"
renderer/rendering_method.mobile="mobile"
textures/vram_compression/import_etc2_astc=true
"""

ICON = '<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128"><rect width="128" height="128" rx="24" fill="{colour}"/><circle cx="64" cy="64" r="30" fill="#fff" opacity="0.9"/></svg>'

SOUNDS = {"shoot": "shoot", "hit": "hit", "pickup": "pickup", "jump": "jump", "win": "coin", "lose": "death", "boost": "explosion"}


def _attach_baked_world(project_path: Path, config: Dict[str, Any]) -> None:
    """Bake a real heightfield world into exploration kits (shooter/blank)."""
    from gamefactory.content.worldgen.architecture.library import generate_building_library
    from gamefactory.content.worldgen.bake import bake_world
    from gamefactory.content.worldgen.foliage import prepare_foliage_assets
    from gamefactory.content.worldgen.materials import prepare_urban_materials
    from gamefactory.content.worldgen.objects.library import generate_library

    env = str(config.get("environment", "forest"))
    preset = "alpine" if env in ("snow", "mountain") else "tropical" if env in ("beach", "jungle") else "heartland"
    seed = int(config.get("seed", 7))
    bake = bake_world(seed=seed, preset=preset, out_dir=project_path)
    bake.pop("_heights", None)
    bake.pop("_colors", None)
    foliage = prepare_foliage_assets(project_path)
    foliage.update(prepare_urban_materials(project_path))
    bake["foliage"] = foliage
    objects_manifest = generate_library(project_path / "assets" / "objects", seed=seed + 17, variants=3)
    bake["objects"] = objects_manifest
    generate_building_library(project_path / "assets" / "buildings", seed=seed + 41, variants=2)
    bake["building_library"] = {"seed": seed + 41}
    (project_path / "world_bake.json").write_text(
        json.dumps({k: v for k, v in bake.items() if not str(k).startswith("_")}, indent=2)
    )
    common = project_path / "scripts" / "common"
    common.mkdir(parents=True, exist_ok=True)
    for name in ("VegetationFactory.gd", "ArchitectureFactory.gd"):
        src = KIT_DIR / "worldview" / name
        if src.exists():
            shutil.copy(src, common / name)
    world_gen = dict(config.get("world_gen") or {})
    world_gen["mode"] = "bake"
    world_gen["bake_path"] = "res://world_bake.json"
    world_gen["preset"] = preset
    world_gen["enabled"] = True
    config["world_gen"] = world_gen
    config["look"] = {**(config.get("look") or {}), "preset": bake.get("lighting", "golden_hour")}


def _copy_script_tree(source: Path, destination: Path) -> None:
    """Copy GDScript and shader files from one kit folder into the Godot project.

    A missing source directory is ignored so optional groups (for example systems)
    can be added without a special case at the call site.
    """
    if not source.is_dir():
        return
    destination.mkdir(parents=True, exist_ok=True)
    for path in (*source.glob("*.gd"), *source.glob("*.gdshader"), *source.glob("*.md")):
        shutil.copy(path, destination / path.name)


def _write_levels_pack(project_path: Path, config: Dict[str, Any]) -> int:
    """Generate and validate a starter levels.json for the puzzle2d kit."""
    from gamefactory.levels import generate_pack, validate_pack

    mode = str((config.get("gameplay") or {}).get("mode", "auto"))
    count = int((config.get("objective") or {}).get("target", 12))
    pack = generate_pack(mode, count=max(count, 6), seed=int(config.get("seed", 7)))
    errors, _ = validate_pack(pack)
    if errors:
        raise ValueError(f"generated levels.json failed validation: {errors[:3]}")
    (project_path / "levels.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(pack["levels"])


def scaffold_project(ir: Dict[str, Any], project_path: Path, assets: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Write a bootable Godot project for the IR's genre kit.

    Copies ``kits/gd/common``, the genre kit, and ``kits/gd/systems`` (Inventory, QuestLog).
    Also copies VegetationFactory and ArchitectureFactory into ``scripts/common`` because
    World.gd names those types. Numbers and text live in game_config.json.
    """
    project_path = Path(project_path)
    config = build_config(ir, assets)
    kit = config["kit"]

    for folder, target in (("common", "scripts/common"), (kit, "scripts/kit"), ("systems", "scripts/systems")):
        _copy_script_tree(KIT_DIR / folder, project_path / target)

    # World.gd names these types, including on kits that never bake a town.
    for name in ("VegetationFactory.gd", "ArchitectureFactory.gd"):
        src = KIT_DIR / "worldview" / name
        if src.exists():
            shutil.copy(src, project_path / "scripts" / "common" / name)

    story: Dict[str, Any] = {}
    if kit == "story":
        story = normalize_story(ir.get("story") or fallback_story(config["title"]))
        config["title"] = story["title"]
        config["ui"] = story["ui"]
        config["language"] = story["language"]
        config["story_shards"] = any(c.get("premium") for n in story["nodes"] for c in n.get("choices", []))
        config["objective"]["intro"] = story.get("logline", "")

    config["textures"] = {} if kit == "puzzle2d" else write_textures(project_path, config["palette"]["ground"], config["palette"]["accent"], config["seed"])
    # Exploration kits get the full heightfield bake (terrain + foliage + buildings).
    if kit in ("shooter", "blank"):
        _attach_baked_world(project_path, config)
    if kit == "puzzle2d":
        level_count = _write_levels_pack(project_path, config)
        config["objective"]["target"] = level_count
    (project_path / "game_config.json").write_text(json.dumps(config, indent=2))
    if kit == "story":
        (project_path / "story.json").write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding="utf-8")
    (project_path / "scenes" / "main").mkdir(parents=True, exist_ok=True)
    scene_template = MAIN_SCENE_2D if kit == "puzzle2d" else MAIN_SCENE
    (project_path / "scenes" / "main" / "Main.tscn").write_text(scene_template.format(script=KITS[kit]["script"]))
    (project_path / "scenes" / "main" / "Title.tscn").write_text(TITLE_SCENE)

    portrait = config["orientation"] == "portrait"
    safe_title = re.sub(r'["\\]', "", config["title"])
    (project_path / "project.godot").write_text(
        PROJECT_GODOT.format(title=safe_title, width=720 if portrait else 1280, height=1280 if portrait else 720, orientation=1 if portrait else 0)
    )
    if story.get("language") == "si":
        fonts = project_path / "fonts"
        fonts.mkdir(exist_ok=True)
        shutil.copy(KIT_DIR.parent / "fonts" / "NotoSansSinhala-Regular.ttf", fonts / "NotoSansSinhala-Regular.ttf")
        godot = project_path / "project.godot"
        godot.write_text(godot.read_text() + '\n[gui]\n\ntheme/custom_font="res://fonts/NotoSansSinhala-Regular.ttf"\n')
    (project_path / "icon.svg").write_text(ICON.format(colour=config["palette"]["accent"]))

    write_music(project_path / "audio" / "music" / "loop.wav", config["look"]["preset"], config["seed"])
    for name, source in SOUNDS.items():
        write_wav(SFX[source](), project_path / "audio" / "sfx" / f"{name}.wav")
    if kit == "story":
        for name, make in AMBIENCE.items():
            write_wav(make(), project_path / "audio" / "sfx" / f"{name}.wav")
    return config
