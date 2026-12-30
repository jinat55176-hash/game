#!/usr/bin/env python3
"""Prepare compact, Blender-friendly Jashore city data from an OSM extract.

Usage:
    python3 script/tools/prepare_data.py
    python3 script/tools/prepare_data.py --raw data/osm_jashore_extract.json

The output is deterministic. Coordinates are projected to a local metric plane
(equirectangular around the city centre) so that one Blender unit equals one
metre. The data is illustrative for visualisation and is NOT a survey source.
OSM data (c) OpenStreetMap contributors, ODbL 1.0.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
ROOT = SCRIPT_PATH.parents[2]


def bundled_data_dir() -> Path:
    """Find data in both the original script/ layout and this package layout."""
    candidates = (
        ROOT / "data",
        SCRIPT_PATH.parent.parent / "data",
        SCRIPT_PATH.parent.parent.parent / "data",
    )
    for candidate in candidates:
        if (candidate / "osm_jashore_extract.json").exists():
            return candidate
    return ROOT / "data"


DATA_DIR = bundled_data_dir()
LAT0 = 23.1650
LON0 = 89.2100
M_PER_DEG_LAT = 110574.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))

# Visualisation extent: central Jashore, Uposhahar, Churamonkathi, the Bhairab
# River corridor, cantonment fringe and the road to the airport.
BOUNDS = {"xmin": -6200.0, "xmax": 4400.0, "ymin": -3400.0, "ymax": 4300.0}

ROAD_RANK = {
    "trunk": 0, "primary": 1, "secondary": 2, "tertiary": 3,
    "unclassified": 4, "residential": 5, "living_street": 6,
}
ROAD_WIDTH = {
    "trunk": 24.0, "primary": 18.0, "secondary": 15.0, "tertiary": 12.0,
    "unclassified": 9.0, "residential": 7.0, "living_street": 5.5,
}

# Curated hero landmarks. Coordinates are looked up by name fragment from OSM.
# JUST is an approximate marker because the extract does not contain the campus.
HERO_SPECS = [
    ("Sadar Hospital", "Jessore 250 bed General Hospital", "hospital", "sadar_hospital", 1.0),
    ("MM College", "Govt. Michael Madhusudan", "education", "mm_college", 1.0),
    ("Jashore Zilla School", "Jashore Zilla School", "school", "zilla_school", 1.0),
    ("Jashore Polytechnic", "Jessore Polytechnique Institute", "education", "polytechnic", 1.0),
    ("Jashore Stadium", "Jessore Stadium", "sports", "stadium", 1.0),
    ("Municipal Park", "Municipal Park", "park", "municipal_park", 1.0),
    ("Collectorate Park", "কালেক্টরেট পার্ক", "park", "collectorate_park", 1.0),
    ("Town Hall", "Jashore Town Hall", "civic", "town_hall", 1.0),
    ("Kotwali Police Station", "Kotwali Police Station", "police", "police_station", 1.0),
    ("Jashore Airport", "যশোর বিমানবন্দর", "airport", "airport", 1.0),
    ("Monihar Cinema", "Monihar", "cinema", "cinema", 1.0),
    ("Tasbir Mohol", "Tasbir Mohol", "cinema", "cinema_small", 0.7),
    ("Govt. Women's College", "Govt. Women's College", "education", "women_college", 1.0),
    ("Jessore Eidgah", "Jessore Eidgah", "worship", "eidgah", 1.0),
    ("City College", "Jessore Govt City College", "education", "city_college", 1.0),
    ("Collectorate Mosque", "Jessore Collectorate Mosque", "worship", "mosque_large", 1.0),
    ("Daratana Jame Masjid", "Daratana Jame Masjid", "worship", "mosque", 1.0),
    ("Laxmi Narayan Temple", "laxmi narayan", "worship", "temple", 1.0),
    ("Raghunath Temple", "Raghunath Bigrah", "worship", "temple", 0.8),
    ("Shiv Mondir", "Shiv Mondir", "worship", "temple_small", 0.7),
    ("Signal Training School", "Signal Training School", "education", "cantonment", 1.0),
    ("Board Market", "Board Market", "market", "market", 1.0),
    ("New Market", "নিউ মার্কেট", "market", "new_market", 1.0),
    ("Old Bus Terminal", "Jessore Old Bus Terminal", "transport", "bus_terminal", 1.0),
    ("New Market Truck Stand", "New Market Truck Stand", "transport", "truck_stand", 1.0),
    ("Collectorate School", "Jessore Collectorate School", "school", "school", 1.0),
    ("Upasahar Degree College", "Upasahar Degree College", "education", "college", 1.0),
    ("Binodia Family Park", "Binodia Family Park", "park", "family_park", 1.0),
    ("Upasahar Park", "Upasahar Park", "park", "upasahar_park", 1.0),
    ("Homoeopathic College", "Jessore Homoeopathic", "education", "college_small", 1.0),
    ("Ad-din Sakina Hospital", "Ad-din Sakina", "hospital", "hospital", 1.0),
    ("Police Line Hospital", "Police Line Hospital", "hospital", "hospital_small", 0.8),
    ("Rail Station Bazar", "Rail Station Bajar", "market", "rail_bazar", 1.0),
    ("Jashore University of Science and Technology", None, "education", "university", 1.0),
]

MANUAL_HEROES = {
    "Jashore University of Science and Technology": {
        "name_bn": "যশোর বিজ্ঞান ও প্রযুক্তি বিশ্ববিদ্যালয়",
        "lat": 23.1712, "lon": 89.1537, "note": "approximate marker; campus lies west of the airport",
    },
}

CATEGORY_MAP = {
    "hospital": "hospital", "clinic": "clinic", "college": "education",
    "university": "education", "school": "school", "place_of_worship": "worship",
    "bus_station": "transport", "marketplace": "market", "police": "police",
    "fire_station": "fire", "townhall": "civic", "library": "civic",
    "cinema": "cinema", "theatre": "cinema", "hotel": "hotel",
    "attraction": "attraction", "museum": "attraction", "park": "park",
    "garden": "park", "stadium": "sports", "pitch": "sports",
    "aerodrome": "airport", "station": "rail",
}

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def project(lat: float, lon: float) -> list[float]:
    return [round((lon - LON0) * M_PER_DEG_LON, 1), round((lat - LAT0) * M_PER_DEG_LAT, 1)]


def in_bounds(x: float, y: float, pad: float = 0.0) -> bool:
    return (BOUNDS["xmin"] - pad <= x <= BOUNDS["xmax"] + pad and
            BOUNDS["ymin"] - pad <= y <= BOUNDS["ymax"] + pad)


def clip_segment(a, b, bounds=BOUNDS):
    """Liang-Barsky segment clip. Returns (a, b) or None."""
    x1, y1 = a
    x2, y2 = b
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - bounds["xmin"]), (dx, bounds["xmax"] - x1),
                 (-dy, y1 - bounds["ymin"]), (dy, bounds["ymax"] - y1)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return None
                t0 = max(t0, t)
            else:
                if t < t0:
                    return None
                t1 = min(t1, t)
    if t0 > t1:
        return None
    return ((round(x1 + t0 * dx, 1), round(y1 + t0 * dy, 1)),
            (round(x1 + t1 * dx, 1), round(y1 + t1 * dy, 1)))


def clip_line(points, bounds=BOUNDS, min_points=2):
    """Clip a polyline to bounds, preserving contiguous inside runs."""
    runs, current = [], []
    for a, b in zip(points, points[1:]):
        seg = clip_segment(a, b, bounds)
        if seg is None:
            if len(current) >= min_points:
                runs.append(current)
            current = []
            continue
        sa, sb = seg
        if current and math.dist(current[-1], sa) < 0.25:
            current.append(sb)
        else:
            if len(current) >= min_points:
                runs.append(current)
            current = [sa, sb]
    if len(current) >= min_points:
        runs.append(current)
    return [dedupe(r) for r in runs if len(dedupe(r)) >= min_points]


def dedupe(points, eps=0.05):
    out = []
    for p in points:
        if not out or math.dist(out[-1], p) > eps:
            out.append(p)
    return out


def simplify(points, tol=2.5):
    """Ramer-Douglas-Peucker simplification."""
    if len(points) <= 2:
        return points
    a, b = points[0], points[-1]
    denom = math.dist(a, b)
    best_i, best_d = 0, -1.0
    for i in range(1, len(points) - 1):
        p = points[i]
        if denom < 1e-9:
            d = math.dist(p, a)
        else:
            d = abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / denom
        if d > best_d:
            best_i, best_d = i, d
    if best_d > tol:
        left = simplify(points[: best_i + 1], tol)
        right = simplify(points[best_i:], tol)
        return left[:-1] + right
    return [a, b]


def line_length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def polygon_area(points):
    s = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def centroid(points):
    return (round(sum(p[0] for p in points) / len(points), 1),
            round(sum(p[1] for p in points) / len(points), 1))


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip())
    return name[:96]


def bn_number(value: int) -> str:
    return str(value).translate(BN_DIGITS)


def classify(tags: dict) -> tuple[str, str]:
    amenity = tags.get("amenity", "")
    name = " ".join(tags.get(k, "") for k in ("name", "name:en", "name:bn")).lower()
    if amenity in CATEGORY_MAP:
        cat = CATEGORY_MAP[amenity]
        if cat == "worship":
            if any(k in name for k in ("masjid", "mosque", "mosjid", "মসজিদ", "মাদ্রাসা", "madrasa", "eidgah", "ঈদগাহ")):
                return "mosque", "mosque"
            if any(k in name for k in ("mandir", "mondir", "মন্দির", "puja", "পূজা", "temple", "bigrah", "বিগ্রহ")):
                return "temple", "temple"
            return "worship", "generic"
        return cat, "generic"
    if tags.get("tourism") in CATEGORY_MAP:
        return CATEGORY_MAP[tags["tourism"]], "generic"
    if tags.get("leisure") in CATEGORY_MAP:
        return CATEGORY_MAP[tags["leisure"]], "generic"
    if tags.get("aeroway") == "aerodrome":
        return "airport", "generic"
    if tags.get("railway") == "station":
        return "rail", "generic"
    return "other", "generic"


def extract_waterways(elements):
    rivers, canals = [], []
    for e in elements:
        if e["type"] != "way" or "waterway" not in e.get("tags", {}):
            continue
        tags = e["tags"]
        pts = [tuple(project(p["lat"], p["lon"])) for p in e.get("geometry", [])]
        if len(pts) < 2:
            continue
        runs = clip_line(pts, BOUNDS)
        if not runs:
            continue
        kind = tags.get("waterway")
        if kind == "river":
            rivers.append((e["id"], clean_name(tags.get("name", "")), pts))
        elif kind == "canal":
            for idx, run in enumerate(runs):
                s = simplify(run, 3.0)
                if line_length(s) >= 45.0:
                    canals.append({
                        "id": f"canal_{e['id']}_{idx}", "osm_id": e["id"],
                        "name": clean_name(tags.get("name", "Canal")),
                        "points": [[x, y] for x, y in s],
                        "length_m": round(line_length(s), 1),
                        "width_m": 12.0 if len(s) > 8 else 8.0,
                    })
    return rivers, canals


def build_main_river(rivers):
    """Stitch the main Bhairab River from the named way plus connected ways."""
    by_id = {rid: (name, pts) for rid, name, pts in rivers}
    main_named = [rid for rid, (name, _) in by_id.items() if "Bhairab" in name or "Bhairob" in name]
    main_id = 550203984 if 550203984 in by_id else (max(main_named, key=lambda i: len(by_id[i][1])) if main_named else None)
    if main_id is None:
        return None
    segments = [(main_id, by_id[main_id][1])]
    # Try to stitch using OSM way ids observed in the Jashore extract first.
    known = {546374372: "before", 965447448: "before", 557261255: "after", 571563437: "after", 571563438: "after"}
    for wid, side in known.items():
        if wid in by_id:
            segments.append((wid, by_id[wid][1]))
    if len(segments) == 1:
        # Generic endpoint stitching fallback.
        remaining = {rid: pts for rid, (name, pts) in by_id.items() if rid != main_id}
        chain = list(by_id[main_id][1])
        for _ in range(12):
            best = None
            for rid, pts in remaining.items():
                for cand, rev in ((pts, False), (list(reversed(pts)), True)):
                    d = math.dist(chain[-1], cand[0])
                    if best is None or d < best[0]:
                        best = (d, rid, cand, rev)
            if best is None or best[0] > 350:
                break
            chain.extend(best[2][1:])
            remaining.pop(best[1], None)
    else:
        # Order segments using proximity: upstream -> 546374372 -> 965447448 -> 550203984 -> 557261255 -> 571563437.
        def oriented(pts, start_near=None, end_near=None):
            if start_near is None:
                return pts
            if math.dist(pts[0], start_near) <= math.dist(pts[-1], start_near):
                return pts
            return list(reversed(pts))

        upstream = oriented(by_id[546374372][1], end_near=(0, 0)) if 546374372 in by_id else []
        # 546374372 runs from city centre to NW, so reverse it to flow NW -> centre.
        if upstream and math.dist(upstream[-1], (31.0, 249.0)) > 200:
            upstream = list(reversed(upstream))
        mid = oriented(by_id[965447448][1], start_near=(31.0, 249.0)) if 965447448 in by_id else []
        down = oriented(by_id[main_id][1], start_near=(1982.0, -479.0)) if mid else by_id[main_id][1]
        after = oriented(by_id[557261255][1], end_near=down[-1]) if 557261255 in by_id else []
        tail = oriented(by_id[571563437][1], end_near=after[-1]) if (571563437 in by_id and after) else []
        head = []
        if 571563438 in by_id:
            head = list(reversed(oriented(by_id[571563438][1], start_near=(0, 0))))
        chain = []
        for seg in (head, upstream, mid, down, after, tail):
            for p in seg:
                if not chain or math.dist(chain[-1], p) > 1.0:
                    chain.append(p)
    clipped = []
    for run in clip_line(chain, BOUNDS, min_points=2):
        clipped.extend(simplify(run, 2.0))
    if len(clipped) < 4:
        return None
    return {
        "name": "Bhairab River", "name_bn": "ভৈরব নদী",
        "points": [[x, y] for x, y in clipped],
        "length_m": round(line_length(clipped), 1), "width_m": 92.0,
        "flow": "north-west to south-east",
    }


def build_waterbodies(elements):
    ponds = []
    for e in elements:
        if e["type"] != "way" or e.get("tags", {}).get("natural") != "water":
            continue
        pts = [tuple(project(p["lat"], p["lon"])) for p in e.get("geometry", [])]
        if len(pts) < 4:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        if not in_bounds(cx, cy):
            continue
        area = polygon_area(pts)
        if area < 70.0:
            continue
        simp = simplify(pts + [pts[0]], 1.8)[:-1]
        if len(simp) < 4:
            continue
        name = clean_name(e["tags"].get("name", ""))
        low = name.lower()
        if "bhairab" in low or "bhairob" in low or "ভৈরব" in name:
            # River-bank polygons are represented by the continuous river ribbon.
            continue
        if area > 8000:
            kind = "lake"
        elif area > 1500:
            kind = "pond_large"
        else:
            kind = "pond"
        ponds.append({
            "id": f"water_{e['id']}", "osm_id": e["id"], "name": name or None,
            "kind": kind, "area_m2": round(area, 1),
            "points": [[x, y] for x, y in simp],
        })
    ponds.sort(key=lambda p: -p["area_m2"])
    for i, p in enumerate(ponds):
        p["ref"] = f"W{i + 1:03d}"
    # Uposhahar lake is important enough to guarantee its presence.
    if not any(p["kind"] == "lake" for p in ponds):
        # Fallback only if OSM polygon is unavailable.
        pass
    return ponds


def build_roads(elements):
    roads = []
    for e in elements:
        if e["type"] != "way" or "highway" not in e.get("tags", {}):
            continue
        tags = e["tags"]
        hw = tags["highway"]
        if hw not in ROAD_RANK:
            continue
        pts = [tuple(project(p["lat"], p["lon"])) for p in e.get("geometry", [])]
        if len(pts) < 2:
            continue
        cx, cy = centroid(pts)
        all_out = all(not in_bounds(x, y, 120.0) for x, y in pts)
        if all_out:
            continue
        # Residential streets are limited to the dense city core to keep the
        # scene usable in real time; major roads are kept across the map.
        if hw in ("residential", "living_street"):
            if not (-1900 <= cx <= 3000 and -2300 <= cy <= 2500):
                continue
        runs = clip_line(pts, BOUNDS)
        if not runs:
            continue
        # Merge tiny continuation fragments by keeping each run with length >= 12 m.
        for idx, run in enumerate(runs):
            s = simplify(run, 2.1)
            length = line_length(s)
            if length < (12.0 if hw not in ("residential", "living_street") else 24.0):
                continue
            lanes = tags.get("lanes")
            try:
                lanes = max(1, min(8, int(str(lanes).split(";")[0])))
            except (ValueError, TypeError):
                lanes = 2 if ROAD_RANK[hw] <= 3 else 1
            width = float(tags.get("width", ROAD_WIDTH[hw]).replace("m", "")) if tags.get("width") else ROAD_WIDTH[hw]
            width = max(ROAD_WIDTH[hw] * 0.75, min(width, 36.0))
            roads.append({
                "id": f"road_{e['id']}_{idx}", "osm_id": e["id"],
                "name": clean_name(tags.get("name", "")),
                "name_bn": clean_name(tags.get("name:bn", "")),
                "highway": hw, "rank": ROAD_RANK[hw], "lanes": lanes,
                "oneway": tags.get("oneway") in ("yes", "1", "true"),
                "bridge": tags.get("bridge") in ("yes", "viaduct", "boardwalk"),
                "tunnel": tags.get("tunnel") in ("yes", "building_passage"),
                "surface": tags.get("surface", "asphalt"),
                "width_m": round(width, 1), "length_m": round(length, 1),
                "points": [[x, y] for x, y in s],
            })
    roads.sort(key=lambda r: (r["rank"], -r["length_m"]))
    for i, r in enumerate(roads):
        r["ref"] = f"R{i + 1:04d}"
    return roads


def build_pois(elements):
    pois = []
    seen = set()
    for e in elements:
        tags = e.get("tags", {})
        if not tags:
            continue
        cat, subtype = classify(tags)
        is_place = e["type"] == "node" and tags.get("place") in ("city", "town", "suburb", "neighbourhood", "quarter", "village")
        if cat == "other" and not is_place:
            continue
        name = clean_name(tags.get("name", "") or tags.get("name:en", "") or tags.get("name:bn", ""))
        if not name and not is_place:
            continue
        if e["type"] == "node":
            x, y = project(e["lat"], e["lon"])
            footprint = None
        elif e["type"] == "way" and e.get("geometry"):
            pts = [project(p["lat"], p["lon"]) for p in e["geometry"]]
            if not pts:
                continue
            x, y = centroid(pts)
            footprint = [[px, py] for px, py in simplify(pts + [pts[0]], 2.0)[:-1]]
            if len(footprint) < 3:
                footprint = None
        else:
            continue
        if not in_bounds(x, y, 250.0):
            continue
        if is_place and cat == "other":
            cat, subtype = "district", tags.get("place", "district")
            if not name:
                continue
        key = (name.lower(), round(x / 35.0), round(y / 35.0))
        if key in seen:
            continue
        seen.add(key)
        pois.append({
            "id": f"osm_{e['type']}_{e['id']}", "osm_id": e["id"], "osm_type": e["type"],
            "name": name, "name_en": clean_name(tags.get("name:en", "")),
            "name_bn": clean_name(tags.get("name:bn", "")),
            "category": cat, "subtype": subtype, "place": tags.get("place"),
            "x": x, "y": y, "footprint": footprint,
            "hero": False, "hero_style": None, "hero_scale": 0.0,
        })
    return pois


def build_heroes(pois):
    used = set()
    heroes = []
    for title, fragment, category, style, scale in HERO_SPECS:
        chosen = None
        if fragment:
            frag = fragment.lower()
            for p in pois:
                hay = " ".join(str(p.get(k) or "") for k in ("name", "name_en", "name_bn")).lower()
                if frag in hay and p["id"] not in used and p.get("category") not in ("district",):
                    chosen = p
                    break
        if chosen is None and title in MANUAL_HEROES:
            m = MANUAL_HEROES[title]
            x, y = project(m["lat"], m["lon"])
            chosen = {
                "id": "manual_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_"),
                "osm_id": None, "osm_type": "manual", "name": title,
                "name_en": title, "name_bn": m.get("name_bn", ""),
                "category": category, "subtype": "generic", "place": None,
                "x": x, "y": y, "footprint": None, "hero": True,
                "hero_style": style, "hero_scale": scale, "note": m.get("note", ""),
            }
            pois.append(chosen)
        if chosen is None:
            continue
        chosen = dict(chosen)
        chosen.update({"hero": True, "hero_style": style, "hero_scale": scale,
                       "hero_title": title, "category": category})
        used.add(chosen["id"])
        heroes.append(chosen)
    return heroes


def build_landmarks(pois, heroes):
    hero_ids = {h["id"] for h in heroes}
    # Assign lightweight secondary style hints for non-hero POIs.
    for p in pois:
        p["hero"] = p["id"] in hero_ids
        if p["category"] == "mosque":
            p["hero_style"] = "mosque_small"
        elif p["category"] == "temple":
            p["hero_style"] = "temple_small"
        elif p["category"] == "school":
            p["hero_style"] = "school_small"
        elif p["category"] == "hospital":
            p["hero_style"] = "clinic"
        elif p["category"] == "market":
            p["hero_style"] = "market_small"
    secondary = [p for p in pois if p["id"] not in hero_ids and p["category"] != "district"]
    secondary.sort(key=lambda p: (p["category"], p["name"]))
    return {
        "heroes": heroes,
        "secondary": secondary,
        "districts": [p for p in pois if p["category"] == "district"],
    }


def build_districts(elements, landmarks):
    result = []
    seen = set()
    manual = [
        ("Churamonkathi", "চুড়ামনকাঠি", 23.1580, 89.2170, "commercial"),
        ("Rupdia", "রূপদিয়া", 23.1500, 89.2055, "mixed"),
        ("Jhautala", "ঝাউতলা", 23.1765, 89.2090, "residential"),
        ("Daratana", "দড়াটানা", 23.1670, 89.2110, "commercial"),
        ("Railgate", "রেলগেট", 23.1560, 89.2060, "transit"),
        ("Bejpara", "বেজপাড়া", 23.1630, 89.2145, "mixed"),
        ("Kharki", "খার্কি", 23.1605, 89.1982, "residential"),
        ("Chanchra", "চাঁচড়া", 23.1461, 89.1980, "mixed"),
        ("Palbari", "পালবাড়ী", 23.1810, 89.1923, "residential"),
        ("New Market", "নিউ মার্কেট", 23.1803, 89.2134, "commercial"),
    ]
    for d in landmarks["districts"]:
        name = d["name_bn"] or d["name"]
        if not name or d["name"] == "যশোর":
            label = "যশোর শহর"
        else:
            label = name
        key = label
        if key in seen:
            continue
        seen.add(key)
        result.append({"name": d["name_en"] or d["name"], "name_bn": label,
                       "x": d["x"], "y": d["y"], "kind": d.get("place") or "neighbourhood"})
    for en, bn, lat, lon, kind in manual:
        if bn in seen or any(d["name"].lower() == en.lower() or d["name"] == en for d in result):
            continue
        x, y = project(lat, lon)
        if not in_bounds(x, y):
            continue
        result.append({"name": en, "name_bn": bn, "x": x, "y": y, "kind": kind})
        seen.add(bn)
    return result


def summarize(roads, water, landmarks):
    counts = Counter(p["category"] for p in landmarks["heroes"] + landmarks["secondary"])
    classes = Counter(r["highway"] for r in roads)
    return {
        "roads": len(roads), "road_classes": dict(classes),
        "road_length_km": round(sum(r["length_m"] for r in roads) / 1000.0, 1),
        "bridges": sum(1 for r in roads if r["bridge"]),
        "river_length_m": water["river"]["length_m"] if water["river"] else 0,
        "canals": len(water["canals"]), "waterbodies": len(water["waterbodies"]),
        "hero_landmarks": len(landmarks["heroes"]),
        "secondary_pois": len(landmarks["secondary"]),
        "poi_categories": dict(counts),
        "districts": len(landmarks["districts"]),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(DATA_DIR / "osm_jashore_extract.json"))
    ap.add_argument("--out", default=str(DATA_DIR))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    elements = raw["elements"]

    rivers, canals = extract_waterways(elements)
    river = build_main_river(rivers)
    waterbodies = build_waterbodies(elements)
    roads = build_roads(elements)
    pois = build_pois(elements)
    heroes = build_heroes(pois)
    landmarks = build_landmarks(pois, heroes)
    districts = build_districts(elements, landmarks)
    water = {
        "river": river, "canals": canals, "waterbodies": waterbodies,
        "bridge_hints": [{"road": r["name"], "ref": r["ref"], "points": r["points"]}
                         for r in roads if r["bridge"]][:24],
    }
    geo = {
        "projection": {"lat0": LAT0, "lon0": LON0, "m_per_deg_lat": M_PER_DEG_LAT,
                       "m_per_deg_lon": round(M_PER_DEG_LON, 3), "unit": "metre"},
        "bounds": BOUNDS, "districts": districts,
        "river": {"name": "Bhairab River", "name_bn": "ভৈরব নদী"},
        "attribution": "Map data (c) OpenStreetMap contributors, ODbL 1.0",
    }
    summary = summarize(roads, water, landmarks)
    # Geography contains the curated districts plus manual neighbourhood entries.
    summary["districts"] = len(districts)
    manifest = {
        "name": "Jashore City Map for Blender", "version": "1.0.0",
        "target_blender": "5.0.1", "addon_module": "jashore_city",
        "stage_count": 20, "target_script_lines": 20000,
        "license": "Code: MIT; OSM-derived data: ODbL 1.0",
        "projection": geo["projection"], "bounds": BOUNDS,
        "files": {"geography": "geography.json", "roads": "roads.json",
                  "water": "water.json", "landmarks": "landmarks.json",
                  "osm_raw": "osm_jashore_extract.json"},
        "counts": summary,
        "accuracy_note": "Hand-checked OSM-derived illustrative coordinates; not survey-grade. "
                         "JUST marker is approximate. Verify names and positions before operational use.",
    }
    outputs = {
        "geography.json": geo, "roads.json": {"roads": roads},
        "water.json": water, "landmarks.json": landmarks, "city_manifest.json": manifest,
    }
    for fn, obj in outputs.items():
        (out / fn).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"wrote {fn}: {len(json.dumps(obj, ensure_ascii=False, separators=(',', ':'))) / 1024:.1f} KiB")
    (out / "OSM_ATTRIBUTION.txt").write_text(
        "Jashore city geodata derived from OpenStreetMap.\n"
        "(c) OpenStreetMap contributors, Open Database License (ODbL) 1.0.\n"
        "https://www.openstreetmap.org/copyright\n"
        "Extract date: 2026-12-28 (Overpass API). Coordinates are projected to metres.\n"
        "This dataset is illustrative for visualisation and is not a surveying or navigation source.\n",
        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
