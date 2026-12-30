#!/usr/bin/env python3
"""Convert a BBBike/OSM GeoPackage into the browser map's compact data.

The input is a GeoPackage containing OSM points, lines and polygons in EPSG:4326.
Coordinates are projected to the same local metric plane as the original Jashore
prototype. The requested bbox is used to clip long ways which cross the extract
boundary; this keeps the browser world finite and avoids unrelated distant data.

Requirements (install into a temporary/environment directory if desired):
    python -m pip install shapely numpy mapbox-earcut

Example:
    python jashore_city/tools/prepare_geopackage.py \
      --geopackage /tmp/jashore.gpkg \
      --output-dir jashore_web/public/data \
      --bbox 89.162,23.101,89.258,23.219

The generated `buildings_mesh.bin` is a compact, indexed low-poly mesh. Its
triangle-to-building IDs let the browser pick any building without creating
93,000 individually detailed Three.js groups. Detailed facade meshes remain a
small, nearby LOD layer in the browser.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import struct
import sys
from array import array
from pathlib import Path

import mapbox_earcut
import numpy as np
import shapely
from shapely import from_wkb
from shapely.geometry import GeometryCollection, LineString, MultiLineString, MultiPolygon, Point, Polygon, box
from shapely.validation import make_valid

LAT0 = 23.1650
LON0 = 89.2100
M_PER_DEG_LAT = 110574.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))
DEFAULT_BBOX = (89.162, 23.101, 89.258, 23.219)  # west, south, east, north
OLD_BOUNDS = {"xmin": -6200.0, "xmax": 4400.0, "ymin": -3400.0, "ymax": 4300.0}
SOURCE = "OpenStreetMap contributors, ODbL 1.0; extract by BBBike"

ROAD_RANK = {
    "trunk": 0, "primary": 1, "secondary": 2, "tertiary": 3,
    "unclassified": 4, "residential": 5, "living_street": 6,
}
ROAD_WIDTH = {
    "trunk": 24.0, "primary": 18.0, "secondary": 15.0, "tertiary": 12.0,
    "unclassified": 9.0, "residential": 7.0, "living_street": 5.5,
}
CATEGORY_MAP = {
    "hospital": "hospital", "clinic": "hospital", "college": "education",
    "university": "education", "school": "education", "place_of_worship": "worship",
    "bus_station": "transport", "marketplace": "market", "police": "civic",
    "fire_station": "civic", "townhall": "civic", "town_hall": "civic",
    "courthouse": "civic", "library": "civic", "community_centre": "civic",
    "cinema": "attraction", "theatre": "attraction", "hotel": "hotel",
    "attraction": "attraction", "museum": "attraction", "park": "park",
    "garden": "garden", "stadium": "sports", "pitch": "sports",
    "playground": "sports", "sports_centre": "sports", "aerodrome": "airport",
    "station": "transport", "railway": "transport",
}


def project_point(lon, lat):
    return ((lon - LON0) * M_PER_DEG_LON, (lat - LAT0) * M_PER_DEG_LAT)


def project_geometry(geometry):
    def transform(coords):
        values = np.asarray(coords)
        result = values.copy()
        result[:, 0] = (values[:, 0] - LON0) * M_PER_DEG_LON
        result[:, 1] = (values[:, 1] - LAT0) * M_PER_DEG_LAT
        return result
    return shapely.transform(geometry, transform)


def gpkg_wkb(blob):
    """Strip the GeoPackage binary header and return standard WKB."""
    if not blob or blob[:2] != b"GP":
        raise ValueError("Not a GeoPackage geometry blob")
    flags = blob[3]
    envelope_code = (flags >> 1) & 0x07
    envelope_sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    if envelope_code not in envelope_sizes:
        raise ValueError(f"Unsupported GeoPackage envelope code {envelope_code}")
    return blob[8 + envelope_sizes[envelope_code]:]


def read_geometry(blob):
    geometry = from_wkb(gpkg_wkb(blob))
    if not geometry.is_valid:
        geometry = make_valid(geometry)
    return geometry


def polygon_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    if geometry.geom_type == "MultiPolygon":
        return [part for part in geometry.geoms if not part.is_empty]
    if geometry.geom_type == "GeometryCollection":
        result = []
        for part in geometry.geoms:
            result.extend(polygon_parts(part))
        return result
    return []


def line_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    if geometry.geom_type == "MultiLineString":
        return [part for part in geometry.geoms if not part.is_empty]
    if geometry.geom_type == "GeometryCollection":
        result = []
        for part in geometry.geoms:
            result.extend(line_parts(part))
        return result
    return []


def parse_other_tags(value):
    if not value:
        return {}
    # BBBike uses the HStore-like representation: "key"=>"value","key2"=>"value2".
    pairs = re.findall(r'"((?:\\.|[^"\\])*)"\s*=>\s*"((?:\\.|[^"\\])*)"', value)
    result = {}
    for key, val in pairs:
        key = key.replace('\\"', '"').replace("\\\\", "\\")
        val = val.replace('\\"', '"').replace("\\\\", "\\")
        result[key] = val
    return result


def row_tags(row, columns):
    available = set(row.keys())
    tags = {key: row[key] for key in columns if key in available and row[key] is not None}
    tags.update(parse_other_tags(row["other_tags"] if "other_tags" in available else None))
    return tags


def clean_ring(coords, tolerance=0.05):
    result = []
    for x, y in coords:
        point = [round(float(x), 1), round(float(y), 1)]
        if not result or math.dist(result[-1], point) > tolerance:
            result.append(point)
    if len(result) > 1 and math.dist(result[0], result[-1]) <= tolerance:
        result.pop()
    return result if len(result) >= 3 else None


def polygon_rings(polygon, simplify=0.25):
    simplified = polygon.simplify(simplify, preserve_topology=True)
    if simplified.is_empty or simplified.area < 0.5:
        return None
    outer = clean_ring(list(simplified.exterior.coords))
    if not outer:
        return None
    holes = []
    for ring in simplified.interiors:
        cleaned = clean_ring(list(ring.coords))
        if cleaned:
            holes.append(cleaned)
    return {"outer": outer, "holes": holes, "geometry": simplified}


def ring_area(ring):
    return abs(sum(
        ring[index][0] * ring[(index + 1) % len(ring)][1]
        - ring[(index + 1) % len(ring)][0] * ring[index][1]
        for index in range(len(ring))
    )) * 0.5


def centroid_of_rings(rings):
    # Shapely supplies a more reliable centroid for concave polygons and holes.
    geometry = rings["geometry"]
    point = geometry.centroid
    return round(point.x, 1), round(point.y, 1)


def number_value(value, default=None):
    if value is None:
        return default
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group(0)) if match else default


def building_height(tags, category):
    direct = tags.get("height") or tags.get("building:height")
    direct_value = number_value(direct)
    if direct_value is not None and direct_value > 0:
        return round(min(200.0, direct_value), 1), False, "OSM height tag"
    levels = number_value(tags.get("building:levels"))
    if levels is not None and levels > 0:
        # A level is not a surveyed metre measurement; keep the estimate explicit.
        return round(min(200.0, levels * 3.0 + 1.0), 1), True, "estimated from OSM building:levels"
    defaults = {
        "hospital": 14.0, "education": 10.0, "commercial": 10.0,
        "industrial": 8.0, "hotel": 16.0, "apartments": 12.0,
    }
    return defaults.get(category, 7.0), True, "illustrative estimate; no OSM height tag"


def category_for(tags, default="area"):
    for key in ("amenity", "leisure", "tourism", "historic", "aeroway"):
        value = tags.get(key)
        if value in CATEGORY_MAP:
            return CATEGORY_MAP[value]
    if tags.get("building") in CATEGORY_MAP:
        return CATEGORY_MAP[tags["building"]]
    if tags.get("landuse") == "forest":
        return "park"
    if tags.get("landuse") in {"farmland", "farmyard", "grass"}:
        return "landuse"
    if tags.get("natural") == "wetland":
        return "landuse"
    return default


def identity_for_polygon(row):
    way_id = row["osm_way_id"]
    relation_id = row["osm_id"]
    if way_id is not None:
        value = int(way_id)
        return value, f"osm_way_{value}", "way", str(value)
    if relation_id is not None:
        value = int(relation_id)
        return f"relation_{value}", f"osm_relation_{value}", "relation", f"relation_{value}"
    return None, None, None, None


def identity_for_line(row):
    value = row["osm_id"]
    if value is None:
        return None, None, None
    value = int(value)
    return value, f"osm_way_{value}", "way"


def read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def osm_identity(entry):
    return str(entry.get("osmId", entry.get("osm_id", "")))


def feature_key(entry):
    return str(entry.get("id") or osm_identity(entry))


def merge_by_key(existing, incoming):
    # Incoming full-extract records replace older records with the same OSM ID.
    merged = {feature_key(entry): entry for entry in existing if feature_key(entry)}
    for entry in incoming:
        key = feature_key(entry)
        if key:
            merged[key] = entry
    return list(merged.values())


def make_road(row, geometry, part_index=0):
    tags = row_tags(row, ["name", "highway", "waterway", "aerialway", "railway", "other_tags"])
    highway = tags.get("highway")
    if not highway:
        return None
    projected = project_geometry(geometry).simplify(0.2, preserve_topology=True)
    points = [[round(x, 1), round(y, 1)] for x, y in projected.coords]
    points = [point for index, point in enumerate(points) if index == 0 or math.dist(point, points[index - 1]) > 0.05]
    if len(points) < 2:
        return None
    osm_id, osm_key, _ = identity_for_line(row)
    if osm_id is None:
        return None
    suffix = f"_{part_index}" if part_index else "_0"
    lanes = int(number_value(tags.get("lanes"), 2) or 2)
    width = float(tags.get("width") and number_value(tags.get("width")) or ROAD_WIDTH.get(highway, 6.0))
    return {
        "id": f"road_{osm_id}{suffix}", "osm_id": osm_id, "name": tags.get("name"),
        "name_bn": tags.get("name:bn", ""), "highway": highway,
        "rank": ROAD_RANK.get(highway, 7), "lanes": lanes,
        "oneway": tags.get("oneway") in {"yes", "true", "1"},
        "bridge": tags.get("bridge") in {"yes", "true", "1"},
        "tunnel": tags.get("tunnel") in {"yes", "true", "1"},
        "surface": tags.get("surface", ""), "width_m": round(width, 1),
        "length_m": round(projected.length, 1), "points": points,
        "ref": tags.get("ref", ""), "source": SOURCE,
    }


def make_water_line(row, geometry, part_index=0):
    tags = row_tags(row, ["name", "waterway", "other_tags"])
    waterway = tags.get("waterway")
    if not waterway:
        return None
    projected = project_geometry(geometry).simplify(0.2, preserve_topology=True)
    points = [[round(x, 1), round(y, 1)] for x, y in projected.coords]
    if len(points) < 2:
        return None
    osm_id = int(row["osm_id"]) if row["osm_id"] is not None else None
    if osm_id is None:
        return None
    return {
        "id": f"canal_{osm_id}_{part_index}", "osm_id": osm_id,
        "name": tags.get("name") or waterway, "name_bn": tags.get("name:bn", ""),
        "kind": waterway, "points": points, "length_m": round(projected.length, 1),
        "width_m": float(number_value(tags.get("width"), 8.0) or 8.0), "source": SOURCE,
    }


def mesh_color(index, roof=False):
    walls = [(197, 180, 154), (185, 133, 104), (141, 165, 164), (208, 194, 165), (156, 140, 122)]
    roofs = [(110, 81, 66), (89, 107, 112), (123, 102, 84), (79, 94, 99)]
    palette = roofs if roof else walls
    return palette[index % len(palette)]


class MeshBuilder:
    """Build an indexed mesh while retaining a building ID for every triangle."""

    def __init__(self):
        self.positions = array("f")
        self.colors = bytearray()
        self.indices = array("I")
        self.building_ids = array("I")

    def add_polygon(self, building_index, rings, height):
        if not rings or not rings["outer"]:
            return
        all_rings = [rings["outer"], *rings["holes"]]
        flat = np.asarray([point for ring in all_rings for point in ring], dtype=np.float64)
        if len(flat) < 3:
            return
        ends = np.asarray(np.cumsum([len(ring) for ring in all_rings]), dtype=np.uint32)
        try:
            triangles = mapbox_earcut.triangulate_float64(flat, ends)
        except Exception:
            return
        top_offset = len(self.positions) // 3
        roof_color = mesh_color(building_index, roof=True)
        wall_color = mesh_color(building_index, roof=False)
        # Top vertices are shared by the roof and the upper side-wall vertices.
        for x, y in flat:
            self.positions.extend((float(x), float(height), float(-y)))
            self.colors.extend(roof_color)
        bottom_offset = len(self.positions) // 3
        for x, y in flat:
            self.positions.extend((float(x), 0.0, float(-y)))
            self.colors.extend(wall_color)
        self.indices.extend(int(top_offset + int(value)) for value in triangles)
        self.building_ids.extend(array("I", [building_index]) * (len(triangles) // 3))
        ring_offset = 0
        for ring in all_rings:
            for index in range(len(ring)):
                next_index = (index + 1) % len(ring)
                top_a = top_offset + ring_offset + index
                top_b = top_offset + ring_offset + next_index
                bottom_a = bottom_offset + ring_offset + index
                bottom_b = bottom_offset + ring_offset + next_index
                self.indices.extend((top_a, bottom_a, top_b, top_b, bottom_a, bottom_b))
                self.building_ids.extend(array("I", [building_index]) * 2)
            ring_offset += len(ring)

    def write(self, path, building_count):
        if not self.indices:
            raise ValueError("No building mesh triangles were generated")
        header = struct.pack("<4sIIII", b"JBM1", 1, len(self.positions) // 3, len(self.indices), building_count)
        with path.open("wb") as handle:
            handle.write(header)
            handle.write(np.asarray(self.positions, dtype="<f4").tobytes())
            handle.write(self.colors)
            handle.write(np.asarray(self.indices, dtype="<u4").tobytes())
            handle.write(np.asarray(self.building_ids, dtype="<u4").tobytes())
        return {
            "vertices": len(self.positions) // 3,
            "triangles": len(self.indices) // 3,
            "bytes": path.stat().st_size,
        }


def compute_bounds(clip_bbox, old_bounds):
    west, south, east, north = clip_bbox
    corners = [project_point(west, south), project_point(west, north), project_point(east, south), project_point(east, north)]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    min_x = min(OLD_BOUNDS["xmin"], old_bounds.get("xmin", OLD_BOUNDS["xmin"]), min(xs)) - 100
    max_x = max(OLD_BOUNDS["xmax"], old_bounds.get("xmax", OLD_BOUNDS["xmax"]), max(xs)) + 100
    min_y = min(OLD_BOUNDS["ymin"], old_bounds.get("ymin", OLD_BOUNDS["ymin"]), min(ys)) - 100
    max_y = max(OLD_BOUNDS["ymax"], old_bounds.get("ymax", OLD_BOUNDS["ymax"]), max(ys)) + 100
    return {
        "xmin": math.floor(min_x / 100) * 100,
        "xmax": math.ceil(max_x / 100) * 100,
        "ymin": math.floor(min_y / 100) * 100,
        "ymax": math.ceil(max_y / 100) * 100,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geopackage", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("jashore_web/public/data"))
    parser.add_argument("--bbox", default=",".join(map(str, DEFAULT_BBOX)), help="west,south,east,north")
    parser.add_argument("--simplify", type=float, default=0.25, help="projected metres; default 0.25")
    parser.add_argument("--skip-mesh", action="store_true")
    args = parser.parse_args()
    try:
        bbox = tuple(float(value) for value in args.bbox.split(","))
        if len(bbox) != 4:
            raise ValueError
    except ValueError:
        parser.error("--bbox must be west,south,east,north")
    if not args.geopackage.exists():
        parser.error(f"GeoPackage not found: {args.geopackage}")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    # Only curated metadata is read from an existing output directory. Geometry
    # layers are always regenerated from the source GeoPackage; merging stale
    # browser data makes repeat runs depend on which files ran previously.
    old_landmarks = read_json(args.output_dir / "landmarks.json", {})
    old_geography = read_json(args.output_dir / "geography.json", {})

    connection = sqlite3.connect(args.geopackage)
    connection.row_factory = sqlite3.Row
    clip = box(*bbox)
    buildings = []
    areas = []
    water_bodies = []
    mesh_polygons = []
    mesh_builder = MeshBuilder()
    stats = {"buildings": 0, "building_parts": 0, "water": 0, "areas": 0, "skipped": 0}

    polygon_columns = ["osm_id", "osm_way_id", "name", "type", "aeroway", "amenity", "admin_level", "barrier", "boundary", "building", "craft", "geological", "historic", "land_area", "landuse", "leisure", "man_made", "military", "natural", "office", "place", "shop", "sport", "tourism", "other_tags"]
    for row in connection.execute("SELECT * FROM multipolygons"):
        try:
            geometry = read_geometry(row["geom"])
            if not geometry.intersects(clip):
                continue
            geometry = geometry.intersection(clip)
            tags = row_tags(row, polygon_columns)
            for part_index, polygon in enumerate(polygon_parts(geometry)):
                rings = polygon_rings(project_geometry(polygon), args.simplify)
                if not rings:
                    stats["skipped"] += 1
                    continue
                projected = rings["geometry"]
                center_x, center_y = centroid_of_rings(rings)
                osm_id, osm_key, osm_type, base_key = identity_for_polygon(row)
                if osm_id is None:
                    stats["skipped"] += 1
                    continue
                part_osm_id = osm_id if part_index == 0 else f"{base_key}_part_{part_index}"
                part_key = osm_key if part_index == 0 else f"{osm_key}_part_{part_index}"
                is_building = tags.get("building") is not None and tags.get("building") not in {"no", "none"}
                is_water = tags.get("natural") == "water" or tags.get("waterway") is not None
                if is_building:
                    category = category_for(tags, tags.get("building") or "building")
                    height, estimated, height_source = building_height(tags, category)
                    name = tags.get("name")
                    entry = {
                        "id": part_key, "osmId": part_osm_id, "osmType": osm_type,
                        "category": category, "buildingType": tags.get("building"),
                        "x": center_x, "y": center_y, "footprint": rings["outer"],
                        "height": height, "heightEstimated": estimated,
                        "areaM2": round(projected.area, 1),
                    }
                    if name:
                        entry["name"] = name
                    if tags.get("name:bn"):
                        entry["nameBn"] = tags["name:bn"]
                    if rings["holes"]:
                        entry["holes"] = rings["holes"]
                    # Keep the provenance even for illustrative defaults. This
                    # prevents an estimated height from being presented as a
                    # surveyed OSM measurement in the downloadable dataset.
                    entry["heightSource"] = height_source
                    compact_tags = {
                        key: value for key, value in tags.items()
                        if key in {"height", "building:levels", "amenity", "leisure", "name:en", "name:bn"}
                    }
                    if compact_tags:
                        entry["tags"] = compact_tags
                    # The primary part keeps the OSM ID for hero matching;
                    # additional parts have stable synthetic IDs.
                    entry_index = len(buildings)
                    buildings.append(entry)
                    mesh_polygons.append((entry_index, rings, height))
                    stats["buildings"] += 1
                    stats["building_parts"] += 1
                elif is_water:
                    water_id = f"water_{osm_id}" if part_index == 0 else f"water_{part_key}"
                    water_bodies.append({
                        "id": water_id, "osm_id": part_osm_id, "name": tags.get("name"),
                        "kind": "pond" if tags.get("natural") == "water" else "water",
                        "area_m2": round(projected.area, 1), "points": rings["outer"],
                        "holes": rings["holes"], "source": SOURCE,
                    })
                    stats["water"] += 1
                else:
                    category = category_for(tags)
                    areas.append({
                        "id": part_key, "osmId": part_osm_id, "osmType": osm_type,
                        "name": tags.get("name"), "nameBn": tags.get("name:bn", ""),
                        "category": category, "x": center_x, "y": center_y,
                        "points": rings["outer"], "holes": rings["holes"],
                        "areaM2": round(projected.area, 1), "tags": tags,
                        "geometryStatus": "BBBike OSM GeoPackage; clipped to requested bbox", "source": SOURCE,
                    })
                    stats["areas"] += 1
        except Exception as error:
            stats["skipped"] += 1
            print(f"Skipped polygon {row['osm_id']}/{row['osm_way_id']}: {error}", file=sys.stderr)

    # Lines: roads and waterways. Each LineString part gets its own stable ID.
    roads = []
    water_lines = []
    for row in connection.execute("SELECT * FROM lines"):
        try:
            geometry = read_geometry(row["geom"])
            if not geometry.intersects(clip):
                continue
            geometry = geometry.intersection(clip)
            tags = row_tags(row, ["name", "highway", "waterway", "other_tags"])
            for part_index, part in enumerate(line_parts(geometry)):
                if tags.get("highway"):
                    road = make_road(row, part, part_index)
                    if road:
                        roads.append(road)
                if tags.get("waterway"):
                    water_line = make_water_line(row, part, part_index)
                    if water_line:
                        water_lines.append(water_line)
        except Exception as error:
            stats["skipped"] += 1
            print(f"Skipped line {row['osm_id']}: {error}", file=sys.stderr)

    # Named points become searchable POIs. They are not automatically given 3D
    # markers; the browser can show them on the map without label clutter.
    points = []
    for row in connection.execute("SELECT * FROM points"):
        try:
            geometry = read_geometry(row["geom"])
            if not clip.covers(geometry):
                continue
            tags = row_tags(row, ["name", "place", "amenity", "shop", "tourism", "historic", "man_made", "other_tags"])
            projected = project_geometry(geometry)
            osm_id = int(row["osm_id"]) if row["osm_id"] is not None else None
            if osm_id is None:
                continue
            points.append({
                "id": f"osm_node_{osm_id}", "osm_id": osm_id, "osm_type": "node",
                "name": tags.get("name"), "name_en": tags.get("name:en", ""),
                "name_bn": tags.get("name:bn", ""), "category": category_for(tags, tags.get("place") or "poi"),
                "place": tags.get("place"), "x": round(projected.x, 1), "y": round(projected.y, 1),
                "footprint": None, "hero": False, "hero_style": None,
                "showMarker": False, "tags": tags, "source": SOURCE,
            })
        except Exception as error:
            stats["skipped"] += 1
            print(f"Skipped point {row['osm_id']}: {error}", file=sys.stderr)

    # Use only this extract for geometry. In particular, do not union old water
    # bodies into a fresh extract: IDs and coverage can change between BBBike
    # downloads and repeat runs would silently retain stale polygons.
    buildings_payload = {
        "source": SOURCE,
        "heightNote": "Footprints come from OSM. Height tags are used when present; building:levels and missing heights are explicitly marked as estimates. Facade/roof details remain illustrative.",
        "coverageNote": f"{len(buildings)} building polygon parts in the requested Jashore bbox; not a survey.",
        "buildings": buildings,
    }
    area_features = areas
    areas_payload = {
        "source": SOURCE,
        "coverageNote": "OSM area polygons from the requested BBBike GeoPackage bbox; not a complete survey.",
        "count": len(area_features), "features": area_features,
    }
    road_features = roads
    roads_payload = {"roads": road_features, "source": SOURCE}
    body_features = water_bodies
    canal_features = [line for line in water_lines if line.get("kind") != "river"]
    river = next((line for line in water_lines if line.get("kind") == "river"), None)
    water_payload = {
        "river": river, "canals": canal_features, "waterbodies": body_features,
        "bridge_hints": [],
    }

    # Update curated heroes from any matching OSM point, area, or building.
    # A point-only place must not inherit an old procedural building height or
    # footprint. Secondary places are regenerated from this extract as well.
    heroes = [dict(hero) for hero in old_landmarks.get("heroes", [])]
    secondary = []

    def identity_keys(entry):
        keys = set()
        for field in ("osmId", "osm_id", "id"):
            value = entry.get(field)
            if value is not None and str(value):
                keys.add(str(value))
        osm_type = str(entry.get("osmType", entry.get("osm_type", ""))).lower()
        raw_id = entry.get("osmId", entry.get("osm_id"))
        if raw_id is not None and str(raw_id):
            if osm_type == "node" or str(entry.get("id", "")).startswith("osm_node_"):
                keys.add(f"osm_node_{raw_id}")
            elif osm_type == "relation" or str(raw_id).startswith("relation_"):
                keys.add(f"osm_relation_{str(raw_id).removeprefix('relation_')}")
            else:
                keys.add(f"osm_way_{raw_id}")
        return keys

    place_by_id = {}
    # Buildings have priority if an extract exposes more than one representation
    # of the same OSM object.
    for collection in (buildings, area_features, points):
        for entry in collection:
            for key in identity_keys(entry):
                place_by_id.setdefault(key, entry)
    place_by_name = {}
    for collection in (buildings, area_features, points):
        for entry in collection:
            name = str(entry.get("name", "")).strip().lower()
            if name:
                place_by_name.setdefault(name, entry)

    for hero in heroes:
        candidates = [place_by_id.get(str(hero.get("osm_id")))] if hero.get("osm_id") is not None else []
        for key in identity_keys(hero):
            candidate = place_by_id.get(key)
            if candidate:
                candidates.append(candidate)
        if not any(candidate for candidate in candidates if candidate) and hero.get("name"):
            candidate = place_by_name.get(str(hero["name"]).strip().lower())
            if candidate:
                candidates.append(candidate)
        match = next((candidate for candidate in candidates if candidate), None)
        if not match:
            # Keep an explicitly approximate curated marker, but never turn it
            # into a factual building footprint.
            hero["dataStatus"] = hero.get("dataStatus") or "Curated approximate marker; no matching OSM footprint"
            hero["source"] = hero.get("source") or "Curated marker; not survey data"
            continue
        hero["osm_id"] = match.get("osmId", match.get("osm_id", hero.get("osm_id")))
        hero["osm_type"] = match.get("osmType", match.get("osm_type", "way"))
        hero["sourceName"] = match.get("name")
        hero["sourceCategory"] = match.get("category")
        hero["x"] = match.get("x")
        hero["y"] = match.get("y")
        if match.get("footprint") or match.get("points"):
            hero["footprint"] = match.get("footprint") or match.get("points")
            hero["holes"] = match.get("holes", [])
            hero["source"] = SOURCE
            if match.get("height") is not None:
                hero["height"] = match["height"]
                hero["heightEstimated"] = match.get("heightEstimated", True)
                hero["dataStatus"] = match.get("heightSource", "OSM footprint; height estimated")
            else:
                hero.pop("height", None)
                hero["heightEstimated"] = False
                hero["dataStatus"] = "OSM area polygon; no building height"
        else:
            hero["footprint"] = None
            hero["holes"] = []
            hero.pop("height", None)
            hero["heightEstimated"] = False
            hero["source"] = SOURCE
            hero["dataStatus"] = "OSM point; no mapped building footprint"

    existing_secondary = set()
    for point in points:
        if point.get("name") and point["id"] not in existing_secondary:
            secondary.append(point)
            existing_secondary.add(point["id"])
    for area in area_features:
        if area.get("name") and area["id"] not in existing_secondary:
            secondary.append({
                "id": area["id"], "osm_id": area.get("osmId"), "osm_type": area.get("osmType", "way"),
                "name": area["name"], "name_bn": area.get("nameBn", ""), "category": area.get("category", "area"),
                "x": area.get("x", area["points"][0][0]), "y": area.get("y", area["points"][0][1]),
                "footprint": area["points"], "holes": area.get("holes", []),
                "hero": False, "hero_style": None, "showMarker": False,
                "source": SOURCE, "geometryStatus": area.get("geometryStatus"),
            })
            existing_secondary.add(area["id"])
    landmarks_payload = {"heroes": heroes, "secondary": secondary, "districts": old_landmarks.get("districts", [])}

    # Do not feed a previous output's bounds back into the next run. Otherwise
    # every repeat adds another 100 m padding and makes the dataset non-deterministic.
    bounds = compute_bounds(bbox, OLD_BOUNDS)
    geography = dict(old_geography)
    geography["bounds"] = bounds
    geography["projection"] = {
        "lat0": LAT0, "lon0": LON0, "m_per_deg_lat": M_PER_DEG_LAT,
        "m_per_deg_lon": round(M_PER_DEG_LON, 3), "unit": "metre",
    }
    geography["attribution"] = SOURCE
    geography["coverageNote"] = "Requested BBBike bbox clipped; curated legacy landmarks retained where present."

    write_json(args.output_dir / "buildings.json", buildings_payload)
    write_json(args.output_dir / "areas.json", areas_payload)
    write_json(args.output_dir / "roads.json", roads_payload)
    write_json(args.output_dir / "water.json", water_payload)
    write_json(args.output_dir / "landmarks.json", landmarks_payload)
    write_json(args.output_dir / "geography.json", geography)

    mesh_stats = None
    if not args.skip_mesh:
        for entry_index, rings, height in mesh_polygons:
            mesh_builder.add_polygon(entry_index, rings, height)
        mesh_stats = mesh_builder.write(args.output_dir / "buildings_mesh.bin", len(buildings))

    stats.update({
        "output_buildings": len(buildings), "output_areas": len(area_features),
        "output_roads": len(road_features), "output_waterbodies": len(body_features),
        "output_points": len(points), "output_secondary": len(secondary),
        "bounds": bounds, "mesh": mesh_stats,
    })
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    connection.close()


if __name__ == "__main__":
    main()
