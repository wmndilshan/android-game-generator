"""FaceForge-style parametric human heads for Game Factory.

Ports the FaceForge core idea:
  UV-grid closed head mesh + regional Gaussian morph masks + cavity AO
  (see nested-faceforge-snapshot coreEngine.mjs / anatomicalReconstructionV31).

Not Minecraft spheres — a continuous manifold deformed by dozens of params.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

from gamefactory.content.worldgen.rng import SeededRNG

FACIAL_REGIONS = (
    "face",
    "cranium",
    "eyes",
    "brows",
    "nose",
    "mouth",
    "jaw",
    "cheeks",
    "ears",
)

# FaceForge DEFAULT_FACIAL_PARAMETERS (zero = canonical base).
DEFAULT_FACIAL_PARAMETERS: Dict[str, Dict[str, float]] = {
    "face": {
        "width": 0.0,
        "height": 0.0,
        "length": 0.0,
        "roundness": 0.0,
        "taper": 0.0,
        "foreheadWidth": 0.0,
        "foreheadHeight": 0.0,
        "templeWidth": 0.0,
    },
    "cranium": {
        "headWidth": 0.0,
        "headDepth": 0.0,
        "headHeight": 0.0,
        "crownHeight": 0.0,
        "upperSkullCurvature": 0.0,
        "backSkullCurvature": 0.0,
        "temporalRegion": 0.0,
    },
    "eyes": {
        "size": 0.0,
        "width": 0.0,
        "height": 0.0,
        "spacing": 0.0,
        "depth": 0.0,
        "tilt": 0.0,
        "position": 0.0,
        "innerCornerShape": 0.0,
        "outerCornerShape": 0.0,
        "upperEyelid": 0.0,
        "lowerEyelid": 0.0,
        "eyelidOpenness": 0.0,
        "socketDepth": 0.0,
    },
    "brows": {
        "height": 0.0,
        "arch": 0.0,
        "width": 0.0,
        "spacing": 0.0,
        "thickness": 0.0,
        "angle": 0.0,
        "density": 0.0,
    },
    "nose": {
        "length": 0.0,
        "width": 0.0,
        "projection": 0.0,
        "bridgeHeight": 0.0,
        "bridgeWidth": 0.0,
        "bridgeCurvature": 0.0,
        "tipSize": 0.0,
        "tipRotation": 0.0,
        "nostrilWidth": 0.0,
        "nostrilDepth": 0.0,
        "alarWidth": 0.0,
        "nasalBaseWidth": 0.0,
    },
    "mouth": {
        "width": 0.0,
        "height": 0.0,
        "projection": 0.0,
        "lipFullness": 0.0,
        "upperLipThickness": 0.0,
        "lowerLipThickness": 0.0,
        "cupidsBow": 0.0,
        "lipCurvature": 0.0,
        "cornerPosition": 0.0,
        "cornerAngle": 0.0,
        "philtrumLength": 0.0,
        "philtrumDepth": 0.0,
    },
    "jaw": {
        "jawWidth": 0.0,
        "jawAngle": 0.0,
        "jawProjection": 0.0,
        "jawDepth": 0.0,
        "chinWidth": 0.0,
        "chinHeight": 0.0,
        "chinProjection": 0.0,
        "chinRoundness": 0.0,
        "chinCleft": 0.0,
    },
    "cheeks": {
        "cheekboneWidth": 0.0,
        "cheekboneHeight": 0.0,
        "cheekVolume": 0.0,
        "midFaceProjection": 0.0,
        "cheekHollowing": 0.0,
        "underEyeVolume": 0.0,
    },
    "ears": {
        "size": 0.0,
        "height": 0.0,
        "width": 0.0,
        "projection": 0.0,
        "angle": 0.0,
        "lobeSize": 0.0,
        "lobeAttachment": 0.0,
        "helixShape": 0.0,
        "rotation": 0.0,
    },
}

SKIN_TONES = [
    [0.93, 0.78, 0.66],
    [0.86, 0.68, 0.52],
    [0.72, 0.52, 0.38],
    [0.55, 0.36, 0.26],
    [0.38, 0.24, 0.18],
    [0.96, 0.84, 0.74],
    [0.80, 0.60, 0.48],
]

HAIR_COLORS = [
    [0.12, 0.09, 0.07],
    [0.28, 0.18, 0.10],
    [0.45, 0.28, 0.12],
    [0.55, 0.45, 0.35],
    [0.15, 0.15, 0.18],
    [0.62, 0.22, 0.12],
    [0.08, 0.06, 0.05],
]


def _clone_params() -> Dict[str, Dict[str, float]]:
    return {r: dict(vals) for r, vals in DEFAULT_FACIAL_PARAMETERS.items()}


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 == edge0:
        return 0.0 if x < edge0 else 1.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _g1(x: float, mu: float, sigma: float) -> float:
    d = (x - mu) / max(1e-6, sigma)
    return math.exp(-0.5 * d * d)


def _g2(x: float, y: float, mux: float, muy: float, sx: float, sy: float) -> float:
    dx = (x - mux) / max(1e-6, sx)
    dy = (y - muy) / max(1e-6, sy)
    return math.exp(-0.5 * (dx * dx + dy * dy))


def _compute_normals(positions: List[float], indices: List[int]) -> List[float]:
    n = len(positions) // 3
    normals = [0.0] * (n * 3)
    for i in range(0, len(indices), 3):
        ia, ib, ic = indices[i], indices[i + 1], indices[i + 2]
        ax, ay, az = positions[ia * 3], positions[ia * 3 + 1], positions[ia * 3 + 2]
        bx, by, bz = positions[ib * 3], positions[ib * 3 + 1], positions[ib * 3 + 2]
        cx, cy, cz = positions[ic * 3], positions[ic * 3 + 1], positions[ic * 3 + 2]
        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        for idx in (ia, ib, ic):
            normals[idx * 3] += nx
            normals[idx * 3 + 1] += ny
            normals[idx * 3 + 2] += nz
    for i in range(n):
        x, y, z = normals[i * 3], normals[i * 3 + 1], normals[i * 3 + 2]
        L = math.sqrt(x * x + y * y + z * z) or 1.0
        normals[i * 3] = x / L
        normals[i * 3 + 1] = y / L
        normals[i * 3 + 2] = z / L
    return normals


def _weighted_side_centroid(
    positions: List[float],
    weights: List[float],
    *,
    side: float,
) -> Tuple[float, float, float]:
    """Mask-weighted centroid of deformed verts on one side (side=+1 right / -1 left)."""
    sx = sy = sz = 0.0
    sw = 0.0
    best_i = -1
    best_w = -1.0
    n = len(weights)
    for i in range(n):
        i3 = i * 3
        x = positions[i3]
        if (side > 0 and x < 0.0) or (side < 0 and x >= 0.0):
            continue
        w = weights[i]
        if w > best_w:
            best_w = w
            best_i = i
        if w <= 1e-6:
            continue
        sx += x * w
        sy += positions[i3 + 1] * w
        sz += positions[i3 + 2] * w
        sw += w
    if sw < 1e-8:
        # Fallback: Gaussian-peak vertex (max mask weight) on that side.
        if best_i < 0:
            best_i = 0
        i3 = best_i * 3
        return positions[i3], positions[i3 + 1], positions[i3 + 2]
    inv = 1.0 / sw
    return sx * inv, sy * inv, sz * inv


def _symmetrize_pair(
    left: Tuple[float, float, float],
    right: Tuple[float, float, float],
) -> Tuple[List[float], List[float]]:
    """Average L/R so UV-grid sampling noise does not skew accessory placement."""
    ax = 0.5 * (abs(left[0]) + abs(right[0]))
    y = 0.5 * (left[1] + right[1])
    z = 0.5 * (left[2] + right[2])
    return [-ax, y, z], [ax, y, z]


def _compute_landmarks(
    positions: List[float],
    masks: Dict[str, List[float]],
) -> Dict[str, List[float]]:
    """L/R eye, brow, ear centers from deformed verts (mask-weighted)."""
    eye_l, eye_r = _symmetrize_pair(
        _weighted_side_centroid(positions, masks["eyes"], side=-1.0),
        _weighted_side_centroid(positions, masks["eyes"], side=1.0),
    )
    brow_l, brow_r = _symmetrize_pair(
        _weighted_side_centroid(positions, masks["brows"], side=-1.0),
        _weighted_side_centroid(positions, masks["brows"], side=1.0),
    )
    ear_l, ear_r = _symmetrize_pair(
        _weighted_side_centroid(positions, masks["ears"], side=-1.0),
        _weighted_side_centroid(positions, masks["ears"], side=1.0),
    )
    return {
        "eye_l": eye_l,
        "eye_r": eye_r,
        "brow_l": brow_l,
        "brow_r": brow_r,
        "ear_l": ear_l,
        "ear_r": ear_r,
    }


def normalize_mesh_quality(mesh_quality: str) -> str:
    """Map aliases to canonical quality: normal (40×32) or hero (56×44)."""
    q = str(mesh_quality or "normal").strip().lower()
    if q in ("hero", "high", "close"):
        return "hero"
    # "town" / "normal" / anything else → normal path (unchanged 2560-tri grid).
    return "normal"


def mesh_segments_for_quality(mesh_quality: str) -> Tuple[int, int]:
    q = normalize_mesh_quality(mesh_quality)
    if q == "hero":
        return (56, 44)
    return (40, 32)


def build_head_mesh(
    facial_params: Dict[str, Dict[str, float]],
    *,
    segments_u: int = 40,
    segments_v: int = 32,
    sex: str = "neutral",
    mesh_quality: str = "normal",
) -> Dict[str, Any]:
    """FaceForge UV-grid head + regional deformations + cavity AO vertex colors."""
    quality = normalize_mesh_quality(mesh_quality)
    nu = max(24, segments_u)
    nv = max(20, segments_v)
    cols = nu + 1
    rows = nv + 1
    vcount = cols * rows

    # Sex-biased base identity (like FaceForge idParams).
    w_scale = 0.96 if sex == "female" else (1.04 if sex == "male" else 1.0)
    j_scale = 0.92 if sex == "female" else (1.08 if sex == "male" else 1.0)
    n_width = 0.94 if sex == "female" else (1.06 if sex == "male" else 1.0)
    m_width = 0.96 if sex == "female" else 1.02
    dorsum_proj = 0.062 if sex == "female" else 0.074
    chin_proj = 0.024 if sex == "female" else 0.032

    positions = [0.0] * (vcount * 3)
    base = [0.0] * (vcount * 3)
    uvs = [0.0] * (vcount * 2)
    ao = [1.0] * vcount
    masks: Dict[str, List[float]] = {r: [0.0] * vcount for r in FACIAL_REGIONS}

    for iv in range(nv + 1):
        v = iv / nv
        y = 0.28 - v * 0.56
        for iu in range(nu + 1):
            u = iu / nu
            theta = (u - 0.5) * math.pi * 2.0
            sin_t = math.sin(theta)
            cos_t = math.cos(theta)

            rx = 0.165 * w_scale * (1.0 - 0.22 * _smoothstep(0.55, 0.92, v) * (2.0 - j_scale))
            rz = 0.252 * (1.0 - 0.18 * _smoothstep(0.60, 0.95, v))
            if v < 0.12:
                cap = math.sqrt(max(0.04, 1.0 - ((0.12 - v) / 0.12) ** 2))
                rx *= cap
                rz *= cap
            elif v > 0.88:
                rx *= 0.62
                rz *= 0.62

            x = rx * sin_t
            z = rz * cos_t
            ax = abs(x)
            cavity = 1.0

            if cos_t > 0.0:
                # Brow / orbit / nose / mouth / chin sculpt (FaceForge base landmarks).
                z += 0.014 * _g2(ax, y, 0.075, 0.095, 0.055, 0.022)  # brow ridge
                orbit = _g2(ax, y, 0.088, 0.055, 0.038, 0.022)
                z -= 0.018 * orbit  # socket
                cavity -= 0.22 * orbit
                z += 0.012 * _g2(ax, y, 0.088, 0.055, 0.024, 0.014)  # globe hint
                z += dorsum_proj * 0.52 * _g1(ax, 0.0, 0.024 * n_width) * _g1(y, 0.015, 0.048)
                z += dorsum_proj * 0.38 * _g2(ax, y, 0.0, -0.015, 0.022 * n_width, 0.020)
                nostril = _g2(ax, y, 0.018 * n_width, -0.04, 0.012, 0.01)
                z -= 0.012 * nostril
                cavity -= 0.35 * nostril
                z += 0.018 * _g2(ax, y, 0.0, -0.102, 0.048 * m_width, 0.014)  # upper lip
                z += 0.020 * _g2(ax, y, 0.0, -0.122, 0.044 * m_width, 0.015)  # lower lip
                fissure = _g2(ax, y, 0.0, -0.112, 0.046 * m_width, 0.005)
                z -= 0.013 * fissure
                cavity -= 0.28 * fissure
                z += chin_proj * _g2(ax, y, 0.0, -0.205, 0.045, 0.028)
                # Cheeks / malar.
                z += 0.012 * _g2(ax, y, 0.105, -0.03, 0.04, 0.035)
                nlf = _g1(ax, 0.055, 0.012) * _smoothstep(-0.02, -0.12, y) * _smoothstep(0.05, -0.02, y)
                z -= 0.008 * nlf
                cavity -= 0.15 * nlf

            idx = iv * cols + iu
            base[idx * 3] = x
            base[idx * 3 + 1] = y
            base[idx * 3 + 2] = z
            positions[idx * 3] = x
            positions[idx * 3 + 1] = y
            positions[idx * 3 + 2] = z
            uvs[idx * 2] = u
            uvs[idx * 2 + 1] = 1.0 - v
            ao[idx] = max(0.35, min(1.0, cavity))

            front = _smoothstep(-0.02, 0.10, z)
            masks["nose"][idx] = front * _g1(ax, 0.0, 0.042) * _g1(y, 0.005, 0.042)
            masks["mouth"][idx] = (
                front * _g1(ax, 0.0, 0.062) * _g1(y, -0.112, 0.032) * (1.0 - masks["nose"][idx])
            )
            masks["eyes"][idx] = (
                front * _g1(ax, 0.088, 0.038) * _g1(y, 0.055, 0.024) * (1.0 - masks["nose"][idx])
            )
            masks["brows"][idx] = (
                front * _g1(ax, 0.085, 0.045) * _g1(y, 0.098, 0.020) * (1.0 - masks["eyes"][idx])
            )
            masks["jaw"][idx] = (
                _smoothstep(-0.08, 0.08, z) * _smoothstep(-0.13, -0.24, y) * (1.0 - masks["mouth"][idx])
            )
            masks["cheeks"][idx] = (
                front
                * _g1(ax, 0.105, 0.042)
                * _g1(y, -0.035, 0.042)
                * (1.0 - masks["nose"][idx] - masks["mouth"][idx])
            )
            masks["ears"][idx] = _g1(ax, 0.160, 0.028) * _g1(y, 0.020, 0.045) * _g1(z, 0.0, 0.045)
            masks["cranium"][idx] = _smoothstep(0.08, 0.22, y) * (1.0 - masks["brows"][idx])
            masks["face"][idx] = _smoothstep(-0.24, 0.18, y) * (1.0 - masks["ears"][idx])

    # Apply FaceForge regional deformations (params are typically -1..1-ish; we store -0.9..0.9).
    p = facial_params
    for i in range(vcount):
        i3 = i * 3
        x0, y0, z0 = base[i3], base[i3 + 1], base[i3 + 2]
        sign_x = -1.0 if x0 < 0 else 1.0
        dx = dy = dz = 0.0

        w = masks["face"][i]
        if w > 0:
            dx += x0 * p["face"].get("width", 0) * 0.14 * w
            dy += y0 * (p["face"].get("height", 0) + p["face"].get("length", 0)) * 0.10 * w
        w = masks["cranium"][i]
        if w > 0:
            dx += x0 * p["cranium"].get("headWidth", 0) * 0.12 * w
            dz += z0 * p["cranium"].get("headDepth", 0) * 0.12 * w
            dy += p["cranium"].get("crownHeight", 0) * 0.04 * w
        w = masks["eyes"][i]
        if w > 0:
            dx += sign_x * (p["eyes"].get("width", 0) + p["eyes"].get("size", 0)) * 0.018 * w
            dy += (p["eyes"].get("height", 0) + p["eyes"].get("eyelidOpenness", 0)) * 0.016 * w
            dz -= (p["eyes"].get("depth", 0) + p["eyes"].get("socketDepth", 0)) * 0.022 * w
        w = masks["brows"][i]
        if w > 0:
            dy += (p["brows"].get("height", 0) + p["brows"].get("arch", 0)) * 0.022 * w
            dz += p["brows"].get("thickness", 0) * 0.015 * w
        w = masks["nose"][i]
        if w > 0:
            dx += x0 * (p["nose"].get("width", 0) + p["nose"].get("alarWidth", 0)) * 0.35 * w
            dy -= p["nose"].get("length", 0) * 0.025 * w
            dz += (
                p["nose"].get("projection", 0) * 0.045
                + p["nose"].get("bridgeHeight", 0) * 0.032
                + p["nose"].get("tipSize", 0) * 0.028
            ) * w
        w = masks["mouth"][i]
        if w > 0:
            dx += x0 * p["mouth"].get("width", 0) * 0.32 * w
            dy += (y0 + 0.112) * (p["mouth"].get("height", 0) + p["mouth"].get("lipFullness", 0)) * 0.35 * w
            dz += (p["mouth"].get("projection", 0) + p["mouth"].get("lipFullness", 0)) * 0.032 * w
        w = masks["jaw"][i]
        if w > 0:
            dx += x0 * (p["jaw"].get("jawWidth", 0) + p["jaw"].get("chinWidth", 0)) * 0.28 * w
            dy -= p["jaw"].get("chinHeight", 0) * 0.028 * w
            dz += (p["jaw"].get("chinProjection", 0) + p["jaw"].get("jawProjection", 0)) * 0.042 * w
        w = masks["cheeks"][i]
        if w > 0:
            dx += sign_x * (p["cheeks"].get("cheekboneWidth", 0) + p["cheeks"].get("cheekVolume", 0)) * 0.026 * w
            dz += (p["cheeks"].get("cheekVolume", 0) + p["cheeks"].get("midFaceProjection", 0)) * 0.024 * w
            dz -= p["cheeks"].get("cheekHollowing", 0) * 0.02 * w
        w = masks["ears"][i]
        if w > 0:
            dx += sign_x * (p["ears"].get("projection", 0) + p["ears"].get("size", 0)) * 0.032 * w
            dy += p["ears"].get("height", 0) * 0.022 * w

        positions[i3] = x0 + dx
        positions[i3 + 1] = y0 + dy
        positions[i3 + 2] = z0 + dz

    # Ear shelf along ±X (same topology; hero gets a slightly stronger helix push).
    ear_push = 0.028 if quality == "hero" else 0.018
    for i in range(vcount):
        ew = masks["ears"][i]
        if ew > 1e-4:
            i3 = i * 3
            sign_x = -1.0 if positions[i3] < 0 else 1.0
            positions[i3] += sign_x * ear_push * ew
            if quality == "hero":
                # Mild helix lift / depth for close-up silhouettes.
                positions[i3 + 1] += 0.006 * ew
                positions[i3 + 2] -= 0.004 * ew

    landmarks = _compute_landmarks(positions, masks)

    indices: List[int] = []
    for iv in range(nv):
        for iu in range(nu):
            a = iv * cols + iu
            b = a + 1
            c = a + cols
            d = c + 1
            indices.extend([a, c, b, b, c, d])

    normals = _compute_normals(positions, indices)

    # Quantize for JSON size.
    def q(vals: List[float], nd: int = 5) -> List[float]:
        return [round(v, nd) for v in vals]

    return {
        "quality": quality,
        "segments_u": nu,
        "segments_v": nv,
        "vertex_count": vcount,
        "triangle_count": len(indices) // 3,
        "positions": q(positions),
        "normals": q(normals, 4),
        "uvs": q(uvs, 4),
        "indices": indices,
        "ao": q(ao, 3),
        # Soft region weights for lip/eye tinting on the GPU side.
        "lip_mask": q(masks["mouth"], 3),
        "eye_mask": q(masks["eyes"], 3),
        "landmarks": {
            k: [round(c, 5) for c in v] for k, v in landmarks.items()
        },
    }


def generate_face(
    seed: int = 1,
    *,
    sex: str = "neutral",
    age: float = 0.35,
    style_strength: float = 0.55,
    detail_strength: float = 0.45,
    mesh_quality: str = "normal",  # normal|town=40x32 / hero=56x44
) -> Dict[str, Any]:
    """Full FaceForge-style identity: huge regional param set + deformed mesh."""
    quality = normalize_mesh_quality(mesh_quality)
    rng = SeededRNG(f"face:{seed}:{sex}:{quality}")
    params = _clone_params()

    def jitter_region(region: str, strength: float) -> None:
        for key in params[region]:
            params[region][key] = max(-0.9, min(0.9, (rng.next() - 0.5) * 2.0 * strength))

    # Coarse identity (EJ / FaceForge generalShapeStrength).
    for region in FACIAL_REGIONS:
        jitter_region(region, style_strength * 0.55)
    # Fine detail on features.
    for region in ("eyes", "brows", "nose", "mouth"):
        for key in params[region]:
            params[region][key] = max(
                -0.9,
                min(0.9, params[region][key] + (rng.next() - 0.5) * 2.0 * detail_strength * 0.35),
            )

    # Dimorphism (FaceForge sex bias).
    if sex == "female":
        params["jaw"]["jawWidth"] -= 0.18
        params["jaw"]["chinWidth"] -= 0.12
        params["eyes"]["size"] += 0.12
        params["eyes"]["eyelidOpenness"] += 0.08
        params["face"]["width"] -= 0.08
        params["nose"]["width"] -= 0.1
        params["cheeks"]["cheekVolume"] += 0.1
    elif sex == "male":
        params["jaw"]["jawWidth"] += 0.2
        params["jaw"]["chinProjection"] += 0.12
        params["nose"]["bridgeHeight"] += 0.1
        params["brows"]["thickness"] += 0.15
        params["cranium"]["headWidth"] += 0.08

    # Age: sink cheeks, deepen nasolabial via mouth/cheek, thinner lips.
    if age > 0.45:
        a = (age - 0.45) / 0.55
        params["cheeks"]["cheekHollowing"] += 0.25 * a
        params["cheeks"]["underEyeVolume"] -= 0.2 * a
        params["mouth"]["lipFullness"] -= 0.15 * a
        params["jaw"]["chinProjection"] -= 0.08 * a

    segs = mesh_segments_for_quality(quality)
    mesh = build_head_mesh(
        params,
        segments_u=segs[0],
        segments_v=segs[1],
        sex=sex,
        mesh_quality=quality,
    )

    skin = list(rng.pick(SKIN_TONES))
    skin = [max(0.05, c * (1.0 - age * 0.1) + age * 0.03) for c in skin]
    hair = list(rng.pick(HAIR_COLORS))
    if age > 0.65:
        hair = [min(0.88, c + 0.38) for c in hair]
    iris = [
        round(rng.float(0.12, 0.55), 4),
        round(rng.float(0.18, 0.48), 4),
        round(rng.float(0.1, 0.4), 4),
    ]
    hair_style = (
        rng.pick(["short", "medium", "bun", "bald", "fade"])
        if sex != "female"
        else rng.pick(["medium", "long", "bun", "short", "ponytail"])
    )

    return {
        "id": f"face_{seed}_{sex}",
        "kind": "face",
        "seed": seed,
        "sex": sex,
        "age": round(age, 3),
        "mesh_quality": quality,
        "regions": {r: {k: round(v, 4) for k, v in params[r].items()} for r in FACIAL_REGIONS},
        "param_count": sum(len(v) for v in params.values()),
        "mesh": mesh,
        "materials": {
            "skin": [round(c, 4) for c in skin],
            "lip": [
                round(min(1.0, skin[0] * 0.92 + 0.14), 4),
                round(skin[1] * 0.5, 4),
                round(skin[2] * 0.5, 4),
            ],
            "eye_white": [0.93, 0.94, 0.95],
            "iris": iris,
            "pupil": [0.04, 0.04, 0.05],
            "hair": [round(c, 4) for c in hair],
            "brow": [round(c * 0.82, 4) for c in hair],
        },
        "hair_style": hair_style,
        "roughness": {
            "skin": round(0.42 + age * 0.12, 3) if quality == "hero" else round(0.46 + age * 0.14, 3),
            "lip": 0.24 if quality == "hero" else 0.28,
            "eye": 0.04 if quality == "hero" else 0.06,
            "hair": 0.48 if quality == "hero" else 0.52,
        },
        # Runtime accessory hints (FaceFactory); mesh stays UV-grid only.
        "accessories": {
            "eye_detail": "hero" if quality == "hero" else "simple",
            "hair_detail": "hero" if quality == "hero" else "simple",
            "ear_cards": quality == "hero",
        },
    }


def generate_face_library(
    out_dir: Path,
    *,
    seed: int = 9000,
    count: int = 12,
) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    sexes = ["female", "male", "neutral", "female", "male"]
    for i in range(count):
        sex = sexes[i % len(sexes)]
        age = 0.18 + (i % 7) * 0.1
        face = generate_face(
            seed + i * 17,
            sex=sex,
            age=age,
            style_strength=0.5 + (i % 3) * 0.12,
            detail_strength=0.4 + (i % 4) * 0.08,
        )
        name = f"{face['id']}.json"
        (out_dir / name).write_text(json.dumps(face))
        files.append(name)
    manifest = {"seed": seed, "faces": files}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


# Hard budget: denser hero meshes stay rare (normal = 2560 tris).
MAX_TOWN_HEROES = 5


def _estimate_park_landmark(
    buildings: List[Dict[str, Any]],
    cx: float,
    cz: float,
) -> Tuple[float, float]:
    """Approximate park/plaza-adjacent point from building AABB (no layout deps).

    Town parks sit toward the +X/+Z street arm; plaza is town center (cx, cz).
    """
    xs = [float(b["x"]) for b in buildings]
    zs = [float(b["z"]) for b in buildings]
    return (
        cx + (max(xs) - cx) * 0.72,
        cz + (max(zs) - cz) * 0.62,
    )


def _select_hero_indices(
    drafts: List[Dict[str, Any]],
    rng: SeededRNG,
    hero_count: int,
    *,
    park_xz: Tuple[float, float],
) -> set:
    """Closest-to-center + park + edge landmarks; hard-capped at MAX_TOWN_HEROES."""
    n = len(drafts)
    want = max(0, min(int(hero_count), n, MAX_TOWN_HEROES))
    if want == 0:
        return set()

    order = sorted(range(n), key=lambda i: (drafts[i]["_dist2"], i))
    heroes: set = {order[0]}

    # Seeded jitter so the 2nd near-center hero isn't always the exact runner-up.
    if want >= 2 and n >= 2:
        swap_pool = order[1 : min(6, n)]
        pick = swap_pool[SeededRNG(f"{rng.seed}:hero_pick").int(0, len(swap_pool) - 1)]
        heroes.add(pick)

    # Third: closest remaining draft to park landmark.
    if want >= 3 and n >= 3:
        px, pz = park_xz
        remaining = [i for i in range(n) if i not in heroes]
        if remaining:
            park_i = min(
                remaining,
                key=lambda i: (
                    (float(drafts[i]["x"]) - px) ** 2 + (float(drafts[i]["z"]) - pz) ** 2,
                    i,
                ),
            )
            heroes.add(park_i)

    # Fourth: farthest from center (outer street presence).
    if want >= 4 and n >= 4:
        remaining = [i for i in range(n) if i not in heroes]
        if remaining:
            edge_i = max(remaining, key=lambda i: (drafts[i]["_dist2"], i))
            heroes.add(edge_i)

    # Fifth: seeded mid-ring pick for variety.
    if want >= 5 and n >= 5:
        remaining = [i for i in range(n) if i not in heroes]
        if remaining:
            mid = remaining[SeededRNG(f"{rng.seed}:hero_mid").int(0, len(remaining) - 1)]
            heroes.add(mid)

    # Fill any shortfall deterministically from center order.
    if len(heroes) < want:
        for i in order:
            heroes.add(i)
            if len(heroes) >= want:
                break
    return heroes


# Approximate open-world clothing (rigid shells — not MetaHuman cloth).
TOP_STYLES = ("tshirt", "shirt", "jacket")
BOTTOM_STYLES = ("pants", "shorts")
ACCESSORIES = ("none", "collar", "belt")
# Town NPC activities → FaceFactory applies skeleton poses on the human GLB.
ACTIVITIES = (
    "idle_stand",
    "talk",
    "sit",
    "watch",
    "work",
    "wave",
    "look_around",
)
POSES = ("idle", "lean", "shift", "sit", "wave", "talk")
_PRIMARY_COLORS = (
    (0.28, 0.38, 0.55),
    (0.22, 0.48, 0.42),
    (0.52, 0.28, 0.24),
    (0.55, 0.48, 0.28),
    (0.35, 0.30, 0.48),
    (0.18, 0.20, 0.24),
    (0.62, 0.62, 0.58),
    (0.72, 0.35, 0.22),
)
_SECONDARY_COLORS = (
    (0.16, 0.18, 0.24),
    (0.22, 0.18, 0.14),
    (0.28, 0.32, 0.38),
    (0.40, 0.34, 0.26),
    (0.12, 0.14, 0.16),
    (0.45, 0.42, 0.38),
)


def pick_outfit(rng: SeededRNG) -> Dict[str, Any]:
    """Deterministic modular outfit for town NPCs (top/bottom/colors/accessory)."""
    top = rng.pick(list(TOP_STYLES))
    bottom = rng.pick(list(BOTTOM_STYLES))
    primary = list(rng.pick(list(_PRIMARY_COLORS)))
    secondary = list(rng.pick(list(_SECONDARY_COLORS)))
    # Mild per-person jitter so identical palette picks still read different.
    jitter = rng.float(-0.04, 0.04)
    primary = [round(max(0.05, min(0.95, c + jitter)), 3) for c in primary]
    secondary = [round(max(0.05, min(0.95, c + jitter * 0.6)), 3) for c in secondary]
    accessory = rng.pick(list(ACCESSORIES))
    # Jackets almost always get a collar; shorts lean toward belt-none mix.
    if top == "jacket" and accessory == "none":
        accessory = "collar"
    roughness = round(rng.float(0.72, 0.92), 3)
    return {
        "top_style": top,
        "bottom_style": bottom,
        "primary": primary,
        "secondary": secondary,
        "accessory": accessory,
        "roughness": roughness,
        # Legacy single-label for older readers.
        "label": top,
    }


def place_town_people(
    buildings: List[Dict[str, Any]],
    rng: SeededRNG,
    *,
    count: int = 32,
    hero_count: int = 5,
) -> List[Dict[str, Any]]:
    """Place town NPCs. A small featured set near center/park/edges gets hero meshes."""
    if not buildings:
        return []
    n = max(0, int(count))
    if n == 0:
        return []
    # Town center ≈ mean building pad (player spawn / plaza is near here).
    cx = sum(float(b["x"]) for b in buildings) / len(buildings)
    cz = sum(float(b["z"]) for b in buildings) / len(buildings)
    park_xz = _estimate_park_landmark(buildings, cx, cz)

    drafts: List[Dict[str, Any]] = []
    for i in range(n):
        b = buildings[i % len(buildings)]
        yaw = float(b.get("yaw", 0.0))
        front = (math.sin(yaw) * -1.0, math.cos(yaw) * -1.0)
        # Spread along the street front so denser counts don't stack.
        along = (math.cos(yaw), -math.sin(yaw))
        side = rng.float(-2.4, 2.4)
        x = float(b["x"]) + front[0] * rng.float(3.2, 7.2) + along[0] * side
        z = float(b["z"]) + front[1] * rng.float(3.2, 7.2) + along[1] * side
        outfit = pick_outfit(rng)
        activity = rng.pick(
            [
                "idle_stand",
                "idle_stand",
                "talk",
                "talk",
                "watch",
                "work",
                "wave",
                "sit",
                "look_around",
            ]
        )
        # Pose follows activity so bake data stays consistent for Godot.
        pose_for = {
            "idle_stand": rng.pick(["idle", "idle", "lean", "shift"]),
            "talk": "talk",
            "sit": "sit",
            "watch": "lean",
            "work": "lean",
            "wave": "wave",
            "look_around": "shift",
        }.get(activity, "idle")
        drafts.append(
            {
                "id": f"person_{i}",
                "x": round(x, 3),
                "y": round(float(b.get("y", 0.0)), 3),
                "z": round(z, 3),
                "yaw": round(yaw + math.pi + rng.float(-0.55, 0.55), 4),
                "pose": pose_for,
                "activity": activity,
                "sex": rng.pick(["female", "male", "male", "neutral"]),
                "age": rng.float(0.2, 0.72),
                "style_strength": rng.float(0.45, 0.75),
                "detail_strength": rng.float(0.35, 0.6),
                "face_seed": rng.int(1, 1_000_000),
                "body_scale": round(rng.float(0.94, 1.08), 3),
                "outfit": outfit,
                "_dist2": (x - cx) ** 2 + (z - cz) ** 2,
            }
        )

    hero_idxs = _select_hero_indices(drafts, rng, hero_count, park_xz=park_xz)

    out: List[Dict[str, Any]] = []
    for i, d in enumerate(drafts):
        quality = "hero" if i in hero_idxs else "normal"
        face = generate_face(
            int(d["face_seed"]),
            sex=str(d["sex"]),
            age=float(d["age"]),
            style_strength=float(d["style_strength"]),
            detail_strength=float(d["detail_strength"]),
            mesh_quality=quality,
        )
        out.append(
            {
                "id": d["id"],
                "x": d["x"],
                "y": d["y"],
                "z": d["z"],
                "yaw": d["yaw"],
                "pose": d["pose"],
                "activity": d["activity"],
                "sex": d["sex"],
                "hero": quality == "hero",
                "face": face,
                "body_scale": d["body_scale"],
                "outfit": d["outfit"],
            }
        )
    # Pair talkers so they face each other when close.
    for i, p in enumerate(out):
        if p.get("activity") != "talk":
            continue
        best_j = -1
        best_d = 1e18
        for j, q in enumerate(out):
            if i == j or q.get("activity") != "talk":
                continue
            dx = float(p["x"]) - float(q["x"])
            dz = float(p["z"]) - float(q["z"])
            d2 = dx * dx + dz * dz
            if d2 < best_d and d2 < 36.0:
                best_d = d2
                best_j = j
        if best_j >= 0:
            other = out[best_j]
            p["talk_partner"] = other["id"]
            dx = float(other["x"]) - float(p["x"])
            dz = float(other["z"]) - float(p["z"])
            p["yaw"] = round(math.atan2(-dx, -dz), 4)
    return out
