"""Urban building recipes: shops, townhouses, apartments, warehouses.

Owned IR (rooms/walls/openings) inspired by architecture-studio concepts —
implemented from scratch for city blocks, not a port.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from gamefactory.content.worldgen.rng import SeededRNG

WALL_T = 0.22
FLOOR_H = 3.05
DOOR_W, DOOR_H = 1.05, 2.2
SHOP_WIN_W, SHOP_WIN_H = 1.8, 2.0


PALETTES = {
    "shop": {
        "exterior": "#c4b8a8",
        "interior": "#f0ebe3",
        "floor": "#8a8680",
        "roof": "#4a4a4c",
        "trim": "#f5f2ea",
        "accent": "#2f5d8a",
    },
    "townhouse": {
        "exterior": "#b89a7a",
        "interior": "#efe6d6",
        "floor": "#a07850",
        "roof": "#5a4034",
        "trim": "#f2eee6",
        "accent": "#6b3f2a",
    },
    "apartment": {
        "exterior": "#9aa3ad",
        "interior": "#e8e6e2",
        "floor": "#6e6a66",
        "roof": "#3d3f44",
        "trim": "#eceff2",
        "accent": "#4a6fa5",
    },
    "warehouse": {
        "exterior": "#8b8f86",
        "interior": "#d8d4cc",
        "floor": "#5c5c58",
        "roof": "#3a3a38",
        "trim": "#cfcfc8",
        "accent": "#6a5a3a",
    },
}


def generate_urban_building(seed: int, style: str = "townhouse", *, lot_w: float = 8.0, lot_d: float = 10.0) -> Dict[str, Any]:
    rng = SeededRNG(f"urban:{seed}:{style}")
    if style == "shop":
        stories = 1 if rng.bool(0.35) else 2
        width = min(lot_w - 0.4, rng.float(6.5, max(6.6, lot_w - 0.6)))
        depth = min(lot_d - 0.4, rng.float(7.0, max(7.1, lot_d - 0.8)))
        roof = "flat"
    elif style == "apartment":
        stories = rng.int(3, 5)
        width = min(lot_w - 0.3, rng.float(9.0, max(9.1, lot_w - 0.4)))
        depth = min(lot_d - 0.3, rng.float(10.0, max(10.1, lot_d - 0.5)))
        roof = "flat"
    elif style == "warehouse":
        stories = 1
        width = min(lot_w - 0.3, rng.float(10.0, max(10.1, lot_w - 0.4)))
        depth = min(lot_d - 0.3, rng.float(12.0, max(12.1, lot_d - 0.5)))
        roof = "gable"
    else:  # townhouse
        stories = rng.int(2, 3)
        width = min(lot_w - 0.35, rng.float(5.8, max(5.9, lot_w - 0.5)))
        depth = min(lot_d - 0.35, rng.float(8.5, max(8.6, lot_d - 0.6)))
        roof = "gable" if rng.bool(0.55) else "flat"

    width, depth = round(width, 2), round(depth, 2)
    total_h = round(stories * FLOOR_H, 2)
    footprint = {"x": 0.0, "z": 0.0, "width": width, "depth": depth}
    # Tall shells stay exterior-only (faster + still reads as real city from street).
    exterior_only = style in ("apartment", "warehouse") or stories >= 4
    rooms = [] if exterior_only else _ground_rooms(footprint, rng, style)
    walls = _exterior_walls(footprint, total_h)
    if not exterior_only:
        walls.extend(_interior_walls(rooms, FLOOR_H))
    facade = _pick_facade(rng, style)
    openings = _urban_openings(walls, footprint, stories, style, rng, facade)
    furniture = [] if exterior_only else _urban_furniture(rooms, style, rng)
    palette = dict(PALETTES.get(style, PALETTES["townhouse"]))
    palette["exterior"] = _nudge_hex(palette["exterior"], rng)
    roof_spec = _pick_roof(rng, roof, style)
    return {
        "id": f"urban_{style}_{seed}",
        "kind": "urban",
        "style": style,
        "seed": seed,
        "stories": stories,
        "floor_height": FLOOR_H,
        "footprint": footprint,
        "wall_thickness": WALL_T,
        "interior_height": total_h,
        "rooms": rooms,
        "walls": walls,
        "openings": openings,
        "roof": roof_spec,
        "facade": facade,
        "furniture": furniture,
        "palette": palette,
        "urban": True,
        "exterior_only": exterior_only,
        "wall_material": {
            "shop": "plaster",
            "townhouse": "brick",
            "apartment": "concrete",
            "warehouse": "concrete",
        }.get(style, "brick"),
        "roof_material": "roof",
        "floor_material": "wood" if style == "townhouse" else "concrete",
    }


def _pick_facade(rng: SeededRNG, style: str) -> Dict[str, Any]:
    """Seed-driven front elevation variation (windows, door, cheap wall trim)."""
    layout = rng.pick(["two_pane", "three_pane", "shuttered"])
    if style == "shop":
        layout = rng.pick(["two_pane", "three_pane", "two_pane"])
    door_style = rng.pick(["centered", "offset_left", "offset_right"])
    porch_depth = round(rng.float(0.45, 1.15), 2)
    return {
        "window_layout": layout,
        "door_style": door_style,
        "porch_depth": porch_depth,
        "porch_width": round(rng.float(1.5, 2.6), 2),
        "porch_steps": rng.int(1, 3) if porch_depth >= 0.7 else rng.int(1, 2),
        "porch_posts": rng.bool(0.72 if style in ("townhouse", "shop") else 0.35),
        "door_trim": round(rng.float(0.04, 0.12), 3),
        "window_mullion": rng.pick(["cross", "vertical", "none"]),
        "belt_course": rng.bool(0.55 if style in ("townhouse", "apartment") else 0.35),
        "quoins": rng.bool(0.4 if style != "warehouse" else 0.15),
        "cornice": rng.bool(0.6 if style != "warehouse" else 0.25),
        "cornice_layers": rng.int(2, 3),
    }


def _pick_roof(rng: SeededRNG, kind: str, style: str) -> Dict[str, Any]:
    if kind == "flat":
        overhang = round(rng.float(0.12, 0.35), 2)
        pitch = 0.05
    else:
        overhang = round(rng.float(0.28, 0.62), 2)
        pitch = round(rng.float(0.32, 0.78), 2)
        if kind == "hip" and style == "warehouse":
            kind = "gable"
    return {
        "kind": kind,
        "overhang": overhang,
        "pitch": pitch,
        "chimney": rng.bool(0.45 if kind != "flat" else 0.12),
    }


def _nudge_hex(hex_colour: str, rng: SeededRNG) -> str:
    h = hex_colour.lstrip("#")
    if len(h) != 6:
        return hex_colour
    rgb = [int(h[i : i + 2], 16) for i in (0, 2, 4)]
    rgb = [max(30, min(230, c + rng.int(-18, 18))) for c in rgb]
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _ground_rooms(fp: Dict[str, float], rng: SeededRNG, style: str) -> List[Dict[str, Any]]:
    w, d = fp["width"], fp["depth"]
    inset = WALL_T
    ix, iz = inset, inset
    iw, id_ = w - 2 * inset, d - 2 * inset
    rooms: List[Dict[str, Any]] = []
    if style == "shop":
        rooms.append(_room("shop-1", "shop", "Shop Floor", ix, iz, iw, id_ * 0.72))
        rooms.append(_room("back-1", "storage", "Stock", ix, iz + id_ * 0.72, iw, id_ * 0.28))
    elif style == "warehouse":
        rooms.append(_room("hall-1", "storage", "Warehouse", ix, iz, iw, id_))
    elif style == "apartment":
        lobby_d = min(4.0, id_ * 0.35)
        rooms.append(_room("lobby-1", "hallway", "Lobby", ix, iz, iw, lobby_d))
        rooms.append(_room("mail-1", "storage", "Mail", ix, iz + lobby_d, iw * 0.35, id_ - lobby_d))
        rooms.append(_room("stair-1", "hallway", "Stairs", ix + iw * 0.35, iz + lobby_d, iw * 0.3, id_ - lobby_d))
        rooms.append(_room("util-1", "storage", "Utility", ix + iw * 0.65, iz + lobby_d, iw * 0.35, id_ - lobby_d))
    else:
        front = id_ * rng.float(0.4, 0.48)
        rooms.append(_room("living-1", "living", "Living", ix, iz, iw, front))
        rooms.append(_room("kitchen-1", "kitchen", "Kitchen", ix, iz + front, iw * 0.55, id_ - front))
        rooms.append(_room("hall-1", "hallway", "Hall", ix + iw * 0.55, iz + front, iw * 0.45, id_ - front))
    return rooms


def _room(rid: str, rtype: str, label: str, x: float, z: float, w: float, d: float) -> Dict[str, Any]:
    finish = {
        "shop": "tile",
        "storage": "concrete",
        "hallway": "tile",
        "living": "wood",
        "kitchen": "tile",
    }.get(rtype, "wood")
    return {
        "id": rid,
        "type": rtype,
        "label": label,
        "rect": {"x": round(x, 3), "z": round(z, 3), "width": round(w, 3), "depth": round(d, 3)},
        "floor_finish": finish,
        "elevation": 0.0,
        "interior_height": FLOOR_H,
    }


def _exterior_walls(fp: Dict[str, float], height: float) -> List[Dict[str, Any]]:
    x0, z0, x1, z1 = 0.0, 0.0, fp["width"], fp["depth"]
    exteriors = [
        ("ext-s", x0, z0, x1, z0, "s"),
        ("ext-n", x0, z1, x1, z1, "n"),
        ("ext-w", x0, z0, x0, z1, "w"),
        ("ext-e", x1, z0, x1, z1, "e"),
    ]
    walls = []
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
                "height": height,
                "base_y": 0.0,
                "outward": outward,
            }
        )
    return walls


def _interior_walls(rooms: List[Dict[str, Any]], height: float) -> List[Dict[str, Any]]:
    walls: List[Dict[str, Any]] = []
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
            key = tuple(sorted(((round(ax, 2), round(az, 2)), (round(bx, 2), round(bz, 2)))))
            if key in seen:
                continue
            # Skip near-exterior edges.
            if abs(az - bz) < 0.05 and (abs(az) < 0.08 or abs(ax) < 0.01):
                continue
            seen.add(key)
            # Only keep shared interior segments (not outer ring).
            if min(ax, bx) < 0.05 or min(az, bz) < 0.05:
                continue
            walls.append(
                {
                    "id": f"int-{len(walls)}",
                    "kind": "interior",
                    "x1": round(ax, 3),
                    "z1": round(az, 3),
                    "x2": round(bx, 3),
                    "z2": round(bz, 3),
                    "thickness": WALL_T * 0.8,
                    "height": height,
                    "base_y": 0.0,
                }
            )
    return walls


def _urban_openings(
    walls: List[Dict[str, Any]],
    fp: Dict[str, float],
    stories: int,
    style: str,
    rng: SeededRNG,
    facade: Dict[str, Any],
) -> List[Dict[str, Any]]:
    openings: List[Dict[str, Any]] = []
    south_len = fp["width"]
    door_w = DOOR_W * (1.5 if style == "shop" else 1.35)
    door_style = str(facade.get("door_style", "centered"))
    if door_style == "offset_left":
        door_off = south_len * rng.float(0.28, 0.36)
    elif door_style == "offset_right":
        door_off = south_len * rng.float(0.64, 0.74)
    else:
        door_off = south_len * (0.42 if style == "shop" else 0.5)
    door_off = max(door_w * 0.55, min(south_len - door_w * 0.55, door_off))
    openings.append(
        {
            "id": "door-front",
            "kind": "door",
            "wall_id": "ext-s",
            "offset": round(door_off, 3),
            "width": door_w,
            "height": DOOR_H,
            "sill": 0.0,
            "trim": float(facade.get("door_trim", 0.05)),
        }
    )
    openings.extend(_front_windows(south_len, door_off, door_w, style, facade, rng))

    for wall in walls:
        if wall["kind"] != "exterior":
            continue
        length = math.hypot(wall["x2"] - wall["x1"], wall["z2"] - wall["z1"])
        for story in range(stories):
            base = story * FLOOR_H
            # Ground-floor south openings already placed (door + facade windows).
            if wall["id"] == "ext-s" and story == 0 and style in ("shop", "townhouse", "apartment"):
                continue
            count = max(1, int(length / (2.4 if style == "apartment" else 2.8)))
            for i in range(count):
                t = (i + 1) / (count + 1)
                openings.append(
                    {
                        "id": f"win-{wall['id']}-s{story}-{i}",
                        "kind": "window",
                        "wall_id": wall["id"],
                        "offset": round(length * t + rng.float(-0.05, 0.05), 3),
                        "width": 1.05 if style != "warehouse" else 1.4,
                        "height": 1.25 if style != "warehouse" else 1.6,
                        "sill": round(base + (0.9 if style != "warehouse" else 1.2), 3),
                    }
                )
    openings.append(
        {
            "id": "door-int-0",
            "kind": "door",
            "wall_id": "int-0",
            "offset": 1.2,
            "width": 0.85,
            "height": DOOR_H,
            "sill": 0.0,
        }
    )
    return openings


def _front_windows(
    south_len: float,
    door_off: float,
    door_w: float,
    style: str,
    facade: Dict[str, Any],
    rng: SeededRNG,
) -> List[Dict[str, Any]]:
    """Front-wall window layouts: two-pane, three-pane, or shuttered."""
    layout = str(facade.get("window_layout", "two_pane"))
    shuttered = layout == "shuttered"
    door_lo = door_off - door_w * 0.5
    door_hi = door_off + door_w * 0.5
    windows: List[Dict[str, Any]] = []

    def _add(wid: str, offset: float, width: float, height: float, sill: float) -> None:
        # Keep openings clear of the enterable door jamb.
        half = width * 0.5
        if offset + half > door_lo - 0.15 and offset - half < door_hi + 0.15:
            return
        if offset - half < 0.25 or offset + half > south_len - 0.25:
            return
        op: Dict[str, Any] = {
            "id": wid,
            "kind": "window",
            "wall_id": "ext-s",
            "offset": round(offset, 3),
            "width": round(width, 3),
            "height": round(height, 3),
            "sill": round(sill, 3),
        }
        if shuttered:
            op["shutters"] = True
        windows.append(op)

    if style == "shop":
        if layout == "three_pane":
            _add("shop-win-a", south_len * 0.18, SHOP_WIN_W * 0.72, SHOP_WIN_H, 0.35)
            _add("shop-win-b", south_len * 0.55, SHOP_WIN_W * 0.55, SHOP_WIN_H * 0.9, 0.4)
            _add("shop-win-c", south_len * 0.82, SHOP_WIN_W * 0.72, SHOP_WIN_H, 0.35)
        else:
            # two_pane / shuttered: glass flanking or beside door.
            _add("shop-win-l", south_len * 0.2, SHOP_WIN_W * 0.85, SHOP_WIN_H, 0.35)
            _add("shop-win-r", south_len * 0.78, SHOP_WIN_W * 0.9, SHOP_WIN_H, 0.35)
        return windows

    sill = 0.95
    if layout == "three_pane":
        widths = (0.85, 0.75, 0.85)
        for i, t in enumerate((0.18, 0.5, 0.82)):
            _add(f"win-ext-s-g{i}", south_len * t + rng.float(-0.03, 0.03), widths[i], 1.15, sill)
    elif layout == "shuttered":
        _add("win-ext-s-g0", south_len * 0.22, 1.05, 1.2, sill)
        _add("win-ext-s-g1", south_len * 0.78, 1.05, 1.2, sill)
    else:  # two_pane
        _add("win-ext-s-g0", south_len * 0.22, 1.15, 1.25, sill)
        _add("win-ext-s-g1", south_len * 0.78, 1.15, 1.25, sill)
    return windows


def _urban_furniture(rooms: List[Dict[str, Any]], style: str, rng: SeededRNG) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for room in rooms:
        r = room["rect"]
        cx = r["x"] + r["width"] * 0.5
        cz = r["z"] + r["depth"] * 0.5
        if room["type"] == "shop":
            items.append(_furn("counter", room["id"], cx, r["z"] + 1.0, r["width"] * 0.7, 0.7, 1.0, 0.0))
            items.append(_furn("shelf", room["id"], r["x"] + 0.5, cz, 0.4, r["depth"] * 0.5, 1.8, 0.0))
            items.append(_furn("shelf", room["id"], r["x"] + r["width"] - 0.5, cz, 0.4, r["depth"] * 0.5, 1.8, 0.0))
        elif room["type"] == "living":
            items.append(_furn("sofa", room["id"], cx, cz - 0.5, 2.0, 0.85, 0.75, 0.0))
            items.append(_furn("table", room["id"], cx, cz + 0.7, 1.0, 0.6, 0.45, rng.float(0, 0.2)))
        elif room["type"] == "kitchen":
            items.append(_furn("counter", room["id"], cx, r["z"] + 0.45, r["width"] * 0.7, 0.6, 0.9, 0.0))
        elif room["type"] == "hallway" and "Lobby" in room["label"]:
            items.append(_furn("table", room["id"], cx, cz, 1.2, 0.6, 0.9, 0.0))
        elif room["type"] == "storage":
            items.append(_furn("shelf", room["id"], cx, cz, 0.5, min(2.0, r["depth"] * 0.6), 1.9, 0.0))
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
