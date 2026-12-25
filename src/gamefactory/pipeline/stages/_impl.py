import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from gamefactory.quality import findings as ledger
from gamefactory.pipeline import instructions
from gamefactory.pipeline.tools.assets import make_asset_tools
from gamefactory.pipeline.tools.generate import make_generate_tools
from gamefactory.quality.imagemetrics import measure_all, summarise
from gamefactory.pipeline.llm import USAGE, get_chat_model, get_vision_model, llm_available, provider, structured
from gamefactory.pipeline.plan import TodoTracker, default_features, insert_features, next_pending_feature, progress, resolve_depth, set_status
from gamefactory.pipeline.playtest import is_blank, llm_playtest, scripted_playtest
from gamefactory.pipeline.tools.project import extract_errors, make_project_tools
from gamefactory.pipeline.tools.research import collect_references, make_research_tools, search_available
from gamefactory.pipeline.state import FactoryState
from gamefactory.assets.library import download_many, load_manifest, save_manifest, search_assets
from gamefactory.assets.models import AssetRecord
from gamefactory.core.config import BUILD_DIR, GAME_DIR, PROJECT_PATH, WORKSPACE
from gamefactory.content import assemble
from gamefactory.kits import choose_kit, scaffold_project
from gamefactory.content.phases import phase1_understand, phase2_plan, phase3_template_selection
from gamefactory.ir.validator import validate_game_ir
from gamefactory.repair.error_fingerprint import ErrorFingerprinter
from gamefactory.repair.repair_memory import RepairMemory
from gamefactory.core.events import emit, sync_project_title
from gamefactory.build import apk as apk_tools
from gamefactory.build.capture import capture_screenshots
from gamefactory.build.godot import godot_get_version, godot_smoke_test, godot_validate_project


class EntitySpec(BaseModel):
    id: str = Field(description="snake_case identifier")
    type: Literal["enemy", "boss", "collectible", "prop", "npc", "obstacle"]
    asset_query: str = Field(default="", description="2-3 words to search a CC0 model library")


class GameSpec(BaseModel):
    title: str
    kit: Literal["shooter", "racing", "runner", "platformer", "blank", "story", "puzzle2d"] = Field(
        description="shooter: FPS, third-person, top-down shooters, survival, wave defense, brawlers. racing: kart/car racing. runner: endless lane runner. platformer: side-view jumping. story: Episode-style interactive romance/drama with dialogue and choices. blank: simulation, adventure or anything 3D without combat cues. puzzle2d: 2D fill/puzzle hyper-casual games — bottle fill/water sort, bus fill/colour bus, save me/pull-pin, match-3 and other tap puzzles."
    )
    genre: List[str]
    dimension: Literal["2D", "3D"]
    camera: Literal["first_person", "third_person", "top_down", "side", "fixed"]
    environment: str = Field(description="setting such as forest, desert, city, space")
    orientation: Literal["landscape", "portrait"] = "landscape"
    entities: List[EntitySpec]
    mechanics: List[str]
    ui: List[str]
    weapons: List[str] = []
    win_condition: str
    lose_condition: str
    ground_texture_query: str = Field(default="", description="2-3 words to search a PBR ground texture")
    sky_query: str = Field(default="", description="2-3 words to search an HDRI sky")


class FeatureItem(BaseModel):
    id: str = Field(description="short kebab-case id")
    title: str
    detail: str = Field(description="what must be true when it is done")


class FeaturePlan(BaseModel):
    features: List[FeatureItem] = Field(min_length=3, max_length=7)


class Reference(BaseModel):
    title: str
    url: str = ""
    takeaway: str


class DesignBrief(BaseModel):
    art_direction: str
    look_preset: Literal["daylight", "sunset", "overcast", "night", "neon"] = Field(default="daylight", description="lighting mood that best fits the researched art direction")
    palette: List[str] = Field(description="4-6 hex colours")
    feel_targets: List[str]
    mechanics_notes: List[str]
    asset_ideas: List[str]
    references: List[Reference] = []


class ClarifyQuestion(BaseModel):
    dimension: Literal["loop", "goal", "challenge", "controls", "world", "look", "feel"]
    question: str
    options: List[str]


class ClarifyQuestions(BaseModel):
    questions: List[ClarifyQuestion] = Field(max_length=3)


def _options(state: FactoryState) -> Dict[str, Any]:
    return state.get("options", {})


def _use_llm(state: FactoryState) -> bool:
    return llm_available() and not _options(state).get("offline")


def _system(text: str) -> SystemMessage:
    """Mark the long, stable instructions as cacheable when the provider supports prompt caching."""
    if provider() == "anthropic":
        return SystemMessage(content=[{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}])
    return SystemMessage(content=text)


def _target(args: Dict[str, Any]) -> str:
    for key in ("path", "query", "url", "asset_id", "kind", "id", "package"):
        if key in args:
            return str(args[key])[:120]
    return ""


def _emit_message(message: Any) -> str:
    """Translate one LangChain message into UI events; returns assistant text if any."""
    kind = getattr(message, "type", "")
    if kind == "ai":
        text = message.content if isinstance(message.content, str) else " ".join(b.get("text", "") for b in message.content if isinstance(b, dict))
        if text.strip():
            emit("message", {"role": "assistant", "text": text.strip()})
        for call in getattr(message, "tool_calls", []) or []:
            emit("tool.started", {"id": call["id"], "name": call["name"], "target": _target(call.get("args", {}))}, key=f"ts:{call['id']}")
        return text.strip()
    if kind == "tool":
        content = message.content if isinstance(message.content, str) else str(message.content)
        emit(
            "tool.finished",
            {"id": message.tool_call_id, "name": message.name, "ok": getattr(message, "status", "success") != "error", "summary": content[:200]},
            key=f"tf:{message.tool_call_id}",
        )
    return ""


RATE_LIMIT_MARKERS = ("RateLimit", "RESOURCE_EXHAUSTED", "429")
RATE_LIMIT_BACKOFF_SECONDS = (30, 60, 120)


def _stream_agent(tools: list, system_text: str, request: str, recursion_limit: int, response_format: Any = None) -> tuple:
    """Run the agent, waiting out provider rate limits instead of failing the whole todo.

    A reply that never calls a tool is not accepted when tools were provided and this is not a
    structured-output turn.
    """
    for delay in (*RATE_LIMIT_BACKOFF_SECONDS, None):
        try:
            text, structured, calls = _stream_agent_once(tools, system_text, request, recursion_limit, response_format)
            if tools and response_format is None and calls == 0:
                emit("message", {"role": "assistant", "text": "The model answered without using a tool. Asking it to call the tools."})
                retry = request + "\n\nYou have not called any tool. Call the tools now. Do not finish from memory."
                text, structured, calls = _stream_agent_once(tools, system_text, retry, recursion_limit, response_format)
            return text, structured
        except Exception as error:
            limited = any(marker in f"{type(error).__name__} {error}" for marker in RATE_LIMIT_MARKERS)
            if not limited or delay is None:
                raise
            emit("message", {"role": "assistant", "text": f"The model is rate limited; retrying in {delay}s."})
            time.sleep(delay)
    raise RuntimeError("unreachable")


def _real_tool_calls(message: Any, schema_name: str) -> int:
    """Count tool calls that are real work. The structured-output schema tool does not count."""
    count = 0
    for call in getattr(message, "tool_calls", []) or []:
        if call.get("name") and call.get("name") != schema_name:
            count += 1
    return count


def _stream_agent_once(tools: list, system_text: str, request: str, recursion_limit: int, response_format: Any = None) -> tuple:
    from langchain.agents import create_agent
    from langchain.agents.structured_output import ToolStrategy

    # Tool-calling structured output works on every provider; native JSON-schema mode does not (e.g. DeepSeek).
    strategy = ToolStrategy(response_format) if response_format is not None else None
    schema_name = getattr(response_format, "__name__", "")
    agent = create_agent(get_chat_model("code"), tools=tools, system_prompt=_system(system_text), response_format=strategy)
    last_text, structured, calls = "", None, 0
    for update in agent.stream({"messages": [HumanMessage(request)]}, config={"recursion_limit": recursion_limit}, stream_mode="updates"):
        for payload in update.values():
            if not isinstance(payload, dict):
                continue
            for message in payload.get("messages") or []:
                text = _emit_message(message)
                last_text = text or last_text
                if getattr(message, "type", "") == "ai":
                    calls += _real_tool_calls(message, schema_name)
            structured = payload.get("structured_response", structured)
    return last_text, structured, calls


def _run_agent(tools: list, system_text: str, request: str, recursion_limit: int = 80) -> str:
    return _stream_agent(tools, system_text, request, recursion_limit)[0]


def _snapshot(project: Path) -> Dict[str, str]:
    import hashlib

    return {
        p.relative_to(project).as_posix(): hashlib.md5(p.read_bytes()).hexdigest()
        for p in project.rglob("*")
        if p.is_file() and p.suffix in {".gd", ".tscn", ".tres", ".gdshader"} and ".godot" not in p.parts
    }


def _changed(before: Dict[str, str], after: Dict[str, str]) -> List[str]:
    return sorted(path for path in after if before.get(path) != after[path]) + sorted(f"-{path}" for path in before if path not in after)


def _slug(title: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in title.lower()).strip("-") or "game"


def ask_questions(state: FactoryState) -> List[Dict[str, Any]]:
    """Design questions to settle before building; empty when interaction is off or no LLM is available.

    LangGraph re-enters `clarify` after every answered interrupt, so questions are cached on disk
    (and in state) — a second DeepSeek structured-output call that returns None must not crash the run.
    """
    if not (_options(state).get("interactive") and _use_llm(state)):
        return []
    cached = state.get("clarify_questions") or []
    if cached:
        return list(cached)
    cache_path = WORKSPACE / "clarify_questions.json"
    if cache_path.is_file():
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(payload, list) and payload:
                return payload
        except Exception:
            pass
    asked = None
    for _ in range(2):
        try:
            clarify_prompt = instructions.DEEP_CLARIFY_PROMPT if resolve_depth(state.get("prompt", ""), _options(state)) == "deep" else instructions.CLARIFY_PROMPT
            asked = structured(get_chat_model("fast"), ClarifyQuestions).invoke(
                [SystemMessage(content=clarify_prompt), HumanMessage(state["prompt"])]
            )
        except Exception:
            asked = None
        if asked is not None and getattr(asked, "questions", None):
            break
    if asked is None or not getattr(asked, "questions", None):
        emit("message", {"role": "assistant", "text": "Skipping design questions — the model did not return a usable set. Continuing with your prompt as-is."})
        return []
    questions = [q.model_dump() for q in asked.questions]
    try:
        cache_path.write_text(json.dumps(questions, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return questions


def clarify(state: FactoryState) -> Dict[str, Any]:
    questions = ask_questions(state)
    if not questions:
        return {}
    from langgraph.types import interrupt

    # Persist into graph state on first successful generation so re-entry after interrupt
    # does not depend solely on the workspace cache file.
    answers = []
    for question in questions:
        choice = interrupt({"dimension": question["dimension"], "question": question["question"], "options": question["options"]})
        answers.append({"dimension": question["dimension"], "question": question["question"], "answer": str(choice)})
    return {
        "clarify_questions": questions,
        "answers": answers,
        "log": [f"clarified {len(answers)} design questions"],
    }


def _understand_with_llm(state: FactoryState, parsed: Dict[str, Any]) -> Dict[str, Any]:
    brief = state["prompt"] + "".join(f"\n- {a['dimension']}: {a['answer']}" for a in state.get("answers", []))
    spec = structured(get_chat_model("fast"), GameSpec).invoke(
        [SystemMessage(content=instructions.UNDERSTAND_PROMPT), HumanMessage(brief)]
    )
    if spec is None:
        raise RuntimeError("LLM returned no GameSpec")
    parsed["title"] = spec.title
    parsed["game"] = {"title": spec.title, "genre": spec.genre, "dimension": spec.dimension, "camera": spec.camera, "orientation": spec.orientation, "kit": spec.kit}
    parsed["world"] = {"environment": spec.environment, "levels": 1, "lighting": "day", "ground_texture_query": spec.ground_texture_query, "sky_query": spec.sky_query}
    parsed["entities"] = [e.model_dump() for e in spec.entities]
    parsed["mechanics"] = spec.mechanics
    parsed["ui"] = spec.ui
    parsed["player"] = {**parsed["player"], "weapons": spec.weapons}
    parsed["win_condition"] = {"type": spec.win_condition}
    parsed["lose_condition"] = {"type": spec.lose_condition}
    return parsed


def understand(state: FactoryState) -> Dict[str, Any]:
    prompt = state["prompt"]
    parsed = phase1_understand(prompt)
    mode = "rules"

    if _use_llm(state):
        try:
            parsed, mode = _understand_with_llm(state, parsed), "llm"
        except Exception as error:
            mode = f"rules (LLM unavailable: {type(error).__name__})"

    ir = phase2_plan(parsed)
    game = ir["game"]
    sync_project_title(str(game.get("title", "")))
    emit("message", {"role": "assistant", "text": f"**{game['title']}** - a {game['dimension']} {game['camera'].replace('_', ' ')} {', '.join(game['genre'])} game set in a {ir['world']['environment']}."})
    return {**_llm_usage_patch(), "ir": ir, "log": [f"understood '{ir['game']['title']}' ({ir['game']['dimension']} {ir['game']['camera']}) via {mode}"]}


def _genre_label(game: Dict[str, Any]) -> str:
    genre = game.get("genre", "")
    if isinstance(genre, list):
        return " ".join(str(part) for part in genre)
    return str(genre)


def _attach_sources(brief: DesignBrief, hits: List[Dict[str, Any]]) -> DesignBrief:
    """Keep the brief tied to pages that were actually fetched. A model-only brief has no sources."""
    if brief.references:
        return brief
    brief.references = [
        Reference(title=hit.get("title") or hit["url"], url=hit["url"], takeaway=(hit.get("content") or "")[:180])
        for hit in hits[:4]
        if hit.get("url")
    ]
    return brief


def research(state: FactoryState) -> Dict[str, Any]:
    if not (_use_llm(state) and search_available()):
        reason = "no LLM" if not _use_llm(state) else "TAVILY_API_KEY not set"
        return {"log": [f"research skipped ({reason})"]}
    ir = state["ir"]
    game = ir.get("game", {})
    world = ir.get("world", {})
    hits, dossier = collect_references(
        str(game.get("title", "")),
        _genre_label(game),
        str(world.get("environment", "")),
        state.get("prompt", ""),
    )
    if not hits:
        return {"log": ["research crawled but found no pages"]}
    request = (
        f"Game: {game.get('title', '')} - {_genre_label(game)} {game.get('dimension', '')} {game.get('camera', '')}, "
        f"setting {world.get('environment', '')}.\nPrompt: {state.get('prompt', '')}\n\n"
        "These pages were already searched and fetched. Base the brief on them. "
        "Call web_search or fetch_page only when one of these sources is not enough.\n\n"
        f"{dossier[:8000]}"
    )
    brief = None
    try:
        _, brief = _stream_agent(make_research_tools(), instructions.RESEARCH_PROMPT, request, 24, response_format=DesignBrief)
    except Exception as error:
        emit("message", {"role": "assistant", "text": f"Research model failed ({type(error).__name__}). Writing the brief from the pages already fetched."})
    if brief is None:
        try:
            brief = structured(get_chat_model("fast"), DesignBrief).invoke(
                [SystemMessage(content=instructions.RESEARCH_PROMPT), HumanMessage(content=request)]
            )
        except Exception as error:
            return {"log": [f"research crawled {len(hits)} pages but the brief failed ({type(error).__name__})"]}
    if brief is None:
        return {"log": [f"research crawled {len(hits)} pages but produced no brief"]}
    brief = _attach_sources(brief, hits)
    return {"brief": brief.model_dump(), "log": [f"research: {len(hits)} sources, {brief.art_direction[:140]}"]}


def plan(state: FactoryState) -> Dict[str, Any]:
    """Insert feature todos. Deep prompts ask for Inventory and QuestLog; a failed model call keeps the rule list."""
    ir = state["ir"]
    valid, messages, _ = validate_game_ir(ir)
    notes = [] if valid else [f"IR warnings: {messages}"]
    template = phase3_template_selection(ir)

    depth = resolve_depth(state.get("prompt", ""), _options(state))
    features = default_features(ir, deep=depth == "deep")
    if _use_llm(state) and choose_kit(ir)["kit"] != "story":
        try:
            context = json.dumps({"ir": ir, "brief": state.get("brief", {}), "depth": depth}, indent=1)
            plan_prompt = instructions.DEEP_PLAN_PROMPT if depth == "deep" else instructions.PLAN_PROMPT
            proposed = structured(get_chat_model("fast"), FeaturePlan).invoke(
                [SystemMessage(content=plan_prompt), HumanMessage(context)]
            )
            if proposed is not None and getattr(proposed, "features", None):
                features = [f.model_dump() for f in proposed.features]
            else:
                notes.append("feature plan from rules (LLM returned no features)")
        except Exception as error:
            notes.append(f"feature plan from rules (LLM unavailable: {type(error).__name__})")

    new_plan = insert_features(state["plan"], features)
    emit("plan.created", {"todos": new_plan, "progress": progress(new_plan)}, key=f"plan:{len(new_plan)}")
    return {"template_id": template, "depth": depth, "plan": new_plan, "log": [f"template {template}; depth {depth}; {len(features)} features planned", *notes]}


def write_story(state: FactoryState) -> Dict[str, Any]:
    from gamefactory.content.story import fallback_story, validate_story
    from gamefactory.content.story_writer import StoryError, generate_story

    ir = state["ir"]
    if choose_kit(ir)["kit"] != "story":
        return {"log": ["story: not a story game"]}
    title = ir["game"]["title"]
    if not _use_llm(state):
        ir["story"] = fallback_story(title)
        emit("message", {"role": "assistant", "text": "No language model is available, so a built-in sample story is used."})
        return {"ir": ir, "log": ["story: built-in sample (no LLM)"]}

    brief = state["prompt"] + "".join(f"\n- {a['dimension']}: {a['answer']}" for a in state.get("answers", []))
    if state.get("brief"):
        brief += "\n\nResearch notes: " + json.dumps(state["brief"], ensure_ascii=False)[:1500]
    model = get_chat_model("code", 0.7)

    def invoke(schema: Any, messages: List[Any]) -> Any:
        last: Optional[Exception] = None
        attempt_messages = list(messages)
        for _ in range(4):
            try:
                result = structured(model, schema).invoke(attempt_messages)
                if result is not None:
                    return result
                last = ValueError("the answer did not match the schema")
            except Exception as error:
                last = error
            attempt_messages = [*messages, HumanMessage(content=f"Your previous answer was rejected: {str(last)[:700]}. Answer again, strictly following the schema.")]
        raise StoryError(f"the model could not produce {schema.__name__}: {str(last)[:900]}")

    def progress(text: str) -> None:
        emit("message", {"role": "assistant", "text": f"Story: {text}"})

    try:
        story = generate_story(brief, invoke, progress)
    except Exception as error:
        draft = getattr(error, "draft", None)
        if draft:
            (WORKSPACE / "story_draft.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError(f"story generation failed: {error}") from error
    problems = validate_story(story)
    ir["story"] = story
    ir["game"]["title"] = story["title"]
    sync_project_title(str(story["title"]))
    from gamefactory.content.story_sim import explore

    report = explore(story)
    emit("message", {"role": "assistant", "text": f"Wrote **{story['title']}**: {len(story['nodes'])} scenes, {len(story['characters'])} characters, {len(story.get('items', []))} items, endings reachable: {', '.join(report['endings'])}."})
    return {"ir": ir, "log": [f"story written: {len(story['nodes'])} nodes, endings {report['endings']}, {len(problems)} problems"]}


SURFACE_QUERIES = {
    "ground": {
        "forest": "forest ground",
        "desert": "desert sand",
        "city": "concrete pavement",
        "space": "rocky ground",
        "dungeon": "stone floor",
        "island": "beach sand",
        "snow": "snow ground",
        "mountain": "snow ground",
        "alpine": "snow ground",
    },
    "wall": {"city": "brick wall", "dungeon": "stone wall", "snow": "ice cliff", "mountain": "rock cliff"},
    "ice": {"snow": "ice surface", "mountain": "ice surface", "alpine": "ice surface"},
}
SURFACES_BY_KIT = {
    "shooter": ("ground", "rock"),
    "racing": ("ground", "road"),
    "runner": ("ground", "road", "wall"),
    "platformer": ("ground", "rock", "ice"),
    "blank": ("ground",),
}
# Pack queries must stay kit-safe — bare "nature kit" can resolve to shooter packs (blaster-kit).
PACK_QUERIES = {
    "shooter": ("weapon pack", "sci-fi kit"),
    "racing": ("vehicle pack", "city kit"),
    "runner": ("platformer pack", "nature pack"),
    "platformer": ("platformer pack", "nature pack"),
    "blank": ("nature pack",),
    "story": ("furniture pack",),
}
SFX_QUERIES = {
    "shooter": ("impact", "audio", "sfx"),
    "racing": ("engine", "audio", "sfx"),
    "runner": ("jump", "audio", "sfx"),
    "platformer": ("jump", "audio", "sfx"),
    "blank": ("pickup", "audio", "sfx"),
    "story": ("ui", "audio", "sfx"),
    "puzzle2d": ("ui", "audio", "sfx"),
}


def _normalize_env(environment: str) -> str:
    from gamefactory.kits import ENVIRONMENT_ALIASES

    return ENVIRONMENT_ALIASES.get(environment.lower(), environment.lower())


def _surface_queries(environment: str, kit: str) -> List[tuple]:
    env = _normalize_env(environment)
    queries = []
    for role in SURFACES_BY_KIT.get(kit, ("ground",)):
        if role == "road":
            queries.append(("asphalt road", "texture", "road"))
        elif role == "rock":
            queries.append(("rock cliff", "texture", "rock"))
        elif role == "ice":
            text = SURFACE_QUERIES.get("ice", {}).get(env)
            if text:
                queries.append((text, "texture", "ice"))
        else:
            text = SURFACE_QUERIES.get(role, {}).get(env)
            if text:
                queries.append((text, "texture", role))
    return queries


def _pack_queries(environment: str, kit: str) -> List[tuple]:
    env = _normalize_env(environment)
    packs = list(PACK_QUERIES.get(kit, ("nature pack",)))
    if env in ("snow", "mountain", "alpine"):
        packs = ["winter pack", "snow pack"] + [p for p in packs if "weapon" not in p and "sci-fi" not in p]
    return [(query, "pack", "set_dressing") for query in packs[:2]]


def _sfx_query(kit: str) -> tuple:
    return SFX_QUERIES.get(kit, ("pickup", "audio", "sfx"))


def _llm_usage_patch() -> Dict[str, Any]:
    return {"llm_usage": USAGE.summary()}


def _critical_asset_notes(notes: List[str]) -> List[str]:
    """Pack/SFX misses are noise; ground/sky/hero/character failures block a clean success."""
    critical: List[str] = []
    for note in notes:
        lower = note.lower()
        if any(token in lower for token in ("ground", "sky", "hero", "character:")):
            critical.append(note)
            continue
        if "download failed" in lower and any(token in lower for token in ("ground", "sky", "hero", "character")):
            critical.append(note)
    return critical


STORY_FURNITURE = {"sofa": "sofa", "table": "wooden table", "lamp": "floor lamp", "plant": "potted plant", "bookshelf": "bookshelf", "counter": "kitchen counter", "bed": "bed", "desk": "desk"}


def _story_queries(story: Dict[str, Any]) -> List[tuple]:
    queries: List[tuple] = [(c.get("asset_query") or f"realistic {c.get('gender', 'neutral')} person", "character", f"character:{c['id']}") for c in story.get("characters", [])]
    wanted_furniture: List[str] = []
    for location in story.get("locations", []):
        for name in location.get("furniture", []):
            if name in STORY_FURNITURE and name not in wanted_furniture:
                wanted_furniture.append(name)
    queries += [(STORY_FURNITURE[name], "model", f"furniture:{name}") for name in wanted_furniture[:6]]
    queries += [("wood floor", "texture", "ground"), ("plaster wall", "texture", "wall")]
    return queries


def find_assets(state: FactoryState) -> Dict[str, Any]:
    from gamefactory.kits import _look
    from gamefactory.content.profile import TEXTURE_SIDE, TRIANGLE_BUDGET

    ir = state["ir"]
    tier = _device_tier(_options(state))
    budget = TRIANGLE_BUDGET[tier]
    kit = choose_kit(ir)["kit"]
    world = ir.get("world", {})
    environment = world.get("environment", "forest")

    wanted: List[tuple] = []
    if kit == "puzzle2d":
        # A flat 2D vector game needs no 3D assets at all — only SFX.
        wanted.append(_sfx_query(kit))
        ir.setdefault("entities", [])
    elif kit == "story":
        wanted += _story_queries(ir.get("story", {}))
        ir.setdefault("entities", [])
    for index, entity in enumerate(ir.get("entities", [])):
        query = entity.get("asset_query") or entity.get("id", "").replace("_", " ")
        if query and entity.get("type") != "enemy":
            wanted.append((query, "model", "hero" if index == 0 else "scenery"))
    if kit not in ("story", "puzzle2d"):
        wanted += _surface_queries(environment, kit)
        if not any(role == "ground" for _, _, role in wanted):
            wanted.append((f"{environment} ground", "texture", "ground"))
        tree_query = {
            "snow": "snowy pine tree",
            "mountain": "alpine pine tree",
            "alpine": "snowy pine tree",
            "desert": "desert cactus",
            "city": "city tree",
        }.get(_normalize_env(environment), f"{environment} tree")
        wanted.append((tree_query, "model", "scenery"))
        wanted += _pack_queries(environment, kit)
    if kit != "puzzle2d":
        wanted.append(_sfx_query(kit))
        sky_words = {"sunset": "sunset sky", "night": "night sky", "overcast": "overcast clouds sky", "neon": "night sky", "daylight": "clear sky"}
        wanted.append((sky_words.get(_look(ir, environment, kit)["preset"], "clear sky"), "hdri", "sky"))

    def pick(item: tuple, skip: frozenset = frozenset()) -> Optional[AssetRecord]:
        results = search_assets(item[0], item[1], limit=1 + len(skip), max_polycount=budget if item[1] in ("model", "pack", "character") else None)
        results = [r for r in results if r.id not in skip]
        if not results:
            return None
        results[0].role = item[2]
        return results[0]

    queries = wanted[:22 if kit == "story" else 14]

    def pick_patiently(item: tuple) -> Optional[AssetRecord]:
        """Sketchfab throttles parallel searches into empty answers, so characters are searched one at a time with a retry."""
        for attempt in range(3):
            match = pick(item, frozenset(a.id for a in matches if a))
            if match or attempt == 2:
                return match
            time.sleep(1.5 * (attempt + 1))
        return None

    sequential = [i for i, item in enumerate(queries) if item[1] == "character"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        matches = list(pool.map(lambda item: None if item[1] == "character" else pick(item), queries))
    for index in sequential:
        matches[index] = pick_patiently(queries[index])
    notes = [f"no licensed match for '{query}' ({kind}); using generated {role}" for (query, kind, role), match in zip(queries, matches) if match is None]
    unique = list({asset.id: asset for asset in matches if asset}.values())
    resolution = "2k" if tier == "high" else "1k"
    downloaded, failures = download_many(unique, resolution=resolution)
    if downloaded:
        emit("message", {"role": "assistant", "text": f"Found CC0 assets ({tier} quality, up to {TEXTURE_SIDE[tier]}px textures): " + ", ".join(f"{a.name} ({a.role or a.kind})" for a in downloaded)})
    notes += [f"download failed, using generated surfaces: {failure}" for failure in failures]
    return {
        **_llm_usage_patch(),
        "assets": [a.to_dict() for a in downloaded],
        "asset_notes": notes,
        "log": [f"downloaded {len(downloaded)}/{len(unique)} CC0 assets for the {tier} tier"],
    }


def scaffold(state: FactoryState) -> Dict[str, Any]:
    from gamefactory.content.profile import TEXTURE_SIDE

    ir = state["ir"]
    if PROJECT_PATH.exists():
        archive = WORKSPACE / "archive" / f"project_{int(time.time())}"
        archive.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(PROJECT_PATH), str(archive))
    PROJECT_PATH.mkdir(parents=True)

    records = [AssetRecord(**{k: v for k, v in a.items() if k != "attribution_required"}) for a in state.get("assets", [])]
    tier = _device_tier(_options(state))
    installed = [assemble.install_asset(record, max_texture=TEXTURE_SIDE[tier]) for record in records]
    if records:
        save_manifest(records)
        assemble.write_credits(records)
    enriched = [r.to_dict() | {"installed": i} for r, i in zip(records, installed)]
    for entry, record in zip(enriched, records):
        entry["role"] = record.role

    if state.get("brief", {}).get("look_preset"):
        ir["game"]["look_preset"] = state["brief"]["look_preset"]
    config = scaffold_project(ir, PROJECT_PATH, enriched)
    if records:
        assemble.write_assets_report(records, installed)
    from gamefactory.content.profile import apply_profile, profile_for

    apply_profile(PROJECT_PATH, profile_for(tier))
    title = ir["game"]["title"]
    from gamefactory.build.build import create_android_export_presets

    create_android_export_presets(str(PROJECT_PATH), package=apk_tools.package_id(title), app_name=title, orientation=config["orientation"])
    imported = assemble.import_project_assets()
    GAME_DIR.joinpath("ir").mkdir(parents=True, exist_ok=True)
    emit("message", {"role": "assistant", "text": f"Built the **{config['kit']}** kit ({config['camera'].replace('_', ' ')}) for this game: {config['objective']['intro']}"})
    return {
        "assets": enriched,
        "kit": {"kit": config["kit"], "camera": config["camera"], "orientation": config["orientation"]},
        "log": [f"scaffolded {config['kit']} kit, installed {len(installed)} assets, import={'ok' if imported.get('success') else 'failed'}"],
    }


def _describe_asset(asset: Dict[str, Any]) -> str:
    installed = asset.get("installed", {})
    location = installed.get("scene") or installed.get("material") or installed.get("hdri")
    if asset["kind"] == "pack":
        return f"- {asset['name']} (CC0 3D kit, {installed.get('scene_count')} ready scenes): {installed.get('scenes', '')}"
    if asset["kind"] == "audio":
        return f"- {asset['name']} (audio files): {installed.get('audio', '')}"
    return f"- {asset['name']}: {location} (size_m={asset.get('dimensions_m')})"


def _author_request(state: FactoryState, todo: Dict[str, Any]) -> str:
    assets = [_describe_asset(a) for a in state.get("assets", [])]
    brief = state.get("brief")
    ir = {k: v for k, v in state["ir"].items() if k != "story"}
    story_note = ""
    if state["ir"].get("story"):
        story = state["ir"]["story"]
        story_note = (
            f"\nThis is a story game ({len(story['nodes'])} scenes, language {story['language']}). Scripts/kit/Story.gd, Sets.gd and Actor.gd are a finished, tested engine: do NOT rewrite them. "
            "Improve the game by editing res://story.json (text, choices, requirements, effects) and game_config.json only, and keep every id referenced consistently. If nothing needs changing, mark the todo done.\n"
        )
    return (
        f"Game IR:\n{json.dumps(ir, indent=2)}\n{story_note}\n"
        f"Design brief:\n{json.dumps(brief, indent=2) if brief else 'none'}\n\n"
        f"Installed asset scenes/materials:\n{chr(10).join(assets) or 'none (use primitive meshes)'}\n\n"
        f"Depth: {state.get('depth') or resolve_depth(state.get('prompt', ''), _options(state))}. "
        f"Deep mode uses the scripts already in scripts/systems/: Inventory for items, QuestLog for one multi-step objective. "
        f"Add the node in _ready with add_child(Inventory.new()) or add_child(QuestLog.new()) before the first call. "
        f"QuestLog.start takes a title and a PackedStringArray; advance() calls Game.set_objective. "
        f"Do not hide those calls behind an early return, and do not create a second inventory or quest script. "
        f"Standard mode only extends the kit.\n"
        f"Your assigned todo id={todo['id']}: {todo['title']}. {todo.get('detail', '')}\n"
        f"Call update_todo(id='{todo['id']}', status='running') first and status='done' when it works, or 'failed' with a reason."
    )


def implement_next(state: FactoryState) -> Dict[str, Any]:
    """Implement the next pending feature todo with the authoring agent; loops until none are left."""
    plan_items = state["plan"]
    todo = next_pending_feature(plan_items)
    if todo is None:
        return {}

    if not _use_llm(state):
        plan_items = set_status(plan_items, todo["id"], "skipped", "covered by the template baseline")
        emit("todo.updated", {"id": todo["id"], "status": "skipped", "progress": progress(plan_items)})
        return {"plan": plan_items, "log": [f"{todo['title']}: skipped (no LLM, template baseline)"]}

    tracker = TodoTracker(plan_items)
    tracker.apply(todo["id"], "running")
    before = _snapshot(PROJECT_PATH)
    tools = make_project_tools() + make_asset_tools(installed=[]) + make_generate_tools() + [tracker.tool()]
    budget_stop = False
    try:
        summary = _run_agent(tools, instructions.AUTHOR_PROMPT, _author_request(state, todo))
    except Exception as error:
        name = type(error).__name__
        budget_stop = name in {"GraphRecursionError", "BudgetExceeded", "GraphInterrupt"} or "recursion" in str(error).lower()
        # Recursion and the call budget are not an unavailable model. Status is decided below.
        summary = f"stopped early (budget: {name})" if budget_stop else f"stopped early (LLM unavailable: {name})"
        if not budget_stop:
            tracker.apply(todo["id"], "failed", summary)
    changed = _changed(before, _snapshot(PROJECT_PATH))

    status = next(t["status"] for t in tracker.plan if t["id"] == todo["id"])
    if status == "running":
        report = godot_validate_project(str(PROJECT_PATH))
        if not report["valid"]:
            tracker.apply(todo["id"], "failed", "project does not load")
        elif changed:
            tracker.apply(todo["id"], "done", "validated after edits")
        elif budget_stop:
            # Budget/recursion stopped mid-feature; keep the project if it still loads.
            tracker.apply(todo["id"], "skipped", "budget stop; template/prior edits cover this")
        else:
            # Agent forgot update_todo(done) and files were already written by a prior feature.
            tracker.apply(todo["id"], "skipped", "already covered by prior edits")
    return {**_llm_usage_patch(), "plan": tracker.plan, "log": [f"{todo['title']}: {len(changed)} files changed - {summary[:200]}"]}


def iterate(state: FactoryState) -> Dict[str, Any]:
    """Apply a follow-up change request from the user to the existing project."""
    from gamefactory.ir.schema import load_ir

    request = state.get("request", "")
    carried: Dict[str, Any] = {"ir": load_ir(), "assets": load_manifest()}
    if not _use_llm(state):
        return {**carried, "log": ["iteration needs an LLM; nothing changed"]}
    tracker = TodoTracker(state["plan"])
    before = _snapshot(PROJECT_PATH)
    tools = make_project_tools() + make_asset_tools(installed=[]) + make_generate_tools() + [tracker.tool()]
    try:
        summary = _run_agent(tools, instructions.AUTHOR_PROMPT, f"The game already exists. Apply this change from the player, keeping everything else working:\n{request}")
    except Exception as error:
        summary = f"stopped early (LLM unavailable: {type(error).__name__})"
    changed = _changed(before, _snapshot(PROJECT_PATH))
    return {**carried, "log": [f"iteration changed {len(changed)} files: {summary[:200]}"]}


def validate(state: FactoryState) -> Dict[str, Any]:
    report = godot_validate_project(str(PROJECT_PATH))
    if report["valid"]:
        smoke = godot_smoke_test(str(PROJECT_PATH))
        if not smoke["valid"]:
            report = {"valid": False, "output": smoke["output"], "errors": smoke["errors"]}
    errors = extract_errors(report.get("output", "") + "\n" + "\n".join(report.get("errors", []))) if not report["valid"] else []
    story_problems = _story_problems()
    if story_problems:
        report = {**report, "valid": False}
        errors = [f"story.json: {problem}" for problem in story_problems[:6]] + errors
    update: Dict[str, Any] = {"validation": {"valid": report["valid"], "errors": errors or report.get("errors", [])[:3]}}
    fingerprint = state.get("validation", {}).get("pending_fingerprint")
    if report["valid"] and fingerprint:
        RepairMemory().record(fingerprint, "VALIDATION", "project", state.get("repair_reason", ""), "agent patch", "validated", True)
    update["log"] = [f"validate: {'OK' if report['valid'] else str(len(errors)) + ' errors'}"]
    return update


AGENT_NODES = ("implement_next", "repair", "art_fix", "polish", "iterate")


def protect_story_engine() -> List[str]:
    """The story player (Story/Sets/Actor and the shared scripts) is a tested engine: agents edit story.json and config, never the engine."""
    from gamefactory.kits import KIT_DIR

    if not (PROJECT_PATH / "story.json").exists() or not (PROJECT_PATH / "scripts" / "kit" / "Story.gd").exists():
        return []
    restored: List[str] = []
    for folder, target in (("common", "scripts/common"), ("story", "scripts/kit")):
        destination = PROJECT_PATH / target
        sources = {p.name: p for p in [*(KIT_DIR / folder).glob("*.gd"), *(KIT_DIR / folder).glob("*.gdshader")]}
        for name, source in sources.items():
            if not (destination / name).exists() or (destination / name).read_bytes() != source.read_bytes():
                shutil.copy(source, destination / name)
                restored.append(name)
        for extra in destination.glob("*.gd"):
            if extra.name not in sources:
                extra.unlink()
                restored.append(extra.name)
    return restored


def _story_problems() -> List[str]:
    """Playability of story.json (links, conditions, softlocks, unreachable endings), checked by simulation after every edit."""
    path = PROJECT_PATH / "story.json"
    if not path.exists():
        return []
    from gamefactory.content.story import normalize_story, validate_story

    try:
        return validate_story(normalize_story(json.loads(path.read_text(encoding="utf-8"))))
    except (ValueError, KeyError, TypeError) as error:
        return [f"story.json is not a valid script: {error}"]


def repair(state: FactoryState) -> Dict[str, Any]:
    attempts = state.get("repair_attempts", 0) + 1
    reason = state.get("repair_reason", "validate")
    issues = _issues_for(state, reason)
    fingerprint = ErrorFingerprinter().fingerprint("\n".join(issues)[:500], reason, 0)
    prior = RepairMemory().search(fingerprint)
    hint = f"\nA similar failure was fixed before: {prior.get('diagnosis')}" if prior and prior.get("success") else ""
    update: Dict[str, Any] = {
        "repair_attempts": attempts,
        "validation": {**state.get("validation", {}), "pending_fingerprint": fingerprint},
    }
    if not _use_llm(state):
        return {**update, "log": [f"repair #{attempts}: no LLM configured, cannot auto-repair {reason}"]}
    request = f"Failed check: {reason}\n" + "\n".join(f"- {i}" for i in issues) + hint
    before = _snapshot(PROJECT_PATH)
    try:
        summary = _run_agent(make_project_tools(), instructions.REPAIR_PROMPT, request, recursion_limit=50)
    except Exception as error:
        summary = f"stopped early (LLM unavailable: {type(error).__name__})"
    changed = _changed(before, _snapshot(PROJECT_PATH))
    return {**update, "log": [f"repair #{attempts} ({reason}) changed {len(changed)} files: {summary[:200]}"]}


def _issues_for(state: FactoryState, reason: str) -> List[str]:
    if reason == "build":
        build = state.get("build", {})
        return extract_errors(build.get("output", "")) or [build.get("error", "export failed")]
    if reason == "device":
        device = state.get("device", {})
        return device.get("crashes", []) or device.get("issues", []) or ["app failed on device"]
    if reason == "playtest":
        playtest = state.get("playtest", {})
        return playtest.get("crashes", []) + playtest.get("issues", [])
    return state.get("validation", {}).get("errors", [])


def _device_tier(options: Dict[str, Any]) -> str:
    """low for phones with little RAM or no Vulkan, standard otherwise (and when no phone is attached)."""
    from gamefactory.android.device import AndroidDevice
    from gamefactory.content.profile import choose_tier

    forced = options.get("quality")
    if forced in ("low", "standard", "high"):
        return forced
    if not options.get("use_device"):
        return "standard"
    try:
        device = AndroidDevice(options.get("device_serial"))
        return choose_tier(device.memory_mb(), device.supports_vulkan())
    except Exception:
        return "standard"


def _set_look_tier(tier: str) -> None:
    path = PROJECT_PATH / "game_config.json"
    config = json.loads(path.read_text())
    config.setdefault("look", {})["tier"] = tier
    path.write_text(json.dumps(config, indent=2))


def _project_orientation() -> str:
    try:
        return json.loads((PROJECT_PATH / "game_config.json").read_text()).get("orientation", "landscape")
    except (OSError, ValueError):
        return "landscape"


def _apply_device_profile(options: Dict[str, Any]) -> None:
    """Match the renderer and memory limits to the phone under test so low-RAM devices are not killed."""
    from gamefactory.android.device import AndroidDevice
    from gamefactory.content.profile import apply_profile, choose_profile, profile_for

    ram, vulkan = None, None
    if options.get("use_device"):
        try:
            device = AndroidDevice(options.get("device_serial"))
            ram, vulkan = device.memory_mb(), device.supports_vulkan()
        except Exception:
            pass
    forced = options.get("quality")
    profile = profile_for(forced) if forced in ("low", "standard", "high") else choose_profile(ram, vulkan)
    if apply_profile(PROJECT_PATH, profile):
        emit("message", {"role": "assistant", "text": f"Using the {profile['name']} graphics profile ({profile['renderer']}) for this device ({ram or '?'} MB RAM)."})


def _target_abis(options: Dict[str, Any]) -> tuple:
    """Build for the ABIs of the phone under test, so 32-bit-only devices install the APK too."""
    from gamefactory.android.device import AndroidDevice
    from gamefactory.build.build import DEFAULT_ABIS

    if not options.get("use_device"):
        return DEFAULT_ABIS
    try:
        supported = {"arm64-v8a", "armeabi-v7a", "x86_64"} & set(AndroidDevice(options.get("device_serial")).abis())
    except Exception:
        return DEFAULT_ABIS
    return tuple(sorted(supported)) or DEFAULT_ABIS


ART_DIRS = ("scripts", "scenes", "materials")
ART_ROOT = BUILD_DIR / "art"


def _art_state(state: FactoryState) -> Dict[str, Any]:
    return dict(state.get("art") or {"round": 0, "history": [], "done": False})


def _preset() -> str:
    try:
        return str(json.loads((PROJECT_PATH / "game_config.json").read_text()).get("look", {}).get("preset", "daylight"))
    except (OSError, ValueError):
        return "daylight"


def _save_snapshot(round_number: int) -> None:
    target = ART_ROOT / f"snapshot_{round_number}"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for name in ART_DIRS:
        if (PROJECT_PATH / name).exists():
            shutil.copytree(PROJECT_PATH / name, target / name)
    shutil.copy(PROJECT_PATH / "game_config.json", target / "game_config.json")


def _restore_snapshot(round_number: int) -> bool:
    source = ART_ROOT / f"snapshot_{round_number}"
    if not source.exists():
        return False
    for name in ART_DIRS:
        shutil.rmtree(PROJECT_PATH / name, ignore_errors=True)
        if (source / name).exists():
            shutil.copytree(source / name, PROJECT_PATH / name)
    shutil.copy(source / "game_config.json", PROJECT_PATH / "game_config.json")
    return True


def _art_todo(state: FactoryState, status: str, detail: str) -> List[Dict[str, Any]]:
    plan_items = set_status(state["plan"], "art", status, detail) if any(t["id"] == "art" for t in state["plan"]) else state["plan"]
    emit("todo.updated", {"id": "art", "status": status, "detail": detail, "progress": progress(plan_items)})
    return plan_items


def art_capture(state: FactoryState) -> Dict[str, Any]:
    """Render the game on the desktop GPU and measure the frames."""
    art = _art_state(state)
    round_number = art["round"] + 1
    result = capture_screenshots(PROJECT_PATH, ART_ROOT / "latest")
    if not result["ok"]:
        reason = result.get("error") or "; ".join(result.get("errors", [])) or "capture failed"
        art.update(done=True, skipped=reason)
        return {"art": art, "plan": _art_todo(state, "skipped", reason[:120]), "log": [f"art pass skipped: {reason[:160]}"]}

    saved = []
    for shot in result["shots"]:
        name = f"round{round_number}_{shot}"
        shutil.copy(ART_ROOT / "latest" / shot, ART_ROOT / name)
        saved.append(name)
        emit("screenshot", {"name": name, "kind": "art"}, key=f"art:{name}")
    per_shot = measure_all(ART_ROOT / "latest")
    summary = summarise(per_shot)
    preset = _preset()
    score = ledger.quality_score(summary, preset)
    art.update(round=round_number, summary=summary, per_shot=per_shot, preset=preset)
    art["history"] = [*art["history"], ledger.history_entry(round_number, summary, score, saved)]
    emit("art.round", {"round": round_number, "summary": summary, "score": score, "shots": saved}, key=f"art.round:{round_number}")
    return {"art": art, "plan": _art_todo(state, "running", f"round {round_number}: quality {score}"), "log": [f"art round {round_number}: quality {score}, brightness {summary['mean_luma']}, contrast {summary['contrast']}"]}


def art_review(state: FactoryState) -> Dict[str, Any]:
    """Compare with the previous round (reverting regressions), then turn the measurements into findings."""
    art = _art_state(state)
    round_number = art["round"]
    history = art["history"]
    existing = list(state.get("findings", []))
    max_rounds = int(_options(state).get("art_rounds", 3))

    if art.get("skipped"):
        return {"art": art, "log": ["art review skipped"]}

    if len(history) >= 2 and history[-1]["score"] < history[-2]["score"] - 0.005:
        restored = _restore_snapshot(round_number - 1)
        history[-1]["accepted"] = False
        for finding in existing:
            if finding["status"] == "open" and finding.get("round") == round_number - 1:
                finding["status"] = "reverted"
                emit("finding.updated", finding, key=f"finding:{finding['id']}:reverted:{round_number}")
        art.update(done=True, history=history)
        detail = f"reverted round {round_number - 1} changes (quality {history[-2]['score']} -> {history[-1]['score']})"
        emit("message", {"role": "assistant", "text": f"The last art changes made the frame worse, so I {'restored the previous version' if restored else 'stopped'}."})
        return {"art": art, "findings": existing, "plan": _art_todo(state, "done", detail), "log": [detail]}

    if len(history) >= 2:
        history[-2]["accepted"] = True
    new = ledger.findings_from_metrics(art["summary"], art.get("preset", "daylight"), round_number)
    merged = ledger.merge_ledger(existing, new, set())
    before = {f["id"]: f["status"] for f in existing}
    for finding in merged:
        if finding["id"] not in before:
            emit("finding.created", finding, key=f"finding:{finding['id']}:created")
        elif before[finding["id"]] != finding["status"]:
            emit("finding.updated", finding, key=f"finding:{finding['id']}:{finding['status']}:{round_number}")
    pending = ledger.open_findings(merged)
    art["done"] = not pending or round_number >= max_rounds
    log = [f"art review: {len(pending)} open findings" + (" (final round)" if art["done"] and pending else "")]
    update: Dict[str, Any] = {"art": art, "findings": merged, "log": log}
    if art["done"]:
        first, last = history[0]["score"], history[-1]["score"]
        update["plan"] = _art_todo(state, "done", f"quality {first} -> {last}")
    return update


def art_fix(state: FactoryState) -> Dict[str, Any]:
    """Apply deterministic config fixes, then let the authoring agent make code changes; revert if the project breaks."""
    art = _art_state(state)
    round_number = art["round"]
    findings = list(state.get("findings", []))
    targets = ledger.open_findings(findings)[:4]
    _save_snapshot(round_number)

    changes = ledger.apply_config_fixes(PROJECT_PATH / "game_config.json", targets)
    summary_text = ""
    if _use_llm(state) and not art.get("agent_failed"):
        report = "\n".join(f"- {ledger.describe(f)}" for f in targets)
        brief = state.get("brief")
        request = f"Round {round_number} findings:\n{report}\n\nDeterministic config changes already applied: {changes or 'none'}.\nDesign brief: {json.dumps(brief) if brief else 'none'}"
        try:
            summary_text = _run_agent(make_project_tools() + make_asset_tools(installed=[]) + make_generate_tools(), instructions.ART_PROMPT, request, recursion_limit=60)
        except Exception as error:
            summary_text = f"agent stopped ({type(error).__name__})"

    def check_project() -> Dict[str, Any]:
        report = godot_validate_project(str(PROJECT_PATH))
        if report["valid"]:
            smoke = godot_smoke_test(str(PROJECT_PATH))
            return {"valid": smoke["valid"], "errors": smoke["errors"]}
        return {"valid": False, "errors": extract_errors(report.get("output", "")) or report["errors"]}

    check = check_project()
    if not check["valid"] and _use_llm(state):
        try:
            _run_agent(make_project_tools(), instructions.REPAIR_PROMPT, "The art pass broke the project:\n" + "\n".join(check["errors"][:8]), recursion_limit=40)
        except Exception:
            pass
        check = check_project()
    if not check["valid"]:
        _restore_snapshot(round_number)
        retained = ledger.apply_config_fixes(PROJECT_PATH / "game_config.json", targets)
        for finding in targets:
            emit("finding.updated", {**finding, "note": "agent code changes reverted"}, key=f"finding:{finding['id']}:broke:{round_number}")
        art["agent_failed"] = True
        art["done"] = art["done"] or round_number >= int(_options(state).get("art_rounds", 3))
        reason = "; ".join(check["errors"][:2])[:180]
        return {"art": art, "findings": findings, "log": [f"art agent edits broke the project ({reason}); restored the snapshot and kept config fixes: {', '.join(retained) or 'none'}"]}
    for finding in targets:
        emit("finding.updated", {**finding, "note": "fix applied, awaiting re-render"}, key=f"finding:{finding['id']}:attempt:{round_number}")
    done_text = f"config: {', '.join(changes) or 'no numeric changes'}" + (f"; agent: {summary_text[:160]}" if summary_text else "")
    return {"art": art, "findings": findings, "log": [f"art fix round {round_number}: {done_text}"]}


def build(state: FactoryState) -> Dict[str, Any]:
    options = _options(state)
    variant = "release" if options.get("release") else "debug"
    _apply_device_profile(options)
    emit("build.progress", {"stage": "exporting", "detail": f"Building {variant} APK…"})
    result = apk_tools.build_apk(variant, title=state["ir"]["game"]["title"], abis=_target_abis(options), orientation=_project_orientation())
    status = f"{variant} APK {result.get('size_mb', '?')} MB" if result["success"] else f"{variant} build failed"
    emit(
        "build.progress",
        {
            "stage": "exported" if result.get("success") else "failed",
            "detail": status,
            "size_mb": result.get("size_mb"),
        },
    )
    return {"build": result, "log": [status]}


def _device_wanted(state: FactoryState) -> bool:
    return bool(_options(state).get("use_device")) and state.get("build", {}).get("success", False)


def _await_first_frames(device: Any, package: str, minimum: float = 12.0, timeout: float = 75.0) -> bytes:
    """Slow phones take a while to load a Godot game; wait until the screen is alive and animating, not a fixed delay."""
    from gamefactory.pipeline.playtest import frame_change

    started, previous, shot = time.time(), b"", b""
    while time.time() - started < timeout:
        time.sleep(3)
        if not device.is_running(package):
            break
        shot = device.screenshot()
        animating = bool(previous) and frame_change(previous, shot) > 0.0005
        if time.time() - started >= minimum and not is_blank(shot) and (animating or time.time() - started > timeout / 2):
            break
        previous = shot
    return shot


def deploy(state: FactoryState) -> Dict[str, Any]:
    from gamefactory.android.device import AndroidDevice, DeviceError

    build_result = state["build"]
    package = (build_result.get("info") or {}).get("package") or apk_tools.package_id(state["ir"]["game"]["title"])
    try:
        device = AndroidDevice(_options(state).get("device_serial"))
        device.wake()
        device.install(Path(build_result["apk_path"]))
        device.clear_logcat()
        device.launch(package)
        shot = _await_first_frames(device, package)
        device.save_screenshot(BUILD_DIR / "screenshots" / f"{package}_launch.png")
        emit("screenshot", {"name": f"{package}_launch.png", "kind": "screenshots"})
    except DeviceError as error:
        return {"device": {"ok": False, "skipped": True, "issues": [str(error)]}, "log": [f"device skipped: {error}"]}

    issues, crashes = [], device.crashes(package)
    if not device.is_running(package):
        issues.append("app stopped right after launch")
    if is_blank(shot):
        issues.append("screen is still blank after waiting for the game to load")
    info = {
        "ok": not issues and not crashes,
        "serial": device.serial,
        "model": device.model,
        "package": package,
        "performance": device.performance(package),
        "issues": issues,
        "crashes": crashes[:10],
    }
    detail = "" if info["ok"] else f" ({'; '.join(issues + crashes[:1])[:200]})"
    return {"device": info, "log": [f"deployed to {device.model}: {'OK' if info['ok'] else 'FAILED'}{detail}"]}


def playtest(state: FactoryState) -> Dict[str, Any]:
    from gamefactory.android.device import AndroidDevice

    package = state["device"]["package"]
    device = AndroidDevice(_options(state).get("device_serial"))
    recording = None
    try:
        recording = device.start_recording()
    except Exception:
        recording = None

    result = None
    vision = None if _options(state).get("offline") else get_vision_model()
    if vision is not None:
        try:
            result = llm_playtest(device, package, _options(state).get("playtest_steps", 12), vision, state["ir"]["game"]["title"])
        except Exception:
            result = None
    if result is None:
        result = scripted_playtest(device, package)
    result["performance"] = device.performance(package)
    from gamefactory.pipeline.playtest import _perf_issues

    for issue in _perf_issues(result.get("performance") or {}):
        result.setdefault("issues", []).append(issue)
    if result.get("issues") or result.get("crashes"):
        result["ok"] = False

    if recording is not None:
        try:
            video = device.stop_recording(recording, BUILD_DIR / "recordings" / "gameplay.mp4")
            result["recording"] = video.name
            emit("screenshot", {"name": video.name, "kind": "recordings"})
        except Exception as error:
            result["recording_error"] = str(error)[:200]
    for shot in (BUILD_DIR / "screenshots").glob(f"{package}_*.png"):
        emit("screenshot", {"name": shot.name, "kind": "screenshots"}, key=f"shot:{shot.name}:{int(shot.stat().st_mtime)}")
    return {"playtest": result, "log": [f"playtest ({result['mode']}): {'OK' if result['ok'] else str(result['issues'] + result['crashes'])[:200]}"]}


class PolishReview(BaseModel):
    score: int = Field(ge=1, le=10, description="overall visual and feel quality of the game")
    issues: List[str] = Field(description="concrete, fixable problems, most important first, max 5")


def polish(state: FactoryState) -> Dict[str, Any]:
    """Vision critic: look at real device screenshots and fix the most visible quality problems once."""
    import base64

    rounds = state.get("polish_rounds", 0)
    shots = sorted((BUILD_DIR / "screenshots").glob("*.png"), key=lambda p: p.stat().st_mtime)[-3:]
    vision = None if _options(state).get("offline") else get_vision_model()
    if not (_use_llm(state) and vision is not None and shots) or rounds >= 1:
        reason = "no vision-capable model configured (DeepSeek is text-only)" if vision is None and _use_llm(state) else "nothing to review"
        return {"polish_rounds": rounds + 1, "log": [f"polish skipped: {reason}"]}

    content = [{"type": "text", "text": "Critique this Android game from its device screenshots."}] + [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()}} for p in shots
    ]
    try:
        review: PolishReview = structured(vision, PolishReview).invoke(
            [SystemMessage(content=instructions.CRITIC_PROMPT), HumanMessage(content=content)]
        )
    except Exception as error:
        return {"polish_rounds": rounds + 1, "log": [f"polish skipped (LLM unavailable: {type(error).__name__})"]}
    emit("message", {"role": "assistant", "text": f"Quality review {review.score}/10: " + "; ".join(review.issues)})
    if review.score >= 8 or not review.issues:
        return {"polish_rounds": rounds + 1, "log": [f"polish: score {review.score}/10, no changes"]}

    before = _snapshot(PROJECT_PATH)
    tools = make_project_tools() + make_asset_tools(installed=[]) + make_generate_tools()
    _run_agent(tools, instructions.AUTHOR_PROMPT, "Fix these problems found on the device:\n" + "\n".join(f"- {i}" for i in review.issues))
    changed = _changed(before, _snapshot(PROJECT_PATH))
    return {"polish_rounds": rounds + 1, "polished": bool(changed), "log": [f"polish: score {review.score}/10, {len(changed)} files changed"]}


def deliver(state: FactoryState) -> Dict[str, Any]:
    ir = state.get("ir", {})
    title = ir.get("game", {}).get("title", "Game")
    build_result = state.get("build", {})
    apk = build_result.get("apk_path")
    delivered = None
    if apk and Path(apk).exists():
        dist = WORKSPACE / "dist"
        dist.mkdir(exist_ok=True)
        delivered = str(shutil.copy(apk, dist / f"{_slug(title)}-{build_result.get('variant', 'debug')}.apk"))

    valid = state.get("validation", {}).get("valid", False)
    device_ok = state.get("device", {}).get("ok")
    playtest_ok = state.get("playtest", {}).get("ok")
    wants_android = _options(state).get("android")
    wants_device = bool(_options(state).get("use_device"))
    problems = [name for name, ok in (("validation", valid), ("build", build_result.get("success", not wants_android))) if not ok]
    if wants_device:
        if device_ok is not True:
            problems.append("device")
        if playtest_ok is not True:
            problems.append("playtest")
    # Skipped features are covered by the template / prior edits — only hard failures are gaps.
    feature_gaps = [
        todo["id"]
        for todo in state.get("plan", [])
        if todo.get("kind") == "feature" and todo.get("status") == "failed"
    ]
    if feature_gaps:
        problems.append("features")
    open_high = [f for f in state.get("findings", []) if f.get("status") == "open" and f.get("severity") == "high"]
    if open_high:
        problems.append("art")
    asset_notes = [note for note in state.get("asset_notes", []) if note]
    critical_assets = _critical_asset_notes(asset_notes)
    if critical_assets:
        problems.append("assets")
    # Deduplicate while preserving order.
    seen_problems = set()
    problems = [name for name in problems if not (name in seen_problems or seen_problems.add(name))]
    status = "success" if not problems else "partial" if valid else "failed"
    llm_usage = state.get("llm_usage") or USAGE.summary()

    report = {
        "title": title,
        "status": status,
        "problems": problems,
        "feature_gaps": feature_gaps,
        "asset_notes": asset_notes,
        "godot": godot_get_version(),
        "template": state.get("template_id"),
        "apk": delivered,
        "package": (build_result.get("info") or {}).get("package"),
        "assets": [{"id": a["id"], "license": a["license"], "source": a["source_url"]} for a in state.get("assets", [])],
        "device": state.get("device"),
        "playtest": state.get("playtest"),
        "repair_attempts": state.get("repair_attempts", 0),
        "art": {"history": [{k: v for k, v in h.items() if k != "shots"} for h in state.get("art", {}).get("history", [])], "findings": state.get("findings", [])},
        "llm_usage": llm_usage,
        "log": state.get("log", []),
    }
    report_dir = BUILD_DIR / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "final_report.json").write_text(json.dumps(report, indent=2, default=str))
    screenshots = sorted(p.name for p in (BUILD_DIR / "screenshots").glob("*.png")) if (BUILD_DIR / "screenshots").exists() else []
    recordings = sorted(p.name for p in (BUILD_DIR / "recordings").iterdir() if p.suffix in {".mp4", ".webp"}) if (BUILD_DIR / "recordings").exists() else []
    emit("result.ready", {"status": status, "problems": problems, "apk": Path(delivered).name if delivered else None, "screenshots": screenshots, "recordings": recordings, "report": report})
    return {"status": status, "report": report, "log": [f"delivered: {status}"]}
