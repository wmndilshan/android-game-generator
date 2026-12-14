"""Reference interpreter for story scripts: the same rules the Godot player uses, so scripts can be proven playable before they are built."""

from collections import deque
from typing import Any, Dict, List, Optional, Tuple

OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b, ">": lambda a, b: a > b, "<": lambda a, b: a < b}


def is_ending(story: Dict[str, Any], target: str) -> bool:
    return target == "auto" or any(e["id"] == target for e in story.get("endings", []))


def new_state(story: Dict[str, Any]) -> Dict[str, Any]:
    return {"vars": {v["id"]: int(v.get("initial", 0)) for v in story.get("variables", [])}, "flags": set(), "items": set(), "used": set()}


def holds(condition: Dict[str, Any], state: Dict[str, Any]) -> bool:
    expected = condition.get("is_true", True)
    if condition.get("flag"):
        return (condition["flag"] in state["flags"]) == expected
    if condition.get("item"):
        return (condition["item"] in state["items"]) == expected
    if condition.get("var"):
        return OPS.get(condition.get("op", ">="), OPS[">="])(state["vars"].get(condition["var"], 0), int(condition.get("value", 0)))
    return True


def all_hold(conditions: List[Dict[str, Any]], state: Dict[str, Any]) -> bool:
    return all(holds(c, state) for c in conditions or [])


def apply_effects(story: Dict[str, Any], state: Dict[str, Any], effects: List[Dict[str, Any]]) -> None:
    variables = {v["id"]: v for v in story.get("variables", [])}
    items = {i["id"]: i for i in story.get("items", [])}
    for effect in effects or []:
        if effect.get("give"):
            item = effect["give"]
            if item not in state["items"]:
                state["items"].add(item)
                apply_effects(story, state, items.get(item, {}).get("effects", []))
        if effect.get("flag"):
            state["flags"].add(effect["flag"])
        name = effect.get("var")
        if name and name in variables:
            low, high = int(variables[name].get("min", 0)), int(variables[name].get("max", 5))
            value = effect["set"] if effect.get("set") is not None else state["vars"].get(name, 0) + int(effect.get("add", 0))
            state["vars"][name] = max(low, min(high, int(value)))


def choice_key(node: Dict[str, Any], index: int) -> str:
    choice = node["choices"][index]
    return choice.get("id") or f"{node['id']}#{index}"


def available(node: Dict[str, Any], state: Dict[str, Any]) -> List[int]:
    return [i for i, c in enumerate(node.get("choices", [])) if all_hold(c.get("requires", []), state) and not (c.get("once") and choice_key(node, i) in state["used"])]


def pick_ending(story: Dict[str, Any], state: Dict[str, Any], requested: str = "auto") -> Dict[str, Any]:
    endings = story.get("endings", [])
    if requested and requested != "auto":
        for ending in endings:
            if ending["id"] == requested:
                return ending
    matching = [e for e in endings if all_hold(e.get("requires", []), state)]
    if matching:
        return max(matching, key=lambda e: int(e.get("priority", 0)))
    return endings[-1]


def score(story: Dict[str, Any], state: Dict[str, Any]) -> Tuple[float, str]:
    variables = {v["id"]: v for v in story.get("variables", [])}
    total = 0.0
    for term in story.get("scoring", {}).get("terms", []):
        top = sum(int(variables[v].get("max", 5)) for v in term["vars"] if v in variables)
        if top > 0:
            total += sum(state["vars"].get(v, 0) for v in term["vars"] if v in variables) / top * float(term["weight"])
    label = ""
    for entry in sorted(story.get("scoring", {}).get("labels", []), key=lambda e: -int(e["min"])):
        if round(total) >= int(entry["min"]):
            label = entry["label"]
            break
    return total, label


def _key(node_id: str, state: Dict[str, Any]) -> tuple:
    return (node_id, tuple(sorted(state["vars"].items())), frozenset(state["flags"]), frozenset(state["items"]), frozenset(state["used"]))


def _copy(state: Dict[str, Any]) -> Dict[str, Any]:
    return {"vars": dict(state["vars"]), "flags": set(state["flags"]), "items": set(state["items"]), "used": set(state["used"])}


def explore(story: Dict[str, Any], limit: int = 60000) -> Dict[str, Any]:
    """Breadth-first search over every reachable (node, state): which endings can be reached, which nodes are never visited, and where a player gets stuck."""
    nodes = {n["id"]: n for n in story["nodes"]}
    start = _copy(new_state(story))
    apply_effects(story, start, nodes[story["start"]].get("on_enter", []))
    queue = deque([(story["start"], start)])
    seen = {_key(story["start"], start)}
    endings: Dict[str, int] = {}
    visited = set()
    stuck: List[str] = []
    while queue and len(seen) <= limit:
        node_id, state = queue.popleft()
        node = nodes.get(node_id)
        if node is None:
            continue
        visited.add(node_id)
        moves: List[Tuple[str, Dict[str, Any]]] = []
        if node.get("choices"):
            options = available(node, state)
            if not options:
                stuck.append(node_id)
            for index in options:
                choice = node["choices"][index]
                after = _copy(state)
                if choice.get("once"):
                    after["used"].add(choice_key(node, index))
                apply_effects(story, after, choice.get("effects", []))
                moves.append((choice["next"], after))
        elif node.get("ending"):
            ending = pick_ending(story, state, node["ending"])
            endings[ending["id"]] = endings.get(ending["id"], 0) + 1
            continue
        elif node.get("next"):
            moves.append((node["next"], _copy(state)))
        for target, after in moves:
            if target not in nodes:
                if is_ending(story, target):
                    ending = pick_ending(story, after, target)
                    endings[ending["id"]] = endings.get(ending["id"], 0) + 1
                continue
            apply_effects(story, after, nodes[target].get("on_enter", []))
            key = _key(target, after)
            if key not in seen:
                seen.add(key)
                queue.append((target, after))
    return {"endings": sorted(endings), "visited": sorted(visited), "unvisited": sorted(set(nodes) - visited), "stuck": sorted(set(stuck)), "states": len(seen), "truncated": len(seen) > limit}


def play(story: Dict[str, Any], picks: List[str]) -> Dict[str, Any]:
    """Follow a scripted playthrough: at each choice node take the first choice whose text or id contains the next pick. Returns the final state, ending and score."""
    nodes = {n["id"]: n for n in story["nodes"]}
    state = new_state(story)
    node_id: Optional[str] = story["start"]
    apply_effects(story, state, nodes[node_id].get("on_enter", []))
    queue = list(picks)
    trail = [node_id]
    for _ in range(500):
        node = nodes[node_id]
        if node.get("choices"):
            options = available(node, state)
            if not options or not queue:
                return {"state": state, "ending": None, "trail": trail, "stuck": node_id}
            wanted = queue.pop(0)
            index = next((i for i in options if wanted in (node["choices"][i].get("id") or "") or wanted == node["choices"][i]["next"]), None)
            if index is None:
                return {"state": state, "ending": None, "trail": trail, "stuck": node_id, "missing_choice": wanted}
            choice = node["choices"][index]
            if choice.get("once"):
                state["used"].add(choice_key(node, index))
            apply_effects(story, state, choice.get("effects", []))
            node_id = choice["next"]
            if node_id not in nodes and is_ending(story, node_id):
                ending = pick_ending(story, state, node_id)
                total, label = score(story, state)
                return {"state": state, "ending": ending["id"], "score": total, "label": label, "trail": trail}
        elif node.get("ending"):
            ending = pick_ending(story, state, node["ending"])
            total, label = score(story, state)
            return {"state": state, "ending": ending["id"], "score": total, "label": label, "trail": trail}
        else:
            node_id = node.get("next")
            if not node_id:
                return {"state": state, "ending": None, "trail": trail, "stuck": node["id"]}
            if node_id not in nodes and is_ending(story, node_id):
                ending = pick_ending(story, state, node_id)
                total, label = score(story, state)
                return {"state": state, "ending": ending["id"], "score": total, "label": label, "trail": trail}
        apply_effects(story, state, nodes[node_id].get("on_enter", []))
        trail.append(node_id)
    return {"state": state, "ending": None, "trail": trail, "stuck": "loop"}


def find_playthrough(story: Dict[str, Any], ending_id: str, predicate: Optional[Any] = None, limit: int = 120000) -> Optional[List[str]]:
    """Shortest list of choice ids that reaches `ending_id` (optionally with a final-state predicate); None if no such play exists."""
    nodes = {n["id"]: n for n in story["nodes"]}
    start = _copy(new_state(story))
    apply_effects(story, start, nodes[story["start"]].get("on_enter", []))
    queue = deque([(story["start"], start, [])])
    seen = {_key(story["start"], start)}
    while queue and len(seen) <= limit:
        node_id, state, path = queue.popleft()
        node = nodes[node_id]
        if not node.get("choices") and node.get("ending"):
            if pick_ending(story, state, node["ending"])["id"] == ending_id and (predicate is None or predicate(state)):
                return path
            continue
        moves = []
        if node.get("choices"):
            for index in available(node, state):
                choice = node["choices"][index]
                after = _copy(state)
                if choice.get("once"):
                    after["used"].add(choice_key(node, index))
                apply_effects(story, after, choice.get("effects", []))
                moves.append((choice["next"], after, path + [choice.get("id") or choice_key(node, index)]))
        elif node.get("next"):
            moves.append((node["next"], _copy(state), path))
        for target, after, trail in moves:
            if target not in nodes:
                if is_ending(story, target) and pick_ending(story, after, target)["id"] == ending_id and (predicate is None or predicate(after)):
                    return trail
                continue
            apply_effects(story, after, nodes[target].get("on_enter", []))
            key = _key(target, after)
            if key not in seen:
                seen.add(key)
                queue.append((target, after, trail))
    return None
