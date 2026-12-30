"""Stage 10 - Greenery: avenue trees, palms, shrubs and park planting."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403
from .stage_05_roads import is_bridge_road, road_width  # noqa: F401

LEAF_MATERIALS = ("leaf_dark", "leaf_mid", "leaf_light", "leaf_mango", "leaf_palm")


def _tree_site_ok(city: CityData, x: float, y: float) -> bool:
    if not city.in_bounds(x, y, -10.0) or city.is_water(x, y, 7.0):
        return False
    if city.distance_to_river(x, y, 300.0) < RIVER_HALF_WIDTH + 12.0:
        return False
    road = city.nearest_road(x, y, 70.0)
    if road is not None and road.distance < 1.5:
        return False
    return True


def _add_tree(mb: MeshBuilder, x: float, y: float, z: float, rng: random.Random, palm: bool = False) -> None:
    if palm:
        h = rng.uniform(5.5, 8.5)
        lean = rng.uniform(-0.8, 0.8)
        mb.add_cylinder((x, y, z), 0.30, h, 7, "tree_trunk_pale", top_radius=0.18, top_offset=(lean, lean * 0.4))
        tx, ty, tz = x + lean, y + lean * 0.4, z + h
        for k in range(7):
            a = math.tau * k / 7 + rng.uniform(-0.15, 0.15)
            ex, ey = tx + math.cos(a) * 3.1, ty + math.sin(a) * 3.1
            mb.add_quad((tx, ty, tz + 0.25), (tx + 0.35 * math.cos(a), ty + 0.35 * math.sin(a), tz + 0.15),
                        (ex, ey, tz - 0.75), (ex - 0.25 * math.sin(a), ey + 0.25 * math.cos(a), tz - 0.45),
                        "leaf_palm", double_sided=True)
        return
    h = rng.uniform(2.4, 3.8)
    crown = rng.uniform(1.9, 3.2)
    mb.add_cylinder((x, y, z), rng.uniform(0.22, 0.36), h, 7, "tree_trunk", top_radius=0.16)
    mat = rng.choice(LEAF_MATERIALS[:4])
    mb.add_sphere((x, y, z + h + crown * 0.45), crown, 8, 5, mat, scale=(1.0, 0.95, 0.82),
                  rot_z=rng.uniform(0, math.tau))
    mb.add_sphere((x + rng.uniform(-0.7, 0.7), y + rng.uniform(-0.7, 0.7), z + h + crown * 0.2),
                  crown * 0.68, 7, 4, rng.choice(LEAF_MATERIALS[:3]), scale=(1.0, 1.0, 0.75))
    if rng.random() < 0.10:
        mb.add_sphere((x + 0.4, y - 0.3, z + h + crown * 0.35), crown * 0.42, 6, 4, "leaf_flower_orange")


def build_greenery(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "greenery")
    city = ctx.data
    target = max(0, int(ctx.settings.max_trees))
    rng = seeded_rng("greenery", city.manifest.get("version", ""), ctx.settings.seed)
    mb = MeshBuilder("Greenery_Batch")
    planted = 0
    palms = 0
    occupied: set[tuple[int, int]] = set()
    roads = sorted(city.roads, key=lambda r: (-float(r.get("length_m", 0.0)), int(r.get("rank", 9))))
    for road in roads:
        if planted >= target:
            break
        rank = int(road.get("rank", 4))
        if rank > 5 or is_bridge_road(city, road):
            continue
        pts = dedupe_polyline(road.get("points") or [])
        total = polyline_length(pts)
        if total < 42.0:
            continue
        step = 34.0 if rank <= 2 else (52.0 if rank == 3 else 78.0)
        d = rng.uniform(8.0, 20.0)
        while d < total - 8.0 and planted < target:
            pos, tangent = sample_polyline(pts, d)
            side = 1 if rng.random() < 0.5 else -1
            off = road_width(road) * 0.5 + rng.uniform(3.0, 5.8)
            x = pos[0] - tangent[1] * off * side
            y = pos[1] + tangent[0] * off * side
            key = (int(round(x / 6.0)), int(round(y / 6.0)))
            if key not in occupied and _tree_site_ok(city, x, y):
                occupied.add(key)
                z = terrain_elevation(city, x, y, include_ponds=False)
                palm = rng.random() < (0.24 if rank <= 2 else 0.10)
                _add_tree(mb, x, y, max(0.0, z), rng, palm)
                planted += 1
                palms += int(palm)
            d += step * rng.uniform(0.78, 1.25)
    # Courtyard trees for a share of residential plots.
    for parcel in (ctx.parcels or []):
        if planted >= target:
            break
        if parcel.style not in ("bungalow", "residential_low") or rng.random() > 0.5:
            continue
        lx = rng.choice((-1, 1)) * parcel.frontage * 0.34
        ly = parcel.depth * 0.5 - 2.6
        x, y = parcel.local_to_world(lx, ly)
        if _tree_site_ok(city, x, y):
            _add_tree(mb, x, y, max(parcel.z, terrain_elevation(city, x, y, include_ponds=False)), rng)
            planted += 1
    obj = mb.to_object(ctx, "CityGreenery_Trees", coll) if mb.face_count() else None
    if obj is not None:
        tag_object(obj, ctx, layer="greenery", trees=planted)
        ctx.count("trees", planted)
        ctx.count("palms", palms)
    result = {"trees": planted, "palms": palms, "target": target, "object": obj.name if obj else None,
              "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["greenery"] = result
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_greenery(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
