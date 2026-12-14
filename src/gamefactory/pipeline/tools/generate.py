import math
import random
import struct
import wave
from pathlib import Path
from typing import Callable, Dict, List, Tuple

from langchain_core.tools import BaseTool, tool
from PIL import Image, ImageFilter

from gamefactory.content.audio import SAMPLE_RATE
from gamefactory.core.config import PROJECT_PATH


def _tone(freq: float, seconds: float, volume: float = 0.5, decay: float = 4.0, wave_shape: str = "square") -> List[float]:
    samples = []
    for i in range(int(SAMPLE_RATE * seconds)):
        t = i / SAMPLE_RATE
        phase = (freq * t) % 1.0
        value = (1.0 if phase < 0.5 else -1.0) if wave_shape == "square" else math.sin(2 * math.pi * freq * t)
        samples.append(volume * value * math.exp(-decay * t / seconds))
    return samples


def _sweep(start: float, end: float, seconds: float, volume: float = 0.5) -> List[float]:
    samples, phase = [], 0.0
    total = int(SAMPLE_RATE * seconds)
    for i in range(total):
        freq = start + (end - start) * i / total
        phase += freq / SAMPLE_RATE
        samples.append(volume * math.sin(2 * math.pi * phase) * (1 - i / total))
    return samples


def _noise(seconds: float, volume: float = 0.5, decay: float = 5.0) -> List[float]:
    rng = random.Random(7)
    return [volume * rng.uniform(-1, 1) * math.exp(-decay * i / (SAMPLE_RATE * seconds)) for i in range(int(SAMPLE_RATE * seconds))]


SFX: Dict[str, Callable[[], List[float]]] = {
    "shoot": lambda: _sweep(900, 180, 0.18, 0.5),
    "hit": lambda: [a + b for a, b in zip(_noise(0.12, 0.5, 8), _tone(140, 0.12, 0.5, 8, "sine"))],
    "coin": lambda: _tone(988, 0.07, 0.4, 1.5) + _tone(1319, 0.18, 0.4, 4),
    "jump": lambda: _sweep(280, 640, 0.2, 0.45),
    "explosion": lambda: _noise(0.6, 0.7, 4),
    "ui": lambda: _tone(660, 0.06, 0.3, 3, "sine"),
    "death": lambda: _sweep(500, 60, 0.5, 0.5),
    "pickup": lambda: _sweep(400, 1000, 0.15, 0.4),
}


def write_wav(samples: List[float], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in samples))
    return path


def synth_texture(kind: str, base: Tuple[int, int, int], size: int = 256, seed: int = 3) -> Image.Image:
    rng = random.Random(seed)
    noise = Image.effect_noise((size, size), 64).convert("L")
    if kind == "bricks":
        image = Image.new("RGB", (size, size), base)
        for row in range(0, size, 32):
            for col in range(-(row // 32 % 2) * 32, size, 64):
                shade = rng.randint(-25, 25)
                color = tuple(max(0, min(255, c + shade)) for c in base)
                image.paste(color, (col + 2, row + 2, col + 62, row + 30))
        return image
    tint = Image.new("RGB", (size, size), base)
    detail = Image.merge("RGB", (noise, noise, noise)).filter(ImageFilter.GaussianBlur(1 if kind == "rock" else 2))
    return Image.blend(tint, detail, 0.35)


def make_generate_tools(project: Path = PROJECT_PATH) -> List[BaseTool]:
    @tool
    def generate_sfx(kind: str, name: str = "") -> str:
        """Synthesize a short sound effect as a WAV in the project (kinds: shoot, hit, coin, jump, explosion, ui, death, pickup). Returns the res:// path to load with AudioStreamPlayer."""
        if kind not in SFX:
            return f"Unknown kind {kind!r}; choose one of {sorted(SFX)}."
        target = write_wav(SFX[kind](), project / "audio" / "sfx" / f"{name or kind}.wav")
        return f"res://{target.relative_to(project).as_posix()}"

    @tool
    def generate_texture(kind: str, name: str, r: int = 90, g: int = 120, b: int = 70) -> str:
        """Generate a seamless-looking tileable texture PNG (kinds: grass, rock, dirt, bricks, metal) tinted with an RGB colour. Returns the res:// path."""
        image = synth_texture(kind, (r, g, b))
        target = project / "assets" / "generated" / f"{name}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target)
        return f"res://{target.relative_to(project).as_posix()}"

    return [generate_sfx, generate_texture]
