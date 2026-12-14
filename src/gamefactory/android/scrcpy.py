import asyncio
import random
import socket
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator, Optional

from gamefactory.core.config import TOOLS_DIR
from gamefactory.core.toolchain import find_adb

SCRCPY_VERSION = "3.1"
SERVER_JAR = TOOLS_DIR / "scrcpy" / f"scrcpy-server-v{SCRCPY_VERSION}.jar"
REMOTE_JAR = "/data/local/tmp/scrcpy-server.jar"
RELEASE_URL = f"https://github.com/Genymobile/scrcpy/releases/download/v{SCRCPY_VERSION}/scrcpy-server-v{SCRCPY_VERSION}"

DEVICE_NAME_BYTES = 64
FRAME_HEADER_BYTES = 12
CONFIG_FLAG = 1 << 63
KEY_FRAME_FLAG = 1 << 62
PTS_MASK = KEY_FRAME_FLAG - 1

ACTION_DOWN, ACTION_UP, ACTION_MOVE = 0, 1, 2
POINTER_ID_FINGER = 0xFFFFFFFFFFFFFFFE
MSG_INJECT_KEYCODE = 0
MSG_INJECT_TOUCH = 2
MSG_BACK_OR_SCREEN_ON = 4


class ScrcpyError(RuntimeError):
    pass


@dataclass
class VideoHeader:
    device_name: str
    codec: str
    width: int
    height: int


@dataclass
class Packet:
    pts: int
    config: bool
    key: bool
    data: bytes


def parse_video_header(name_block: bytes, codec_block: bytes) -> VideoHeader:
    codec_id, width, height = struct.unpack(">4sII", codec_block)
    return VideoHeader(name_block.split(b"\0", 1)[0].decode(errors="replace"), codec_id.decode(errors="replace"), width, height)


def parse_frame_header(header: bytes) -> tuple:
    pts_and_flags, size = struct.unpack(">QI", header)
    return pts_and_flags & PTS_MASK, bool(pts_and_flags & CONFIG_FLAG), bool(pts_and_flags & KEY_FRAME_FLAG), size


def encode_touch(action: int, x: int, y: int, width: int, height: int) -> bytes:
    pressure = 0 if action == ACTION_UP else 0xFFFF
    return struct.pack(">BBQiiHHHII", MSG_INJECT_TOUCH, action, POINTER_ID_FINGER, x, y, width, height, pressure, 0, 0)


def encode_key(action: int, keycode: int) -> bytes:
    return struct.pack(">BBIII", MSG_INJECT_KEYCODE, action, keycode, 0, 0)


def encode_back_or_screen_on(action: int = ACTION_DOWN) -> bytes:
    return struct.pack(">BB", MSG_BACK_OR_SCREEN_ON, action)


async def read_packet(reader: asyncio.StreamReader) -> Packet:
    pts, config, key, size = parse_frame_header(await reader.readexactly(FRAME_HEADER_BYTES))
    return Packet(pts, config, key, await reader.readexactly(size))


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def _adb(serial: str, *args: str) -> str:
    process = await asyncio.create_subprocess_exec(find_adb(), "-s", serial, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    output, _ = await process.communicate()
    if process.returncode != 0:
        raise ScrcpyError(f"adb {' '.join(args)} failed: {output.decode(errors='replace')[-300:]}")
    return output.decode(errors="replace")


class ScrcpySession:
    """Streams a device screen as H.264 packets and injects touch/key events, using the scrcpy server over an adb tunnel."""

    def __init__(self, serial: str, max_size: int = 1280, max_fps: int = 30, bit_rate: int = 6_000_000, jar: Path = SERVER_JAR):
        self.serial, self.max_size, self.max_fps, self.bit_rate, self.jar = serial, max_size, max_fps, bit_rate, jar
        self.header: Optional[VideoHeader] = None
        self._process: Optional[asyncio.subprocess.Process] = None
        self._port = 0
        self._video: Optional[asyncio.StreamReader] = None
        self._control: Optional[asyncio.StreamWriter] = None
        self._video_writer: Optional[asyncio.StreamWriter] = None

    async def start(self, timeout: float = 15.0) -> VideoHeader:
        if not self.jar.exists():
            raise ScrcpyError(f"scrcpy server missing at {self.jar}; run scripts/setup_toolchain.py")
        await _adb(self.serial, "push", str(self.jar), REMOTE_JAR)
        scid = random.randint(1, 0x7FFFFFFF)
        self._port = _free_port()
        await _adb(self.serial, "forward", f"tcp:{self._port}", f"localabstract:scrcpy_{scid:08x}")
        options = (
            f"scid={scid:08x} log_level=info video=true audio=false control=true tunnel_forward=true "
            f"max_size={self.max_size} max_fps={self.max_fps} video_bit_rate={self.bit_rate} video_codec=h264 "
            "send_dummy_byte=true send_device_meta=true send_frame_meta=true send_codec_meta=true cleanup=false"
        )
        self._process = await asyncio.create_subprocess_exec(
            find_adb(), "-s", self.serial, "shell", f"CLASSPATH={REMOTE_JAR} app_process / com.genymobile.scrcpy.Server {SCRCPY_VERSION} {options}",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            self.header = await asyncio.wait_for(self._connect(), timeout)
        except Exception:
            await self.stop()
            raise
        return self.header

    async def _connect(self) -> VideoHeader:
        while True:
            try:
                reader, writer = await asyncio.open_connection("127.0.0.1", self._port)
                await reader.readexactly(1)
                break
            except (ConnectionError, asyncio.IncompleteReadError):
                if self._process and self._process.returncode is not None:
                    raise ScrcpyError("scrcpy server exited before accepting a connection")
                await asyncio.sleep(0.25)
        self._video, self._video_writer = reader, writer
        _, self._control = await asyncio.open_connection("127.0.0.1", self._port)
        return parse_video_header(await reader.readexactly(DEVICE_NAME_BYTES), await reader.readexactly(12))

    async def packets(self) -> AsyncIterator[Packet]:
        assert self._video is not None, "session not started"
        try:
            while True:
                yield await read_packet(self._video)
        except (asyncio.IncompleteReadError, ConnectionError):
            return

    def touch(self, action: int, nx: float, ny: float) -> None:
        """Inject a touch at normalized (0..1) coordinates."""
        if self._control is None or self.header is None:
            return
        x = int(min(max(nx, 0.0), 1.0) * (self.header.width - 1))
        y = int(min(max(ny, 0.0), 1.0) * (self.header.height - 1))
        self._control.write(encode_touch(action, x, y, self.header.width, self.header.height))

    def key(self, keycode: int) -> None:
        if self._control is None:
            return
        self._control.write(encode_key(ACTION_DOWN, keycode) + encode_key(ACTION_UP, keycode))

    async def stop(self) -> None:
        for writer in (self._control, self._video_writer):
            if writer:
                writer.close()
        if self._process and self._process.returncode is None:
            self._process.kill()
        if self._port:
            try:
                await _adb(self.serial, "forward", "--remove", f"tcp:{self._port}")
            except ScrcpyError:
                pass
        self._control = self._video = self._video_writer = None
