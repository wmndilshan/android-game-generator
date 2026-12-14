"""Gameplay Test Generator - Generates semantic GameplayTestCase instances from Game IR."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass
class GameplayTestCase:
    test_id: str
    description: str
    preconditions: List[str] = field(default_factory=list)
    actions: List[Dict[str, Any]] = field(default_factory=list)
    expected_state: Dict[str, Any] = field(default_factory=dict)
    assertions: List[str] = field(default_factory=list)
    timeout_ms: int = 10000
    evidence_requirements: List[str] = field(default_factory=lambda: ["screencap_before", "screencap_after", "logcat", "telemetry"])
    severity: str = "HIGH"
    category: str = "GENERAL"

    @property
    def timeout(self) -> int:
        return self.timeout_ms

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GameplayTestCase":
        clean_data = dict(data)
        if "timeout" in clean_data and "timeout_ms" not in clean_data:
            clean_data["timeout_ms"] = clean_data.pop("timeout")
        return cls(**clean_data)


class GameplayTestGenerator:
    """
    Derives deterministic, semantic GameplayTestCase instances from any Game IR.
    Never hardcodes game-specific assumptions.
    """

    @staticmethod
    def calculate_ir_hash(game_ir: Dict[str, Any]) -> str:
        """Deterministic SHA-256 fingerprint of Game IR"""
        s = json.dumps(game_ir, sort_keys=True)
        return hashlib.sha256(s.encode("utf-8")).hexdigest()

    @staticmethod
    def calculate_test_plan_hash(tests: List[GameplayTestCase]) -> str:
        """Deterministic SHA-256 fingerprint of generated test plan"""
        s = json.dumps([t.to_dict() for t in tests], sort_keys=True)
        return hashlib.sha256(s.encode("utf-8")).hexdigest()

    def generate_from_game_ir(self, game_ir: Dict[str, Any]) -> List[GameplayTestCase]:
        tests: List[GameplayTestCase] = []

        mechanics = set(game_ir.get("mechanics", []))
        player = game_ir.get("player", {})
        win_cond = game_ir.get("win_condition", {}).get("type", "")
        lose_cond = game_ir.get("lose_condition", {}).get("type", "")
        entities = game_ir.get("entities", [])
        input_map = game_ir.get("input", {})

        entity_types = set()
        for e in entities:
            if isinstance(e, dict):
                entity_types.add(e.get("type", "").lower())
            elif isinstance(e, str):
                entity_types.add(e.lower())

        tests.append(GameplayTestCase(
            test_id="launch_game",
            description="Verify game launches successfully, initializes Godot viewport, and emits GAME_STARTED",
            preconditions=[],
            actions=[{"action": "launch", "params": {"duration": 3}}],
            expected_state={"game_started": True, "no_crash": True},
            assertions=["assert_game_started", "assert_no_crash"],
            timeout_ms=15000,
            severity="CRITICAL",
            category="LIFECYCLE"
        ))

        p_mov = player.get("movement", "")
        is_driving = "steering" in mechanics or "driving" in mechanics or p_mov == "vehicle"
        is_side_platformer = "platformer" in mechanics or game_ir.get("game", {}).get("camera") == "side_scroller"

        if ("movement" in mechanics or p_mov or "move" in input_map) and not is_driving:
            if not is_side_platformer:
                tests.append(GameplayTestCase(
                    test_id="player_moves_forward",
                    description="Verify player moves forward upon forward input drag/swipe",
                    preconditions=["launch_game"],
                    actions=[
                        {"action": "move_forward", "params": {"duration_ms": 700}},
                        {"action": "wait", "params": {"duration": 1}}
                    ],
                    expected_state={"player_position_changed": True, "axis": "forward"},
                    assertions=["assert_player_moved"],
                    timeout_ms=8000,
                    severity="HIGH",
                    category="MOVEMENT"
                ))

            tests.append(GameplayTestCase(
                test_id="player_moves_left",
                description="Verify player moves left upon left input swipe",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_left", "params": {"duration_ms": 700}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"player_position_changed": True, "axis": "left"},
                assertions=["assert_player_moved"],
                timeout_ms=8000,
                severity="HIGH",
                category="MOVEMENT"
            ))

            tests.append(GameplayTestCase(
                test_id="player_moves_right",
                description="Verify player moves right upon right input swipe",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_right", "params": {"duration_ms": 700}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"player_position_changed": True, "axis": "right"},
                assertions=["assert_player_moved"],
                timeout_ms=8000,
                severity="MEDIUM",
                category="MOVEMENT"
            ))

        if is_driving:
            tests.append(GameplayTestCase(
                test_id="vehicle_steer_left",
                description="Verify vehicle responds to left steering input",
                preconditions=["launch_game"],
                actions=[
                    {"action": "steer_left", "params": {"duration_ms": 600}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"vehicle_heading_changed": True, "direction": "left"},
                assertions=["assert_vehicle_steered"],
                timeout_ms=8000,
                severity="HIGH",
                category="VEHICLE"
            ))

            tests.append(GameplayTestCase(
                test_id="vehicle_steer_right",
                description="Verify vehicle responds to right steering input",
                preconditions=["launch_game"],
                actions=[
                    {"action": "steer_right", "params": {"duration_ms": 600}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"vehicle_heading_changed": True, "direction": "right"},
                assertions=["assert_vehicle_steered"],
                timeout_ms=8000,
                severity="HIGH",
                category="VEHICLE"
            ))

            if "acceleration" in mechanics or "driving" in mechanics:
                tests.append(GameplayTestCase(
                    test_id="vehicle_accelerate",
                    description="Verify vehicle accelerates upon throttle input",
                    preconditions=["launch_game"],
                    actions=[
                        {"action": "accelerate", "params": {"duration_ms": 800}},
                        {"action": "wait", "params": {"duration": 1}}
                    ],
                    expected_state={"vehicle_speed_increased": True},
                    assertions=["assert_vehicle_accelerated"],
                    timeout_ms=8000,
                    severity="HIGH",
                    category="VEHICLE"
                ))

            if "braking" in mechanics or "driving" in mechanics:
                tests.append(GameplayTestCase(
                    test_id="vehicle_brake",
                    description="Verify vehicle decelerates upon brake input",
                    preconditions=["launch_game"],
                    actions=[
                        {"action": "brake", "params": {}},
                        {"action": "wait", "params": {"duration": 1}}
                    ],
                    expected_state={"vehicle_speed_decreased": True},
                    assertions=["assert_vehicle_braked"],
                    timeout_ms=8000,
                    severity="MEDIUM",
                    category="VEHICLE"
                ))

            if "lap" in mechanics or win_cond == "complete_laps":
                tests.append(GameplayTestCase(
                    test_id="lap_progression",
                    description="Verify vehicle crosses lap threshold and increments lap counter",
                    preconditions=["launch_game"],
                    actions=[
                        {"action": "accelerate", "params": {"duration_ms": 1200}},
                        {"action": "wait", "params": {"duration": 2}}
                    ],
                    expected_state={"lap_count_increased": True},
                    assertions=["assert_lap_completed"],
                    timeout_ms=12000,
                    severity="HIGH",
                    category="OBJECTIVE"
                ))

        if "jumping" in mechanics or "jump" in input_map:
            tests.append(GameplayTestCase(
                test_id="player_jump",
                description="Verify player jumps upon jump input",
                preconditions=["launch_game"],
                actions=[
                    {"action": "jump", "params": {}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"player_jumped": True},
                assertions=["assert_player_jumped"],
                timeout_ms=6000,
                severity="MEDIUM",
                category="MOVEMENT"
            ))

        if "platforms" in mechanics or "platform" in entity_types:
            tests.append(GameplayTestCase(
                test_id="platform_landing",
                description="Verify player jumps and lands on elevated platform",
                preconditions=["launch_game", "player_jump"],
                actions=[
                    {"action": "jump", "params": {}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"on_platform": True},
                assertions=["assert_platform_landed"],
                timeout_ms=7000,
                severity="MEDIUM",
                category="MOVEMENT"
            ))

        if "checkpoints" in mechanics or "checkpoint" in entity_types:
            tests.append(GameplayTestCase(
                test_id="checkpoint_reached",
                description="Verify player reaches checkpoint and triggers checkpoint activation",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_forward" if not is_driving else "accelerate", "params": {"duration_ms": 1000}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"checkpoint_activated": True},
                assertions=["assert_checkpoint_reached"],
                timeout_ms=9000,
                severity="MEDIUM",
                category="OBJECTIVE"
            ))

        has_weapons = bool(player.get("weapons"))
        has_combat = "shooting" in mechanics or "attack" in mechanics or "combat" in mechanics or has_weapons or "attack" in input_map or "shoot" in input_map
        if has_combat:
            tests.append(GameplayTestCase(
                test_id="player_attacks",
                description="Verify player initiates attack/fire and emits weapon telemetry",
                preconditions=["launch_game"],
                actions=[
                    {"action": "attack" if "attack" in input_map or "attack" in mechanics else "shoot", "params": {}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"player_attacked": True},
                assertions=["assert_player_attacked"],
                timeout_ms=7000,
                severity="HIGH",
                category="COMBAT"
            ))

        has_enemies = "enemies" in mechanics or "enemy" in mechanics or any(
            isinstance(e, dict) and e.get("type") == "enemy" for e in entities
        ) or "enemy" in entity_types
        if has_combat and has_enemies:
            tests.append(GameplayTestCase(
                test_id="enemy_damage",
                description="Verify enemy takes damage when hit by weapon/attack",
                preconditions=["launch_game", "player_attacks"],
                actions=[
                    {"action": "move_forward" if not is_side_platformer else "move_right", "params": {"duration_ms": 500}},
                    {"action": "attack" if "attack" in input_map or "attack" in mechanics else "shoot", "params": {}},
                    {"action": "wait", "params": {"duration": 2}}
                ],
                expected_state={"enemy_hp_decreased": True},
                assertions=["assert_enemy_damaged"],
                timeout_ms=10000,
                severity="HIGH",
                category="COMBAT"
            ))

        has_health = "health" in mechanics or "hp" in mechanics or bool(player.get("health")) or bool(player.get("hp"))
        if has_health and (has_enemies or "hazards" in mechanics or "damage" in mechanics):
            tests.append(GameplayTestCase(
                test_id="player_damage",
                description="Verify player takes damage and reduces health upon hazard/enemy collision",
                preconditions=["launch_game"],
                actions=[
                    {"action": "wait", "params": {"duration": 1}},
                    {"action": "move_forward" if not is_side_platformer else "move_right", "params": {"duration_ms": 400}}
                ],
                expected_state={"player_damaged": True},
                assertions=["assert_player_damaged"],
                timeout_ms=8000,
                severity="HIGH",
                category="COMBAT"
            ))

        if "obstacles" in mechanics or "obstacle" in entity_types or "hazard" in entity_types:
            tests.append(GameplayTestCase(
                test_id="obstacle_interaction",
                description="Verify player collides with obstacle and detects hazard collision",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_forward" if not is_side_platformer else "move_right", "params": {"duration_ms": 800}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"obstacle_collision_detected": True},
                assertions=["assert_obstacle_hit"],
                timeout_ms=8000,
                severity="HIGH",
                category="HAZARD"
            ))

        if "score" in mechanics or win_cond == "score_milestone":
            tests.append(GameplayTestCase(
                test_id="score_progression",
                description="Verify player score increments through game progression",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_forward" if not is_side_platformer else "move_right", "params": {"duration_ms": 600}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"score_after": "> 0"},
                assertions=["assert_score_increased"],
                timeout_ms=8000,
                severity="MEDIUM",
                category="PROGRESSION"
            ))

        has_coins = "coins" in mechanics or "collectibles" in mechanics or any(
            isinstance(e, dict) and e.get("type") == "collectible" for e in entities
        ) or "collectible" in entity_types or "coin" in entity_types
        if has_coins:
            tests.append(GameplayTestCase(
                test_id="coin_collection",
                description="Verify player collects item upon contact and increments counter",
                preconditions=["launch_game"],
                actions=[
                    {"action": "collect", "params": {}},
                    {"action": "move_forward" if not is_side_platformer else "move_right", "params": {"duration_ms": 600}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"coin_count_increased": True},
                assertions=["assert_coin_collected"],
                timeout_ms=10000,
                severity="MEDIUM",
                category="COLLECTION"
            ))

        has_boss = "boss" in mechanics or any(
            isinstance(e, dict) and e.get("type") == "boss" for e in entities
        ) or "boss" in entity_types or win_cond == "boss_defeated"
        if has_boss and has_combat:
            tests.append(GameplayTestCase(
                test_id="boss_damage",
                description="Verify boss receives damage during encounter and reduces boss HP",
                preconditions=["launch_game", "player_attacks"],
                actions=[
                    {"action": "attack" if "attack" in input_map or "attack" in mechanics else "shoot", "params": {}},
                    {"action": "wait", "params": {"duration": 2}}
                ],
                expected_state={"boss_hp_decreased": True},
                assertions=["assert_boss_damaged"],
                timeout_ms=12000,
                severity="HIGH",
                category="COMBAT"
            ))

        if "death" in mechanics or "falling_death" in mechanics or lose_cond in ["hit_obstacle", "fall_in_hazard"]:
            tests.append(GameplayTestCase(
                test_id="player_death",
                description="Verify player transitions to DEAD state upon lethal hazard",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_forward" if not is_side_platformer else "move_right", "params": {"duration_ms": 1000}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"player_state": "DEAD"},
                assertions=["assert_player_died"],
                timeout_ms=8000,
                severity="HIGH",
                category="LIFECYCLE"
            ))

        if "restart" in mechanics:
            tests.append(GameplayTestCase(
                test_id="game_restart",
                description="Verify game state resets cleanly upon restart trigger",
                preconditions=["launch_game"],
                actions=[
                    {"action": "restart", "params": {}},
                    {"action": "wait", "params": {"duration": 1}}
                ],
                expected_state={"gameplay_state_reset": True},
                assertions=["assert_game_restarted"],
                timeout_ms=8000,
                severity="MEDIUM",
                category="LIFECYCLE"
            ))

        has_win = bool(win_cond) or "win_condition" in mechanics or "win" in mechanics or "objective" in mechanics
        if has_win:
            tests.append(GameplayTestCase(
                test_id="win_condition",
                description="Verify win condition triggers victory telemetry and level completion",
                preconditions=["launch_game"],
                actions=[
                    {"action": "move_forward" if not is_side_platformer and not is_driving else "accelerate" if is_driving else "move_right", "params": {"duration_ms": 1500}},
                    {"action": "wait", "params": {"duration": 2}}
                ],
                expected_state={"game_won": True},
                assertions=["assert_game_won"],
                timeout_ms=12000,
                severity="HIGH",
                category="OBJECTIVE"
            ))

        tests.append(GameplayTestCase(
            test_id="rapid_input_stability",
            description="Verify engine processes rapid multi-touch input bursts without ANR or crash",
            preconditions=["launch_game"],
            actions=[
                {"action": "tap_center", "params": {}},
                {"action": "move_left" if not is_driving else "steer_left", "params": {"duration_ms": 200}},
                {"action": "move_right" if not is_driving else "steer_right", "params": {"duration_ms": 200}},
                {"action": "attack" if has_combat else "wait", "params": {}},
                {"action": "wait", "params": {"duration": 1}}
            ],
            expected_state={"no_crash": True, "no_anr": True},
            assertions=["assert_no_crash"],
            timeout_ms=10000,
            severity="MEDIUM",
            category="STABILITY"
        ))

        tests.append(GameplayTestCase(
            test_id="gameplay_stability",
            description="Verify continuous gameplay stability and continuous structured telemetry stream",
            preconditions=["launch_game"],
            actions=[{"action": "wait", "params": {"duration": 4}}],
            expected_state={"no_crash": True, "telemetry_received": True},
            assertions=["assert_no_crash", "assert_telemetry_received"],
            timeout_ms=15000,
            severity="CRITICAL",
            category="STABILITY"
        ))

        return tests
