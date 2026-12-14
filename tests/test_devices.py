import asyncio
import struct

import pytest
from fastapi.testclient import TestClient

from gamefactory.pipeline.mobile_agent import AgentStep, MobileAgent, to_action
from gamefactory.android import emulator, scrcpy
from gamefactory.android.scrcpy import (
    ACTION_DOWN,
    ACTION_UP,
    encode_back_or_screen_on,
    encode_key,
    encode_touch,
    parse_frame_header,
    parse_video_header,
    read_packet,
)
from gamefactory.server import runs
from gamefactory.core.events import store


def test_video_header_parsing():
    name = b"Pixel 7".ljust(64, b"\0")
    header = parse_video_header(name, struct.pack(">4sII", b"h264", 720, 1560))
    assert (header.device_name, header.codec, header.width, header.height) == ("Pixel 7", "h264", 720, 1560)


def test_frame_header_flags():
    config = struct.pack(">QI", (1 << 63) | 0, 31)
    key = struct.pack(">QI", (1 << 62) | 123456, 900)
    delta = struct.pack(">QI", 777, 15)
    assert parse_frame_header(config) == (0, True, False, 31)
    assert parse_frame_header(key) == (123456, False, True, 900)
    assert parse_frame_header(delta) == (777, False, False, 15)


def test_control_message_layout():
    touch = encode_touch(ACTION_DOWN, 100, 200, 720, 1560)
    assert len(touch) == 32 and touch[0] == 2 and touch[1] == 0
    assert struct.unpack(">ii", touch[10:18]) == (100, 200)
    assert struct.unpack(">HH", touch[18:22]) == (720, 1560)
    assert struct.unpack(">H", touch[22:24]) == (0xFFFF,)
    assert struct.unpack(">H", encode_touch(ACTION_UP, 1, 1, 10, 10)[22:24]) == (0,)
    assert len(encode_key(0, 4)) == 14 and encode_back_or_screen_on() == b"\x04\x00"


def test_read_packet_from_stream():
    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(struct.pack(">QI", (1 << 62) | 5, 3) + b"abc")
        return await read_packet(reader)

    packet = asyncio.run(run())
    assert (packet.key, packet.config, packet.data, packet.pts) == (True, False, b"abc", 5)


def test_session_touch_normalizes_and_clamps():
    class Writer:
        def __init__(self):
            self.data = b""

        def write(self, chunk):
            self.data += chunk

    session = scrcpy.ScrcpySession("serial")
    session.header = scrcpy.VideoHeader("d", "h264", 1000, 2000)
    session._control = Writer()
    session.touch(ACTION_DOWN, 0.5, 2.0)
    x, y = struct.unpack(">ii", session._control.data[10:18])
    assert (x, y) == (499, 1999)


def test_screenbridge_prefers_wifi_over_lte():
    from gamefactory.android.screenbridge import parse_wifi_addresses, same_lan

    output = """10.0.0.0/8 dev seth_lte0 proto kernel scope link src 10.154.4.101
192.168.1.0/24 dev wlan0 proto kernel scope link src 192.168.1.5
---
14: seth_lte0: <NOARP,UP,LOWER_UP>
    inet 10.154.4.101/8 scope global seth_lte0
28: wlan0: <BROADCAST,MULTICAST,UP,LOWER_UP>
    inet 192.168.1.5/24 brd 192.168.1.255 scope global wlan0
"""
    parsed = parse_wifi_addresses(output, ["192.168.1.4"])
    assert parsed["preferred"] == "192.168.1.5"
    assert same_lan("192.168.1.5", ["192.168.1.4"])
    assert not same_lan("10.154.4.101", ["192.168.1.4"])


def test_emulator_status_without_sdk(monkeypatch):
    monkeypatch.setattr(emulator, "emulator_binary", lambda: None)
    status = emulator.status()
    assert status["installed"] is False and "sdkmanager" in status["hint"]
    with pytest.raises(RuntimeError):
        emulator.start("any")


class FakePlanner:
    def __init__(self, steps):
        self.steps = list(steps)

    def invoke(self, messages):
        return self.steps.pop(0)


class FakeModel:
    def __init__(self, steps):
        self.steps = steps

    def with_structured_output(self, schema):
        return FakePlanner(self.steps)


class FakeDevice:
    def __init__(self):
        self.actions = []

    def screenshot_scaled(self, max_side=1024):
        return b"\xff\xd8jpeg", 2.0

    def current_app(self):
        return "com.example.game", ".Main"

    def ui_elements(self):
        return []

    def tap(self, x, y):
        self.actions.append(("tap", x, y))

    def wait(self, seconds):
        self.actions.append(("wait", seconds))


def test_mobile_agent_scales_coordinates_and_stops_when_finished(tmp_path, monkeypatch):
    monkeypatch.setattr("gamefactory.agents.mobile_agent.time.sleep", lambda s: None)
    steps = [
        AgentStep(reflection="", plan="p", sub_goal="start", thought="t", action="tap", x=100, y=50, issue="HUD overlaps joystick"),
        AgentStep(reflection="started", plan="p", sub_goal="done", thought="t", action="none", status="finished", answer="works"),
    ]
    device = FakeDevice()
    records = MobileAgent(device, FakeModel(steps), max_steps=5, shots_dir=tmp_path).run("play the game")
    assert device.actions == [("tap", 200, 100)]
    assert [r.status for r in records] == ["continue", "finished"]
    assert records[0].issue == "HUD overlaps joystick" and records[1].answer == "works"
    assert len(list(tmp_path.glob("*.jpg"))) == 2


def test_to_action_mapping():
    step = AgentStep(reflection="", plan="", sub_goal="", thought="", action="swipe", x=1, y=2, x2=3, y2=4)
    assert to_action(step, 2.0).parameters == {"start": (2, 4), "end": (6, 8), "duration_ms": 500}
    assert to_action(AgentStep(reflection="", plan="", sub_goal="", thought="", action="none"), 1.0) is None


@pytest.fixture
def client(monkeypatch):
    from gamefactory.server import devices
    from gamefactory.server.app import create_app

    class Device:
        serial = "ABC"

        def describe(self):
            return {"serial": "ABC", "model": "Test", "android": "14", "width": 720, "height": 1600, "emulator": False}

        def screenshot(self):
            return b"\x89PNGdata"

        calls = []

        def wake(self):
            self.calls.append("wake")

        def install(self, apk):
            self.calls.append(f"install:{apk.name}")

        def launch(self, package):
            self.calls.append(f"launch:{package}")

    monkeypatch.setattr(devices, "apk_info", lambda path: {"package": "com.gamefactory.g"})
    monkeypatch.setattr(devices, "device_states", lambda: {"ABC": "device", "XYZ": "unauthorized"})
    monkeypatch.setattr(devices, "AndroidDevice", lambda serial, allow_emulator=False: Device())
    test_client = TestClient(create_app())
    test_client.device_calls = Device.calls
    return test_client


def test_device_listing_includes_unauthorized(client):
    devices = client.get("/api/devices").json()
    assert devices[0]["model"] == "Test" and devices[1] == {"serial": "XYZ", "state": "unauthorized", "emulator": False}
    assert client.get("/api/devices/ABC/screenshot").content.startswith(b"\x89PNG")


def test_install_requires_an_apk(client):
    store().create_project("noapk", "p", {})
    assert client.post("/api/devices/ABC/install", json={"project_id": "noapk"}).status_code == 404
    dist = runs.project_dir("noapk") / "dist"
    dist.mkdir(parents=True)
    (dist / "g.apk").write_bytes(b"apk")
    response = client.post("/api/devices/ABC/install", json={"project_id": "noapk"})
    assert response.status_code == 200 and response.json()["package"] == "com.gamefactory.g"
    assert client.device_calls == ["wake", "install:g.apk", "launch:com.gamefactory.g"]
    assert any(e["type"] == "build.progress" for e in store().events_since("noapk"))
