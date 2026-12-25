from typing import Any, Dict, List, Literal, Optional, TypedDict

from langchain_core.tools import BaseTool, tool

from gamefactory.core.events import emit

Status = Literal["pending", "running", "done", "failed", "skipped"]
TERMINAL = ("done", "failed", "skipped")


class Todo(TypedDict, total=False):
    id: str
    title: str
    kind: str
    status: str
    detail: str


STAGE_FOR_NODE = {
    "iterate": "iterate",
    "understand": "understand",
    "research": "research",
    "plan": "plan",
    "find_assets": "assets",
    "scaffold": "scaffold",
    "validate": "validate",
    "build": "build",
    "deploy": "deploy",
    "playtest": "playtest",
    "polish": "polish",
    "deliver": "deliver",
}


def base_plan(options: Dict[str, Any], mode: str = "create") -> List[Todo]:
    if mode == "iterate":
        stages = [("iterate", "Apply your change", "feature"), ("validate", "Validate the project loads", "test")]
        if options.get("android", True):
            stages.append(("build", "Rebuild the APK", "build"))
        if options.get("use_device"):
            stages += [("deploy", "Install and launch on the device", "test"), ("playtest", "Playtest on the device", "test")]
        stages.append(("deliver", "Render the result", "stage"))
        return [Todo(id=i, title=t, kind=k, status="pending", detail="") for i, t, k in stages]
    stages = [
        ("understand", "Understand the idea", "stage"),
        ("research", "Research references", "stage"),
        ("plan", "Plan features", "stage"),
        ("assets", "Find assets and textures", "asset"),
        ("scaffold", "Assemble the Godot project", "stage"),
        ("validate", "Validate the project loads", "test"),
    ]
    if options.get("art_rounds", 3) > 0:
        stages.append(("art", "Art pass: render, measure, improve", "polish"))
    if options.get("android", True):
        stages.append(("build", "Build the APK", "build"))
    if options.get("use_device"):
        stages += [("deploy", "Install and launch on the device", "test"), ("playtest", "Playtest on the device", "test"), ("polish", "Polish from playtest feedback", "polish")]
    stages.append(("deliver", "Render the result", "stage"))
    return [Todo(id=i, title=t, kind=k, status="pending", detail="") for i, t, k in stages]


def set_status(plan: List[Todo], todo_id: str, status: str, detail: Optional[str] = None) -> List[Todo]:
    return [
        Todo(**{**todo, "status": status, **({"detail": detail} if detail is not None else {})}) if todo["id"] == todo_id else todo
        for todo in plan
    ]


def insert_features(plan: List[Todo], features: List[Dict[str, str]]) -> List[Todo]:
    existing = {todo["id"] for todo in plan}
    new = [
        Todo(id=f"feat-{f['id']}", title=f["title"], kind="feature", status="pending", detail=f.get("detail", ""))
        for f in features
        if f"feat-{f['id']}" not in existing
    ]
    index = next((i for i, todo in enumerate(plan) if todo["id"] == "scaffold"), len(plan) - 1) + 1
    return plan[:index] + new + plan[index:]


def next_pending_feature(plan: List[Todo]) -> Optional[Todo]:
    return next((t for t in plan if t["kind"] == "feature" and t["status"] == "pending"), None)


def progress(plan: List[Todo]) -> Dict[str, int]:
    done = sum(1 for t in plan if t["status"] in TERMINAL)
    return {"done": done, "total": len(plan)}


FEATURES_BY_KIT: Dict[str, List[Dict[str, str]]] = {
    "shooter": [
        {"id": "controls", "title": "Controls and camera feel", "detail": "Tune move, look/aim and fire on the existing shooter kit; keep touch HUD."},
        {"id": "combat", "title": "Combat feedback and weapons", "detail": "Strengthen hit effects, muzzle flash, damage feedback and fire pacing on the kit weapons."},
        {"id": "enemies", "title": "Enemy variety polish", "detail": "Kit already has melee/ranged/tank behaviours — tune spawn pacing, colours and a boss finale if the design asks."},
        {"id": "hud", "title": "HUD, objective and end screens", "detail": "Clarify health, objective text, win and lose screens, restart."},
        {"id": "juice", "title": "Look and game feel", "detail": "Lighting, particles, audio hooks, screen shake and environment polish."},
    ],
    "story": [
        {"id": "script", "title": "Story, branches and endings", "detail": "Edit story.json only: strong opening, meaningful choices, relationship effects and distinct endings. Do not rewrite Story.gd."},
        {"id": "cast", "title": "Characters and performances", "detail": "Tune story.json character looks/moods; keep the Story/Sets/Actor engine intact."},
        {"id": "sets", "title": "Locations and cinematography", "detail": "Adjust story.json locations and shots; furniture comes from installed assets + Sets."},
        {"id": "ui", "title": "Dialogue UI and choices", "detail": "Readable dialogue via config/story.json: choice buttons, shard prices, chapter cards."},
    ],
    "racing": [
        {"id": "driving", "title": "Driving feel and controls", "detail": "Tune steering, acceleration, braking and grip on the existing kart kit."},
        {"id": "track", "title": "Track scenery polish", "detail": "Kit has kerbs, start gate and glowing boost pads — add landmarks/props for the setting."},
        {"id": "rivals", "title": "AI rivals and race rules", "detail": "Tune AI aggression and lap/finish flow; keep countdown and positions."},
        {"id": "hud", "title": "HUD and results", "detail": "Lap and position display, results screen clarity."},
        {"id": "juice", "title": "Speed sensation and polish", "detail": "Camera effects, dust, boost sparks, audio and lighting."},
    ],
    "runner": [
        {"id": "controls", "title": "Swipe and button controls", "detail": "Keep lane/jump/slide crisp; tweak forgiveness on the existing runner."},
        {"id": "obstacles", "title": "Obstacle patterns and pacing", "detail": "Vary low/high/block patterns and difficulty ramp; keep safe lanes."},
        {"id": "pickups", "title": "Pickups and power-ups", "detail": "Kit already spawns gems, shields and magnets — tune rates and scoring."},
        {"id": "hud", "title": "HUD and game over flow", "detail": "Distance, lives, instant restart."},
        {"id": "juice", "title": "Look and game feel", "detail": "Environment variety over distance, particles, audio and camera shake."},
    ],
    "platformer": [
        {"id": "movement", "title": "Movement and jump feel", "detail": "Tune variable jump, coyote time and air control on the kit."},
        {"id": "level", "title": "Level hazards polish", "detail": "Kit already has moving and crumbling platforms plus checkpoints — improve readability and spacing."},
        {"id": "enemies", "title": "Enemies and collectibles", "detail": "Patrolling stomps and collectible placement that guide the player."},
        {"id": "hud", "title": "HUD and flow", "detail": "Health, collectibles, goal, win and lose screens."},
        {"id": "juice", "title": "Look and game feel", "detail": "Parallax backdrop, particles, audio and lighting."},
    ],
    "blank": [
        {"id": "core", "title": "Core mechanic", "detail": "Kit already collects glowing orbs — reshape that loop into the prompt's central interaction."},
        {"id": "content", "title": "Content and progression", "detail": "Add levels, puzzles or rules on top of the orb/objective baseline."},
        {"id": "hud", "title": "HUD, goal and end screens", "detail": "Objective, feedback, win and lose, restart."},
        {"id": "juice", "title": "Look and game feel", "detail": "Lighting, effects, audio and polish."},
    ],
    "puzzle2d": [
        {"id": "levels", "title": "Level pack and difficulty ramp", "detail": "Edit res://levels.json (or regenerate with `gamefactory levels new --mode <mode>`): 8-15 levels that ramp colours/bottles or bus capacity. Keep every level solvable — `gamefactory levels validate` must report no errors. Do not hand-write unsolvable water-sort levels."},
        {"id": "core", "title": "Core mechanic feel", "detail": "Tune the active mode's feel on the existing puzzle2d kit: pour rules/undo and bottle pacing, boarding walk speed, pin physics — small edits in the kit scripts and gameplay.* config. Keep tap-first controls."},
        {"id": "flow", "title": "Level flow and progress", "detail": "Level number HUD, stuck messages, saved progress across restarts (Save already stores the furthest level via Save.data['levels']), and the pack-complete win screen."},
        {"id": "juice", "title": "Vector look and game feel", "detail": "Flat vector palette from the brief via palette.* and gameplay.colours.*, tweens on pours/boarding/pins, Sfx feedback. No 3D assets needed for this kit."},
    ],
}


# Cues that mean the player asked for systems beyond a kit tune. "dialogue" is omitted:
# story games already have it, and the word alone should not flip every drama into deep mode.
DEEP_CUES = (
    "rpg",
    "quest",
    "inventory",
    "economy",
    "crafting",
    "skill tree",
    "progression",
    "campaign",
    "metroidvania",
    "open world",
    "upgrade tree",
    "currency",
    "companion",
    "morale",
    "morality",
    "shop",
    "save game",
    "save/load",
)


DEEP_EXTRAS: Dict[str, List[Dict[str, str]]] = {
    "shooter": [
        {"id": "progression", "title": "Shard rewards and one perk", "detail": "Acceptance: a kill or wave calls Save.add_shards, and Game.perk reads one perk bought with Save.buy_perk. Do not rewrite wave spawning or weapons."},
        {"id": "objective-chain", "title": "One objective chain", "detail": "Acceptance: QuestLog.start with two steps, then QuestLog.advance until done, and the existing win condition still fires. Extend QuestLog.gd. Do not add another quest script."},
    ],
    "racing": [
        {"id": "best-lap", "title": "Save the best lap", "detail": "Acceptance: finishing a lap calls Save.submit_best and the HUD shows that best. Do not rewrite steering or the lap counter."},
        {"id": "purse", "title": "Race purse", "detail": "Acceptance: a win calls Save.add_shards once. No new driving model."},
    ],
    "runner": [
        {"id": "best-distance", "title": "Save best distance", "detail": "Acceptance: game over calls Save.submit_best and the end screen can read Save.best. Do not rewrite lanes, jump, or slide."},
        {"id": "magnet-goal", "title": "One collection goal", "detail": "Acceptance: Game.set_objective names a gem target, and reaching it still uses the kit pickup. No second runner."},
    ],
    "platformer": [
        {"id": "checkpoint-score", "title": "Remember the best climb", "detail": "Acceptance: a checkpoint calls Save.submit_best and Game.say. Coyote jump, ice, movers and the flag stay as they are."},
        {"id": "star-goal", "title": "One collection goal", "detail": "Acceptance: a star calls Inventory.add(\"star\") and Game.set_objective shows Inventory.count(\"star\") versus a small target. The flag still wins. Do not add a second inventory."},
    ],
    "blank": [
        {"id": "saved-progress", "title": "Save progress", "detail": "Acceptance: the win score is stored with Save.submit_best and survives a restart. Keep the orb loop."},
        {"id": "two-step-goal", "title": "Two-step objective", "detail": "Acceptance: QuestLog.start with two steps, QuestLog.advance after the first success, and Game.win still ends the run. Extend QuestLog.gd only."},
    ],
    "story": [
        {"id": "relationship", "title": "One relationship that changes an ending", "detail": "Acceptance: a choice in story.json changes a later line or ending. Do not rewrite Story.gd."},
        {"id": "shard-choice", "title": "One premium choice", "detail": "Acceptance: one choice spends shards via the existing story fields and Save. The engine scripts stay untouched."},
    ],
    "puzzle2d": [
        {"id": "continue", "title": "Continue from the title screen", "detail": "Acceptance: finishing a level stores the furthest level via Save (the kit writes Save.data['levels']), and the Title screen shows CONTINUE when a run is in progress. Extend Title.gd behaviour, not the kit loop."},
        {"id": "skip-perk", "title": "Skip-level perk", "detail": "Acceptance: one perk (PERKS in game_config.json) buys a level skip with Save.buy_perk, and the stuck overlay in the kit scripts uses it. Keep the base pour/board/pull loop unchanged."},
    ],
}


def resolve_depth(prompt: str, options: Optional[Dict[str, Any]] = None) -> str:
    """`depth=deep|standard` wins. `auto` (the default) reads the prompt for system cues."""
    raw = str((options or {}).get("depth", "auto")).strip().lower()
    if raw in ("deep", "standard"):
        return raw
    text = (prompt or "").lower()
    return "deep" if any(cue in text for cue in DEEP_CUES) else "standard"


def default_features(ir: Dict[str, Any], deep: bool = False) -> List[Dict[str, str]]:
    from gamefactory.kits import choose_kit

    kit = choose_kit(ir)["kit"]
    features = [dict(feature) for feature in FEATURES_BY_KIT[kit]]
    if deep:
        features.extend(dict(feature) for feature in DEEP_EXTRAS[kit])
    return features


class TodoTracker:
    """Gives agents an `update_todo` tool and keeps the node's copy of the plan in sync."""

    def __init__(self, plan: List[Todo]):
        self.plan = plan

    def apply(self, todo_id: str, status: str, detail: str = "") -> str:
        if all(t["id"] != todo_id for t in self.plan):
            return f"Unknown todo {todo_id!r}."
        self.plan = set_status(self.plan, todo_id, status, detail or None)
        emit("todo.updated", {"id": todo_id, "status": status, "detail": detail, "progress": progress(self.plan)})
        return f"{todo_id} -> {status}"

    def tool(self) -> BaseTool:
        tracker = self

        @tool
        def update_todo(id: str, status: Status, detail: str = "") -> str:
            """Mark one of your assigned plan items as running, done or failed. Call it when you start and when you finish."""
            return tracker.apply(id, status, detail)

        return update_todo
