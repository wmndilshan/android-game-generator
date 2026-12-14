"""Generic Semantic Telemetry Contract for Cross-Game Gameplay QA."""

import time
from typing import Any, Dict, List, Optional


class TelemetryEvent:
    GAME_STARTED = "GAME_STARTED"
    GAME_WON = "GAME_WON"
    GAME_LOST = "GAME_LOST"
    GAME_RESTARTED = "GAME_RESTARTED"

    PLAYER_MOVED = "PLAYER_MOVED"
    PLAYER_JUMPED = "PLAYER_JUMPED"
    PLATFORM_LANDED = "PLATFORM_LANDED"
    VEHICLE_STEERED = "VEHICLE_STEERED"
    VEHICLE_ACCELERATED = "VEHICLE_ACCELERATED"
    VEHICLE_BRAKED = "VEHICLE_BRAKED"

    ACTION_PERFORMED = "ACTION_PERFORMED"
    PLAYER_ATTACKED = "PLAYER_ATTACKED"
    ENTITY_DAMAGED = "ENTITY_DAMAGED"
    PLAYER_DAMAGED = "PLAYER_DAMAGED"
    PLAYER_DIED = "PLAYER_DIED"

    ITEM_COLLECTED = "ITEM_COLLECTED"
    CHECKPOINT_REACHED = "CHECKPOINT_REACHED"
    SCORE_CHANGED = "SCORE_CHANGED"
    LAP_COMPLETED = "LAP_COMPLETED"
    OBSTACLE_HIT = "OBSTACLE_HIT"

    ALL_EVENTS = [
        GAME_STARTED, GAME_WON, GAME_LOST, GAME_RESTARTED,
        PLAYER_MOVED, PLAYER_JUMPED, PLATFORM_LANDED,
        VEHICLE_STEERED, VEHICLE_ACCELERATED, VEHICLE_BRAKED,
        ACTION_PERFORMED, PLAYER_ATTACKED, ENTITY_DAMAGED, PLAYER_DAMAGED, PLAYER_DIED,
        ITEM_COLLECTED, CHECKPOINT_REACHED, SCORE_CHANGED, LAP_COMPLETED, OBSTACLE_HIT
    ]

def create_telemetry_payload(
    event: str,
    data: Optional[Dict[str, Any]] = None,
    game_id: str = "unknown_game",
    run_id: str = "dev_run"
) -> Dict[str, Any]:
    """Generates standardized JSON telemetry payload compatible with Godot Telemetry.gd"""
    return {
        "event": event,
        "data": data or {},
        "game_id": game_id,
        "run_id": run_id,
        "timestamp": int(time.time() * 1000)
    }

def extract_semantic_events(raw_telemetry: List[Dict[str, Any]], event_type: str) -> List[Dict[str, Any]]:
    """Filters events by semantic event type or legacy aliases"""
    alias_map = {
        TelemetryEvent.ENTITY_DAMAGED: ["ENTITY_DAMAGED", "ENEMY_DAMAGED", "BOSS_DAMAGED"],
        TelemetryEvent.ITEM_COLLECTED: ["ITEM_COLLECTED", "COIN_COLLECTED"],
        TelemetryEvent.PLAYER_ATTACKED: ["PLAYER_ATTACKED", "ACTION_PERFORMED", "WEAPON_FIRED"],
        TelemetryEvent.PLAYER_JUMPED: ["PLAYER_JUMPED", "JUMP_PERFORMED"],
        TelemetryEvent.GAME_WON: ["GAME_WON", "VICTORY", "LEVEL_COMPLETE"]
    }

    target_names = alias_map.get(event_type, [event_type])
    matching = []
    for item in raw_telemetry:
        if isinstance(item, dict) and item.get("event") in target_names:
            matching.append(item)
    return matching
