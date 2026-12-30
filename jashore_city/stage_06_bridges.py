"""Stage 06 - Bridges: detailed decks, piers, trusses/arches, railings and lamps.

Every OSM bridge-tagged road plus every road that geometrically crosses the
Bhairab River is upgraded here from a flat ribbon to a multi-part structure:
ramped deck, footpaths, girders, piers, abutments, railings, lamp columns,
sign gantries and either a steel truss or a landmark arch span.
"""
from __future__ import annotations

import math
import time
from typing import Any, Sequence

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403
from .stage_05_roads import (  # noqa: F401
    ROAD_BASE_LIFT, is_bridge_road, polyline_arclengths, road_crosses_river, road_width, road_z, smoothed_road_points,
)


# ---------------------------------------------------------------------------
# Bridge site discovery
# ---------------------------------------------------------------------------
def _extend_end(points: Sequence[tuple[float, float]], at_start: bool, distance: float) -> tuple[float, float]:
    if len(points) < 2:
        return points[0]
    if at_start:
        a, b = points[1], points[0]
    else:
        a, b = points[-2], points[-1]
    t = v_norm2(v_sub(b, a))
    return (b[0] + t[0] * distance, b[1] + t[1] * distance)


def preferred_bridge_style(road: dict[str, Any], crosses_river: bool, span: float) -> str:
    name = f"{road.get('name', '')} {road.get('name_bn', '')}".lower()
    if "সেতু" in name or "bridge" in name and int(road.get("rank", 4)) <= 1 and span > 55.0:
        return "arch"
    if crosses_river:
        if "daratana" in name:
            return "truss"
        if span >= 58.0:
            return "truss"
        if span >= 34.0:
            return "girder"
        return "slab"
    if span >= 26.0:
        return "girder"
    return "slab"


def bridge_sites(city: CityData, settings: BuildSettings | None = None) -> list[dict[str, Any]]:
    """Collect bridges in the build extent, with approach extensions and styles."""
    settings = settings or BuildSettings()
    sites: list[dict[str, Any]] = []
    for road in city.roads:
        if not is_bridge_road(city, road):
            continue
        pts = smoothed_road_points(road, settings.preset)
        if len(pts) < 2:
            continue
        raw_span = polyline_length(pts)
        if raw_span < 9.0:
            continue
        cx, cy = polyline_centroid(pts)
        if not city.in_bounds(cx, cy, 80.0):
            continue
        crosses = road_crosses_river(city, road)
        rank = int(road.get("rank", 4))
        approach = 30.0 if crosses else (16.0 if rank <= 2 else 10.0)
        start_ext = _extend_end(pts, True, approach)
        end_ext = _extend_end(pts, False, approach)
        extended = [start_ext] + list(pts) + [end_ext]
        total = polyline_length(extended)
        style = preferred_bridge_style(road, crosses, raw_span)
        name = road.get("name") or road.get("name_bn") or road.get("ref") or "Bridge"
        sites.append({
            "road": road, "ref": road.get("ref") or road.get("id"), "name": name,
            "name_bn": road.get("name_bn") or "", "rank": rank,
            "width": max(road_width(road), 8.0) if crosses else max(road_width(road), 6.0),
            "points": extended, "raw_points": list(pts), "center": (round(cx, 1), round(cy, 1)),
            "raw_span": round(raw_span, 1), "total_span": round(total, 1),
            "approach": approach, "crosses_river": crosses, "style": style,
            "clearance": 3.25 if crosses else 1.85,
            "material": "asphalt_trunk" if rank <= 1 else "asphalt_secondary",
            "priority": (0 if crosses else 2) + rank,
        })
    sites.sort(key=lambda s: (s["priority"], -s["raw_span"]))
    return sites


# ---------------------------------------------------------------------------
# Deck elevation profile
# ---------------------------------------------------------------------------
def _deck_z_profile(city: CityData, site: dict[str, Any], stations: Sequence[tuple[float, float]],
                    s_values: Sequence[float]) -> list[float]:
    total = max(1.0, s_values[-1])
    approach = site["approach"] + site["raw_span"] * 0.30
    uplift = site["clearance"]
    zs: list[float] = []
    for (x, y), s in zip(stations, s_values):
        base = terrain_elevation(city, x, y, include_ponds=False) + ROAD_BASE_LIFT
        up = smoothstep(0.0, approach, s) * smoothstep(total, total - approach, s)
        # A gentle extra crown over the middle keeps the deck from looking ruler-flat.
        crest = math.sin(clamp((s - approach * 0.5) / max(1.0, total - approach), 0.0, 1.0) * math.pi)
        zs.append(base + uplift * up + 0.20 * crest * up)
    return zs


def _station_rows(stations: Sequence[tuple[float, float]], tangents: Sequence[tuple[float, float]],
                  widths: Sequence[float], zs: Sequence[float], lateral_columns: Sequence[float]
                  ) -> list[list[tuple[float, float, float]]]:
    rows = []
    for i, (p, t, z, w) in enumerate(zip(stations, tangents, widths, zs)):
        nx, ny = -t[1], t[0]
        row = []
        for c in lateral_columns:
            # positive c is left of travel direction
            row.append((p[0] + nx * w * 0.5 * c, p[1] + ny * w * 0.5 * c, z))
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Deck, girders and footpaths
# ---------------------------------------------------------------------------
def _build_deck(mb: MeshBuilder, city: CityData, site: dict[str, Any],
                stations: Sequence[tuple[float, float]], tangents: Sequence[tuple[float, float]],
                s_values: Sequence[float], zs: Sequence[float]) -> None:
    width = site["width"]
    n = len(stations)
    # Top road surface: left curb, left lane, crown, right lane, right curb.
    top_cols = (-1.0, -0.62, 0.0, 0.62, 1.0)
    rows = []
    for i, (p, t, z, w) in enumerate(zip(stations, tangents, zs, [width] * n)):
        nx, ny = -t[1], t[0]
        row = []
        for c in top_cols:
            crown = 0.045 * (1.0 - abs(c))
            row.append((p[0] + nx * w * 0.5 * c, p[1] + ny * w * 0.5 * c, z + crown))
        rows.append(row)
    mb.add_grid_surface(rows, site["material"], double_sided=False)
    # Underside slab and side faces.
    slab_thickness = 0.55 if site["style"] != "slab" else 0.42
    for i in range(n - 1):
        p0, p1 = stations[i], stations[i + 1]
        t0, t1 = tangents[i], tangents[i + 1]
        z0, z1 = zs[i], zs[i + 1]
        n0 = (-t0[1], t0[0])
        n1 = (-t1[1], t1[0])
        l0 = (p0[0] + n0[0] * width * 0.5, p0[1] + n0[1] * width * 0.5)
        l1 = (p1[0] + n1[0] * width * 0.5, p1[1] + n1[1] * width * 0.5)
        r0 = (p0[0] - n0[0] * width * 0.5, p0[1] - n0[1] * width * 0.5)
        r1 = (p1[0] - n1[0] * width * 0.5, p1[1] - n1[1] * width * 0.5)
        # Side fascia panels
        mb.add_quad((l0[0], l0[1], z0 - 0.05), (l1[0], l1[1], z1 - 0.05),
                    (l1[0], l1[1], z1 - slab_thickness), (l0[0], l0[1], z0 - slab_thickness),
                    "bridge_concrete", double_sided=True)
        mb.add_quad((r0[0], r0[1], z0 - 0.05), (r1[0], r1[1], z1 - 0.05),
                    (r1[0], r1[1], z1 - slab_thickness), (r0[0], r0[1], z0 - slab_thickness),
                    "bridge_concrete", double_sided=True)
        # Underside panel
        mb.add_quad((l0[0], l0[1], z0 - slab_thickness), (l1[0], l1[1], z1 - slab_thickness),
                    (r1[0], r1[1], z1 - slab_thickness), (r0[0], r0[1], z0 - slab_thickness),
                    "concrete_dark", double_sided=True)
    # Raised footpaths on both sides.
    path_w = clamp(width * 0.085, 0.9, 1.8)
    lateral_edges = (1.0, 1.0 - 0.16 / width, 1.0 - 2.0 * path_w / width)
    for side in (1, -1):
        cols = [c * side for c in lateral_edges]
        if cols[0] < cols[-1]:
            cols = list(reversed(cols))
        path_rows = _station_rows(stations, tangents, [width] * n, [z + 0.24 for z in zs], cols)
        mb.add_grid_surface(path_rows, "sidewalk", double_sided=True)
        # inner curb face
        curb_cols = [side * lateral_edges[2], side * lateral_edges[2]]
        a_cols = [side * (1.0 - 2.0 * path_w / width), side * (1.0 - 2.0 * path_w / width)]
        top_pts, bottom_pts = [], []
        for i in range(n):
            p, t, z = stations[i], tangents[i], zs[i]
            nx, ny = -t[1], t[0]
            c = side * (1.0 - 2.0 * path_w / width)
            x, y = p[0] + nx * width * 0.5 * c, p[1] + ny * width * 0.5 * c
            top_pts.append((x, y, z + 0.24))
            bottom_pts.append((x, y, z - 0.08))
        for i in range(n - 1):
            mb.add_quad(bottom_pts[i], bottom_pts[i + 1], top_pts[i + 1], top_pts[i], "curb", True)
    # Longitudinal girders under the deck every station pair (major bridges only).
    if site["raw_span"] > 18.0:
        girder_count = 1 if width < 12.0 else (2 if width < 20.0 else 3)
        for k in range(girder_count):
            lat = 0.0 if girder_count == 1 else lerp(-0.55, 0.55, k / (girder_count - 1))
            for i in range(0, n - 1, 2):
                j = min(n - 1, i + 2)
                p0, p1 = stations[i], stations[j]
                t0 = tangents[i]
                z0, z1 = zs[i], zs[j]
                nx, ny = -t0[1], t0[0]
                length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                if length < 0.1:
                    continue
                cx = (p0[0] + p1[0]) * 0.5 + nx * width * 0.5 * lat
                cy = (p0[1] + p1[1]) * 0.5 + ny * width * 0.5 * lat
                cz = (z0 + z1) * 0.5 - slab_thickness - 0.34
                mb.add_box((cx, cy, cz), (length + 0.35, 0.52, 0.68), "bridge_steel",
                           rot_z=math.atan2(t0[1], t0[0]))


# ---------------------------------------------------------------------------
# Piers, abutments and foundation caps
# ---------------------------------------------------------------------------
def _build_piers(mb: MeshBuilder, city: CityData, site: dict[str, Any],
                 stations: Sequence[tuple[float, float]], tangents: Sequence[tuple[float, float]],
                 s_values: Sequence[float], zs: Sequence[float]) -> int:
    total = s_values[-1]
    span = site["raw_span"]
    approach = site["approach"]
    inner_start = approach + 2.0
    inner_end = approach + span - 2.0
    if inner_end - inner_start < 8.0:
        inner_start, inner_end = total * 0.28, total * 0.72
    spacing = 22.0 if site["crosses_river"] else 12.0
    targets = [inner_start + (inner_end - inner_start) * (k + 1) / (int((inner_end - inner_start) / spacing) + 1)
               for k in range(int((inner_end - inner_start) / spacing) + 1)]
    width = site["width"]
    made = 0
    for target in targets:
        idx = min(range(len(s_values)), key=lambda i: abs(s_values[i] - target))
        p, t, z = stations[idx], tangents[idx], zs[idx]
        nx, ny = -t[1], t[0]
        angle = math.atan2(t[1], t[0])
        ground = terrain_elevation(city, p[0], p[1], include_ponds=False)
        if site["crosses_river"]:
            dist_r = city.distance_to_river(p[0], p[1], 120.0)
            if dist_r < site["width"] + 70.0:
                ground = min(ground, WATER_LEVEL - 1.45)
        base_z = ground - 0.65
        deck_bottom = z - 0.55
        if deck_bottom - base_z < 0.8:
            continue
        pier_height = deck_bottom - base_z
        # Twin octagonal piers under the deck, joined by a cap beam.
        if width >= 11.0:
            offsets = (-width * 0.24, width * 0.24)
        else:
            offsets = (0.0,)
        for off in offsets:
            px = p[0] + nx * off
            py = p[1] + ny * off
            mb.add_cylinder((px, py, base_z), 0.82 if site["crosses_river"] else 0.58, pier_height - 0.35,
                            12, "bridge_concrete", top_mat="bridge_concrete", base=False,
                            rot_z=angle, top_radius=0.72)
            # Waterline collar ring
            if base_z < WATER_LEVEL < deck_bottom:
                mb.add_cylinder((px, py, WATER_LEVEL - 0.15), 1.05, 0.42, 12, "concrete_dark",
                                top_mat="concrete_dark")
        cap_w = width * 0.68 if width >= 11.0 else width * 0.78
        mb.add_box((p[0], p[1], deck_bottom - 0.22), (cap_w, 1.65, 0.48), "bridge_concrete",
                   rot_z=angle, top_mat="bridge_concrete")
        # Pile footing block at the base.
        mb.add_box((p[0], p[1], base_z + 0.22), (cap_w * 0.82, 2.8, 0.5), "concrete_dark",
                   rot_z=angle, top_mat="concrete_dark")
        made += 1
    # End abutments.
    for idx in (0, len(stations) - 1):
        p, t, z = stations[idx], tangents[idx], zs[idx]
        angle = math.atan2(t[1], t[0])
        mb.add_box((p[0], p[1], z - 0.78), (3.2, width + 2.6, 1.74), "bridge_concrete",
                   rot_z=angle, top_mat="ghat_concrete")
        # Wing walls flanking the approach.
        nx, ny = -t[1], t[0]
        for side in (-1, 1):
            wx = p[0] + nx * (width * 0.5 + 1.55) * side
            wy = p[1] + ny * (width * 0.5 + 1.55) * side
            mb.add_box((wx, wy, z - 0.35), (5.4, 0.55, 2.2), "bridge_concrete",
                       rot_z=angle, top_mat="bridge_concrete", taper=0.82)
    return made


# ---------------------------------------------------------------------------
# Railings and lamp columns
# ---------------------------------------------------------------------------
def _build_railings(mb: MeshBuilder, site: dict[str, Any], stations: Sequence[tuple[float, float]],
                    tangents: Sequence[tuple[float, float]], s_values: Sequence[float],
                    zs: Sequence[float]) -> None:
    width = site["width"]
    n = len(stations)
    if n < 2:
        return
    rail_mat = "bridge_paint" if site["style"] in ("arch", "truss") else "bridge_rail"
    for side in (1, -1):
        edge_pts = []
        for p, t, z in zip(stations, tangents, zs):
            nx, ny = -t[1], t[0]
            x = p[0] + nx * (width * 0.5 + 0.12) * side
            y = p[1] + ny * (width * 0.5 + 0.12) * side
            edge_pts.append((x, y, z + 0.24))
        top = [(x, y, z + 1.15) for x, y, z in edge_pts]
        mid = [(x, y, z + 0.70) for x, y, z in edge_pts]
        low = [(x, y, z + 0.38) for x, y, z in edge_pts]
        mb.add_tube(top, 0.075, 6, rail_mat)
        mb.add_tube(mid, 0.045, 6, rail_mat)
        mb.add_tube(low, 0.045, 6, rail_mat)
        # Posts every second station (12 m) plus ends.
        for i in range(0, n, 2):
            x, y, z = edge_pts[i]
            mb.add_box((x, y, z + 0.58), (0.16, 0.16, 1.16), rail_mat,
                       top_mat=rail_mat)
        if (n - 1) % 2 != 0:
            x, y, z = edge_pts[-1]
            mb.add_box((x, y, z + 0.58), (0.16, 0.16, 1.16), rail_mat, top_mat=rail_mat)


def _build_lamps(mb: MeshBuilder, site: dict[str, Any], stations: Sequence[tuple[float, float]],
                 tangents: Sequence[tuple[float, float]], s_values: Sequence[float],
                 zs: Sequence[float]) -> int:
    if site["style"] == "slab":
        return 0
    width = site["width"]
    total = s_values[-1]
    spacing = 19.0
    count = max(2, int(total / spacing))
    made = 0
    for k in range(1, count):
        target = total * k / count
        idx = min(range(len(s_values)), key=lambda i: abs(s_values[i] - target))
        p, t, z = stations[idx], tangents[idx], zs[idx]
        side = 1 if k % 2 else -1
        nx, ny = -t[1], t[0]
        bx = p[0] + nx * (width * 0.5 + 0.45) * side
        by = p[1] + ny * (width * 0.5 + 0.45) * side
        # Pole, curved-out arm, lamp head.
        mb.add_cylinder((bx, by, z + 0.15), 0.11, 5.4, 8, "metal_dark", top_mat="metal_dark", top_radius=0.075)
        arm_x = bx - nx * 1.25 * side
        arm_y = by - ny * 1.25 * side
        mb.add_box(((bx + arm_x) * 0.5, (by + arm_y) * 0.5, z + 5.55), (0.10, 1.65, 0.10),
                   "metal_dark", rot_z=math.atan2(t[1], t[0]) + 0.0, top_mat="metal_dark")
        mb.add_sphere((arm_x, arm_y, z + 5.45), 0.27, 8, 4, "lamp_warm", scale=(1.4, 0.8, 0.55))
        made += 1
    return made


# ---------------------------------------------------------------------------
# Steel superstructure: arch or truss
# ---------------------------------------------------------------------------
def _superstructure_stations(site: dict[str, Any], stations: Sequence[tuple[float, float]],
                             s_values: Sequence[float]) -> tuple[int, int]:
    total = s_values[-1]
    approach = site["approach"] * 0.72
    start = approach
    if site["style"] == "arch":
        start = approach * 0.60
    end = total - start
    return (max(1, int(start / 6.0)), min(len(stations) - 2, int(end / 6.0)))


def _build_arch(mb: MeshBuilder, site: dict[str, Any], stations: Sequence[tuple[float, float]],
                tangents: Sequence[tuple[float, float]], s_values: Sequence[float],
                zs: Sequence[float]) -> int:
    width = site["width"]
    i0, i1 = _superstructure_stations(site, stations, s_values)
    if i1 - i0 < 3:
        return 0
    arch_h = clamp(site["raw_span"] * 0.16, 5.5, 12.5)
    steel = "bridge_paint"
    for side in (1, -1):
        chord = []
        for k in range(i0, i1 + 1):
            p, t, z = stations[k], tangents[k], zs[k]
            nx, ny = -t[1], t[0]
            u = (k - i0) / (i1 - i0)
            rise = arch_h * math.sin(math.pi * u) ** 0.72
            chord.append((p[0] + nx * (width * 0.5 + 0.42) * side,
                          p[1] + ny * (width * 0.5 + 0.42) * side, z + 1.05 + rise))
        mb.add_tube(chord, 0.26, 8, steel)
        # Parallel secondary rib for a boxed-arch look.
        chord2 = [(x, y, z - 0.45) for x, y, z in chord]
        mb.add_tube(chord2, 0.15, 6, steel)
        # Vertical hangers / spandrel posts.
        for k in range(i0, i1 + 1, 2):
            p, t, z = stations[k], tangents[k], zs[k]
            nx, ny = -t[1], t[0]
            x = p[0] + nx * (width * 0.5 + 0.42) * side
            y = p[1] + ny * (width * 0.5 + 0.42) * side
            top_z = chord[k - i0][2]
            base_z = z + 0.24
            mb.add_tube([(x, y, base_z), (x, y, top_z)], 0.065 if k % 4 else 0.09, 6, steel)
            if k % 4 == 0 and i0 < k < i1:
                u = (k - i0) / (i1 - i0)
                prev_k = max(i0, k - 2)
                prev_x, prev_y, prev_z = chord[prev_k - i0]
                mb.add_tube([(x, y, top_z), (prev_x, prev_y, prev_z - 0.15)], 0.055, 6, steel)
    # Cross braces linking the two arch ribs at the crown and quarter points.
    for frac in (0.25, 0.5, 0.75):
        k = int(round(lerp(i0, i1, frac)))
        p, t, z = stations[k], tangents[k], zs[k]
        nx, ny = -t[1], t[0]
        u = (k - i0) / (i1 - i0)
        rise = arch_h * math.sin(math.pi * u) ** 0.72
        zz = z + 1.05 + rise
        a = (p[0] + nx * (width * 0.5 + 0.42), p[1] + ny * (width * 0.5 + 0.42), zz)
        b = (p[0] - nx * (width * 0.5 + 0.42), p[1] - ny * (width * 0.5 + 0.42), zz)
        mb.add_tube([a, b], 0.12, 6, steel)
    ctx_h = arch_h
    site["arch_height"] = ctx_h
    return i1 - i0 + 1


def _build_truss(mb: MeshBuilder, site: dict[str, Any], stations: Sequence[tuple[float, float]],
                 tangents: Sequence[tuple[float, float]], s_values: Sequence[float],
                 zs: Sequence[float]) -> int:
    width = site["width"]
    i0, i1 = _superstructure_stations(site, stations, s_values)
    if i1 - i0 < 3:
        return 0
    height = clamp(site["raw_span"] * 0.09, 4.4, 6.8)
    steel = "bridge_paint"
    for side in (1, -1):
        top_chord, bottom_chord = [], []
        for k in range(i0, i1 + 1):
            p, t, z = stations[k], tangents[k], zs[k]
            nx, ny = -t[1], t[0]
            x = p[0] + nx * (width * 0.5 + 0.40) * side
            y = p[1] + ny * (width * 0.5 + 0.40) * side
            bottom_chord.append((x, y, z + 1.02))
            top_chord.append((x, y, z + 1.02 + height * (0.86 + 0.14 * math.sin(math.pi * (k - i0) / max(1, i1 - i0)))))
        mb.add_tube(top_chord, 0.20, 8, steel)
        mb.add_tube(bottom_chord, 0.16, 8, steel)
        # verticals and diagonals
        for k in range(i0, i1 + 1):
            mb.add_tube([bottom_chord[k - i0], top_chord[k - i0]], 0.065, 6, steel)
            if k < i1:
                mb.add_tube([top_chord[k - i0], bottom_chord[k + 1 - i0]], 0.055, 6, steel)
                mb.add_tube([bottom_chord[k - i0], top_chord[k + 1 - i0]], 0.042, 6, steel)
    # Top lateral bracing every fourth bay.
    for k in range(i0, i1 + 1, 4):
        p, t, z = stations[k], tangents[k], zs[k]
        nx, ny = -t[1], t[0]
        u = (k - i0) / max(1, i1 - i0)
        zz = z + 1.02 + height * (0.86 + 0.14 * math.sin(math.pi * u))
        a = (p[0] + nx * (width * 0.5 + 0.40), p[1] + ny * (width * 0.5 + 0.40), zz)
        b = (p[0] - nx * (width * 0.5 + 0.40), p[1] - ny * (width * 0.5 + 0.40), zz)
        mb.add_tube([a, b], 0.085, 6, steel)
    site["truss_height"] = height
    return i1 - i0 + 1


# ---------------------------------------------------------------------------
# Sign gantries and plaques
# ---------------------------------------------------------------------------
def _build_sign_gantry(mb: MeshBuilder, site: dict[str, Any], stations: Sequence[tuple[float, float]],
                       tangents: Sequence[tuple[float, float]], s_values: Sequence[float],
                       zs: Sequence[float]) -> None:
    width = site["width"]
    ends = [0, len(stations) - 1]
    for end_index in ends:
        p, t, z = stations[end_index], tangents[end_index], zs[end_index]
        nx, ny = -t[1], t[0]
        angle = math.atan2(t[1], t[0])
        dir_sign = 1.0 if end_index == 0 else -1.0
        # Put the gantry just inside the bridge approach, facing approaching traffic.
        px = p[0] - t[0] * 2.0 * dir_sign
        py = p[1] - t[1] * 2.0 * dir_sign
        for side in (-1, 1):
            x = px + nx * (width * 0.5 + 0.55) * side
            y = py + ny * (width * 0.5 + 0.55) * side
            mb.add_cylinder((x, y, z + 0.10), 0.12, 4.8, 8, "metal_galvanized", top_mat="metal_galvanized")
        mb.add_box((px, py, z + 4.72), (0.22, width + 1.3, 0.20), "metal_galvanized",
                   rot_z=angle, top_mat="metal_galvanized")
        # Green name board with white reflective strips (text is added by the label stage).
        mb.add_box((px, py, z + 5.38), (0.10, min(width * 0.82, 13.5), 1.15), "sign_green",
                   rot_z=angle, top_mat="sign_white")
        label = site["name"][:26]
        site["sign"] = label


# ---------------------------------------------------------------------------
# Single bridge assembly
# ---------------------------------------------------------------------------
def build_single_bridge(ctx: BuildContext, coll: Any, site: dict[str, Any]) -> Any | None:
    city = ctx.data
    pts = resample_polyline(site["points"], 6.0)
    if len(pts) < 3:
        return None
    s_values = polyline_arclengths(pts)
    tangents = []
    for i in range(len(pts)):
        if i == 0:
            tangents.append(v_norm2(v_sub(pts[1], pts[0])))
        elif i == len(pts) - 1:
            tangents.append(v_norm2(v_sub(pts[-1], pts[-2])))
        else:
            tangents.append(v_norm2(v_sub(pts[i + 1], pts[i - 1])))
    zs = _deck_z_profile(city, site, pts, s_values)
    mb = MeshBuilder(f"Bridge_{sanitize_identifier(site['ref'], 'Bridge')}")
    _build_deck(mb, city, site, pts, tangents, s_values, zs)
    piers = _build_piers(mb, city, site, pts, tangents, s_values, zs)
    _build_railings(mb, site, pts, tangents, s_values, zs)
    lamps = _build_lamps(mb, site, pts, tangents, s_values, zs)
    extra = 0
    if site["style"] == "arch":
        extra = _build_arch(mb, site, pts, tangents, s_values, zs)
    elif site["style"] == "truss":
        extra = _build_truss(mb, site, pts, tangents, s_values, zs)
    if site["style"] != "slab" or site["raw_span"] > 22.0:
        _build_sign_gantry(mb, site, pts, tangents, s_values, zs)
    name = f"Bridge_{sanitize_identifier(site['ref'], 'Bridge')}_{sanitize_identifier(site['name'], 'Span', 26)}"
    obj = mb.to_object(ctx, name[:63], coll)
    if obj is None:
        return None
    tag_object(obj, ctx, layer="bridge", category="bridge", bridge_name=site["name"],
               ref=site["ref"], style=site["style"], span_m=site["raw_span"],
               width_m=site["width"], piers=piers, lamps=lamps,
               crosses_river=site["crosses_river"], clearance_m=site["clearance"])
    # Anchor empties help the UI, camera tours and reports locate each bridge.
    mid = len(pts) // 2
    obj[f"{PROP_PREFIX}center_x"] = round(pts[mid][0], 2)
    obj[f"{PROP_PREFIX}center_y"] = round(pts[mid][1], 2)
    obj[f"{PROP_PREFIX}deck_z"] = round(zs[mid], 2)
    ctx.count("bridges", 1)
    ctx.count("bridge_piers", piers)
    ctx.count("bridge_lamps", lamps)
    ctx.count("bridge_superstructure_bays", extra)
    site_info = {
        "name": site["name"], "ref": site["ref"], "style": site["style"],
        "x": round(pts[mid][0], 1), "y": round(pts[mid][1], 1), "z": round(zs[mid], 2),
        "span_m": site["raw_span"], "total_span_m": site["total_span"], "width_m": site["width"],
        "piers": piers, "lamps": lamps, "crosses_river": site["crosses_river"],
        "object": obj.name,
    }
    if "arch_height" in site:
        site_info["arch_height"] = round(site["arch_height"], 2)
    if "truss_height" in site:
        site_info["truss_height"] = round(site["truss_height"], 2)
    return site_info


def build_bridges(ctx: BuildContext) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender is required to build bridges")
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "bridges")
    sites = bridge_sites(ctx.data, ctx.settings)
    # Performance mode keeps river crossings plus the largest road bridges.
    if str(ctx.settings.preset).upper() == "PERFORMANCE":
        sites = [s for s in sites if s["crosses_river"] or s["raw_span"] >= 20.0][:8]
    built: list[dict[str, Any]] = []
    for site in sites:
        try:
            info = build_single_bridge(ctx, coll, site)
            if info:
                built.append(info)
        except Exception as exc:
            ctx.warn(f"Bridge {site.get('name')} skipped: {exc}")
    ctx.extras["bridges"] = built
    result = {
        "bridges_built": len(built), "styles": sorted({b["style"] for b in built}),
        "river_crossings": sum(1 for b in built if b["crosses_river"]),
        "piers": ctx.stats.get("bridge_piers", 0), "lamps": ctx.stats.get("bridge_lamps", 0),
        "bridges": built, "seconds": round(time.perf_counter() - start, 3),
    }
    ctx.meta["bridges"] = result
    ctx.count("bridge_builds")
    return result


def bridge_report(city: CityData, settings: BuildSettings | None = None) -> dict[str, Any]:
    sites = bridge_sites(city, settings or BuildSettings())
    return {
        "count": len(sites),
        "river_crossings": sum(1 for s in sites if s["crosses_river"]),
        "by_style": {style: sum(1 for s in sites if s["style"] == style)
                     for style in sorted({s["style"] for s in sites})},
        "longest": sorted([
            {"name": s["name"], "ref": s["ref"], "raw_span_m": s["raw_span"],
             "total_span_m": s["total_span"], "style": s["style"], "crosses_river": s["crosses_river"]}
            for s in sites
        ], key=lambda s: -s["total_span_m"])[:8],
    }


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_bridges(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
