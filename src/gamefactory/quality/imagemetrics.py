import colorsys
import math
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageFilter

ANALYSIS_SIZE = (320, 180)


def _percentile(histogram: List[int], fraction: float) -> float:
    total, running = sum(histogram), 0
    for value, count in enumerate(histogram):
        running += count
        if running >= total * fraction:
            return value / 255.0
    return 1.0


def measure(path: Path) -> Dict[str, Any]:
    """Objective numbers describing how a frame looks; the art loop turns these into findings."""
    image = Image.open(path).convert("RGB")
    small = image.resize(ANALYSIS_SIZE if image.width >= image.height else ANALYSIS_SIZE[::-1])
    gray = small.convert("L")
    histogram = gray.histogram()
    pixels = gray.width * gray.height
    mean_luma = sum(value * count for value, count in enumerate(histogram)) / (pixels * 255.0)
    p5, p95 = _percentile(histogram, 0.05), _percentile(histogram, 0.95)

    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_histogram = edges.histogram()
    edge_density = sum(edge_histogram[24:]) / pixels
    flat_ratio = sum(edge_histogram[:6]) / pixels

    rgb = list(small.getdata())
    rg = [abs(r - g) for r, g, _ in rgb]
    yb = [abs(0.5 * (r + g) - b) for r, g, b in rgb]
    colorfulness = math.sqrt(_std(rg) ** 2 + _std(yb) ** 2) + 0.3 * math.sqrt(_mean(rg) ** 2 + _mean(yb) ** 2)
    saturation = _mean([colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[1] for r, g, b in rgb[:: max(1, len(rgb) // 4000)]])

    third = gray.height // 3
    top = _luma_mean(gray.crop((0, 0, gray.width, third)))
    bottom = _luma_mean(gray.crop((0, 2 * third, gray.width, gray.height)))
    palette = [f"#{r:02x}{g:02x}{b:02x}" for (r, g, b), _ in _dominant(small)]
    return {
        "mean_luma": round(mean_luma, 3),
        "p5": round(p5, 3),
        "p95": round(p95, 3),
        "contrast": round(p95 - p5, 3),
        "clipped_high": round(sum(histogram[246:]) / pixels, 3),
        "clipped_low": round(sum(histogram[:10]) / pixels, 3),
        "edge_density": round(edge_density, 3),
        "flat_ratio": round(flat_ratio, 3),
        "colorfulness": round(colorfulness, 1),
        "saturation": round(saturation, 3),
        "sky_vs_ground": round(top - bottom, 3),
        "palette": palette,
    }


def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: List[float]) -> float:
    mean = _mean(values)
    return math.sqrt(_mean([(v - mean) ** 2 for v in values]))


def _luma_mean(gray: Image.Image) -> float:
    histogram = gray.histogram()
    return sum(value * count for value, count in enumerate(histogram)) / (max(sum(histogram), 1) * 255.0)


def _dominant(image: Image.Image, count: int = 5) -> List[tuple]:
    reduced = image.quantize(colors=count, method=Image.Quantize.MEDIANCUT).convert("RGB")
    colours = sorted(reduced.getcolors(maxcolors=count * 4) or [], reverse=True)
    return [(colour, n) for n, colour in colours][:count]


def measure_all(directory: Path) -> Dict[str, Dict[str, Any]]:
    return {path.stem: measure(path) for path in sorted(Path(directory).glob("*.png"))}


def summarise(per_shot: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    """Average the shots so rounds can be compared with one set of numbers."""
    keys = ("mean_luma", "contrast", "clipped_high", "clipped_low", "edge_density", "flat_ratio", "colorfulness", "saturation", "sky_vs_ground")
    return {key: round(_mean([m[key] for m in per_shot.values()]), 3) for key in keys} if per_shot else {}
