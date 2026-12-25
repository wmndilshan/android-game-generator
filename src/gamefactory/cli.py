import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from gamefactory.core.config import BUILD_DIR, PROJECT_PATH


def _print_json(data) -> None:
    print(json.dumps(data, indent=2, default=str))


def _device(args: argparse.Namespace):
    from gamefactory.android.device import AndroidDevice

    return AndroidDevice(getattr(args, "serial", None))


def cmd_generate(args: argparse.Namespace) -> int:
    from gamefactory.pipeline.runner import new_thread_id, pending_question, stream_run

    thread = args.thread or new_thread_id()
    print(f"thread: {thread}")
    options = dict(
        android=not args.no_android,
        release=args.release,
        use_device=args.device is not None,
        device_serial=args.device or None,
        interactive=args.interactive,
        offline=args.offline,
        max_repairs=args.max_repairs,
        playtest_steps=args.playtest_steps,
        max_llm_calls=args.max_llm_calls,
        depth=args.depth,
    )
    resume = None
    prompt: Optional[str] = None if args.resume else args.prompt
    if not args.resume and not args.prompt:
        print("--prompt is required unless --resume is given", file=sys.stderr)
        return 2

    final = {}
    while True:
        for chunk in stream_run(prompt, thread, resume=resume, **options):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    continue
                for line in (update or {}).get("log", []):
                    print(f"[{node}] {line}")
                if update and "report" in update:
                    final = update["report"]
        question = pending_question(thread)
        if not question:
            break
        print(f"\n{question['question']}")
        for index, option in enumerate(question["options"], 1):
            print(f"  {index}. {option}")
        answer = input("> ").strip()
        resume = question["options"][int(answer) - 1] if answer.isdigit() and 0 < int(answer) <= len(question["options"]) else answer
        prompt = None

    print(f"\nresult: {final.get('status', 'unknown')}")
    if final.get("apk"):
        print(f"apk: {final['apk']}")
    if final.get("problems"):
        print(f"problems: {', '.join(final['problems'])}")
    return 0 if final.get("status") == "success" else 1


def cmd_levels(args: argparse.Namespace) -> int:
    """Inspect, generate and edit the 2D puzzle level pack (levels.json)."""
    from gamefactory.levels import LevelEditor, pack_summary

    project = Path(args.project) if args.project else PROJECT_PATH
    path = project / "levels.json"
    if args.action == "new":
        args.mode = args.mode or "auto"
        if not args.replace and path.is_file():
            print(f"{path} already exists (use --replace)", file=sys.stderr)
            return 2

    editor = LevelEditor(path)
    if args.action != "new":
        if not editor.load():
            print(f"no readable levels.json at {path}", file=sys.stderr)
            return 2
    if args.action in ("show", "remove", "move", "set") and args.index is None:
        print("this action needs a level index (0-based)", file=sys.stderr)
        return 2

    if args.action == "list":
        rows = pack_summary(editor.pack)
        print(f"{len(rows)} levels in {path}\n")
        for row in rows:
            print(f"  {row['index']:3d}  {row['id']:<12} {row['mode']:<11} {row['difficulty']:<12} {row['name']}")
        return 0

    if args.action == "show":
        _print_json(editor.require(args.index))
        return 0

    if args.action == "validate":
        from gamefactory.levels import validate_pack

        errors, warnings = validate_pack(editor.pack)
        for warning in warnings:
            print(f"[warn] {warning}")
        for error in errors:
            print(f"[FAIL] {error}")
        if not errors:
            print(f"OK: {editor.count()} levels, {len(warnings)} warnings")
            return 0
        print(f"{len(errors)} error(s)")
        return 1

    if args.action == "new":
        editor.generate_pack(args.mode, args.count, args.seed)
        saved, errors = editor.save()
        if not saved:
            print(f"generated pack failed validation: {errors[:3]}", file=sys.stderr)
            return 1
        print(f"wrote {len(editor.pack['levels'])} {args.mode} levels -> {path}")
        return 0

    if args.action == "add":
        level = editor.add(mode=args.mode, copy_index=args.copy)
        print(f"added {level['id']} ({level['mode']}) at index {editor.count() - 1}")
        saved, errors = editor.save()
        if not saved:
            print(f"refusing to save: {errors[:3]}", file=sys.stderr)
            return 1
        return 0

    if args.action == "remove":
        level = editor.remove(args.index)
        print(f"removed {level.get('id', '?')}")
        saved, _ = editor.save()
        return 0 if saved else 1

    if args.action == "move":
        if not args.assignments:
            print("move needs a direction: `gamefactory levels move N up|down`", file=sys.stderr)
            return 2
        direction = args.assignments[0]
        if direction not in ("up", "down"):
            print(f"direction must be up or down, got {direction!r}", file=sys.stderr)
            return 2
        swapped = editor.move(args.index, direction)
        print(f"level {args.index} is now index {swapped}")
        editor.save()
        return 0

    if args.action == "set":
        assignments = []
        for pair in args.assignments:
            if "=" not in pair:
                print(f"assignment {pair!r} must look like key=value", file=sys.stderr)
                return 2
            key, value = pair.split("=", 1)
            assignments.append((key, value))
        level = editor.set_field(args.index, assignments)
        print(f"set {len(assignments)} field(s) on {level.get('id', '?')}")
        saved, errors = editor.save()
        if not saved:
            print(f"refusing to save: {errors[:3]}", file=sys.stderr)
            return 1
        return 0
    return 2


def cmd_graph(_: argparse.Namespace) -> int:
    from gamefactory.pipeline.graph import build_graph

    print(build_graph().get_graph().draw_mermaid())
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("gamefactory.server.app:create_app", factory=True, host=args.host, port=args.port)
    return 0


def cmd_submit(args: argparse.Namespace) -> int:
    import httpx

    options = dict(android=not args.no_android, use_device=args.device is not None, device_serial=args.device or None, offline=args.offline)
    response = httpx.post(f"{args.server}/api/projects", json={"prompt": args.prompt, "options": options, "durable": args.durable}, timeout=30)
    response.raise_for_status()
    project = response.json()
    print(f"project {project['id']} ({'durable' if args.durable else 'local'}): {args.server}/api/projects/{project['id']}/events")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from gamefactory.pipeline.llm import provider
    from gamefactory.android.device import list_devices
    from gamefactory.environment.checks import EnvironmentChecker

    report = EnvironmentChecker().run_all_checks()
    for check in report["checks"]:
        print(f"[{check['status']}] {check['name']}: {check['message'].splitlines()[0]}")
    print(f"[{'PASS' if provider() else 'WARN'}] llm: {provider() or 'none configured (offline template mode)'}")
    print(f"[{'PASS' if list_devices() else 'WARN'}] devices: {list_devices() or 'none'}")
    return 0 if report["can_proceed"] else 1


def cmd_device(args: argparse.Namespace) -> int:
    device = _device(args)
    action = args.action
    if action == "info":
        package, activity = device.current_app()
        _print_json({"serial": device.serial, "model": device.model, "android": device.android_version, "size": device.window_size(), "foreground": f"{package}/{activity}"})
    elif action == "screenshot":
        print(device.save_screenshot(Path(args.arguments[0]) if args.arguments else BUILD_DIR / "screenshots" / "screen.png"))
    elif action == "tap":
        device.tap(int(args.arguments[0]), int(args.arguments[1]))
    elif action == "swipe":
        device.swipe(*(int(v) for v in args.arguments[:4]))
    elif action == "key":
        device.key(args.arguments[0])
    elif action == "ui":
        for element in device.ui_elements():
            if element.text or element.content_desc:
                print(f"{element.text or element.content_desc!r} {element.center}")
    elif action == "launch":
        device.launch(args.arguments[0])
    elif action == "stop":
        device.stop(args.arguments[0])
    elif action == "install":
        device.install(Path(args.arguments[0]))
    elif action == "logcat":
        print(device.logcat(int(args.arguments[0]) if args.arguments else 200))
    elif action == "crashes":
        print("\n".join(device.crashes(args.arguments[0] if args.arguments else None)) or "no crashes")
    elif action == "perf":
        _print_json(device.performance(args.arguments[0]))
    return 0


def cmd_assets(args: argparse.Namespace) -> int:
    from gamefactory.assets.library import download_asset, search_assets
    from gamefactory.content.assemble import install_asset

    if args.action == "search":
        for asset in search_assets(args.query, args.kind, args.limit):
            print(f"{asset.id:32} {asset.kind:8} {asset.license:6} {asset.name}")
        return 0
    match = next((a for a in search_assets(args.query.replace("_", " "), args.kind, 20) if a.id == args.query), None)
    if not match:
        print(f"asset {args.query!r} not found", file=sys.stderr)
        return 1
    record = download_asset(match)
    _print_json(install_asset(record) if args.install else record.to_dict())
    return 0


def cmd_apk(args: argparse.Namespace) -> int:
    from gamefactory.build import apk

    if args.action == "build":
        result = apk.build_apk("release" if args.release else "debug", title=args.title)
        _print_json({k: v for k, v in result.items() if k != "verification"})
        return 0 if result["success"] else 1
    if args.action == "info":
        _print_json(apk.apk_info(args.path))
        return 0
    _device(args).install(Path(args.path))
    print("installed")
    return 0


def cmd_qa(args: argparse.Namespace) -> int:
    from gamefactory.android.runtime import PhysicalADBDeviceProvider
    from gamefactory.ir.schema import load_ir
    from gamefactory.quality.gameplay.gameplay_qa_engine import AutonomousGameplayQAEngine

    engine = AutonomousGameplayQAEngine(
        runtime_provider=PhysicalADBDeviceProvider(device_id=args.serial),
        max_repair_attempts=args.max_repair_attempts,
        enable_repair=not args.no_repair,
        enable_llm=not args.no_llm,
    )
    result = engine.run_qa(game_ir=load_ir(), apk_path=str(args.apk or BUILD_DIR / "debug" / "game_debug.apk"), target_test_id=args.test_id)
    if result.get("overall_status") == "BLOCKED":
        print(f"BLOCKED: {result.get('reason')}")
        return 2
    for test in result.get("tests", []):
        print(f"{test.get('status'):8} {test.get('test_id')} [{test.get('category')}]")
    metrics = result.get("metrics", {})
    print(f"\nPassed {metrics.get('passed', 0)}/{metrics.get('total_tests', 0)}, repaired {metrics.get('repaired_failures', 0)}")
    return 0 if result.get("overall_status") == "PASS" else 1


def cmd_test(_: argparse.Namespace) -> int:
    from gamefactory.build.testing import run_all_tests

    result = run_all_tests(str(PROJECT_PATH))
    _print_json(result)
    return 0 if result["status"] == "PASS" else 1


def cmd_objects(args: argparse.Namespace) -> int:
    from gamefactory.content.worldgen.objects.library import generate_library

    out = Path(args.out)
    manifest = generate_library(out, seed=args.seed, species=args.species, variants=args.variants)
    print(f"wrote object library → {out}")
    for species, files in manifest.get("objects", {}).items():
        print(f"  {species}: {len(files)} variants")
    return 0


def cmd_world(args: argparse.Namespace) -> int:
    """Bake a heightfield world (erosion + rivers + biomes) and open a world-only Godot viewer."""
    import subprocess

    from gamefactory.content.worldgen.viewer import scaffold_world_viewer
    from gamefactory.core.config import GODOT_BIN

    out = Path(args.out)
    print(f"baking world preset={args.preset} seed={args.seed} → {out}")
    bake = scaffold_world_viewer(out, seed=args.seed, preset=args.preset, title=f"World ({args.preset})")
    stats = bake.get("stats", {})
    print(
        "stats:",
        f"h=[{stats.get('min_h')}..{stats.get('max_h')}]",
        f"rivers={stats.get('rivers')}",
        f"trees={stats.get('trees')}",
        f"grass={stats.get('grass')}",
        f"buildings={stats.get('buildings')}",
    )
    if args.no_run:
        return 0
    if not GODOT_BIN.exists():
        print(f"Godot not found at {GODOT_BIN}", file=sys.stderr)
        return 2
    # Import then launch with GL compatibility (stable on weak GPUs).
    subprocess.run([str(GODOT_BIN), "--headless", "--path", str(out), "--import"], check=False)
    print("launching Godot world viewer…")
    subprocess.Popen(
        [str(GODOT_BIN), "--path", str(out), "--rendering-method", "gl_compatibility"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gamefactory", description="Agentic Godot game factory for Android")
    commands = parser.add_subparsers(dest="command", required=True)

    generate = commands.add_parser("generate", help="Run the LangGraph factory: prompt to tested APK")
    generate.add_argument("--prompt")
    generate.add_argument("--thread", help="Checkpoint thread id (reuse to resume)")
    generate.add_argument("--resume", action="store_true", help="Resume the thread from its last checkpoint")
    generate.add_argument("--interactive", action="store_true", help="Ask design questions before building")
    generate.add_argument("--offline", action="store_true", help="Skip all LLM calls (template game)")
    generate.add_argument("--device", nargs="?", const="", metavar="SERIAL", help="Deploy and playtest on a connected phone")
    generate.add_argument("--no-android", action="store_true", help="Stop after validation; no APK")
    generate.add_argument("--release", action="store_true", help="Build a signed release APK")
    generate.add_argument("--max-repairs", type=int, default=3)
    generate.add_argument("--playtest-steps", type=int, default=12)
    generate.add_argument("--max-llm-calls", type=int, default=80)
    generate.add_argument("--depth", choices=("auto", "standard", "deep"), default="auto", help="auto detects quests, inventory, shops and similar systems")
    generate.set_defaults(func=cmd_generate)

    levels = commands.add_parser("levels", help="Inspect, generate and edit 2D puzzle level packs (levels.json)")
    levels.add_argument("action", choices=["list", "show", "validate", "new", "add", "remove", "move", "set"])
    levels.add_argument("index", nargs="?", type=int, help="level index (0-based)")
    levels.add_argument("assignments", nargs="*", help="for `set`: key=value pairs (dotted keys, JSON values); for `move`: up|down")
    levels.add_argument("--mode", help="auto (mixed), water_sort, bus_fill or save_me")
    levels.add_argument("--count", type=int, default=12, help="levels to generate for `new`")
    levels.add_argument("--seed", type=int, default=7)
    levels.add_argument("--copy", type=int, help="`add`: duplicate this level instead of generating")
    levels.add_argument("--replace", action="store_true", help="`new`: overwrite an existing levels.json")
    levels.add_argument("--project", help="project folder (default: workspace project)")
    levels.set_defaults(func=cmd_levels)

    commands.add_parser("graph", help="Print the factory graph as Mermaid").set_defaults(func=cmd_graph)

    serve = commands.add_parser("serve", help="Serve the durable Inngest workflow endpoint")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=cmd_serve)

    submit = commands.add_parser("submit", help="Queue a game on the Inngest workflow")
    submit.add_argument("--prompt", required=True)
    submit.add_argument("--device", nargs="?", const="", metavar="SERIAL")
    submit.add_argument("--no-android", action="store_true")
    submit.add_argument("--offline", action="store_true")
    submit.add_argument("--durable", action="store_true", help="Run through Inngest instead of a local worker")
    submit.add_argument("--server", default="http://127.0.0.1:8000")
    submit.set_defaults(func=cmd_submit)

    doctor = commands.add_parser("doctor", help="Check toolchain, LLM and devices")
    doctor.set_defaults(func=cmd_doctor)

    device = commands.add_parser("device", help="Control the connected Android phone")
    device.add_argument("action", choices=["info", "screenshot", "tap", "swipe", "key", "ui", "launch", "stop", "install", "logcat", "crashes", "perf"])
    device.add_argument("arguments", nargs="*")
    device.add_argument("--serial")
    device.set_defaults(func=cmd_device)

    assets = commands.add_parser("assets", help="Search and install CC0 assets")
    assets.add_argument("action", choices=["search", "get"])
    assets.add_argument("query", help="Search text, or an asset id for `get`")
    assets.add_argument("--kind", choices=["model", "texture", "hdri"])
    assets.add_argument("--limit", type=int, default=8)
    assets.add_argument("--install", action="store_true", help="Install into the workspace project")
    assets.set_defaults(func=cmd_assets)

    apk = commands.add_parser("apk", help="Build, inspect and install APKs")
    apk.add_argument("action", choices=["build", "info", "install"])
    apk.add_argument("path", nargs="?")
    apk.add_argument("--release", action="store_true")
    apk.add_argument("--title", default="Game")
    apk.add_argument("--serial")
    apk.set_defaults(func=cmd_apk)

    qa = commands.add_parser("qa", help="Deterministic gameplay QA with self-healing on a physical device")
    qa.add_argument("--serial")
    qa.add_argument("--apk")
    qa.add_argument("--test-id")
    qa.add_argument("--max-repair-attempts", type=int, default=3)
    qa.add_argument("--no-repair", action="store_true")
    qa.add_argument("--no-llm", action="store_true")
    qa.set_defaults(func=cmd_qa)

    commands.add_parser("test", help="Run the generated project's GDScript tests").set_defaults(func=cmd_test)

    world = commands.add_parser("world", help="Bake a real terrain world and open the Godot world viewer (no gameplay)")
    world.add_argument("--seed", type=int, default=2626)
    world.add_argument("--preset", choices=["heartland", "alpine", "tropical", "city", "town"], default="heartland")
    world.add_argument("--out", default="workspace/world_viewer")
    world.add_argument("--no-run", action="store_true", help="Bake/scaffold only; do not launch Godot")
    world.set_defaults(func=cmd_world)

    objects = commands.add_parser("objects", help="Generate procedural world-object recipes (trees/rocks/grass)")
    objects.add_argument("--seed", type=int, default=1000)
    objects.add_argument("--species", nargs="*", default=None, help="Subset of species (default: all)")
    objects.add_argument("--variants", type=int, default=4)
    objects.add_argument("--out", default="workspace/world_viewer/assets/objects")
    objects.set_defaults(func=cmd_objects)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    from gamefactory.android.device import DeviceError

    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except DeviceError as error:
        print(f"device error: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
