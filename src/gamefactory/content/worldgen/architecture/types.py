"""Building recipe schema (owned IR inspired by architecture-studio concepts)."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, TypedDict


class Rect(TypedDict):
    x: float
    z: float
    width: float
    depth: float


RoomType = Literal["living", "bedroom", "kitchen", "hallway", "bathroom", "storage"]
WallKind = Literal["exterior", "interior"]
OpeningKind = Literal["door", "window"]
RoofKind = Literal["gable", "hip", "flat"]
FurnitureKind = Literal["table", "chair", "bed", "counter", "shelf", "sofa"]


def rect_area(r: Rect) -> float:
    return float(r["width"]) * float(r["depth"])
