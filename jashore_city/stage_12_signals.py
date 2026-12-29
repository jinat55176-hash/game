"""Stage 12 - Signals: junction traffic lights and street-side sign poles."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403
from .stage_05_roads import road_width, road_z  # noqa: F401


def _signal_head(mb: MeshBuilder, x: float, y: float, z: float, heading: float, phase: str) -> None:
    c, s = math.cos(heading), math.sin(heading)
    # Pole and arm projecting over the carriageway.
    mb.add_cylinder((x, y, z), 0.12, 5.6, 8, "metal_dark", top_mat="metal_dark")
    ax, ay = x - s * 4.2, y + c * 4.2
    mb.add_tube([(x, y, z + 5.25), (ax, ay, z + 5.25)], 0.085, 6, "metal_dark")
    hx, hy = x - s * 3.6, y + c * 3.6
    mb.add_box((hx, hy, z + 4.55), (0.42, 0.40, 1.28), "metal_dark", rot_z=heading, top_mat="metal_dark")
    for k, (mat, name) in enumerate((("traffic_red", "red"), ("traffic_yellow", "yellow"), ("traffic_green", "green"))):
        lx, ly = hx + s * 0.23, hy - c * 0.23
        mat_off = mat if name == phase else "lamp_off"
        mb.add_sphere((lx, ly, z + 4.98 - k * 0.38), 0.14, 7, 4, mat_off)
    mb.add_box((x, y, z + 2.85), (0.32, 0.36, 0.86), "metal_dark", rot_z=heading)
    mb.add_box((x, y - 0.2, z + 2.9), (0.22, 0.05, 0.24), "sign_red")
    mb.add_box((x, y - 0.21, z + 2.60), (0.22, 0.05, 0.20), "sign_blue")


def _street_sign(mb: MeshBuilder, x: float, y: float, z: float, heading: float, rng: random.Random) -> None:
    mb.add_cylinder((x, y, z), 0.055, 2.7, 6, "metal_galvanized", top_mat="metal_galvanized")
    mb.add_box((x, y, z + 2.45), (0.72, 0.07, 0.58), rng.choice(("sign_blue", "sign_green", "sign_red")),
               rot_z=heading, top_mat="sign_white")
    mb.add_box((x - 0.04, y - 0.04, z + 2.45), (0.42, 0.04, 0.12), "sign_white", rot_z=heading)


def build_signals(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "signals")
    city = ctx.data
    rng = seeded_rng("signals", city.manifest.get("version", ""), ctx.settings.seed)
    mb = MeshBuilder("Signals_Batch")
    # Signal selection: endpoints of trunk/secondary roads that cluster near the core.
    cx, cy = city.city_core()
    roads = [r for r in city.roads if int(r.get("rank", 9)) <= 4 and len(r.get("points") or []) >= 2]
    roads.sort(key=lambda r: (int(r.get("rank", 9)), math.hypot(polyline_centroid(r["points"])[0] - cx,
                                                                  polyline_centroid(r["points"])[1] - cy)))
    used: list[tuple[float, float]] = []
    phases = ("red", "yellow", "green")
    signals = signs = 0
    for road in roads:
        if signals >= 36:
            break
        pts = road.get("points") or []
        for pt, nxt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            if signals >= 36:
                break
            x, y = float(pt[0]), float(pt[1])
            if not (city.bounds["xmin"] + 150 < x < city.bounds["xmax"] - 150 and
                    city.bounds["ymin"] + 150 < y < city.bounds["ymax"] - 150):
                continue
            if any(math.hypot(x - ux, y - uy) < 95.0 for ux, uy in used):
                continue
            used.append((x, y))
            heading = math.atan2(nxt[1] - pt[1], nxt[0] - pt[0])
            rw = road_width(road) * 0.5 + 2.2
            sx, sy = x - math.sin(heading) * rw, y + math.cos(heading) * rw
            z = max(0.0, terrain_elevation(city, sx, sy, include_ponds=False))
            _signal_head(mb, sx, sy, z, heading, phases[signals % 3])
            signals += 1
    # Give-way and speed-limit style signs along faster roads.
    for road in roads[:220]:
        if signs >= 110:
            break
        pts = road.get("points") or []
        if len(pts) < 2:
            continue
        d = rng.uniform(15.0, max(16.0, float(road.get("length_m", 20.0)) - 15.0))
        pos, tangent = sample_polyline(pts, d)
        side = rng.choice((-1, 1))
        off = road_width(road) * 0.5 + 1.8
        x, y = pos[0] - tangent[1] * off * side, pos[1] + tangent[0] * off * side
        if not city.in_bounds(x, y, -20.0) or city.is_water(x, y, 3.0):
            continue
        z = max(0.0, terrain_elevation(city, x, y, include_ponds=False))
        _street_sign(mb, x, y, z, math.atan2(tangent[1], tangent[0]) + (0.0 if side < 0 else math.pi), rng)
        signs += 1
    obj = mb.to_object(ctx, "CitySignals_And_Signs", coll) if mb.face_count() else None
    if obj is not None:
        tag_object(obj, ctx, layer="signals", signal_heads=signals, street_signs=signs)
        ctx.count("traffic_signals", signals)
        ctx.count("street_signs", signs)
    result = {"signals": signals, "street_signs": signs, "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["signals"] = result
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_signals(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
