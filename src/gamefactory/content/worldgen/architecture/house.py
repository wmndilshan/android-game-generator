"""Owned rural/house building generator.

Produces a building recipe with footprint, rooms, walls (exterior/interior),
true door/window openings, roof, and simple indoor furniture.

Inspired by architecture-studio IR ideas (rooms/walls/openings); implemented
from scratch for Game Factory — no reference source copied.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from gamefactory.content.worldgen.architecture.types import Rect
from gamefactory.content.worldgen.rng import SeededRNG

WALL_T = 0.18
CEIL_H = 2.7
DOOR_W, DOOR_H = 1.1, 2.15
WIN_W, WIN_H, WIN_SILL = 1.15, 1.25, 0.9


def generate_house(seed: int, style: str = "cottage") -> Dict[str, Any]:
    rng = SeededRNG(f"house:{seed}:{style}")
    if style == "cabin":
        width, depth = rng.float(7.5, 9.5), rng.float(6.5, 8.0)
        roof = "gable"
    elif style == "farmhouse":
        width, depth = rng.float(11.0, 14.0), rng.float(8.5, 11.0)
        roof = "hip" if rng.bool(0.45) else "gable"
    else:  # cottage
        width, depth = rng.float(8.5, 11.0), rng.float(7.0, 9.5)
        roof = "gable"

    footprint: Rect = {"x": 0.0, "z": 0.0, "width": round(width, 2), "depth": round(depth, 2)}
    rooms = _layout_rooms(footprint, rng, style)
    walls = _walls_from_footprint(footprint, rooms)
    facade = _pick_house_facade(rng, style)
    openings = _place_openings(walls, rooms, rng, facade)
    furniture = _place_furniture(rooms, rng)
    exteriors = {
        "cabin": ["#8a6a4a", "#6e5438", "#9a7a55"],
        "farmhouse": ["#d8cfc0", "#c4b8a8", "#e0d6c4", "#b8a898"],
        "cottage": ["#c9b39a", "#d2c4b0", "#b89a7a", "#cfc6a8"],
    }
    roofs = ["#5a4034", "#4a4a4c", "#6a4538", "#3d3f44"]
    return {
        "id": f"house_{style}_{seed}",
        "kind": "house",
        "style": style,
        "seed": seed,
        "footprint": footprint,
        "wall_thickness": WALL_T,
        "interior_height": CEIL_H,
        "rooms": rooms,
        "walls": walls,
        "openings": openings,
        "roof": {
            "kind": roof,
            "overhang": round(rng.float(0.3, 0.65), 2),
            "pitch": round(rng.float(0.4, 0.82), 2),
            "chimney": rng.bool(0.55),
        },
        "facade": facade,
        "furniture": furniture,
        "palette": {
            "exterior": rng.pick(exteriors.get(style, exteriors["cottage"])),
            "interior": "#efe6d6",
            "floor": "#b08968",
            "roof": rng.pick(roofs),
            "trim": "#f4efe6",
        },
        "wall_material": "plaster" if style != "cabin" else "wood",
        "roof_material": "roof",
        "floor_material": "wood",
    }


def _pick_house_facade(rng: SeededRNG, style: str) -> Dict[str, Any]:
    layout = rng.pick(["two_pane", "three_pane", "shuttered"])
    if style == "cabin":
        layout = rng.pick(["two_pane", "shuttered"])
    porch_depth = round(rng.float(0.5, 1.25), 2)
    return {
        "window_layout": layout,
        "door_style": rng.pick(["centered", "offset_left", "offset_right"]),
        "porch_depth": porch_depth,
        "porch_width": round(rng.float(1.6, 2.8), 2),
        "porch_steps": rng.int(1, 3) if porch_depth >= 0.75 else rng.int(1, 2),
        "porch_posts": rng.bool(0.65 if style != "cabin" else 0.35),
        "door_trim": round(rng.float(0.04, 0.11), 3),
        "window_mullion": rng.pick(["cross", "vertical", "none"]),
        "belt_course": rng.bool(0.3 if style == "cottage" else 0.15),
        "quoins": rng.bool(0.35 if style == "farmhouse" else 0.2),
        "cornice": rng.bool(0.45),
        "cornice_layers": rng.int(2, 3),
    }


def _layout_rooms(fp: Rect, rng: SeededRNG, style: str) -> List[Dict[str, Any]]:
    """Split footprint into a small set of axis-aligned rooms (indoor plan)."""
    w, d = fp["width"], fp["depth"]
    inset = WALL_T
    ix, iz = inset, inset
    iw, id_ = w - 2 * inset, d - 2 * inset
    rooms: List[Dict[str, Any]] = []

    if style == "cabin" or iw < 7.5:
        # One main room + tiny storage.
        split = iw * rng.float(0.72, 0.82)
        rooms.append(_room("living-1", "living", "Living", ix, iz, split, id_))
        rooms.append(_room("storage-1", "storage", "Storage", ix + split, iz, iw - split, id_))
        return rooms

    # Living across the front, kitchen + bedroom at the back, hallway spine.
    hall_w = 1.35
    front_d = id_ * rng.float(0.42, 0.5)
    rooms.append(_room("living-1", "living", "Living Room", ix, iz, iw, front_d))
    back_z = iz + front_d
    back_d = id_ - front_d
    # Hallway down the middle of the back.
    mid = iw * 0.5 - hall_w * 0.5
    rooms.append(_room("hall-1", "hallway", "Hall", ix + mid, back_z, hall_w, back_d))
    left_w = mid
    right_w = iw - mid - hall_w
    if rng.bool(0.55):
        rooms.append(_room("kitchen-1", "kitchen", "Kitchen", ix, back_z, left_w, back_d))
        rooms.append(_room("bedroom-1", "bedroom", "Bedroom", ix + mid + hall_w, back_z, right_w, back_d))
    else:
        rooms.append(_room("bedroom-1", "bedroom", "Bedroom", ix, back_z, left_w, back_d))
        rooms.append(_room("kitchen-1", "kitchen", "Kitchen", ix + mid + hall_w, back_z, right_w, back_d))
    if style == "farmhouse" and back_d > 3.2:
        # Carve a bathroom from bedroom corner.
        bed = next(r for r in rooms if r["type"] == "bedroom")
        bw, bd = 1.7, min(2.2, bed["rect"]["depth"] * 0.55)
        rooms.append(
            _room(
                "bath-1",
                "bathroom",
                "Bath",
                bed["rect"]["x"] + bed["rect"]["width"] - bw,
                bed["rect"]["z"] + bed["rect"]["depth"] - bd,
                bw,
                bd,
            )
        )
        bed["rect"]["width"] = max(2.2, bed["rect"]["width"] - bw)
    return rooms


def _room(rid: str, rtype: str, label: str, x: float, z: float, w: float, d: float) -> Dict[str, Any]:
    return {
        "id": rid,
        "type": rtype,
        "label": label,
        "rect": {"x": round(x, 3), "z": round(z, 3), "width": round(w, 3), "depth": round(d, 3)},
        "floor_finish": {"living": "wood", "bedroom": "wood", "kitchen": "tile", "bathroom": "tile", "hallway": "wood", "storage": "concrete"}.get(rtype, "wood"),
        "elevation": 0.0,
        "interior_height": CEIL_H,
    }


def _walls_from_footprint(fp: Rect, rooms: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    walls: List[Dict[str, Any]] = []
    # Exterior ring (centerline on footprint edge).
    x0, z0, x1, z1 = 0.0, 0.0, fp["width"], fp["depth"]
    exteriors = [
        ("ext-s", x0, z0, x1, z0, "s"),
        ("ext-n", x0, z1, x1, z1, "n"),
        ("ext-w", x0, z0, x0, z1, "w"),
        ("ext-e", x1, z0, x1, z1, "e"),
    ]
    for wid, ax, az, bx, bz, outward in exteriors:
        walls.append(
            {
                "id": wid,
                "kind": "exterior",
                "x1": ax,
                "z1": az,
                "x2": bx,
                "z2": bz,
                "thickness": WALL_T,
                "height": CEIL_H,
                "base_y": 0.0,
                "outward": outward,
            }
        )

    # Interior walls from shared room edges (unique segments).
    seen = set()
    for room in rooms:
        r = room["rect"]
        edges = [
            (r["x"], r["z"], r["x"] + r["width"], r["z"]),
            (r["x"], r["z"] + r["depth"], r["x"] + r["width"], r["z"] + r["depth"]),
            (r["x"], r["z"], r["x"], r["z"] + r["depth"]),
            (r["x"] + r["width"], r["z"], r["x"] + r["width"], r["z"] + r["depth"]),
        ]
        for ax, az, bx, bz in edges:
            # Skip if coincides with exterior.
            if _on_exterior(ax, az, bx, bz, fp):
                continue
            key = _edge_key(ax, az, bx, bz)
            if key in seen:
                continue
            seen.add(key)
            walls.append(
                {
                    "id": f"int-{len(walls)}",
                    "kind": "interior",
                    "x1": round(ax, 3),
                    "z1": round(az, 3),
                    "x2": round(bx, 3),
                    "z2": round(bz, 3),
                    "thickness": WALL_T * 0.85,
                    "height": CEIL_H,
                    "base_y": 0.0,
                }
            )
    return walls


def _on_exterior(ax: float, az: float, bx: float, bz: float, fp: Rect) -> bool:
    eps = 0.05
    if abs(az - bz) < eps and (abs(az) < eps or abs(az - fp["depth"]) < eps):
        return True
    if abs(ax - bx) < eps and (abs(ax) < eps or abs(ax - fp["width"]) < eps):
        return True
    return False


def _edge_key(ax: float, az: float, bx: float, bz: float) -> Tuple:
    a = (round(ax, 2), round(az, 2))
    b = (round(bx, 2), round(bz, 2))
    return (a, b) if a <= b else (b, a)


def _place_openings(
    walls: List[Dict[str, Any]],
    rooms: List[Dict[str, Any]],
    rng: SeededRNG,
    facade: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    openings: List[Dict[str, Any]] = []
    facade = facade or {}
    # Front door on south exterior.
    south = next(w for w in walls if w["id"] == "ext-s")
    slen = abs(south["x2"] - south["x1"])
    door_style = str(facade.get("door_style", "centered"))
    if door_style == "offset_left":
        door_off = slen * rng.float(0.3, 0.38)
    elif door_style == "offset_right":
        door_off = slen * rng.float(0.62, 0.72)
    else:
        door_off = slen * 0.5
    door_off = max(DOOR_W * 0.55, min(slen - DOOR_W * 0.55, door_off))
    openings.append(
        {
            "id": "door-0",
            "kind": "door",
            "wall_id": "ext-s",
            "offset": round(door_off, 3),
            "width": DOOR_W,
            "height": DOOR_H,
            "sill": 0.0,
            "trim": float(facade.get("door_trim", 0.05)),
        }
    )
    layout = str(facade.get("window_layout", "two_pane"))
    shuttered = layout == "shuttered"
    # Front wall window variants driven by facade layout.
    if layout == "three_pane":
        front_offsets = (0.18, 0.5, 0.82)
        front_widths = (WIN_W * 0.85, WIN_W * 0.75, WIN_W * 0.85)
    else:
        front_offsets = (0.22, 0.78)
        front_widths = (WIN_W, WIN_W)
    for i, (t, ww) in enumerate(zip(front_offsets, front_widths)):
        offset = slen * t
        if abs(offset - door_off) < DOOR_W * 0.7 + ww * 0.5:
            continue
        op: Dict[str, Any] = {
            "id": f"win-ext-s-{i}",
            "kind": "window",
            "wall_id": "ext-s",
            "offset": round(offset, 3),
            "width": round(ww, 3),
            "height": WIN_H,
            "sill": WIN_SILL,
        }
        if shuttered:
            op["shutters"] = True
        openings.append(op)
    # Side / back exterior windows.
    for wall in walls:
        if wall["kind"] != "exterior" or wall["id"] == "ext-s":
            continue
        length = math.hypot(wall["x2"] - wall["x1"], wall["z2"] - wall["z1"])
        count = 1 if length < 7 else 2
        for i in range(count):
            t = (i + 1) / (count + 1)
            openings.append(
                {
                    "id": f"win-{wall['id']}-{i}",
                    "kind": "window",
                    "wall_id": wall["id"],
                    "offset": round(length * t, 3),
                    "width": WIN_W,
                    "height": WIN_H,
                    "sill": WIN_SILL,
                }
            )

    # Interior doors between adjacent rooms.
    living = next((r for r in rooms if r["type"] == "living"), None)
    for room in rooms:
        if room["type"] in ("living",) or living is None:
            continue
        wall = _shared_wall(living["rect"], room["rect"])
        if wall is None:
            # Try hallway.
            hall = next((r for r in rooms if r["type"] == "hallway"), None)
            if hall:
                wall = _shared_wall(hall["rect"], room["rect"])
        if wall is None:
            continue
        wid = _match_wall_id(walls, wall)
        if wid is None:
            continue
        ax, az, bx, bz = wall
        length = math.hypot(bx - ax, bz - az)
        openings.append(
            {
                "id": f"door-{room['id']}",
                "kind": "door",
                "wall_id": wid,
                "offset": round(length * 0.5, 3),
                "width": 0.8,
                "height": DOOR_H,
                "sill": 0.0,
            }
        )
    return openings


def _shared_wall(a: Rect, b: Rect):
    eps = 0.08
    # Vertical adjacency.
    if abs((a["x"] + a["width"]) - b["x"]) < eps:
        z0 = max(a["z"], b["z"])
        z1 = min(a["z"] + a["depth"], b["z"] + b["depth"])
        if z1 - z0 > 0.8:
            return (a["x"] + a["width"], z0, a["x"] + a["width"], z1)
    if abs((b["x"] + b["width"]) - a["x"]) < eps:
        z0 = max(a["z"], b["z"])
        z1 = min(a["z"] + a["depth"], b["z"] + b["depth"])
        if z1 - z0 > 0.8:
            return (a["x"], z0, a["x"], z1)
    # Horizontal adjacency.
    if abs((a["z"] + a["depth"]) - b["z"]) < eps:
        x0 = max(a["x"], b["x"])
        x1 = min(a["x"] + a["width"], b["x"] + b["width"])
        if x1 - x0 > 0.8:
            return (x0, a["z"] + a["depth"], x1, a["z"] + a["depth"])
    if abs((b["z"] + b["depth"]) - a["z"]) < eps:
        x0 = max(a["x"], b["x"])
        x1 = min(a["x"] + a["width"], b["x"] + b["width"])
        if x1 - x0 > 0.8:
            return (x0, a["z"], x1, a["z"])
    return None


def _match_wall_id(walls: List[Dict[str, Any]], edge) -> str | None:
    ax, az, bx, bz = edge
    for w in walls:
        if w["kind"] != "interior":
            continue
        if abs(w["x1"] - ax) < 0.12 and abs(w["z1"] - az) < 0.12 and abs(w["x2"] - bx) < 0.12 and abs(w["z2"] - bz) < 0.12:
            return w["id"]
        if abs(w["x1"] - bx) < 0.12 and abs(w["z1"] - bz) < 0.12 and abs(w["x2"] - ax) < 0.12 and abs(w["z2"] - az) < 0.12:
            return w["id"]
    return None


def _place_furniture(rooms: List[Dict[str, Any]], rng: SeededRNG) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for room in rooms:
        r = room["rect"]
        cx = r["x"] + r["width"] * 0.5
        cz = r["z"] + r["depth"] * 0.5
        if room["type"] == "living":
            items.append(_furn("sofa", room["id"], cx, cz - r["depth"] * 0.18, 2.0, 0.85, 0.75, 0.0))
            items.append(_furn("table", room["id"], cx, cz + r["depth"] * 0.12, 1.1, 0.7, 0.45, rng.float(0, 0.2)))
            items.append(_furn("chair", room["id"], cx - 0.7, cz + r["depth"] * 0.12, 0.45, 0.45, 0.9, 0.2))
            items.append(_furn("chair", room["id"], cx + 0.7, cz + r["depth"] * 0.12, 0.45, 0.45, 0.9, -0.2))
        elif room["type"] == "bedroom":
            items.append(_furn("bed", room["id"], r["x"] + 1.2, r["z"] + r["depth"] * 0.55, 1.5, 2.0, 0.55, 0.0))
            items.append(_furn("shelf", room["id"], r["x"] + r["width"] - 0.45, cz, 0.4, 1.0, 1.6, 1.57))
        elif room["type"] == "kitchen":
            items.append(_furn("counter", room["id"], r["x"] + r["width"] * 0.5, r["z"] + 0.45, r["width"] * 0.7, 0.6, 0.9, 0.0))
            items.append(_furn("table", room["id"], cx, cz + 0.4, 1.0, 0.7, 0.45, 0.1))
            items.append(_furn("chair", room["id"], cx - 0.55, cz + 0.4, 0.45, 0.45, 0.9, 0.0))
        elif room["type"] == "storage":
            items.append(_furn("shelf", room["id"], cx, cz, 0.45, 1.2, 1.8, 0.0))
    return items


def _furn(kind: str, room_id: str, x: float, z: float, w: float, d: float, h: float, yaw: float) -> Dict[str, Any]:
    return {
        "kind": kind,
        "room_id": room_id,
        "x": round(x, 3),
        "z": round(z, 3),
        "width": round(w, 3),
        "depth": round(d, 3),
        "height": round(h, 3),
        "yaw": round(yaw, 3),
    }
