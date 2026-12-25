# Authoring a new puzzle2d mode

The kit ships three modes: `water_sort` (BottleFill.gd), `bus_fill`
(BusFill.gd) and `save_me` (SaveMe.gd). When a game idea needs a mechanic
those do not cover, write a NEW mode script instead of bending an existing
one. The kit runtime (Puzzle2D.gd) talks to every mode through the contract
below, so a new mode gets levels, win/lose flow, score, save data and the
Moves label for free.

## The mode contract

Create `scripts/kit/<MyMode>.gd` in the generated project:

- `class_name <MyMode>`, `extends Node2D`.
- `func setup(data: Dictionary) -> void` — receives the level's `data` from
  levels.json; store it and build in `_ready()` (the viewport exists there).
- Signals: `solved` (level won), `stuck` (no moves left; optional), `failed`
  (lost; optional) and `changed` (emit after every state change — Puzzle2D
  refreshes the Moves label from it).
- `var moves: int` — increment once per committed player action; decrement on
  undo if the mode supports undo.
- `func objective_hint() -> String` and `func objective_text() -> String` —
  the header line; Puzzle2D calls `objective_text()` when the level loads.
- `func _unhandled_input(event)` — accept taps exactly like the shipped
  modes: handle `InputEventScreenTouch`, and only handle
  `InputEventMouseButton` when `not DisplayServer.is_touchscreen_available()`
  (Android also delivers an emulated mouse event with every touch).
- `func celebrate() -> void` — win juice: scale bounces, tweens.
- Design coordinates are 720 x 1280 portrait. Offset the mode node to centre
  the play area (see SaveMe._rebuild); never scale physics bodies.
- Draw with the VectorArt helpers (rounded_rect, dot, ring, face) so the game
  keeps the flat vector look. Win/lose flow, score, save data, HUD and audio
  stay on Game, Save, TouchHud and Sfx.

## Register the mode

1. In the generated project's `scripts/kit/Puzzle2D.gd`, add to MODE_SCRIPTS:
   `"my_mode": preload("res://scripts/kit/MyMode.gd"),`
2. Set each level's `"mode": "my_mode"` in `res://levels.json`.
3. Test with the in-game editor's TEST button, or `gamefactory levels
   validate`. Water-sort levels must stay solvable; custom modes are checked
   by playing them.

## Level data

`data` is free-form per level. Keep it small and declarative (positions,
counts, colours) so levels stay editable and the difficulty ramp stays
data-driven.
