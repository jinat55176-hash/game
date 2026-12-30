"""Stage 04 - Water: Bhairab River, canals, ponds, flood banks and ghats.

The river is built as a variable-width ribbon following the real OSM centreline.
Water, banks and ponds are separate meshes and materials so that the lighting
stage can animate ripples, the LOD stage can swap low-cost proxies and the
export stage can choose a lightweight water-free export when required.
"""
from __future__ import annotations

import math
import time
from typing import Any, Iterable, Sequence

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

RIVER_DEFAULTS = {
    "spacing": 13.0,
    "width_variation": 0.12,
    "bank_outer_factor": 1.68,
    "bank_mid_factor": 1.36,
    "water_columns": (-1.0, -0.55, 0.0, 0.55, 1.0),
    "pond_limit": {"PERFORMANCE": 260, "BALANCED": 620, "DETAIL": 0, "CINEMATIC": 0},
    "big_pond_area": 6000.0,
}


# ---------------------------------------------------------------------------
# River geometry helpers
# ---------------------------------------------------------------------------
def river_width_at(city: CityData, station_index: int, total: int, distance: float) -> float:
    base = float(city.river_width or 92.0)
    wave = (fbm2d(distance / 520.0 + 3.7, station_index / 90.0, octaves=2, seed=41) - 0.5) * 2.0
    pinch = smoothstep(0.0, 0.08, station_index / max(1, total - 1)) * smoothstep(1.0, 0.92, station_index / max(1, total - 1))
    return clamp(base * (1.0 + RIVER_DEFAULTS["width_variation"] * wave) * (0.93 + 0.07 * pinch), base * 0.78, base * 1.18)


def river_stations(city: CityData, spacing: float = RIVER_DEFAULTS["spacing"]) -> list[dict[str, Any]]:
    """Resample the Bhairab centreline, add tangents, normals and local widths."""
    pts = resample_polyline(city.river_points, spacing, include_last=True)
    if len(pts) < 3:
        return []
    stations: list[dict[str, Any]] = []
    distance = 0.0
    for i, p in enumerate(pts):
        if i == 0:
            tangent = v_norm2(v_sub(pts[1], pts[0]))
        elif i == len(pts) - 1:
            tangent = v_norm2(v_sub(pts[-1], pts[-2]))
            distance += math.hypot(pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
        else:
            tangent = v_norm2(v_sub(pts[i + 1], pts[i - 1]))
            distance = 0.0  # recomputed below for clarity
        stations.append({"i": i, "x": p[0], "y": p[1], "tangent": tangent})

    # Cumulative arclength and widths are calculated in a second deterministic pass.
    cumulative = 0.0
    for i, st in enumerate(stations):
        if i > 0:
            cumulative += math.hypot(st["x"] - stations[i - 1]["x"], st["y"] - stations[i - 1]["y"])
        width = river_width_at(city, i, len(stations), cumulative)
        nx, ny = -st["tangent"][1], st["tangent"][0]
        half = width * 0.5
        st.update({
            "s": cumulative, "width": width, "half": half, "normal": (nx, ny),
            "left": (st["x"] + nx * half, st["y"] + ny * half),
            "right": (st["x"] - nx * half, st["y"] - ny * half),
        })
    for i, st in enumerate(stations):
        st["angle"] = math.atan2(st["tangent"][1], st["tangent"][0])
    return stations


def river_centerline_sampled(city: CityData, spacing: float = 20.0) -> list[tuple[float, float]]:
    return resample_polyline(city.river_points, spacing, include_last=True)


def river_half_width_at(city: CityData, distance: float) -> float:
    total = max(1.0, polyline_length(city.river_points))
    ratio = clamp(distance / total, 0.0, 1.0)
    wave = (fbm2d(distance / 520.0 + 3.7, ratio * 8.0, octaves=2, seed=41) - 0.5) * 2.0
    return float(city.river_width or 92.0) * 0.5 * (1.0 + RIVER_DEFAULTS["width_variation"] * wave)


def river_frame_at(city: CityData, distance: float, spacing: float = 13.0) -> dict[str, Any] | None:
    """Return a local frame (position, tangent, normal, half width) at arclength."""
    pts = river_centerline_sampled(city, spacing)
    if len(pts) < 2:
        return None
    total = polyline_length(pts)
    d = clamp(distance, 0.0, total)
    pos, tangent = sample_polyline(pts, d)
    nx, ny = -tangent[1], tangent[0]
    half = river_half_width_at(city, d)
    return {"position": pos, "tangent": tangent, "normal": (nx, ny), "half": half,
            "width": half * 2.0, "distance": d, "total": total,
            "left": (pos[0] + nx * half, pos[1] + ny * half),
            "right": (pos[0] - nx * half, pos[1] - ny * half)}


def bank_point(st: dict[str, Any], side: int, factor: float) -> tuple[float, float]:
    return (st["x"] + st["normal"][0] * st["half"] * factor * side,
            st["y"] + st["normal"][1] * st["half"] * factor * side)


# ---------------------------------------------------------------------------
# River water surface
# ---------------------------------------------------------------------------
def _river_surface_rows(city: CityData, stations: Sequence[dict[str, Any]]) -> list[list[tuple[float, float, float]]]:
    rows: list[list[tuple[float, float, float]]] = []
    for st in stations:
        row = []
        for c in RIVER_DEFAULTS["water_columns"]:
            x = st["x"] + st["normal"][0] * st["half"] * c
            y = st["y"] + st["normal"][1] * st["half"] * c
            # Slight cross-section dish makes the surface catch low-angle light.
            z = WATER_LEVEL - 0.035 * (1.0 - abs(c)) + 0.006 * math.sin(st["s"] * 0.07 + c * 2.1)
            row.append((x, y, z))
        rows.append(row)
    return rows


def _add_ribbon_uvs(obj: Any, rows_count: int, cols_count: int, s_values: Sequence[float],
                    layer_name: str = "JSH_RiverUV") -> None:
    if obj is None or getattr(obj, "type", "") != "MESH":
        return
    try:
        mesh = obj.data
        uv_layer = mesh.uv_layers.new(name=layer_name)
        u_scale = 1.0 / 70.0
        v_scale = 1.0 / 18.0
        # Vertices were appended row-major, each quad uses (a, b, e, d) order.
        for poly in mesh.polygons:
            for loop_index in poly.loop_indices:
                vertex_index = mesh.loops[loop_index].vertex_index
                row = vertex_index // cols_count
                col = vertex_index % cols_count
                s = s_values[min(row, len(s_values) - 1)] if s_values else float(row)
                uv = (s * u_scale, col * v_scale)
                uv_layer.data[loop_index].uv = uv
    except Exception:
        pass


def build_river_water(ctx: BuildContext, coll: Any, stations: Sequence[dict[str, Any]]) -> Any | None:
    if not stations:
        ctx.warn("No Bhairab River centreline is available; skipping river water")
        return None
    rows = _river_surface_rows(ctx.data, stations)
    mb = MeshBuilder("River_Bhairab_Water")
    mb.add_grid_surface(rows, "water_river", double_sided=False)
    obj = mb.to_object(ctx, "River_Bhairab_Water", coll, smooth=True)
    if obj is None:
        return None
    _add_ribbon_uvs(obj, len(rows), len(rows[0]), [st["s"] for st in stations])
    tag_object(obj, ctx, layer="river", category="water", feature="Bhairab River",
               segments=len(stations), width_m=ctx.data.river_width)
    if ctx.settings.enable_water_animation and ctx.settings.enable_animation:
        try:
            wave = obj.modifiers.new("RiverRipples", "WAVE")
            wave.height = 0.055
            wave.width = 16.0
            wave.narrowness = 2.2
            wave.speed = 0.028
            wave.use_normal = True
            wave.use_cyclic = True
            ctx.count("water_modifiers")
        except Exception as exc:
            ctx.warn(f"River wave modifier skipped: {exc}")
    ctx.count("river_segments", len(stations))
    return obj


# ---------------------------------------------------------------------------
# River banks
# ---------------------------------------------------------------------------
def _bank_rows(city: CityData, stations: Sequence[dict[str, Any]], side: int) -> dict[str, list[list[tuple[float, float, float]]]]:
    lower_rows, upper_rows = [], []
    edge_f = 1.0
    mid_f = RIVER_DEFAULTS["bank_mid_factor"]
    outer_f = RIVER_DEFAULTS["bank_outer_factor"]
    for st in stations:
        pts_low, pts_high = [], []
        for factor, target in ((edge_f, pts_low), (1.18, pts_low), (mid_f, pts_low),
                               (mid_f, pts_high), (1.52, pts_high), (outer_f, pts_high)):
            x, y = bank_point(st, side, factor)
            z_terrain = terrain_elevation(city, x, y, include_ponds=False)
            if factor <= 1.001:
                z = WATER_LEVEL + 0.025
            elif factor < 1.3:
                z = max(WATER_LEVEL + 0.10, z_terrain)
            else:
                z = max(WATER_LEVEL + 0.22, z_terrain)
            target.append((x, y, z))
        lower_rows.append(pts_low)
        upper_rows.append(pts_high)
    return {"lower": lower_rows, "upper": upper_rows}


def build_river_banks(ctx: BuildContext, coll: Any, stations: Sequence[dict[str, Any]]) -> list[Any]:
    city = ctx.data
    objects = []
    for side, label in ((1, "Left"), (-1, "Right")):
        rows = _bank_rows(city, stations, side)
        mb = MeshBuilder(f"River_Bank_{label}")
        # Lower strip: wet mud between the waterline and mid-bank.
        mb.add_grid_surface(rows["lower"], "river_bank_mud", double_sided=True)
        # Upper strip: grass strip leading into the surrounding terrain.
        mb.add_grid_surface(rows["upper"], "river_bank_grass", double_sided=True)
        obj = mb.to_object(ctx, f"River_Bank_{label}", coll, smooth=True)
        tag_object(obj, ctx, layer="river_bank", side=label)
        objects.append(obj)
        ctx.count("river_bank_meshes")
    return objects


# ---------------------------------------------------------------------------
# Canals
# ---------------------------------------------------------------------------
def _canal_level(city: CityData, points: Sequence[Sequence[float]]) -> float:
    """A stable water level for a surface canal, sitting just above local grade."""
    if not points:
        return 0.31
    cx, cy = polyline_centroid(points)
    return base_elevation(cx, cy, 2026) + 0.075


def build_canals(ctx: BuildContext, coll: Any) -> Any | None:
    city = ctx.data
    canals = city.canal_list
    if not canals:
        return None
    # Limit tiny drainage lines in performance mode while always keeping longer canals.
    preset = str(ctx.settings.preset).upper()
    limit = {"PERFORMANCE": 8, "BALANCED": 0, "DETAIL": 0, "CINEMATIC": 0}.get(preset, 0)
    ordered = sorted(canals, key=lambda c: -float(c.get("length_m", 0.0)))
    selected = ordered[:limit] if limit > 0 else ordered
    mb = MeshBuilder("Water_Canals")
    made = 0
    for canal in selected:
        pts = resample_polyline(canal.get("points") or [], 18.0)
        if len(pts) < 2:
            continue
        base_w = clamp(float(canal.get("width_m", 9.0)), 4.0, 18.0)
        widths = []
        for i, p in enumerate(pts):
            w = base_w * (0.86 + 0.28 * value_noise2d(i * 0.23, float(canal.get("osm_id", 1)) % 97 + 0.5, seed=5))
            widths.append(clamp(w, 3.0, 20.0))
        left, right = ribbon_vertices(pts, widths)
        lvl = _canal_level(city, pts)
        rows = []
        for i in range(len(pts)):
            z_l = lvl + 0.009 * math.sin(i * 0.8)
            rows.append([(left[i][0], left[i][1], z_l),
                         ((left[i][0] + right[i][0]) * 0.5, (left[i][1] + right[i][1]) * 0.5, z_l - 0.01),
                         (right[i][0], right[i][1], z_l)])
        mb.add_grid_surface(rows, "water_canal", double_sided=True)
        made += 1
    if made == 0:
        return None
    obj = mb.to_object(ctx, "Water_Canals", coll, smooth=True)
    tag_object(obj, ctx, layer="canals", category="water", canals=made)
    ctx.count("canals", made)
    return obj


# ---------------------------------------------------------------------------
# Waterbodies (ponds/lakes) with ear-clipping fill
# ---------------------------------------------------------------------------
def _point_in_triangle(p: Sequence[float], a: Sequence[float], b: Sequence[float], c: Sequence[float]) -> bool:
    def sgn(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
    d1, d2, d3 = sgn(p, a, b), sgn(p, b, c), sgn(p, c, a)
    has_neg = d1 < -1e-9 or d2 < -1e-9 or d3 < -1e-9
    has_pos = d1 > 1e-9 or d2 > 1e-9 or d3 > 1e-9
    return not (has_neg and has_pos)


def triangulate_polygon(points: Sequence[Sequence[float]]) -> list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]]:
    """Ear-clipping triangulation for simple polygons, with a safe fan fallback."""
    pts = ensure_ccw(dedupe_polyline(points, 1e-4))
    if len(pts) > 3 and v_dist(pts[0], pts[-1]) < 0.05:
        pts = pts[:-1]
    if len(pts) < 3:
        return []
    if len(pts) == 3:
        return [(pts[0], pts[1], pts[2])]
    remaining = list(range(len(pts)))
    triangles: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    guard = 0
    while len(remaining) > 3 and guard < len(pts) * len(pts) + 8:
        guard += 1
        ear_found = False
        n = len(remaining)
        for k in range(n):
            i0, i1, i2 = remaining[(k - 1) % n], remaining[k], remaining[(k + 1) % n]
            a, b, c = pts[i0], pts[i1], pts[i2]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if cross <= 1e-9:
                continue
            contains = False
            for idx in remaining:
                if idx in (i0, i1, i2):
                    continue
                q = pts[idx]
                if v_dist(q, a) < 1e-6 or v_dist(q, b) < 1e-6 or v_dist(q, c) < 1e-6:
                    continue
                if _point_in_triangle(q, a, b, c):
                    contains = True
                    break
            if contains:
                continue
            triangles.append((a, b, c))
            remaining.pop(k)
            ear_found = True
            break
        if not ear_found:
            break
    if len(remaining) == 3:
        triangles.append((pts[remaining[0]], pts[remaining[1]], pts[remaining[2]]))
    if len(triangles) < len(pts) - 2:
        # Fallback: centroid fan. This always fills the polygon, even if slightly overlapping.
        cx, cy = polyline_centroid(pts)
        return [((cx, cy), pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    return triangles


def pond_limit(settings: BuildSettings) -> int:
    cap = RIVER_DEFAULTS["pond_limit"].get(str(settings.preset).upper(), 620)
    return max(0, int(cap or 0))


def pond_water_level(city: CityData, waterbody: dict[str, Any]) -> float:
    """Large lakes sit in real terrain depressions; small ponds sit on local grade."""
    area = float(waterbody.get("area_m2", 0.0))
    if area >= RIVER_DEFAULTS["big_pond_area"]:
        return POND_LEVEL
    cx, cy = polyline_centroid(waterbody.get("points") or [])
    return base_elevation(cx, cy, 2026) + 0.055


def build_ponds(ctx: BuildContext, coll: Any) -> Any | None:
    city = ctx.data
    all_ponds = city.waterbodies
    cap = pond_limit(ctx.settings)
    selected = all_ponds if cap <= 0 else all_ponds[:cap]
    mb = MeshBuilder("Water_Ponds_Lakes")
    made = 0
    skipped = 0
    triangle_total = 0
    for wb in selected:
        pts = dedupe_polyline(wb.get("points") or [], 0.05)
        if len(pts) < 3:
            skipped += 1
            continue
        if polygon_area(pts) < 12.0:
            skipped += 1
            continue
        # Skip water bodies whose centre fell outside the build extent after clipping.
        cx, cy = polyline_centroid(pts)
        if not city.in_bounds(cx, cy, 60.0):
            skipped += 1
            continue
        z = pond_water_level(city, wb)
        tris = triangulate_polygon(pts)
        if not tris:
            skipped += 1
            continue
        for a, b, c in tris:
            # Very large lakes get a gentle dish toward the middle for nicer reflections.
            def dish(p, cx0=cx, cy0=cy, radius=max(30.0, math.sqrt(float(wb.get("area_m2", 100.0)) / math.pi))):
                d = math.hypot(p[0] - cx0, p[1] - cy0) / (radius * 1.3)
                return z - 0.11 * clamp(1.0 - d, 0.0, 1.0) ** 2
            mb.add_triangle((a[0], a[1], dish(a)), (b[0], b[1], dish(b)), (c[0], c[1], dish(c)),
                            "water_pond", double_sided=False)
            triangle_total += 1
        made += 1
    ctx.count("ponds_skipped", skipped)
    if made == 0:
        return None
    obj = mb.to_object(ctx, "Water_Ponds_Lakes", coll, smooth=False)
    tag_object(obj, ctx, layer="ponds", category="water", waterbodies=made, triangles=triangle_total)
    ctx.count("waterbodies", made)
    ctx.count("pond_triangles", triangle_total)
    return obj


# ---------------------------------------------------------------------------
# Ghats (river steps)
# ---------------------------------------------------------------------------
def _pick_ghat_stations(city: CityData, stations: Sequence[dict[str, Any]], count: int = 8) -> list[dict[str, Any]]:
    if len(stations) < 12:
        return []
    cx, cy = city.city_core()
    nearest_index = min(range(len(stations)), key=lambda i: math.hypot(stations[i]["x"] - cx, stations[i]["y"] - cy))
    offsets = (-5, -3, -1, 1, 3, 5, 7, 9) if count >= 8 else (-3, 0, 3, 6)
    chosen = []
    used = set()
    for k, off in enumerate(offsets[:count]):
        idx = clamp(nearest_index + off, 4, len(stations) - 5)
        if idx in used:
            continue
        used.add(idx)
        chosen.append(stations[idx])
    return chosen


def build_ghats(ctx: BuildContext, coll: Any, stations: Sequence[dict[str, Any]]) -> Any | None:
    city = ctx.data
    count = {"PERFORMANCE": 4, "BALANCED": 6, "DETAIL": 8, "CINEMATIC": 10}.get(str(ctx.settings.preset).upper(), 6)
    ghat_stations = _pick_ghat_stations(city, stations, count)
    if not ghat_stations:
        return None
    mb = MeshBuilder("River_Ghats")
    info: list[dict[str, Any]] = []
    city_cx, city_cy = city.city_core()
    for idx, st in enumerate(ghat_stations):
        side = 1 if idx % 2 == 0 else -1
        platform_pt = bank_point(st, side, 1.50)
        top_z = max(0.34, terrain_elevation(city, platform_pt[0], platform_pt[1], include_ponds=False))
        angle = st["angle"]
        n = st["normal"]
        tx, ty = st["tangent"]
        # Main paved terrace and six descending steps.
        mb.add_box((platform_pt[0], platform_pt[1], top_z - 0.09),
                   (12.0, 3.2, 0.20), "ghat_concrete", rot_z=angle, top_mat="ghat_concrete")
        for step in range(6):
            factor = 1.43 - step * 0.058
            px = st["x"] + n[0] * st["half"] * factor * side
            py = st["y"] + n[1] * st["half"] * factor * side
            z_step = max(WATER_LEVEL + 0.045, top_z - 0.13 * (step + 1))
            mb.add_box((px, py, z_step - 0.075), (8.6, 2.5, 0.15), "ghat_concrete" if step % 2 else "concrete",
                       rot_z=angle, top_mat="ghat_concrete")
        # Low side walls and two lamp pillars.
        for end in (-1.0, 1.0):
            ex = platform_pt[0] + tx * 5.9 * end - n[0] * side * 1.2
            ey = platform_pt[1] + ty * 5.9 * end - n[1] * side * 1.2
            mb.add_box((ex, ey, top_z + 0.28), (5.4, 0.36, 0.56), "ghat_concrete",
                       rot_z=math.atan2(n[1] * side, n[0] * side), top_mat="concrete")
            px = platform_pt[0] + tx * 5.4 * end
            py = platform_pt[1] + ty * 5.4 * end
            mb.add_cylinder((px, py, top_z), 0.22, 3.3, 8, "metal_dark", top_mat="metal_dark")
            mb.add_sphere((px, py, top_z + 3.42), 0.26, 8, 4, "lamp_warm")
        # A modest tin shelter on every second ghat.
        if idx % 2 == 0:
            for end in (-1.0, 1.0):
                px = platform_pt[0] + tx * 3.7 * end - n[0] * side * 0.7
                py = platform_pt[1] + ty * 3.7 * end - n[1] * side * 0.7
                mb.add_cylinder((px, py, top_z), 0.16, 3.1, 8, "door_wood")
            mb.add_roof_gable((platform_pt[0], platform_pt[1]), 8.6, 4.0, top_z + 3.1, 1.25,
                              "tin_roof", rot_z=angle, overhang=0.35)
        info.append({"index": idx, "station": st["i"], "side": side, "x": round(platform_pt[0], 1),
                     "y": round(platform_pt[1], 1), "z": round(top_z, 2),
                     "distance_from_core_m": round(math.hypot(platform_pt[0] - city_cx, platform_pt[1] - city_cy), 1)})
    obj = mb.to_object(ctx, "River_Ghats", coll)
    tag_object(obj, ctx, layer="ghats", category="water", ghats=len(info))
    ctx.count("ghats", len(info))
    ctx.extras["ghats"] = info
    return obj


# ---------------------------------------------------------------------------
# Small river details: retaining walls and flow markers
# ---------------------------------------------------------------------------
def build_embankment_walls(ctx: BuildContext, coll: Any, stations: Sequence[dict[str, Any]]) -> Any | None:
    """Short retaining walls along the central reach where the city meets the river."""
    if not stations:
        return None
    city = ctx.data
    cx, cy = city.city_core()
    mb = MeshBuilder("River_Embankment_Walls")
    count = 0
    for idx in range(2, len(stations) - 2, 2):
        st = stations[idx]
        if math.hypot(st["x"] - cx, st["y"] - cy) > 1150.0:
            continue
        for side, offset_side in ((1, 1), (-1, -1)):
            x, y = bank_point(st, side, 1.56)
            z = max(0.25, terrain_elevation(city, x, y, include_ponds=False))
            mb.add_box((x, y, z + 0.23), (2.6, 9.6, 0.46), "concrete",
                       rot_z=st["angle"] + math.pi * 0.5, top_mat="ghat_concrete")
            count += 1
    if count == 0:
        return None
    obj = mb.to_object(ctx, "River_Embankment_Walls", coll)
    tag_object(obj, ctx, layer="embankment", sections=count)
    ctx.count("embankment_sections", count)
    return obj


# ---------------------------------------------------------------------------
# Public builder
# ---------------------------------------------------------------------------
def build_water(ctx: BuildContext) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender is required to build water")
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "water")
    stations = river_stations(ctx.data)
    ctx.extras["river_stations"] = stations
    river_obj = build_river_water(ctx, coll, stations)
    banks = build_river_banks(ctx, coll, stations)
    canals_obj = build_canals(ctx, coll)
    ponds_obj = build_ponds(ctx, coll)
    ghats_obj = build_ghats(ctx, coll, stations)
    walls_obj = build_embankment_walls(ctx, coll, stations)
    elapsed = time.perf_counter() - start
    result = {
        "river_segments": len(stations),
        "river_object": river_obj.name if river_obj else None,
        "bank_objects": [b.name for b in banks if b],
        "canals_object": canals_obj.name if canals_obj else None,
        "ponds_object": ponds_obj.name if ponds_obj else None,
        "ghats_object": ghats_obj.name if ghats_obj else None,
        "walls_object": walls_obj.name if walls_obj else None,
        "ghats": len(ctx.extras.get("ghats", [])),
        "seconds": round(elapsed, 3),
    }
    ctx.meta["water"] = result
    ctx.count("water_builds")
    return result


def water_profile(city: CityData, samples: int = 32) -> list[dict[str, float]]:
    """Along-river width profile for reports and the UI."""
    stations = river_stations(city, spacing=max(20.0, polyline_length(city.river_points) / max(4, samples)))
    if not stations:
        return []
    step = max(1, len(stations) // samples)
    return [{"station": st["i"], "s_m": round(st["s"], 1), "width_m": round(st["width"], 1),
             "x": round(st["x"], 1), "y": round(st["y"], 1)} for st in stations[::step]]


def water_report(city: CityData, settings: BuildSettings | None = None) -> dict[str, Any]:
    settings = settings or BuildSettings()
    stations = river_stations(city)
    widths = [st["width"] for st in stations] or [0.0]
    cap = pond_limit(settings)
    return {
        "river_name": city.river.get("name") if city.river else "Bhairab River",
        "river_length_m": round(polyline_length(city.river_points), 1),
        "river_samples": len(stations),
        "river_width_min_m": round(min(widths), 1), "river_width_max_m": round(max(widths), 1),
        "river_width_mean_m": round(sum(widths) / max(1, len(widths)), 1),
        "waterbodies_total": len(city.waterbodies),
        "waterbodies_built": len(city.waterbodies) if cap <= 0 else min(cap, len(city.waterbodies)),
        "canals": len(city.canal_list),
        "water_level": WATER_LEVEL,
        "largest_waterbodies": [
            {"ref": wb.get("ref"), "name": wb.get("name"), "kind": wb.get("kind"),
             "area_m2": wb.get("area_m2")} for wb in city.waterbodies[:6]
        ],
    }


def river_crossing_near(city: CityData, x: float, y: float, radius: float = 110.0) -> bool:
    return city.distance_to_river(x, y, radius + 10.0) <= radius


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_water(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
