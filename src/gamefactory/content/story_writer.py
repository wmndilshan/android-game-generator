"""Writes a complete interactive story in stages (outline, then a few scenes per call), then proves it is playable by simulation."""

import json
from typing import Any, Callable, Dict, List

from gamefactory.content.story import NodeBatch, StoryOutline, normalize_story, repair_story, validate_story

BATCH = 2
MAX_FIX_ROUNDS = 3

RULES = """Story script model (the player engine runs exactly this):
- variables: integers with min/max/initial. `meter: true` shows the variable as a bar (relationships). Use the exact names, ranges and starting values the brief gives.
- items: collectible evidence/objects. Each has an id, a display name, a short description, a location id and `effects` applied ONCE when obtained (e.g. add 1 to Evidence). Give an item with the effect {"give": "<item id>"}; never add the same item's points elsewhere.
- node: id, location, 0-3 present character ids, 2-5 short lines (speaker 'narrator', 'you' or a character id; mood neutral/happy/sad/angry/flirty/surprised/nervous), then EITHER `next`, OR 2-5 `choices`, OR an `ending`.
- choice: text (max 90 chars), next (a node id, OR an ending id / "auto" to end the game right there with that ending: prefer this for the final decision choices instead of inventing ending scenes), `requires` (conditions that must hold or the choice is hidden), `effects`, `once` (hide after taken: use for searches and collecting), premium/cost only for paid choices.
- condition: {"var","op","value"} with op one of >= <= == != > <, or {"flag","is_true"}, or {"item","is_true"}.
- effect: {"var","add"} or {"var","set"} or {"flag"} or {"give"}.
- Every flag/variable level an ending requires MUST be produced by effects of choices (or items) on a path the player can take; the final decision scene must offer one choice per ending route, each with the effect that sets the flag its ending needs (plus requires where the brief says a route is gated). Never end the game from the hub or the last exploration node without that decision scene.
- A node with choices must ALWAYS leave at least one choice visible in every reachable state (give hubs a final unconditional 'move on' choice). Never offer a choice whose requirement can never be met.
- ending nodes use `ending` = an ending id, or "auto" to pick the matching ending with the highest priority."""

OUTLINE_PROMPT = """You are the lead writer and systems designer of a decision-based story game for phones. Turn the brief into the OUTLINE of the whole game.
Return: title, logline, language ('si' if the brief wants Sinhala, else 'en'), protagonist_name, start (a plan node id), characters (stable ids; asset_query is 3-5 English words describing a realistic rigged 3D human, with gender, age and outfit; look/personality in English), locations (reuse them with different time/state; set `weather` clear/rain/storm/fog to match the brief; kinds interior/street/nature/rooftop; furniture names from sofa, table, lamp, plant, bookshelf, counter, bed, desk), variables, items, endings (with `requires` conditions and `priority`, so that precedence is explicit), scoring (terms and labels exactly as in the brief), ui (menu labels in the story language), and `plan`: 12-20 scenes, each with id, location, present characters, `sets_flags` (the flag names its choices set; every flag an ending requires must be listed in some scene, and there must be a final decision scene offering one route per ending) and a summary stating what happens, which decisions are offered with their conditions and effects, and exactly which node ids or endings each leads to.
Every ending must be reachable, every node must have a way out, and the player-facing text language must follow the brief. Follow the brief's nodes, items, variables, scoring and endings literally; do not invent a different story.
""" + RULES

SCENE_PROMPT = """You write the playable scenes of a decision-based story game. You get the full brief, the outline (characters, variables, items, endings, scene plan) and the ids of the scenes to write now.
Write exactly those scenes as nodes, following each summary: the dialogue lines, the choices (with requires/effects/once as the plan says) and the exact next ids. Use the brief's own dialogue and narration verbatim where it provides it. All player-facing text is in the story language ('si' = natural Sinhala Unicode only, no transliteration, no English words). Keep lines short (under 140 characters) so they fit a phone screen. Set `chapter` to a short chapter title shown on screen. Use `sfx` cues (thunder, horn, static, drip, footsteps, door) on the scenes where the brief calls for those sounds. Only reference ids that exist in the outline.
""" + RULES


class StoryError(RuntimeError):
    pass


def _outline_gaps(outline: Dict[str, Any]) -> str:
    """Endings whose required flags/items no planned scene produces would be unreachable; catch that before writing every scene."""
    declared = {f for plan in outline["plan"] for f in plan.get("sets_flags", [])}
    produced = {e["flag"] for item in outline.get("items", []) for e in item.get("effects", []) if e.get("flag")}
    gaps = []
    for ending in outline["endings"]:
        for c in ending.get("requires", []):
            if c.get("flag") and c.get("is_true", True) and c["flag"] not in declared | produced:
                gaps.append(f"ending {ending['id']} needs flag '{c['flag']}' but no scene in the plan lists it in sets_flags; add a final decision scene whose choices set it")
    ids = {p["id"] for p in outline["plan"]}
    if outline.get("start") not in ids:
        gaps.append(f"start {outline.get('start')!r} is not a plan scene id")
    return "\n".join(gaps)


def _context(outline: Dict[str, Any]) -> str:
    trimmed = {k: v for k, v in outline.items() if k != "nodes"}
    return json.dumps(trimmed, ensure_ascii=False)


def _write_nodes(invoke: Callable[[Any, List[Any]], Any], brief: str, outline: Dict[str, Any], ids: List[str], problems: str = "") -> List[Dict[str, Any]]:
    from langchain_core.messages import HumanMessage, SystemMessage

    text = f"BRIEF:\n{brief}\n\nOUTLINE:\n{_context(outline)}\n\nWRITE THESE SCENES NOW, using exactly these node ids: {', '.join(ids)}"
    if problems:
        text += f"\n\nA previous attempt had these problems; fix them:\n{problems}"
    found: Dict[str, Dict[str, Any]] = {}
    strays: Dict[str, Dict[str, Any]] = {}
    returned: List[str] = []
    for attempt in range(3):
        wanted = [i for i in ids if i not in found]
        message = text if attempt == 0 else f"{text}\n\nYou already wrote {sorted(found)}. Still missing, write exactly these ids: {wanted}. Your previous answer used ids {sorted(returned)}."
        batch = invoke(NodeBatch, [SystemMessage(content=SCENE_PROMPT), HumanMessage(content=message)])
        returned = [n.id for n in batch.nodes] if batch else []
        for node in (batch.nodes if batch else []):
            if node.id in ids:
                found[node.id] = node.model_dump()
            elif node.id not in strays:
                strays[node.id] = node.model_dump()
        if all(i in found for i in ids):
            break
    missing = [i for i in ids if i not in found]
    if missing and len(strays) >= len(missing):
        for wanted, (old_id, node) in zip(missing, list(strays.items())):
            node["id"] = wanted
            found[wanted] = node
            for other in found.values():
                if other.get("next") == old_id:
                    other["next"] = wanted
                for choice in other.get("choices", []):
                    if choice.get("next") == old_id:
                        choice["next"] = wanted
        missing = [i for i in ids if i not in found]
    if missing:
        raise StoryError(f"the model did not write the scenes {missing} (it returned {returned})")
    return [found[i] for i in ids]


def generate_story(brief: str, invoke: Callable[[Any, List[Any]], Any], progress: Callable[[str], None] = lambda _: None) -> Dict[str, Any]:
    """`invoke(schema, messages)` returns a parsed schema object (injected so the writer can be tested without a model)."""
    from langchain_core.messages import HumanMessage, SystemMessage

    outline_obj = invoke(StoryOutline, [SystemMessage(content=OUTLINE_PROMPT), HumanMessage(content=brief)])
    if outline_obj is None:
        raise StoryError("the model returned no outline")
    outline = outline_obj.model_dump()
    for _ in range(2):
        gaps = _outline_gaps(outline)
        if not gaps:
            break
        retry = invoke(StoryOutline, [SystemMessage(content=OUTLINE_PROMPT), HumanMessage(content=f"{brief}\n\nYour previous outline was rejected:\n{gaps}\nReturn the complete corrected outline.")])
        if retry is not None:
            outline = retry.model_dump()
    plan_ids = [p["id"] for p in outline["plan"]]
    if outline.get("start") not in plan_ids and plan_ids:
        outline["start"] = plan_ids[0]
    progress(f"outline: {len(plan_ids)} scenes, {len(outline['characters'])} characters, {len(outline['items'])} items, {len(outline['endings'])} endings")

    nodes: Dict[str, Dict[str, Any]] = {}
    for index in range(0, len(plan_ids), BATCH):
        ids = plan_ids[index:index + BATCH]
        for node in _write_nodes(invoke, brief, outline, ids):
            nodes[node["id"]] = node
        progress(f"scenes written: {len(nodes)}/{len(plan_ids)}")

    story = {k: v for k, v in outline.items() if k != "plan"}
    for attempt in range(MAX_FIX_ROUNDS + 1):
        story["nodes"] = [nodes[i] for i in plan_ids if i in nodes]
        story = repair_story(story, close_dead_ends=attempt == MAX_FIX_ROUNDS)
        for node in story["nodes"]:
            nodes[node["id"]] = node
        problems = validate_story(story)
        if not problems:
            return story
        progress(f"{len(problems)} problems found (round {attempt + 1}): {problems[:2]}")
        if attempt == MAX_FIX_ROUNDS:
            hard = [p for p in problems if not p.endswith(": unreachable")]
            if not hard:
                gone = {p.split(":")[0] for p in problems}
                story["nodes"] = [n for n in story["nodes"] if n["id"] not in gone]
                for node in story["nodes"]:
                    node["choices"] = [c for c in node.get("choices", []) if c["next"] not in gone]
                if not validate_story(story):
                    progress(f"pruned {len(gone)} unreachable scene(s): {sorted(gone)}")
                    return story
            error = StoryError("; ".join(problems[:5]))
            error.draft = story  # type: ignore[attr-defined]
            raise error
        broken = sorted({p.split(":")[0].split("/")[0] for p in problems if p.split(":")[0].split("/")[0] in nodes})
        lost = {p.split(":")[0] for p in problems if p.endswith(": unreachable")}
        if lost:
            broken = sorted(set(broken) | {n["id"] for n in story["nodes"] if any(c["next"] in lost for c in n.get("choices", [])) or n.get("next") in lost})
        if any(p.startswith("ending ") for p in problems):
            by_id = {n["id"]: n for n in story["nodes"]}
            terminal = [i for i, n in by_id.items() if n.get("ending")]
            feeders = [i for i, n in by_id.items() if any(c["next"] in terminal for c in n.get("choices", [])) or n.get("next") in terminal]
            broken = sorted(set(broken + terminal + feeders))[:6]
        text = "\n".join(problems)
        if not broken:
            nodes_by_id = {n["id"]: n for n in story["nodes"]}
            terminal = [i for i, n in nodes_by_id.items() if n.get("ending")]
            feeders = [i for i, n in nodes_by_id.items() if any(c["next"] in terminal for c in n.get("choices", [])) or n.get("next") in terminal]
            broken = sorted(set(terminal + feeders))[:6]
        if not broken:
            raise StoryError(text)
        for index in range(0, len(broken), BATCH):
            for node in _write_nodes(invoke, brief, normalize_story(story), broken[index:index + BATCH], text):
                nodes[node["id"]] = node
    raise StoryError("unreachable")
