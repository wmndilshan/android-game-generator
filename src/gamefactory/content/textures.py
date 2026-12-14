import random
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw, ImageFilter


def _hex(colour: str) -> Tuple[int, int, int]:
    colour = colour.lstrip("#")
    return int(colour[0:2], 16), int(colour[2:4], 16), int(colour[4:6], 16)


def _shade(rgb: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
    return tuple(max(0, min(255, int(c * factor))) for c in rgb)  # type: ignore[return-value]


def _tileable_noise(size: int, cells: int, seed: int) -> Image.Image:
    """Smooth noise that tiles seamlessly: a quadrant is mirrored into the four corners."""
    half = size // 2
    quadrant = Image.effect_noise((cells, cells), 70 + seed % 7).convert("L").resize((half, half), Image.Resampling.BICUBIC)
    quadrant = quadrant.filter(ImageFilter.GaussianBlur(half / (cells * 1.5)))
    tile = Image.new("L", (size, size))
    tile.paste(quadrant, (0, 0))
    tile.paste(quadrant.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (half, 0))
    tile.paste(quadrant.transpose(Image.Transpose.FLIP_TOP_BOTTOM), (0, half))
    tile.paste(quadrant.transpose(Image.Transpose.ROTATE_180), (half, half))
    return tile


def ground_texture(base_hex: str, seed: int = 1, size: int = 256, speckle: float = 0.5) -> Image.Image:
    """Tileable mottled ground with fine speckle, tinted from the palette colour."""
    base = _hex(base_hex)
    rng = random.Random(seed)
    dark, light = Image.new("RGB", (size, size), _shade(base, 0.72)), Image.new("RGB", (size, size), _shade(base, 1.18))
    image = Image.composite(light, dark, _tileable_noise(size, 5, seed))
    fine = Image.composite(Image.new("RGB", (size, size), _shade(base, 0.88)), Image.new("RGB", (size, size), _shade(base, 1.08)), _tileable_noise(size, 28, seed + 1))
    image = Image.blend(image, fine, 0.45)
    draw = ImageDraw.Draw(image)
    for _ in range(int(size * size * 0.012 * speckle)):
        x, y = rng.randrange(size), rng.randrange(size)
        draw.point((x, y), fill=_shade(base, rng.choice((0.6, 0.7, 1.3, 1.4))))
    return image


def asphalt_texture(seed: int = 2, size: int = 256) -> Image.Image:
    return ground_texture("#3a3d44", seed, size, speckle=1.6)


def write_textures(project_path: Path, ground_hex: str, accent_hex: str, seed: int) -> dict:
    folder = Path(project_path) / "assets" / "generated"
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, image in (("ground", ground_texture(ground_hex, seed)), ("asphalt", asphalt_texture(seed + 3)), ("accent", ground_texture(accent_hex, seed + 5))):
        image.save(folder / f"{name}.png")
        paths[name] = f"res://assets/generated/{name}.png"
    return paths
