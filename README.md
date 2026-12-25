# Game Factory

Describe an Android game. Game Factory plans it, pulls free CC0 assets, writes a Godot 4.4 project from a genre kit, validates it, and can build a debug APK for a phone on USB or Wi-Fi.

The operator UI is a Next.js app. The API is FastAPI. The build loop is a LangGraph pipeline. Without an LLM key the same path still ships the built-in kit.

## What you get

- A live plan. Features are implemented one at a time. Godot validation decides whether a feature is done, skipped, or failed.
- Genre kits: shooter, racing, runner, platformer, story, and blank. Agents extend the kit. They do not rewrite it.
- CC0 assets from Poly Haven, ambientCG, and Kenney, with a written credit file. Missing art falls back to generated textures and primitives.
- Optional deep systems already in the kit: `Inventory` for a small item bag and `QuestLog` for one multi-step objective. Both save through the existing `Save` autoload. Story games stay on `story.json`.
- A device path: install, launch, and stream the phone. Scrcpy is preferred; a screenshot stream is the fallback.
- An optional art pass and a separate world bake (`gamefactory world`) that is not the mobile game path.

## Requirements

- Python 3.10+
- Node.js 20+ for the UI
- Android platform tools (`adb`) and a phone with USB debugging, or Wi-Fi debugging on the same LAN
- One LLM key if you want the agent to write features. DeepSeek, Gemini, OpenAI, and Anthropic are supported.

Godot 4.4.1, the Android export templates, a debug keystore, and a JDK are installed into `.tools/` by the setup script. That directory is local and is not part of the source tree.

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/setup_toolchain.py
cp .env.example .env
.venv/bin/gamefactory doctor

./scripts/dev_ui.sh
```

The API listens on `http://127.0.0.1:8000`. The UI listens on `http://localhost:3100`.

Run the factory in the terminal instead of the UI:

```bash
.venv/bin/gamefactory generate --prompt "A short forest platformer with one quest" --depth deep
```

`--depth` is `auto` (default), `standard`, or `deep`. Auto turns deep mode on when the prompt asks for quests, inventory, a shop, save data, and similar systems.

Durable runs use Inngest. Start `npx inngest-cli@latest dev -u http://127.0.0.1:8000/api/inngest` and submit with `gamefactory submit --durable --prompt "..."`.

## CLI

| Command | Purpose |
| --- | --- |
| `serve` | API and Inngest endpoint |
| `submit` | Queue a game on the durable workflow |
| `generate` | Run the graph in the terminal (`--device`, `--offline`, `--release`, `--depth`, `--resume`) |
| `graph` | Print the workflow as Mermaid |
| `doctor` | Toolchain, model, and device check |
| `device` | List and control a connected phone |
| `assets` | Search and install CC0 assets |
| `apk` | Build, inspect, and install an APK |
| `qa` | Gameplay checks on a physical device |
| `test` | GDScript tests for the generated project |
| `world` | Bake a terrain world and open the viewer |
| `levels` | Inspect, generate, validate and edit 2D puzzle level packs |

## 2D fill & puzzle pipeline

The `puzzle2d` kit is a full 2D-first pipeline for hyper-casual fill/puzzle games — bottle fill / water sort, bus fill / colour bus fill, save me / pull the pin, match-3 style tap puzzles — with flat vector art drawn in code (no 3D assets needed).

A prompt like *"a bottle fill game where I pour water between bottles"* routes to the kit, scaffolds a portrait Node2D project, and ships a guaranteed-solvable `levels.json` pack:

```
gamefactory generate --offline --no-android --prompt "save me pull the pin game"
```

Each level is `{id, name, mode: water_sort|bus_fill|save_me, data}` — the pack drives everything: number of levels, difficulty ramp, modes.

### Level editing (humans and agents)

- **In-game editor** (debug builds or `game_config.json` `editor.enabled: true`): the EDIT button opens a touch editor — tap bottles/queues/pins to edit, TEST plays the level instantly, SAVE writes `user://levels.json` (which the game loads instead of `res://levels.json`), JSON copies the level to the clipboard. Launch headlessly: `godot --path workspace/project -- --level-editor`.
- **CLI** (agent-friendly, validated on every save):
  ```
  gamefactory levels list
  gamefactory levels show 3
  gamefactory levels validate
  gamefactory levels new --mode water_sort --count 12 --replace
  gamefactory levels set 3 name="Hard pour" data.capacity=4
  gamefactory levels add --copy 3
  gamefactory levels move 4 up
  ```
- **Direct file edits**: agents edit `levels.json` through the normal project tools; `gamefactory levels validate` checks solvability (water-sort levels are solved by a built-in solver) before a build ships.

Set `editor.enabled: false` in `game_config.json` for production release builds.

## Layout

```
src/gamefactory/
  core/        config, events, toolchain
  pipeline/    LangGraph factory, prompts, feature plan
  kits/        genre kits and GDScript, including scripts/systems
  content/     story, music, textures, worldgen
  api/         FastAPI app, project store, device routes
  build/       Godot export and APK helpers
  android/     adb, Wi-Fi connect, scrcpy
  assets/      Poly Haven, ambientCG, Kenney, Sketchfab
  quality/     art metrics and gameplay QA
  jobs/        Inngest runners
web/           Next.js UI
tests/         pytest
scripts/       toolchain setup and the dev UI launcher
```

`workspace/` holds generated projects, the asset cache, and build output. `.tools/` holds Godot and the Android SDK. Neither is committed.

Older import paths (`agents`, `server`, `tools`, `generation`) still resolve. New code lives under the packages above.

## Configuration

Copy `.env.example` to `.env`.

| Variable | Role |
| --- | --- |
| `DEEPSEEK_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | Model provider. The first configured provider is used. |
| `GAMEFACTORY_LLM_PROVIDER`, `GAMEFACTORY_LLM_MODEL` | Force a provider or model. |
| `TAVILY_API_KEY` | Web research for the design brief. |
| `SKETCHFAB_API_TOKEN` | Optional rigged characters for story games. CC0 and CC-BY only. |
| `GAMEFACTORY_STATE` | Server database and project root. Default `./workspace`. |
| `GODOT_BIN`, `ANDROID_SDK_ROOT`, `JAVA_HOME` | Override the toolchain in `.tools/`. |
| `NEXT_PUBLIC_BACKEND_URL` | API URL for the UI. Default `http://127.0.0.1:8000`. |

Prefer Godot's `gl_compatibility` renderer on phones and weaker GPUs. The mobile export can otherwise pick Vulkan.

## Development

```bash
.venv/bin/pytest
.venv/bin/ruff check src tests scripts
cd web && npm run typecheck && npm run lint
```
