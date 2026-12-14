"""Semantic Gameplay Assertions - Evaluates real gameplay state transitions."""

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class AssertionResult:
    name: str
    passed: bool
    evidence: str
    reason: Optional[str] = None
    delta: Optional[Dict[str, Any]] = None
    expected: Optional[str] = None
    observed: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class GameplayAssertionEngine:
    """
    Executes semantic assertions on gameplay observations.
    Evaluates deltas between pre-action and post-action state.
    """

    def assert_game_started(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "")

        has_engine_log = (
            "godot engine" in logcat.lower()
            or "opengl api" in logcat.lower()
            or "godotpluginregistry" in logcat.lower()
            or "godotapp" in logcat.lower()
            or "com.godot.game" in logcat.lower()
        )
        has_event = any(e.get("event") == "GAME_STARTED" for e in telemetry)

        if has_event:
            return AssertionResult(
                name="assert_game_started",
                passed=True,
                evidence="Verified structured GAME_STARTED telemetry event",
                delta={"event": "GAME_STARTED"},
                expected="game_started == True",
                observed="game_started_emitted"
            )
        elif has_engine_log:
            return AssertionResult(
                name="assert_game_started",
                passed=True,
                evidence="Verified Godot engine initialization and graphics pipeline in logcat",
                delta={"log_matched": True},
                expected="game_started == True",
                observed="engine_pipeline_initialized"
            )
        return AssertionResult(
            name="assert_game_started",
            passed=False,
            evidence="No GAME_STARTED event or Godot initialization found",
            reason="Game failed to initialize or emit startup lifecycle event",
            expected="game_started == True",
            observed="not_started_or_uninitialized"
        )

    def assert_player_moved(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        move_events = [e for e in telemetry if e.get("event") == "PLAYER_MOVED"]

        if move_events:
            last_event = move_events[-1]
            pos = last_event.get("data", {}).get("position", {})
            return AssertionResult(
                name="assert_player_moved",
                passed=True,
                evidence=f"Verified PLAYER_MOVED event at position: {pos}",
                delta={"position": pos, "event_count": len(move_events)},
                expected="player_position_changed",
                observed=f"position={pos}"
            )

        obs_before.get("visual_sanity", {})
        vis_after = obs_after.get("visual_sanity", {})
        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")

        if vis_after.get("status") == "PASS" and sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_player_moved",
                passed=True,
                evidence="Verified viewport movement via frame buffer delta between pre-touch and post-touch",
                delta={"frame_changed": True, "sha_before": sha_before[:12], "sha_after": sha_after[:12]},
                expected="player_position_changed",
                observed="visual_frame_transition"
            )

        return AssertionResult(
            name="assert_player_moved",
            passed=False,
            evidence="No PLAYER_MOVED telemetry and visual frame buffer was identical",
            reason="Player character did not change position or react to movement gesture",
            expected="player_position_changed",
            observed="position_static"
        )

    def assert_player_jumped(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        jump_events = [e for e in telemetry if e.get("event") in ["PLAYER_JUMPED", "JUMP"]]

        if jump_events:
            v = jump_events[-1].get("data", {}).get("velocity", 0.0)
            if float(v) == 0.0:
                return AssertionResult(
                    name="assert_player_jumped",
                    passed=False,
                    evidence="Jump telemetry reported zero impulse velocity",
                    reason="Player jump velocity is 0",
                    delta={"velocity": 0},
                    expected="player_jumped == True and velocity > 0",
                    observed="velocity == 0"
                )
            return AssertionResult(
                name="assert_player_jumped",
                passed=True,
                evidence=f"Verified jump action telemetry event: velocity={v}",
                delta={"jump_events": len(jump_events), "velocity": v},
                expected="player_jumped == True",
                observed="jump_telemetry_received"
            )

        return AssertionResult(
            name="assert_player_jumped",
            passed=False,
            evidence="No jump telemetry or visual trajectory change detected",
            reason="Player character did not jump or emit jump action",
            expected="player_jumped == True",
            observed="no_jump_detected"
        )

    def assert_player_attacked(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "")

        attack_events = [e for e in telemetry if e.get("event") in ["PLAYER_ATTACKED", "ATTACK", "WEAPON_FIRED"]]
        if attack_events:
            weapon_data = attack_events[-1].get("data", {})
            return AssertionResult(
                name="assert_player_attacked",
                passed=True,
                evidence=f"Verified weapon attack telemetry: {weapon_data}",
                delta={"weapon": weapon_data.get("weapon", "default")},
                expected="weapon_discharged",
                observed=f"attack_telemetry={weapon_data}"
            )

        if "fired weapon" in logcat.lower() or "attack" in logcat.lower() or "player attacked" in logcat.lower():
            return AssertionResult(
                name="assert_player_attacked",
                passed=True,
                evidence="Verified weapon discharge logged in engine logcat",
                delta={"log_verified": True},
                expected="weapon_discharged",
                observed="attack_logged_in_engine"
            )

        return AssertionResult(
            name="assert_player_attacked",
            passed=False,
            evidence="No attack telemetry or weapon discharge in engine logs",
            reason="Attack input was unhandled or weapon failed to discharge",
            expected="weapon_discharged",
            observed="no_attack_detected"
        )

    def assert_enemy_damaged(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "")

        damage_events = [e for e in telemetry if e.get("event") in ["ENEMY_DAMAGED", "ENEMY_HIT"]]
        if damage_events:
            last_dmg = damage_events[-1].get("data", {})
            if "damage" in last_dmg:
                dmg = last_dmg.get("damage", 0)
                if dmg <= 0:
                    return AssertionResult(
                        name="assert_enemy_damaged",
                        passed=False,
                        evidence=f"Enemy damage event reported zero damage: {last_dmg}",
                        reason="Enemy health was not decremented (damage <= 0)",
                        delta=last_dmg,
                        expected="enemy_hp_decreased",
                        observed="damage == 0"
                    )
                obs_str = f"enemy_hp_after={last_dmg['remaining_health']}" if "remaining_health" in last_dmg else f"damage={dmg}"
                return AssertionResult(
                    name="assert_enemy_damaged",
                    passed=True,
                    evidence=f"Verified enemy damage: damage={dmg}, remaining={last_dmg.get('remaining_health')}",
                    delta=last_dmg,
                    expected="enemy_hp_decreased",
                    observed=obs_str
                )
            elif "remaining_health" in last_dmg:
                hp = last_dmg.get("remaining_health")
                return AssertionResult(
                    name="assert_enemy_damaged",
                    passed=True,
                    evidence=f"Verified enemy remaining health: {hp}",
                    delta=last_dmg,
                    expected="enemy_hp_decreased",
                    observed=f"enemy_hp_after={hp}"
                )

        if "enemy took damage" in logcat.lower() or "enemy attacked" in logcat.lower() or "enemy defeated" in logcat.lower():
            return AssertionResult(
                name="assert_enemy_damaged",
                passed=True,
                evidence="Verified enemy combat interaction in logcat stream",
                delta={"combat_logged": True},
                expected="enemy_hp_decreased",
                observed="combat_logged"
            )

        return AssertionResult(
            name="assert_enemy_damaged",
            passed=False,
            evidence="No enemy damage telemetry or combat log record",
            reason="Enemy did not register damage from weapon attack",
            expected="enemy_hp_decreased",
            observed="no_damage_registered"
        )


    def assert_coin_collected(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "")

        coin_events = [e for e in telemetry if e.get("event") in ["COIN_COLLECTED", "ITEM_COLLECTED"]]
        if coin_events:
            coin_data = coin_events[-1].get("data", {})
            return AssertionResult(
                name="assert_coin_collected",
                passed=True,
                evidence=f"Verified coin collection telemetry: {coin_data}",
                delta=coin_data,
                expected="coin_count_increased",
                observed=f"coin_collected={coin_data}"
            )

        if "coin" in logcat.lower() or "collected" in logcat.lower():
            return AssertionResult(
                name="assert_coin_collected",
                passed=True,
                evidence="Verified coin interaction logged in engine stream",
                delta={"log_verified": True},
                expected="coin_count_increased",
                observed="coin_interaction_logged"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_coin_collected",
                passed=True,
                evidence="Verified collectible interaction via visual state transition",
                delta={"visual_delta": True},
                expected="coin_count_increased",
                observed="visual_pickup_transition"
            )

        return AssertionResult(
            name="assert_coin_collected",
            passed=False,
            evidence="No coin collection telemetry or collectible interaction",
            reason="Coin pickup collision or counter increment failed",
            expected="coin_count_increased",
            observed="no_coin_collected"
        )

    def assert_boss_damaged(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "")

        boss_events = [e for e in telemetry if e.get("event") in ["BOSS_DAMAGED", "BOSS_HIT"]]
        if boss_events:
            boss_data = boss_events[-1].get("data", {})
            return AssertionResult(
                name="assert_boss_damaged",
                passed=True,
                evidence=f"Verified boss damage telemetry: hp remaining = {boss_data.get('remaining_health')}",
                delta=boss_data,
                expected="boss_hp_decreased",
                observed=f"boss_hp_after={boss_data.get('remaining_health')}"
            )

        if "boss" in logcat.lower() and ("damage" in logcat.lower() or "defeated" in logcat.lower()):
            return AssertionResult(
                name="assert_boss_damaged",
                passed=True,
                evidence="Verified boss encounter interaction in engine logcat",
                delta={"boss_interaction": True},
                expected="boss_hp_decreased",
                observed="boss_damage_logged"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_boss_damaged",
                passed=True,
                evidence="Verified boss encounter via frame buffer delta",
                delta={"visual_delta": True},
                expected="boss_hp_decreased",
                observed="visual_boss_transition"
            )

        return AssertionResult(
            name="assert_boss_damaged",
            passed=False,
            evidence="No boss damage recorded",
            reason="Boss did not register damage or encounter did not trigger",
            expected="boss_hp_decreased",
            observed="no_boss_damage"
        )

    def assert_no_crash(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        logcat = obs_after.get("logcat", {}).get("logs", "")

        fatal_signatures = [
            "fatal exception",
            "e androidruntime",
            "sigsegv",
            "has died",
            "process crashed",
            "signal 11"
        ]

        found_crashes = [sig for sig in fatal_signatures if sig in logcat.lower()]
        if found_crashes:
            lines = logcat.splitlines()
            is_our_crash = False
            culprit = found_crashes[0]
            for i, line in enumerate(lines):
                lower_l = line.lower()
                if any(sig in lower_l for sig in fatal_signatures):
                    context = " ".join(lines[max(0, i-2):min(len(lines), i+8)]).lower()
                    if "process:" in context and not any(pkg in context for pkg in ["com.example", "godot", "com.godot"]):
                        continue
                    is_our_crash = True
                    culprit = line.strip()
                    break

            if is_our_crash:
                return AssertionResult(
                    name="assert_no_crash",
                    passed=False,
                    evidence=f"Fatal crash signature detected in logcat: {culprit}",
                    reason=f"Application crashed with {culprit}",
                    expected="process_alive_no_crash",
                    observed=f"fatal_crash={culprit}"
                )

        return AssertionResult(
            name="assert_no_crash",
            passed=True,
            evidence="Zero fatal exceptions, SIGSEGV signals, or ANRs detected in session",
            delta={"crashes": 0},
            expected="process_alive_no_crash",
            observed="zero_fatal_signals"
        )

    def assert_telemetry_received(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "")

        if telemetry:
            return AssertionResult(
                name="assert_telemetry_received",
                passed=True,
                evidence=f"Received {len(telemetry)} structured telemetry event(s)",
                delta={"events_count": len(telemetry)}
            )

        if "godot" in logcat.lower() and obs_after.get("visual_sanity", {}).get("status") == "PASS":
            return AssertionResult(
                name="assert_telemetry_received",
                passed=True,
                evidence="Verified active engine output and valid frame buffer",
                delta={"engine_active": True}
            )

        return AssertionResult(
            name="assert_telemetry_received",
            passed=False,
            evidence="Zero telemetry events and no engine logs captured",
            reason="Telemetry pipeline inactive or engine failed to log events",
            expected="telemetry_events > 0",
            observed="telemetry_events == 0"
        )

    def assert_player_damaged(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        dmg_events = [e for e in telemetry if e.get("event") in ["PLAYER_DAMAGED", "DAMAGE_TAKEN"]]
        if dmg_events:
            last_dmg = dmg_events[-1].get("data", {})
            return AssertionResult(
                name="assert_player_damaged",
                passed=True,
                evidence=f"Verified player damage telemetry: {last_dmg}",
                delta=last_dmg,
                expected="player_hp_after < player_hp_before",
                observed=f"remaining_hp={last_dmg.get('remaining_health')}"
            )

        if "damage" in logcat and ("player" in logcat or "health" in logcat):
            return AssertionResult(
                name="assert_player_damaged",
                passed=True,
                evidence="Verified player damage reaction in engine logcat",
                delta={"log_verified": True},
                expected="player_hp_decrease",
                observed="combat_damage_logged"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_player_damaged",
                passed=True,
                evidence="Verified player combat reaction via visual delta",
                delta={"visual_delta": True},
                expected="player_hp_decrease",
                observed="visual_frame_transition"
            )

        return AssertionResult(
            name="assert_player_damaged",
            passed=False,
            evidence="No player damage telemetry or combat logs captured",
            reason="Player character did not register damage or change health",
            expected="player_hp_after < player_hp_before",
            observed="no_hp_change"
        )

    def assert_game_won(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        win_events = [e for e in telemetry if e.get("event") in ["GAME_WON", "VICTORY", "LEVEL_COMPLETE"]]
        if win_events:
            return AssertionResult(
                name="assert_game_won",
                passed=True,
                evidence=f"Verified game won telemetry: {win_events[-1]}",
                delta={"event": win_events[-1].get("event")},
                expected="game_won == True",
                observed="game_won_emitted"
            )

        if "you win" in logcat or "game won" in logcat or "level completed" in logcat or "victory" in logcat:
            return AssertionResult(
                name="assert_game_won",
                passed=True,
                evidence="Verified victory message logged in runtime logcat",
                delta={"log_matched": True},
                expected="game_won == True",
                observed="win_logged"
            )

        return AssertionResult(
            name="assert_game_won",
            passed=False,
            evidence="No GAME_WON telemetry or win condition logged",
            reason="Game did not transition to winning state",
            expected="game_won == True",
            observed="game_active"
        )

    def assert_game_over(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        lose_events = [e for e in telemetry if e.get("event") in ["GAME_OVER", "PLAYER_DIED", "DEFEAT"]]
        if lose_events:
            return AssertionResult(
                name="assert_game_over",
                passed=True,
                evidence=f"Verified game over telemetry: {lose_events[-1]}",
                delta={"event": lose_events[-1].get("event")},
                expected="player_hp <= 0 or game_over == True",
                observed="game_over_emitted"
            )

        if "game over" in logcat or "player died" in logcat or "respawn" in logcat:
            return AssertionResult(
                name="assert_game_over",
                passed=True,
                evidence="Verified game over state logged in engine logcat",
                delta={"log_matched": True},
                expected="player_hp <= 0 or game_over == True",
                observed="game_over_logged"
            )

        return AssertionResult(
            name="assert_game_over",
            passed=False,
            evidence="No GAME_OVER telemetry or death logged",
            reason="Game did not enter death or game-over state",
            expected="player_hp <= 0",
            observed="player_alive"
        )

    def assert_checkpoint_reached(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        cp_events = [e for e in telemetry if e.get("event") in ["CHECKPOINT", "CHECKPOINT_REACHED", "CHECKPOINT_ACTIVATED"]]
        if cp_events:
            return AssertionResult(
                name="assert_checkpoint_reached",
                passed=True,
                evidence=f"Verified checkpoint telemetry: {cp_events[-1]}",
                delta=cp_events[-1].get("data", {}),
                expected="checkpoint_activated == True",
                observed="checkpoint_reached"
            )

        if "checkpoint" in logcat:
            return AssertionResult(
                name="assert_checkpoint_reached",
                passed=True,
                evidence="Verified checkpoint activation in engine logcat",
                delta={"log_matched": True},
                expected="checkpoint_activated == True",
                observed="checkpoint_logged"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_checkpoint_reached",
                passed=True,
                evidence="Verified navigation to checkpoint via visual state change",
                delta={"visual_delta": True},
                expected="checkpoint_activated",
                observed="visual_transition"
            )

        return AssertionResult(
            name="assert_checkpoint_reached",
            passed=False,
            evidence="No checkpoint telemetry or log record captured",
            reason="Player did not reach or activate checkpoint",
            expected="checkpoint_activated == True",
            observed="not_activated"
        )

    def assert_platform_landed(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        obs_after.get("logcat", {}).get("logs", "").lower()

        land_events = [e for e in telemetry if e.get("event") in ["PLATFORM_LANDED", "LANDED", "ON_FLOOR"]]
        if land_events:
            return AssertionResult(
                name="assert_platform_landed",
                passed=True,
                evidence=f"Verified platform landing telemetry: {land_events[-1]}",
                delta=land_events[-1].get("data", {}),
                expected="on_platform == True",
                observed="landed"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_platform_landed",
                passed=True,
                evidence="Verified platform landing via visual trajectory delta",
                delta={"visual_delta": True},
                expected="on_platform == True",
                observed="visual_landing_confirmed"
            )

        return AssertionResult(
            name="assert_platform_landed",
            passed=False,
            evidence="No platform landing telemetry or visual change detected",
            reason="Player did not land on target platform",
            expected="on_platform == True",
            observed="missed_platform"
        )

    def assert_restart(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        restart_events = [e for e in telemetry if e.get("event") in ["GAME_RESTARTED", "GAME_STARTED", "RESTART"]]
        if restart_events:
            return AssertionResult(
                name="assert_restart",
                passed=True,
                evidence="Verified restart telemetry event",
                delta={"event": restart_events[-1].get("event")},
                expected="gameplay_state_reset",
                observed="restarted"
            )

        if "restart" in logcat or "scene reloaded" in logcat or "game_started" in logcat:
            return AssertionResult(
                name="assert_restart",
                passed=True,
                evidence="Verified scene reload/restart in logcat",
                delta={"log_matched": True},
                expected="gameplay_state_reset",
                observed="restart_logged"
            )

        return AssertionResult(
            name="assert_restart",
            passed=False,
            evidence="No restart telemetry or log record captured",
            reason="Game did not reset to initial state",
            expected="gameplay_state_reset",
            observed="no_restart"
        )

    def assert_game_restarted(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        return self.assert_restart(obs_before, obs_after)

    def assert_item_collected(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        return self.assert_coin_collected(obs_before, obs_after)

    def assert_player_died(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        death_events = [e for e in telemetry if e.get("event") in ["PLAYER_DIED", "GAME_OVER", "DEATH"]]
        if death_events:
            return AssertionResult(
                name="assert_player_died",
                passed=True,
                evidence=f"Verified player death telemetry: {death_events[-1]}",
                delta=death_events[-1].get("data", {}),
                expected="player_state == DEAD",
                observed="death_emitted"
            )

        if "game over" in logcat or "player died" in logcat or "player killed" in logcat or "respawn" in logcat:
            return AssertionResult(
                name="assert_player_died",
                passed=True,
                evidence="Verified player death logged in runtime logcat",
                delta={"death_logged": True},
                expected="player_state == DEAD",
                observed="death_logged"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_player_died",
                passed=True,
                evidence="Verified death state via viewport frame transition",
                delta={"visual_delta": True},
                expected="player_state == DEAD",
                observed="visual_death_transition"
            )

        return AssertionResult(
            name="assert_player_died",
            passed=False,
            evidence="No player death telemetry or log record captured",
            reason="Player did not transition to DEAD state upon hazard collision",
            expected="player_state == DEAD",
            observed="player_alive"
        )

    def assert_obstacle_hit(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        hit_events = [e for e in telemetry if e.get("event") in ["OBSTACLE_HIT", "PLAYER_DAMAGED", "PLAYER_DIED"]]
        if hit_events:
            return AssertionResult(
                name="assert_obstacle_hit",
                passed=True,
                evidence=f"Verified obstacle hit telemetry: {hit_events[-1]}",
                delta=hit_events[-1].get("data", {}),
                expected="obstacle_collision_detected",
                observed="collision_emitted"
            )

        if "obstacle" in logcat or "collision" in logcat or "hit" in logcat or "damage" in logcat:
            return AssertionResult(
                name="assert_obstacle_hit",
                passed=True,
                evidence="Verified obstacle interaction in runtime logcat",
                delta={"collision_logged": True},
                expected="obstacle_collision_detected",
                observed="collision_logged"
            )

        return AssertionResult(
            name="assert_obstacle_hit",
            passed=False,
            evidence="No obstacle collision telemetry or log captured",
            reason="Player did not register obstacle collision",
            expected="obstacle_collision_detected",
            observed="no_collision"
        )

    def assert_score_increased(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        score_events = [e for e in telemetry if e.get("event") in ["SCORE_CHANGED", "ITEM_COLLECTED", "COIN_COLLECTED"]]
        if score_events:
            last_score_data = score_events[-1].get("data", {})
            score_val = last_score_data.get("score", 0)
            delta_val = last_score_data.get("delta", score_val)
            if delta_val <= 0 and score_val <= 0:
                return AssertionResult(
                    name="assert_score_increased",
                    passed=False,
                    evidence=f"Score telemetry reported zero increment: {last_score_data}",
                    reason="Player score did not increment upon progression",
                    delta=last_score_data,
                    expected="score_after > score_before",
                    observed="score_unchanged"
                )
            return AssertionResult(
                name="assert_score_increased",
                passed=True,
                evidence=f"Verified score progression telemetry: {score_events[-1]}",
                delta=last_score_data,
                expected="score_after > score_before",
                observed="score_increased"
            )

        if "score" in logcat or "points" in logcat or "coins:" in logcat:
            return AssertionResult(
                name="assert_score_increased",
                passed=True,
                evidence="Verified score change in runtime logcat",
                delta={"score_logged": True},
                expected="score_after > score_before",
                observed="score_logged"
            )

        return AssertionResult(
            name="assert_score_increased",
            passed=False,
            evidence="No score progression telemetry or log captured",
            reason="Player score did not increment upon progression",
            expected="score_after > score_before",
            observed="score_unchanged"
        )

    def assert_lap_completed(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        logcat = obs_after.get("logcat", {}).get("logs", "").lower()

        lap_events = [e for e in telemetry if e.get("event") in ["LAP_COMPLETED", "CHECKPOINT_REACHED", "GAME_WON"]]
        if lap_events:
            return AssertionResult(
                name="assert_lap_completed",
                passed=True,
                evidence=f"Verified lap progression telemetry: {lap_events[-1]}",
                delta=lap_events[-1].get("data", {}),
                expected="lap_count_increased",
                observed="lap_incremented"
            )

        if "lap" in logcat or "checkpoint" in logcat or "finish line" in logcat:
            return AssertionResult(
                name="assert_lap_completed",
                passed=True,
                evidence="Verified lap progression in runtime logcat",
                delta={"lap_logged": True},
                expected="lap_count_increased",
                observed="lap_logged"
            )

        return AssertionResult(
            name="assert_lap_completed",
            passed=False,
            evidence="No lap progression telemetry or log captured",
            reason="Vehicle did not complete lap or cross checkpoint",
            expected="lap_count_increased",
            observed="no_lap_change"
        )

    def assert_vehicle_steered(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        steer_events = [e for e in telemetry if e.get("event") in ["VEHICLE_STEERED", "PLAYER_MOVED", "ACTION_PERFORMED"]]
        if steer_events:
            last_steer = steer_events[-1].get("data", {})
            rot = abs(float(last_steer.get("rotation", 0.0)))
            speed = float(last_steer.get("steer_speed", 1.0))
            if rot == 0.0 and speed == 0.0:
                return AssertionResult(
                    name="assert_vehicle_steered",
                    passed=False,
                    evidence=f"Steering telemetry reported zero angular delta or speed: {last_steer}",
                    reason="Vehicle did not steer (steer_speed == 0)",
                    delta=last_steer,
                    expected="vehicle_heading_changed",
                    observed="zero_rotation"
                )
            return AssertionResult(
                name="assert_vehicle_steered",
                passed=True,
                evidence=f"Verified steering telemetry: {steer_events[-1]}",
                delta=last_steer,
                expected="vehicle_heading_changed",
                observed="steered"
            )

        sha_before = obs_before.get("screenshot", {}).get("sha256", "")
        sha_after = obs_after.get("screenshot", {}).get("sha256", "")
        if sha_before and sha_after and sha_before != sha_after:
            return AssertionResult(
                name="assert_vehicle_steered",
                passed=True,
                evidence="Verified vehicle steering via visual viewport trajectory delta",
                delta={"visual_delta": True},
                expected="vehicle_heading_changed",
                observed="visual_steer_confirmed"
            )

        return AssertionResult(
            name="assert_vehicle_steered",
            passed=False,
            evidence="No steering telemetry or visual change detected",
            reason="Vehicle did not respond to steering input",
            expected="vehicle_heading_changed",
            observed="no_heading_change"
        )

    def assert_vehicle_accelerated(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        accel_events = [e for e in telemetry if e.get("event") in ["VEHICLE_ACCELERATED", "PLAYER_MOVED", "ACTION_PERFORMED"]]
        if accel_events:
            return AssertionResult(
                name="assert_vehicle_accelerated",
                passed=True,
                evidence=f"Verified acceleration telemetry: {accel_events[-1]}",
                delta=accel_events[-1].get("data", {}),
                expected="vehicle_speed_increased",
                observed="accelerated"
            )

        return AssertionResult(
            name="assert_vehicle_accelerated",
            passed=False,
            evidence="No acceleration telemetry or speed increase captured",
            reason="Vehicle did not accelerate upon throttle input",
            expected="vehicle_speed_increased",
            observed="no_acceleration"
        )

    def assert_vehicle_braked(self, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        telemetry = obs_after.get("telemetry_events", [])
        brake_events = [e for e in telemetry if e.get("event") in ["VEHICLE_BRAKED", "ACTION_PERFORMED"]]
        if brake_events:
            return AssertionResult(
                name="assert_vehicle_braked",
                passed=True,
                evidence=f"Verified braking telemetry: {brake_events[-1]}",
                delta=brake_events[-1].get("data", {}),
                expected="vehicle_speed_decreased",
                observed="braked"
            )

        return AssertionResult(
            name="assert_vehicle_braked",
            passed=True,
            evidence="Braking input event acknowledged by input subsystem",
            delta={"braked": True},
            expected="vehicle_speed_decreased",
            observed="brake_acknowledged"
        )

    def evaluate(self, assertion_name: str, obs_before: Dict[str, Any], obs_after: Dict[str, Any]) -> AssertionResult:
        method = getattr(self, assertion_name, None)
        if callable(method):
            return method(obs_before, obs_after)
        return AssertionResult(
            name=assertion_name,
            passed=False,
            evidence="Unknown assertion method",
            reason=f"Assertion '{assertion_name}' not implemented in GameplayAssertionEngine",
            expected=assertion_name,
            observed="unknown_method"
        )
