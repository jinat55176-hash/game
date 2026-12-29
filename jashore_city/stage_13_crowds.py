"""Stage 13 - Crowds: low-poly pedestrians near markets, parks and busy roads."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

CLOTH_TOP = ("cloth_white", "cloth_blue", "cloth_red", "cloth_green", "cloth_yellow", "cloth_pink", "cloth_purple")
CLOTH_BOTTOM = ("cloth_white", "cloth_blue", "metal_dark", "terrain_soil", "cloth_green")
SKIN_TONES = ("skin", "skin", "skin_dark")


def _add_person(mb: MeshBuilder, x: float, y: float, z: float, heading: float, rng: random.Random,
                scale: float = 1.0, sitting: bool = False) -> None:
    c, s = math.cos(heading), math.sin(heading)
    top = rng.choice(CLOTH_TOP)
    bottom = rng.choice(CLOTH_BOTTOM)
    skin = rng.choice(SKIN_TONES)
    h = (1.68 if rng.random() < 0.5 else 1.58) * scale
    if sitting:
        h *= 0.68
    leg_h = h * 0.47
    torso_h = h * 0.34
    # Legs (two boxes slightly apart).
    for side in (-0.10, 0.10):
        lx = -side * s
        ly = side * c
        mb.add_box((x + lx, y + ly, z + leg_h * 0.5), (0.16 * scale, 0.18 * scale, leg_h), bottom, rot_z=heading)
    # Torso.
    mb.add_box((x, y, z + leg_h + torso_h * 0.5), (0.42 * scale, 0.25 * scale, torso_h), top, rot_z=heading,
               top_mat=top, bottom=True)
    # Arms: one hanging, one slightly swung for a walking pose.
    for idx, side in enumerate((-1, 1)):
        swing = (0.16 if idx == 0 else -0.14) * rng.uniform(0.5, 1.2)
        lx = -side * 0.285 * scale * c - swing * s
        ly = side * 0.285 * scale * s + swing * c
        mb.add_box((x + lx, y + ly, z + leg_h + torso_h * 0.48),
                   (0.13 * scale, 0.13 * scale, torso_h * 0.88), top, rot_z=heading)
    # Head and optional hair/dupatta cap.
    mb.add_sphere((x, y, z + leg_h + torso_h + 0.145 * scale), 0.14 * scale, 7, 5, skin)
    if rng.random() < 0.52:
        mb.add_sphere((x, y, z + leg_h + torso_h + 0.19 * scale), 0.145 * scale, 7, 4, "metal_dark",
                      scale=(1.0, 1.0, 0.62))
    if rng.random() < 0.20:
        # Shoulder bag.
        bx, by = x - 0.31 * c * scale - 0.05 * s, y - 0.31 * s * scale + 0.05 * c
        mb.add_box((bx, by, z + leg_h + torso_h * 0.36), (0.22 * scale, 0.14 * scale, 0.30 * scale),
                   rng.choice(("metal_dark", "sand_brown", "sign_red")), rot_z=heading)


def _spawn_ok(city: CityData, x: float, y: float) -> bool:
    if not city.in_bounds(x, y, -30.0) or city.is_water(x, y, 4.0):
        return False
    if city.distance_to_river(x, y, 200.0) < RIVER_HALF_WIDTH + 6.0:
        return False
    return True


def build_crowds(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "crowd")
    city = ctx.data
    density = clamp(float(ctx.settings.crowd_density), 0.0, 1.5)
    target = int(round(260 * density))
    rng = seeded_rng("crowds", city.manifest.get("version", ""), ctx.settings.seed)
    if target <= 0:
        ctx.meta["crowds"] = {"people": 0}
        return ctx.meta["crowds"]
    # Focal places: markets, parks, transport hubs and worship buildings get denser groups.
    focal = [h for h in city.heroes if h.get("category") in ("market", "park", "transport", "worship", "cinema")]
    focal_groups = max(1, min(len(focal), target // 30))
    spots: list[tuple[float, float, bool]] = []
    for hero in focal[:focal_groups]:
        hx, hy = float(hero["x"]), float(hero["y"])
        radius = 34.0 if hero.get("category") == "market" else 24.0
        for _ in range(24):
            a, r = rng.uniform(0, math.tau), rng.uniform(8.0, radius)
            x, y = hx + math.cos(a) * r, hy + math.sin(a) * r
            if _spawn_ok(city, x, y):
                spots.append((x, y, rng.random() < 0.18))
    # Footpaths along major roads fill the remaining count.
    roads = [r for r in city.roads if int(r.get("rank", 9)) <= 4 and len(r.get("points") or []) >= 2
             and float(r.get("length_m", 0.0)) > 35.0]
    rng.shuffle(roads)
    for road in roads:
        if len(spots) >= target:
            break
        pts = dedupe_polyline(road.get("points") or [])
        total = polyline_length(pts)
        if total < 30.0:
            continue
        for _ in range(rng.randint(1, 4)):
            if len(spots) >= target:
                break
            d = rng.uniform(5.0, total - 5.0)
            pos, tangent = sample_polyline(pts, d)
            side = rng.choice((-1, 1))
            off = rng.uniform(6.0, 10.0) * side
            x, y = pos[0] - tangent[1] * off, pos[1] + tangent[0] * off
            if _spawn_ok(city, x, y):
                spots.append((x, y, False))
    spots = spots[:target]
    objects = []
    # Group pedestrians in small clusters into chunked meshes to limit object count.
    chunk_size = 45
    for c0 in range(0, len(spots), chunk_size):
        chunk = spots[c0:c0 + chunk_size]
        mb = MeshBuilder(f"Crowd_{c0 // chunk_size:02d}")
        for x, y, sitting in chunk:
            z = max(0.0, terrain_elevation(city, x, y, include_ponds=False)) + 0.08
            heading = rng.uniform(0, math.tau)
            _add_person(mb, x, y, z, heading, rng, scale=rng.uniform(0.92, 1.06), sitting=sitting)
        obj = mb.to_object(ctx, f"CityCrowd_{c0 // chunk_size:02d}", coll)
        if obj is not None:
            tag_object(obj, ctx, layer="crowd", people=len(chunk))
            objects.append(obj)
    result = {"people": len(spots), "groups": len(objects), "target": target,
              "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["crowds"] = result
    ctx.count("people", len(spots))
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_crowds(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
