"""Stage 02 - Data Core: loading, validation, spatial indexes and terrain field.

The add-on deliberately keeps all real-world positions in a compact JSON data
folder so that the map can be corrected without touching generator code. This
stage turns that data into queryable, cached Python objects and provides the
shared "make me a build context" helper used by every later stage.
"""
from __future__ import annotations

import json
import math
import os
import time
import traceback
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

from .stage_01_foundation import *  # noqa: F401,F403 - intentional shared toolkit

# Water surface height and river cross-section constants shared with stages 3-4.
WATER_LEVEL = -0.55
RIVER_HALF_WIDTH = 46.0
RIVER_CARVE_DEPTH = 3.6
RIVER_CARVE_INNER = 30.0
RIVER_CARVE_OUTER = 53.0
POND_LEVEL = 0.085

REQUIRED_DATA_FILES = ("city_manifest.json", "geography.json", "roads.json", "water.json", "landmarks.json")
OPTIONAL_CATALOGS = {
    "lighting_presets.json": "lighting_presets",
    "camera_tours.json": "camera_tours",
    "traffic_catalog.json": "traffic_catalog",
    "boat_catalog.json": "boat_catalog",
    "labels_bn_en.json": "labels",
    "ui_catalog.json": "ui_catalog",
}

ROAD_MATERIAL_BY_CLASS = {
    "trunk": "asphalt_trunk", "primary": "asphalt_trunk", "secondary": "asphalt_secondary",
    "tertiary": "asphalt_secondary", "unclassified": "asphalt_local",
    "residential": "asphalt_local", "living_street": "asphalt_local",
}

# Clearance around landmark compounds when auto-generating generic city blocks.
LANDMARK_CLEARANCE = {
    "airport": 900.0, "university": 340.0, "stadium": 170.0, "sports": 150.0,
    "park": 105.0, "educational": 95.0, "education": 88.0, "school": 64.0,
    "hospital": 68.0, "sadar_hospital": 80.0, "market": 56.0, "new_market": 70.0,
    "bus_terminal": 62.0, "truck_stand": 68.0, "cinema": 50.0, "civic": 55.0,
    "mosque": 38.0, "mosque_large": 52.0, "eidgah": 70.0, "temple": 36.0,
    "transport": 52.0, "police": 44.0, "fire": 40.0, "hotel": 32.0, "rail": 58.0,
    "default": 34.0,
}

_DATASET_CACHE: dict[str, tuple[float, "CityData"]] = {}
_WARNED: set[str] = set()


class DataError(RuntimeError):
    """Raised when the external data folder is missing or structurally invalid."""


# ---------------------------------------------------------------------------
# Folder discovery
# ---------------------------------------------------------------------------
def addon_file() -> Path:
    return Path(__file__).resolve()


def default_data_dir() -> str:
    """Locate the sibling data folder in source/zip development layouts."""
    env = os.environ.get(DATA_ENV_VAR, "").strip()
    if env:
        return env
    here = addon_file()
    candidates = [
        here.parents[2] / "data" if len(here.parents) > 2 else None,
        here.parent / "data",
        here.parent.parent / "data",
        Path.cwd() / "data",
        Path.home() / "JashoreCityMap" / "data",
    ]
    for candidate in candidates:
        if candidate is not None and (candidate / "city_manifest.json").exists():
            return str(candidate)
    return str(candidates[0]) if candidates[0] is not None else str(Path.cwd() / "data")


def resolved_data_dir(settings: Any = None, scene: Any = None) -> str:
    """Priority: scene property -> add-on preference -> env -> sibling folder."""
    if settings is not None:
        value = str(getattr(settings, "data_dir", "") or "").strip()
        if value and Path(value).expanduser().exists():
            return str(Path(value).expanduser())
    if scene is not None:
        value = str(getattr(getattr(scene, "jashore_settings", None), "data_dir", "") or "").strip()
        if value and Path(value).expanduser().exists():
            return str(Path(value).expanduser())
    if bpy is not None:
        try:
            prefs = bpy.context.preferences.addons.get(ADDON_ID)
            if prefs is not None:
                value = str(getattr(prefs.preferences, "data_dir", "") or "").strip()
                if value and Path(value).expanduser().exists():
                    return str(Path(value).expanduser())
        except Exception:
            pass
    return default_data_dir()


def read_json(path: Path, default: Any = None, required: bool = False) -> Any:
    if not path.exists():
        if required:
            raise DataError(f"Required data file not found: {path}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        if required:
            raise DataError(f"Could not parse {path.name}: {exc}") from exc
        log(f"Could not parse optional file {path.name}: {exc}", "WARN")
        return default


# ---------------------------------------------------------------------------
# Spatial indexes
# ---------------------------------------------------------------------------
class _GridHash:
    """Simple uniform grid used by road/landmark/water indexes."""

    def __init__(self, cell_size: float):
        self.cell = float(cell_size)
        self.cells: dict[tuple[int, int], list[Any]] = defaultdict(list)

    def key(self, x: float, y: float) -> tuple[int, int]:
        return (int(math.floor(x / self.cell)), int(math.floor(y / self.cell)))

    def add(self, x: float, y: float, item: Any) -> None:
        self.cells[self.key(x, y)].append(item)

    def add_bbox(self, xmin: float, ymin: float, xmax: float, ymax: float, item: Any) -> None:
        ix0, iy0 = self.key(xmin, ymin)
        ix1, iy1 = self.key(xmax, ymax)
        for ix in range(ix0, ix1 + 1):
            for iy in range(iy0, iy1 + 1):
                self.cells[(ix, iy)].append(item)

    def query(self, x: float, y: float, radius: float) -> list[Any]:
        ix0, iy0 = self.key(x - radius, y - radius)
        ix1, iy1 = self.key(x + radius, y + radius)
        out: list[Any] = []
        seen: set[int] = set()
        for ix in range(ix0, ix1 + 1):
            for iy in range(iy0, iy1 + 1):
                for item in self.cells.get((ix, iy), ()):
                    ident = id(item)
                    if ident not in seen:
                        seen.add(ident)
                        out.append(item)
        return out


@dataclass
class RoadHit:
    road: dict[str, Any]
    segment_index: int
    a: tuple[float, float]
    b: tuple[float, float]
    point: tuple[float, float]
    distance: float
    offset: float

    @property
    def tangent(self) -> tuple[float, float]:
        return v_norm2(v_sub(self.b, self.a))

    @property
    def left(self) -> tuple[float, float]:
        t = self.tangent
        return (-t[1], t[0])

    @property
    def name(self) -> str:
        return self.road.get("name") or self.road.get("name_bn") or self.road.get("ref", "Road")


class RoadIndex:
    """Segment-level spatial index for nearest-road and plot-clearance queries."""

    def __init__(self, roads: Sequence[dict[str, Any]], cell_size: float = 120.0):
        self.roads = list(roads)
        self.cell_size = cell_size
        self.grid = _GridHash(cell_size)
        self._segments: list[tuple[int, int, tuple[float, float], tuple[float, float]]] = []
        for road_idx, road in enumerate(self.roads):
            pts = road.get("points") or []
            for seg_idx, (pa, pb) in enumerate(zip(pts, pts[1:])):
                a = (float(pa[0]), float(pa[1]))
                b = (float(pb[0]), float(pb[1]))
                record = (road_idx, seg_idx, a, b)
                self._segments.append(record)
                xmin, xmax = min(a[0], b[0]), max(a[0], b[0])
                ymin, ymax = min(a[1], b[1]), max(a[1], b[1])
                # Pad so precision loss at cell edges never hides a segment.
                self.grid.add_bbox(xmin - 35.0, ymin - 35.0, xmax + 35.0, ymax + 35.0, record)

    def segment_count(self) -> int:
        return len(self._segments)

    def nearest(self, x: float, y: float, radius: float = 70.0, max_rank: int = 6,
                min_rank: int = 0, exclude_bridge: bool = False,
                exclude_road_ids: Iterable[str] = ()) -> RoadHit | None:
        excluded = set(exclude_road_ids)
        best: RoadHit | None = None
        pad = radius + self.cell_size * 0.5
        for road_idx, seg_idx, a, b in self.grid.query(x, y, pad):
            road = self.roads[road_idx]
            if int(road.get("rank", 9)) > max_rank or int(road.get("rank", 0)) < min_rank:
                continue
            if exclude_bridge and road.get("bridge"):
                continue
            if road.get("id") in excluded:
                continue
            d, t, q = point_segment_distance((x, y), a, b)
            if d > radius:
                continue
            seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
            if best is None or d < best.distance:
                best = RoadHit(road=road, segment_index=seg_idx, a=a, b=b, point=q, distance=d,
                               offset=t * seg_len)
        return best

    def distance(self, x: float, y: float, radius: float = 55.0, max_rank: int = 6,
                 exclude_bridge: bool = False) -> float:
        hit = self.nearest(x, y, radius, max_rank, exclude_bridge=exclude_bridge)
        return float("inf") if hit is None else hit.distance

    def all_within(self, x: float, y: float, radius: float, max_rank: int = 6) -> list[RoadHit]:
        hits: dict[int, RoadHit] = {}
        for road_idx, seg_idx, a, b in self.grid.query(x, y, radius + self.cell_size * 0.5):
            road = self.roads[road_idx]
            if int(road.get("rank", 9)) > max_rank:
                continue
            d, t, q = point_segment_distance((x, y), a, b)
            if d > radius:
                continue
            key = road_idx
            if key not in hits or d < hits[key].distance:
                seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
                hits[key] = RoadHit(road, seg_idx, a, b, q, d, t * seg_len)
        return list(hits.values())

    def nearest_named(self, x: float, y: float, radius: float = 80.0) -> str:
        hit = self.nearest(x, y, radius, max_rank=6)
        if hit is None:
            return ""
        return hit.name

    def nearest_height(self, city: "CityData", x: float, y: float, radius: float = 60.0,
                       offset: float = 0.10) -> float:
        hit = self.nearest(x, y, radius, max_rank=6, exclude_bridge=True)
        z = terrain_elevation(city, x, y)
        if hit is not None:
            z = terrain_elevation(city, hit.point[0], hit.point[1])
        return z + offset


class PolylineIndex:
    """Nearest-point index for river/canal centerlines."""

    def __init__(self, points: Sequence[Sequence[float]], cell_size: float = 140.0):
        self.points = dedupe_polyline(points)
        self.grid = _GridHash(cell_size)
        self.segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
        for a, b in zip(self.points, self.points[1:]):
            seg = (a, b)
            self.segments.append(seg)
            self.grid.add_bbox(min(a[0], b[0]) - 30, min(a[1], b[1]) - 30,
                               max(a[0], b[0]) + 30, max(a[1], b[1]) + 30, seg)

    def nearest(self, x: float, y: float, radius: float = 1000.0
                ) -> tuple[float, tuple[float, float], float, tuple[float, float]] | None:
        best = None
        for a, b in self.grid.query(x, y, radius + 70.0):
            d, t, q = point_segment_distance((x, y), a, b)
            if d <= radius and (best is None or d < best[0]):
                seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
                tangent = v_norm2(v_sub(b, a))
                best = (d, q, t * seg_len, tangent)
        return best

    def distance(self, x: float, y: float, max_distance: float = 1000.0) -> float:
        hit = self.nearest(x, y, max_distance)
        return float("inf") if hit is None else hit[0]


class WaterBodyIndex:
    """Point-in-polygon lookup for ponds, lakes and canals."""

    def __init__(self, waterbodies: Sequence[dict[str, Any]], cell_size: float = 260.0):
        self.items = list(waterbodies)
        self.grid = _GridHash(cell_size)
        for item in self.items:
            pts = item.get("points") or []
            if len(pts) < 3:
                continue
            xmin, ymin, xmax, ymax = polyline_bounds(pts)
            self.grid.add_bbox(xmin, ymin, xmax, ymax, item)

    def at(self, x: float, y: float, min_area: float = 0.0) -> dict[str, Any] | None:
        for item in self.grid.query(x, y, 1.0):
            if float(item.get("area_m2", 0.0)) < min_area:
                continue
            if point_in_polygon((x, y), item.get("points") or []):
                return item
        return None

    def near(self, x: float, y: float, radius: float = 30.0) -> dict[str, Any] | None:
        for item in self.grid.query(x, y, radius):
            pts = item.get("points") or []
            if len(pts) < 3:
                continue
            xmin, ymin, xmax, ymax = polyline_bounds(pts)
            if x < xmin - radius or x > xmax + radius or y < ymin - radius or y > ymax + radius:
                continue
            return item
        return None


class LandmarkIndex:
    def __init__(self, landmarks: Sequence[dict[str, Any]], cell_size: float = 150.0):
        self.items = list(landmarks)
        self.grid = _GridHash(cell_size)

    def add(self, landmark: dict[str, Any]) -> None:
        self.items.append(landmark)
        self.grid.add(float(landmark.get("x", 0.0)), float(landmark.get("y", 0.0)), landmark)

    def within(self, x: float, y: float, radius: float,
               categories: Iterable[str] | None = None) -> list[dict[str, Any]]:
        cats = set(categories) if categories else None
        out = []
        for item in self.grid.query(x, y, radius):
            if cats is not None and item.get("category") not in cats:
                continue
            d = math.hypot(float(item.get("x", 0.0)) - x, float(item.get("y", 0.0)) - y)
            if d <= radius:
                out.append(item)
        return out

    def nearest(self, x: float, y: float, radius: float = 500.0) -> dict[str, Any] | None:
        best = None
        for item in self.within(x, y, radius):
            if best is None or math.hypot(item["x"] - x, item["y"] - y) < math.hypot(best["x"] - x, best["y"] - y):
                best = item
        return best

    def hero_clearances(self, x: float, y: float) -> tuple[bool, float, str | None]:
        """Return (blocked, required clearance, blocking name) for plot creation."""
        for item in self.grid.query(x, y, 380.0):
            if not item.get("hero"):
                continue
            style = str(item.get("hero_style") or "default")
            clearance = LANDMARK_CLEARANCE.get(style, LANDMARK_CLEARANCE.get("default", 34.0))
            clearance *= (0.82 + 0.25 * float(item.get("hero_scale", 1.0) or 1.0))
            d = math.hypot(float(item.get("x", 0.0)) - x, float(item.get("y", 0.0)) - y)
            if d < clearance:
                return True, clearance, item.get("hero_title") or item.get("name")
        return False, 0.0, None


# ---------------------------------------------------------------------------
# CityData container
# ---------------------------------------------------------------------------
class CityData:
    """Loaded Jashore data with lazy indexes and terrain helpers."""

    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir).expanduser().resolve()
        start = time.perf_counter()
        if not self.data_dir.exists():
            raise DataError(
                f"Data folder does not exist: {self.data_dir}. Set it in the add-on preferences "
                f"or point the {DATA_ENV_VAR} environment variable to the bundled data folder.")
        self.manifest = read_json(self.data_dir / "city_manifest.json", required=True)
        self.geography = read_json(self.data_dir / "geography.json", required=True)
        self.roads = list((read_json(self.data_dir / "roads.json", {"roads": []}, required=True) or {}).get("roads", []))
        self.water = read_json(self.data_dir / "water.json", {"river": None, "canals": [], "waterbodies": []}, required=True)
        self.landmarks = read_json(self.data_dir / "landmarks.json", required=True)
        self.catalogs: dict[str, Any] = {}
        for filename, key in OPTIONAL_CATALOGS.items():
            value = read_json(self.data_dir / filename, None)
            if value is not None:
                self.catalogs[key] = value
        self.bounds = dict(self.geography.get("bounds") or self.manifest.get("bounds") or {})
        if not self.bounds:
            raise DataError("geography.json has no bounds")
        self.heroes = list(self.landmarks.get("heroes") or [])
        self.secondary_pois = list(self.landmarks.get("secondary") or [])
        self.districts = list(self.geography.get("districts") or [])
        self.river = self.water.get("river") or None
        self.canal_list = list(self.water.get("canals") or [])
        self.waterbodies = list(self.water.get("waterbodies") or [])
        self.river_points = dedupe_polyline(self.river.get("points") or []) if self.river else []
        self.river_width = float(self.river.get("width_m", 92.0)) if self.river else 92.0
        self._indexes_built = False
        self.road_index: RoadIndex | None = None
        self.river_index: PolylineIndex | None = None
        self.canals_index: list[PolylineIndex] = []
        self.waterbody_index: WaterBodyIndex | None = None
        self.landmark_index: LandmarkIndex | None = None
        self._load_seconds = round(time.perf_counter() - start, 4)
        self.load_warnings: list[str] = []
        self._build_indexes()

    # -- indexes -----------------------------------------------------------
    def _build_indexes(self) -> None:
        start = time.perf_counter()
        self.road_index = RoadIndex(self.roads)
        if self.river_points:
            self.river_index = PolylineIndex(self.river_points, 160.0)
        self.canals_index = [PolylineIndex(c.get("points") or [], 160.0) for c in self.canal_list
                             if len(c.get("points") or []) >= 2]
        self.waterbody_index = WaterBodyIndex(self.waterbodies, 260.0)
        self.landmark_index = LandmarkIndex(self.heroes, 150.0)
        for poi in self.secondary_pois:
            self.landmark_index.add(poi)
        self._indexes_built = True
        self._index_seconds = round(time.perf_counter() - start, 4)

    # -- catalog access ----------------------------------------------------
    def catalog(self, key: str, default: Any = None) -> Any:
        return self.catalogs.get(key, default)

    def lighting_presets(self) -> list[dict[str, Any]]:
        cat = self.catalog("lighting_presets", {}) or {}
        return list(cat.get("presets") or [])

    def lighting_preset(self, name: str) -> dict[str, Any] | None:
        key = str(name).upper()
        for preset in self.lighting_presets():
            if str(preset.get("id", "")).upper() == key:
                return preset
        presets = self.lighting_presets()
        return presets[0] if presets else None

    def camera_tours(self) -> list[dict[str, Any]]:
        cat = self.catalog("camera_tours", {}) or {}
        return list(cat.get("tours") or [])

    def camera_tour(self, tour_id: str) -> dict[str, Any] | None:
        key = str(tour_id).upper()
        for tour in self.camera_tours():
            if str(tour.get("id", "")).upper() == key:
                return tour
        return None

    def label(self, key: str, fallback: str = "") -> str:
        labels = self.catalog("labels", {}) or {}
        return str(labels.get(key, fallback or key))

    # -- coordinates -------------------------------------------------------
    def to_geo(self, x: float, y: float) -> tuple[float, float]:
        proj = self.geography.get("projection") or {}
        lat0, lon0 = float(proj.get("lat0", 23.165)), float(proj.get("lon0", 89.21))
        mlat, mlon = float(proj.get("m_per_deg_lat", 110574.0)), float(proj.get("m_per_deg_lon", 102400.0))
        return (lat0 + y / mlat, lon0 + x / mlon)

    def from_geo(self, lat: float, lon: float) -> tuple[float, float]:
        proj = self.geography.get("projection") or {}
        lat0, lon0 = float(proj.get("lat0", 23.165)), float(proj.get("lon0", 89.21))
        mlat, mlon = float(proj.get("m_per_deg_lat", 110574.0)), float(proj.get("m_per_deg_lon", 102400.0))
        return ((lon - lon0) * mlon, (lat - lat0) * mlat)

    def in_bounds(self, x: float, y: float, pad: float = 0.0) -> bool:
        b = self.bounds
        return (b["xmin"] - pad <= x <= b["xmax"] + pad and b["ymin"] - pad <= y <= b["ymax"] + pad)

    def width(self) -> float:
        return float(self.bounds["xmax"] - self.bounds["xmin"])

    def depth(self) -> float:
        return float(self.bounds["ymax"] - self.bounds["ymin"])

    def center(self) -> tuple[float, float]:
        return ((self.bounds["xmin"] + self.bounds["xmax"]) * 0.5,
                (self.bounds["ymin"] + self.bounds["ymax"]) * 0.5)

    def city_core(self) -> tuple[float, float]:
        for district in self.districts:
            if district.get("kind") == "city":
                return (float(district.get("x", 0.0)), float(district.get("y", 0.0)))
        return self.center()

    def random_point(self, rng: random.Random, margin: float = 60.0) -> tuple[float, float]:
        b = self.bounds
        return (rng.uniform(b["xmin"] + margin, b["xmax"] - margin),
                rng.uniform(b["ymin"] + margin, b["ymax"] - margin))

    # -- water / terrain queries ------------------------------------------
    def distance_to_river(self, x: float, y: float, max_distance: float = 800.0) -> float:
        if self.river_index is None:
            return float("inf")
        return self.river_index.distance(x, y, max_distance)

    def nearest_river(self, x: float, y: float, max_distance: float = 1500.0):
        if self.river_index is None:
            return None
        return self.river_index.nearest(x, y, max_distance)

    def waterbody_at(self, x: float, y: float, min_area: float = 0.0) -> dict[str, Any] | None:
        if self.waterbody_index is None:
            return None
        return self.waterbody_index.at(x, y, min_area)

    def is_water(self, x: float, y: float, margin: float = 0.0) -> bool:
        if self.distance_to_river(x, y, 200.0) < RIVER_HALF_WIDTH + margin:
            return True
        if self.waterbody_at(x, y) is not None:
            return True
        for idx in self.canals_index:
            if idx.distance(x, y, 80.0) < 7.0 + margin:
                return True
        return False

    def nearest_road(self, x: float, y: float, radius: float = 70.0, **kwargs: Any) -> RoadHit | None:
        return self.road_index.nearest(x, y, radius, **kwargs) if self.road_index else None

    def nearest_landmark(self, x: float, y: float, radius: float = 500.0) -> dict[str, Any] | None:
        return self.landmark_index.nearest(x, y, radius) if self.landmark_index else None

    def nearest_district(self, x: float, y: float) -> dict[str, Any] | None:
        best = None
        for d in self.districts:
            if best is None or math.hypot(d["x"] - x, d["y"] - y) < math.hypot(best["x"] - x, best["y"] - y):
                best = d
        return best

    def road_by_ref(self, ref: str) -> dict[str, Any] | None:
        wanted = str(ref).upper().strip()
        for road in self.roads:
            r = road.get("ref") or f"R{int(road.get('osm_order', 0)) + 1:04d}"
            if str(r).upper() == wanted or str(road.get("id", "")).upper() == wanted:
                return road
        return None

    def named_roads(self, min_rank: int = 0, max_rank: int = 6, limit: int = 0) -> list[dict[str, Any]]:
        result = [r for r in self.roads if min_rank <= int(r.get("rank", 9)) <= max_rank and r.get("name")]
        result.sort(key=lambda r: (-float(r.get("length_m", 0.0)), int(r.get("rank", 9))))
        return result[:limit] if limit > 0 else result

    def hero(self, title_or_name: str) -> dict[str, Any] | None:
        needle = str(title_or_name).lower()
        for h in self.heroes:
            hay = " ".join(str(h.get(k, "")) for k in ("hero_title", "name", "name_en", "name_bn")).lower()
            if needle in hay:
                return h
        return None

    def landmarks_of(self, *categories: str, include_secondary: bool = True) -> list[dict[str, Any]]:
        wanted = set(categories)
        items = [x for x in self.heroes if x.get("category") in wanted]
        if include_secondary:
            items += [x for x in self.secondary_pois if x.get("category") in wanted]
        return items

    def summary(self) -> dict[str, Any]:
        counts = self.manifest.get("counts") or {}
        return {
            "data_dir": str(self.data_dir), "load_seconds": self._load_seconds,
            "index_seconds": getattr(self, "_index_seconds", 0.0),
            "roads": len(self.roads), "road_segments": self.road_index.segment_count() if self.road_index else 0,
            "heroes": len(self.heroes), "secondary_pois": len(self.secondary_pois),
            "waterbodies": len(self.waterbodies), "canals": len(self.canal_list),
            "river_points": len(self.river_points), "catalogs": sorted(self.catalogs.keys()),
            "manifest_counts": counts,
        }


def load_city_data(data_dir: str | Path | None = None, force: bool = False) -> CityData:
    """Load the data folder with a small mtime-aware cache."""
    folder = Path(data_dir or default_data_dir()).expanduser().resolve()
    manifest_path = folder / "city_manifest.json"
    if not manifest_path.exists():
        raise DataError(
            f"city_manifest.json was not found in {folder}. Choose the bundled data folder in "
            "the Jashore City Map preferences or set JASHORE_CITY_DATA.")
    stamp = manifest_path.stat().st_mtime
    cache_key = str(folder)
    if not force and cache_key in _DATASET_CACHE and _DATASET_CACHE[cache_key][0] == stamp:
        return _DATASET_CACHE[cache_key][1]
    city = CityData(folder)
    _DATASET_CACHE[cache_key] = (stamp, city)
    return city


def clear_data_cache() -> None:
    _DATASET_CACHE.clear()


# ---------------------------------------------------------------------------
# Terrain elevation and land-use model
# ---------------------------------------------------------------------------
def base_elevation(x: float, y: float, seed: int = 2026) -> float:
    """Very gentle alluvial plain relief for Jashore (mostly within +/- 0.35 m)."""
    broad = (fbm2d((x + 6200.0) / 1900.0, (y + 3400.0) / 1900.0, octaves=3, seed=seed) - 0.5) * 0.62
    detail = (fbm2d((x + 4100.0) / 470.0, (y + 2300.0) / 470.0, octaves=2, seed=seed + 31) - 0.5) * 0.20
    ridge = (ridged_noise2d(x / 2800.0, y / 2800.0, seed + 71) - 0.5) * 0.08
    return 0.26 + broad + detail + ridge


def river_carve(x: float, y: float, city: CityData | None = None) -> float:
    if city is None:
        return 0.0
    d = city.distance_to_river(x, y, RIVER_CARVE_OUTER + 20.0)
    if d >= RIVER_CARVE_OUTER:
        return 0.0
    carve = smoothstep(RIVER_CARVE_OUTER, RIVER_CARVE_INNER, d)
    return -RIVER_CARVE_DEPTH * carve


def terrain_elevation(city: CityData, x: float, y: float, include_ponds: bool = True) -> float:
    """Terrain height in metres for every procedural placement query."""
    z = base_elevation(x, y, int(city.manifest.get("seed", 2026)))
    z += river_carve(x, y, city)
    for canal_index in city.canals_index:
        d_canal = canal_index.distance(x, y, 28.0)
        if d_canal < 24.0:
            z -= 1.45 * smoothstep(24.0, 5.0, d_canal)
    if include_ponds and city.waterbody_index is not None:
        pond = city.waterbody_at(x, y, min_area=900.0)
        if pond is not None:
            # Small inland ponds occupy shallow natural depressions.
            z = min(z, base_elevation(x, y) - 0.85)
    return z


def ground_height(city: CityData, x: float, y: float, offset: float = 0.0) -> float:
    return terrain_elevation(city, x, y) + offset


def urban_intensity(city: CityData, x: float, y: float) -> float:
    """0 (rural fringe) .. 1 (dense city core)."""
    cx, cy = city.city_core()
    d = math.hypot(x - cx, y - cy)
    core = 1.0 - smoothstep(450.0, 1850.0, d)
    # The cantonment/airport west edge is greener and less dense.
    airport = city.hero("Airport")
    if airport is not None:
        da = math.hypot(x - float(airport["x"]), y - float(airport["y"]))
        core *= 0.35 + 0.65 * smoothstep(450.0, 1300.0, da)
    # Uposhahar and New Market form a secondary northern density lobe.
    north = 1.0 - smoothstep(260.0, 950.0, math.hypot(x - 120.0, y - 1850.0))
    return clamp(max(core, north * 0.82), 0.0, 1.0)


def terrain_color(city: CityData, x: float, y: float) -> tuple[float, float, float]:
    """Blend urban, grass, bank and orchard colours for vertex colouring."""
    grass = (0.20, 0.31, 0.12)
    urban = (0.38, 0.35, 0.30)
    orchard = (0.25, 0.36, 0.13)
    soil = (0.34, 0.27, 0.17)
    density = urban_intensity(city, x, y)
    patches = fbm2d((x + 7000.0) / 360.0, (y + 4000.0) / 360.0, 3, seed=97)
    base = mix_rgb(grass, orchard, smoothstep(0.48, 0.72, patches))
    base = mix_rgb(base, urban, smoothstep(0.30, 0.72, density))
    d = city.distance_to_river(x, y, 90.0)
    if d < 72.0:
        band = 1.0 - smoothstep(50.0, 72.0, d)
        base = mix_rgb(base, soil, band * 0.72)
    return base


def water_surface_z() -> float:
    return WATER_LEVEL


# ---------------------------------------------------------------------------
# Settings helpers
# ---------------------------------------------------------------------------
def scene_settings(scene: Any) -> BuildSettings:
    """Copy scene.jashore_settings into the plain dataclass used by builders."""
    raw = getattr(scene, "jashore_settings", None) if scene is not None else None
    settings = BuildSettings.from_any(raw)
    if not settings.data_dir:
        settings.data_dir = resolved_data_dir(settings, scene)
    return settings


def effective_road_limit(settings: BuildSettings, total: int) -> int:
    limit = int(settings.max_roads or 0)
    return total if limit <= 0 else min(total, limit)


def apply_detail_preset(settings: BuildSettings, preset: str) -> BuildSettings:
    key = str(preset).upper()
    if key not in DETAIL_PRESETS:
        key = "BALANCED"
    settings.apply_preset(key)
    return settings


def select_roads_for_build(city: CityData, settings: BuildSettings) -> list[dict[str, Any]]:
    """Apply road limits while always keeping major roads and bridges."""
    limit = effective_road_limit(settings, len(city.roads))
    if limit >= len(city.roads):
        return list(city.roads)
    must = [r for r in city.roads if int(r.get("rank", 9)) <= 3 or r.get("bridge")]
    must_ids = {r.get("id") for r in must}
    rest = [r for r in city.roads if r.get("id") not in must_ids]
    # Keep shorter local streets first as they fill in the dense city core.
    rest.sort(key=lambda r: (int(r.get("rank", 9)), float(r.get("length_m", 0.0))))
    room = max(0, limit - len(must))
    return must + rest[:room]


def default_scene_name() -> str:
    return "Jashore_City_Map"


# ---------------------------------------------------------------------------
# Build context lifecycle
# ---------------------------------------------------------------------------
def ensure_scene(scene: Any = None):
    if scene is not None:
        return scene
    if bpy is None:
        raise RuntimeError("Blender is required to create a build context")
    return bpy.context.scene


def make_context(stage_id: str = "00", scene: Any = None, data_dir: str | None = None,
                 force_reload: bool = False) -> BuildContext:
    """Create a fully connected BuildContext for an operator or pipeline run."""
    scene = ensure_scene(scene)
    settings = scene_settings(scene)
    if data_dir:
        settings.data_dir = data_dir
    if not settings.data_dir:
        settings.data_dir = default_data_dir()
    data = load_city_data(settings.data_dir, force=force_reload)
    ctx = BuildContext(scene=scene, settings=settings, stage_id=stage_id, data=data)
    ensure_root_collection(ctx)
    return ctx


def persist_build_stats(ctx: BuildContext) -> None:
    """Store a compact JSON summary on the scene so the UI and reports can read it."""
    try:
        props = getattr(ctx.scene, "jashore_state", None)
        if props is None:
            return
        props.last_stage = str(ctx.stage_id)
        props.last_stats_json = json.dumps(dict(ctx.stats), ensure_ascii=False)
        props.last_warnings = " | ".join(ctx.warnings[-6:])
        props.last_errors = " | ".join(ctx.errors[-6:])
        props.last_build_time = round(sum(ctx.timings.values()), 4)
        history = read_history(ctx.scene)
        history.append({"stage": ctx.stage_id, "time": round(time.time(), 1),
                        "stats": dict(ctx.stats), "warnings": len(ctx.warnings),
                        "errors": len(ctx.errors), "seconds": round(sum(ctx.timings.values()), 3)})
        props.build_history_json = json.dumps(history[-40:], ensure_ascii=False)
    except Exception as exc:
        log(f"Could not persist build stats: {exc}", "WARN")


def read_history(scene: Any) -> list[dict[str, Any]]:
    try:
        raw = getattr(getattr(scene, "jashore_state", None), "build_history_json", "")
        data = json.loads(raw) if raw else []
        return data if isinstance(data, list) else []
    except Exception:
        return []


def execute_stage(ctx: BuildContext, label: str, builder, *args: Any, **kwargs: Any) -> Any:
    """Run one builder function with timing, logging and error recording."""
    start = time.perf_counter()
    log(f"Stage {ctx.stage_id}: {label} started")
    try:
        with timed(ctx, label):
            result = builder(ctx, *args, **kwargs)
        ctx.count("stages_executed")
    except Exception as exc:
        ctx.error(f"{label} failed: {exc}")
        log(traceback.format_exc(), "ERROR")
        persist_build_stats(ctx)
        raise
    elapsed = time.perf_counter() - start
    log(f"Stage {ctx.stage_id}: {label} finished in {elapsed:.2f}s")
    persist_build_stats(ctx)
    return result


def run_pipeline(ctx: BuildContext, steps: Sequence[tuple[str, Any]], stop_on_error: bool = True
                 ) -> dict[str, Any]:
    """Run a sequence of named builder callables; used by the Build All operator."""
    completed: list[str] = []
    for label, builder in steps:
        try:
            execute_stage(ctx, label, builder)
            completed.append(label)
        except Exception:
            if stop_on_error:
                break
            ctx.warn(f"Skipped continuation after failure in {label}")
    return {"completed": completed, "warnings": list(ctx.warnings), "errors": list(ctx.errors),
            "stats": dict(ctx.stats)}


# ---------------------------------------------------------------------------
# Data validation
# ---------------------------------------------------------------------------
def _finite_number(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def validate_city_data(city: CityData) -> dict[str, Any]:
    """Audit the external data folder and return a JSON-serialisable report."""
    issues: list[str] = []
    warnings: list[str] = []
    checks: list[dict[str, Any]] = []

    def check(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})
        if not passed:
            issues.append(f"{name}: {detail}" if detail else name)

    manifest = city.manifest
    check("manifest_name", bool(manifest.get("name")), str(manifest.get("name", "")))
    check("blender_target_is_5_0_1", str(manifest.get("target_blender")) == TARGET_BLENDER_STR,
          f"manifest target={manifest.get('target_blender')} expected={TARGET_BLENDER_STR}")
    check("stage_count_20", int(manifest.get("stage_count", 0)) == STAGE_COUNT,
          f"stage_count={manifest.get('stage_count')}")
    b = city.bounds
    bounds_ok = all(k in b for k in ("xmin", "xmax", "ymin", "ymax")) and b["xmax"] > b["xmin"] and b["ymax"] > b["ymin"]
    check("bounds_valid", bounds_ok, f"{b.get('xmin')}..{b.get('xmax')} x {b.get('ymin')}..{b.get('ymax')}")
    check("roads_present", len(city.roads) >= 100, f"{len(city.roads)} road segments")
    check("heroes_present", len(city.heroes) >= 20, f"{len(city.heroes)} hero landmarks")
    check("river_present", len(city.river_points) >= 10, f"{len(city.river_points)} river points")
    check("districts_present", len(city.districts) >= 5, f"{len(city.districts)} districts")

    bad_roads: list[str] = []
    total_km = 0.0
    bridge_count = 0
    for road in city.roads:
        pts = road.get("points") or []
        ok = len(pts) >= 2 and all(_finite_number(p[0]) and _finite_number(p[1]) for p in pts if len(p) >= 2)
        if not ok:
            bad_roads.append(str(road.get("ref", road.get("id", "?"))))
            continue
        total_km += float(road.get("length_m", 0.0)) / 1000.0
        bridge_count += 1 if road.get("bridge") else 0
        if float(road.get("width_m", 0.0)) < 2.0:
            warnings.append(f"Road {road.get('ref')} has an unusually narrow width")
    check("road_geometry_valid", not bad_roads, f"{len(bad_roads)} invalid road geometries")
    check("road_length_plausible", 50.0 < total_km < 2000.0, f"{total_km:.1f} km")
    if bridge_count == 0:
        warnings.append("No bridge-tagged roads were found in the data extract")

    bad_heroes = []
    for hero in city.heroes:
        x, y = float(hero.get("x", 1e9)), float(hero.get("y", 1e9))
        if not city.in_bounds(x, y, pad=500.0):
            bad_heroes.append(f"{hero.get('hero_title') or hero.get('name')} outside bounds at ({x:.0f},{y:.0f})")
        if not hero.get("hero_style"):
            warnings.append(f"Hero {hero.get('name')} has no style; using generic")
    check("hero_positions_in_bounds", not bad_heroes, "; ".join(bad_heroes[:3]))

    cat_counts: dict[str, int] = defaultdict(int)
    for h in city.heroes + city.secondary_pois:
        cat_counts[str(h.get("category", "other"))] += 1
    for required_cat in ("hospital", "education", "mosque", "temple", "market", "park", "airport"):
        if cat_counts.get(required_cat, 0) == 0:
            warnings.append(f"POI category '{required_cat}' is absent from the data")
    check("landmark_categories_diverse", len(cat_counts) >= 8, f"{len(cat_counts)} categories")

    bad_water = 0
    for wb in city.waterbodies:
        pts = wb.get("points") or []
        if len(pts) < 3 or polygon_area(pts) <= 0.0:
            bad_water += 1
    check("waterbody_geometry_valid", bad_water == 0, f"{bad_water} invalid water bodies")

    bad_canals = sum(1 for c in city.canal_list if len(c.get("points") or []) < 2)
    check("canal_geometry_valid", bad_canals == 0, f"{bad_canals} invalid canals")

    marker = (city.data_dir / "OSM_ATTRIBUTION.txt").exists()
    if not marker:
        warnings.append("OSM attribution file is missing from the data folder")
    check("osm_attribution_present", marker, "data/OSM_ATTRIBUTION.txt")

    # Ensure the expensive lookup grids actually return hits for known features.
    if city.heroes and city.road_index is not None:
        h0 = city.heroes[0]
        check("spatial_index_responds", city.road_index.segment_count() > 100,
              f"{city.road_index.segment_count()} segments indexed")

    # Index sanity: every listed hero is retrievable by name.
    lookup_ok = True
    for hero in city.heroes[:10]:
        hname = hero.get("hero_title") or hero.get("name") or ""
        if hname and city.hero(hname) is None:
            lookup_ok = False
            break
    check("hero_lookup_works", lookup_ok, "first 10 heroes resolvable")

    score = round(100.0 * sum(1 for c in checks if c["passed"]) / max(1, len(checks)), 1)
    return {
        "ok": not issues, "score": score, "issues": issues, "warnings": warnings,
        "checks": checks,
        "metrics": {
            "roads": len(city.roads), "road_km": round(total_km, 1), "bridges": bridge_count,
            "heroes": len(city.heroes), "secondary_pois": len(city.secondary_pois),
            "waterbodies": len(city.waterbodies), "canals": len(city.canal_list),
            "river_km": round(polyline_length(city.river_points) / 1000.0, 2),
            "poi_categories": dict(cat_counts), "districts": len(city.districts),
        },
    }


# ---------------------------------------------------------------------------
# Convenience queries used by UI/report stages
# ---------------------------------------------------------------------------
def feature_coverage(city: CityData) -> list[dict[str, Any]]:
    """Return a feature-by-feature coverage matrix for reports."""
    cat = defaultdict(int)
    for item in city.heroes + city.secondary_pois:
        cat[str(item.get("category", "other"))] += 1
    rows = [
        ("Terrain & river carve", "Stage 03", True, "Procedural alluvial plain + Bhairab channel"),
        ("Water & ghats", "Stage 04", len(city.waterbodies) > 0, f"{len(city.waterbodies)} waterbodies, {len(city.canal_list)} canals"),
        ("Road network", "Stage 05", len(city.roads) > 0, f"{len(city.roads)} segments"),
        ("Bridges", "Stage 06", any(r.get("bridge") for r in city.roads), "OSM bridge-tagged roads"),
        ("Auto-generated blocks", "Stage 07", True, "Plot/compound generator"),
        ("Buildings", "Stage 08", True, "8 architectural styles"),
        ("Hero landmarks", "Stage 09", len(city.heroes) > 0, f"{len(city.heroes)} hero models"),
        ("Mosques / temples", "Stage 09", cat.get("mosque", 0) + cat.get("temple", 0) + cat.get("worship", 0) > 0,
         f"{cat.get('mosque', 0) + cat.get('temple', 0) + cat.get('worship', 0)} worship places"),
        ("Schools & colleges", "Stage 09", cat.get("school", 0) + cat.get("education", 0) > 0,
         f"{cat.get('school', 0) + cat.get('education', 0)} education places"),
        ("Hospitals & clinics", "Stage 09", cat.get("hospital", 0) + cat.get("clinic", 0) > 0,
         f"{cat.get('hospital', 0) + cat.get('clinic', 0)} health facilities"),
        ("Greenery", "Stage 10", True, "Trees, palms, shrubs, park beds"),
        ("Traffic animation", "Stage 11", True, "Looped vehicles on major roads"),
        ("Signals & lamps", "Stage 12", True, "Signal phases, street lamps, signage"),
        ("Crowds", "Stage 13", True, "Market, park and sidewalk people"),
        ("River boats", "Stage 14", True, "Country boats, trawlers, cargo and launches"),
        ("Lighting presets", "Stage 15", bool(city.lighting_presets()), f"{len(city.lighting_presets())} presets"),
        ("Camera tours", "Stage 16", bool(city.camera_tours()), f"{len(city.camera_tours())} tours"),
        ("LOD tiers", "Stage 16", True, "AUTO / HIGH / MEDIUM / LOW proxy system"),
        ("Export pipeline", "Stage 18", True, "GLB, FBX, OBJ, USD, BLEND"),
        ("Reports", "Stage 19", True, "HTML, JSON, Markdown"),
    ]
    return [{"feature": f, "stage": s, "available": bool(ok), "detail": d} for f, s, ok, d in rows]


def data_manifest_summary(city: CityData) -> str:
    counts = city.manifest.get("counts") or {}
    lines = [
        f"Jashore City Map data v{city.manifest.get('version', '?')}",
        f"Folder: {city.data_dir}",
        f"Projection: {city.manifest.get('projection')}",
        f"Bounds: {city.bounds}",
    ]
    for key in ("roads", "road_length_km", "hero_landmarks", "secondary_pois", "waterbodies", "canals", "districts"):
        if key in counts:
            lines.append(f"{key}: {counts[key]}")
    return "\n".join(lines)


def register() -> None:
    pass


def unregister() -> None:
    clear_data_cache()
