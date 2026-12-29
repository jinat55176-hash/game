"""Stage 01 - Foundation: constants, math, collections, materials and mesh toolkit.

This module is the shared base for every later stage. It deliberately keeps the
heavy geometry code independent from bpy at import time so that the helpers can
be unit-tested with plain Python. Blender is only touched inside functions that
actually create collections, materials or objects.
"""
from __future__ import annotations

import hashlib
import math
import random
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Iterator, Sequence

try:  # pragma: no cover - bpy exists only inside Blender
    import bpy  # type: ignore
    from mathutils import Vector, Matrix  # type: ignore
except Exception:  # pragma: no cover
    bpy = None  # type: ignore
    Vector = None  # type: ignore
    Matrix = None  # type: ignore

# ---------------------------------------------------------------------------
# Add-on identity and stage registry
# ---------------------------------------------------------------------------
ADDON_ID = "jashore_city"
ADDON_NAME = "Jashore City Map"
ADDON_VERSION = (1, 0, 0)
ADDON_VERSION_STR = "1.0.0"
TARGET_BLENDER = (5, 0, 1)
TARGET_BLENDER_STR = "5.0.1"
ROOT_COLLECTION_NAME = "JASHORE_CITY"
DATA_ENV_VAR = "JASHORE_CITY_DATA"
PROP_PREFIX = "jashore_"

STAGE_COUNT = 20
TARGET_SCRIPT_LINES = 20000

STAGES: tuple[tuple[int, str, str], ...] = (
    (1, "Foundation", "Constants, math, materials, MeshBuilder and BuildContext"),
    (2, "Data Core", "Data loading, validation, projection, spatial indexes and terrain field"),
    (3, "Terrain", "Jashore terrain grid, river carve, land-use colours and base plinth"),
    (4, "Water", "Bhairab River ribbon, canals, ponds, ghats, banks and water material"),
    (5, "Road Network", "Road ribbons, sidewalks, markings, junctions and bridge filtering"),
    (6, "Bridges", "Detailed bridge decks, trusses, piers, railings, lamps and name signs"),
    (7, "City Blocks", "Plot generation, zoning, compound walls, gates and courtyards"),
    (8, "Buildings", "Residential, commercial, tin-shed, apartment and rooftop generators"),
    (9, "Landmarks", "Hero models: mosque, temple, school, hospital, stadium, airport and more"),
    (10, "Greenery", "Trees, palms, shrubs, avenue planting, park beds and benches"),
    (11, "Traffic", "Vehicles, route generation, wheel motion and looped traffic animation"),
    (12, "Signals", "Traffic signals, phases, street lamps, signs, bus stops and crossings"),
    (13, "Crowds", "Low-poly people, market crowds, park visitors and walking animations"),
    (14, "Boats", "River boats, ghats, jetties, buoys, wakes and sailing routes"),
    (15, "Lighting", "Day, golden hour, night, rain and festival lighting presets"),
    (16, "LOD & Cameras", "LOD tiers, distance proxies, camera tours and timeline markers"),
    (17, "Blender UI", "Preferences, properties, operators and multi-panel sidebar"),
    (18, "Export", "BLEND, glTF, FBX, OBJ, USD, selection exports and manifests"),
    (19, "Reports", "HTML dashboard, JSON/Markdown reports, line audit and BOM"),
    (20, "QA & Docs", "Validation, smoke tests, cleanup tools, documentation and delivery checks"),
)

COLLECTIONS = {
    "root": ROOT_COLLECTION_NAME,
    "terrain": "JSH_Terrain",
    "water": "JSH_Water",
    "roads": "JSH_Roads",
    "bridges": "JSH_Bridges",
    "blocks": "JSH_Blocks",
    "buildings": "JSH_Buildings",
    "landmarks": "JSH_Landmarks",
    "greenery": "JSH_Greenery",
    "traffic": "JSH_Traffic",
    "signals": "JSH_Signals",
    "crowd": "JSH_Crowd",
    "boats": "JSH_Boats",
    "lights": "JSH_Lights",
    "cameras": "JSH_Cameras",
    "labels": "JSH_Labels",
    "lod": "JSH_LOD",
    "temp": "JSH_Temp",
}

DETAIL_PRESETS = {
    "PERFORMANCE": {"terrain_step": 110.0, "max_roads": 420, "max_buildings": 150, "max_trees": 120,
                    "traffic_density": 0.25, "crowd_density": 0.2, "boat_count": 5, "tile_px": 1536},
    "BALANCED": {"terrain_step": 72.0, "max_roads": 900, "max_buildings": 420, "max_trees": 360,
                 "traffic_density": 0.55, "crowd_density": 0.5, "boat_count": 10, "tile_px": 2048},
    "DETAIL": {"terrain_step": 52.0, "max_roads": 0, "max_buildings": 900, "max_trees": 760,
               "traffic_density": 0.9, "crowd_density": 0.85, "boat_count": 16, "tile_px": 3072},
    "CINEMATIC": {"terrain_step": 45.0, "max_roads": 0, "max_buildings": 1200, "max_trees": 1000,
                  "traffic_density": 1.0, "crowd_density": 1.0, "boat_count": 20, "tile_px": 4096},
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def log(message: str, level: str = "INFO") -> None:
    """Write a consistently tagged line to Blender's console."""
    print(f"[{ADDON_ID}][{level}] {message}")


# ---------------------------------------------------------------------------
# Scalar helpers
# ---------------------------------------------------------------------------
def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def inverse_lerp(a: float, b: float, value: float) -> float:
    if abs(b - a) < 1e-12:
        return 0.0
    return clamp((value - a) / (b - a), 0.0, 1.0)


def remap(value: float, in_min: float, in_max: float, out_min: float, out_max: float) -> float:
    return lerp(out_min, out_max, inverse_lerp(in_min, in_max, value))


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    if abs(edge1 - edge0) < 1e-12:
        return 0.0 if x < edge0 else 1.0
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(edge0: float, edge1: float, x: float) -> float:
    if abs(edge1 - edge0) < 1e-12:
        return 0.0 if x < edge0 else 1.0
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_in_out(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * t)


def safe_div(numerator: float, denominator: float, fallback: float = 0.0) -> float:
    return numerator / denominator if abs(denominator) > 1e-12 else fallback


def sign(value: float) -> float:
    return (value > 0.0) - (value < 0.0)


def round_to(value: float, digits: int = 3) -> float:
    return round(float(value), digits)


def hash_string(text: str, seed: int = 0) -> int:
    digest = hashlib.blake2b(f"{seed}:{text}".encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def hash01(*values: Any, seed: int = 0) -> float:
    text = "|".join(str(v) for v in values)
    return (hash_string(text, seed) & 0xFFFFFFFF) / 4294967296.0


def seeded_rng(*parts: Any, seed: int = 2026) -> random.Random:
    return random.Random(hash_string("|".join(str(p) for p in parts), seed))


def fade(t: float) -> float:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _hash2(ix: int, iy: int, seed: int = 0) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFF) / 16777216.0


def value_noise2d(x: float, y: float, seed: int = 0) -> float:
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    u, v = fade(fx), fade(fy)
    a, b = _hash2(ix, iy, seed), _hash2(ix + 1, iy, seed)
    c, d = _hash2(ix, iy + 1, seed), _hash2(ix + 1, iy + 1, seed)
    return lerp(lerp(a, b, u), lerp(c, d, u), v)


def fbm2d(x: float, y: float, octaves: int = 4, lacunarity: float = 2.0,
          gain: float = 0.5, seed: int = 0) -> float:
    total, amplitude, frequency, norm = 0.0, 0.5, 1.0, 0.0
    for index in range(max(1, octaves)):
        total += amplitude * value_noise2d(x * frequency, y * frequency, seed + index * 17)
        norm += amplitude
        amplitude *= gain
        frequency *= lacunarity
    return total / max(norm, 1e-9)


def ridged_noise2d(x: float, y: float, seed: int = 0) -> float:
    return 1.0 - abs(2.0 * value_noise2d(x, y, seed) - 1.0)


def weighted_choice(rng: random.Random, items: Sequence[Any], weights: Sequence[float]) -> Any:
    if not items:
        raise ValueError("weighted_choice needs at least one item")
    total = sum(max(0.0, w) for w in weights)
    if total <= 0.0:
        return rng.choice(list(items))
    pick = rng.random() * total
    upto = 0.0
    for item, weight in zip(items, weights):
        upto += max(0.0, weight)
        if pick <= upto:
            return item
    return items[-1]


def chance(rng: random.Random, probability: float) -> bool:
    return rng.random() < clamp(probability, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Vector helpers (plain tuples for testability)
# ---------------------------------------------------------------------------
def v_add(a: Sequence[float], b: Sequence[float]) -> tuple[float, ...]:
    return tuple(x + y for x, y in zip(a, b))


def v_sub(a: Sequence[float], b: Sequence[float]) -> tuple[float, ...]:
    return tuple(x - y for x, y in zip(a, b))


def v_scale(a: Sequence[float], k: float) -> tuple[float, ...]:
    return tuple(x * k for x in a)


def v_dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def v_cross2(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[1] - a[1] * b[0]


def v_len(a: Sequence[float]) -> float:
    return math.sqrt(sum(x * x for x in a))


def v_dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def v_norm2(a: Sequence[float]) -> tuple[float, float]:
    length = math.hypot(a[0], a[1])
    if length < 1e-12:
        return (1.0, 0.0)
    return (a[0] / length, a[1] / length)


def v_norm(a: Sequence[float]) -> tuple[float, ...]:
    length = v_len(a)
    if length < 1e-12:
        return tuple(1.0 if i == 0 else 0.0 for i in range(len(a)))
    return tuple(x / length for x in a)


def v_lerp(a: Sequence[float], b: Sequence[float], t: float) -> tuple[float, ...]:
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def rotate_xy(x: float, y: float, angle: float) -> tuple[float, float]:
    c, s = math.cos(angle), math.sin(angle)
    return (x * c - y * s, x * s + y * c)


def rotate_point_around(pt: Sequence[float], origin: Sequence[float], angle: float) -> tuple[float, float]:
    rx, ry = rotate_xy(pt[0] - origin[0], pt[1] - origin[1], angle)
    return (origin[0] + rx, origin[1] + ry)


def angle_of(p0: Sequence[float], p1: Sequence[float]) -> float:
    return math.atan2(p1[1] - p0[1], p1[0] - p0[0])


def normalize_angle(angle: float) -> float:
    while angle <= -math.pi:
        angle += math.tau
    while angle > math.pi:
        angle -= math.tau
    return angle


def lerp_angle(a: float, b: float, t: float) -> float:
    return a + normalize_angle(b - a) * t


def left_normal(a: Sequence[float], b: Sequence[float]) -> tuple[float, float]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1e-12:
        return (0.0, 1.0)
    return (-dy / length, dx / length)


# ---------------------------------------------------------------------------
# Polyline and polygon helpers
# ---------------------------------------------------------------------------
def polyline_length(points: Sequence[Sequence[float]]) -> float:
    return sum(v_dist(a, b) for a, b in zip(points, points[1:]))


def polyline_bounds(points: Sequence[Sequence[float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def polyline_centroid(points: Sequence[Sequence[float]]) -> tuple[float, float]:
    if not points:
        return (0.0, 0.0)
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def dedupe_polyline(points: Sequence[Sequence[float]], eps: float = 0.01) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for p in points:
        q = (float(p[0]), float(p[1]))
        if not out or math.hypot(q[0] - out[-1][0], q[1] - out[-1][1]) > eps:
            out.append(q)
    return out


def resample_polyline(points: Sequence[Sequence[float]], spacing: float,
                      include_last: bool = True) -> list[tuple[float, float]]:
    pts = dedupe_polyline(points)
    if len(pts) < 2:
        return pts
    spacing = max(0.05, float(spacing))
    out = [pts[0]]
    carry = 0.0
    for a, b in zip(pts, pts[1:]):
        seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg_len < 1e-9:
            continue
        pos = spacing - carry
        while pos <= seg_len + 1e-9:
            t = clamp(pos / seg_len, 0.0, 1.0)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            pos += spacing
        carry = seg_len - (pos - spacing)
    if include_last and v_dist(out[-1], pts[-1]) > spacing * 0.25:
        out.append(pts[-1])
    return out


def sample_polyline(points: Sequence[Sequence[float]], distance: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Return (position, tangent) at a metric distance along a polyline."""
    pts = dedupe_polyline(points)
    if len(pts) < 2:
        return ((pts[0] if pts else (0.0, 0.0)), (1.0, 0.0))
    remaining = max(0.0, float(distance))
    for a, b in zip(pts, pts[1:]):
        seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg_len < 1e-9:
            continue
        if remaining <= seg_len:
            t = clamp(remaining / seg_len, 0.0, 1.0)
            return ((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t),
                    ((b[0] - a[0]) / seg_len, (b[1] - a[1]) / seg_len))
        remaining -= seg_len
    a, b = pts[-2], pts[-1]
    seg_len = max(1e-9, math.hypot(b[0] - a[0], b[1] - a[1]))
    return (b, ((b[0] - a[0]) / seg_len, (b[1] - a[1]) / seg_len))


def catmull_rom(p0: Sequence[float], p1: Sequence[float], p2: Sequence[float],
                p3: Sequence[float], t: float, alpha: float = 0.5) -> tuple[float, float]:
    """Centripetal Catmull-Rom interpolation for smooth road curves."""
    def tj(ti: float, pa: Sequence[float], pb: Sequence[float]) -> float:
        return ti + max(1e-6, math.hypot(pb[0] - pa[0], pb[1] - pa[1])) ** alpha

    t0 = 0.0
    t1 = tj(t0, p0, p1)
    t2 = tj(t1, p1, p2)
    t3 = tj(t2, p2, p3)
    tt = lerp(t1, t2, clamp(t, 0.0, 1.0))

    def mix(pa: Sequence[float], pb: Sequence[float], ta: float, tb: float) -> tuple[float, float]:
        w = safe_div(tt - ta, tb - ta, 0.0)
        return (pa[0] + (pb[0] - pa[0]) * w, pa[1] + (pb[1] - pa[1]) * w)

    a1 = mix(p0, p1, t0, t1)
    a2 = mix(p1, p2, t1, t2)
    a3 = mix(p2, p3, t2, t3)
    b1 = mix(a1, a2, t0, t2)
    b2 = mix(a2, a3, t1, t3)
    return mix(b1, b2, t1, t2)


def smooth_polyline(points: Sequence[Sequence[float]], subdivisions: int = 4,
                    max_segment: float = 35.0) -> list[tuple[float, float]]:
    """Catmull-Rom smoothing that also subdivides long straight segments."""
    pts = dedupe_polyline(points)
    if len(pts) < 2:
        return pts
    padded = [pts[0]] + pts + [pts[-1]]
    out: list[tuple[float, float]] = []
    for i in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[i - 1], padded[i], padded[i + 1], padded[i + 2]
        seg_len = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(1, int(subdivisions), int(math.ceil(seg_len / max(1.0, max_segment))))
        for j in range(steps):
            out.append(catmull_rom(p0, p1, p2, p3, j / steps))
    out.append(pts[-1])
    return dedupe_polyline(out, 0.02)


def offset_polyline(points: Sequence[Sequence[float]], distance: float,
                    miter_limit: float = 2.4) -> list[tuple[float, float]]:
    """Offset a polyline to its left by a signed distance, with clamped mitres."""
    pts = dedupe_polyline(points)
    if len(pts) < 2:
        return pts
    normals: list[tuple[float, float]] = []
    for a, b in zip(pts, pts[1:]):
        normals.append(left_normal(a, b))
    out: list[tuple[float, float]] = []
    for i, p in enumerate(pts):
        if i == 0:
            n = normals[0]
            out.append((p[0] + n[0] * distance, p[1] + n[1] * distance))
        elif i == len(pts) - 1:
            n = normals[-1]
            out.append((p[0] + n[0] * distance, p[1] + n[1] * distance))
        else:
            n0, n1 = normals[i - 1], normals[i]
            mid = v_norm2((n0[0] + n1[0], n0[1] + n1[1]))
            denom = max(0.35, v_dot(mid, n0))
            amount = min(miter_limit, 1.0 / denom) * distance
            out.append((p[0] + mid[0] * amount, p[1] + mid[1] * amount))
    return out


def ribbon_vertices(points: Sequence[Sequence[float]], widths: Sequence[float] | float
                    ) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Return left/right edge polylines for a ribbon of varying width."""
    pts = dedupe_polyline(points)
    if len(pts) < 2:
        return list(pts), list(pts)
    if isinstance(widths, (int, float)):
        half_widths = [float(widths) * 0.5] * len(pts)
    else:
        half_widths = [max(0.01, float(w)) * 0.5 for w in widths]
        if len(half_widths) != len(pts):
            half_widths = [half_widths[min(i, len(half_widths) - 1)] for i in range(len(pts))]
    tangents: list[tuple[float, float]] = []
    for i in range(len(pts)):
        if i == 0:
            tangents.append(v_norm2(v_sub(pts[1], pts[0])))
        elif i == len(pts) - 1:
            tangents.append(v_norm2(v_sub(pts[-1], pts[-2])))
        else:
            tangents.append(v_norm2(v_sub(pts[i + 1], pts[i - 1])))
    left: list[tuple[float, float]] = []
    right: list[tuple[float, float]] = []
    for p, t, hw in zip(pts, tangents, half_widths):
        nx, ny = -t[1], t[0]
        left.append((p[0] + nx * hw, p[1] + ny * hw))
        right.append((p[0] - nx * hw, p[1] - ny * hw))
    return left, right


def segment_intersection(a: Sequence[float], b: Sequence[float],
                         c: Sequence[float], d: Sequence[float],
                         eps: float = 1e-9) -> tuple[float, float] | None:
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    denom = rx * sy - ry * sx
    if abs(denom) < eps:
        return None
    qx, qy = c[0] - a[0], c[1] - a[1]
    t = (qx * sy - qy * sx) / denom
    u = (qx * ry - qy * rx) / denom
    if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
        return (a[0] + t * rx, a[1] + t * ry)
    return None


def point_segment_distance(p: Sequence[float], a: Sequence[float], b: Sequence[float]
                           ) -> tuple[float, float, tuple[float, float]]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    if length_sq < 1e-12:
        return (math.hypot(p[0] - a[0], p[1] - a[1]), 0.0, (a[0], a[1]))
    t = clamp(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_sq, 0.0, 1.0)
    q = (a[0] + dx * t, a[1] + dy * t)
    return (math.hypot(p[0] - q[0], p[1] - q[1]), t, q)


def point_polyline_distance(p: Sequence[float], points: Sequence[Sequence[float]]
                            ) -> tuple[float, int, tuple[float, float]]:
    best = (float("inf"), -1, (0.0, 0.0))
    for index, (a, b) in enumerate(zip(points, points[1:])):
        d, _t, q = point_segment_distance(p, a, b)
        if d < best[0]:
            best = (d, index, q)
    return best


def polygon_signed_area(points: Sequence[Sequence[float]]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    for (x1, y1), (x2, y2) in zip(points, list(points[1:]) + [points[0]]):
        area += x1 * y2 - x2 * y1
    return area * 0.5


def polygon_area(points: Sequence[Sequence[float]]) -> float:
    return abs(polygon_signed_area(points))


def polygon_perimeter(points: Sequence[Sequence[float]]) -> float:
    if len(points) < 2:
        return 0.0
    return polyline_length(list(points) + [points[0]])


def polygon_centroid(points: Sequence[Sequence[float]]) -> tuple[float, float]:
    if len(points) < 3:
        return polyline_centroid(points)
    area2 = 0.0
    cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(points, list(points[1:]) + [points[0]]):
        cross = x1 * y2 - x2 * y1
        area2 += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area2) < 1e-9:
        return polyline_centroid(points)
    return (cx / (3.0 * area2), cy / (3.0 * area2))


def ensure_ccw(points: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
    pts = [(float(p[0]), float(p[1])) for p in points]
    return pts if polygon_signed_area(pts) >= 0.0 else list(reversed(pts))


def ensure_cw(points: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
    pts = [(float(p[0]), float(p[1])) for p in points]
    return pts if polygon_signed_area(pts) <= 0.0 else list(reversed(pts))


def point_in_polygon(point: Sequence[float], polygon: Sequence[Sequence[float]]) -> bool:
    x, y = point[0], point[1]
    inside = False
    if len(polygon) < 3:
        return False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def polygon_bounds(points: Sequence[Sequence[float]]) -> tuple[float, float, float, float]:
    return polyline_bounds(points)


def inset_polygon(points: Sequence[Sequence[float]], amount: float) -> list[tuple[float, float]]:
    """A practical inset for convex-ish map footprints using centroid scaling."""
    pts = dedupe_polyline(points, 1e-6)
    if len(pts) < 3 or amount <= 0:
        return pts
    cx, cy = polyline_centroid(pts)
    sx = max(0.05, 1.0 - amount / max(8.0, max(abs(p[0] - cx) for p in pts)))
    sy = max(0.05, 1.0 - amount / max(8.0, max(abs(p[1] - cy) for p in pts)))
    return [(cx + (p[0] - cx) * sx, cy + (p[1] - cy) * sy) for p in pts]


def scale_polygon(points: Sequence[Sequence[float]], sx: float, sy: float | None = None,
                  origin: Sequence[float] | None = None) -> list[tuple[float, float]]:
    if sy is None:
        sy = sx
    if origin is None:
        origin = polyline_centroid(points)
    return [(origin[0] + (p[0] - origin[0]) * sx, origin[1] + (p[1] - origin[1]) * sy) for p in points]


def rotate_polygon(points: Sequence[Sequence[float]], angle: float,
                   origin: Sequence[float] | None = None) -> list[tuple[float, float]]:
    if origin is None:
        origin = polyline_centroid(points)
    return [rotate_point_around(p, origin, angle) for p in points]


def circle_points(center: Sequence[float], radius: float, segments: int = 16,
                  start_angle: float = 0.0) -> list[tuple[float, float]]:
    segments = max(3, int(segments))
    return [(center[0] + math.cos(start_angle + math.tau * i / segments) * radius,
             center[1] + math.sin(start_angle + math.tau * i / segments) * radius)
            for i in range(segments)]


def rectangle_points(center: Sequence[float], width: float, depth: float,
                     rotation: float = 0.0) -> list[tuple[float, float]]:
    hw, hd = width * 0.5, depth * 0.5
    corners = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
    return [(center[0] + rotate_xy(x, y, rotation)[0], center[1] + rotate_xy(x, y, rotation)[1])
            for x, y in corners]


def bbox_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float],
                 pad: float = 0.0) -> bool:
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------
def clamp01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def srgb_to_linear(channel: float) -> float:
    c = clamp01(channel)
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(channel: float) -> float:
    c = max(0.0, channel)
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def hex_to_rgba(value: str, alpha: float = 1.0, linear: bool = False) -> tuple[float, float, float, float]:
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        raise ValueError(f"Invalid hex colour: {value!r}")
    r, g, b = (int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    if linear:
        r, g, b = srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b)
    return (r, g, b, clamp01(alpha))


def rgba_to_hex(color: Sequence[float]) -> str:
    r, g, b = (int(round(clamp01(c) * 255)) for c in color[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def mix_rgb(a: Sequence[float], b: Sequence[float], t: float) -> tuple[float, float, float]:
    t = clamp01(t)
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def shade_rgb(color: Sequence[float], factor: float) -> tuple[float, float, float]:
    if factor >= 1.0:
        return mix_rgb(color, (1.0, 1.0, 1.0), clamp01(factor - 1.0))
    return (clamp01(color[0] * factor), clamp01(color[1] * factor), clamp01(color[2] * factor))


def brighten_rgb(color: Sequence[float], amount: float) -> tuple[float, float, float]:
    return tuple(clamp01(c + amount) for c in color[:3])  # type: ignore[return-value]


def kelvin_to_rgb(kelvin: float) -> tuple[float, float, float]:
    """Approximate black-body colour in sRGB for lighting and lamp materials."""
    t = clamp(kelvin, 1000.0, 40000.0) / 100.0
    if t <= 66.0:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19.0 else 138.5177312231 * math.log(t - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60.0) ** -0.0755148492)
        b = 255.0
    return tuple(clamp01(v / 255.0) for v in (r, g, b))  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Settings and presets
# ---------------------------------------------------------------------------
@dataclass
class BuildSettings:
    """Plain-Python mirror of the scene PropertyGroup defined in Stage 17."""
    data_dir: str = ""
    preset: str = "BALANCED"
    seed: int = 2026
    terrain_step: float = 72.0
    max_roads: int = 900
    max_buildings: int = 420
    max_trees: int = 360
    traffic_density: float = 0.55
    crowd_density: float = 0.5
    boat_count: int = 10
    tile_px: int = 2048
    enable_animation: bool = True
    enable_water_animation: bool = True
    enable_night_lights: bool = True
    enable_lod: bool = True
    enable_labels: bool = False
    enable_clouds: bool = True
    enable_report: bool = True
    enable_osm_attribution: bool = True
    strict_qa: bool = False
    selected_only_export: bool = True
    lod_active_tier: str = "AUTO"
    lighting_preset: str = "GOLDEN_HOUR"
    camera_tour: str = "HERITAGE"
    export_format: str = "GLB"
    export_directory: str = ""
    last_report_path: str = ""
    last_export_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_any(cls, source: Any) -> "BuildSettings":
        obj = cls()
        if source is None:
            return obj
        for name in obj.to_dict():
            if hasattr(source, name):
                try:
                    setattr(obj, name, getattr(source, name))
                except Exception:
                    pass
        return obj

    def apply_preset(self, name: str) -> "BuildSettings":
        key = str(name).upper()
        if key not in DETAIL_PRESETS:
            key = "BALANCED"
        self.preset = key
        for field_name, value in DETAIL_PRESETS[key].items():
            if hasattr(self, field_name):
                setattr(self, field_name, value)
        return self

    def scaled_limit(self, value: int, density: float) -> int:
        if value <= 0:
            return 0
        return max(1, int(round(value * max(0.05, density))))


def resolve_preset(settings: Any) -> None:
    """Apply a preset only when the user explicitly requests it via scene prop."""
    preset = getattr(settings, "preset", "")
    if preset in DETAIL_PRESETS:
        # Operators call settings.apply_preset themselves; this helper is for
        # lightweight callers that only carry a preset name.
        for field_name, value in DETAIL_PRESETS[preset].items():
            if hasattr(settings, field_name) and getattr(settings, field_name) in (None, 0, 0.0, ""):
                setattr(settings, field_name, value)


# ---------------------------------------------------------------------------
# Build context
# ---------------------------------------------------------------------------
@dataclass
class BuildContext:
    scene: Any
    settings: BuildSettings = field(default_factory=BuildSettings)
    stage_id: str = "00"
    data: Any = None
    root_collection: Any = None
    collections: dict[str, Any] = field(default_factory=dict)
    materials: dict[str, Any] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    meta: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    parcels: list[Any] = field(default_factory=list)
    extras: dict[str, Any] = field(default_factory=dict)

    def count(self, key: str, amount: int = 1) -> None:
        self.stats[key] = int(self.stats.get(key, 0)) + int(amount)

    def warn(self, message: str) -> None:
        self.warnings.append(message)
        log(message, "WARN")

    def error(self, message: str) -> None:
        self.errors.append(message)
        log(message, "ERROR")

    def collection(self, key: str):
        return get_collection(self, key)

    def material(self, name: str, color: Any = None, **kwargs: Any):
        if name not in self.materials:
            if color is None:
                color = MATERIAL_DEFAULTS.get(name, (0.6, 0.6, 0.6, 1.0))
            self.materials[name] = create_material(name, color, **kwargs)
        return self.materials[name]

    def snapshot(self) -> dict[str, Any]:
        return {
            "stage": self.stage_id,
            "stats": dict(self.stats),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "timings": dict(self.timings),
            "meta": dict(self.meta),
        }


@contextmanager
def timed(ctx: BuildContext, label: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        ctx.timings[label] = round(ctx.timings.get(label, 0.0) + elapsed, 4)


# ---------------------------------------------------------------------------
# Blender collection helpers
# ---------------------------------------------------------------------------
def ensure_scene(scene: Any = None):
    if scene is not None:
        return scene
    if bpy is None:
        raise RuntimeError("Blender is required for scene operations")
    return bpy.context.scene


def ensure_root_collection(ctx: BuildContext):
    if ctx.root_collection is not None:
        return ctx.root_collection
    scene = ctx.scene
    coll = bpy.data.collections.get(COLLECTIONS["root"])
    if coll is None:
        coll = bpy.data.collections.new(COLLECTIONS["root"])
        scene.collection.children.link(coll)
    ctx.root_collection = coll
    ctx.collections["root"] = coll
    return coll


def get_collection(ctx: BuildContext, key: str):
    if key in ctx.collections and ctx.collections[key] is not None:
        return ctx.collections[key]
    root = ensure_root_collection(ctx)
    name = COLLECTIONS.get(key, key)
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        root.children.link(coll)
    ctx.collections[key] = coll
    return coll


def clear_collection(coll: Any, remove_collection: bool = False, keep: Iterable[Any] = ()) -> int:
    """Remove objects (and their mesh data) from a collection. Returns count."""
    if coll is None:
        return 0
    keep_ids = {obj.as_pointer() if hasattr(obj, "as_pointer") else id(obj) for obj in keep}
    removed = 0
    for obj in list(coll.objects):
        oid = obj.as_pointer() if hasattr(obj, "as_pointer") else id(obj)
        if oid in keep_ids:
            continue
        data = obj.data
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception:
            pass
        if data is not None and getattr(data, "users", 0) == 0:
            try:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Curve):
                    bpy.data.curves.remove(data)
                elif isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
                elif isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
            except Exception:
                pass
        removed += 1
    if remove_collection:
        try:
            for parent in bpy.data.collections:
                if coll.name in parent.children:
                    parent.children.unlink(coll)
            bpy.data.collections.remove(coll)
        except Exception:
            pass
    return removed


def reset_stage_collection(ctx: BuildContext, key: str):
    coll = get_collection(ctx, key)
    removed = clear_collection(coll)
    if removed:
        ctx.count(f"{key}_objects_removed", removed)
    return coll


def link_only(obj: Any, coll: Any) -> Any:
    for owner in list(obj.users_collection):
        owner.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------
MATERIAL_DEFAULTS: dict[str, Any] = {
    "asphalt_trunk": (0.085, 0.09, 0.10, 1.0),
    "asphalt_secondary": (0.105, 0.11, 0.12, 1.0),
    "asphalt_local": (0.14, 0.14, 0.15, 1.0),
    "road_marking_white": (0.86, 0.86, 0.82, 1.0),
    "road_marking_yellow": (0.92, 0.68, 0.10, 1.0),
    "sidewalk": (0.48, 0.46, 0.42, 1.0),
    "curb": (0.63, 0.62, 0.58, 1.0),
    "terrain_grass": (0.20, 0.31, 0.12, 1.0),
    "terrain_urban": (0.37, 0.34, 0.28, 1.0),
    "terrain_soil": (0.31, 0.24, 0.15, 1.0),
    "terrain_sand": (0.55, 0.47, 0.31, 1.0),
    "terrain_plinth": (0.17, 0.19, 0.20, 1.0),
    "water_river": (0.065, 0.23, 0.27, 0.90),
    "water_canal": (0.09, 0.27, 0.25, 0.88),
    "water_pond": (0.075, 0.26, 0.24, 0.92),
    "river_bank_mud": (0.33, 0.26, 0.17, 1.0),
    "river_bank_grass": (0.20, 0.30, 0.12, 1.0),
    "ghat_concrete": (0.56, 0.55, 0.51, 1.0),
    "bridge_concrete": (0.52, 0.52, 0.50, 1.0),
    "bridge_steel": (0.20, 0.29, 0.34, 1.0),
    "bridge_paint": (0.16, 0.36, 0.46, 1.0),
    "bridge_rail": (0.72, 0.72, 0.68, 1.0),
    "metal_dark": (0.07, 0.075, 0.08, 1.0),
    "metal_galvanized": (0.46, 0.48, 0.49, 0.85),
    "concrete": (0.50, 0.49, 0.46, 1.0),
    "concrete_dark": (0.30, 0.30, 0.29, 1.0),
    "plaster_cream": (0.82, 0.76, 0.61, 1.0),
    "plaster_white": (0.87, 0.86, 0.82, 1.0),
    "plaster_peach": (0.84, 0.62, 0.48, 1.0),
    "plaster_mint": (0.62, 0.76, 0.68, 1.0),
    "plaster_sky": (0.60, 0.72, 0.80, 1.0),
    "plaster_yellow": (0.86, 0.74, 0.39, 1.0),
    "brick_red": (0.48, 0.19, 0.12, 1.0),
    "brick_dark": (0.34, 0.14, 0.10, 1.0),
    "tin_roof": (0.36, 0.38, 0.39, 0.75),
    "tin_rust": (0.38, 0.22, 0.13, 0.8),
    "roof_flat": (0.40, 0.40, 0.38, 1.0),
    "roof_tile": (0.53, 0.23, 0.13, 1.0),
    "roof_temple": (0.82, 0.58, 0.25, 0.95),
    "glass_dark": (0.045, 0.07, 0.09, 0.35),
    "glass_blue": (0.12, 0.26, 0.37, 0.45),
    "glass_lit": (1.0, 0.72, 0.34, 1.0),
    "window_frame": (0.20, 0.20, 0.20, 1.0),
    "door_wood": (0.28, 0.16, 0.08, 1.0),
    "door_green": (0.12, 0.32, 0.22, 1.0),
    "shop_awning_red": (0.72, 0.15, 0.12, 1.0),
    "shop_awning_green": (0.10, 0.45, 0.25, 1.0),
    "shop_awning_blue": (0.12, 0.33, 0.65, 1.0),
    "shop_awning_yellow": (0.92, 0.70, 0.15, 1.0),
    "sign_white": (0.92, 0.92, 0.88, 1.0),
    "sign_green": (0.06, 0.34, 0.18, 1.0),
    "sign_red": (0.72, 0.08, 0.08, 1.0),
    "sign_blue": (0.07, 0.22, 0.55, 1.0),
    "gold": (0.90, 0.62, 0.18, 0.95),
    "brass": (0.68, 0.52, 0.22, 0.92),
    "silver": (0.76, 0.78, 0.80, 0.95),
    "dome_white": (0.88, 0.86, 0.79, 1.0),
    "dome_green": (0.12, 0.42, 0.28, 0.92),
    "dome_pink": (0.82, 0.53, 0.43, 1.0),
    "temple_red": (0.62, 0.10, 0.07, 1.0),
    "temple_cream": (0.88, 0.77, 0.56, 1.0),
    "temple_blue": (0.13, 0.36, 0.62, 1.0),
    "hospital_white": (0.90, 0.91, 0.90, 1.0),
    "hospital_green": (0.10, 0.48, 0.33, 1.0),
    "hospital_red": (0.82, 0.08, 0.08, 0.75),
    "field_green": (0.16, 0.42, 0.15, 1.0),
    "track_red": (0.62, 0.21, 0.13, 1.0),
    "sand_brown": (0.62, 0.50, 0.32, 1.0),
    "runway": (0.095, 0.10, 0.11, 1.0),
    "runway_marking": (0.90, 0.90, 0.86, 0.4),
    "tree_trunk": (0.22, 0.15, 0.09, 1.0),
    "tree_trunk_pale": (0.45, 0.38, 0.27, 1.0),
    "leaf_dark": (0.08, 0.20, 0.07, 1.0),
    "leaf_mid": (0.13, 0.32, 0.10, 1.0),
    "leaf_light": (0.27, 0.44, 0.14, 1.0),
    "leaf_palm": (0.15, 0.34, 0.11, 1.0),
    "leaf_mango": (0.10, 0.27, 0.08, 1.0),
    "leaf_flower_orange": (0.80, 0.27, 0.05, 0.65),
    "leaf_flower_red": (0.68, 0.08, 0.07, 0.7),
    "grass_tuft": (0.25, 0.40, 0.13, 1.0),
    "flower_yellow": (0.92, 0.74, 0.12, 1.0),
    "flower_red": (0.76, 0.10, 0.10, 1.0),
    "flower_pink": (0.88, 0.38, 0.58, 1.0),
    "lamp_off": (0.34, 0.35, 0.35, 0.35),
    "lamp_warm": (1.0, 0.72, 0.36, 1.0),
    "lamp_cool": (0.80, 0.89, 1.0, 1.0),
    "traffic_red": (0.95, 0.06, 0.04, 1.0),
    "traffic_yellow": (0.95, 0.72, 0.04, 1.0),
    "traffic_green": (0.06, 0.82, 0.26, 1.0),
    "car_glass": (0.03, 0.05, 0.07, 0.25),
    "tire": (0.035, 0.035, 0.035, 1.0),
    "chrome": (0.72, 0.74, 0.76, 0.95),
    "headlight": (1.0, 0.95, 0.78, 0.9),
    "taillight": (0.85, 0.05, 0.04, 0.8),
    "bus_green": (0.08, 0.36, 0.20, 1.0),
    "bus_red": (0.64, 0.12, 0.10, 1.0),
    "truck_blue": (0.11, 0.27, 0.48, 1.0),
    "cng_green": (0.10, 0.42, 0.24, 1.0),
    "skin": (0.48, 0.31, 0.21, 1.0),
    "skin_dark": (0.30, 0.19, 0.12, 1.0),
    "cloth_white": (0.86, 0.84, 0.78, 1.0),
    "cloth_blue": (0.10, 0.27, 0.52, 1.0),
    "cloth_red": (0.62, 0.10, 0.10, 1.0),
    "cloth_green": (0.08, 0.38, 0.20, 1.0),
    "cloth_yellow": (0.82, 0.62, 0.10, 1.0),
    "cloth_pink": (0.78, 0.32, 0.48, 1.0),
    "cloth_purple": (0.37, 0.17, 0.45, 1.0),
    "boat_wood": (0.38, 0.24, 0.12, 1.0),
    "boat_wood_dark": (0.22, 0.13, 0.07, 1.0),
    "boat_paint_blue": (0.09, 0.30, 0.50, 1.0),
    "boat_paint_red": (0.56, 0.12, 0.09, 1.0),
    "boat_paint_green": (0.10, 0.38, 0.25, 1.0),
    "boat_tarp": (0.14, 0.32, 0.42, 0.9),
    "buoy_red": (0.78, 0.09, 0.07, 0.8),
    "buoy_green": (0.08, 0.50, 0.23, 0.8),
    "life_jacket": (0.95, 0.42, 0.04, 0.8),
    "text_plate": (0.87, 0.87, 0.83, 1.0),
    "light_beam_fake": (1.0, 0.64, 0.28, 0.25),
    "cloud": (0.86, 0.88, 0.90, 0.55),
}

MATERIAL_OVERRIDES: dict[str, dict[str, Any]] = {
    "water_river": {"roughness": 0.08, "metallic": 0.15, "alpha": 0.90},
    "water_canal": {"roughness": 0.13, "metallic": 0.08, "alpha": 0.88},
    "water_pond": {"roughness": 0.16, "metallic": 0.05, "alpha": 0.92},
    "glass_dark": {"roughness": 0.12, "metallic": 0.35},
    "glass_blue": {"roughness": 0.10, "metallic": 0.30},
    "glass_lit": {"roughness": 0.30, "emission": (1.0, 0.62, 0.28, 1.0), "emission_strength": 1.6},
    "lamp_warm": {"roughness": 0.25, "emission": (1.0, 0.62, 0.28, 1.0), "emission_strength": 3.0},
    "lamp_cool": {"roughness": 0.25, "emission": (0.72, 0.84, 1.0, 1.0), "emission_strength": 2.5},
    "lamp_off": {"roughness": 0.3, "metallic": 0.4},
    "traffic_red": {"roughness": 0.25, "emission": (1.0, 0.05, 0.03, 1.0), "emission_strength": 4.0},
    "traffic_yellow": {"roughness": 0.25, "emission": (1.0, 0.65, 0.03, 1.0), "emission_strength": 3.5},
    "traffic_green": {"roughness": 0.25, "emission": (0.04, 1.0, 0.22, 1.0), "emission_strength": 4.0},
    "headlight": {"roughness": 0.2, "emission": (1.0, 0.9, 0.7, 1.0), "emission_strength": 3.0},
    "taillight": {"roughness": 0.25, "emission": (0.9, 0.04, 0.03, 1.0), "emission_strength": 2.0},
    "gold": {"roughness": 0.24, "metallic": 0.85},
    "brass": {"roughness": 0.3, "metallic": 0.75},
    "silver": {"roughness": 0.18, "metallic": 0.9},
    "chrome": {"roughness": 0.12, "metallic": 0.95},
    "tin_roof": {"roughness": 0.42, "metallic": 0.65},
    "tin_rust": {"roughness": 0.62, "metallic": 0.35},
    "dome_green": {"roughness": 0.25, "metallic": 0.35},
    "hospital_red": {"emission": (0.9, 0.05, 0.05, 1.0), "emission_strength": 0.6},
}


def make_material_spec(name: str, color: Any = None, **overrides: Any) -> dict[str, Any]:
    base = MATERIAL_DEFAULTS.get(name, (0.6, 0.6, 0.6, 1.0))
    spec: dict[str, Any] = {"color": tuple(base), **MATERIAL_OVERRIDES.get(name, {})}
    if color is not None:
        spec["color"] = tuple(color) if not isinstance(color, str) else hex_to_rgba(color, linear=False)
    spec.update(overrides)
    return spec


def _set_bsdf_input(node: Any, names: Sequence[str], value: Any) -> bool:
    for input_name in names:
        socket = node.inputs.get(input_name)
        if socket is not None:
            try:
                socket.default_value = value
                return True
            except Exception:
                pass
    return False


def create_material(name: str, color: Any = None, roughness: float | None = None,
                    metallic: float | None = None, emission: Any = None,
                    emission_strength: float | None = None, alpha: float | None = None,
                    reuse: bool = True):
    """Create (or fetch) a node-based Principled material with safe input writes."""
    if bpy is None:
        raise RuntimeError("Blender is required to create materials")
    mat = bpy.data.materials.get(name) if reuse else None
    if mat is not None and reuse:
        return mat
    spec = make_material_spec(name, color)
    if roughness is not None:
        spec["roughness"] = roughness
    if metallic is not None:
        spec["metallic"] = metallic
    if emission is not None:
        spec["emission"] = emission
    if emission_strength is not None:
        spec["emission_strength"] = emission_strength
    if alpha is not None:
        spec["alpha"] = alpha
    mat = bpy.data.materials.new(name=name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nodes = getattr(mat, "node_tree", None)
    bsdf = None
    if nodes is not None:
        bsdf = nodes.nodes.get("Principled BSDF")
        if bsdf is None:
            for node in nodes.nodes:
                if getattr(node, "type", "") == "BSDF_PRINCIPLED":
                    bsdf = node
                    break
        if bsdf is None:
            bsdf = nodes.nodes.new("ShaderNodeBsdfPrincipled")
            out = nodes.nodes.get("Material Output") or nodes.nodes.new("ShaderNodeOutputMaterial")
            nodes.links.new(bsdf.outputs[0], out.inputs[0])
    col = tuple(spec["color"])
    if len(col) == 3:
        col = (*col, 1.0)
    mat.diffuse_color = col  # viewport solid colour
    if bsdf is not None:
        _set_bsdf_input(bsdf, ("Base Color",), (col[0], col[1], col[2], 1.0))
        _set_bsdf_input(bsdf, ("Roughness",), float(spec.get("roughness", 0.7)))
        _set_bsdf_input(bsdf, ("Metallic",), float(spec.get("metallic", 0.0)))
        alpha_value = float(spec.get("alpha", col[3] if len(col) > 3 else 1.0))
        _set_bsdf_input(bsdf, ("Alpha",), alpha_value)
        emission_col = spec.get("emission")
        if emission_col is not None:
            if len(emission_col) == 3:
                emission_col = (*emission_col, 1.0)
            _set_bsdf_input(bsdf, ("Emission Color", "Emission"), tuple(emission_col))
            _set_bsdf_input(bsdf, ("Emission Strength",), float(spec.get("emission_strength", 1.0)))
        else:
            _set_bsdf_input(bsdf, ("Emission Strength",), 0.0)
    if col[3] < 0.999 or spec.get("alpha", 1.0) < 0.999:
        for attr, value in (("surface_render_method", "DITHERED"), ("blend_method", "BLEND"),
                            ("shadow_method", "HASHED")):
            try:
                setattr(mat, attr, value)
            except Exception:
                pass
        try:
            mat.use_transparency_overlap = False
        except Exception:
            pass
    mat["jashore_material"] = True
    return mat


def get_material_for_builder(ctx: BuildContext | None, name: str):
    """Resolve a material for MeshBuilder output, creating it through ctx."""
    if ctx is not None:
        return ctx.material(name)
    return create_material(name, MATERIAL_DEFAULTS.get(name, (0.6, 0.6, 0.6, 1.0)))


# ---------------------------------------------------------------------------
# MeshBuilder - efficient multi-material low-poly geometry accumulator
# ---------------------------------------------------------------------------
class MeshBuilder:
    """Accumulates primitives into a single mesh with multiple material slots.

    Every primitive is authored in local coordinates. Call ``to_object`` for
    the final mesh, or ``merge`` one builder into another for instancing trees,
    vehicles and bollards without creating hundreds of Blender objects.
    """

    def __init__(self, name: str = "mesh"):
        self.name = name
        self.verts: list[tuple[float, float, float]] = []
        self.faces: list[tuple[int, ...]] = []
        self.face_mats: list[int] = []
        self.mat_names: list[str] = []
        self._mat_index: dict[str, int] = {}

    # -- material slots ----------------------------------------------------
    def mat(self, name: Any) -> int:
        if isinstance(name, int):
            return name
        key = str(name)
        if key not in self._mat_index:
            self._mat_index[key] = len(self.mat_names)
            self.mat_names.append(key)
        return self._mat_index[key]

    def add_materials(self, names: Iterable[str]) -> None:
        for name in names:
            self.mat(name)

    # -- low-level geometry ------------------------------------------------
    def add_vertex(self, x: float, y: float, z: float) -> int:
        self.verts.append((float(x), float(y), float(z)))
        return len(self.verts) - 1

    def add_vertices(self, points: Iterable[Sequence[float]]) -> list[int]:
        return [self.add_vertex(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in points]

    def add_face(self, indices: Sequence[int], material: Any = 0) -> None:
        if len(indices) < 3:
            return
        # Drop consecutive duplicate indices (collapsed primitives are skipped).
        clean: list[int] = []
        for idx in indices:
            if not clean or clean[-1] != idx:
                clean.append(idx)
        if len(clean) > 1 and clean[0] == clean[-1]:
            clean.pop()
        if len(clean) < 3:
            return
        self.faces.append(tuple(clean))
        self.face_mats.append(self.mat(material))

    def add_quad(self, a: Sequence[float], b: Sequence[float], c: Sequence[float],
                 d: Sequence[float], material: Any = 0, double_sided: bool = False) -> None:
        pts = [a, b, c, d]
        base = len(self.verts)
        for p in pts:
            self.add_vertex(p[0], p[1], p[2] if len(p) > 2 else 0.0)
        self.add_face((base, base + 1, base + 2, base + 3), material)
        if double_sided:
            self.add_face((base + 3, base + 2, base + 1, base), material)

    def add_triangle(self, a: Sequence[float], b: Sequence[float], c: Sequence[float],
                     material: Any = 0, double_sided: bool = False) -> None:
        base = len(self.verts)
        for p in (a, b, c):
            self.add_vertex(p[0], p[1], p[2] if len(p) > 2 else 0.0)
        self.add_face((base, base + 1, base + 2), material)
        if double_sided:
            self.add_face((base + 2, base + 1, base), material)

    def add_box(self, center: Sequence[float], size: Sequence[float], material: Any = "concrete",
                rot_z: float = 0.0, top_mat: Any = None, bottom: bool = False,
                taper: float = 1.0, top_offset: tuple[float, float] = (0.0, 0.0)) -> None:
        """Axis-aligned or Z-rotated box. ``center`` is the box centre."""
        cx, cy, cz = center[0], center[1], center[2]
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        c, s = math.cos(rot_z), math.sin(rot_z)

        def pt(x: float, y: float, z: float) -> tuple[float, float, float]:
            return (cx + x * c - y * s, cy + x * s + y * c, cz + z)

        tx, ty = top_offset
        b = [pt(-hx, -hy, -hz), pt(hx, -hy, -hz), pt(hx, hy, -hz), pt(-hx, hy, -hz)]
        t = [pt(-hx * taper + tx, -hy * taper + ty, hz), pt(hx * taper + tx, -hy * taper + ty, hz),
             pt(hx * taper + tx, hy * taper + ty, hz), pt(-hx * taper + tx, hy * taper + ty, hz)]
        base = len(self.verts)
        self.verts.extend(b + t)
        self.add_face((base + 4, base + 5, base + 6, base + 7), top_mat if top_mat is not None else material)
        self.add_face((base + 0, base + 1, base + 5, base + 4), material)
        self.add_face((base + 1, base + 2, base + 6, base + 5), material)
        self.add_face((base + 2, base + 3, base + 7, base + 6), material)
        self.add_face((base + 3, base + 0, base + 4, base + 7), material)
        if bottom:
            self.add_face((base + 0, base + 3, base + 2, base + 1), material)

    def add_box_base(self, center_xy: Sequence[float], size_xy: Sequence[float], z0: float,
                     height: float, material: Any = "concrete", rot_z: float = 0.0,
                     top_mat: Any = None, bottom: bool = False, taper: float = 1.0,
                     top_offset: tuple[float, float] = (0.0, 0.0)) -> None:
        self.add_box((center_xy[0], center_xy[1], z0 + height * 0.5),
                     (size_xy[0], size_xy[1], height), material, rot_z, top_mat, bottom,
                     taper, top_offset)

    def add_prism(self, points: Sequence[Sequence[float]], z0: float, z1: float,
                  side_mat: Any = "plaster_cream", top_mat: Any = None,
                  bottom_mat: Any = None, top_scale: float = 1.0,
                  top_shift: tuple[float, float] = (0.0, 0.0), top_z: float | None = None) -> None:
        """Extrude a CCW 2D polygon from z0 to z1 (optionally tapered at the top)."""
        if len(points) < 3:
            return
        pts = ensure_ccw(points)
        n = len(pts)
        cx, cy = polyline_centroid(pts)
        zt = z1 if top_z is None else top_z
        base_b = len(self.verts)
        for x, y in pts:
            self.verts.append((x, y, z0))
        base_t = len(self.verts)
        for x, y in pts:
            tx = cx + (x - cx) * top_scale + top_shift[0]
            ty = cy + (y - cy) * top_scale + top_shift[1]
            self.verts.append((tx, ty, zt))
        for i in range(n):
            j = (i + 1) % n
            self.add_face((base_b + i, base_b + j, base_t + j, base_t + i), side_mat)
        self.add_face(tuple(base_t + i for i in range(n)), top_mat if top_mat is not None else side_mat)
        if bottom_mat is not None:
            self.add_face(tuple(base_b + i for i in reversed(range(n))), bottom_mat)

    def add_cylinder(self, center: Sequence[float], radius: float, height: float,
                     segments: int = 12, material: Any = "concrete", top_mat: Any = None,
                     base: bool = False, top_radius: float | None = None,
                     rot_z: float = 0.0, top_offset: tuple[float, float] = (0.0, 0.0)) -> None:
        """Cylinder/cone whose base centre is (cx, cy, z0) with vertical height."""
        cx, cy, z0 = center[0], center[1], center[2]
        segments = max(3, int(segments))
        r_b = max(0.001, float(radius))
        r_t = r_b if top_radius is None else max(0.001, float(top_radius))
        base_i = len(self.verts)
        for i in range(segments):
            a = rot_z + math.tau * i / segments
            self.verts.append((cx + math.cos(a) * r_b, cy + math.sin(a) * r_b, z0))
        for i in range(segments):
            a = rot_z + math.tau * i / segments
            self.verts.append((cx + math.cos(a) * r_t + top_offset[0],
                               cy + math.sin(a) * r_t + top_offset[1], z0 + height))
        for i in range(segments):
            j = (i + 1) % segments
            self.add_face((base_i + i, base_i + j, base_i + segments + j, base_i + segments + i), material)
        self.add_face(tuple(base_i + segments + i for i in range(segments)),
                      top_mat if top_mat is not None else material)
        if base:
            self.add_face(tuple(base_i + i for i in reversed(range(segments))), material)

    def add_cone(self, center: Sequence[float], radius: float, height: float,
                 segments: int = 12, material: Any = "concrete", base: bool = False) -> None:
        self.add_cylinder(center, radius, height, segments, material, top_radius=0.015, base=base)

    def add_sphere(self, center: Sequence[float], radius: float, segments: int = 10,
                   rings: int = 6, material: Any = "leaf_mid", scale: Sequence[float] = (1.0, 1.0, 1.0),
                   rot_z: float = 0.0) -> None:
        """Low-poly UV sphere scaled per axis; center is the sphere centre."""
        segments = max(4, int(segments))
        rings = max(2, int(rings))
        cx, cy, cz = center[0], center[1], center[2]
        sx, sy, sz = scale[0], scale[1], scale[2]
        c, s = math.cos(rot_z), math.sin(rot_z)
        grid: list[list[int]] = []
        top = self.add_vertex(cx, cy, cz + radius * sz)
        for r in range(1, rings):
            phi = math.pi * r / rings
            row = []
            for seg in range(segments):
                theta = math.tau * seg / segments
                dx = math.sin(phi) * math.cos(theta) * radius * sx
                dy = math.sin(phi) * math.sin(theta) * radius * sy
                dz = math.cos(phi) * radius * sz
                row.append(self.add_vertex(cx + dx * c - dy * s, cy + dx * s + dy * c, cz + dz))
            grid.append(row)
        bottom = self.add_vertex(cx, cy, cz - radius * sz)
        for seg in range(segments):
            j = (seg + 1) % segments
            self.add_face((top, grid[0][seg], grid[0][j]), material)
        for r in range(len(grid) - 1):
            for seg in range(segments):
                j = (seg + 1) % segments
                self.add_face((grid[r][seg], grid[r + 1][seg], grid[r + 1][j], grid[r][j]), material)
        last = grid[-1]
        for seg in range(segments):
            j = (seg + 1) % segments
            self.add_face((last[seg], bottom, last[j]), material)

    def add_dome(self, center: Sequence[float], radius: float, height: float,
                 segments: int = 16, rings: int = 6, material: Any = "dome_white",
                 start_rings: int = 0, finial: bool = False, finial_mat: Any = "gold") -> None:
        """Hemisphere-like dome rising from base z at center. Optional finial."""
        cx, cy, z0 = center[0], center[1], center[2]
        segments = max(6, int(segments))
        rings = max(2, int(rings))
        grid: list[list[int]] = []
        for r in range(0, rings + 1):
            phi = (math.pi * 0.5) * r / rings
            rad = radius * math.cos(phi)
            z = z0 + height * math.sin(phi)
            row = []
            for seg in range(segments):
                a = math.tau * seg / segments
                row.append(self.add_vertex(cx + math.cos(a) * rad, cy + math.sin(a) * rad, z))
            grid.append(row)
        for r in range(rings):
            for seg in range(segments):
                j = (seg + 1) % segments
                self.add_face((grid[r][seg], grid[r + 1][seg], grid[r + 1][j], grid[r][j]), material)
        apex = self.add_vertex(cx, cy, z0 + height)
        for seg in range(segments):
            j = (seg + 1) % segments
            self.add_face((grid[-1][seg], apex, grid[-1][j]), material)
        if finial:
            self.add_cylinder((cx, cy, z0 + height - 0.05), max(0.08, radius * 0.035), radius * 0.22,
                              8, finial_mat, top_radius=0.035)
            self.add_sphere((cx, cy, z0 + height + radius * 0.20), max(0.07, radius * 0.045), 8, 4, finial_mat)

    def add_roof_hip(self, center: Sequence[float], width: float, depth: float,
                     eave_z: float, height: float, material: Any = "roof_tile",
                     rot_z: float = 0.0, overhang: float = 0.35, ridge_fraction: float = 0.45) -> None:
        """Four-sided hip roof over a rectangular footprint."""
        cx, cy = center[0], center[1]
        hw, hd = width * 0.5 + overhang, depth * 0.5 + overhang
        c, s = math.cos(rot_z), math.sin(rot_z)

        def pt(x: float, y: float, z: float) -> tuple[float, float, float]:
            return (cx + x * c - y * s, cy + x * s + y * c, z)

        corners = [pt(-hw, -hd, eave_z), pt(hw, -hd, eave_z), pt(hw, hd, eave_z), pt(-hw, hd, eave_z)]
        ridge_half = max(0.1, hw * ridge_fraction)
        r0 = pt(-ridge_half, 0.0, eave_z + height)
        r1 = pt(ridge_half, 0.0, eave_z + height)
        base = len(self.verts)
        self.verts.extend(corners + [r0, r1])
        self.add_face((base + 0, base + 1, base + 5, base + 4), material)
        self.add_face((base + 1, base + 2, base + 5), material)
        self.add_face((base + 2, base + 3, base + 4, base + 5), material)
        self.add_face((base + 3, base + 0, base + 4), material)

    def add_roof_gable(self, center: Sequence[float], width: float, depth: float,
                       eave_z: float, height: float, material: Any = "tin_roof",
                       rot_z: float = 0.0, overhang: float = 0.4, thickness: float = 0.12) -> None:
        """Gabled tin roof; ridge runs parallel to local X."""
        cx, cy = center[0], center[1]
        hw, hd = width * 0.5 + overhang, depth * 0.5 + overhang
        c, s = math.cos(rot_z), math.sin(rot_z)

        def pt(x: float, y: float, z: float) -> tuple[float, float, float]:
            return (cx + x * c - y * s, cy + x * s + y * c, z)

        # left and right roof planes with a little thickness
        for side in (-1.0, 1.0):
            y0 = side * hd
            a = pt(-hw, y0, eave_z)
            b = pt(hw, y0, eave_z)
            c2 = pt(hw, 0.0, eave_z + height)
            d = pt(-hw, 0.0, eave_z + height)
            if side < 0:
                self.add_quad(a, b, c2, d, material, double_sided=True)
                self.add_quad(d, c2, pt(hw * 0.98, 0.0, eave_z + height - thickness),
                              pt(-hw * 0.98, 0.0, eave_z + height - thickness), material, double_sided=True)
            else:
                self.add_quad(b, a, d, c2, material, double_sided=True)
        # gable end triangles
        a1, a2 = pt(-hw * 0.96, -hd * 0.96, eave_z), pt(-hw * 0.96, hd * 0.96, eave_z)
        r1 = pt(-hw * 0.96, 0.0, eave_z + height * 0.96)
        b1, b2 = pt(hw * 0.96, -hd * 0.96, eave_z), pt(hw * 0.96, hd * 0.96, eave_z)
        r2 = pt(hw * 0.96, 0.0, eave_z + height * 0.96)
        self.add_triangle(a1, a2, r1, "plaster_cream" if isinstance(material, str) else material, True)
        self.add_triangle(b1, r2, b2, "plaster_cream" if isinstance(material, str) else material, True)

    def add_tube(self, points: Sequence[Sequence[float]], radius: float, segments: int = 6,
                 material: Any = "metal_dark", closed: bool = False) -> None:
        """Extruded tube along a 3D polyline (useful for railings and cables)."""
        pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
        if len(pts) < 2:
            return
        if closed:
            pts = pts + [pts[0]]
        segments = max(3, int(segments))
        rings: list[list[int]] = []
        prev_up: tuple[float, float, float] | None = None
        for i, p in enumerate(pts):
            if i == 0:
                tangent = v_norm(tuple(b - a for a, b in zip(pts[0], pts[1])))
            elif i == len(pts) - 1:
                tangent = v_norm(tuple(b - a for a, b in zip(pts[-2], pts[-1])))
            else:
                tangent = v_norm(tuple(b - a for a, b in zip(pts[i - 1], pts[i + 1])))
            tx, ty, tz = tangent[0], tangent[1], tangent[2]
            if abs(tz) < 0.9:
                n0 = v_norm(((-ty), tx, 0.0))
            else:
                n0 = (1.0, 0.0, 0.0) if abs(tx) < 0.9 else (0.0, 1.0, 0.0)
            n1 = (ty * n0[2] - tz * n0[1], tz * n0[0] - tx * n0[2], tx * n0[1] - ty * n0[0])
            n1 = v_norm(n1)
            n0 = (n1[1] * tz - n1[2] * ty, n1[2] * tx - n1[0] * tz, n1[0] * ty - n1[1] * tx)
            row = []
            for seg in range(segments):
                a = math.tau * seg / segments
                ca, sa = math.cos(a) * radius, math.sin(a) * radius
                row.append(self.add_vertex(p[0] + n0[0] * ca + n1[0] * sa,
                                           p[1] + n0[1] * ca + n1[1] * sa,
                                           p[2] + n0[2] * ca + n1[2] * sa))
            rings.append(row)
        for ra, rb in zip(rings, rings[1:]):
            for seg in range(segments):
                j = (seg + 1) % segments
                self.add_face((ra[seg], ra[j], rb[j], rb[seg]), material)

    def add_grid_surface(self, rows: Sequence[Sequence[Sequence[float]]], material: Any = 0,
                         double_sided: bool = False) -> None:
        """Add a quad grid from rows of 3D points (used by terrain and water)."""
        if len(rows) < 2 or len(rows[0]) < 2:
            return
        n_rows, n_cols = len(rows), len(rows[0])
        base = len(self.verts)
        for row in rows:
            for p in row:
                self.verts.append((float(p[0]), float(p[1]), float(p[2])))
        for r in range(n_rows - 1):
            for c in range(n_cols - 1):
                a = base + r * n_cols + c
                b = a + 1
                d = a + n_cols
                e = d + 1
                self.add_face((a, b, e, d), material)
                if double_sided:
                    self.add_face((d, e, b, a), material)

    def add_disc(self, center: Sequence[float], radius: float, z: float, segments: int = 16,
                 material: Any = 0, thickness: float = 0.05) -> None:
        self.add_cylinder((center[0], center[1], z), radius, thickness, segments, material, base=False)

    # -- transforms and instancing ----------------------------------------
    def merge(self, other: "MeshBuilder", offset: Sequence[float] = (0.0, 0.0, 0.0),
              rot_z: float = 0.0, scale: float = 1.0, material_map: dict[str, str] | None = None) -> None:
        """Append another builder's geometry transformed by offset/rotation/scale."""
        base = len(self.verts)
        c, s = math.cos(rot_z), math.sin(rot_z)
        ox, oy, oz = offset[0], offset[1], offset[2] if len(offset) > 2 else 0.0
        for x, y, z in other.verts:
            x, y, z = x * scale, y * scale, z * scale
            self.verts.append((ox + x * c - y * s, oy + x * s + y * c, oz + z))
        remap: list[int] = []
        for name in other.mat_names:
            target = (material_map or {}).get(name, name)
            remap.append(self.mat(target))
        for face, material_index in zip(other.faces, other.face_mats):
            mapped = remap[material_index] if 0 <= material_index < len(remap) else self.mat(0)
            self.faces.append(tuple(base + i for i in face))
            self.face_mats.append(mapped)

    def transform(self, offset: Sequence[float] = (0.0, 0.0, 0.0), rot_z: float = 0.0,
                  scale: float = 1.0) -> "MeshBuilder":
        out = MeshBuilder(self.name)
        out.merge(self, offset, rot_z, scale)
        return out

    # -- output ------------------------------------------------------------
    def face_count(self) -> int:
        return len(self.faces)

    def bounds(self) -> tuple[float, float, float, float, float, float]:
        if not self.verts:
            return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        xs = [v[0] for v in self.verts]
        ys = [v[1] for v in self.verts]
        zs = [v[2] for v in self.verts]
        return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))

    def to_mesh(self, mesh_name: str | None = None):
        """Create a bpy Mesh datablock (no object/collection side effects)."""
        if bpy is None:
            raise RuntimeError("Blender is required to create meshes")
        mesh = bpy.data.meshes.new(mesh_name or self.name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update(calc_edges=True)
        for name in self.mat_names:
            material = get_material_for_builder(None, name)
            mesh.materials.append(material)
        for polygon, material_index in zip(mesh.polygons, self.face_mats):
            polygon.material_index = material_index if material_index < len(mesh.materials) else 0
        return mesh

    def to_object(self, ctx: BuildContext | None, name: str, collection: Any = None,
                  smooth: bool = False, stage: str | None = None):
        """Create an object in the target collection and return it."""
        if bpy is None:
            raise RuntimeError("Blender is required to create objects")
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update(calc_edges=True)
        if not self.verts or not self.faces:
            bpy.data.meshes.remove(mesh)
            return None
        # Material slots must match the builder's indices in order.
        for mat_name in self.mat_names:
            if ctx is not None:
                material = ctx.material(mat_name)
            else:
                material = get_material_for_builder(None, mat_name)
            mesh.materials.append(material)
        for polygon, material_index in zip(mesh.polygons, self.face_mats):
            polygon.material_index = material_index if material_index < len(mesh.materials) else 0
            if smooth:
                polygon.use_smooth = True
        obj = bpy.data.objects.new(name, mesh)
        if collection is None and ctx is not None:
            collection = get_collection(ctx, "temp")
        if collection is not None:
            collection.objects.link(obj)
        if ctx is not None:
            obj[f"{PROP_PREFIX}stage"] = ctx.stage_id
            obj[f"{PROP_PREFIX}builder"] = self.name
            obj[f"{PROP_PREFIX}triangles"] = sum(max(0, len(f) - 2) for f in self.faces)
            ctx.count("objects")
            ctx.count("vertices", len(self.verts))
            ctx.count("faces", len(self.faces))
            ctx.count("triangles", obj[f"{PROP_PREFIX}triangles"])
        return obj


# ---------------------------------------------------------------------------
# Object and naming helpers
# ---------------------------------------------------------------------------
def sanitize_identifier(text: str, fallback: str = "Item", max_length: int = 44) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in str(text))
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    if not cleaned:
        cleaned = fallback
    return cleaned[:max_length]


def unique_object_name(base: str, collection: Any = None) -> str:
    if bpy is None:
        return base
    name = base
    suffix = 1
    existing = set(bpy.data.objects.keys())
    while name in existing:
        suffix += 1
        name = f"{base}_{suffix:02d}"
    return name


def tag_object(obj: Any, ctx: BuildContext | None = None, **properties: Any) -> Any:
    if obj is None:
        return obj
    for key, value in properties.items():
        try:
            if isinstance(value, (str, int, float, bool)):
                obj[f"{PROP_PREFIX}{key}"] = value
            else:
                obj[f"{PROP_PREFIX}{key}"] = str(value)
        except Exception:
            pass
    if ctx is not None and f"{PROP_PREFIX}stage" not in obj:
        obj[f"{PROP_PREFIX}stage"] = ctx.stage_id
    return obj


def set_origin_to_geometry(obj: Any) -> None:
    """Move object origin to the bottom-centre of its bounding box."""
    if obj is None or bpy is None or getattr(obj, "type", "") != "MESH":
        return
    verts = obj.data.vertices
    if not verts:
        return
    xs = [v.co.x for v in verts]
    ys = [v.co.y for v in verts]
    zs = [v.co.z for v in verts]
    ox, oy, oz = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, min(zs)
    for v in verts:
        v.co.x -= ox
        v.co.y -= oy
        v.co.z -= oz
    obj.location.x += ox
    obj.location.y += oy
    obj.location.z += oz
    obj.data.update()


def parent_to(obj: Any, parent: Any, keep_transform: bool = True) -> None:
    if obj is None or parent is None:
        return
    if keep_transform:
        world = obj.matrix_world.copy()
        obj.parent = parent
        try:
            obj.matrix_world = world
        except Exception:
            pass
    else:
        obj.parent = parent


def create_empty(ctx: BuildContext, name: str, collection_key: str = "temp",
                 location: Sequence[float] = (0.0, 0.0, 0.0), size: float = 1.0):
    if bpy is None:
        raise RuntimeError("Blender is required to create empties")
    coll = get_collection(ctx, collection_key)
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = size
    obj.location = tuple(location)
    coll.objects.link(obj)
    tag_object(obj, ctx)
    ctx.count("empties")
    return obj


def look_at_quaternion(eye: Sequence[float], target: Sequence[float]):
    """Return a quaternion rotating local -Z toward target with Y up."""
    if Vector is None:
        raise RuntimeError("mathutils is required for camera orientation")
    direction = Vector(target) - Vector(eye)
    return direction.to_track_quat("-Z", "Y")


def set_linear_interpolation(obj: Any, interpolation: str = "LINEAR") -> None:
    """Force interpolation for every keyframe of an object's animation."""
    anim = getattr(obj, "animation_data", None)
    action = getattr(anim, "action", None) if anim else None
    if action is None:
        return
    try:
        fcurves = action.fcurves
    except AttributeError:
        fcurves = []
        try:
            for layer in action.layers:
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        fcurves.extend(bag.fcurves)
        except Exception:
            fcurves = []
    for fcurve in fcurves:
        for point in getattr(fcurve, "keyframe_points", []):
            try:
                point.interpolation = interpolation
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Stage registration (UI classes live in Stage 17)
# ---------------------------------------------------------------------------
def register() -> None:
    log(f"{ADDON_NAME} v{ADDON_VERSION_STR} foundation ready (target Blender {TARGET_BLENDER_STR})")


def unregister() -> None:
    pass
