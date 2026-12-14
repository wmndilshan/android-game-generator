import asyncio
import io
import json
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel

from gamefactory.android import emulator
from gamefactory.android.device import AndroidDevice, DeviceError, device_states
from gamefactory.android.screenbridge import connect_wireless, is_wireless_serial, switch_usb_to_wifi
from gamefactory.android.scrcpy import ACTION_DOWN, ACTION_MOVE, ACTION_UP, ScrcpyError, ScrcpySession
from gamefactory.api import runs
from gamefactory.core.events import emit
from gamefactory.build.apk import apk_info

router = APIRouter(prefix="/api")

KEYCODES = {"BACK": 4, "HOME": 3, "APP_SWITCH": 187, "POWER": 26}
TOUCH_ACTIONS = {"down": ACTION_DOWN, "move": ACTION_MOVE, "up": ACTION_UP}
FLAG_CONFIG, FLAG_KEY, FLAG_JPEG = 1, 2, 0x80
FALLBACK_FPS = 6


class InstallRequest(BaseModel):
    project_id: str
    launch: bool = True


class RecordRequest(BaseModel):
    project_id: str
    seconds: int = 15


class AgentRequest(BaseModel):
    goal: str
    project_id: Optional[str] = None
    max_steps: int = 12


class EmulatorRequest(BaseModel):
    avd: str


class WifiRequest(BaseModel):
    serial: Optional[str] = None
    host: Optional[str] = None
    port: int = 5555


def _device(serial: str) -> AndroidDevice:
    try:
        return AndroidDevice(serial, allow_emulator=True)
    except DeviceError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/devices")
def list_devices() -> List[Dict[str, Any]]:
    devices = []
    for serial, state in device_states().items():
        entry: Dict[str, Any] = {
            "serial": serial,
            "state": state,
            "emulator": serial.startswith("emulator-"),
            "transport": "wifi" if is_wireless_serial(serial) else "usb",
        }
        if state == "device":
            try:
                entry.update(AndroidDevice(serial, allow_emulator=True).describe())
            except Exception:
                pass
        devices.append(entry)
    return devices


@router.get("/emulators")
def emulators() -> Dict[str, Any]:
    return emulator.status()


@router.post("/emulators/start")
def start_emulator(body: EmulatorRequest) -> Dict[str, str]:
    try:
        return {"serial": emulator.start(body.avd)}
    except (RuntimeError, TimeoutError) as error:
        raise HTTPException(409, str(error)) from error


@router.post("/devices/wifi")
def wifi_connect(body: WifiRequest) -> Dict[str, Any]:
    """Switch a USB phone to Wi-Fi ADB, or connect to an address that is already listening."""
    try:
        if body.host:
            return connect_wireless(body.host, body.port)
        return switch_usb_to_wifi(body.serial, body.port)
    except DeviceError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/devices/{serial}/screenshot")
def screenshot(serial: str) -> Response:
    return Response(_device(serial).screenshot(), media_type="image/png")


@router.post("/devices/{serial}/install")
def install_and_run(serial: str, body: InstallRequest) -> Dict[str, Any]:
    apks = sorted((runs.project_dir(body.project_id) / "dist").glob("*.apk"), key=lambda p: p.stat().st_mtime)
    if not apks:
        raise HTTPException(404, "this project has no APK yet")
    device = _device(serial)
    info = apk_info(str(apks[-1]))
    try:
        device.wake()
        device.install(apks[-1])
        if body.launch and info.get("package"):
            device.launch(info["package"])
    except DeviceError as error:
        raise HTTPException(409, str(error)) from error
    emit("build.progress", {"stage": "installed", "serial": serial, "package": info.get("package")}, project_id=body.project_id)
    return {"package": info.get("package"), "apk": apks[-1].name}


@router.post("/devices/{serial}/record")
async def record(serial: str, body: RecordRequest) -> Dict[str, str]:
    device = _device(serial)
    name = f"clip_{int(time.time())}.mp4"
    target = runs.project_dir(body.project_id) / "build" / "recordings" / name
    try:
        target = await asyncio.to_thread(device.record, min(max(body.seconds, 3), 120), target)
    except DeviceError as error:
        raise HTTPException(409, str(error)) from error
    emit("screenshot", {"name": target.name, "kind": "recordings"}, project_id=body.project_id)
    return {"name": target.name}


@router.post("/devices/{serial}/agent")
async def run_agent(serial: str, body: AgentRequest) -> Dict[str, Any]:
    """Ask a vision agent to operate the phone toward a goal (mobile-use style loop)."""
    from gamefactory.pipeline.llm import get_chat_model, llm_available
    from gamefactory.pipeline.mobile_agent import MobileAgent
    from gamefactory.core.events import bind_project

    if not llm_available():
        raise HTTPException(409, "no LLM configured")
    device = _device(serial)

    def work() -> List[Dict[str, Any]]:
        if body.project_id:
            bind_project(body.project_id)
        agent = MobileAgent(device, get_chat_model("code"), max_steps=min(body.max_steps, 30), shots_dir=runs.project_dir(body.project_id or "adhoc") / "build" / "screenshots")
        return [vars(r) for r in agent.run(body.goal)]

    return {"steps": await asyncio.to_thread(work)}


def _jpeg(png: bytes, quality: int = 60) -> bytes:
    buffer = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


async def _stream_scrcpy(websocket: WebSocket, session: ScrcpySession) -> None:
    async def pump() -> None:
        async for packet in session.packets():
            flags = (FLAG_CONFIG if packet.config else 0) | (FLAG_KEY if packet.key else 0)
            await websocket.send_bytes(bytes([flags]) + packet.data)

    async def controls() -> None:
        while True:
            message = json.loads(await websocket.receive_text())
            if message.get("t") == "touch":
                session.touch(TOUCH_ACTIONS[message["a"]], float(message["x"]), float(message["y"]))
            elif message.get("t") == "key":
                session.key(KEYCODES.get(message["code"], 0))

    tasks = [asyncio.create_task(pump()), asyncio.create_task(controls())]
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    for task in done:
        task.result()


async def _stream_screencap(websocket: WebSocket, device: AndroidDevice) -> None:
    """Fallback transport: JPEG frames from adb screencap; touches become adb taps and swipes."""
    gesture: Dict[str, Any] = {}

    async def pump() -> None:
        while True:
            started = time.time()
            png = await asyncio.to_thread(device.screenshot)
            await websocket.send_bytes(bytes([FLAG_JPEG]) + await asyncio.to_thread(_jpeg, png))
            await asyncio.sleep(max(0.0, 1 / FALLBACK_FPS - (time.time() - started)))

    async def controls() -> None:
        width, height = device.window_size()
        while True:
            message = json.loads(await websocket.receive_text())
            if message.get("t") == "key":
                await asyncio.to_thread(device.key, message["code"])
            elif message.get("t") == "touch":
                point = (int(float(message["x"]) * width), int(float(message["y"]) * height))
                if message["a"] == "down":
                    gesture.update(start=point, at=time.time())
                elif message["a"] == "up" and gesture:
                    start = gesture.pop("start")
                    moved = abs(point[0] - start[0]) + abs(point[1] - start[1]) > 20
                    if moved:
                        await asyncio.to_thread(device.swipe, *start, *point, int((time.time() - gesture.pop("at", time.time())) * 1000) + 100)
                    else:
                        await asyncio.to_thread(device.tap, *point)

    tasks = [asyncio.create_task(pump()), asyncio.create_task(controls())]
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    for task in done:
        task.result()


@router.websocket("/devices/{serial}/stream")
async def stream(websocket: WebSocket, serial: str, transport: str = "auto") -> None:
    await websocket.accept()
    try:
        device = AndroidDevice(serial, allow_emulator=True)
    except DeviceError as error:
        await websocket.send_text(json.dumps({"type": "error", "message": str(error)}))
        await websocket.close()
        return

    session: Optional[ScrcpySession] = None
    try:
        if transport != "jpeg":
            try:
                session = ScrcpySession(serial)
                header = await session.start()
                await websocket.send_text(json.dumps({"type": "hello", "transport": "scrcpy", "name": header.device_name, "width": header.width, "height": header.height}))
                await _stream_scrcpy(websocket, session)
                return
            except (ScrcpyError, OSError, asyncio.TimeoutError) as error:
                await websocket.send_text(json.dumps({"type": "notice", "message": f"scrcpy unavailable ({error}); using screenshot stream"}))
                if session:
                    await session.stop()
                    session = None
        width, height = device.window_size()
        await websocket.send_text(json.dumps({"type": "hello", "transport": "jpeg", "name": device.model, "width": width, "height": height}))
        await _stream_screencap(websocket, device)
    except WebSocketDisconnect:
        pass
    finally:
        if session:
            await session.stop()

