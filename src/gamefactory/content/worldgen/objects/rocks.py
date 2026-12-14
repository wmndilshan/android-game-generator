"""Owned rock recipes: subdivided sphere displaced by seeded noise."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from gamefactory.content.worldgen.noise import NoiseField
from gamefactory.content.worldgen.rng import SeededRNG

Vec3 = Tuple[float, float, float]


def generate_rock(params: Dict[str, Any], rng: SeededRNG) -> Dict[str, Any]:
    size = float(params.get("size", 1.0))
    detail = int(params.get("detail", 2))  # subdivisions
    displacement = float(params.get("displacement", 0.35))
    flatten = float(params.get("flatten", 0.55))
    stretch = float(params.get("stretch", 1.2))
    noise = NoiseField(rng.int(1, 10_000_000))

    verts, faces = _icosphere(detail)
    out_verts: List[List[float]] = []
    sx = stretch * rng.float(0.85, 1.15)
    sy = flatten * rng.float(0.75, 1.05)
    sz = stretch * rng.float(0.85, 1.15)
    for x, y, z in verts:
        n = noise.fbm2(x * 2.2 + 3.0, z * 2.2 - 1.0, octaves=4, gain=0.5)
        ridged = noise.ridged2(x * 3.5, z * 3.5, octaves=3)
        d = 1.0 + displacement * (0.65 * n + 0.35 * (ridged * 2.0 - 1.0))
        out_verts.append(
            [
                round(x * size * sx * d, 4),
                round(y * size * sy * d, 4),
                round(z * size * sz * d, 4),
            ]
        )
    return {
        "species": "rock",
        "algorithm": "rock",
        "vertices": out_verts,
        "faces": faces,
        "yaw": round(rng.float(0.0, math.tau), 4),
    }


def _icosphere(subdivisions: int) -> Tuple[List[Vec3], List[List[int]]]:
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts: List[Vec3] = [
        (-1, t, 0),
        (1, t, 0),
        (-1, -t, 0),
        (1, -t, 0),
        (0, -1, t),
        (0, 1, t),
        (0, -1, -t),
        (0, 1, -t),
        (t, 0, -1),
        (t, 0, 1),
        (-t, 0, -1),
        (-t, 0, 1),
    ]
    verts = [_normalize(v) for v in verts]
    faces = [
        [0, 11, 5],
        [0, 5, 1],
        [0, 1, 7],
        [0, 7, 10],
        [0, 10, 11],
        [1, 5, 9],
        [5, 11, 4],
        [11, 10, 2],
        [10, 7, 6],
        [7, 1, 8],
        [3, 9, 4],
        [3, 4, 2],
        [3, 2, 6],
        [3, 6, 8],
        [3, 8, 9],
        [4, 9, 5],
        [2, 4, 11],
        [6, 2, 10],
        [8, 6, 7],
        [9, 8, 1],
    ]
    for _ in range(max(0, subdivisions)):
        mid_cache: Dict[Tuple[int, int], int] = {}
        new_faces: List[List[int]] = []

        def midpoint(a: int, b: int) -> int:
            key = (a, b) if a < b else (b, a)
            if key in mid_cache:
                return mid_cache[key]
            va, vb = verts[a], verts[b]
            m = _normalize(((va[0] + vb[0]) * 0.5, (va[1] + vb[1]) * 0.5, (va[2] + vb[2]) * 0.5))
            mid_cache[key] = len(verts)
            verts.append(m)
            return mid_cache[key]

        for i, j, k in faces:
            a = midpoint(i, j)
            b = midpoint(j, k)
            c = midpoint(k, i)
            new_faces.extend([[i, a, c], [j, b, a], [k, c, b], [a, b, c]])
        faces = new_faces
    return verts, faces


def _normalize(v: Vec3) -> Vec3:
    x, y, z = v
    L = math.sqrt(x * x + y * y + z * z) or 1.0
    return (x / L, y / L, z / L)
