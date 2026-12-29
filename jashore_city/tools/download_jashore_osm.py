#!/usr/bin/env python3
"""Download Jashore OSM layers into one geometry-rich JSON file.

Uses only Python's standard library. Overpass requests are split into bounded
 tiles to reduce timeouts; elements are deduplicated and saved after every tile.

Usage:
    python download_jashore_osm.py
    python download_jashore_osm.py --tiles 6 --output jashore_osm_full.json
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ENDPOINT = "https://overpass-api.de/api/interpreter"
DEFAULT_BBOX = (23.10, 89.15, 23.22, 89.27)  # south, west, north, east
TAGS = (
    "building", "highway", "natural", "waterway", "leisure", "landuse",
    "aeroway", "amenity", "shop", "tourism", "historic", "railway", "place",
)


def make_tiles(bbox, count):
    south, west, north, east = bbox
    # A tiny overlap prevents features on tile boundaries being missed.
    pad = 0.0005
    for row in range(count):
        for column in range(count):
            tile_south = south + (north - south) * row / count
            tile_north = south + (north - south) * (row + 1) / count
            tile_west = west + (east - west) * column / count
            tile_east = west + (east - west) * (column + 1) / count
            yield (
                max(south, tile_south - pad), max(west, tile_west - pad),
                min(north, tile_north + pad), min(east, tile_east + pad),
            )


def make_query(bbox):
    south, west, north, east = bbox
    area = f"({south:.7f},{west:.7f},{north:.7f},{east:.7f})"
    selectors = "\n".join(f'  nwr["{tag}"]{area};' for tag in TAGS)
    return f"[out:json][timeout:180];\n(\n{selectors}\n);\nout geom;"


def fetch_tile(bbox):
    query = make_query(bbox)
    body = urlencode({"data": query}).encode("utf-8")
    last_error = None
    for attempt in range(4):
        try:
            request = Request(
                ENDPOINT,
                data=body,
                headers={
                    "User-Agent": "Jashore-OSM-data-preparer/1.0",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            with urlopen(request, timeout=180) as response:
                payload = json.load(response)
            if not isinstance(payload.get("elements"), list):
                raise ValueError(payload.get("remark") or "Overpass returned no elements")
            return payload["elements"]
        except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Overpass failed for {bbox}: {last_error}")


def write_payload(path, elements, bbox, completed, total):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 0.6,
        "generator": "Jashore OSM tiling downloader",
        "osm3s": {
            "timestamp_osm_base": datetime.now(timezone.utc).isoformat(),
            "copyright": "The data included in this document is from www.openstreetmap.org. ODbL 1.0.",
        },
        "metadata": {
            "source": ENDPOINT,
            "bbox_south_west_north_east": bbox,
            "tiles_completed": completed,
            "tiles_total": total,
            "note": "Geometry-rich OSM extract; not a survey. Keep this file for provenance.",
        },
        "elements": list(elements.values()),
    }
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("jashore_osm_full.json"))
    parser.add_argument("--tiles", type=int, default=4, help="grid size; 4 means 16 requests")
    parser.add_argument("--bbox", default=",".join(map(str, DEFAULT_BBOX)), help="south,west,north,east")
    args = parser.parse_args()
    if args.tiles < 1 or args.tiles > 12:
        parser.error("--tiles must be between 1 and 12")
    try:
        bbox = tuple(float(value) for value in args.bbox.split(","))
        if len(bbox) != 4:
            raise ValueError
    except ValueError:
        parser.error("--bbox must contain four numbers: south,west,north,east")

    tiles = list(make_tiles(bbox, args.tiles))
    elements = {}
    completed = 0
    for index, tile in enumerate(tiles, start=1):
        print(f"[{index}/{len(tiles)}] downloading {tile}", flush=True)
        for element in fetch_tile(tile):
            key = (element.get("type"), element.get("id"))
            elements[key] = element
        completed = index
        write_payload(args.output, elements, bbox, completed, len(tiles))
        print(f"  saved {len(elements)} unique elements", flush=True)
        time.sleep(1.2)  # Be polite to the public Overpass service.
    print(f"Done: {args.output.resolve()} ({len(elements)} elements)")


if __name__ == "__main__":
    main()
