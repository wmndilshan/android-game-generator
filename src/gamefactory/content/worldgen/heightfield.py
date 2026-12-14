"""Heightfield synthesis: FBM + ridged mountains + warp + ridge/valley shaping.

Owned rewrite of staged terrain-research ideas (not a port of reference code).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from gamefactory.content.worldgen.noise import NoiseField, _lerp


@dataclass
class HeightfieldSpec:
    size_x: float = 200.0
    size_z: float = 200.0
    res_x: int = 128
    res_z: int = 128
    seed: int = 42
    min_height: float = 0.0
    max_height: float = 28.0
    mountain_density: float = 0.55
    roughness: float = 0.52
    octaves: int = 5
    warp_strength: float = 0.55
    ridge_sharpness: float = 0.45
    valley_depth: float = 0.4
    ridge_network_strength: float = 0.35


# Analytic raw bounds for stable normalization (parameter effects survive).
RAW_FLOOR = -0.21
RAW_CEIL = 1.15
TERRAIN_FEATURES = 3.5


def generate_heightmap(spec: HeightfieldSpec) -> List[float]:
    """Return row-major heights, length (res_z+1)*(res_x+1), in world meters."""
    noise = NoiseField(spec.seed)
    w = spec.res_x + 1
    h = spec.res_z + 1
    half_x = spec.size_x * 0.5
    half_z = spec.size_z * 0.5
    freq = TERRAIN_FEATURES / max(spec.size_x, spec.size_z)
    raw: List[float] = [0.0] * (w * h)

    for iz in range(h):
        z = -half_z + (iz / spec.res_z) * spec.size_z
        for ix in range(w):
            x = -half_x + (ix / spec.res_x) * spec.size_x
            cx, cz = noise.warp2(x * freq, z * freq, spec.warp_strength)
            base = noise.fbm2(cx, cz, octaves=spec.octaves, gain=spec.roughness)
            mountain = noise.ridged2(cx, cz, octaves=spec.octaves) * 2.0 - 0.6
            value = _lerp(base * 0.5 + 0.1, mountain, spec.mountain_density)
            if spec.ridge_network_strength > 0.0 and spec.mountain_density > 0.0:
                secondary = noise.ridged2(cx * 2.7, cz * 2.7, octaves=max(2, spec.octaves - 1)) * 2.0 - 0.6
                value += max(0.0, secondary) * spec.ridge_network_strength * 0.4 * spec.mountain_density
            if spec.ridge_sharpness > 0.0:
                # Redistribute shoulders downward so crests read sharper.
                mm = max(0.0, min(1.0, (value - RAW_FLOOR) / (RAW_CEIL - RAW_FLOOR)))
                shaped = mm ** (1.0 + 2.0 * spec.ridge_sharpness)
                value = RAW_FLOOR + shaped * (RAW_CEIL - RAW_FLOOR)
            raw[iz * w + ix] = value

    if spec.valley_depth > 0.0:
        _apply_valley_deepening(raw, spec.valley_depth)

    span = RAW_CEIL - RAW_FLOOR
    out: List[float] = [0.0] * len(raw)
    for i, value in enumerate(raw):
        t = (value - RAW_FLOOR) / span
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        out[i] = spec.min_height + t * (spec.max_height - spec.min_height)
    return out


def _apply_valley_deepening(raw: List[float], strength: float) -> None:
    lo = min(raw)
    hi = max(raw)
    span = max(hi - lo, 1e-6)
    cut = lo + span * 0.35
    for i, value in enumerate(raw):
        if value >= cut:
            continue
        t = (cut - value) / max(cut - lo, 1e-6)
        raw[i] = value - t * t * strength * span * 0.35


def sample_height(heights: List[float], res_x: int, res_z: int, size_x: float, size_z: float, x: float, z: float) -> float:
    """Bilinear sample of the heightfield in world XZ."""
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    u = (x + half_x) / size_x * res_x
    v = (z + half_z) / size_z * res_z
    u = max(0.0, min(float(res_x), u))
    v = max(0.0, min(float(res_z), v))
    ix = int(u)
    iz = int(v)
    fx = u - ix
    fz = v - iz
    ix1 = min(ix + 1, res_x)
    iz1 = min(iz + 1, res_z)
    h00 = heights[iz * w + ix]
    h10 = heights[iz * w + ix1]
    h01 = heights[iz1 * w + ix]
    h11 = heights[iz1 * w + ix1]
    return _lerp(_lerp(h00, h10, fx), _lerp(h01, h11, fx), fz)


def compute_slopes(heights: List[float], res_x: int, res_z: int, size_x: float, size_z: float) -> List[float]:
    """Per-vertex slope in degrees."""
    import math

    w = res_x + 1
    h = res_z + 1
    dx = size_x / res_x
    dz = size_z / res_z
    slopes = [0.0] * (w * h)
    for iz in range(h):
        for ix in range(w):
            i = iz * w + ix
            hx0 = heights[iz * w + max(ix - 1, 0)]
            hx1 = heights[iz * w + min(ix + 1, res_x)]
            hz0 = heights[max(iz - 1, 0) * w + ix]
            hz1 = heights[min(iz + 1, res_z) * w + ix]
            gx = (hx1 - hx0) / (dx * (2.0 if 0 < ix < res_x else 1.0))
            gz = (hz1 - hz0) / (dz * (2.0 if 0 < iz < res_z else 1.0))
            slopes[i] = math.degrees(math.atan(math.sqrt(gx * gx + gz * gz)))
    return slopes


def flatten_pads(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    pads: List[tuple],
    *,
    radius: float = 9.0,
) -> List[float]:
    """Flatten circular pads so buildings sit on level ground (soft falloff)."""
    if not pads:
        return heights
    out = list(heights)
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    for px, pz, target_y in pads:
        r2 = radius * radius
        for iz in range(res_z + 1):
            z = -half_z + (iz / res_z) * size_z
            dz = z - pz
            if dz * dz > r2:
                continue
            for ix in range(res_x + 1):
                x = -half_x + (ix / res_x) * size_x
                dx = x - px
                d2 = dx * dx + dz * dz
                if d2 > r2:
                    continue
                t = 1.0 - (d2 / r2) ** 0.5
                blend = t * t * (3.0 - 2.0 * t)
                i = iz * w + ix
                out[i] = out[i] * (1.0 - blend) + target_y * blend
    return out
