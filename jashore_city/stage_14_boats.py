"""Stage 14 - Boats: country boats, engine boats and cargo boats on the Bhairab."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

BOAT_KINDS = ("country_boat", "country_boat", "engine_trawler", "engine_trawler", "cargo_boat", "ferry")
BOAT_HULLS = ("boat_paint_blue", "boat_paint_red", "boat_paint_green", "boat_wood", "boat_wood_dark")


def _boat_dims(kind: str) -> tuple[float, float, float]:
    if kind == "ferry":
        return (13.5, 4.6, 1.55)
    if kind == "cargo_boat":
        return (10.8, 3.2, 1.25)
    if kind == "engine_trawler":
        return (7.4, 2.15, 1.05)
    return (6.2, 1.55, 0.72)


def _add_boat(mb: MeshBuilder, kind: str, paint: str, rng: random.Random) -> None:
    """Build boat around local origin with bow toward +X and waterline at z=0."""
    length, beam, depth = _boat_dims(kind)
    hb = beam * 0.5
    # Hull: tapered box bow and stern, then a flat deck.
    mb.add_box((0.0, 0.0, depth * 0.42), (length * 0.86, beam, depth), "boat_wood_dark",
               top_mat="boat_wood", bottom=True, taper=1.14)
    mb.add_box((-length * 0.46, 0.0, depth * 0.52), (length * 0.14, beam * 0.84, depth * 0.92), "boat_wood_dark",
               top_mat="boat_wood", taper=1.12)
    # Raised bow panel.
    mb.add_box((length * 0.42, 0.0, depth * 0.86), (length * 0.13, beam * 0.58, depth * 0.82), paint,
               top_mat=paint, taper=0.82)
    # Coloured gunwale stripe along both sides.
    for sy in (-1, 1):
        mb.add_box((0.0, sy * (hb - 0.06), depth * 0.92), (length * 0.86, 0.12, 0.18), paint, top_mat=paint)
    if kind == "country_boat":
        # Shallow bamboo/nylon canopy arch over the middle of the hull.
        for k in range(5):
            cx = -length * 0.30 + k * length * 0.115
            mb.add_tube([(cx, -hb * 0.82, depth), (cx, -hb * 0.72, depth + 1.05),
                         (cx, 0.0, depth + 1.42), (cx, hb * 0.72, depth + 1.05), (cx, hb * 0.82, depth)],
                        0.035, 5, "tree_trunk_pale")
        mb.add_box((-length * 0.07, 0.0, depth + 1.42), (length * 0.46, beam * 0.94, 0.06), "boat_tarp",
                   top_mat="boat_tarp")
        # Rower with oar at the stern.
        mb.add_box((-length * 0.38, 0.0, depth + 0.42), (0.36, 0.42, 0.72), "cloth_white", top_mat="cloth_white")
        mb.add_sphere((-length * 0.38, 0.0, depth + 0.94), 0.16, 7, 4, "skin")
        mb.add_tube([(-length * 0.40, 0.32, depth + 0.72), (-length * 0.52, 1.25, -0.05)], 0.035, 5, "tree_trunk_pale")
        mb.add_box((-length * 0.53, 1.30, -0.12), (0.20, 0.62, 0.07), "tree_trunk_pale", rot_z=0.5, top_mat="tree_trunk_pale")
    elif kind == "engine_trawler":
        mb.add_box((-length * 0.10, 0.0, depth + 0.62), (length * 0.42, beam * 0.74, 1.16), "boat_wood",
                   top_mat="roof_flat")
        for sx in (-1, 1):
            mb.add_box((-length * 0.10, sx * beam * 0.26, depth + 0.74), (length * 0.26, 0.07, 0.48), "glass_dark")
        mb.add_box((length * 0.30, 0.0, depth + 1.22), (0.10, beam * 0.5, 0.76), "metal_dark", top_mat="metal_dark")
        mb.add_box((length * 0.48, 0.0, depth + 0.42), (0.26, 0.86, 0.92), "metal_dark", top_mat="metal_dark")
    elif kind == "cargo_boat":
        mb.add_box((-length * 0.06, 0.0, depth + 0.48), (length * 0.56, beam * 0.86, 0.86), "boat_tarp",
                   top_mat="boat_tarp")
        for k in range(5):
            cx = -length * 0.30 + k * length * 0.125
            mb.add_tube([(cx, -hb, depth + 0.06), (cx, -hb, depth + 1.25), (cx, hb, depth + 1.25),
                         (cx, hb, depth + 0.06)], 0.04, 5, "tree_trunk_pale")
        mb.add_box((length * 0.34, 0.0, depth + 0.64), (length * 0.18, beam * 0.64, 0.94), "plaster_white",
                   top_mat="roof_flat")
        for k in range(4):
            mb.add_box((-length * 0.24 + k * 0.9, 0.0, depth + 1.16), (0.72, beam * 0.72, 0.58),
                       rng.choice(("sand_brown", "brick_red", "sign_green", "cloth_blue")))
    elif kind == "ferry":
        mb.add_box((0.0, 0.0, depth + 0.78), (length * 0.76, beam * 0.88, 1.38), "plaster_white",
                   top_mat="roof_flat")
        mb.add_box((0.0, 0.0, depth + 2.25), (length * 0.82, beam * 0.96, 0.14), "roof_flat", top_mat="roof_flat")
        mb.add_box((0.0, 0.0, depth + 1.25), (length * 0.74, beam * 0.90, 0.62), "glass_dark")
        mb.add_box((-length * 0.22, 0.0, depth + 2.90), (length * 0.20, beam * 0.56, 1.1), "plaster_white",
                   top_mat="roof_flat")
        mb.add_cylinder((-length * 0.22, 0.0, depth + 3.45), 0.28, 1.7, 8, "sign_red", top_mat="metal_dark")
        for sy in (-1, 1):
            mb.add_box((0.0, sy * (hb + 0.30), depth + 0.78), (length * 0.86, 0.07, 0.08), "metal_dark")
            for k in range(10):
                px = -length * 0.43 + k * length * 0.86 / 9
                mb.add_tube([(px, sy * (hb + 0.30), depth + 0.08), (px, sy * (hb + 0.30), depth + 0.82)],
                            0.025, 4, "metal_dark")
    # Navigation light on the bow.
    mb.add_tube([(length * 0.36, 0.0, depth * 1.2), (length * 0.36, 0.0, depth + 0.85)], 0.045, 5, "metal_dark")
    mb.add_sphere((length * 0.36, 0.0, depth + 0.92), 0.10, 7, 4, "lamp_warm")


def _bob_animation(obj: Any, ctx: BuildContext, base_z: float, phase: float, rng: random.Random) -> None:
    if not ctx.settings.enable_animation:
        return
    try:
        frames = (1, 45, 90, 135, 180)
        for f in frames:
            a = math.tau * (f / 180.0) + phase
            obj.location[2] = base_z + math.sin(a) * 0.08
            obj.rotation_euler[1] = math.sin(a * 0.7) * 0.035
            obj.keyframe_insert(data_path="location", frame=f)
            obj.keyframe_insert(data_path="rotation_euler", frame=f)
    except Exception:
        pass


def build_boats(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "boats")
    city = ctx.data
    river = city.river_points
    if len(river) < 2:
        ctx.warn("No river centreline available; skipping boats")
        ctx.meta["boats"] = {"boats": 0}
        return ctx.meta["boats"]
    total = polyline_length(river)
    rng = seeded_rng("boats", city.manifest.get("version", ""), ctx.settings.seed)
    target = max(0, int(ctx.settings.boat_count))
    objects = []
    kinds_count: dict[str, int] = {}
    water_z = water_surface_z()
    for i in range(target):
        kind = rng.choice(BOAT_KINDS)
        length, beam, _depth = _boat_dims(kind)
        # Spread boats along the river but keep clear of both ends of the extracted reach.
        d = total * (0.08 + 0.84 * ((i + rng.uniform(0.15, 0.85)) / max(1, target)))
        d = min(total - 12.0, max(12.0, d))
        pos, tangent = sample_polyline(river, d)
        heading = math.atan2(tangent[1], tangent[0])
        if i % 2 == 0:
            heading += math.pi
        lateral = rng.uniform(-0.55, 0.55) * (city.river_width - beam * 0.5 - 8.0)
        x = pos[0] - tangent[1] * lateral
        y = pos[1] + tangent[0] * lateral
        mb = MeshBuilder(f"Boat_{i:02d}")
        paint = rng.choice(BOAT_HULLS)
        _add_boat(mb, kind, paint, rng)
        obj = mb.to_object(ctx, f"Boat_{kind}_{i:02d}", coll)
        if obj is None:
            continue
        obj.location = (x, y, water_z - 0.06)
        obj.rotation_euler[2] = heading
        tag_object(obj, ctx, layer="boats", kind=kind, boat_index=i)
        _bob_animation(obj, ctx, water_z - 0.06, rng.uniform(0, math.tau), rng)
        objects.append(obj)
        kinds_count[kind] = kinds_count.get(kind, 0) + 1
    # A few marker buoys near the boat corridor.
    mb = MeshBuilder("River_Buoys")
    for k in range(6):
        pos, tangent = sample_polyline(river, total * (0.15 + 0.14 * k))
        side = 1 if k % 2 == 0 else -1
        off = (city.river_width * 0.5 - 4.0) * side
        bx, by = pos[0] - tangent[1] * off, pos[1] + tangent[0] * off
        mb.add_cylinder((bx, by, water_z + 0.02), 0.42, 0.62, 8, "buoy_red" if side > 0 else "buoy_green",
                        top_mat="plaster_white", top_radius=0.26)
        mb.add_sphere((bx, by, water_z + 0.72), 0.14, 7, 4, "lamp_warm")
    buoy_obj = mb.to_object(ctx, "River_Buoys", coll) if mb.face_count() else None
    if buoy_obj is not None:
        tag_object(buoy_obj, ctx, layer="boats", buoys=6)
    result = {"boats": len(objects), "kinds": kinds_count, "buoys": 6, "river_length_m": round(total, 1),
              "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["boats"] = result
    ctx.count("boats", len(objects))
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_boats(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
