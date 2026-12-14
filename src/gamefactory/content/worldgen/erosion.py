"""Thermal + hydraulic erosion passes over a height grid.

Owned implementations of classic research stages (mass-conserving talus and
droplet hydraulic). Not copied from third-party source.
"""

from __future__ import annotations

from typing import List

from gamefactory.content.worldgen.rng import SeededRNG


def thermal_erosion(
    heights: List[float],
    res_x: int,
    res_z: int,
    *,
    iterations: int = 40,
    talus: float = 0.035,
    amount: float = 0.5,
) -> List[float]:
    """Move material downslope when neighbour drop exceeds talus (meters/cell)."""
    out = list(heights)
    if iterations <= 0:
        return out
    w = res_x + 1
    for _ in range(iterations):
        for iz in range(res_z + 1):
            for ix in range(res_x + 1):
                i = iz * w + ix
                h = out[i]
                best_j = -1
                best_h = h
                for dz in (-1, 0, 1):
                    nz = iz + dz
                    if nz < 0 or nz > res_z:
                        continue
                    for dx in (-1, 0, 1):
                        if dx == 0 and dz == 0:
                            continue
                        nx = ix + dx
                        if nx < 0 or nx > res_x:
                            continue
                        j = nz * w + nx
                        if out[j] < best_h:
                            best_h = out[j]
                            best_j = j
                if best_j < 0:
                    continue
                diff = h - best_h
                if diff > talus:
                    move = amount * (diff - talus)
                    out[i] = h - move
                    out[best_j] += move
    return out


def hydraulic_erosion(
    heights: List[float],
    res_x: int,
    res_z: int,
    rng: SeededRNG,
    *,
    droplets: int = 4000,
    inertia: float = 0.05,
    capacity: float = 4.0,
    deposition: float = 0.1,
    erosion: float = 0.3,
    gravity: float = 4.0,
    evaporation: float = 0.02,
    max_steps: int = 30,
) -> List[float]:
    """Lightweight droplet hydraulic erosion (channels + soft sediment)."""
    out = list(heights)
    if droplets <= 0:
        return out
    w = res_x + 1
    floor = min(heights) - 2.5
    ceiling = max(heights) + 1.5

    def height_at(fx: float, fz: float) -> float:
        ix = int(fx)
        iz = int(fz)
        ix = 0 if ix < 0 else (res_x - 1 if ix >= res_x else ix)
        iz = 0 if iz < 0 else (res_z - 1 if iz >= res_z else iz)
        return out[iz * w + ix]

    for _ in range(droplets):
        px = rng.float(1.0, float(res_x - 1))
        pz = rng.float(1.0, float(res_z - 1))
        dir_x = 0.0
        dir_z = 0.0
        speed = 1.0
        water = 1.0
        sediment = 0.0
        for _step in range(max_steps):
            ix = int(px)
            iz = int(pz)
            if ix < 1 or iz < 1 or ix >= res_x or iz >= res_z:
                break
            # Gradient from cell heights.
            h_c = out[iz * w + ix]
            h_l = out[iz * w + (ix - 1)]
            h_r = out[iz * w + (ix + 1)]
            h_d = out[(iz - 1) * w + ix]
            h_u = out[(iz + 1) * w + ix]
            gx = (h_r - h_l) * 0.5
            gz = (h_u - h_d) * 0.5
            dir_x = dir_x * inertia - gx * (1.0 - inertia)
            dir_z = dir_z * inertia - gz * (1.0 - inertia)
            length = (dir_x * dir_x + dir_z * dir_z) ** 0.5
            if length < 1e-6:
                break
            dir_x /= length
            dir_z /= length
            new_x = px + dir_x
            new_z = pz + dir_z
            new_h = height_at(new_x, new_z)
            delta_h = new_h - h_c
            cap = max(-delta_h * speed * water * capacity, 0.01)
            if sediment > cap or delta_h > 0.0:
                deposit = (sediment - cap) * deposition if delta_h <= 0.0 else min(sediment, delta_h)
                deposit = max(0.0, min(deposit, 0.35))
                sediment -= deposit
                out[iz * w + ix] = min(ceiling, out[iz * w + ix] + deposit * 0.35)
            else:
                take = min((cap - sediment) * erosion, -delta_h, 0.35)
                take = max(0.0, take)
                sediment += take
                out[iz * w + ix] = max(floor, out[iz * w + ix] - take * 0.35)
            speed = min(8.0, (speed * speed + abs(delta_h) * gravity) ** 0.5)
            water *= 1.0 - evaporation
            px, pz = new_x, new_z
            if water < 0.01:
                break
    return out
