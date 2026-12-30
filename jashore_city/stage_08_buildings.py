"""Stage 08 - Buildings: homes, shops, apartments, sheds and unfinished blocks.

Consumes the ParcelSpec list from Stage 07 and turns every plot into a
procedurally detailed structure: plinth, facade openings, balconies, shop
awnings, parapets, water tanks, stair heads, hip/tin roofs and construction
scaffolds. Geometry is batched into chunked meshes so hundreds of plots stay
manageable in the viewport.
"""
from __future__ import annotations

import math
import random
import time
from collections import Counter, defaultdict
from typing import Any, Callable, Iterable, Sequence

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403
from .stage_07_blocks import ParcelSpec, generate_parcels  # noqa: F401

FLOOR_HEIGHT = 3.15
PLINTH_HEIGHT = 0.42
WINDOW_BATCH_SIZE = 10

BUILDING_PALETTES: dict[str, dict[str, tuple[str, ...]]] = {
    "residential_low": {
        "wall": ("plaster_cream", "plaster_white", "plaster_peach", "plaster_mint", "plaster_sky",
                 "brick_red", "plaster_yellow"),
        "trim": ("concrete", "plaster_white", "concrete_dark"),
        "roof": ("roof_tile", "tin_roof", "roof_flat", "concrete"),
        "shutter": ("door_green", "door_wood", "wood_teal"),
    },
    "bungalow": {
        "wall": ("plaster_cream", "plaster_white", "plaster_peach", "plaster_mint"),
        "trim": ("plaster_white", "concrete", "door_wood"),
        "roof": ("roof_tile", "tin_roof"),
        "shutter": ("door_wood", "door_green"),
    },
    "residential_mid": {
        "wall": ("plaster_cream", "plaster_white", "plaster_peach", "plaster_mint", "plaster_sky",
                 "brick_red", "concrete"),
        "trim": ("concrete", "plaster_white", "concrete_dark"),
        "roof": ("roof_flat", "concrete"),
        "shutter": ("door_green", "door_wood", "metal_dark"),
    },
    "mixed_use": {
        "wall": ("plaster_cream", "plaster_white", "plaster_peach", "plaster_yellow", "plaster_sky",
                 "brick_red"),
        "trim": ("concrete", "plaster_white", "concrete_dark"),
        "roof": ("roof_flat", "concrete"),
        "shutter": ("metal_galvanized", "door_green", "shop_awning_blue"),
    },
    "commercial": {
        "wall": ("plaster_white", "concrete", "glass_blue", "plaster_sky", "plaster_cream", "glass_dark"),
        "trim": ("concrete_dark", "metal_dark", "concrete"),
        "roof": ("roof_flat", "concrete_dark"),
        "shutter": ("metal_galvanized", "glass_blue", "sign_blue"),
    },
    "shop_row": {
        "wall": ("plaster_cream", "plaster_white", "plaster_yellow", "plaster_peach", "brick_red"),
        "trim": ("concrete", "metal_dark", "concrete_dark"),
        "roof": ("roof_flat", "tin_roof"),
        "shutter": ("metal_galvanized", "door_green", "shop_awning_red"),
    },
    "tin_shed": {
        "wall": ("brick_dark", "brick_red", "tin_rust", "tin_roof"),
        "trim": ("metal_dark", "brick_dark"),
        "roof": ("tin_roof", "tin_rust"),
        "shutter": ("tin_rust", "metal_dark"),
    },
    "warehouse": {
        "wall": ("brick_dark", "concrete_dark", "tin_roof", "brick_red"),
        "trim": ("metal_dark", "concrete_dark"),
        "roof": ("tin_roof", "tin_rust"),
        "shutter": ("metal_galvanized", "tin_roof"),
    },
    "under_construction": {
        "wall": ("concrete", "brick_red", "concrete_dark"),
        "trim": ("concrete_dark", "brick_dark"),
        "roof": ("concrete",),
        "shutter": ("metal_dark",),
    },
}

SHOP_SIGN_PALETTE = ("sign_red", "sign_green", "sign_blue", "shop_awning_yellow", "shop_awning_red",
                     "shop_awning_green", "shop_awning_blue")
AWNING_PALETTE = ("shop_awning_red", "shop_awning_green", "shop_awning_blue", "shop_awning_yellow")
AC_UNITS = ("plaster_white", "metal_galvanized", "concrete")
ROOF_TANK_PALETTE = ("metal_galvanized", "plaster_white", "concrete")
CONSTRUCTION_BAMBOO = ("tree_trunk_pale", "sand_brown", "metal_dark")


# ---------------------------------------------------------------------------
# Local-space helpers
# ---------------------------------------------------------------------------
def _local_point(parcel: ParcelSpec, lx: float, ly: float, lz: float = 0.0) -> tuple[float, float, float]:
    wx, wy = parcel.local_to_world(lx, ly)
    return (wx, wy, parcel.z + lz)


def _local_box(mb: MeshBuilder, parcel: ParcelSpec, lx: float, ly: float, lz: float,
               size: tuple[float, float, float], material: str, top_mat: str | None = None,
               bottom: bool = False, taper: float = 1.0) -> None:
    wx, wy, wz = _local_point(parcel, lx, ly, lz)
    mb.add_box((wx, wy, wz + size[2] * 0.5), size, material, rot_z=parcel.rotation,
               top_mat=top_mat, bottom=bottom, taper=taper)


def _facade_box(mb: MeshBuilder, parcel: ParcelSpec, face: str, offset: float, along: float,
                height: float, width: float, depth: float, thickness: float, material: str,
                top_mat: str | None = None) -> None:
    """Place a thin panel on the front/back/left/right facade."""
    if face == "front":
        _local_box(mb, parcel, along, -offset, height, (width, thickness, depth), material, top_mat)
    elif face == "back":
        _local_box(mb, parcel, along, offset, height, (width, thickness, depth), material, top_mat)
    elif face == "left":
        _local_box(mb, parcel, -offset, along, height, (thickness, width, depth), material, top_mat)
    else:
        _local_box(mb, parcel, offset, along, height, (thickness, width, depth), material, top_mat)


def _facade_span(parcel: ParcelSpec, face: str) -> float:
    if face in ("front", "back"):
        return parcel.building_width
    return parcel.building_depth


def _facade_center_offset(parcel: ParcelSpec, face: str) -> float:
    if face in ("front", "back"):
        return parcel.building_depth * 0.5
    return parcel.building_width * 0.5


def _style_palette(style: str, rng: random.Random, parcel: ParcelSpec) -> dict[str, str]:
    pal = BUILDING_PALETTES.get(style, BUILDING_PALETTES["residential_low"])
    wall = rng.choice(pal["wall"])
    if parcel.seed % 5 == 0 and style not in ("commercial", "warehouse", "tin_shed"):
        wall = rng.choice(pal["wall"])
    roof = rng.choice(pal["roof"])
    if parcel.roof_type == "hip":
        roof = "roof_tile"
    elif parcel.roof_type == "gable":
        roof = rng.choice(("tin_roof", "roof_tile", "tin_rust"))
    elif parcel.roof_type == "tin_gable":
        roof = rng.choice(("tin_roof", "tin_rust"))
    return {
        "wall": wall, "trim": rng.choice(pal["trim"]), "roof": roof,
        "shutter": rng.choice(pal["shutter"]),
        "awning": rng.choice(AWNING_PALETTE), "sign": rng.choice(SHOP_SIGN_PALETTE),
        "glass": rng.choices(("glass_dark", "glass_blue"), weights=[70, 30], k=1)[0],
        "glass_lit": "glass_lit",
        "tank": rng.choice(ROOF_TANK_PALETTE),
    }


# ---------------------------------------------------------------------------
# Roof utilities
# ---------------------------------------------------------------------------
def _roof_parapet(mb: MeshBuilder, parcel: ParcelSpec, bw: float, bd: float, z_top: float,
                  material: str, height: float = 0.75) -> None:
    t = 0.20
    hx, hy = bw * 0.5 - t * 0.5, bd * 0.5 - t * 0.5
    for sy in (-1, 1):
        _local_box(mb, parcel, 0.0, sy * hy, z_top, (bw, t, height), material, "concrete" if material != "roof_tile" else material)
    for sx in (-1, 1):
        _local_box(mb, parcel, sx * hx, 0.0, z_top, (t, bd - 2 * t, height), material)


def _roof_parapet_open_front(mb: MeshBuilder, parcel: ParcelSpec, bw: float, bd: float, z_top: float,
                             material: str, height: float = 0.75) -> None:
    t = 0.20
    hx, hy = bw * 0.5 - t * 0.5, bd * 0.5 - t * 0.5
    _local_box(mb, parcel, 0.0, hy, z_top, (bw, t, height), material)
    _local_box(mb, parcel, -hx, 0.0, z_top, (t, bd - 2 * t, height), material)
    _local_box(mb, parcel, hx, 0.0, z_top, (t, bd - 2 * t, height), material)


def _rooftop_details(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
                     z_top: float, rng: random.Random, water_tank: bool = True) -> None:
    """Stair head, water tank on a steel stand, antenna and parapet AC units."""
    # Staircase head, offset to one side so the roof reads as a real terrace.
    sh_w = min(2.8, bw * 0.34)
    sh_d = min(2.6, bd * 0.30)
    sh_x = -bw * 0.5 + sh_w * 0.5 + 0.55
    sh_y = bd * 0.5 - sh_d * 0.5 - 0.65
    sh_h = 2.35
    _local_box(mb, parcel, sh_x, sh_y, z_top, (sh_w, sh_d, sh_h), pal["wall"], pal["trim"], bottom=True)
    _local_box(mb, parcel, sh_x, sh_y, z_top + sh_h - 0.12, (sh_w + 0.35, sh_d + 0.35, 0.14), pal["trim"], pal["trim"])
    _local_box(mb, parcel, sh_x, sh_y - sh_d * 0.5 - 0.04, z_top + 0.05, (0.85, 0.07, 1.95), "metal_dark")
    if rng.random() < 0.55:
        # Small arched-looking ventilator panel painted dark.
        _local_box(mb, parcel, sh_x, sh_y - sh_d * 0.5 - 0.06, z_top + 2.05, (0.7, 0.05, 0.24), "glass_dark")
    # Overhead water tank on four legs.
    if water_tank and bw > 7.0 and rng.random() < 0.78:
        tx = bw * 0.5 - 1.55
        ty = -bd * 0.5 + 1.45
        leg_h = 1.05
        tank_r = rng.uniform(0.62, 0.84)
        tank_h = rng.uniform(1.15, 1.5)
        for dx, dy in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            px, py = parcel.local_to_world(tx + dx * tank_r, ty + dy * tank_r)
            mb.add_tube([(px, py, z_top), (px, py, z_top + leg_h + 0.1)], 0.045, 5, "metal_dark")
        platform_z = z_top + leg_h
        _local_box(mb, parcel, tx, ty, platform_z, (tank_r * 2.1, tank_r * 2.1, 0.12), "metal_dark")
        wx, wy, wz = _local_point(parcel, tx, ty, platform_z + 0.12)
        mb.add_cylinder((wx, wy, wz), tank_r, tank_h, 12, pal["tank"], top_mat=pal["tank"], base=False)
        mb.add_cylinder((wx, wy, wz + tank_h), tank_r * 0.35, 0.15, 10, "metal_dark")
    # Antenna mast and a couple of short crossbars.
    if rng.random() < 0.5:
        ax, ay = bw * 0.35, bd * 0.32
        wx, wy = parcel.local_to_world(ax, ay)
        top = z_top + rng.uniform(2.6, 4.2)
        mb.add_tube([(wx, wy, z_top), (wx, wy, top)], 0.035, 5, "metal_dark")
        for k in range(3):
            hz = top - 0.35 - k * 0.30
            mb.add_tube([(wx - 0.34, wy, hz), (wx + 0.34, wy, hz)], 0.022, 4, "metal_dark")
    # A few AC condenser boxes against the parapet.
    for k in range(rng.randint(0, 2)):
        ax = rng.uniform(-bw * 0.30, bw * 0.30)
        ay = bd * 0.5 - 0.55
        _local_box(mb, parcel, ax, ay, z_top, (0.86, 0.34, 0.58), rng.choice(AC_UNITS),
                   top_mat="metal_dark")


def _roof_flat(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
               z_top: float, rng: random.Random, open_front: bool = False) -> None:
    _local_box(mb, parcel, 0.0, 0.0, z_top - 0.06, (bw + 0.28, bd + 0.28, 0.16), pal["roof"], "concrete")
    if open_front:
        _roof_parapet_open_front(mb, parcel, bw, bd, z_top + 0.10, pal["trim"])
    else:
        _roof_parapet(mb, parcel, bw, bd, z_top + 0.10, pal["trim"])
    _rooftop_details(mb, parcel, pal, bw, bd, z_top + 0.10, rng)


def _roof_pitched(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
                  z_top: float, rng: random.Random) -> None:
    """Hip or gable roof over a flat ceiling slab."""
    _local_box(mb, parcel, 0.0, 0.0, z_top - 0.05, (bw + 0.30, bd + 0.30, 0.15), "concrete")
    if parcel.roof_type == "gable":
        wx, wy = parcel.local_to_world(0.0, 0.0)
        rise = min(2.8, max(1.5, bd * 0.22))
        mb.add_roof_gable((wx, wy), bw, bd, z_top + 0.08, rise, pal["roof"],
                          rot_z=parcel.rotation, overhang=0.55)
        # Ridge cap and two thin barge boards.
        mb.add_tube([(*parcel.local_to_world(-bw * 0.5 - 0.45, 0.0), z_top + 0.08 + rise + 0.02),
                     (*parcel.local_to_world(bw * 0.5 + 0.45, 0.0), z_top + 0.08 + rise + 0.02)],
                    0.075, 5, "metal_dark")
    else:
        wx, wy = parcel.local_to_world(0.0, 0.0)
        rise = min(3.0, max(1.4, min(bw, bd) * 0.20))
        mb.add_roof_hip((wx, wy), bw, bd, z_top + 0.08, rise, pal["roof"],
                        rot_z=parcel.rotation, overhang=0.55, ridge_fraction=0.42)
        # Eave gutter strips front and back.
        for sy in (-1, 1):
            lx0, ly0 = -bw * 0.5 - 0.45, sy * (bd * 0.5 + 0.42)
            lx1, ly1 = bw * 0.5 + 0.45, sy * (bd * 0.5 + 0.42)
            mb.add_tube([(*parcel.local_to_world(lx0, ly0), z_top + 0.08),
                         (*parcel.local_to_world(lx1, ly1), z_top + 0.08)], 0.065, 5, "tin_roof")


def _roof_tin_shed(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
                   z_top: float, rng: random.Random) -> None:
    wx, wy = parcel.local_to_world(0.0, 0.0)
    rise = min(1.8, max(0.9, bd * 0.16))
    mb.add_roof_gable((wx, wy), bw, bd, z_top, rise, pal["roof"], rot_z=parcel.rotation,
                      overhang=0.45, thickness=0.10)
    # Corrugation ribs running along the slope, kept sparse for performance.
    ribs = max(3, int(bw / 1.15))
    for i in range(ribs + 1):
        rx = -bw * 0.5 - 0.35 + (bw + 0.70) * i / ribs
        for sy in (-1, 1):
            x0, y0 = parcel.local_to_world(rx, sy * (bd * 0.5 + 0.42))
            x1, y1 = parcel.local_to_world(rx, 0.0)
            mb.add_tube([(x0, y0, z_top + 0.035), (x1, y1, z_top + rise + 0.035)], 0.028, 4,
                        "tin_roof" if sy < 0 else "metal_dark")
    # Purlins under the eaves.
    for sy in (-1, 1):
        x0, y0 = parcel.local_to_world(-bw * 0.5, sy * (bd * 0.5 - 0.1))
        x1, y1 = parcel.local_to_world(bw * 0.5, sy * (bd * 0.5 - 0.1))
        mb.add_tube([(x0, y0, z_top - 0.05), (x1, y1, z_top - 0.05)], 0.07, 5, "metal_dark")


# ---------------------------------------------------------------------------
# Facade details
# ---------------------------------------------------------------------------
def _window_positions(span: float, count: int, margin: float = 1.0) -> list[float]:
    if count <= 0:
        return []
    usable = max(0.6, span - margin * 2.0)
    step = usable / count
    return [-usable * 0.5 + step * (i + 0.5) for i in range(count)]


def _add_window(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], face: str, span: float,
                offset: float, floor_index: int, along: float, floor_z: float, width: float,
                height: float, rng: random.Random, grille: bool = True) -> None:
    """Window assembly: sill, frame, glass, mullion and optional security grille."""
    z = floor_z + 1.02
    is_glass = pal["glass"] == pal["glass_lit"] or rng.random() < 0.12
    glass = pal["glass_lit"] if is_glass else pal["glass"]
    # Frame body is slightly larger than the glass.
    _facade_box(mb, parcel, face, offset + 0.035, along, z, width + 0.16, height + 0.16, 0.07,
                pal["trim"])
    _facade_box(mb, parcel, face, offset + 0.085, along, z + 0.02, width, height, 0.06, glass)
    # Horizontal mullion and centre vertical bar.
    _facade_box(mb, parcel, face, offset + 0.125, along, z + height * 0.08, width + 0.06, 0.06, 0.04,
                "window_frame")
    _facade_box(mb, parcel, face, offset + 0.125, along, z, 0.055, height, 0.04, "window_frame")
    # Projecting sill.
    _facade_box(mb, parcel, face, offset + 0.14, along, z - height * 0.5 - 0.10, width + 0.30, 0.09, 0.22,
                pal["trim"])
    # Security grille bars for lower floors.
    if grille and floor_index <= 1:
        bars = max(3, int(width / 0.32))
        for i in range(bars + 1):
            bx = along - width * 0.5 + width * i / bars
            _facade_box(mb, parcel, face, offset + 0.16, bx, z, 0.035, height + 0.08, 0.035, "metal_dark")
        for hz in (-0.35, 0.0, 0.35):
            _facade_box(mb, parcel, face, offset + 0.16, along, z + height * hz, width + 0.10, 0.035, 0.035,
                        "metal_dark")


def _add_balcony(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], along: float, floor_z: float,
                 width: float, depth: float = 1.05) -> None:
    """Projecting balcony on the front facade with slab, rails and support brackets."""
    y0 = -parcel.building_depth * 0.5
    slab_z = floor_z + 0.08
    _local_box(mb, parcel, along, y0 - depth * 0.5, slab_z, (width, depth, 0.14), "concrete", "concrete")
    # Front rail: top rail, bottom rail and vertical balusters.
    ry = y0 - depth + 0.05
    for hz in (0.55, 1.02):
        _local_box(mb, parcel, along, ry, slab_z + hz, (width, 0.06, 0.055), "metal_dark")
    bars = max(4, int(width / 0.30))
    for i in range(bars + 1):
        bx = along - width * 0.5 + width * i / bars
        _local_box(mb, parcel, bx, ry, slab_z + 0.14, (0.035, 0.035, 0.92), "metal_dark")
    # Side rails.
    for sx in (-1, 1):
        rx = along + sx * (width * 0.5 - 0.04)
        for hz in (0.55, 1.02):
            _local_box(mb, parcel, rx, y0 - depth * 0.5, slab_z + hz, (0.055, depth, 0.055), "metal_dark")
        _local_box(mb, parcel, rx, y0 - depth * 0.5, slab_z + 0.14, (0.055, depth, 0.14), pal["trim"])
    # Support brackets below the slab.
    for sx in (-1, 1):
        bx = along + sx * (width * 0.5 - 0.25)
        wx, wy = parcel.local_to_world(bx, y0 - depth * 0.55)
        mb.add_tube([(wx, wy, slab_z - 0.02), (*parcel.local_to_world(bx, y0 + 0.02), slab_z - 0.55)],
                    0.045, 5, "concrete_dark")


def _add_door(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], along: float, base_z: float,
              width: float = 1.08, height: float = 2.18, material: str | None = None) -> None:
    y0 = -parcel.building_depth * 0.5
    _facade_box(mb, parcel, "front", y0 + 0.04, along, base_z + height * 0.5 + 0.04, width + 0.22,
                height + 0.14, 0.08, "concrete_dark")
    _facade_box(mb, parcel, "front", y0 + 0.10, along, base_z + height * 0.5, width, height, 0.07,
                material or pal["shutter"])
    # Handle and inset panels.
    _facade_box(mb, parcel, "front", y0 + 0.14, along + width * 0.28, base_z + height * 0.50, 0.05, 0.24, 0.05,
                "brass")
    for k in range(2):
        _facade_box(mb, parcel, "front", y0 + 0.135, along, base_z + height * (0.30 + 0.38 * k), width * 0.62,
                    0.06, 0.04, "door_wood" if (material or pal["shutter"]) != "door_wood" else "metal_dark")
    # One step.
    _local_box(mb, parcel, along, y0 - 0.42, base_z - 0.04, (width + 0.65, 0.72, 0.16), "concrete", "concrete")


def _add_shop_front(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], base_z: float,
                    rng: random.Random, ground_height: float) -> None:
    """Ground-floor retail bay: rolling shutter, signboard and striped awning."""
    bw = parcel.building_width
    y0 = -parcel.building_depth * 0.5
    bays = max(1, int(bw / 4.2))
    bay_w = (bw - 0.7) / bays
    sign_z = base_z + 2.95
    # Main fascia signboard spanning all bays.
    sign_mat = pal["sign"]
    _facade_box(mb, parcel, "front", y0 + 0.10, 0.0, sign_z, bw - 0.15, 0.72, 0.16, sign_mat)
    # White lettering blocks, arranged like shop names (no real font glyphs).
    letter_count = max(3, int((bw - 0.15) / 0.55))
    for i in range(letter_count):
        lx = -(bw - 0.8) * 0.5 + i * 0.55 + rng.uniform(-0.04, 0.04)
        lw = rng.uniform(0.24, 0.38)
        if i % 6 == 5:
            continue
        _facade_box(mb, parcel, "front", y0 + 0.19, lx, sign_z + 0.02, lw, 0.30, 0.035, "sign_white")
    for bay in range(bays):
        bx = -bw * 0.5 + 0.35 + bay_w * (bay + 0.5)
        door_w = bay_w * 0.91
        # Shutter body with horizontal slat ridges.
        shutter_mat = pal["shutter"] if bay % 2 == 0 else "metal_galvanized"
        _facade_box(mb, parcel, "front", y0 + 0.05, bx, base_z + 1.20, door_w, 2.26, 0.08, "concrete_dark")
        _facade_box(mb, parcel, "front", y0 + 0.11, bx, base_z + 1.18, door_w - 0.16, 2.14, 0.07, shutter_mat)
        slats = 7
        for s in range(slats):
            sz = base_z + 0.22 + s * 0.30
            _facade_box(mb, parcel, "front", y0 + 0.15, bx, sz, door_w - 0.22, 0.045, 0.035, "metal_dark")
        # Sometimes a bay is open, showing a lit interior.
        if rng.random() < 0.30:
            _facade_box(mb, parcel, "front", y0 + 0.16, bx, base_z + 1.18, door_w - 0.26, 2.0, 0.035, "glass_lit")
        # Striped awning projecting over the footpath.
        aw = door_w + 0.30
        stripes = max(4, int(aw / 0.55))
        for s in range(stripes):
            sx = bx - aw * 0.5 + aw * (s + 0.5) / stripes
            sm = pal["awning"] if s % 2 == 0 else "plaster_white"
            _local_box(mb, parcel, sx, y0 - 0.62, base_z + 2.58, (aw / stripes + 0.01, 1.25, 0.07), sm,
                       sm, taper=1.0)
        # Front valance and two thin support struts.
        _local_box(mb, parcel, bx, y0 - 1.24, base_z + 2.45, (aw, 0.06, 0.26), pal["awning"])
        for sx in (-1, 1):
            px, py = parcel.local_to_world(bx + sx * (aw * 0.5 - 0.15), y0 - 1.05)
            mb.add_tube([(px, py, base_z + 2.48), (*parcel.local_to_world(bx + sx * (aw * 0.5 - 0.15), y0 - 0.02),
                                                   base_z + 3.02)], 0.032, 4, "metal_dark")
        # Low plinth under the shutter.
        _local_box(mb, parcel, bx, y0 - 0.25, base_z - 0.02, (door_w + 0.2, 0.6, 0.16), "concrete")


def _add_side_windows(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
                      z_base: float, floors: int, rng: random.Random, start_floor: int = 0,
                      density: float = 0.55) -> None:
    for face in ("left", "right", "back"):
        span = _facade_span(parcel, face)
        count = max(1, int(span / 3.6))
        positions = _window_positions(span, count, margin=1.15)
        offset = _facade_center_offset(parcel, face)
        for floor_index in range(start_floor, floors):
            floor_z = z_base + floor_index * FLOOR_HEIGHT
            for along in positions:
                if rng.random() > density:
                    continue
                w = rng.uniform(0.95, 1.30)
                h = rng.uniform(1.18, 1.62)
                _add_window(mb, parcel, pal, face, span, offset, floor_index, along, floor_z, w, h, rng,
                            grille=(face == "back" and floor_index <= 1))
            # A rear balcony on the upper floors of some homes.
            if face == "back" and floor_index >= 1 and rng.random() < 0.20:
                _add_rear_balcony(mb, parcel, pal, positions[0] if positions else 0.0, floor_z,
                                  min(2.3, span * 0.36))


def _add_rear_balcony(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], along: float,
                      floor_z: float, width: float) -> None:
    y0 = parcel.building_depth * 0.5
    depth = 0.80
    slab_z = floor_z + 0.08
    _local_box(mb, parcel, along, y0 + depth * 0.5, slab_z, (width, depth, 0.12), "concrete")
    for hz in (0.58, 1.02):
        _local_box(mb, parcel, along, y0 + depth - 0.04, slab_z + hz, (width, 0.05, 0.05), "metal_dark")
    bars = max(4, int(width / 0.32))
    for i in range(bars + 1):
        bx = along - width * 0.5 + width * i / bars
        _local_box(mb, parcel, bx, y0 + depth - 0.04, slab_z + 0.14, (0.03, 0.03, 0.9), "metal_dark")


def _add_grille_balcony_front(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], along: float,
                               floor_z: float, width: float) -> None:
    """Slim Juliet-style window grille, used on mid-rise residential floors."""
    y0 = -parcel.building_depth * 0.5
    z = floor_z + 1.02
    for sx in (-1, 1):
        _local_box(mb, parcel, along + sx * width * 0.5, y0 - 0.14, z, (0.045, 0.30, 1.55), "metal_dark")
    for hz in (-0.74, 0.0, 0.74):
        _local_box(mb, parcel, along, y0 - 0.27, z + hz, (width + 0.08, 0.045, 0.045), "metal_dark")
    bars = max(3, int(width / 0.22))
    for i in range(bars + 1):
        bx = along - width * 0.5 + width * i / bars
        _local_box(mb, parcel, bx, y0 - 0.27, z, (0.035, 0.035, 1.50), "metal_dark")
    _local_box(mb, parcel, along, y0 - 0.15, z - 0.82, (width + 0.18, 0.34, 0.09), "concrete")


# ---------------------------------------------------------------------------
# Building styles
# ---------------------------------------------------------------------------
def _building_shell(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
                    z_base: float, floors: int, rng: random.Random) -> float:
    """Plinth and main box; returns roof-level Z. Adds exterior corner bands."""
    _local_box(mb, parcel, 0.0, 0.0, 0.0, (bw + 0.32, bd + 0.32, PLINTH_HEIGHT), "concrete_dark",
               "concrete", bottom=True)
    total_h = floors * FLOOR_HEIGHT
    _local_box(mb, parcel, 0.0, 0.0, PLINTH_HEIGHT, (bw, bd, total_h), pal["wall"], pal["trim"], bottom=True)
    # Corner pilasters give the facades a clear edge line.
    for sx in (-1, 1):
        for sy in (-1, 1):
            _local_box(mb, parcel, sx * (bw * 0.5 - 0.13), sy * (bd * 0.5 - 0.13), PLINTH_HEIGHT,
                       (0.30, 0.30, total_h), pal["trim"])
    # Floor-wise string courses at the front corners / all around.
    if floors >= 2:
        for f in range(1, floors):
            zc = PLINTH_HEIGHT + f * FLOOR_HEIGHT - 0.04
            _local_box(mb, parcel, 0.0, -bd * 0.5 - 0.03, zc, (bw + 0.12, 0.08, 0.13), pal["trim"])
            _local_box(mb, parcel, 0.0, bd * 0.5 + 0.03, zc, (bw + 0.12, 0.08, 0.13), pal["trim"])
    return PLINTH_HEIGHT + total_h


def _build_residential(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = PLINTH_HEIGHT
    z_top = _building_shell(mb, parcel, pal, bw, bd, z_base, floors, rng)
    # Front facade: door + windows per floor.
    cols = max(2, int(bw / 3.3))
    xs = _window_positions(bw, cols, margin=1.05)
    door_col = cols // 2
    for col, along in enumerate(xs):
        if col == door_col:
            _add_door(mb, parcel, pal, along, z_base)
        else:
            _add_window(mb, parcel, pal, "front", bw, bd * 0.5, 0, along, z_base, 1.15, 1.42, rng)
        for f in range(1, floors):
            fz = z_base + f * FLOOR_HEIGHT
            _add_window(mb, parcel, pal, "front", bw, bd * 0.5, f, along, fz, 1.10, 1.48, rng)
    # Balcony on one or two upper floor columns.
    if floors >= 2:
        balcony_cols = [c for c in range(cols) if c != door_col]
        rng.shuffle(balcony_cols)
        for f in range(1, floors):
            if balcony_cols and rng.random() < 0.72:
                c = balcony_cols[f % len(balcony_cols)]
                _add_balcony(mb, parcel, pal, xs[c], z_base + f * FLOOR_HEIGHT, min(3.0, bw / cols * 0.88))
            elif rng.random() < 0.35:
                c = balcony_cols[(f + 1) % len(balcony_cols)] if balcony_cols else 0
                _add_grille_balcony_front(mb, parcel, pal, xs[c], z_base + f * FLOOR_HEIGHT, 1.22)
    _add_side_windows(mb, parcel, pal, bw, bd, z_base, floors, rng, start_floor=0, density=0.58)
    if parcel.roof_type == "flat":
        _roof_flat(mb, parcel, pal, bw, bd, z_top, rng)
    else:
        _roof_pitched(mb, parcel, pal, bw, bd, z_top, rng)


def _build_bungalow(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = PLINTH_HEIGHT + 0.18
    z_top = _building_shell(mb, parcel, pal, bw, bd, z_base, floors, rng)
    # Veranda: four square columns and a flat canopy across the front.
    veranda_d = min(2.15, bd * 0.30)
    y0 = -bd * 0.5
    canopy_z = z_base + FLOOR_HEIGHT - 0.18
    for sx in (-0.5, -0.18, 0.18, 0.5):
        cx = sx * (bw - 0.4)
        _local_box(mb, parcel, cx, y0 - veranda_d + 0.18, z_base - 0.08, (0.28, 0.28, canopy_z - z_base + 0.08),
                   "plaster_white", "concrete", bottom=True)
    _local_box(mb, parcel, 0.0, y0 - veranda_d * 0.5, canopy_z, (bw + 0.3, veranda_d + 0.2, 0.17), "concrete",
               "concrete")
    _local_box(mb, parcel, 0.0, y0 - veranda_d * 0.5, z_base - 0.10, (bw, veranda_d, 0.14), "sidewalk", "sidewalk")
    # Low parapet between veranda columns.
    for a, b in ((-0.5, -0.18), (-0.18, 0.18), (0.18, 0.5)):
        cx = (a + b) * 0.5 * (bw - 0.4)
        _local_box(mb, parcel, cx, y0 - veranda_d + 0.18, z_base + 0.36, (abs(b - a) * (bw - 0.4) - 0.35, 0.14, 0.82),
                   "plaster_white", "concrete")
    # Door and generous windows behind the veranda.
    cols = max(3, int(bw / 3.1))
    xs = _window_positions(bw, cols, margin=1.15)
    for i, along in enumerate(xs):
        if i == cols // 2:
            _local_box(mb, parcel, along, y0 - 0.04, z_base + 1.10, (1.30, 0.10, 2.22), "door_wood")
            _local_box(mb, parcel, along, y0 - 0.10, z_base + 1.12, (0.05, 0.06, 0.25), "brass")
        else:
            _add_window(mb, parcel, pal, "front", bw, bd * 0.5, 0, along, z_base, 1.45, 1.55, rng, grille=False)
    if floors >= 2:
        for along in xs:
            _add_window(mb, parcel, pal, "front", bw, bd * 0.5, 1, along, z_base + FLOOR_HEIGHT, 1.15, 1.45, rng)
    _add_side_windows(mb, parcel, pal, bw, bd, z_base, floors, rng, density=0.55)
    if parcel.roof_type == "flat":
        _roof_flat(mb, parcel, pal, bw, bd, z_top, rng, open_front=True)
    else:
        _roof_pitched(mb, parcel, pal, bw, bd, z_top, rng)
        # Small front-facing dormer hint on hip roofs.
        if parcel.roof_type == "hip" and bw > 8.0 and floors == 1:
            _local_box(mb, parcel, 0.0, -bd * 0.22, z_top + 0.85, (1.8, 1.0, 1.05), pal["wall"], pal["roof"])
            _local_box(mb, parcel, 0.0, -bd * 0.22 - 0.52, z_top + 1.02, (0.75, 0.05, 0.58), pal["glass"])


def _build_mixed_use(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str],
                     rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = PLINTH_HEIGHT
    z_top = _building_shell(mb, parcel, pal, bw, bd, z_base, floors, rng)
    _add_shop_front(mb, parcel, pal, z_base, rng, FLOOR_HEIGHT)
    # Upper floors are apartments: windows + balconies, starting above the shops.
    cols = max(2, int(bw / 3.4))
    xs = _window_positions(bw, cols, margin=1.05)
    for f in range(1, floors):
        fz = z_base + f * FLOOR_HEIGHT
        for c, along in enumerate(xs):
            _add_window(mb, parcel, pal, "front", bw, bd * 0.5, f, along, fz, 1.10, 1.48, rng)
        if rng.random() < 0.82:
            c = f % max(1, cols - 1)
            _add_balcony(mb, parcel, pal, xs[c], fz, min(3.1, bw / cols * 0.90))
    _add_side_windows(mb, parcel, pal, bw, bd, z_base, floors, rng, start_floor=1, density=0.48)
    # Exposed side stair on the right wall rising to the roof.
    _add_external_stair(mb, parcel, pal, bw, bd, z_base, floors)
    _roof_flat(mb, parcel, pal, bw, bd, z_top, rng)


def _add_external_stair(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], bw: float, bd: float,
                        z_base: float, floors: int) -> None:
    wall_x = bw * 0.5
    flight_w = 1.12
    run = 3.6
    rise_total = FLOOR_HEIGHT
    # One straight flight per floor with a landing, alternate direction each floor.
    for f in range(max(1, floors - 1)):
        z0 = z_base + f * FLOOR_HEIGHT + 0.15
        y_start = -bd * 0.5 + 0.7
        direction = 1 if f % 2 == 0 else -1
        y_base = y_start if direction > 0 else -y_start
        steps = 9
        for s in range(steps):
            t = s / steps
            sy = y_base + direction * run * t
            sz = z0 + rise_total * t
            _local_box(mb, parcel, wall_x + 0.62, sy, sz, (flight_w, run / steps + 0.02, 0.12), "concrete")
        # Landing slab at each level.
        ly = y_base + direction * (run + 0.55)
        _local_box(mb, parcel, wall_x + 0.62, ly, z0 + rise_total - 0.10, (flight_w, 1.2, 0.14), "concrete")
        # Outer handrail following the slope.
        points = []
        for s in range(steps + 1):
            t = s / steps
            px, py = parcel.local_to_world(wall_x + 1.18, y_base + direction * run * t)
            points.append((px, py, z0 + rise_total * t + 0.95))
        if len(points) >= 2:
            mb.add_tube(points, 0.035, 4, "metal_dark")
        for s in (0, steps):
            t = s / steps
            px, py = parcel.local_to_world(wall_x + 1.18, y_base + direction * run * t)
            mb.add_tube([(px, py, z0 + rise_total * t), (px, py, z0 + rise_total * t + 0.98)], 0.035, 4, "metal_dark")


def _build_commercial(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = PLINTH_HEIGHT
    z_top = _building_shell(mb, parcel, pal, bw, bd, z_base, floors, rng)
    _add_shop_front(mb, parcel, pal, z_base, rng, FLOOR_HEIGHT)
    # Curtain-wall ribbon windows and pilasters on the upper floors.
    cols = max(2, int(bw / 2.8))
    xs = _window_positions(bw, cols, margin=0.95)
    for f in range(1, floors):
        fz = z_base + f * FLOOR_HEIGHT
        for c, along in enumerate(xs):
            for face, span, offset in (("front", bw, bd * 0.5), ("back", bw, bd * 0.5)):
                _add_window(mb, parcel, pal, face, span, offset, f, along, fz, 1.34, 1.72, rng, grille=False)
        # Continuous spandrel band.
        _local_box(mb, parcel, 0.0, -bd * 0.5 - 0.05, fz + 2.72, (bw + 0.16, 0.11, 0.24), pal["trim"])
        _local_box(mb, parcel, 0.5 * bw, 0.0, fz + 2.56, (0.10, bd + 0.16, 0.24), pal["trim"])
    _add_side_windows(mb, parcel, pal, bw, bd, z_base, floors, rng, start_floor=1, density=0.46)
    # Roof-top sign frame on the facade edge.
    if floors >= 3 and rng.random() < 0.65:
        sy0 = -bd * 0.5 + 0.45
        for sx in (-bw * 0.32, bw * 0.32):
            wx, wy = parcel.local_to_world(sx, sy0)
            mb.add_tube([(wx, wy, z_top + 0.1), (wx, wy, z_top + 1.9)], 0.055, 5, "metal_dark")
        _local_box(mb, parcel, 0.0, sy0, z_top + 1.45, (bw * 0.68, 0.16, 1.05), pal["sign"], pal["sign"])
        _local_box(mb, parcel, 0.0, sy0 - 0.09, z_top + 1.45, (bw * 0.54, 0.04, 0.45), "sign_white")
    _roof_flat(mb, parcel, pal, bw, bd, z_top, rng)


def _build_shop_row(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = PLINTH_HEIGHT
    z_top = _building_shell(mb, parcel, pal, bw, bd, z_base, floors, rng)
    _add_shop_front(mb, parcel, pal, z_base, rng, FLOOR_HEIGHT)
    cols = max(2, int(bw / 3.6))
    xs = _window_positions(bw, cols, margin=1.05)
    for f in range(1, floors):
        fz = z_base + f * FLOOR_HEIGHT
        for along in xs:
            _add_window(mb, parcel, pal, "front", bw, bd * 0.5, f, along, fz, 1.02, 1.38, rng)
        if rng.random() < 0.45:
            _add_grille_balcony_front(mb, parcel, pal, xs[f % cols], fz, 1.30)
    _add_side_windows(mb, parcel, pal, bw, bd, z_base, floors, rng, start_floor=1, density=0.34)
    # Lightweight tin canopy over the roof edge, typical of small market rows.
    if rng.random() < 0.7:
        wx, wy = parcel.local_to_world(0.0, 0.0)
        mb.add_roof_gable((wx, wy), bw, bd * 0.92, z_top + 0.15, min(1.4, bd * 0.14), pal["roof"],
                          rot_z=parcel.rotation, overhang=0.55, thickness=0.08)
    else:
        _roof_flat(mb, parcel, pal, bw, bd, z_top, rng, open_front=True)


def _build_tin_shed(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = PLINTH_HEIGHT
    wall_h = floors * FLOOR_HEIGHT
    _local_box(mb, parcel, 0.0, 0.0, 0.0, (bw + 0.20, bd + 0.20, PLINTH_HEIGHT), "brick_dark", "concrete",
               bottom=True)
    # Half-brick lower wall and tin sheet upper wall with vertical ribs.
    brick_h = min(1.25, wall_h * 0.52)
    _local_box(mb, parcel, 0.0, 0.0, PLINTH_HEIGHT, (bw, bd, brick_h), "brick_red" if parcel.seed % 2 else "brick_dark",
               "brick_dark", bottom=True)
    sheet_mat = rng.choice(("tin_roof", "tin_rust"))
    _local_box(mb, parcel, 0.0, 0.0, PLINTH_HEIGHT + brick_h, (bw - 0.10, bd - 0.10, wall_h - brick_h),
               "tin_rust" if sheet_mat == "tin_rust" else "tin_roof", None, bottom=False)
    rib_count = max(4, int(bw / 1.35))
    for i in range(rib_count + 1):
        rx = -bw * 0.5 + bw * i / rib_count
        for face, off in (("front", bd * 0.5), ("back", bd * 0.5)):
            _facade_box(mb, parcel, face, off, rx, PLINTH_HEIGHT + brick_h + (wall_h - brick_h) * 0.5,
                        0.07, wall_h - brick_h, 0.06, "metal_dark")
    # Front door, small window and tin patch panel.
    y0 = -bd * 0.5
    _local_box(mb, parcel, -bw * 0.18, y0 - 0.10, PLINTH_HEIGHT + 1.03, (1.05, 0.09, 2.06), pal["shutter"])
    _facade_box(mb, parcel, "front", y0 + 0.07, bw * 0.22, PLINTH_HEIGHT + 1.62, 0.86, 0.68, 0.07, "glass_dark")
    _local_box(mb, parcel, bw * 0.22, y0 - 0.12, PLINTH_HEIGHT + 1.02, (1.0, 0.05, 0.78), "metal_dark")
    # Patchwork repair plate on one side.
    if rng.random() < 0.65:
        sx = rng.choice((-1, 1))
        _local_box(mb, parcel, sx * (bw * 0.5 + 0.015), rng.uniform(-bd * 0.2, bd * 0.2),
                   PLINTH_HEIGHT + brick_h + 0.55, (0.06, 1.8, 0.9),
                   "tin_rust" if sheet_mat == "tin_roof" else "tin_roof")
    _roof_tin_shed(mb, parcel, pal, bw, bd, PLINTH_HEIGHT + wall_h, rng)


def _build_warehouse(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd = parcel.building_width, parcel.building_depth
    wall_h = rng.uniform(5.2, 6.6)
    _local_box(mb, parcel, 0.0, 0.0, 0.0, (bw + 0.35, bd + 0.35, 0.45), "concrete_dark", "concrete", bottom=True)
    _local_box(mb, parcel, 0.0, 0.0, 0.45, (bw, bd, wall_h), pal["wall"], None, bottom=True)
    y0 = -bd * 0.5
    bays = max(2, int(bw / 6.0))
    bay_w = (bw - 1.0) / bays
    for bay in range(bays):
        bx = -bw * 0.5 + 0.5 + bay_w * (bay + 0.5)
        door_w = min(4.6, bay_w * 0.86)
        _facade_box(mb, parcel, "front", y0 + 0.07, bx, 0.45 + 1.95, door_w + 0.24, 3.9, 0.10, "concrete_dark")
        _facade_box(mb, parcel, "front", y0 + 0.13, bx, 0.45 + 1.92, door_w, 3.72, 0.09, pal["shutter"])
        for s in range(11):
            _facade_box(mb, parcel, "front", y0 + 0.18, bx, 0.68 + s * 0.32, door_w - 0.10, 0.05, 0.04, "metal_dark")
        # Loading dock bumper.
        _local_box(mb, parcel, bx, y0 - 0.30, 0.20, (door_w + 0.4, 0.55, 0.32), "concrete_dark")
        # High-level louvre vents.
        for sx in (-1, 1):
            _facade_box(mb, parcel, "front", y0 + 0.07, bx + sx * bay_w * 0.34, 4.7, 0.75, 0.55, 0.06, "metal_dark")
    # Clerestory vents along both side walls.
    for face in ("left", "right"):
        span = _facade_span(parcel, face)
        off = _facade_center_offset(parcel, face)
        for along in _window_positions(span, max(2, int(span / 6.5)), margin=1.4):
            _facade_box(mb, parcel, face, off + 0.06, along, 4.6, 1.3, 0.55, 0.07, "glass_dark")
    # Roof: shallow mono-pitch built from gable geometry with a wide span.
    wx, wy = parcel.local_to_world(0.0, 0.0)
    mb.add_roof_gable((wx, wy), bw, bd, 0.45 + wall_h, min(2.2, bw * 0.11), rng.choice(("tin_roof", "tin_rust")),
                      rot_z=parcel.rotation, overhang=0.65, thickness=0.11)
    # Column strips at bay lines.
    for i in range(bays + 1):
        cx = -bw * 0.5 + 0.5 * (0.0 if i == 0 else 1.0) + (bw - 1.0) * i / bays
        _facade_box(mb, parcel, "front", y0 + 0.03, cx, 0.45 + wall_h * 0.5, 0.34, wall_h, 0.20, "concrete_dark")


def _build_under_construction(mb: MeshBuilder, parcel: ParcelSpec, pal: dict[str, str], rng: random.Random) -> None:
    bw, bd, floors = parcel.building_width, parcel.building_depth, parcel.floors
    z_base = 0.28
    _local_box(mb, parcel, 0.0, 0.0, 0.0, (bw + 0.5, bd + 0.5, z_base), "concrete_dark", "concrete", bottom=True)
    cols_x = max(2, int(bw / 3.6) + 1)
    cols_y = max(2, int(bd / 3.6) + 1)
    xs = [-bw * 0.5 + 0.28 + (bw - 0.56) * i / (cols_x - 1) for i in range(cols_x)]
    ys = [-bd * 0.5 + 0.28 + (bd - 0.56) * i / (cols_y - 1) for i in range(cols_y)]
    col_dim = 0.32
    # Completed floors get slabs and block infill; the top floor is frame only.
    completed = max(0, floors - 1)
    for f in range(floors):
        zf = z_base + f * FLOOR_HEIGHT
        for cx in xs:
            for cy in ys:
                _local_box(mb, parcel, cx, cy, zf, (col_dim, col_dim, FLOOR_HEIGHT), "concrete", "concrete")
        if f < completed:
            _local_box(mb, parcel, 0.0, 0.0, zf + FLOOR_HEIGHT - 0.16, (bw, bd, 0.18), "concrete", "concrete")
            # Infill walls on front and back for the lower storeys.
            if f == 0 or rng.random() < 0.7:
                _local_box(mb, parcel, 0.0, -bd * 0.5 + 0.15, zf + FLOOR_HEIGHT - 0.16 - 1.36,
                           (bw - 0.4, 0.18, 2.45), "brick_red" if rng.random() < 0.7 else "brick_dark")
                if rng.random() < 0.75:
                    _local_box(mb, parcel, 0.0, bd * 0.5 - 0.15, zf + FLOOR_HEIGHT - 0.16 - 1.36,
                               (bw - 0.4, 0.18, 2.45), "brick_red")
    top_slab_z = z_base + completed * FLOOR_HEIGHT
    # Exposed top floor: column stubs and starter bars above the last slab.
    for cx in xs:
        for cy in ys:
            wx, wy = parcel.local_to_world(cx, cy)
            top_z = top_slab_z + (0.0 if completed == 0 else 0.0)
            stub_h = FLOOR_HEIGHT if completed == 0 else (1.1 + (hash01(parcel.ref, cx, cy) * 0.9))
            z_start = z_base + completed * FLOOR_HEIGHT - (FLOOR_HEIGHT if completed == 0 else 0.0)
            if completed == 0:
                # Ground columns already built; add thin starter bars only.
                bar_top = z_base + FLOOR_HEIGHT + stub_h
                mb.add_tube([(wx, wy - 0.06, bar_top), (wx, wy - 0.06, bar_top + 0.55)], 0.018, 4, "tin_rust")
                mb.add_tube([(wx, wy + 0.06, bar_top), (wx, wy + 0.06, bar_top + 0.70)], 0.018, 4, "tin_rust")
            else:
                _local_box(mb, parcel, cx, cy, z_start, (col_dim, col_dim, stub_h), "concrete")
                mb.add_tube([(wx, wy, z_start + stub_h), (wx, wy, z_start + stub_h + 0.70)], 0.025, 4, "tin_rust")
    # Bamboo scaffold on the front and one side.
    _add_scaffold(mb, parcel, bw, bd, z_base + completed * FLOOR_HEIGHT + 1.0)
    # Rubble pile and cement bags near the gate end of the plot.
    rubble_x = bw * 0.22
    rubble_y = -bd * 0.5 - 1.15
    _local_box(mb, parcel, rubble_x, rubble_y, 0.02, (2.2, 1.25, 0.42), "brick_dark", "brick_dark", taper=0.82)
    for k in range(3):
        _local_box(mb, parcel, rubble_x - 1.7 - k * 0.12, rubble_y + 0.15, 0.02, (0.55, 0.38, 0.20),
                   "sand_brown" if k % 2 == 0 else "concrete")
    # A simple sand mound.
    wx, wy = parcel.local_to_world(-bw * 0.28, -bd * 0.5 - 1.25)
    mb.add_cone((wx, wy, parcel.z + 0.02), 1.0, 0.62, 9, "sand_brown")


def _add_scaffold(mb: MeshBuilder, parcel: ParcelSpec, bw: float, bd: float, top_z: float) -> None:
    """Bamboo/steel scaffold: verticals, ledgers, transoms and diagonal braces."""
    front_y = -bd * 0.5 - 0.95
    bays = max(2, int(bw / 2.8))
    xs = [-bw * 0.5 + bw * i / bays for i in range(bays + 1)]
    levels = max(1, int(top_z / 2.35))
    # Front scaffold.
    for lx in xs:
        wx, wy = parcel.local_to_world(lx, front_y)
        mb.add_tube([(wx, wy, parcel.z), (wx, wy, parcel.z + top_z + 0.6)], 0.055, 6, "tree_trunk_pale")
        wx2, wy2 = parcel.local_to_world(lx, -bd * 0.5 - 0.18)
        mb.add_tube([(wx2, wy2, parcel.z), (wx2, wy2, parcel.z + top_z + 0.3)], 0.048, 6, "tree_trunk_pale")
    for level in range(levels + 1):
        lz = parcel.z + 0.25 + level * 2.25
        for ly, mat in ((front_y, "tree_trunk_pale"), (-bd * 0.5 - 0.18, "metal_dark")):
            a = parcel.local_to_world(xs[0], ly)
            b = parcel.local_to_world(xs[-1], ly)
            mb.add_tube([(a[0], a[1], lz), (b[0], b[1], lz)], 0.048, 5, mat)
        for lx in xs:
            a = parcel.local_to_world(lx, front_y)
            b = parcel.local_to_world(lx, -bd * 0.5 - 0.18)
            mb.add_tube([(a[0], a[1], lz), (b[0], b[1], lz)], 0.040, 5, "tree_trunk_pale")
        # Planks along the walking level.
        if level >= 1:
            for lx in xs[:-1]:
                c = parcel.local_to_world(lx + (xs[1] - xs[0]) * 0.5, front_y + 0.42)
                mb.add_box((c[0], c[1], lz + 0.065), (xs[1] - xs[0] - 0.08, 0.62, 0.085), "sand_brown",
                           rot_z=parcel.rotation, top_mat="sand_brown")
    # Diagonal braces, alternating direction per bay.
    for i in range(bays):
        for level in range(levels):
            z0 = parcel.z + 0.25 + level * 2.25
            z1 = z0 + 2.25
            x0, x1 = (xs[i], xs[i + 1]) if (i + level) % 2 == 0 else (xs[i + 1], xs[i])
            a = parcel.local_to_world(x0, front_y)
            b = parcel.local_to_world(x1, front_y)
            mb.add_tube([(a[0], a[1], z0), (b[0], b[1], z1)], 0.035, 5, "tree_trunk_pale")
    # Green construction safety netting hung over the outer front scaffold on some floors.
    for level in range(1, levels):
        z0 = parcel.z + 0.25 + level * 2.25
        _local_box(mb, parcel, 0.0, front_y - 0.10, z0 + 1.0, (bw * 0.62, 0.035, 1.85), "sign_green")


STYLE_BUILDERS: dict[str, Callable[[MeshBuilder, ParcelSpec, dict[str, str], random.Random], None]] = {
    "residential_low": _build_residential,
    "residential_mid": _build_residential,
    "bungalow": _build_bungalow,
    "mixed_use": _build_mixed_use,
    "commercial": _build_commercial,
    "shop_row": _build_shop_row,
    "tin_shed": _build_tin_shed,
    "warehouse": _build_warehouse,
    "under_construction": _build_under_construction,
}


# ---------------------------------------------------------------------------
# Main stage
# ---------------------------------------------------------------------------
def build_parcel_building(ctx: BuildContext, mb: MeshBuilder, parcel: ParcelSpec) -> str:
    rng = random.Random(parcel.seed * 7919 + 17)
    pal = _style_palette(parcel.style, rng, parcel)
    builder = STYLE_BUILDERS.get(parcel.style, _build_residential)
    try:
        builder(mb, parcel, pal, rng)
        return "ok"
    except Exception as exc:
        ctx.warn(f"Building on {parcel.ref} fell back to a simple box: {exc}")
        # Safe fallback: plain shell so the plot is never empty.
        w, d, h = parcel.building_width, parcel.building_depth, max(3.0, parcel.floors * FLOOR_HEIGHT)
        _local_box(mb, parcel, 0.0, 0.0, 0.0, (w + 0.3, d + 0.3, 0.4), "concrete_dark", "concrete", bottom=True)
        _local_box(mb, parcel, 0.0, 0.0, 0.4, (w, d, h), pal["wall"], "roof_flat", bottom=True)
        return "fallback"


def buildings_available(ctx: BuildContext) -> list[ParcelSpec]:
    if ctx.parcels:
        return list(ctx.parcels)
    parcels = generate_parcels(ctx)
    ctx.parcels = parcels
    return parcels


def build_buildings(ctx: BuildContext) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender is required to build buildings")
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "buildings")
    parcels = buildings_available(ctx)
    status_counts: Counter[str] = Counter()
    style_counts: Counter[str] = Counter()
    zone_counts: Counter[str] = Counter()
    floor_counts: Counter[str] = Counter()
    objects = []
    chunk_index = 0
    for start_index in range(0, len(parcels), WINDOW_BATCH_SIZE):
        chunk = parcels[start_index:start_index + WINDOW_BATCH_SIZE]
        mb = MeshBuilder(f"Buildings_{chunk_index:03d}")
        chunk_status = []
        for parcel in chunk:
            status = build_parcel_building(ctx, mb, parcel)
            status_counts[status] += 1
            style_counts[parcel.style] += 1
            zone_counts[parcel.zone] += 1
            floor_counts[str(parcel.floors)] += 1
            chunk_status.append(status)
        if mb.face_count() == 0:
            continue
        obj = mb.to_object(ctx, f"CityBuildings_{chunk_index:03d}", coll)
        if obj is not None:
            refs = [p.ref for p in chunk]
            tag_object(obj, ctx, layer="buildings", parcels=len(chunk), refs=",".join(refs[:6]) + ("..." if len(refs) > 6 else ""))
            objects.append(obj)
            ctx.count("buildings", sum(1 for s in chunk_status if s == "ok"))
            ctx.count("building_fallbacks", sum(1 for s in chunk_status if s == "fallback"))
            ctx.count("building_floors", sum(p.floors for p in chunk))
            ctx.count("shop_fronts", sum(1 for p in chunk if p.has_shop_front))
        chunk_index += 1
    ctx.extras["building_objects"] = objects
    ctx.extras["building_style_counts"] = dict(style_counts)
    result = {
        "buildings": len(parcels), "built_ok": status_counts.get("ok", 0),
        "fallbacks": status_counts.get("fallback", 0), "objects": len(objects),
        "styles": dict(style_counts), "zones": dict(zone_counts),
        "floors": dict(sorted(floor_counts.items(), key=lambda kv: int(kv[0]))),
        "shop_fronts": sum(1 for p in parcels if p.has_shop_front),
        "total_floor_area_m2": round(sum(p.building_width * p.building_depth * p.floors for p in parcels), 1),
        "seconds": round(time.perf_counter() - start, 3),
    }
    ctx.meta["buildings"] = result
    return result


# ---------------------------------------------------------------------------
# Reporting helpers used by Stage 19
# ---------------------------------------------------------------------------
def building_catalog() -> dict[str, list[str]]:
    return {style: sorted(pal["wall"]) for style, pal in BUILDING_PALETTES.items()}


def style_description(style: str) -> str:
    descriptions = {
        "residential_low": "One to three storey family house with plinth, grilles and roof terrace or tin roof.",
        "residential_mid": "Compact three to six storey apartment block with balconies and rooftop water tank.",
        "bungalow": "Single or double storey detached house with columned veranda and pitched roof.",
        "mixed_use": "Shops on the ground floor with apartments, balconies and external stair above.",
        "commercial": "Ribbon-windowed commercial block with signboard frame and shutters.",
        "shop_row": "Single-bay market row shops under a shallow tin roof.",
        "tin_shed": "Half-brick, half-corrugated tin workshop or dwelling with patch repairs.",
        "warehouse": "Tall loading-bay warehouse with rolling shutters and clerestory vents.",
        "under_construction": "Concrete frame with completed slabs, starter bars, bamboo scaffold and rubble.",
    }
    return descriptions.get(style, "Procedural plot building.")


def estimate_building_stats(ctx: BuildContext) -> dict[str, Any]:
    parcels = ctx.parcels or []
    total_area = sum(p.building_width * p.building_depth * p.floors for p in parcels)
    return {
        "plots": len(parcels),
        "gross_floor_area_m2": round(total_area, 1),
        "average_floors": round(sum(p.floors for p in parcels) / max(1, len(parcels)), 2),
        "estimated_residents": int(total_area / 34.0),
        "estimated_workers": int(sum(p.building_width * p.building_depth for p in parcels if p.has_shop_front) / 22.0),
    }


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_buildings(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
