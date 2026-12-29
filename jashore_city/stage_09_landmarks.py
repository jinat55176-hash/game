"""Stage 09 - Hero landmarks with recognisable stylised massing."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

STYLE_KEYWORDS = (
    ("mosque", ("mosque", "eidgah", "masjid")), ("temple", ("temple", "mondir", "mandir")),
    ("hospital", ("hospital",)), ("college", ("college", "polytechnic", "university", "cantonment")),
    ("school", ("school",)), ("stadium", ("stadium",)), ("airport", ("airport",)),
    ("park", ("park",)), ("market", ("market", "bazar")), ("transport", ("bus", "terminal")),
    ("cinema", ("cinema",)), ("civic", ("town_hall", "police", "civic")),
)


def landmark_kind(hero: dict[str, Any]) -> str:
    style = str(hero.get("hero_style") or "").lower()
    cat = str(hero.get("category") or "").lower()
    hay = f"{style} {cat}"
    for kind, words in STYLE_KEYWORDS:
        if any(w in hay for w in words):
            return kind
    return "civic"


def _hero_compound(mb: MeshBuilder, city: CityData, hero: dict[str, Any], kind: str,
                   rng: random.Random) -> None:
    x, y = float(hero["x"]), float(hero["y"])
    z = max(0.0, terrain_elevation(city, x, y, include_ponds=False))
    radius = 46.0 if kind in ("college", "stadium", "airport", "university") else 30.0
    if kind == "school":
        radius = 24.0
    # Raised compound plinth and low boundary wall.
    mb.add_box((x, y, z + 0.22), (radius * 1.8, radius * 1.4, 0.44), "concrete_dark", top_mat="sidewalk", bottom=True)
    for sy in (-1, 1):
        mb.add_box((x, y + sy * radius * 0.68, z + 0.95), (radius * 1.82, 0.35, 1.5), "plaster_cream",
                   top_mat="concrete")
    for sx in (-1, 1):
        mb.add_box((x + sx * radius * 0.89, y, z + 0.95), (0.35, radius * 1.36, 1.5), "plaster_cream",
                   top_mat="concrete")
    if kind == "mosque":
        mb.add_box((x, y, z + 0.44 + 4.2), (radius * 0.9, radius * 0.64, 8.4), "plaster_cream",
                   top_mat="roof_flat", bottom=True)
        mb.add_dome((x, y, z + 8.9), radius * 0.26, radius * 0.22, 16, 6, "dome_green", finial=True)
        for sx in (-1, 1):
            mb.add_cylinder((x + sx * radius * 0.42, y - radius * 0.28, z + 0.44), 1.15, 22.0, 12,
                            "plaster_white", top_mat="dome_white", top_radius=0.85)
            mb.add_dome((x + sx * radius * 0.42, y - radius * 0.28, z + 22.4), 1.2, 1.6, 12, 5,
                        "dome_green", finial=True)
        mb.add_box((x, y - radius * 0.33, z + 2.2), (3.2, 0.4, 3.5), "door_green", top_mat="door_green")
    elif kind == "temple":
        mb.add_box((x, y, z + 0.44 + 2.4), (radius * 0.7, radius * 0.6, 4.8), "temple_cream",
                   top_mat="temple_red", bottom=True)
        mb.add_cylinder((x, y, z + 5.2), radius * 0.24, 4.0, 12, "temple_cream", top_radius=radius * 0.20)
        mb.add_cone((x, y, z + 9.2), radius * 0.24, 7.5, 12, "temple_red")
        mb.add_sphere((x, y, z + 16.9), 0.65, 10, 5, "gold")
        for sx in (-1, 1):
            mb.add_box((x + sx * radius * 0.32, y - radius * 0.30, z + 1.9), (1.0, 1.0, 3.0), "temple_cream")
    elif kind == "hospital":
        mb.add_box((x, y, z + 0.44 + 6.5), (radius * 1.15, radius * 0.72, 13.0), "hospital_white",
                   top_mat="concrete", bottom=True)
        mb.add_box((x, y - radius * 0.37, z + 10.6), (radius * 0.36, 0.35, 2.2), "hospital_red", top_mat="hospital_red")
        mb.add_box((x, y - radius * 0.38, z + 10.6), (2.2, 0.35, 2.2), "hospital_red", top_mat="hospital_red")
        mb.add_box((x + radius * 0.34, y, z + 0.44 + 4.6), (radius * 0.5, radius * 0.95, 9.2), "hospital_white",
                   top_mat="concrete", bottom=True)
    elif kind in ("college", "civic"):
        mb.add_box((x, y, z + 0.44 + 4.8), (radius * 1.2, radius * 0.66, 9.6), "plaster_cream",
                   top_mat="roof_flat", bottom=True)
        mb.add_box((x, y, z + 9.9), (radius * 0.42, radius * 0.5, 1.4), "plaster_white", top_mat="concrete")
        for sx in (-2, -1, 0, 1, 2):
            mb.add_box((x + sx * radius * 0.24, y - radius * 0.36, z + 2.4), (1.0, 1.0, 4.0), "plaster_white",
                       top_mat="concrete")
        for k in range(5):
            mb.add_box((x + (k - 2) * radius * 0.20, y - radius * 0.338, z + 7.0), (2.1, 0.08, 1.7), "glass_dark")
    elif kind == "school":
        mb.add_box((x, y, z + 0.44 + 3.8), (radius * 1.1, radius * 0.70, 7.6), "plaster_yellow",
                   top_mat="roof_flat", bottom=True)
        mb.add_roof_gable((x, y), radius * 1.1, radius * 0.70, z + 8.2, 2.0, "tin_rust")
        for k in range(4):
            mb.add_box((x + (k - 1.5) * radius * 0.23, y - radius * 0.36, z + 2.6), (1.5, 0.08, 1.5), "glass_blue")
    elif kind == "stadium":
        mb.add_cylinder((x, y, z + 0.44), radius * 0.72, 0.35, 32, "track_red")
        mb.add_cylinder((x, y, z + 0.79), radius * 0.48, 0.10, 32, "field_green")
        for k in range(8):
            a = math.tau * k / 8
            mb.add_box((x + math.cos(a) * radius * 0.86, y + math.sin(a) * radius * 0.7, z + 5.5),
                       (radius * 0.34, 1.6, 10.0), "concrete", rot_z=a + math.pi / 2, top_mat="roof_flat")
    elif kind == "airport":
        mb.add_box((x, y, z + 0.44 + 4.0), (radius * 1.5, radius * 0.55, 8.0), "hospital_white",
                   top_mat="roof_flat", bottom=True)
        mb.add_cylinder((x + radius * 0.35, y, z + 8.5), 4.6, 20.0, 12, "glass_blue", top_mat="concrete_dark")
        mb.add_cylinder((x + radius * 0.35, y, z + 28.5), 6.0, 2.2, 16, "glass_dark", top_mat="metal_dark")
        mb.add_box((x - radius * 0.2, y - radius * 1.2, z + 0.32), (radius * 3.4, 16.0, 0.3), "runway",
                   top_mat="runway", rot_z=0.12)
        for k in range(9):
            mb.add_box((x + (k - 4) * 7.5, y - radius * 1.2 + (k - 4) * 0.9, z + 0.50), (2.8, 0.35, 0.05),
                       "runway_marking", rot_z=0.12)
    elif kind == "park":
        mb.add_cylinder((x, y, z + 0.44), radius * 0.30, 0.55, 20, "concrete")
        mb.add_cylinder((x, y, z + 0.99), radius * 0.24, 0.12, 20, "water_pond")
        for k in range(9):
            a = math.tau * k / 9 + 0.3
            tx, ty = x + math.cos(a) * radius * 0.62, y + math.sin(a) * radius * 0.50
            mb.add_cylinder((tx, ty, z + 0.44), 0.32, 3.2, 7, "tree_trunk")
            mb.add_sphere((tx, ty, z + 4.6), 2.5, 8, 5, rng.choice(("leaf_mid", "leaf_dark", "leaf_light")))
        mb.add_box((x, y + radius * 0.34, z + 1.0), (7.0, 3.4, 0.2), "temple_cream", top_mat="roof_tile")
    elif kind == "market":
        for k in range(4):
            bx = x + (k % 2 - 0.5) * radius * 0.78
            by = y + (k // 2 - 0.5) * radius * 0.55
            mb.add_box((bx, by, z + 0.44 + 2.3), (radius * 0.66, radius * 0.42, 4.6), "plaster_cream",
                       top_mat="roof_flat", bottom=True)
            mb.add_roof_gable((bx, by), radius * 0.66, radius * 0.42, z + 5.1, 1.3, "tin_rust")
            mb.add_box((bx, by - radius * 0.22, z + 1.8), (radius * 0.50, 0.12, 2.6), "shop_awning_red",
                       top_mat="shop_awning_red")
    elif kind == "transport":
        mb.add_box((x, y, z + 0.44 + 2.8), (radius * 1.8, radius * 0.8, 5.6), "plaster_sky",
                   top_mat="roof_flat", bottom=True)
        mb.add_box((x, y - radius * 0.42, z + 3.4), (radius * 1.72, 0.14, 2.4), "glass_dark")
        for k in range(5):
            mb.add_box((x + (k - 2) * radius * 0.34, y - radius * 0.82, z + 0.44 + 0.05),
                       (5.4, 2.3, 2.5), rng.choice(("bus_green", "bus_red")), top_mat="plaster_white")
    elif kind == "cinema":
        mb.add_box((x, y, z + 0.44 + 5.2), (radius * 1.15, radius * 0.75, 10.4), "plaster_peach",
                   top_mat="roof_flat", bottom=True)
        mb.add_box((x, y - radius * 0.39, z + 9.4), (radius * 0.92, 0.25, 1.7), "sign_red", top_mat="sign_red")
        mb.add_box((x, y - radius * 0.40, z + 9.4), (radius * 0.45, 0.10, 0.55), "sign_white")
    else:
        mb.add_box((x, y, z + 0.44 + 3.6), (radius * 1.0, radius * 0.7, 7.2), "plaster_cream",
                   top_mat="roof_flat", bottom=True)


def build_landmarks(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "landmarks")
    city = ctx.data
    kinds: dict[str, int] = {}
    built = 0
    for n, hero in enumerate(city.heroes):
        rng = random.Random(hash_string(str(hero.get("id", n)), ctx.settings.seed))
        kind = landmark_kind(hero)
        kinds[kind] = kinds.get(kind, 0) + 1
        mb = MeshBuilder(f"Hero_{n:02d}")
        try:
            _hero_compound(mb, city, hero, kind, rng)
            obj = mb.to_object(ctx, f"Landmark_{sanitize_identifier(hero.get('hero_title') or hero.get('name') or kind)}_{n:02d}", coll)
            tag_object(obj, ctx, layer="landmarks", kind=kind, hero=hero.get("hero_title") or hero.get("name"), osm_id=hero.get("osm_id"))
            built += 1
            ctx.count("landmarks")
        except Exception as exc:
            ctx.warn(f"Landmark {hero.get('name')} failed: {exc}")
    result = {"landmarks": built, "kinds": kinds, "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["landmarks"] = result
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_landmarks(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
