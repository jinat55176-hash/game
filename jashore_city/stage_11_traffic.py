"""Stage 11 - Traffic: vehicle models placed and keyframed along major roads."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403
from .stage_05_roads import is_bridge_road, road_width, road_z  # noqa: F401

VEHICLE_PAINTS = ("bus_green", "sign_blue", "shop_awning_red", "plaster_white", "metal_galvanized",
                  "cng_green", "cloth_blue", "taxi_yellow")
VEHICLE_TYPES = ("car", "car", "car", "cng", "bus", "truck", "motorbike", "rickshaw")


def vehicle_dimensions(kind: str) -> tuple[float, float, float]:
    if kind == "bus":
        return (10.4, 2.55, 3.05)
    if kind == "truck":
        return (7.2, 2.4, 2.85)
    if kind == "cng":
        return (3.1, 1.5, 1.95)
    if kind == "rickshaw":
        return (2.5, 1.30, 1.75)
    if kind == "motorbike":
        return (2.1, 0.72, 1.18)
    return (4.35, 1.80, 1.48)


def _add_wheel(mb: MeshBuilder, x: float, y: float, z: float, rot: float, radius: float = 0.34,
               width: float = 0.22) -> None:
    # Wheels are short dark cylinders rotated to lie on their side.
    mb.add_cylinder((x, y, z), radius, width, 10, "tire", rot_z=rot + math.pi / 2)
    mb.add_cylinder((x, y, z), radius * 0.48, width + 0.03, 8, "silver", rot_z=rot + math.pi / 2)


def add_vehicle(mb: MeshBuilder, kind: str, x: float, y: float, z: float, heading: float,
                paint: str, rng: random.Random) -> None:
    length, width, height = vehicle_dimensions(kind)
    c, s = math.cos(heading), math.sin(heading)

    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (x + lx * c - ly * s, y + lx * s + ly * c)

    wheel_r = 0.34 if kind not in ("motorbike", "rickshaw") else 0.25
    if kind == "rickshaw":
        # Three-wheeler: colourful canopy box with a single front wheel.
        mb.add_box((x, y, z + 0.92), (2.0, 1.28, 1.45), "sign_green" if rng.random() < 0.5 else "sign_red",
                   rot_z=heading, top_mat=paint)
        mb.add_box((x, y, z + 1.75), (2.3, 1.42, 0.14), "metal_dark", rot_z=heading, top_mat="metal_dark")
        mb.add_box((*pt(0.65, 0.0), z + 0.85), (0.55, 0.9, 0.85), "glass_dark", rot_z=heading)
        for lx, ly in ((-0.7, -0.58), (-0.7, 0.58), (0.85, 0.0)):
            wx, wy = pt(lx, ly)
            _add_wheel(mb, wx, wy, z + wheel_r * 0.55, heading, wheel_r * 0.8, 0.16)
        return
    if kind == "motorbike":
        mb.add_box((x, y, z + 0.68), (1.55, 0.34, 0.42), paint, rot_z=heading, top_mat="metal_dark")
        mb.add_box((x, y, z + 0.98), (0.62, 0.42, 0.28), "metal_dark", rot_z=heading)
        for lx in (-0.68, 0.68):
            wx, wy = pt(lx, 0.0)
            _add_wheel(mb, wx, wy, z + 0.30, heading, 0.28, 0.13)
        # Rider torso and head.
        mb.add_box((*pt(-0.08, 0.0), z + 1.32), (0.42, 0.42, 0.62), "cloth_blue", rot_z=heading)
        hx, hy = pt(-0.08, 0.0)
        mb.add_sphere((hx, hy, z + 1.78), 0.17, 7, 4, "skin")
        return
    # Four-wheeled body, cabin/roof, glass and lights.
    body_h = height * (0.52 if kind in ("car", "cng") else 0.48)
    mb.add_box((x, y, z + wheel_r + body_h * 0.5), (length, width, body_h), paint, rot_z=heading, top_mat=paint, bottom=True)
    if kind == "bus":
        mb.add_box((x, y, z + wheel_r + body_h + 0.72), (length * 0.97, width * 0.94, 1.45), paint,
                   rot_z=heading, top_mat="plaster_white")
        # Window bands and a destination board.
        mb.add_box((x, y, z + 2.35), (length * 0.93, width + 0.04, 0.82), "glass_dark", rot_z=heading)
        mb.add_box((*pt(-length * 0.48, 0.0), z + 2.78), (0.06, width * 0.6, 0.36), "sign_yellow" if "sign_yellow" in MATERIAL_DEFAULTS else "sign_white", rot_z=heading)
    elif kind == "truck":
        mb.add_box((x, y, z + wheel_r + body_h + 0.62), (length * 0.68, width * 0.98, 1.45), "tin_roof",
                   rot_z=heading, top_mat="tin_roof")
        cab_x, cab_y = pt(length * 0.37, 0.0)
        mb.add_box((cab_x, cab_y, z + wheel_r + body_h + 0.42), (length * 0.27, width * 0.94, 1.05), paint,
                   rot_z=heading, top_mat=paint)
        mb.add_box((*pt(length * 0.48, 0.0), z + 2.05), (0.06, width * 0.82, 0.52), "glass_dark", rot_z=heading)
    else:
        cabin_len = length * (0.56 if kind == "car" else 0.74)
        cabin_h = height - wheel_r - body_h
        cx, cy = pt(-length * 0.06, 0.0)
        mb.add_box((cx, cy, z + wheel_r + body_h + cabin_h * 0.5), (cabin_len, width * 0.86, cabin_h), paint,
                   rot_z=heading, top_mat=paint, taper=0.86)
        mb.add_box((*pt(-length * 0.06, 0.0), z + wheel_r + body_h + cabin_h * 0.52),
                   (cabin_len * 0.92, width * 0.90, cabin_h * 0.52), "car_glass", rot_z=heading)
    # Wheels.
    axle_x = length * 0.31
    for lx in (-axle_x, axle_x):
        for ly in (-width * 0.5, width * 0.5):
            wx, wy = pt(lx, ly)
            _add_wheel(mb, wx, wy, z + wheel_r * 0.74, heading, wheel_r, 0.20)
    # Head and tail lights.
    for ly in (-width * 0.34, width * 0.34):
        hx, hy = pt(length * 0.50, ly)
        mb.add_box((hx, hy, z + wheel_r + body_h * 0.55), (0.08, 0.34, 0.20), "headlight", rot_z=heading)
        tx, ty = pt(-length * 0.50, ly)
        mb.add_box((tx, ty, z + wheel_r + body_h * 0.55), (0.08, 0.30, 0.18), "taillight", rot_z=heading)


def build_traffic(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "traffic")
    city = ctx.data
    density = clamp(float(ctx.settings.traffic_density), 0.0, 1.5)
    target = int(round(160 * density))
    if target <= 0:
        ctx.meta["traffic"] = {"vehicles": 0}
        return ctx.meta["traffic"]
    rng = seeded_rng("traffic", city.manifest.get("version", ""), ctx.settings.seed)
    roads = [r for r in city.roads if int(r.get("rank", 9)) <= 4 and float(r.get("length_m", 0.0)) > 70.0
             and not is_bridge_road(city, r)]
    roads.sort(key=lambda r: (int(r.get("rank", 9)), -float(r.get("length_m", 0.0))))
    roads = roads[: max(30, target // 2)]
    if not roads:
        ctx.meta["traffic"] = {"vehicles": 0}
        return ctx.meta["traffic"]
    objects = []
    built = 0
    types: dict[str, int] = {}
    frame_end = 180
    for i in range(target):
        road = roads[i % len(roads)]
        pts = dedupe_polyline(road.get("points") or [])
        total = polyline_length(pts)
        if total < 45.0:
            continue
        d0 = rng.uniform(10.0, max(12.0, total - 30.0))
        d1 = min(total - 8.0, d0 + rng.uniform(22.0, 55.0))
        p0, t0 = sample_polyline(pts, d0)
        p1, t1 = sample_polyline(pts, d1)
        kind = rng.choices(VEHICLE_TYPES, weights=[36, 30, 22, 10, 8, 5, 8, 8], k=1)[0]
        paint = "taxi_yellow" if "taxi_yellow" in MATERIAL_DEFAULTS else rng.choice(VEHICLE_PAINTS)
        if kind in ("bus", "truck"):
            paint = rng.choice(("bus_green", "bus_red", "truck_blue", "plaster_white"))
        else:
            paint = rng.choice(VEHICLE_PAINTS[:-1] if paint != "taxi_yellow" else ("sign_blue", "plaster_white"))
        rw = road_width(road)
        lane = rw * 0.25 * (1 if rng.random() < 0.5 else -1)
        x0 = p0[0] - t0[1] * lane
        y0 = p0[1] + t0[0] * lane
        x1 = p1[0] - t1[1] * lane
        y1 = p1[1] + t1[0] * lane
        z0 = road_z(city, x0, y0)
        try:
            z1 = road_z(city, x1, y1)
        except Exception:
            z1 = z0
        heading = math.atan2(y1 - y0, x1 - x0)
        mb = MeshBuilder(f"Vehicle_{i:03d}")
        add_vehicle(mb, kind, 0.0, 0.0, 0.0, 0.0, paint, rng)
        obj = mb.to_object(ctx, f"Vehicle_{kind}_{i:03d}", coll)
        if obj is None:
            continue
        obj.location = (x0, y0, z0 + 0.03)
        obj.rotation_euler[2] = heading
        if ctx.settings.enable_animation:
            try:
                obj.keyframe_insert(data_path="location", frame=1)
                obj.location = (x1, y1, z1 + 0.03)
                obj.rotation_euler[2] = math.atan2(y1 - y0, x1 - x0)
                obj.keyframe_insert(data_path="location", frame=frame_end + 1)
            except Exception:
                pass
        tag_object(obj, ctx, layer="traffic", kind=kind, vehicle_index=i)
        objects.append(obj)
        built += 1
        types[kind] = types.get(kind, 0) + 1
    if ctx.settings.enable_animation:
        try:
            ctx.scene.frame_start = 1
            ctx.scene.frame_end = frame_end
        except Exception:
            pass
    result = {"vehicles": built, "types": types, "target": target, "animated": bool(ctx.settings.enable_animation),
              "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["traffic"] = result
    ctx.count("vehicles", built)
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_traffic(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
