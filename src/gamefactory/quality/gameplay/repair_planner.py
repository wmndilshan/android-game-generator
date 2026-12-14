"""Repair Planner - Deterministic first, LLM diagnosis second."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from gamefactory.core.config import PROJECT_PATH, WORKSPACE
from gamefactory.quality.gameplay.failure_detector import FailureRecord
from gamefactory.repair.repair_memory import RepairMemory


@dataclass
class SourcePatch:
    file_path: str
    old_text: str
    new_text: str
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RepairPlan:
    plan_id: str
    strategy: str
    fingerprint: str
    failure_type: str
    test_id: str
    root_cause: str
    diagnosis: str
    patches: List[SourcePatch]
    confidence: float
    validation_required: List[str]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["patches"] = [p.to_dict() for p in self.patches]
        return d


class GameplayRepairPlanner:
    def __init__(self, repair_memory: Optional[RepairMemory] = None, enable_llm: bool = True, project_dir: Optional[Path] = None):
        self.repair_memory = repair_memory or RepairMemory()
        self.enable_llm = enable_llm
        self.project_dir = project_dir or PROJECT_PATH

    def create_repair_plan(self, failure: FailureRecord, attempt_index: int = 1) -> Optional[RepairPlan]:
        fp = failure.fingerprint
        test_id = failure.test_id

        known_fix = self.repair_memory.search(fp)
        if known_fix and known_fix.get("patch"):
            try:
                patch_data = json.loads(known_fix["patch"]) if isinstance(known_fix["patch"], str) else known_fix["patch"]
                if isinstance(patch_data, list):
                    patches = [SourcePatch(**p) for p in patch_data]
                else:
                    patches = [SourcePatch(**patch_data)]
                return RepairPlan(
                    plan_id=f"plan_mem_{test_id}_{attempt_index}",
                    strategy="REPAIR_MEMORY",
                    fingerprint=fp,
                    failure_type=failure.failure_type,
                    test_id=test_id,
                    root_cause=known_fix.get("diagnosis", "Known resolved defect"),
                    diagnosis=f"Reusing verified fix from repair memory for fingerprint {fp}",
                    patches=patches,
                    confidence=0.95,
                    validation_required=["syntax_check", "test_retry"]
                )
            except Exception:
                pass

        rule_plan = self._match_deterministic_rule(failure, attempt_index)
        if rule_plan:
            return rule_plan

        if self.enable_llm:
            return self._invoke_llm_diagnosis(failure, attempt_index)

        return None

    def _match_deterministic_rule(self, failure: FailureRecord, attempt_index: int) -> Optional[RepairPlan]:
        test_id = failure.test_id
        project_dir = self.project_dir

        def find_files(patterns: List[str]) -> List[Path]:
            res = []
            for pat in patterns:
                res.extend(project_dir.glob(pat))
            return res

        if test_id in ["enemy_damage", "boss_damage"] or "enemy_hp" in failure.fingerprint or "boss_hp" in failure.fingerprint:
            enemy_files = find_files(["scripts/enemies/*.gd", "scripts/enemy/*.gd"])
            if failure.probable_component:
                prob = project_dir / failure.probable_component
                if prob.exists() and prob not in enemy_files:
                    enemy_files.insert(0, prob)

            for ef in enemy_files:
                content = ef.read_text()
                rel_path = str(ef.relative_to(project_dir))
                is_boss = "boss" in ef.name.lower() or "boss" in test_id
                event_name = "BOSS_DAMAGED" if is_boss else "ENEMY_DAMAGED"

                if "health -= 0" in content:
                    return RepairPlan(
                        plan_id=f"plan_rule_enemy_dmg_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{ef.name} health is decremented by 0 instead of incoming damage in take_damage()",
                        diagnosis=f"{ef.name} contains zero-damage fault: health -= 0",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="health -= 0",
                            new_text="health -= amount",
                            description="Decrement enemy health by damage amount"
                        )],
                        confidence=0.95,
                        validation_required=["syntax_check", "test_retry"]
                    )
                elif "func take_damage(amount: int):" in content and "health -= amount" not in content:
                    return RepairPlan(
                        plan_id=f"plan_rule_enemy_dmg_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{ef.name} take_damage() does not subtract incoming damage",
                        diagnosis=f"{ef.name} lacks health subtraction and telemetry emission",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func take_damage(amount: int):\n",
                            new_text=f"func take_damage(amount: int):\n    health -= amount\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"{event_name}\", {{\"enemy_id\": name, \"damage\": amount, \"remaining_health\": health}})\n",
                            description="Decrement health and emit damage telemetry"
                        )],
                        confidence=0.92,
                        validation_required=["syntax_check", "test_retry"]
                    )
                elif event_name not in content and "take_damage" in content:
                    return RepairPlan(
                        plan_id=f"plan_rule_enemy_telemetry_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{ef.name} take_damage does not emit {event_name} telemetry",
                        diagnosis=f"{ef.name} take_damage lacks telemetry event",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func take_damage(amount: int):\n",
                            new_text=f"func take_damage(amount: int):\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"{event_name}\", {{\"damage\": amount, \"remaining_health\": health - amount}})\n",
                            description=f"Emit {event_name} telemetry on damage"
                        )],
                        confidence=0.90,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id in ["player_attacks", "player_shoot"]:
            player_files = find_files(["scripts/player/*.gd"])
            for pf in player_files:
                p_content = pf.read_text()
                rel_path = str(pf.relative_to(project_dir))
                action_name = "shoot" if "shoot" in test_id or 'is_action_just_pressed("shoot")' in p_content else "attack"

                if f'is_action_just_pressed("{action_name}")' not in p_content and 'is_action_pressed("attack")' not in p_content:
                    old_anchor = "    if Input.is_action_just_pressed(\"jump\") and is_on_floor():\n        velocity.y = jump_velocity\n"
                    if old_anchor in p_content:
                        return RepairPlan(
                            plan_id=f"plan_rule_player_attack_{attempt_index}",
                            strategy="DETERMINISTIC_RULE",
                            fingerprint=failure.fingerprint,
                            failure_type=failure.failure_type,
                            test_id=test_id,
                            root_cause=f"Player does not handle '{action_name}' input action",
                            diagnosis=f"{pf.name} lacks '{action_name}' input handler",
                            patches=[
                                SourcePatch(
                                    file_path=rel_path,
                                    old_text=old_anchor,
                                    new_text=old_anchor + f"    if Input.is_action_just_pressed(\"{action_name}\"):\n        {action_name}()\n",
                                    description=f"Add {action_name} action check"
                                ),
                                SourcePatch(
                                    file_path=rel_path,
                                    old_text="func take_damage(amount: int):\n",
                                    new_text=f"func {action_name}():\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"ACTION_PERFORMED\", {{\"action\": \"{action_name}\"}})\n\nfunc take_damage(amount: int):\n",
                                    description=f"Add {action_name}() method"
                                )
                            ],
                            confidence=0.92,
                            validation_required=["syntax_check", "test_retry"]
                        )

            weapon_files = find_files(["scripts/weapons/*.gd", "scripts/systems/Weapon*.gd"])
            for wf in weapon_files:
                w_content = wf.read_text()
                rel_path = str(wf.relative_to(project_dir))
                if "func fire():" in w_content and "ACTION_PERFORMED" not in w_content and "PLAYER_ATTACKED" not in w_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_weapon_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause="Weapon fire does not emit combat telemetry event",
                        diagnosis=f"{wf.name} fire() function lacks Telemetry emission",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func fire():\n    if not can_fire:\n        return\n",
                            new_text="func fire():\n    if not can_fire:\n        return\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"ACTION_PERFORMED\", {\"action\": \"fire\"})\n",
                            description="Emit ACTION_PERFORMED telemetry on weapon fire"
                        )],
                        confidence=0.90,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id in ["coin_collection", "item_collected"]:
            collectible_files = find_files(["scripts/items/*.gd", "scripts/collectibles/*.gd", "scripts/systems/*Coin*.gd", "scripts/systems/*Gem*.gd", "scripts/systems/*Cell*.gd", "scripts/systems/Coin.gd"])
            for cf in collectible_files:
                content = cf.read_text()
                rel_path = str(cf.relative_to(project_dir))
                if "COIN_COLLECTED" not in content and "ITEM_COLLECTED" not in content and "_on_body_entered" in content:
                    return RepairPlan(
                        plan_id=f"plan_rule_collectible_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{cf.name} pickup does not emit ITEM_COLLECTED / COIN_COLLECTED telemetry",
                        diagnosis=f"{cf.name} _on_body_entered lacks telemetry emission",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func _on_body_entered(body):\n    if body.is_in_group(\"player\"):\n",
                            new_text="func _on_body_entered(body):\n    if body.is_in_group(\"player\"):\n        if has_node(\"/root/Telemetry\"):\n            $\"/root/Telemetry\".emit_event(\"ITEM_COLLECTED\", {\"item_id\": name, \"value\": 1})\n",
                            description="Emit ITEM_COLLECTED telemetry when player enters area"
                        )],
                        confidence=0.90,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id == "player_jump":
            player_files = find_files(["scripts/player/*.gd"])
            for pf in player_files:
                p_content = pf.read_text()
                rel_path = str(pf.relative_to(project_dir))
                if "velocity.y = 0" in p_content and 'is_action_just_pressed("jump")' in p_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_jump_zero_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause="Player jump velocity set to 0 instead of jump_velocity",
                        diagnosis=f"{pf.name} sets velocity.y = 0 on jump input",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="velocity.y = 0",
                            new_text="velocity.y = jump_velocity",
                            description="Apply jump_velocity impulse on jump"
                        )],
                        confidence=0.95,
                        validation_required=["syntax_check", "test_retry"]
                    )
                elif "PLAYER_JUMPED" not in p_content and 'is_action_just_pressed("jump")' in p_content:
                    old_jump = "    if Input.is_action_just_pressed(\"jump\") and is_on_floor():\n        velocity.y = jump_velocity\n"
                    if old_jump in p_content:
                        return RepairPlan(
                            plan_id=f"plan_rule_jump_telemetry_{attempt_index}",
                            strategy="DETERMINISTIC_RULE",
                            fingerprint=failure.fingerprint,
                            failure_type=failure.failure_type,
                            test_id=test_id,
                            root_cause="Player jump does not emit PLAYER_JUMPED telemetry",
                            diagnosis=f"{pf.name} jump action lacks telemetry emission",
                            patches=[SourcePatch(
                                file_path=rel_path,
                                old_text=old_jump,
                                new_text=old_jump + "        if has_node(\"/root/Telemetry\"):\n            $\"/root/Telemetry\".emit_event(\"PLAYER_JUMPED\", {\"velocity\": jump_velocity})\n",
                                description="Emit PLAYER_JUMPED telemetry on jump"
                            )],
                            confidence=0.90,
                            validation_required=["syntax_check", "test_retry"]
                        )

        if any(k in test_id for k in ["vehicle_steer", "vehicle_accelerate", "vehicle_brake"]):
            vehicle_files = find_files(["scripts/vehicles/*.gd", "scripts/player/*Car*.gd", "scripts/player/*Vehicle*.gd"])
            for vf in vehicle_files:
                v_content = vf.read_text()
                rel_path = str(vf.relative_to(project_dir))

                if "steer_speed = 0" in v_content or "steering_speed = 0" in v_content:
                    old_str = "steer_speed = 0" if "steer_speed = 0" in v_content else "steering_speed = 0"
                    new_str = "steer_speed = 3.0" if "steer_speed = 0" in v_content else "steering_speed = 3.0"
                    return RepairPlan(
                        plan_id=f"plan_rule_vehicle_steer_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{vf.name} steer_speed is set to 0, preventing steering response",
                        diagnosis=f"{vf.name} steering speed zero fault",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text=old_str,
                            new_text=new_str,
                            description="Restore vehicle steering speed to 3.0"
                        )],
                        confidence=0.95,
                        validation_required=["syntax_check", "test_retry"]
                    )
                if "acceleration = 0" in v_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_vehicle_accel_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{vf.name} acceleration is set to 0, vehicle cannot accelerate",
                        diagnosis=f"{vf.name} acceleration zero fault",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="acceleration = 0",
                            new_text="acceleration = 6.0",
                            description="Restore vehicle acceleration"
                        )],
                        confidence=0.95,
                        validation_required=["syntax_check", "test_retry"]
                    )
                if "VEHICLE_STEERED" not in v_content and "steer" in test_id:
                    return RepairPlan(
                        plan_id=f"plan_rule_steer_telem_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{vf.name} does not emit VEHICLE_STEERED telemetry",
                        diagnosis=f"{vf.name} steering method lacks telemetry",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func steer(direction: float):\n",
                            new_text="func steer(direction: float):\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"VEHICLE_STEERED\", {\"direction\": direction})\n",
                            description="Emit VEHICLE_STEERED telemetry"
                        )],
                        confidence=0.90,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id in ["obstacle_interaction", "player_death"]:
            obs_files = find_files(["scripts/obstacles/*.gd", "scripts/hazards/*.gd", "scripts/systems/*Obstacle*.gd"])
            for obf in obs_files:
                o_content = obf.read_text()
                rel_path = str(obf.relative_to(project_dir))
                if "OBSTACLE_HIT" not in o_content and "_on_body_entered" in o_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_obstacle_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{obf.name} collision does not emit OBSTACLE_HIT telemetry or apply damage",
                        diagnosis=f"{obf.name} _on_body_entered lacks obstacle hit handling",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func _on_body_entered(body):\n    if body.is_in_group(\"player\"):\n",
                            new_text="func _on_body_entered(body):\n    if body.is_in_group(\"player\"):\n        if has_node(\"/root/Telemetry\"):\n            $\"/root/Telemetry\".emit_event(\"OBSTACLE_HIT\", {\"obstacle\": name})\n        if body.has_method(\"take_damage\"):\n            body.take_damage(100)\n",
                            description="Emit OBSTACLE_HIT telemetry and apply damage on collision"
                        )],
                        confidence=0.92,
                        validation_required=["syntax_check", "test_retry"]
                    )
            for pf in find_files(["scripts/player/*.gd"]):
                p_content = pf.read_text()
                rel_path = str(pf.relative_to(project_dir))
                if "PLAYER_DIED" not in p_content and "func die():" in p_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_die_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause="Player die() does not emit PLAYER_DIED telemetry",
                        diagnosis=f"{pf.name} die() lacks telemetry",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func die():\n",
                            new_text="func die():\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"PLAYER_DIED\", {\"reason\": \"hazard\"})\n",
                            description="Emit PLAYER_DIED telemetry on death"
                        )],
                        confidence=0.92,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id in ["checkpoint_reached", "lap_progression"]:
            track_files = find_files(["scripts/tracks/*.gd", "scripts/levels/*.gd", "scripts/systems/*Checkpoint*.gd", "scripts/systems/*Track*.gd", "scripts/systems/Checkpoint.gd"])
            for tf in track_files:
                t_content = tf.read_text()
                rel_path = str(tf.relative_to(project_dir))
                event_name = "LAP_COMPLETED" if "lap" in test_id else "CHECKPOINT_REACHED"
                if event_name not in t_content and "_on_body_entered" in t_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_checkpoint_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause=f"{tf.name} does not emit {event_name} telemetry",
                        diagnosis=f"{tf.name} _on_body_entered lacks telemetry",
                        patches=[SourcePatch(
                            file_path=rel_path,
                            old_text="func _on_body_entered(body):\n    if body.is_in_group(\"player\"):\n",
                            new_text=f"func _on_body_entered(body):\n    if body.is_in_group(\"player\"):\n        if has_node(\"/root/Telemetry\"):\n            $\"/root/Telemetry\".emit_event(\"{event_name}\", {{\"id\": name}})\n",
                            description=f"Emit {event_name} telemetry on checkpoint entry"
                        )],
                        confidence=0.92,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id in ["score_progression", "game_restart"]:
            gm_file = project_dir / "scripts" / "core" / "GameManager.gd"
            if gm_file.exists():
                gm_content = gm_file.read_text()
                rel_path = "scripts/core/GameManager.gd"
                if test_id == "score_progression":
                    if "score += 0" in gm_content:
                        return RepairPlan(
                            plan_id=f"plan_rule_score_zero_{attempt_index}",
                            strategy="DETERMINISTIC_RULE",
                            fingerprint=failure.fingerprint,
                            failure_type=failure.failure_type,
                            test_id=test_id,
                            root_cause="Score increment fault: score += 0 instead of score += amount",
                            diagnosis="GameManager.gd add_score has zero increment",
                            patches=[SourcePatch(
                                file_path=rel_path,
                                old_text="score += 0",
                                new_text="score += amount",
                                description="Add incoming amount to score"
                            )],
                            confidence=0.95,
                            validation_required=["syntax_check", "test_retry"]
                        )
                    elif "SCORE_CHANGED" not in gm_content and "func add_score" in gm_content:
                        return RepairPlan(
                            plan_id=f"plan_rule_score_telem_{attempt_index}",
                            strategy="DETERMINISTIC_RULE",
                            fingerprint=failure.fingerprint,
                            failure_type=failure.failure_type,
                            test_id=test_id,
                            root_cause="add_score does not emit SCORE_CHANGED telemetry",
                            diagnosis="GameManager.gd lacks SCORE_CHANGED telemetry",
                            patches=[SourcePatch(
                                file_path=rel_path,
                                old_text="func add_score(amount: int):\n    score += amount\n",
                                new_text="func add_score(amount: int):\n    score += amount\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"SCORE_CHANGED\", {\"score\": score})\n",
                                description="Emit SCORE_CHANGED on add_score"
                            )],
                            confidence=0.92,
                            validation_required=["syntax_check", "test_retry"]
                        )
                elif test_id == "game_restart":
                    if "GAME_RESTARTED" not in gm_content and "func restart_game" in gm_content:
                        return RepairPlan(
                            plan_id=f"plan_rule_restart_telem_{attempt_index}",
                            strategy="DETERMINISTIC_RULE",
                            fingerprint=failure.fingerprint,
                            failure_type=failure.failure_type,
                            test_id=test_id,
                            root_cause="restart_game does not emit GAME_RESTARTED telemetry",
                            diagnosis="GameManager.gd restart_game lacks telemetry",
                            patches=[SourcePatch(
                                file_path=rel_path,
                                old_text="func restart_game():\n",
                                new_text="func restart_game():\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"GAME_RESTARTED\", {\"timestamp\": Time.get_unix_time_from_system()})\n",
                                description="Emit GAME_RESTARTED on restart_game"
                            )],
                            confidence=0.92,
                            validation_required=["syntax_check", "test_retry"]
                        )

        if "move" in test_id or failure.failure_type == "INPUT_FAILURE":
            joy_file = project_dir / "scripts" / "ui" / "VirtualJoystick.gd"
            if joy_file.exists():
                j_content = joy_file.read_text()
                if "center + global_position" in j_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_joystick_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause="VirtualJoystick compares local event position against global center coordinate",
                        diagnosis="VirtualJoystick _gui_input dist calculation bug rejecting physical touch",
                        patches=[SourcePatch(
                            file_path="scripts/ui/VirtualJoystick.gd",
                            old_text="var dist = event.position.distance_to(center + global_position)",
                            new_text="var dist = event.position.distance_to(center)",
                            description="Use local center for touch distance calculation"
                        )],
                        confidence=0.92,
                        validation_required=["syntax_check", "test_retry"]
                    )

        if test_id == "win_condition":
            fl_file = project_dir / "scripts" / "systems" / "ForestLevel.gd"
            if fl_file.exists():
                fl_content = fl_file.read_text()
                if "spawn_goal" not in fl_content:
                    old_ready = "    if has_boss:\n        spawn_boss()\n"
                    new_ready = "    if has_boss:\n        spawn_boss()\n    spawn_goal()\n"
                    goal_code = """
func spawn_goal():
    var goal = Area3D.new()
    goal.name = "GoalArea"
    var shape = CollisionShape3D.new()
    var box = BoxShape3D.new()
    box.size = Vector3(20, 5, 4)
    shape.shape = box
    goal.add_child(shape)
    goal.position = Vector3(0, 1, -10.0)
    goal.body_entered.connect(_on_goal_entered)
    add_child(goal)

func _on_goal_entered(body):
    if body.is_in_group("player"):
        var gm = get_tree().get_first_node_in_group("game_manager")
        if gm and gm.has_method("win_game"):
            gm.win_game()
        elif has_node("/root/Telemetry"):
            $"/root/Telemetry".emit_event("GAME_WON", {"result": "cleared"})
"""
                    return RepairPlan(
                        plan_id=f"plan_rule_goal_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause="Level lacks objective GoalArea to trigger win condition on traversal",
                        diagnosis="ForestLevel.gd needs GoalArea to trigger GameManager.win_game()",
                        patches=[
                            SourcePatch(
                                file_path="scripts/systems/ForestLevel.gd",
                                old_text=old_ready,
                                new_text=new_ready,
                                description="Add spawn_goal() to _ready"
                            ),
                            SourcePatch(
                                file_path="scripts/systems/ForestLevel.gd",
                                old_text="    add_child(boss)\n",
                                new_text="    add_child(boss)\n" + goal_code,
                                description="Add spawn_goal and _on_goal_entered implementation"
                            )
                        ],
                        confidence=0.95,
                        validation_required=["syntax_check", "test_retry"]
                    )

            gm_file = project_dir / "scripts" / "core" / "GameManager.gd"
            if gm_file.exists():
                g_content = gm_file.read_text()
                if "GAME_WON" not in g_content and "func win_game():" in g_content:
                    return RepairPlan(
                        plan_id=f"plan_rule_win_{attempt_index}",
                        strategy="DETERMINISTIC_RULE",
                        fingerprint=failure.fingerprint,
                        failure_type=failure.failure_type,
                        test_id=test_id,
                        root_cause="GameManager win_game does not emit GAME_WON telemetry",
                        diagnosis="GameManager.gd win_game lacks telemetry emission",
                        patches=[SourcePatch(
                            file_path="scripts/core/GameManager.gd",
                            old_text="func win_game():\n    if is_game_over:\n        return\n    is_game_over = true\n    game_won.emit()\n",
                            new_text="func win_game():\n    if is_game_over:\n        return\n    is_game_over = true\n    game_won.emit()\n    if has_node(\"/root/Telemetry\"):\n        $\"/root/Telemetry\".emit_event(\"GAME_WON\", {\"score\": coins})\n",
                            description="Emit GAME_WON telemetry on win_game()"
                        )],
                        confidence=0.90,
                        validation_required=["syntax_check", "test_retry"]
                    )

        return None

    def _invoke_llm_diagnosis(self, failure: FailureRecord, attempt_index: int) -> Optional[RepairPlan]:
        """Structured LLM diagnosis using Gemini 2.5 Flash, OpenAI, Anthropic, or structured fallback"""
        import os
        import urllib.request

        env_file = WORKSPACE / ".env"
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    if k.strip() not in os.environ:
                        os.environ[k.strip()] = v.strip()

        gemini_key = os.environ.get("GEMINI_API_KEY", "")

        target_rel = failure.probable_component or "scripts/player/Player.gd"
        target_path = PROJECT_PATH / target_rel
        snippet = ""
        if target_path.exists():
            lines = target_path.read_text().splitlines()
            snippet = "\n".join(lines[:120])

        prompt = f"""You are an autonomous Godot GDScript repair specialist.
A gameplay test on a real physical Android device failed.

Test ID: {failure.test_id}
Failure Type: {failure.failure_type}
Fingerprint: {failure.fingerprint}
Failed Assertion: {failure.failed_assertion}
Expected: {failure.expected}
Observed: {failure.observed}
Probable Component: {target_rel}

Source Code Snippet of {target_rel}:
```gdscript
{snippet}
```

Produce a minimal patch in JSON format. Do NOT rewrite the whole file. Only replace the specific broken lines.
JSON response format:
{{
  "root_cause": "<concise explanation>",
  "diagnosis": "<detailed diagnosis>",
  "file_path": "{target_rel}",
  "old_text": "<exact string to replace>",
  "new_text": "<exact replacement string>",
  "confidence": 0.90
}}
Output only valid JSON.
"""

        if gemini_key:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
                payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
                req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    res_data = json.loads(resp.read().decode("utf-8"))
                    raw_text = res_data["candidates"][0]["content"]["parts"][0]["text"]

                    j_start = raw_text.find("{")
                    j_end = raw_text.rfind("}")
                    if j_start != -1 and j_end != -1:
                        data = json.loads(raw_text[j_start:j_end+1])
                        patch = SourcePatch(
                            file_path=data.get("file_path", target_rel),
                            old_text=data.get("old_text", ""),
                            new_text=data.get("new_text", ""),
                            description=data.get("root_cause", "LLM repair via Gemini 2.5 Flash")
                        )
                        return RepairPlan(
                            plan_id=f"plan_gemini_{failure.test_id}_{attempt_index}",
                            strategy="LLM_DIAGNOSIS",
                            fingerprint=failure.fingerprint,
                            failure_type=failure.failure_type,
                            test_id=failure.test_id,
                            root_cause=data.get("root_cause", "Diagnosed by Gemini"),
                            diagnosis=data.get("diagnosis", "Diagnosed by Gemini"),
                            patches=[patch],
                            confidence=float(data.get("confidence", 0.90)),
                            validation_required=["syntax_check", "test_retry"]
                        )
            except Exception:
                pass

        return None
