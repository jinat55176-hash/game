#!/usr/bin/env python3
"""Export mapped OSM area ways for the browser map.

The source extract contains area ways for schools, parks, worship grounds and an
aerodrome in addition to its building-tagged ways.  This script preserves those
polygons and their provenance; it does not invent parcels or building heights.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAT0 = 23.1650
LON0 = 89.2100
M_PER_DEG_LAT = 110574.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))


def project(point: dict) -> list[float]:
    return [
        round((float(point["lon"]) - LON0) * M_PER_DEG_LON, 1),
        round((float(point["lat"]) - LAT0) * M_PER_DEG_LAT, 1),
    ]


def area(points: list[list[float]]) -> float:
    return abs(sum(
        a[0] * b[1] - b[0] * a[1]
        for a, b in zip(points, points[1:] + points[:1])
    )) * 0.5


def category(tags: dict) -> str:
    # The mapped Town Hall Maydan way is tagged leisure=park in the source;
    # keep that tag but use a civic/open-ground presentation category.
    if "town hall maydan" in tags.get("name", "").lower():
        return "civic"
    if tags.get("aeroway") == "aerodrome":
        return "airport"
    if tags.get("leisure") in {"park", "garden", "pitch", "playground", "stadium"}:
        return "park" if tags["leisure"] != "pitch" else "sports"
    if tags.get("amenity") in {"school", "college", "university"}:
        return "education"
    if tags.get("amenity") == "place_of_worship":
        return "worship"
    if tags.get("amenity") in {"marketplace", "bus_station"}:
        return "market" if tags["amenity"] == "marketplace" else "transport"
    if tags.get("amenity") in {"hospital", "clinic"}:
        return "hospital"
    if tags.get("tourism") in {"attraction", "museum", "zoo"}:
        return "attraction"
    if tags.get("landuse"):
        return "landuse"
    return "area"


def keep_way(tags: dict) -> bool:
    if tags.get("building") or tags.get("natural") == "water" or tags.get("waterway"):
        return False
    if tags.get("aeroway") == "aerodrome":
        return True
    if tags.get("leisure") in {"park", "garden", "pitch", "playground", "stadium"}:
        return True
    if tags.get("amenity") in {
        "school", "college", "university", "place_of_worship", "marketplace",
        "bus_station", "hospital", "clinic", "townhall", "library",
    }:
        return True
    if tags.get("tourism") in {"attraction", "museum", "zoo"}:
        return True
    return bool(tags.get("landuse"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=ROOT / "jashore_city/data/osm_jashore_extract.json")
    parser.add_argument("--output", type=Path, default=ROOT / "jashore_web/public/data/areas.json")
    args = parser.parse_args()
    raw = json.loads(args.raw.read_text(encoding="utf-8"))
    features = []
    seen = set()
    for element in raw.get("elements", []):
        if element.get("type") != "way" or element.get("id") in seen:
            continue
        tags = element.get("tags", {})
        geometry = element.get("geometry") or []
        if len(geometry) < 4 or not keep_way(tags):
            continue
        points = [project(point) for point in geometry]
        if math.dist(points[0], points[-1]) > 0.2:
            continue
        points.pop()  # Shape/LineLoop closes the ring explicitly.
        if len(points) < 3 or area(points) < 20:
            continue
        seen.add(element["id"])
        features.append({
            "id": f"osm_way_{element['id']}",
            "osmId": element["id"],
            "name": tags.get("name", ""),
            "nameBn": tags.get("name:bn", tags.get("name_bn", "")),
            "category": category(tags),
            "points": points,
            "areaM2": round(area(points), 1),
            "tags": {key: value for key, value in tags.items() if key in {
                "amenity", "leisure", "landuse", "aeroway", "tourism", "religion",
            }},
            "geometryStatus": "mapped OSM way",
            "source": "OpenStreetMap contributors, ODbL 1.0",
        })
    features.sort(key=lambda item: item["osmId"])
    payload = {
        "source": "OpenStreetMap contributors, ODbL 1.0",
        "coverageNote": "Mapped area ways in the supplied extract only. This is not a complete city survey.",
        "count": len(features),
        "features": features,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(features)} mapped area polygons to {args.output}")


if __name__ == "__main__":
    main()
