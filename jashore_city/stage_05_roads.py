"""Stage 05 - Road Network: ribbons, sidewalks, markings and junctions.

Road centrelines come from the real OSM extract in data/roads.json. This stage
turns them into metric ribbon meshes with a subtle crown, raised footpaths on
major roads, lane and centre markings, zebra crossings and merged junction
patches. Roads that cross the Bhairab River (or carry bridge=yes) are skipped
here and rebuilt as full bridge structures in Stage 06.
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Any, Iterable, Sequence

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

ROAD_BASE_LIFT = 0.085
MARKING_LIFT = 0.135
JUNCTION_LIFT = 0.11
SIDEWALK_LIFT = 0.17

MARKING_BUDGET = {"PERFORMANCE": 1100, "BALANCED": 3200, "DETAIL": 7000, "CINEMATIC": 9500}
ZEBRA_BUDGET = {"PERFORMANCE": 28, "BALANCED": 75, "DETAIL": 140, "CINEMATIC": 190}
SIDEWALK_RANKS = {0, 1, 2, 3}
SIDEWALK_WIDTH = {0: 3.0, 1: 2.6, 2: 2.3, 3: 1.8}


# ---------------------------------------------------------------------------
# Road selection and geometric helpers
# ---------------------------------------------------------------------------
def road_material(road: dict[str, Any]) -> str:
    return ROAD_MATERIAL_BY_CLASS.get(str(road.get("highway", "")), "asphalt_local")


def road_width(road: dict[str, Any]) -> float:
    default = {0: 24.0, 1: 18.0, 2: 15.0, 3: 12.0, 4: 9.0, 5: 7.0, 6: 5.5}.get(int(road.get("rank", 4)), 7.0)
    width = float(road.get("width_m", default) or default)
    if int(road.get("lanes", 1) or 1) > 1 and width < 6.5:
        width = max(width, 6.5)
    return clamp(width, 3.8, 34.0)


def road_z(city: CityData, x: float, y: float, lift: float = ROAD_BASE_LIFT) -> float:
    return terrain_elevation(city, x, y, include_ponds=False) + lift


def road_crosses_river(city: CityData, road: dict[str, Any]) -> bool:
    """True when any raw road segment intersects the Bhairab centreline."""
    if not city.river_points:
        return False
    pts = road.get("points") or []
    river = city.river_points
    for a, b in zip(pts, pts[1:]):
        for c, d in zip(river, river[1:]):
            if segment_intersection(a, b, c, d) is not None:
                return True
    return False


def is_bridge_road(city: CityData, road: dict[str, Any]) -> bool:
    return bool(road.get("bridge")) or road_crosses_river(city, road)


def smoothed_road_points(road: dict[str, Any], preset: str = "BALANCED") -> list[tuple[float, float]]:
    pts = dedupe_polyline(road.get("points") or [])
    if len(pts) < 2:
        return pts
    rank = int(road.get("rank", 4))
    if rank <= 3:
        subdivisions = 2 if str(preset).upper() in ("PERFORMANCE", "BALANCED") else 3
        return smooth_polyline(pts, subdivisions=subdivisions, max_segment=24.0)
    if rank == 4:
        return smooth_polyline(pts, subdivisions=1, max_segment=28.0)
    return pts


def prepare_road_polylines(city: CityData, settings: BuildSettings) -> list[dict[str, Any]]:
    """Select, smooth and annotate roads according to the active detail preset."""
    roads = select_roads_for_build(city, settings)
    out: list[dict[str, Any]] = []
    for road in roads:
        pts = smoothed_road_points(road, settings.preset)
        if len(pts) < 2:
            continue
        width = road_width(road)
        bridge = is_bridge_road(city, road)
        out.append({
            "road": road, "id": road.get("ref") or road.get("id"), "name": road.get("name") or "",
            "rank": int(road.get("rank", 4)), "highway": road.get("highway", "residential"),
            "lanes": int(road.get("lanes", 1) or 1), "oneway": bool(road.get("oneway")),
            "width": width, "points": pts, "bridge": bridge, "tunnel": bool(road.get("tunnel")),
            "material": road_material(road), "length": polyline_length(pts),
            "original_length": float(road.get("length_m", 0.0) or 0.0),
        })
    return out


def polyline_arclengths(points: Sequence[Sequence[float]]) -> list[float]:
    out = [0.0]
    for a, b in zip(points, points[1:]):
        out.append(out[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return out


def _crown_rows(city: CityData, points: Sequence[Sequence[float]], width: float,
                lift: float = ROAD_BASE_LIFT) -> list[list[tuple[float, float, float]]]:
    """Three-column ribbon (left / crowned centre / right) draped on terrain."""
    left, right = ribbon_vertices(points, width)
    rows: list[list[tuple[float, float, float]]] = []
    for p, l, r in zip(points, left, right):
        zc = road_z(city, p[0], p[1], lift + 0.032)
        zl = road_z(city, l[0], l[1], lift)
        zr = road_z(city, r[0], r[1], lift)
        rows.append([(l[0], l[1], zl), (p[0], p[1], zc), (r[0], r[1], zr)])
    return rows


# ---------------------------------------------------------------------------
# Surface builders
# ---------------------------------------------------------------------------
def _add_road_edge_skirt(mb: MeshBuilder, city: CityData, points: Sequence[Sequence[float]],
                         left: Sequence[Sequence[float]], right: Sequence[Sequence[float]],
                         material: str, lift: float) -> None:
    """Short vertical side faces make road edges read as a solid layer."""
    for i in range(len(points) - 1):
        for edge in (left, right):
            a, b = edge[i], edge[i + 1]
            za = road_z(city, a[0], a[1], lift)
            zb = road_z(city, b[0], b[1], lift)
            mb.add_quad((a[0], a[1], za), (b[0], b[1], zb),
                        (b[0], b[1], zb - 0.17), (a[0], a[1], za - 0.17), material, double_sided=True)


def build_road_surfaces(ctx: BuildContext, coll: Any, polylines: Sequence[dict[str, Any]],
                        include_bridges: bool = False) -> Any | None:
    city = ctx.data
    mb = MeshBuilder("Roads_Surface")
    made = 0
    for item in polylines:
        if item["bridge"] and not include_bridges:
            continue
        if item["tunnel"]:
            continue
        pts, width, material = item["points"], item["width"], item["material"]
        if len(pts) < 2:
            continue
        rows = _crown_rows(city, pts, width)
        mb.add_grid_surface(rows, material, double_sided=False)
        left, right = ribbon_vertices(pts, width)
        _add_road_edge_skirt(mb, city, pts, left, right, material, ROAD_BASE_LIFT)
        made += 1
        ctx.count("road_surfaces", 1)
        ctx.count("road_surface_faces", (len(pts) - 1) * 2)
    else:
        pass
    if made == 0:
        return None
    obj = mb.to_object(ctx, "Roads_Surface", coll)
    tag_object(obj, ctx, layer="road_surface", roads=made)
    return obj


def _sidewalk_rows(city: CityData, points: Sequence[Sequence[float]], side: int,
                   inner_offset: float, outer_offset: float) -> tuple[list[list[tuple[float, float, float]]], list[list[tuple[float, float, float]]]]:
    inner = offset_polyline(points, side * inner_offset)
    outer = offset_polyline(points, side * outer_offset)
    top_rows: list[list[tuple[float, float, float]]] = []
    curb_rows: list[list[tuple[float, float, float]]] = []
    for pin, pout in zip(inner, outer):
        zin_top = road_z(city, pin[0], pin[1], SIDEWALK_LIFT)
        zout_top = road_z(city, pout[0], pout[1], SIDEWALK_LIFT + 0.015)
        zin_bottom = road_z(city, pin[0], pin[1], ROAD_BASE_LIFT - 0.015)
        top_rows.append([(pin[0], pin[1], zin_top), (pout[0], pout[1], zout_top)])
        curb_rows.append([(pin[0], pin[1], zin_bottom), (pin[0], pin[1], zin_top)])
    return top_rows, curb_rows


def build_sidewalks(ctx: BuildContext, coll: Any, polylines: Sequence[dict[str, Any]]) -> Any | None:
    city = ctx.data
    mb = MeshBuilder("Roads_Sidewalks")
    made = 0
    for item in polylines:
        if item["bridge"] or item["tunnel"] or item["rank"] not in SIDEWALK_RANKS:
            continue
        if item["length"] < 22.0:
            continue
        pts, width, rank = item["points"], item["width"], item["rank"]
        sw = SIDEWALK_WIDTH.get(rank, 1.8)
        inner = width * 0.5 + 0.10
        outer = inner + sw
        for side in (1, -1):
            top_rows, curb_rows = _sidewalk_rows(city, pts, side, inner, outer)
            mb.add_grid_surface(top_rows, "sidewalk", double_sided=True)
            mb.add_grid_surface(curb_rows, "curb", double_sided=True)
            # Outer dropped edge joins the footpath to the terrain.
            outer_pts = offset_polyline(pts, side * outer)
            inner_pts = offset_polyline(pts, side * (outer - 0.24))
            outer_rows = []
            for pin, pout in zip(inner_pts, outer_pts):
                zi = road_z(city, pin[0], pin[1], SIDEWALK_LIFT + 0.01)
                zg = terrain_elevation(city, pout[0], pout[1], include_ponds=False) + 0.03
                outer_rows.append([(pout[0], pout[1], zg), (pout[0], pout[1], max(zg + 0.03, zi - 0.05))])
            mb.add_grid_surface(outer_rows, "curb", double_sided=True)
        made += 1
        ctx.count("sidewalk_roads", 1)
    if made == 0:
        return None
    obj = mb.to_object(ctx, "Roads_Sidewalks", coll)
    tag_object(obj, ctx, layer="sidewalks", roads=made)
    return obj


# ---------------------------------------------------------------------------
# Markings
# ---------------------------------------------------------------------------
def _stripe_quad(mb: MeshBuilder, city: CityData, center: Sequence[float], tangent: Sequence[float],
                 lateral: float, start_offset: float, length: float, stripe_width: float,
                 material: str, lift: float = MARKING_LIFT) -> None:
    nx, ny = -tangent[1], tangent[0]
    cx = center[0] + nx * lateral + tangent[0] * start_offset
    cy = center[1] + ny * lateral + tangent[1] * start_offset
    tx, ty = tangent[0], tangent[1]
    # corners of a thin strip centered at offset start_offset + length/2
    mid_x = cx + tx * length * 0.5
    mid_y = cy + ty * length * 0.5
    a = (mid_x - tx * length * 0.5 - nx * stripe_width * 0.5, mid_y - ty * length * 0.5 - ny * stripe_width * 0.5)
    b = (mid_x + tx * length * 0.5 - nx * stripe_width * 0.5, mid_y + ty * length * 0.5 - ny * stripe_width * 0.5)
    c = (mid_x + tx * length * 0.5 + nx * stripe_width * 0.5, mid_y + ty * length * 0.5 + ny * stripe_width * 0.5)
    d = (mid_x - tx * length * 0.5 + nx * stripe_width * 0.5, mid_y - ty * length * 0.5 + ny * stripe_width * 0.5)
    za = road_z(city, a[0], a[1], lift)
    zb = road_z(city, b[0], b[1], lift)
    zc = road_z(city, c[0], c[1], lift)
    zd = road_z(city, d[0], d[1], lift)
    mb.add_quad((a[0], a[1], za), (b[0], b[1], zb), (c[0], c[1], zc), (d[0], d[1], zd), material)


def _draw_dashed_line(mb: MeshBuilder, city: CityData, points: Sequence[Sequence[float]],
                      total_length: float, lateral: float, material: str, dash: float, gap: float,
                      stripe_width: float, budget: list[int], solid: bool = False,
                      start_at: float = 0.0, end_at: float | None = None) -> int:
    if total_length <= 1.0 or budget[0] <= 0:
        return 0
    end_limit = total_length - 1.2 if end_at is None else min(end_at, total_length)
    d = start_at + 1.2
    count = 0
    while d < end_limit and budget[0] > 0:
        seg_len = end_limit - d if solid else min(dash, end_limit - d)
        if seg_len < 0.35:
            break
        mid_d = d + seg_len * 0.5
        pos, tangent = sample_polyline(points, mid_d)
        _stripe_quad(mb, city, pos, tangent, lateral, 0.0, seg_len, stripe_width, material)
        count += 1
        budget[0] -= 1
        if solid:
            break
        d += dash + gap
    return count


def _draw_zebra(mb: MeshBuilder, city: CityData, points: Sequence[Sequence[float]],
                width: float, at_distance: float, budget: list[int]) -> int:
    if budget[0] <= 0:
        return 0
    total = polyline_length(points)
    d = clamp(at_distance, 2.0, max(2.0, total - 2.0))
    pos, tangent = sample_polyline(points, d)
    nx, ny = -tangent[1], tangent[0]
    span = max(4.0, width - 1.6)
    stripe_len = 3.0
    stripe_w = 0.42
    gap = 0.46
    count = max(4, int(span / (stripe_w + gap)))
    step = span / count
    for k in range(count):
        lateral = -span * 0.5 + (k + 0.5) * step
        _stripe_quad(mb, city, pos, tangent, lateral, 0.0, stripe_len, stripe_w, "road_marking_white")
    budget[0] -= 1
    return count


def build_road_markings(ctx: BuildContext, coll: Any, polylines: Sequence[dict[str, Any]]) -> Any | None:
    city = ctx.data
    mb = MeshBuilder("Roads_Markings")
    preset = str(ctx.settings.preset).upper()
    budget = [MARKING_BUDGET.get(preset, 3200)]
    zebra_budget = [ZEBRA_BUDGET.get(preset, 75)]
    total_dashes = 0
    total_zebras = 0
    # Major roads first, so the budget is spent where it is most visible.
    candidates = [p for p in polylines if not p["bridge"] and not p["tunnel"] and p["rank"] <= 3]
    candidates.sort(key=lambda p: (p["rank"], -p["length"]))
    for item in candidates:
        if budget[0] <= 0:
            break
        pts, width, lanes = item["points"], item["width"], item["lanes"]
        length = item["length"]
        if length < 16.0:
            continue
        lane_w = width / max(1, lanes)
        if item["oneway"]:
            # White dashed separators between same-direction lanes plus edge lines.
            if lanes >= 2:
                for k in range(1, lanes):
                    total_dashes += _draw_dashed_line(mb, city, pts, length, -width * 0.5 + lane_w * k,
                                                       "road_marking_white", 4.0, 6.0, 0.14, budget)
            else:
                total_dashes += _draw_dashed_line(mb, city, pts, length, 0.0, "road_marking_white",
                                                   4.0, 6.0, 0.14, budget)
        else:
            # Yellow centre line (solid near city core, dashed outside) and white lane separators.
            solid = item["rank"] <= 1 and length < 260.0
            total_dashes += _draw_dashed_line(mb, city, pts, length, 0.0, "road_marking_yellow",
                                               3.6, 4.8, 0.17, budget, solid=solid)
            if lanes >= 2:
                for k in range(1, lanes):
                    for side in (-1, 1):
                        lat = side * k * lane_w
                        if abs(lat) < width * 0.5 - 0.5:
                            total_dashes += _draw_dashed_line(mb, city, pts, length, lat,
                                                               "road_marking_white", 3.4, 7.0, 0.12, budget)
        # Zebra crossings and stop lines near both ends of important roads.
        if item["rank"] <= 2 or (item["rank"] == 3 and length > 90.0 and zebra_budget[0] > 0):
            if length > 24.0:
                _draw_zebra(mb, city, pts, width, 5.0, zebra_budget)
                _draw_zebra(mb, city, pts, width, length - 5.0, zebra_budget)
                total_zebras += 1
                # Stop bar on each approach, set back two metres from the zebra.
                for dpos in (8.6, length - 8.6):
                    if 4.0 < dpos < length - 4.0:
                        pos, tangent = sample_polyline(pts, dpos)
                        _stripe_quad(mb, city, pos, tangent, width * 0.25 if not item["oneway"] else 0.0,
                                     0.0, 0.42, max(2.5, width * 0.42), "road_marking_white")
    ctx.count("marking_dashes", total_dashes)
    ctx.count("zebra_locations", total_zebras)
    if mb.face_count() == 0:
        return None
    obj = mb.to_object(ctx, "Roads_Markings", coll)
    tag_object(obj, ctx, layer="road_markings", dashes=total_dashes, zebras=total_zebras)
    return obj


# ---------------------------------------------------------------------------
# Junction detection and patches
# ---------------------------------------------------------------------------
def junction_clusters(city: CityData, polylines: Sequence[dict[str, Any]], radius: float = 17.0,
                      max_rank: int = 4) -> list[dict[str, Any]]:
    """Cluster nearby road endpoints into junctions using union-find."""
    endpoints: list[dict[str, Any]] = []
    for pidx, item in enumerate(polylines):
        if item["bridge"] or item["rank"] > max_rank or len(item["points"]) < 2:
            continue
        for end_index, pt in ((0, item["points"][0]), (-1, item["points"][-1])):
            if not city.in_bounds(pt[0], pt[1], 10.0):
                continue
            endpoints.append({"x": pt[0], "y": pt[1], "poly": pidx, "end": end_index, "rank": item["rank"],
                              "width": item["width"], "name": item["name"]})
    n = len(endpoints)
    if n < 2:
        return []
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    cell = max(8.0, radius)
    for i, ep in enumerate(endpoints):
        gx, gy = int(math.floor(ep["x"] / cell)), int(math.floor(ep["y"] / cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    if math.hypot(ep["x"] - endpoints[j]["x"], ep["y"] - endpoints[j]["y"]) <= radius:
                        union(i, j)
        grid[(gx, gy)].append(i)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    clusters: list[dict[str, Any]] = []
    for members in groups.values():
        polys = {endpoints[i]["poly"] for i in members}
        if len(polys) < 2:
            continue
        xs = [endpoints[i]["x"] for i in members]
        ys = [endpoints[i]["y"] for i in members]
        widths = [endpoints[i]["width"] for i in members]
        ranks = [endpoints[i]["rank"] for i in members]
        names = sorted({endpoints[i]["name"] for i in members if endpoints[i]["name"]})
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        # Reject elongated clusters that merged along a nearly straight road.
        spread = max(math.hypot(x - cx, y - cy) for x, y in zip(xs, ys))
        if spread > radius * 0.95 and len(polys) < 3:
            continue
        clusters.append({
            "x": round(cx, 2), "y": round(cy, 2), "road_count": len(polys), "endpoint_count": len(members),
            "max_width": round(max(widths), 1), "min_rank": min(ranks), "names": names,
            "spread": round(spread, 1),
            "radius": round(clamp(max(widths) * 0.62, 5.5, 15.5), 2),
        })
    # Merge near-duplicate clusters (two close endpoint clusters on the same junction).
    clusters.sort(key=lambda c: -c["road_count"])
    kept: list[dict[str, Any]] = []
    for c in clusters:
        if any(math.hypot(c["x"] - k["x"], c["y"] - k["y"]) < 9.0 for k in kept):
            continue
        kept.append(c)
    return kept


def build_junction_patches(ctx: BuildContext, coll: Any, clusters: Sequence[dict[str, Any]]) -> Any | None:
    city = ctx.data
    mb = MeshBuilder("Roads_Junctions")
    made = 0
    for c in clusters:
        z = road_z(city, c["x"], c["y"], JUNCTION_LIFT)
        material = "asphalt_trunk" if c["min_rank"] <= 1 else "asphalt_secondary" if c["min_rank"] <= 3 else "asphalt_local"
        mb.add_cylinder((c["x"], c["y"], z), c["radius"], 0.025, 20, material, top_mat=material)
        made += 1
    if made == 0:
        return None
    obj = mb.to_object(ctx, "Roads_Junctions", coll)
    tag_object(obj, ctx, layer="junctions", junctions=made)
    ctx.count("junctions", made)
    ctx.extras["junctions"] = [
        {"x": c["x"], "y": c["y"], "z": round(road_z(city, c["x"], c["y"]), 2), "radius": c["radius"],
         "roads": c["road_count"], "rank": c["min_rank"], "names": c["names"][:5]}
        for c in clusters
    ]
    return obj


# ---------------------------------------------------------------------------
# Roundabouts and bus-bay curb stones (small readable urban details)
# ---------------------------------------------------------------------------
def build_roundabouts(ctx: BuildContext, coll: Any, clusters: Sequence[dict[str, Any]]) -> Any | None:
    """Add a landscaped island to the busiest high-degree junctions."""
    city = ctx.data
    mb = MeshBuilder("Roads_Roundabout_Islands")
    made = 0
    for c in sorted(clusters, key=lambda k: (-k["road_count"], k["min_rank"]))[:6]:
        if c["road_count"] < 4 or c["max_width"] < 11.0:
            continue
        r = clamp(c["radius"] * 0.42, 2.2, 4.8)
        z = road_z(city, c["x"], c["y"], JUNCTION_LIFT + 0.03)
        mb.add_cylinder((c["x"], c["y"], z), r, 0.30, 20, "curb", top_mat="curb")
        mb.add_cylinder((c["x"], c["y"], z + 0.30), r * 0.78, 0.14, 20, "terrain_grass", top_mat="terrain_grass")
        # Small central shrub cluster
        mb.add_sphere((c["x"], c["y"], z + 0.95), r * 0.42, 8, 5, "leaf_mid", scale=(1.0, 1.0, 0.8))
        made += 1
    if made == 0:
        return None
    obj = mb.to_object(ctx, "Roads_Roundabout_Islands", coll, smooth=False)
    tag_object(obj, ctx, layer="roundabouts", count=made)
    ctx.count("roundabout_islands", made)
    return obj


# ---------------------------------------------------------------------------
# Public builder
# ---------------------------------------------------------------------------
def build_roads(ctx: BuildContext) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender is required to build roads")
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "roads")
    polylines = prepare_road_polylines(ctx.data, ctx.settings)
    ctx.extras["road_polylines"] = polylines
    surface = build_road_surfaces(ctx, coll, polylines)
    sidewalks = build_sidewalks(ctx, coll, polylines)
    markings = build_road_markings(ctx, coll, polylines)
    clusters = junction_clusters(ctx.data, polylines)
    junctions = build_junction_patches(ctx, coll, clusters)
    roundabouts = build_roundabouts(ctx, coll, clusters)
    built = [p for p in polylines if not p["bridge"] and not p["tunnel"]]
    result = {
        "selected": len(polylines), "built": len(built),
        "bridges_deferred": sum(1 for p in polylines if p["bridge"]),
        "km_built": round(sum(p["length"] for p in built) / 1000.0, 1),
        "surface_object": surface.name if surface else None,
        "sidewalk_object": sidewalks.name if sidewalks else None,
        "markings_object": markings.name if markings else None,
        "junctions_object": junctions.name if junctions else None,
        "junctions": len(clusters), "roundabouts": ctx.stats.get("roundabout_islands", 0),
        "seconds": round(time.perf_counter() - start, 3),
    }
    ctx.meta["roads"] = result
    ctx.count("road_builds")
    return result


def road_network_report(city: CityData, settings: BuildSettings | None = None) -> dict[str, Any]:
    settings = settings or BuildSettings()
    polylines = prepare_road_polylines(city, settings)
    by_class: dict[str, dict[str, float]] = defaultdict(lambda: {"count": 0, "km": 0.0})
    for p in polylines:
        rec = by_class[p["highway"]]
        rec["count"] += 1
        rec["km"] = round(rec["km"] + p["length"] / 1000.0, 2)
    clusters = junction_clusters(city, polylines)
    return {
        "selected_roads": len(polylines),
        "built_roads": sum(1 for p in polylines if not p["bridge"] and not p["tunnel"]),
        "bridges_deferred": sum(1 for p in polylines if p["bridge"]),
        "total_km": round(sum(p["length"] for p in polylines) / 1000.0, 1),
        "by_class": dict(by_class),
        "junctions": len(clusters),
        "major_junctions": sum(1 for c in clusters if c["road_count"] >= 4),
        "named_roads": len({p["name"] for p in polylines if p["name"]}),
        "materials": sorted({p["material"] for p in polylines}),
    }


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_roads(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
