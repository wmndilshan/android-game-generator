import re
from typing import Any, Dict, List, Literal, Optional, Set

from pydantic import BaseModel, Field, field_validator

Mood = Literal["neutral", "happy", "sad", "angry", "flirty", "surprised", "nervous"]


class StoryCharacter(BaseModel):
    id: str = Field(description="short lowercase id, e.g. mara")
    name: str
    role: str = Field(description="love interest, best friend, rival, mentor, ...")
    gender: Literal["female", "male", "neutral"]
    look: str = Field(description="age, build, hair and outfit in a few words")
    personality: str
    asset_query: str = Field(description="3-5 words to search a realistic rigged 3D character, e.g. 'realistic young woman casual'")
    accent: str = Field(description="hex colour used for their name tag, e.g. #ff7aa8")


class StoryLocation(BaseModel):
    id: str
    name: str
    kind: Literal["interior", "street", "nature", "rooftop"]
    time: Literal["day", "evening", "night"]
    furniture: List[str] = Field(default_factory=list, description="for interiors: sofa, table, lamp, plant, bookshelf, counter, bed, desk")
    weather: Literal["clear", "rain", "storm", "fog"] = "clear"


class StoryLine(BaseModel):
    speaker: str = Field(description="'narrator', 'you' (the player) or a character id")
    text: str
    mood: Mood = "neutral"


class Effect(BaseModel):
    """One state change: add to / set a variable, raise a flag, or give an item (items apply their own effects once)."""

    var: str = ""
    add: int = 0
    set: Optional[int] = None
    flag: str = ""
    give: str = ""


class Condition(BaseModel):
    """var op value (op: >= <= == != > <), or flag is true/false, or item owned true/false."""

    var: str = ""
    op: str = ">="
    value: int = 0
    flag: str = ""
    item: str = ""
    is_true: bool = True


class StoryChoice(BaseModel):
    id: str = ""
    text: str = Field(description="what the player says or does, max 90 characters")
    next: str
    requires: List[Condition] = Field(default_factory=list, description="the choice is hidden unless all hold")
    effects: List[Effect] = Field(default_factory=list)
    once: bool = Field(default=False, description="hidden after it has been taken (use for searching or collecting)")
    premium: bool = False
    cost: int = 0


class StoryNode(BaseModel):
    id: str
    location: str
    chapter: str = ""
    shot: Literal["wide", "two_shot", "close", "over_shoulder"] = "two_shot"
    present: List[str] = Field(default_factory=list, description="character ids on screen (0-3)")
    lines: List[StoryLine]
    prompt: str = ""
    choices: List[StoryChoice] = Field(default_factory=list)
    on_enter: List[Effect] = Field(default_factory=list)
    sfx: List[str] = Field(default_factory=list, description="sound cues on entering: thunder, horn, static, drip, footsteps, door")
    next: str = ""
    chapter_end: bool = False
    ending: str = ""


class StoryVariable(BaseModel):
    id: str
    label: str
    min: int = 0
    max: int = 5
    initial: int = 0
    meter: bool = False


class StoryItem(BaseModel):
    id: str
    name: str
    description: str
    location: str = ""
    effects: List[Effect] = Field(default_factory=list, description="applied once when the item is obtained")


class StoryEnding(BaseModel):
    id: str
    title: str
    text: str
    requires: List[Condition] = Field(default_factory=list)
    priority: int = Field(default=0, description="when several endings match, the highest priority wins")


class ScoreTerm(BaseModel):
    vars: List[str]
    weight: float = Field(description="points this term contributes at its maximum; the value is the sum of the variables divided by the sum of their maxima")


class ScoreLabel(BaseModel):
    min: int
    label: str


class StoryScoring(BaseModel):
    terms: List[ScoreTerm] = Field(default_factory=list)
    labels: List[ScoreLabel] = Field(default_factory=list)


class NodePlan(BaseModel):
    id: str
    location: str
    present: List[str] = Field(default_factory=list)
    summary: str = Field(description="what happens, the decisions offered and where each leads (node ids or endings)")
    sets_flags: List[str] = Field(default_factory=list, description="flag names that choices in this scene set (exactly the flag names used by endings and conditions)")


class StoryOutline(BaseModel):
    title: str
    logline: str
    language: str = "en"
    protagonist_name: str
    start: str
    characters: List[StoryCharacter]
    locations: List[StoryLocation]
    variables: List[StoryVariable] = Field(default_factory=list)
    items: List[StoryItem] = Field(default_factory=list)
    endings: List[StoryEnding]
    scoring: StoryScoring = Field(default_factory=StoryScoring)
    ui: Dict[str, str] = Field(default_factory=dict, description="menu and button labels in the story language: continue, evidence, journal, pause, decide, play_again, main_menu, new_game, score, ending, survival, choices_title")
    plan: List[NodePlan]

    @field_validator("language", mode="before")
    @classmethod
    def _language(cls, value: Any) -> str:
        return "si" if str(value).lower().strip() in ("si", "sinhala", "sinhalese", "සිංහල") else "en"

    @field_validator("ui", mode="before")
    @classmethod
    def _ui(cls, value: Any) -> Dict[str, str]:
        return {str(k): str(v) for k, v in (value or {}).items()} if isinstance(value, dict) else {}


class NodeBatch(BaseModel):
    nodes: List[StoryNode]


class StoryScript(StoryOutline):
    nodes: List[StoryNode] = Field(default_factory=list)


UI_DEFAULTS = {
    "en": {"continue": "Continue", "evidence": "Evidence", "journal": "Journal", "pause": "Pause", "decide": "What do you do?", "play_again": "Play again", "main_menu": "Menu", "new_game": "New game", "score": "Score", "ending": "Ending", "survival": "Survived", "survival_yes": "Yes", "survival_no": "No", "empty": "Nothing yet", "close": "Close", "resume": "Resume", "chapter_complete": "CHAPTER COMPLETE", "endings_found": "Endings found", "need_shards": "Not enough shards", "settings": "SETTINGS", "music": "Music", "sfx": "Sound effects", "vibration": "Vibration", "back": "BACK", "shards": "shards", "best": "BEST", "clues": "Clues", "final_score": "Final score", "collected": "Collected"},
    "si": {"continue": "ඉදිරියට", "evidence": "සාක්ෂි", "journal": "දිනපොත", "pause": "විරාමය", "decide": "තීරණය කරන්න", "play_again": "නැවත ක්‍රීඩා කරන්න", "main_menu": "ප්‍රධාන මෙනුව", "new_game": "නව ක්‍රීඩාව", "score": "ලකුණු", "ending": "අවසානය", "survival": "ජීවත් වුණා", "survival_yes": "ඔව්", "survival_no": "නැහැ", "empty": "තවම කිසිවක් නැහැ", "close": "වසන්න", "resume": "දිගටම", "chapter_complete": "පරිච්ඡේදය අවසන්", "endings_found": "සොයාගත් අවසාන", "need_shards": "ස්ඵටික ප්‍රමාණවත් නැහැ", "settings": "සැකසුම්", "music": "සංගීතය", "sfx": "ශබ්ද", "vibration": "කම්පනය", "back": "ආපසු", "shards": "ස්ඵටික", "best": "හොඳම", "clues": "සාක්ෂි", "final_score": "අවසන් ලකුණු", "collected": "එකතු කළා"},
}


def _has_sinhala(text: str) -> bool:
    return any("\u0d80" <= ch <= "\u0dff" for ch in text)


def normalize_story(story: Dict[str, Any]) -> Dict[str, Any]:
    """Bring any script (including the older affinity/flags shape) to the one shape the player and the simulator understand."""
    story.setdefault("variables", [])
    story.setdefault("items", [])
    story.setdefault("scoring", {"terms": [], "labels": []})
    characters = {c["id"]: c for c in story.get("characters", [])}
    known = {v["id"] for v in story["variables"]}

    def meter(character: str) -> str:
        name = f"bond_{character}"
        if name not in known:
            known.add(name)
            story["variables"].append({"id": name, "label": characters.get(character, {}).get("name", character), "min": -5, "max": 8, "initial": 0, "meter": True})
        return name

    for node in story.get("nodes", []):
        node.setdefault("on_enter", [])
        for index, choice in enumerate(node.get("choices", [])):
            choice.setdefault("requires", [])
            choice.setdefault("effects", [])
            choice.setdefault("once", False)
            if not choice.get("id"):
                choice["id"] = f"{node['id']}_{index + 1}"
            for character, amount in (choice.pop("affinity", None) or {}).items():
                choice["effects"].append({"var": meter(character), "add": int(amount), "set": None, "flag": "", "give": ""})
            for flag in choice.pop("flags", None) or []:
                choice["effects"].append({"var": "", "add": 0, "set": None, "flag": flag, "give": ""})
    for ending in story.get("endings", []):
        ending.setdefault("requires", [])
        ending.setdefault("priority", 0)
        for character, minimum in (ending.pop("requires_affinity", None) or {}).items():
            ending["requires"].append({"var": meter(character), "op": ">=", "value": int(minimum), "flag": "", "item": "", "is_true": True})
        for flag in ending.pop("requires_flags", None) or []:
            ending["requires"].append({"var": "", "op": ">=", "value": 0, "flag": flag, "item": "", "is_true": True})
    sample = " ".join(line.get("text", "") for node in story.get("nodes", [])[:6] for line in node.get("lines", []))
    story["language"] = "si" if _has_sinhala(sample + story.get("title", "")) else story.get("language", "en")
    if story["language"] == "si" and _has_sinhala(story.get("title", "")):
        story.setdefault("title_en", story["title"])
        story["title"] = re.sub(r"\s*[\(\[][^\)\]]*[A-Za-z][^\)\]]*[\)\]]", "", story["title"]).strip() or story["title"]
    ui = dict(UI_DEFAULTS.get(story["language"], UI_DEFAULTS["en"]))
    ui.update({k: v for k, v in (story.get("ui") or {}).items() if v})
    story["ui"] = ui
    return story


def _walk_targets(node: Dict[str, Any]) -> List[str]:
    return [c["next"] for c in node.get("choices", [])] + ([node["next"]] if node.get("next") else [])


def validate_story(story: Dict[str, Any], simulate: bool = True) -> List[str]:
    """Structural problems that would break the player, then (by simulating every reachable state) softlocks, unreachable nodes and unreachable endings."""
    problems: List[str] = []
    nodes = {n["id"]: n for n in story.get("nodes", [])}
    characters = {c["id"] for c in story.get("characters", [])}
    locations = {l["id"] for l in story.get("locations", [])}
    endings = {e["id"] for e in story.get("endings", [])}
    variables = {v["id"] for v in story.get("variables", [])}
    items = {i["id"] for i in story.get("items", [])}
    if story.get("start") not in nodes:
        problems.append(f"start node {story.get('start')!r} does not exist")

    def check_conditions(owner: str, conditions: List[Dict[str, Any]]) -> None:
        for c in conditions or []:
            if c.get("var") and c["var"] not in variables:
                problems.append(f"{owner}: condition on unknown variable {c['var']!r}")
            if c.get("item") and c["item"] not in items:
                problems.append(f"{owner}: condition on unknown item {c['item']!r}")

    def check_effects(owner: str, effects: List[Dict[str, Any]]) -> None:
        for e in effects or []:
            if e.get("var") and e["var"] not in variables:
                problems.append(f"{owner}: effect on unknown variable {e['var']!r}")
            if e.get("give") and e["give"] not in items:
                problems.append(f"{owner}: gives unknown item {e['give']!r}")

    for node in nodes.values():
        if node["location"] not in locations:
            problems.append(f"{node['id']}: unknown location {node['location']!r}")
        for who in node.get("present", []):
            if who not in characters:
                problems.append(f"{node['id']}: unknown character {who!r}")
        for line in node.get("lines", []):
            if line.get("speaker") not in characters | {"narrator", "you"}:
                problems.append(f"{node['id']}: unknown speaker {line.get('speaker')!r}")
        check_effects(node["id"], node.get("on_enter", []))
        for choice in node.get("choices", []):
            check_conditions(f"{node['id']}/{choice.get('id')}", choice.get("requires", []))
            check_effects(f"{node['id']}/{choice.get('id')}", choice.get("effects", []))
        targets = _walk_targets(node)
        for target in targets:
            if target not in nodes and target not in endings and target != "auto":
                problems.append(f"{node['id']}: unknown next {target!r}")
        if not targets and not node.get("ending"):
            problems.append(f"{node['id']}: dead end without an ending")
        if node.get("ending") and node["ending"] not in endings and node["ending"] != "auto":
            problems.append(f"{node['id']}: unknown ending {node['ending']!r}")
    for ending in story.get("endings", []):
        check_conditions(f"ending {ending['id']}", ending.get("requires", []))
    for item in story.get("items", []):
        check_effects(f"item {item['id']}", item.get("effects", []))
    set_flags = {e["flag"] for owner in [*nodes.values(), *[c for n in nodes.values() for c in n.get("choices", [])], *story.get("items", [])] for e in owner.get("effects", []) + owner.get("on_enter", []) if e.get("flag")}
    gainers = {e["var"] for owner in [*nodes.values(), *[c for n in nodes.values() for c in n.get("choices", [])], *story.get("items", [])] for e in owner.get("effects", []) + owner.get("on_enter", []) if e.get("var") and (e.get("add", 0) > 0 or e.get("set"))}
    for ending in story.get("endings", []):
        for c in ending.get("requires", []):
            if c.get("flag") and c.get("is_true", True) and c["flag"] not in set_flags:
                problems.append(f"ending {ending['id']!r} requires flag {c['flag']!r} but no choice, scene or item ever sets it: the final decision scene must offer a choice with the effect {{\"flag\": \"{c['flag']}\"}}")
            if c.get("var") and c.get("op") in (">=", ">", "==") and int(c.get("value", 0)) > 0 and c["var"] not in gainers:
                problems.append(f"ending {ending['id']!r} requires {c['var']} {c['op']} {c['value']} but nothing ever raises {c['var']}")
    if problems or not simulate or story.get("start") not in nodes:
        return problems

    from gamefactory.content.story_sim import explore

    result = explore(story)
    for stuck in result["stuck"]:
        problems.append(f"{stuck}: some reachable state leaves no choice available (softlock)")
    for orphan in result["unvisited"]:
        problems.append(f"{orphan}: unreachable")
    if not result["truncated"]:
        for missing in sorted(endings - set(result["endings"])):
            users = [n["id"] for n in nodes.values() if n.get("ending") == missing or missing in _walk_targets(n)]
            ending = next(e for e in story["endings"] if e["id"] == missing)
            if users:
                problems.append(f"ending {missing!r} can never be reached: nodes {users} use it but its requirements {ending.get('requires')} are not reachable; make the choices that lead there award the needed variables/items/flags")
            else:
                problems.append(f"ending {missing!r} can never be reached: nothing leads to it; make a decision choice's `next` equal {missing!r} (or an ending scene with ending={missing!r}) on the path that sets its requirements")
    return problems


def _reachable(nodes: Dict[str, Dict[str, Any]], start: str) -> Set[str]:
    seen: Set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        if current in seen or current not in nodes:
            continue
        seen.add(current)
        stack += _walk_targets(nodes[current])
    return seen


def repair_story(story: Dict[str, Any], close_dead_ends: bool = False) -> Dict[str, Any]:
    """Make a generated script safe to run: drop dangling references, make sure every node can be left, prune orphans."""
    normalize_story(story)
    nodes = {n["id"]: n for n in story.get("nodes", [])}
    locations = {l["id"] for l in story.get("locations", [])}
    characters = {c["id"] for c in story.get("characters", [])}
    variables = {v["id"] for v in story.get("variables", [])}
    items = {i["id"] for i in story.get("items", [])}
    fallback_location = next(iter(locations), "")
    ending_names = {e["id"] for e in story.get("endings", [])} | {"auto"}

    def clean_effects(effects: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [e for e in effects or [] if (not e.get("var") or e["var"] in variables) and (not e.get("give") or e["give"] in items)]

    def clean_conditions(conditions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [c for c in conditions or [] if (not c.get("var") or c["var"] in variables) and (not c.get("item") or c["item"] in items)]

    for node in nodes.values():
        if node["location"] not in locations:
            node["location"] = fallback_location
        node["present"] = [who for who in node.get("present", []) if who in characters][:3]
        node["lines"] = [dict(line, speaker=line["speaker"] if line.get("speaker") in characters | {"narrator", "you"} else "narrator") for line in node.get("lines", [])]
        node["on_enter"] = clean_effects(node.get("on_enter", []))
        node["choices"] = [c for c in node.get("choices", []) if c["next"] in nodes or c["next"] in ending_names][:6]
        for choice in node["choices"]:
            choice["effects"] = clean_effects(choice.get("effects", []))
            choice["requires"] = clean_conditions(choice.get("requires", []))
            if choice.get("premium") and choice.get("cost", 0) <= 0:
                choice["cost"] = 5
        if node.get("next") not in nodes and node.get("next") not in ending_names:
            node["next"] = ""
        if close_dead_ends and not node["choices"] and not node["next"] and not node.get("ending"):
            node["ending"] = "auto"
        if not node["lines"]:
            node["lines"] = [{"speaker": "narrator", "text": "...", "mood": "neutral"}]
    for ending in story.get("endings", []):
        ending["requires"] = clean_conditions(ending.get("requires", []))
    ending_ids = {e["id"]: e["id"] for e in story.get("endings", [])}
    lowered = {i.lower(): i for i in ending_ids}
    for node in nodes.values():
        wanted = (node.get("ending") or "").strip()
        if wanted and wanted != "auto" and wanted not in ending_ids:
            key = wanted.lower()
            match = lowered.get(key) or next((full for low, full in lowered.items() if low.endswith(key) or key.endswith(low) or low.replace("ending_", "") == key.replace("ending_", "")), None)
            node["ending"] = match or "auto"
    if story.get("start") not in nodes and nodes:
        story["start"] = next(iter(nodes))
    keep = _reachable(nodes, story.get("start", ""))
    story["nodes"] = [n for n in story.get("nodes", []) if n["id"] in keep]
    if not story.get("endings"):
        story["endings"] = [{"id": "end", "title": "The End", "text": "Your story comes to a close.", "requires": [], "priority": 0}]
    return story


def _node(id: str, location: str, present: List[str], lines: List[tuple], shot: str = "two_shot", chapter: str = "", **extra: Any) -> Dict[str, Any]:
    return {"id": id, "location": location, "chapter": chapter, "shot": shot, "present": present, "prompt": extra.pop("prompt", ""), "choices": extra.pop("choices", []), "next": extra.pop("next", ""), "chapter_end": extra.pop("chapter_end", False), "ending": extra.pop("ending", ""), "lines": [{"speaker": s, "text": t, "mood": m} for s, t, m in lines]}


def _choice(text: str, next: str, affinity: Optional[Dict[str, int]] = None, flags: Optional[List[str]] = None, cost: int = 0) -> Dict[str, Any]:
    return {"text": text, "next": next, "premium": cost > 0, "cost": cost, "affinity": affinity or {}, "flags": flags or []}


def fallback_story(title: str = "Last Train Home") -> Dict[str, Any]:
    """A complete short romance drama used offline and when the model's script cannot be repaired."""
    c1, c2 = "Chapter 1 - Closing Time", "Chapter 2 - Above the City"
    story = {
        "title": title,
        "logline": "One late night at a café could change who you choose to be.",
        "protagonist_name": "Alex",
        "start": "c1_intro",
        "characters": [
            {"id": "mara", "name": "Mara", "role": "love interest", "gender": "female", "look": "27, dark curls, denim jacket", "personality": "warm, guarded, funny", "asset_query": "realistic young woman casual", "accent": "#ff7aa8", "height": 1.68},
            {"id": "jonah", "name": "Jonah", "role": "best friend", "gender": "male", "look": "28, beard, plaid shirt", "personality": "loyal, teasing", "asset_query": "realistic young man casual", "accent": "#5ab0ff", "height": 1.8},
            {"id": "elena", "name": "Elena", "role": "rival", "gender": "female", "look": "35, tailored suit", "personality": "driven, cool", "asset_query": "realistic woman business suit", "accent": "#c88bff", "height": 1.72},
        ],
        "locations": [
            {"id": "cafe", "name": "Corner Café", "kind": "interior", "time": "evening", "furniture": ["sofa", "table", "lamp", "plant", "bookshelf", "counter"]},
            {"id": "street", "name": "Rainy Street", "kind": "street", "time": "night", "furniture": []},
            {"id": "roof", "name": "Rooftop", "kind": "rooftop", "time": "night", "furniture": []},
        ],
        "nodes": [
            _node("c1_intro", "cafe", ["mara"], [("narrator", "The café is closing. Only one table is still lit, and the barista has stopped pretending to wipe it.", "neutral"), ("mara", "You again. Same seat, same sad face. Is it the coffee or is it the company?", "flirty")], "close", c1, next="c1_order"),
            _node("c1_order", "cafe", ["mara"], [("mara", "Last order of the night. Make it count.", "happy")], "two_shot", c1, prompt="How do you answer Mara?", choices=[_choice("Tell me what you'd recommend.", "c1_talk", {"mara": 1}), _choice("Surprise me. And tell me why you're still here.", "c1_talk", {"mara": 1}, ["bold"]), _choice("Slide her the photo she dropped yesterday.", "c1_talk", {"mara": 3}, ["photo"], cost=5)]),
            _node("c1_talk", "cafe", ["mara", "jonah"], [("jonah", "There you are! I've been texting you for an hour. Oh. Hello, Mara.", "happy"), ("mara", "Jonah. Your friend ordered a cappuccino and a confession.", "flirty"), ("jonah", "Classic Alex.", "neutral")], "two_shot", c1, next="c1_choice"),
            _node("c1_choice", "cafe", ["mara", "jonah"], [("jonah", "Mara's got a gallery interview tomorrow and she won't tell anyone.", "neutral"), ("mara", "Because it won't happen. They want a portfolio I don't have.", "sad")], "over_shoulder", c1, prompt="What do you say?", choices=[_choice("You have one. I've seen your photos. They're incredible.", "c1_elena", {"mara": 2}, ["backs_mara"]), _choice("Jonah, stop. Let her breathe.", "c1_elena", {"jonah": 1, "mara": 1}), _choice("Maybe it's a sign. Play it safe.", "c1_elena", {"jonah": 1})]),
            _node("c1_elena", "cafe", ["mara", "elena"], [("elena", "Sorry to interrupt. Elena Voss, curator. I heard the word 'portfolio' from the street.", "neutral"), ("mara", "...Ms. Voss. I was going to bring it tomorrow.", "nervous")], "wide", c1, prompt="Elena is looking at you.", choices=[_choice("Show her Mara's work on your phone.", "c1_end", {"mara": 2, "elena": 1}, ["pitched"]), _choice("Stay quiet. It's Mara's moment.", "c1_end", {"mara": 1}), _choice("Offer Elena your own pitch instead.", "c1_end", {"elena": 2, "mara": -2}, ["betrayed"])]),
            _node("c1_end", "cafe", ["mara"], [("narrator", "The lights go down. Whatever happens next will not be the same.", "neutral")], "close", c1, chapter_end=True, next="c2_street"),
            _node("c2_street", "street", ["mara", "jonah"], [("narrator", "Rain on the pavement. Neon in every puddle.", "neutral"), ("jonah", "You two have been staring at each other for six blocks.", "neutral"), ("mara", "Jonah, don't.", "nervous")], "wide", c2, next="c2_argument"),
            _node("c2_argument", "street", ["mara", "jonah"], [("jonah", "I always thought it'd be you and me, Alex. Not a pitch, not a gallery. Us.", "sad")], "close", c2, prompt="Jonah has said it out loud.", choices=[_choice("Jonah, you're my best friend. That's why I can't.", "c2_roof", {"jonah": 2}), _choice("I'm sorry. I'm choosing Mara.", "c2_roof", {"mara": 2, "jonah": -2}, ["chose_mara"]), _choice("Tell him everything: the nights at the café, the photo.", "c2_roof", {"mara": 1, "jonah": 1}, ["honest"], cost=8)]),
            _node("c2_roof", "roof", ["mara"], [("mara", "I followed you up here. The city looks smaller from the roof.", "neutral"), ("mara", "Say something. Anything. I'm terrible at silences.", "nervous")], "two_shot", c2, next="c2_confession"),
            _node("c2_confession", "roof", ["mara"], [("mara", "So. What do we do?", "flirty")], "close", c2, prompt="This is the moment.", choices=[_choice("Tell her you've fallen for her.", "c2_end", {"mara": 3}, ["confessed"]), _choice("Take her hand and say nothing.", "c2_end", {"mara": 2}), _choice("Tell her you want to focus on your own plans first.", "c2_end", {"mara": -1})]),
            _node("c2_end", "roof", ["mara"], [("narrator", "The last train leaves. Neither of you is on it.", "neutral")], "wide", c2, chapter_end=False, ending="auto"),
        ],
        "endings": [
            {"id": "love", "title": "Last Train Home", "text": "Mara's photographs hang in the gallery, and every one of them has you at the edge of the frame. You miss the last train together, on purpose.", "requires_affinity": {"mara": 5}, "requires_flags": ["confessed"]},
            {"id": "career", "title": "The Curator's Eye", "text": "Elena opens a door and you walk through it. It is the right door, even if it isn't the one with Mara behind it.", "requires_affinity": {"elena": 2}, "requires_flags": []},
            {"id": "friendship", "title": "Brothers in Rain", "text": "You and Jonah take the long way home, laughing about a night that nearly changed everything.", "requires_affinity": {"jonah": 3}, "requires_flags": []},
            {"id": "open", "title": "An Open Road", "text": "Nothing is decided, and that is its own kind of beginning. Tomorrow, the café opens at seven.", "requires_affinity": {}, "requires_flags": []},
        ],
    }
    return normalize_story(story)
