"""Stage 07 - City Blocks: road-frontage plots, zoning, walls, gates and yards.

Generic city fabric is generated around the real street network without touching
major landmarks, the river corridor, ponds, bridges or existing compounds. Each
plot is described by a ParcelSpec (pure data) so Stage 08 can build the house or
shop, Stage 10 can plant courtyard trees and Stage 19 can report on zoning.
"""
from __future__ import annotations

import math
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Sequence

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403
from .stage_05_roads import is_bridge_road, road_width, road_z  # noqa: F401

LOT_GAP_BY_ZONE = {"core": 2.8, "inner": 4.0, "outer": 6.0, "highway": 8.5}
WALL_THICKNESS = 0.26

STYLE_WEIGHTS = {
    "core": {"mixed_use": 30, "commercial": 22, "residential_mid": 29, "residential_low": 8,
             "shop_row": 6, "under_construction": 3, "tin_shed": 2},
    "inner": {"residential_mid": 30, "residential_low": 26, "mixed_use": 14, "bungalow": 10,
              "tin_shed": 8, "under_construction": 6, "shop_row": 4, "commercial": 2},
    "outer": {"residential_low": 35, "bungalow": 20, "tin_shed": 18, "residential_mid": 12,
              "under_construction": 8, "warehouse": 4, "shop_row": 3},
    "highway": {"warehouse": 26, "commercial": 20, "mixed_use": 18, "tin_shed": 16,
                "shop_row": 12, "under_construction": 8},
}

PLOT_MATERIALS = {
    "core": ("concrete", "sidewalk", "brick_red"),
    "inner": ("brick_red", "concrete", "terrain_soil"),
    "outer": ("terrain_soil", "terrain_grass", "brick_red"),
    "highway": ("concrete", "terrain_soil", "sidewalk"),
}

WALL_MATERIALS = {
    "core": ("brick_red", "plaster_cream", "plaster_mint", "plaster_white"),
    "inner": ("brick_red", "plaster_cream", "brick_dark", "plaster_sky"),
    "outer": ("brick_red", "brick_dark", "plaster_cream", "tin_rust"),
    "highway": ("brick_dark", "plaster_white", "tin_roof", "tin_rust"),
}


@dataclass
class ParcelSpec:
    ref: str = "P0000"
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    rotation: float = 0.0
    frontage: float = 16.0
    depth: float = 22.0
    area: float = 352.0
    zone: str = "inner"
    style: str = "residential_low"
    floors: int = 2
    building_width: float = 11.0
    building_depth: float = 11.0
    building_offset_x: float = 0.0
    building_offset_y: float = 0.0
    front_setback: float = 3.5
    side_setback: float = 2.0
    has_wall: bool = True
    wall_height: float = 2.0
    wall_material: str = "brick_red"
    plot_material: str = "concrete"
    gate_width: float = 3.4
    gate_side: int = 1
    road_ref: str = ""
    road_name: str = ""
    road_rank: int = 4
    side: int = 1
    seed: int = 0
    has_yard_shed: bool = False
    has_garden_bed: bool = False
    has_shop_front: bool = False
    roof_type: str = "flat"
    bed_position: tuple[float, float] = (0.0, 0.0)
    shed_position: tuple[float, float] = (0.0, 0.0)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def local_to_world(self, lx: float, ly: float) -> tuple[float, float]:
        c, s = math.cos(self.rotation), math.sin(self.rotation)
        return (self.x + lx * c - ly * s, self.y + lx * s + ly * c)

    def world_to_local(self, wx: float, wy: float) -> tuple[float, float]:
        c, s = math.cos(self.rotation), math.sin(self.rotation)
        dx, dy = wx - self.x, wy - self.y
        return (dx * c + dy * s, -dx * s + dy * c)

    def corners(self) -> list[tuple[float, float]]:
        hw, hd = self.frontage * 0.5, self.depth * 0.5
        local = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
        return [self.local_to_world(lx, ly) for lx, ly in local]

    def building_center_world(self) -> tuple[float, float]:
        return self.local_to_world(self.building_offset_x, self.building_offset_y)

    def building_polygon(self) -> list[tuple[float, float]]:
        hw, hd = self.building_width * 0.5, self.building_depth * 0.5
        ox, oy = self.building_offset_x, self.building_offset_y
        local = [(ox - hw, oy - hd), (ox + hw, oy - hd), (ox + hw, oy + hd), (ox - hw, oy + hd)]
        return [self.local_to_world(lx, ly) for lx, ly in local]

    def height(self) -> float:
        return self.floors * 3.15


# ---------------------------------------------------------------------------
# Zoning and style selection
# ---------------------------------------------------------------------------
def zone_for_location(city: CityData, x: float, y: float, road_rank: int = 4) -> str:
    cx, cy = city.city_core()
    distance = math.hypot(x - cx, y - cy)
    if distance < 820.0:
        return "core"
    if distance < 1850.0:
        return "inner"
    if road_rank <= 1 and distance > 950.0:
        return "highway"
    return "outer"


def lot_dimensions(zone: str, road_rank: int, rng: random.Random) -> tuple[float, float]:
    if zone == "core":
        frontage = rng.uniform(11.5, 20.0)
        depth = rng.uniform(15.0, 25.0)
    elif zone == "inner":
        frontage = rng.uniform(13.5, 23.0)
        depth = rng.uniform(19.0, 31.0)
    elif zone == "highway":
        frontage = rng.uniform(22.0, 36.0)
        depth = rng.uniform(26.0, 42.0)
    else:
        frontage = rng.uniform(17.0, 30.0)
        depth = rng.uniform(24.0, 40.0)
    if road_rank <= 1:
        frontage *= 1.14
        depth *= 1.08
    return (round(frontage, 2), round(depth, 2))


def choose_style(zone: str, road_rank: int, rng: random.Random) -> str:
    weights = dict(STYLE_WEIGHTS.get(zone, STYLE_WEIGHTS["inner"]))
    if road_rank <= 2:
        weights["commercial"] = weights.get("commercial", 0) + 16
        weights["mixed_use"] = weights.get("mixed_use", 0) + 18
        weights["shop_row"] = weights.get("shop_row", 0) + 10
        weights["bungalow"] = max(0, weights.get("bungalow", 0) - 8)
        weights["residential_low"] = max(0, weights.get("residential_low", 0) - 8)
    elif road_rank >= 5 and zone == "core":
        weights["commercial"] = max(0, weights.get("commercial", 0) - 8)
        weights["residential_mid"] = weights.get("residential_mid", 0) + 8
    styles = list(weights.keys())
    return weighted_choice(rng, styles, [weights[s] for s in styles])


def floors_for_style(style: str, zone: str, rng: random.Random) -> int:
    if style in ("commercial", "mixed_use", "shop_row"):
        return rng.randint(3, 6) if zone == "core" else rng.randint(2, 4)
    if style == "residential_mid":
        return rng.randint(3, 6) if zone == "core" else rng.randint(2, 4)
    if style == "under_construction":
        return rng.randint(1, 4) if zone != "outer" else rng.randint(1, 2)
    if style == "residential_low":
        return rng.choices([1, 2, 3], weights=[44, 46, 10], k=1)[0]
    if style == "bungalow":
        return rng.choices([1, 2], weights=[70, 30], k=1)[0]
    if style == "warehouse":
        return 1
    if style == "tin_shed":
        return 1
    return 1


def roof_type_for_style(style: str, rng: random.Random) -> str:
    if style in ("residential_low", "bungalow"):
        return rng.choices(["flat", "hip", "gable"], weights=[34, 38, 28], k=1)[0]
    if style in ("tin_shed", "warehouse"):
        return "tin_gable"
    if style == "mixed_use":
        return rng.choices(["flat", "hip"], weights=[76, 24], k=1)[0]
    return "flat"


# ---------------------------------------------------------------------------
# Collision bookkeeping
# ---------------------------------------------------------------------------
class _ParcelGrid:
    def __init__(self, cell: float = 46.0):
        self.cell = cell
        self.cells: dict[tuple[int, int], list[ParcelSpec]] = defaultdict(list)

    def key_range(self, xmin: float, ymin: float, xmax: float, ymax: float):
        x0, y0 = int(math.floor(xmin / self.cell)), int(math.floor(ymin / self.cell))
        x1, y1 = int(math.floor(xmax / self.cell)), int(math.floor(ymax / self.cell))
        for ix in range(x0, x1 + 1):
            for iy in range(y0, y1 + 1):
                yield (ix, iy)

    def add(self, parcel: ParcelSpec) -> None:
        xmin, ymin, xmax, ymax = polyline_bounds(parcel.corners())
        for key in self.key_range(xmin, ymin, xmax, ymax):
            self.cells[key].append(parcel)

    def collides(self, xmin: float, ymin: float, xmax: float, ymax: float, pad: float = 2.5) -> bool:
        for key in self.key_range(xmin - pad, ymin - pad, xmax + pad, ymax + pad):
            for other in self.cells.get(key, ()):
                ox0, oy0, ox1, oy1 = polyline_bounds(other.corners())
                if bbox_overlap((xmin, ymin, xmax, ymax), (ox0, oy0, ox1, oy1), pad=pad):
                    return True
        return False


def _water_conflict(city: CityData, x: float, y: float, radius: float) -> bool:
    if city.distance_to_river(x, y, radius + RIVER_HALF_WIDTH + 60.0) < radius + RIVER_HALF_WIDTH + 24.0:
        return True
    for idx in city.canals_index:
        if idx.distance(x, y, radius + 24.0) < radius * 0.55 + 10.0:
            return True
    if city.waterbody_index is not None and city.waterbody_index.near(x, y, radius * 0.72 + 6.0) is not None:
        return True
    return False


def _site_conflict(ctx: BuildContext, x: float, y: float, frontage: float, depth: float,
                   rng: random.Random, corner_pts: Sequence[Sequence[float]]) -> str | None:
    city = ctx.data
    if not city.in_bounds(x, y, -min(frontage, depth) * 0.35):
        return "bounds"
    radius = max(frontage, depth) * 0.5
    if _water_conflict(city, x, y, radius * 0.82):
        return "water"
    # Any road entering the lot is a hard conflict (frontage road stays outside).
    road_hit = city.road_index.nearest(x, y, radius=depth * 0.5 + 6.5, max_rank=6)
    if road_hit is not None and road_hit.distance < depth * 0.5 + 1.6:
        return "road"
    # Landmark compounds and listed POIs stay clear of generated plots.
    blocked, _clearance, _name = city.landmark_index.hero_clearances(x, y)
    if blocked:
        return "hero"
    if city.landmark_index.within(x, y, radius * 0.78 + 8.0):
        return "poi"
    # Keep away from bridge approaches.
    for bridge in ctx.extras.get("bridges", []):
        bx, by = bridge.get("x", 1e9), bridge.get("y", 1e9)
        if math.hypot(x - bx, y - by) < radius + bridge.get("total_span_m", 40.0) * 0.33:
            return "bridge"
    return None


# ---------------------------------------------------------------------------
# Parcel generation
# ---------------------------------------------------------------------------
def _candidate_roads(ctx: BuildContext) -> list[dict[str, Any]]:
    city = ctx.data
    cx, cy = city.city_core()
    roads = []
    for road in city.roads:
        if int(road.get("rank", 9)) not in (0, 1, 2, 3, 4, 5, 6):
            continue
        if is_bridge_road(city, road) or road.get("tunnel"):
            continue
        pts = road.get("points") or []
        if len(pts) < 2 or float(road.get("length_m", 0.0)) < 38.0:
            continue
        rx, ry = polyline_centroid(pts)
        if not city.in_bounds(rx, ry, 180.0):
            continue
        distance = math.hypot(rx - cx, ry - cy)
        rank = int(road.get("rank", 4))
        # Core, inner and outer roads all receive plots; local roads are cheap to fill.
        score = distance * 0.82 + rank * 165.0 + hash01(road.get("id", ""), seed=ctx.settings.seed) * 260.0
        if rank >= 5 and distance > 2200.0:
            score += 320.0
        roads.append((score, road))
    roads.sort(key=lambda item: item[0])
    return [road for _score, road in roads]


def _try_make_parcel(ctx: BuildContext, road: dict[str, Any], pt: tuple[float, float],
                     tangent: tuple[float, float], side: int, rng: random.Random,
                     ref_index: int) -> ParcelSpec | None:
    city = ctx.data
    rank = int(road.get("rank", 4))
    rw = road_width(road)
    sidewalk = 2.6 if rank <= 3 else (1.3 if rank == 4 else 0.8)
    tentative_zone = zone_for_location(city, pt[0], pt[1], rank)
    frontage, depth = lot_dimensions(tentative_zone, rank, rng)
    gap = LOT_GAP_BY_ZONE.get(tentative_zone, 4.0)
    setback = sidewalk + 0.75 + gap * 0.15
    # Local frame: X along the road, Y away from the road frontage.
    angle = math.atan2(tangent[1], tangent[0]) + (0.0 if side > 0 else math.pi)
    c, s = math.cos(angle), math.sin(angle)
    lx_offset = rw * 0.5 + sidewalk + 0.35 + depth * 0.5
    x = pt[0] - tangent[1] * lx_offset * side
    y = pt[1] + tangent[0] * lx_offset * side
    # For side=-1 the local Y points toward the road, so flip the centre back outwards.
    if side < 0:
        x = pt[0] + tangent[1] * lx_offset
        y = pt[1] - tangent[0] * lx_offset
    zone = zone_for_location(city, x, y, rank)
    if zone != tentative_zone:
        frontage, depth = lot_dimensions(zone, rank, rng)
    corners = [((x) + (px) * c - (py) * s, (y) + (px) * s + (py) * c)
               for px, py in ((-frontage / 2, -depth / 2), (frontage / 2, -depth / 2),
                              (frontage / 2, depth / 2), (-frontage / 2, depth / 2))]
    conflict = _site_conflict(ctx, x, y, frontage, depth, rng, corners)
    if conflict is not None:
        return None
    xmin, ymin, xmax, ymax = polyline_bounds(corners)
    grid: _ParcelGrid = ctx.extras.setdefault("_parcel_grid", _ParcelGrid())
    if grid.collides(xmin, ymin, xmax, ymax, pad=2.8):
        return None
    style = choose_style(zone, rank, rng)
    floors = floors_for_style(style, zone, rng)
    # Building footprint inside the plot.
    side_set = rng.uniform(1.1, 2.4) if zone != "core" else rng.uniform(0.7, 1.6)
    if style in ("shop_row", "commercial", "mixed_use"):
        side_set = rng.uniform(0.5, 1.2)
    if style == "warehouse":
        side_set = rng.uniform(1.6, 2.8)
    bwidth = max(6.5, frontage - side_set * 2.0)
    depth_ratio = rng.uniform(0.58, 0.78)
    if style in ("commercial", "mixed_use", "shop_row"):
        depth_ratio = rng.uniform(0.68, 0.84)
    if style in ("bungalow", "residential_low"):
        depth_ratio = rng.uniform(0.50, 0.68)
    if style == "warehouse":
        depth_ratio = rng.uniform(0.76, 0.88)
    bdepth = max(6.0, depth * depth_ratio)
    front_set = max(2.4, depth - bdepth - rng.uniform(2.2, 5.0))
    front_set = min(front_set, depth - bdepth - 1.8)
    if front_set < 1.4:
        front_set = 1.4
        bdepth = max(5.5, depth - front_set - 2.2)
    by = -depth * 0.5 + front_set + bdepth * 0.5
    bx = rng.uniform(-0.35, 0.35) * max(0.0, frontage - bwidth) * 0.5
    z = terrain_elevation(city, x, y, include_ponds=False)
    has_wall = style != "shop_row" and (style == "warehouse" or rng.random() < (0.86 if zone != "core" else 0.70))
    wall_height = rng.uniform(1.75, 2.35) if style != "tin_shed" else rng.uniform(1.3, 1.65)
    if style == "warehouse":
        wall_height = 2.6
    wall_material = weighted_choice(rng, list(WALL_MATERIALS[zone]), [3, 3, 2, 2])
    if style == "tin_shed" and rng.random() < 0.7:
        wall_material = "tin_rust"
    if style == "bungalow" and rng.random() < 0.45:
        wall_material = "plaster_cream"
    gate = rng.uniform(2.8, 4.2) if style not in ("warehouse", "shop_row") else rng.uniform(5.0, 7.5)
    gate = min(gate, frontage * 0.45)
    plot_material = rng.choice(PLOT_MATERIALS[zone])
    if style in ("bungalow",) and rng.random() < 0.7:
        plot_material = "terrain_grass"
    has_yard_shed = style in ("residential_low", "bungalow", "tin_shed", "under_construction") and rng.random() < 0.46
    has_garden_bed = style in ("bungalow", "residential_low") and rng.random() < 0.42 and depth * (1.0 - depth_ratio) > 7.0
    parcel = ParcelSpec(
        ref=f"P{ref_index:04d}", x=round(x, 2), y=round(y, 2), z=round(z, 3), rotation=angle,
        frontage=round(frontage, 2), depth=round(depth, 2), area=round(frontage * depth, 1),
        zone=zone, style=style, floors=floors, building_width=round(bwidth, 2),
        building_depth=round(bdepth, 2), building_offset_x=round(bx, 2), building_offset_y=round(by, 2),
        front_setback=round(front_set, 2), side_setback=round(side_set, 2), has_wall=has_wall,
        wall_height=round(wall_height, 2), wall_material=wall_material, plot_material=plot_material,
        gate_width=round(gate, 2), gate_side=1 if rng.random() < 0.5 else -1,
        road_ref=str(road.get("ref", "")), road_name=str(road.get("name", "") or ""), road_rank=rank,
        side=side, seed=rng.randint(1, 999999), has_yard_shed=has_yard_shed,
        has_garden_bed=has_garden_bed, has_shop_front=style in ("commercial", "mixed_use", "shop_row"),
        roof_type=roof_type_for_style(style, rng),
    )
    # Back-yard extras sit behind the building, away from the road.
    back_y = depth * 0.5 - 2.6
    parcel.shed_position = (parcel.local_to_world(-frontage * 0.25, back_y))
    parcel.bed_position = (parcel.local_to_world(frontage * 0.22, back_y - 0.6))
    grid.add(parcel)
    return parcel


def generate_parcels(ctx: BuildContext) -> list[ParcelSpec]:
    """Deterministically generate up to settings.max_buildings valid plots."""
    city = ctx.data
    target = max(0, int(ctx.settings.max_buildings or 0))
    if target == 0:
        return []
    rng = seeded_rng("parcels", city.manifest.get("version", ""), ctx.settings.seed)
    ctx.extras["_parcel_grid"] = _ParcelGrid()
    roads = _candidate_roads(ctx)
    parcels: list[ParcelSpec] = []
    attempts = 0
    max_attempts = target * 22 + 500
    rejected = Counter()
    ref_index = 0
    road_passes = 0
    while len(parcels) < target and attempts < max_attempts and road_passes < 3:
        road_passes += 1
        for road in roads:
            if len(parcels) >= target or attempts >= max_attempts:
                break
            pts = dedupe_polyline(road.get("points") or [])
            if len(pts) < 2:
                continue
            rank = int(road.get("rank", 4))
            total = polyline_length(pts)
            if total < 38.0:
                continue
            # Shorter frontage/gaps on later passes let us reach dense targets.
            base_step = (16.5 if rank >= 5 else 21.0) * (1.0 + 0.12 * (road_passes - 1))
            d = 8.0 + rng.random() * 4.0
            while d < total - 7.0 and len(parcels) < target and attempts < max_attempts:
                attempts += 1
                pos, tangent = sample_polyline(pts, d)
                side = 1 if rng.random() < 0.5 else -1
                for try_side in (side, -side):
                    parcel = _try_make_parcel(ctx, road, pos, tangent, try_side, rng, ref_index + 1)
                    if parcel is not None:
                        ref_index += 1
                        parcel.ref = f"P{ref_index:04d}"
                        parcels.append(parcel)
                        break
                else:
                    rejected["conflicts"] += 1
                d += base_step + rng.uniform(-2.0, 4.5)
    ctx.extras["parcel_attempts"] = attempts
    ctx.extras["parcel_rejections"] = dict(rejected)
    ctx.count("parcel_attempts", attempts)
    ctx.count("parcels", len(parcels))
    if len(parcels) < target:
        ctx.warn(f"Generated {len(parcels)} of {target} requested plots "
                 f"({attempts} candidate sites checked)")
    return parcels


# ---------------------------------------------------------------------------
# Compound geometry
# ---------------------------------------------------------------------------
def _wall_segment(mb: MeshBuilder, parcel: ParcelSpec, lx: float, ly: float, length: float,
                  along_x: bool, height: float, material: str, cap_material: str = "concrete") -> None:
    wx, wy = parcel.local_to_world(lx, ly)
    z = parcel.z + 0.06
    if along_x:
        mb.add_box((wx, wy, z + height * 0.5), (length, WALL_THICKNESS, height), material,
                   rot_z=parcel.rotation, top_mat=cap_material)
    else:
        mb.add_box((wx, wy, z + height * 0.5), (WALL_THICKNESS, length, height), material,
                   rot_z=parcel.rotation, top_mat=cap_material)


def build_compound(ctx: BuildContext, mb: MeshBuilder, parcel: ParcelSpec) -> None:
    """Add plot slab, boundary wall, gate posts, yard shed and garden bed."""
    f, d = parcel.frontage, parcel.depth
    rot = parcel.rotation
    z = parcel.z
    # Paved/soil plot surface, slightly raised above terrain.
    mb.add_box((parcel.x, parcel.y, z + 0.025), (f - 0.4, d - 0.4, 0.12), parcel.plot_material,
               rot_z=rot, top_mat=parcel.plot_material, bottom=True)
    # Patch pockets in the yard where the terrain is uneven (close to river/canals).
    for sx, sy in ((-f * 0.32, d * 0.32), (f * 0.32, d * 0.32), (-f * 0.32, -d * 0.32)):
        wx, wy = parcel.local_to_world(sx, sy)
        gz = terrain_elevation(ctx.data, wx, wy, include_ponds=False)
        if gz > z + 0.05:
            mb.add_box((wx, wy, gz - 0.02), (f * 0.28, d * 0.25, gz - z + 0.12), parcel.plot_material,
                       rot_z=rot, top_mat=parcel.plot_material)
    if parcel.has_wall:
        wall_t = WALL_THICKNESS
        wall_h = parcel.wall_height
        front_y = -d * 0.5 + wall_t * 0.8
        back_y = d * 0.5 - wall_t * 0.8
        side_x = f * 0.5 - wall_t * 0.8
        gate_half = parcel.gate_width * 0.5
        cap_mat = "concrete" if parcel.wall_material != "tin_rust" else "metal_galvanized"
        # Front wall in two runs around the gate.
        left_len = f * 0.5 - gate_half - wall_t
        if left_len > 0.8:
            _wall_segment(mb, parcel, -(gate_half + left_len * 0.5), front_y, left_len, True, wall_h,
                          parcel.wall_material, cap_mat)
            _wall_segment(mb, parcel, (gate_half + left_len * 0.5), front_y, left_len, True, wall_h,
                          parcel.wall_material, cap_mat)
        # Back and side walls.
        _wall_segment(mb, parcel, 0.0, back_y, f - 2 * wall_t, True, wall_h, parcel.wall_material, cap_mat)
        _wall_segment(mb, parcel, -side_x, 0.0, d - 2 * wall_t, False, wall_h, parcel.wall_material, cap_mat)
        _wall_segment(mb, parcel, side_x, 0.0, d - 2 * wall_t, False, wall_h, parcel.wall_material, cap_mat)
        # Gate pillars, caps and a small nameplate.
        post_h = wall_h + 0.42
        post_mat = "plaster_cream" if parcel.wall_material.startswith("plaster") else parcel.wall_material
        if post_mat == "tin_rust":
            post_mat = "brick_dark"
        for sign in (-1, 1):
            gx = sign * (gate_half + 0.22)
            wx, wy = parcel.local_to_world(gx, front_y)
            mb.add_box((wx, wy, z + 0.08 + post_h * 0.5), (0.56, 0.56, post_h), post_mat,
                       rot_z=rot, top_mat="concrete")
            mb.add_box((wx, wy, z + 0.08 + post_h + 0.10), (0.72, 0.72, 0.15), "concrete",
                       rot_z=rot, top_mat="concrete")
            mb.add_sphere((wx, wy, z + 0.08 + post_h + 0.33), 0.17, 8, 4, "brass")
        # Nameplate fixed to the wall next to the gate.
        plate_x = gate_half + 1.05
        wx, wy = parcel.local_to_world(plate_x, front_y - 0.15)
        mb.add_box((wx, wy, z + wall_h * 0.68), (0.95, 0.06, 0.34), "sign_white",
                   rot_z=rot, top_mat="sign_white")
        # Partly open steel gate leaf folded inward from the hinge post.
        leaf_len = parcel.gate_width * 0.50
        hinge_x = gate_half + 0.16
        open_angle = 0.55 if parcel.gate_side > 0 else -0.55
        for sign in (-1, 1):
            ang = rot + open_angle * sign
            base_x, base_y = parcel.local_to_world(sign * hinge_x, front_y + 0.2)
            ex = base_x - math.sin(rot) * 0.0 + math.cos(ang) * leaf_len * (-sign)
            ey = base_y + math.sin(ang) * leaf_len * (-sign) + math.cos(rot) * 0.0
            mb.add_box(((base_x + ex) * 0.5, (base_y + ey) * 0.5, z + wall_h * 0.5 + 0.12),
                       (leaf_len, 0.07, wall_h * 0.80), "metal_dark", rot_z=ang, top_mat="metal_dark")
            mb.add_tube([(base_x, base_y, z + wall_h + 0.02), (ex, ey, z + wall_h + 0.02)], 0.045, 6, "metal_dark")
    # Back-yard tin shed (small, lower than the main building).
    if parcel.has_yard_shed:
        sx, sy = parcel.shed_position
        site_ok = (not _water_conflict(ctx.data, sx, sy, 3.0) and
                   terrain_elevation(ctx.data, sx, sy, include_ponds=False) > parcel.z - 1.2)
        if site_ok:
            sw = min(4.2, f * 0.30)
            sd = min(3.6, d * 0.16)
            sz = max(parcel.z + 0.06, terrain_elevation(ctx.data, sx, sy, include_ponds=False) + 0.01)
            mb.add_box((sx, sy, sz + 1.05), (sw, sd, 2.1), "brick_dark", rot_z=rot, top_mat="roof_flat")
            mb.add_roof_gable((sx, sy), sw, sd, sz + 2.1, 0.7, "tin_roof" if parcel.seed % 3 else "tin_rust",
                              rot_z=rot, overhang=0.25)
            ctx.count("yard_sheds")
    # Front-yard garden bed.
    if parcel.has_garden_bed:
        bx, by = parcel.bed_position
        site_ok = not _water_conflict(ctx.data, bx, by, 2.5)
        if site_ok:
            bw, bd = min(4.5, f * 0.26), min(2.8, d * 0.11)
            bz = max(parcel.z + 0.08, terrain_elevation(ctx.data, bx, by, include_ponds=False) + 0.03)
            mb.add_box((bx, by, bz + 0.14), (bw + 0.25, bd + 0.25, 0.26), "brick_red", rot_z=rot, top_mat="brick_red")
            mb.add_box((bx, by, bz + 0.31), (bw, bd, 0.16), "terrain_grass", rot_z=rot, top_mat="terrain_grass")
            # Simple flower clumps (Stage 10 adds full shrubs around clusters).
            rng = random.Random(parcel.seed)
            for k in range(rng.randint(3, 6)):
                lx = rng.uniform(-bw * 0.40, bw * 0.40)
                ly = rng.uniform(-bd * 0.36, bd * 0.36)
                wx, wy = parcel.local_to_world(parcel.bed_position[0] - parcel.x + lx,
                                               parcel.bed_position[1] - parcel.y + ly)
                mb.add_sphere((wx, wy, bz + 0.54), rng.uniform(0.24, 0.42), 7, 4,
                              rng.choice(["leaf_light", "leaf_mid", "flower_yellow", "flower_red", "flower_pink"]),
                              scale=(1.0, 1.0, 0.72))
            ctx.count("garden_beds")


def build_blocks(ctx: BuildContext) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender is required to build city blocks")
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "blocks")
    parcels = generate_parcels(ctx)
    ctx.parcels = parcels
    mb = MeshBuilder("CityBlocks_Plots")
    for parcel in parcels:
        try:
            build_compound(ctx, mb, parcel)
        except Exception as exc:
            ctx.warn(f"Compound {parcel.ref} could not be completed: {exc}")
    obj = mb.to_object(ctx, "CityBlocks_Compounds", coll) if mb.face_count() else None
    if obj is not None:
        tag_object(obj, ctx, layer="blocks", parcels=len(parcels))
    zones = Counter(p.zone for p in parcels)
    styles = Counter(p.style for p in parcels)
    floors = Counter(p.floors for p in parcels)
    wall_count = sum(1 for p in parcels if p.has_wall)
    result = {
        "parcels": len(parcels), "plot_area_m2": round(sum(p.area for p in parcels), 1),
        "zones": dict(zones), "styles": dict(styles), "floor_histogram": {str(k): v for k, v in sorted(floors.items())},
        "walled_compounds": wall_count, "gates": wall_count * 2,
        "yard_sheds": ctx.stats.get("yard_sheds", 0), "garden_beds": ctx.stats.get("garden_beds", 0),
        "attempts": ctx.extras.get("parcel_attempts", 0),
        "object": obj.name if obj else None, "seconds": round(time.perf_counter() - start, 3),
    }
    ctx.meta["blocks"] = result
    ctx.count("block_builds")
    return result


# ---------------------------------------------------------------------------
# Reports and helpers
# ---------------------------------------------------------------------------
def parcels_to_dicts(parcels: Sequence[ParcelSpec], limit: int = 0) -> list[dict[str, Any]]:
    seq = parcels[:limit] if limit > 0 else parcels
    return [p.to_dict() for p in seq]


def buildable_area_estimate(city: CityData, settings: BuildSettings) -> dict[str, float]:
    bounds_area = city.width() * city.depth()
    river_area = polyline_length(city.river_points) * float(city.river_width or 92.0) * 1.65
    ponds_area = sum(float(w.get("area_m2", 0.0)) for w in city.waterbodies)
    road_area = sum(float(r.get("length_m", 0.0)) * road_width(r) for r in city.roads)
    remaining = max(0.0, bounds_area - river_area - ponds_area - road_area)
    return {"bounds_m2": round(bounds_area), "river_corridor_m2": round(river_area),
            "waterbodies_m2": round(ponds_area), "road_area_m2": round(road_area),
            "open_land_m2": round(remaining),
            "requested_plot_area_m2": round(remaining * min(0.45, (settings.max_buildings or 0) / 1500.0))}


def block_report(city: CityData, settings: BuildSettings | None = None) -> dict[str, Any]:
    settings = settings or BuildSettings()
    zone_centres = Counter()
    for road in city.roads[:400]:
        pts = road.get("points") or []
        if len(pts) >= 2:
            cx, cy = polyline_centroid(pts)
            zone_centres[zone_for_location(city, cx, cy, int(road.get("rank", 4)))] += 1
    return {
        "requested_buildings": settings.max_buildings,
        "estimated_lots": settings.max_buildings,
        "road_zone_mix": dict(zone_centres),
        "buildable_area": buildable_area_estimate(city, settings),
        "style_weights": STYLE_WEIGHTS,
    }


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_blocks(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
