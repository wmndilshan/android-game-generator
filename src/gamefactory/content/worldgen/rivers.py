"""Gradient-descent river routing with gaussian valley carving.

Owned rewrite of staged terrain-research river stage ideas.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from gamefactory.content.worldgen.rng import SeededRNG


Point = Tuple[float, float]


def carve_rivers(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    rng: SeededRNG,
    *,
    river_count: int = 2,
    river_width: float = 8.0,
    river_depth: float = 2.4,
    max_steps: int = 0,
    pit_patience: int = 8,
) -> Tuple[List[float], List[Dict]]:
    out = list(heights)
    if river_count <= 0:
        return out, []
    w = res_x + 1
    candidates = _source_candidates(out, res_x, res_z)
    if not candidates:
        return out, []
    steps = max_steps or (res_x + res_z) * 3
    rivers: List[Dict] = []
    for _ in range(river_count):
        start = candidates[rng.int(0, len(candidates) - 1)]
        pts = _route_descent(out, res_x, res_z, size_x, size_z, start, steps, pit_patience)
        if len(pts) < 2:
            continue
        pts = _smooth_polyline(pts, passes=2)
        beds, level = _carve_valley(out, res_x, res_z, size_x, size_z, pts, river_depth, river_width)
        rivers.append(
            {
                "points": [{"x": p[0], "z": p[1]} for p in pts],
                "width": river_width,
                "depth": river_depth,
                "level": level,
                "beds": beds,
            }
        )
    return out, rivers


def _source_candidates(heights: List[float], res_x: int, res_z: int) -> List[int]:
    w = res_x + 1
    vals = sorted(heights)
    cutoff = vals[int(len(vals) * 0.72)]
    out: List[int] = []
    margin = max(2, res_x // 16)
    for iz in range(margin, res_z + 1 - margin):
        for ix in range(margin, res_x + 1 - margin):
            i = iz * w + ix
            if heights[i] >= cutoff:
                out.append(i)
    return out or list(range(len(heights)))


def _index_to_world(ix: int, iz: int, res_x: int, res_z: int, size_x: float, size_z: float) -> Point:
    x = -size_x * 0.5 + (ix / res_x) * size_x
    z = -size_z * 0.5 + (iz / res_z) * size_z
    return x, z


def _route_descent(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    start: int,
    max_steps: int,
    pit_patience: int,
) -> List[Point]:
    w = res_x + 1
    iz = start // w
    ix = start % w
    pts: List[Point] = [_index_to_world(ix, iz, res_x, res_z, size_x, size_z)]
    last_dx, last_dz = 0, 0
    stuck = 0
    for _ in range(max_steps):
        if ix <= 0 or iz <= 0 or ix >= res_x or iz >= res_z:
            break
        best = None
        best_score = heights[iz * w + ix]
        for dz in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dz == 0:
                    continue
                nx, nz = ix + dx, iz + dz
                if nx < 0 or nz < 0 or nx > res_x or nz > res_z:
                    continue
                score = heights[nz * w + nx]
                if dx == last_dx and dz == last_dz:
                    score -= 0.05  # slight direction continuity
                if score < best_score:
                    best_score = score
                    best = (nx, nz, dx, dz)
        if best is None:
            stuck += 1
        else:
            nx, nz, dx, dz = best
            if heights[nz * w + nx] >= heights[iz * w + ix] - 1e-5:
                stuck += 1
            else:
                stuck = 0
            ix, iz = nx, nz
            last_dx, last_dz = dx, dz
            pts.append(_index_to_world(ix, iz, res_x, res_z, size_x, size_z))
        if stuck > pit_patience:
            if last_dx == 0 and last_dz == 0:
                last_dx, last_dz = 1, 0
            guard = 0
            while 0 < ix < res_x and 0 < iz < res_z and guard < max_steps:
                ix += last_dx
                iz += last_dz
                guard += 1
                pts.append(_index_to_world(ix, iz, res_x, res_z, size_x, size_z))
            break
    return pts


def _smooth_polyline(pts: List[Point], passes: int = 2) -> List[Point]:
    out = list(pts)
    for _ in range(passes):
        nxt = [out[0]]
        for i in range(1, len(out) - 1):
            ax, az = out[i - 1]
            bx, bz = out[i]
            cx, cz = out[i + 1]
            nxt.append(((ax + bx + cx) / 3.0, (az + bz + cz) / 3.0))
        nxt.append(out[-1])
        out = nxt
    return out


def _carve_valley(
    heights: List[float],
    res_x: int,
    res_z: int,
    size_x: float,
    size_z: float,
    pts: List[Point],
    depth: float,
    width: float,
) -> Tuple[List[float], float]:
    w = res_x + 1
    half_x = size_x * 0.5
    half_z = size_z * 0.5
    cell = size_x / res_x
    radius = max(width * 0.5, cell)
    beds: List[float] = []
    min_bed = float("inf")
    for i, (px, pz) in enumerate(pts):
        # Monotonic non-rising bed along the path.
        ix = int(round((px + half_x) / size_x * res_x))
        iz = int(round((pz + half_z) / size_z * res_z))
        ix = max(0, min(res_x, ix))
        iz = max(0, min(res_z, iz))
        surface = heights[iz * w + ix]
        bed = surface - depth
        if beds:
            bed = min(bed, beds[-1])
        beds.append(bed)
        min_bed = min(min_bed, bed)
        # Gaussian carve around station.
        r_cells = int(math.ceil(radius / cell)) + 1
        for dz in range(-r_cells, r_cells + 1):
            for dx in range(-r_cells, r_cells + 1):
                nx, nz = ix + dx, iz + dz
                if nx < 0 or nz < 0 or nx > res_x or nz > res_z:
                    continue
                wx = -half_x + (nx / res_x) * size_x
                wz = -half_z + (nz / res_z) * size_z
                dist = math.hypot(wx - px, wz - pz)
                if dist > radius * 1.6:
                    continue
                falloff = math.exp(-(dist * dist) / (2.0 * (radius * 0.55) ** 2))
                target = bed + (1.0 - falloff) * depth * 0.35
                j = nz * w + nx
                # Never carve more than depth below the original surface at the station.
                heights[j] = min(heights[j], max(target, surface - depth * 1.15))
    level = min_bed + depth * 0.25
    return beds, level
