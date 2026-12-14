"""Owned tree skeleton generators (recursive / pine whorl / space colonization).

Inspired by staged vegetation-research algorithms; implemented from scratch.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from gamefactory.content.worldgen.rng import SeededRNG

Vec3 = Tuple[float, float, float]
GOLDEN = 2.399963229728653  # 137.5°


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _norm(a: Vec3) -> Vec3:
    L = _len(a)
    if L < 1e-9:
        return (0.0, 1.0, 0.0)
    return (a[0] / L, a[1] / L, a[2] / L)


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _branch_dir(parent: Vec3, angle: float, azimuth: float) -> Vec3:
    parent = _norm(parent)
    ref = (0.0, 1.0, 0.0) if abs(parent[1]) < 0.95 else (1.0, 0.0, 0.0)
    u = _norm(_cross(ref, parent))
    v = _norm(_cross(parent, u))
    c, s = math.cos(angle), math.sin(angle)
    return _norm(
        (
            parent[0] * c + u[0] * s * math.cos(azimuth) + v[0] * s * math.sin(azimuth),
            parent[1] * c + u[1] * s * math.cos(azimuth) + v[1] * s * math.sin(azimuth),
            parent[2] * c + u[2] * s * math.cos(azimuth) + v[2] * s * math.sin(azimuth),
        )
    )


def _branch(start: Vec3, end: Vec3, r0: float, r1: float, depth: int) -> Dict[str, Any]:
    return {
        "sx": round(start[0], 4),
        "sy": round(start[1], 4),
        "sz": round(start[2], 4),
        "ex": round(end[0], 4),
        "ey": round(end[1], 4),
        "ez": round(end[2], 4),
        "r0": round(r0, 4),
        "r1": round(r1, 4),
        "depth": depth,
    }


def generate_skeleton(species: str, params: Dict[str, Any], rng: SeededRNG) -> Dict[str, Any]:
    algo = str(params.get("algorithm", "recursive"))
    if algo == "space_colonize":
        branches, tips = _space_colonize(params, rng)
    elif algo == "pine_whorl":
        branches, tips = _pine_whorl(params, rng)
    elif algo == "shrub":
        branches, tips = _shrub(params, rng)
    else:
        branches, tips = _recursive(params, rng)
    # Fill canopy along outer branch segments, not only tips — denser, less toy-like.
    sites = list(tips)
    for b in branches:
        if int(b.get("depth", 0)) < 1:
            continue
        ex, ey, ez = float(b["ex"]), float(b["ey"]), float(b["ez"])
        sx, sy, sz = float(b["sx"]), float(b["sy"]), float(b["sz"])
        # Mid + end points as leaf anchors.
        sites.append(((sx + ex) * 0.5, (sy + ey) * 0.5, (sz + ez) * 0.5))
        sites.append((ex, ey, ez))
    leaves = _place_leaves(sites, params, rng)
    return {
        "species": species,
        "branches": branches,
        "leaves": leaves,
        "algorithm": algo,
        "materials": {
            "bark": params.get("bark", "bark_diffuse"),
            "leaf": params.get("leaf", "leaf_card"),
        },
    }


def _recursive(params: Dict[str, Any], rng: SeededRNG) -> Tuple[List[Dict], List[Vec3]]:
    height = float(params["height"])
    trunk_h = height * float(params.get("trunk_ratio", 0.45))
    r0 = float(params.get("trunk_radius", 0.2))
    levels = int(params.get("levels", 3))
    count = int(params.get("branch_count", 4))
    decay = float(params.get("length_decay", 0.72))
    branches: List[Dict] = []
    tips: List[Vec3] = []

    def grow(start: Vec3, direction: Vec3, length: float, radius: float, depth: int) -> None:
        end = _add(start, _mul(direction, length))
        # Mild gravity bias on twigs.
        if depth > 0:
            end = (end[0], end[1] - 0.08 * depth * length, end[2])
        r1 = radius * 0.72
        branches.append(_branch(start, end, radius, r1, depth))
        if depth >= levels:
            tips.append(end)
            return
        for i in range(count):
            az = i * GOLDEN + rng.float(0.0, 0.4)
            ang = rng.float(0.35, 0.75)
            child_dir = _branch_dir(direction, ang, az)
            grow(end, child_dir, length * decay, r1 * 0.78, depth + 1)

    grow((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), trunk_h, r0, 0)
    return branches, tips


def _pine_whorl(params: Dict[str, Any], rng: SeededRNG) -> Tuple[List[Dict], List[Vec3]]:
    height = float(params["height"])
    r0 = float(params.get("trunk_radius", 0.2))
    whorls = int(params.get("whorls", 8))
    per = int(params.get("branches_per_whorl", 6))
    branches: List[Dict] = []
    tips: List[Vec3] = []
    # Segmented trunk.
    prev = (0.0, 0.0, 0.0)
    for i in range(whorls + 1):
        y = height * (i / (whorls + 1))
        nxt = (rng.float(-0.05, 0.05), y, rng.float(-0.05, 0.05))
        t = i / max(whorls, 1)
        radius = r0 * (1.0 - 0.7 * t)
        branches.append(_branch(prev, nxt, radius, radius * 0.92, 0))
        prev = nxt
    tips.append(prev)
    for w in range(whorls):
        y = height * ((w + 1) / (whorls + 1))
        # Conical: lower whorls longer.
        length = (1.0 - w / whorls) * height * 0.28 * rng.float(0.85, 1.1)
        radius = r0 * 0.22 * (1.0 - 0.5 * w / whorls)
        base_az = rng.float(0.0, math.tau)
        for b in range(per):
            az = base_az + b * (math.tau / per) + rng.float(-0.15, 0.15)
            # Slight downward droop.
            dir_v = _norm((math.cos(az), rng.float(-0.25, -0.05), math.sin(az)))
            start = (0.0, y, 0.0)
            end = _add(start, _mul(dir_v, length))
            branches.append(_branch(start, end, radius, radius * 0.45, 1))
            tips.append(end)
            # Secondary tip twigs.
            if length > 0.8:
                twig_dir = _branch_dir(dir_v, rng.float(0.2, 0.5), rng.float(0, math.tau))
                tip = _add(end, _mul(twig_dir, length * 0.35))
                branches.append(_branch(end, tip, radius * 0.4, radius * 0.2, 2))
                tips.append(tip)
    return branches, tips


def _shrub(params: Dict[str, Any], rng: SeededRNG) -> Tuple[List[Dict], List[Vec3]]:
    height = float(params["height"])
    r0 = float(params.get("trunk_radius", 0.08))
    count = int(params.get("branch_count", 7))
    levels = int(params.get("levels", 2))
    branches: List[Dict] = []
    tips: List[Vec3] = []
    trunk_end = (0.0, height * 0.25, 0.0)
    branches.append(_branch((0.0, 0.0, 0.0), trunk_end, r0, r0 * 0.7, 0))

    def grow(start: Vec3, direction: Vec3, length: float, radius: float, depth: int) -> None:
        end = _add(start, _mul(direction, length))
        branches.append(_branch(start, end, radius, radius * 0.65, depth))
        if depth >= levels:
            tips.append(end)
            return
        for i in range(3):
            grow(end, _branch_dir(direction, rng.float(0.4, 0.9), i * GOLDEN + rng.float(0, 0.5)), length * 0.65, radius * 0.7, depth + 1)

    for i in range(count):
        az = i * GOLDEN + rng.float(0, 0.3)
        ang = rng.float(0.5, 1.1)
        grow(trunk_end, _branch_dir((0.0, 1.0, 0.0), ang, az), height * rng.float(0.45, 0.7), r0 * 0.55, 1)
    return branches, tips


def _space_colonize(params: Dict[str, Any], rng: SeededRNG) -> Tuple[List[Dict], List[Vec3]]:
    height = float(params["height"])
    trunk_h = height * float(params.get("trunk_ratio", 0.42))
    r0 = float(params.get("trunk_radius", 0.25))
    crown_r = float(params.get("crown_radius", 3.0))
    n_attr = int(params.get("attractors", 380))
    step = float(params.get("step", 0.38))
    kill = step * 1.6
    attract_r = max(crown_r * 0.9, step * 5.0)
    max_nodes = 650
    max_iters = 500

    nodes: List[Vec3] = []
    parents: List[int] = []
    # Trunk chain.
    segs = max(3, int(trunk_h / step))
    for i in range(segs + 1):
        nodes.append((0.0, trunk_h * (i / segs), 0.0))
        parents.append(i - 1)
    crown_c = (0.0, trunk_h + (height - trunk_h) * 0.45, 0.0)

    attractors: List[Vec3] = []
    for _ in range(n_attr):
        # Ellipsoid crown, bias upward.
        u = rng.float(-1.0, 1.0)
        v = rng.float(-1.0, 1.0)
        w = rng.float(0.0, 1.0)
        if u * u + v * v + w * w > 1.0:
            continue
        attractors.append(
            (
                crown_c[0] + u * crown_r,
                crown_c[1] + (w * 2.0 - 0.3) * (height - trunk_h) * 0.55,
                crown_c[2] + v * crown_r,
            )
        )
    active = [True] * len(attractors)
    nearest = [0] * len(attractors)
    nearest_d2 = [1e12] * len(attractors)

    def refresh_nearest(start_node: int = 0) -> None:
        for ai, a in enumerate(attractors):
            if not active[ai]:
                continue
            for ni in range(start_node, len(nodes)):
                d = _sub(a, nodes[ni])
                d2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
                if d2 < nearest_d2[ai]:
                    nearest_d2[ai] = d2
                    nearest[ai] = ni

    refresh_nearest(0)
    for _it in range(max_iters):
        if len(nodes) >= max_nodes:
            break
        # Kill attractors too close.
        for ai in range(len(attractors)):
            if active[ai] and nearest_d2[ai] < kill * kill:
                active[ai] = False
        pulls: Dict[int, Vec3] = {}
        for ai, a in enumerate(attractors):
            if not active[ai]:
                continue
            if nearest_d2[ai] > attract_r * attract_r:
                continue
            ni = nearest[ai]
            direction = _norm(_sub(a, nodes[ni]))
            if ni not in pulls:
                pulls[ni] = direction
            else:
                pulls[ni] = _add(pulls[ni], direction)
        if not pulls:
            break
        before = len(nodes)
        for ni, pull in pulls.items():
            direction = _norm(pull)
            child = _add(nodes[ni], _mul(direction, step))
            nodes.append(child)
            parents.append(ni)
        refresh_nearest(before)

    # Build branches + da Vinci radii from leaf counts.
    children: List[List[int]] = [[] for _ in nodes]
    for i, p in enumerate(parents):
        if p >= 0:
            children[p].append(i)
    terminals = [0] * len(nodes)

    def count_term(i: int) -> int:
        if not children[i]:
            terminals[i] = 1
            return 1
        total = 0
        for c in children[i]:
            total += count_term(c)
        terminals[i] = total
        return total

    count_term(0)
    root_t = max(terminals[0], 1)
    branches: List[Dict] = []
    tips: List[Vec3] = []
    for i, p in enumerate(parents):
        if p < 0:
            continue
        t = terminals[i] / root_t
        radius = r0 * math.sqrt(max(t, 0.02))
        parent_t = terminals[p] / root_t
        parent_r = r0 * math.sqrt(max(parent_t, 0.02))
        branches.append(_branch(nodes[p], nodes[i], parent_r, radius, 0 if nodes[p][1] < trunk_h else 1))
        if not children[i]:
            tips.append(nodes[i])
    return branches, tips


def _place_leaves(tips: List[Vec3], params: Dict[str, Any], rng: SeededRNG) -> List[Dict[str, Any]]:
    kind = str(params.get("leaf_kind", "broad"))
    per = int(params.get("leaves_per_tip", 4))
    scale = float(params.get("leaf_scale", 1.0))
    spread = 0.42 if kind == "broad" else 0.28
    leaves: List[Dict[str, Any]] = []
    # Cap total cards so recipes stay light for lazy streaming.
    max_leaves = int(params.get("max_leaves", 520 if kind == "broad" else 640))
    for tip in tips:
        cluster = per if rng.bool(0.7) else max(2, per - 2)
        for _ in range(cluster):
            if len(leaves) >= max_leaves:
                return leaves
            r = spread * math.sqrt(rng.float(0.0, 1.0))
            az = rng.float(0.0, math.tau)
            leaves.append(
                {
                    "x": round(tip[0] + math.cos(az) * r, 4),
                    "y": round(tip[1] + rng.float(-0.2, 0.45), 4),
                    "z": round(tip[2] + math.sin(az) * r, 4),
                    "yaw": round(rng.float(0.0, math.tau), 4),
                    "pitch": round(rng.float(-0.85, 0.55), 4),
                    "roll": round(rng.float(-0.5, 0.5), 4),
                    "scale": round(scale * rng.float(0.65, 1.25), 3),
                    "kind": kind,
                }
            )
    return leaves
