"""Biome weight masks + vertex colours from height/slope (with boundary breakup).

Owned rewrite of staged terrain-research mask ideas.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from gamefactory.content.worldgen.heightfield import compute_slopes
from gamefactory.content.worldgen.noise import NoiseField

# sRGB-ish palette for heartland / tropical outdoor worlds.
PALETTES = {
    "temperate": {
        "sand": (0.76, 0.70, 0.50),
        "grass": (0.30, 0.48, 0.20),
        "rock": (0.54, 0.51, 0.47),
        "snow": (0.93, 0.95, 0.96),
        "mud": (0.42, 0.33, 0.22),
    },
    "tropical": {
        "sand": (0.82, 0.74, 0.52),
        "grass": (0.22, 0.48, 0.24),
        "rock": (0.50, 0.46, 0.40),
        "snow": (0.93, 0.95, 0.96),
        "mud": (0.40, 0.32, 0.20),
    },
    "alpine": {
        "sand": (0.70, 0.68, 0.58),
        "grass": (0.28, 0.42, 0.28),
        "rock": (0.55, 0.55, 0.58),
        "snow": (0.93, 0.95, 0.97),
        "mud": (0.45, 0.40, 0.35),
    },
}


def compute_biome_masks(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    *,
    water_level: float,
    biome: str = "temperate",
    seed: int = 1,
    breakup: float = 0.65,
    snow_line_ratio: float = 0.78,
) -> Tuple[List[Dict[str, float]], List[Tuple[float, float, float]]]:
    slopes = compute_slopes(heights, res_x, res_z, size_x, size_z)
    noise = NoiseField(seed ^ 0xB10BE)
    lo = min(heights)
    hi = max(heights)
    span = max(hi - lo, 1e-6)
    snow_line = lo + span * snow_line_ratio
    beach = 2.5
    palette = PALETTES.get(biome, PALETTES["temperate"])
    weights: List[Dict[str, float]] = []
    colors: List[Tuple[float, float, float]] = []
    w = res_x + 1
    for iz in range(res_z + 1):
        for ix in range(res_x + 1):
            i = iz * w + ix
            h = heights[i]
            slope = slopes[i]
            if breakup > 0.0:
                nx = ix / max(res_x, 1)
                nz = iz / max(res_z, 1)
                n1 = noise.fbm2(nx * 6.0, nz * 6.0, octaves=2, gain=0.55)
                n2 = noise.fbm2(nx * 18.0 + 3.0, nz * 18.0 - 2.0, octaves=2, gain=0.55)
                h = h + n1 * breakup * span * 0.08
                slope = max(0.0, slope + n2 * breakup * 16.0)

            sand = _soft_band(h, water_level, beach) * _slope_gate(slope, 0.0, 28.0)
            mud = _soft_band(h, water_level + 1.2, 3.5) * (1.0 - sand) * 0.55
            rock = _smoothstep(28.0, 42.0, slope)
            if h > lo + span * 0.72:
                rock = max(rock, _smoothstep(lo + span * 0.72, hi, h) * 0.65)
            snow = 0.0
            if biome == "alpine":
                snow = _smoothstep(snow_line - span * 0.05, snow_line + span * 0.08, h) * (1.0 - rock * 0.3)
            grass = max(0.0, 1.0 - sand - mud - rock - snow)
            total = sand + mud + grass + rock + snow
            if total <= 1e-6:
                grass, total = 1.0, 1.0
            mask = {
                "sand": sand / total,
                "mud": mud / total,
                "grass": grass / total,
                "rock": rock / total,
                "snow": snow / total,
            }
            weights.append(mask)
            r = g = b = 0.0
            for key, weight in mask.items():
                cr, cg, cb = palette[key]
                r += cr * weight
                g += cg * weight
                b += cb * weight
            colors.append((r, g, b))
    return weights, colors


def _soft_band(h: float, centre: float, half: float) -> float:
    d = abs(h - centre)
    if d >= half * 1.6:
        return 0.0
    if d <= half:
        return 1.0
    return 1.0 - (d - half) / (half * 0.6)


def _slope_gate(slope: float, lo: float, hi: float) -> float:
    if slope <= lo:
        return 1.0
    if slope >= hi:
        return 0.0
    return 1.0 - (slope - lo) / (hi - lo)


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 <= edge0:
        return 0.0 if x < edge0 else 1.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)
