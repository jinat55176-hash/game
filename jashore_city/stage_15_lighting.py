"""Stage 15 - Lighting: world and sun rigs for day, golden hour, night, rain and festival."""
from __future__ import annotations

import math
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

LIGHTING_PRESETS: dict[str, dict[str, Any]] = {
    "MORNING": {"sun_energy": 3.4, "sun_elevation": 28.0, "sun_azimuth": 78.0, "sun_color": (1.0, 0.94, 0.84),
                "sky": (0.55, 0.74, 0.95), "sky_strength": 0.85, "fog": 0.00007, "exposure": 0.10,
                "night": False, "warm_lamps": False},
    "DAYLIGHT": {"sun_energy": 4.6, "sun_elevation": 58.0, "sun_azimuth": 135.0, "sun_color": (1.0, 0.97, 0.92),
                 "sky": (0.44, 0.66, 0.98), "sky_strength": 1.0, "fog": 0.00004, "exposure": 0.0,
                 "night": False, "warm_lamps": False},
    "GOLDEN_HOUR": {"sun_energy": 3.8, "sun_elevation": 11.0, "sun_azimuth": 255.0, "sun_color": (1.0, 0.58, 0.28),
                    "sky": (0.72, 0.50, 0.42), "sky_strength": 0.75, "fog": 0.00012, "exposure": 0.20,
                    "night": False, "warm_lamps": True},
    "NIGHT": {"sun_energy": 0.18, "sun_elevation": 42.0, "sun_azimuth": 210.0, "sun_color": (0.55, 0.66, 0.95),
              "sky": (0.025, 0.04, 0.095), "sky_strength": 0.42, "fog": 0.00006, "exposure": 0.55,
              "night": True, "warm_lamps": True},
    "RAIN": {"sun_energy": 1.5, "sun_elevation": 35.0, "sun_azimuth": 160.0, "sun_color": (0.72, 0.78, 0.86),
             "sky": (0.34, 0.39, 0.44), "sky_strength": 0.70, "fog": 0.00028, "exposure": 0.30,
             "night": False, "warm_lamps": True},
    "FESTIVAL": {"sun_energy": 0.25, "sun_elevation": 38.0, "sun_azimuth": 220.0, "sun_color": (0.60, 0.64, 0.95),
                 "sky": (0.060, 0.035, 0.115), "sky_strength": 0.55, "fog": 0.00008, "exposure": 0.50,
                 "night": True, "warm_lamps": True},
}


def lighting_catalog(ctx: BuildContext) -> dict[str, dict[str, Any]]:
    """Merge built-in presets with optional data/lighting_presets.json entries."""
    merged = {k: dict(v) for k, v in LIGHTING_PRESETS.items()}
    cat = (ctx.data.catalog("lighting_presets", {}) or {}) if ctx.data else {}
    for item in cat.get("presets", []) or []:
        key = str(item.get("id", "")).upper()
        if not key:
            continue
        base = dict(merged.get("GOLDEN_HOUR", {}))
        base.update({k: v for k, v in item.items() if k not in ("id", "name") and not isinstance(v, (dict, list))})
        merged[key] = base
    return merged


def _apply_world(ctx: BuildContext, preset: dict[str, Any]) -> None:
    world = ctx.scene.world
    if world is None:
        world = bpy.data.worlds.new("JashoreWorld")
        ctx.scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    bg = nodes.get("Background")
    if bg is None:
        for node in nodes:
            if getattr(node, "type", "") == "BACKGROUND":
                bg = node
                break
    if bg is not None:
        sky = preset.get("sky", (0.45, 0.65, 0.95))
        bg.inputs[0].default_value = (float(sky[0]), float(sky[1]), float(sky[2]), 1.0)
        bg.inputs[1].default_value = float(preset.get("sky_strength", 0.9))
    # Caustic/fog hint: world mist settings differ across Blender versions, so guard them.
    try:
        world.mist_settings.start = 1200.0
        world.mist_settings.depth = 6500.0
        world.mist_settings.falloff = "QUADRATIC"
    except Exception:
        pass


def _sun_rotation(elevation_deg: float, azimuth_deg: float) -> tuple[float, float, float]:
    elev = math.radians(clamp(elevation_deg, 2.0, 88.0))
    az = math.radians(azimuth_deg)
    # Sun points from the sky toward the origin. Blender sun default points -Z.
    tilt_x = math.pi * 0.5 - elev
    return (tilt_x, 0.0, az + math.pi)


def _get_sun(ctx: BuildContext, coll: Any, name: str) -> Any:
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "LIGHT":
        data = bpy.data.lights.new(name + "_Data", type="SUN")
        obj = bpy.data.objects.new(name, data)
        coll.objects.link(obj)
    return obj


def apply_lighting(ctx: BuildContext, preset_id: str | None = None) -> dict[str, Any]:
    start = time.perf_counter()
    if bpy is None:
        raise RuntimeError("Blender is required for lighting")
    coll = reset_stage_collection(ctx, "lights")
    catalog = lighting_catalog(ctx)
    key = str(preset_id or ctx.settings.lighting_preset or "GOLDEN_HOUR").upper()
    if key not in catalog:
        key = "GOLDEN_HOUR"
    preset = catalog[key]
    _apply_world(ctx, preset)
    sun = _get_sun(ctx, coll, "Sun_Jashore")
    sun.data.energy = float(preset.get("sun_energy", 3.5))
    color = preset.get("sun_color", (1.0, 0.95, 0.88))
    sun.data.color = (float(color[0]), float(color[1]), float(color[2]))
    try:
        sun.data.angle = math.radians(1.2 if preset.get("night") else 1.8)
    except Exception:
        pass
    sun.rotation_euler = _sun_rotation(float(preset.get("sun_elevation", 45.0)), float(preset.get("sun_azimuth", 135.0)))
    sun.location = (0.0, 0.0, 1800.0)
    tag_object(sun, ctx, layer="lights", role="sun", preset=key)
    # Soft fill sun from the opposite side so shaded facades remain readable.
    fill = _get_sun(ctx, coll, "Sun_Fill_Jashore")
    fill.data.energy = float(preset.get("sun_energy", 3.5)) * 0.22
    fill.data.color = tuple(min(1.0, c * 0.85 + 0.15) for c in [float(preset.get("sky", (0.5, 0.65, 0.9))[i]) for i in range(3)])
    fill.rotation_euler = _sun_rotation(35.0, float(preset.get("sun_azimuth", 135.0)) + 165.0)
    fill.location = (0.0, 0.0, 1600.0)
    tag_object(fill, ctx, layer="lights", role="fill", preset=key)
    # Scene exposure and night-lamp mood.
    try:
        ctx.scene.view_settings.exposure = float(preset.get("exposure", 0.0))
        ctx.scene.view_settings.look = "AgX - Medium High Contrast" if "AgX - Medium High Contrast" in [
            item.identifier for item in ctx.scene.view_settings.bl_rna.properties["look"].enum_items] else ctx.scene.view_settings.look
    except Exception:
        pass
    # A warm practical light over the city core for night and festival presets.
    if preset.get("night") or preset.get("warm_lamps"):
        core = ctx.data.city_core() if ctx.data else (0.0, 0.0)
        data = bpy.data.lights.new("Core_Glow_Data", type="POINT")
        data.energy = 22000.0 if preset.get("night") else 6500.0
        data.color = (1.0, 0.62, 0.32)
        data.shadow_soft_size = 28.0
        try:
            data.use_shadow = False
        except Exception:
            pass
        lamp = bpy.data.objects.new("Core_Glow", data)
        lamp.location = (core[0], core[1], 26.0)
        coll.objects.link(lamp)
        tag_object(lamp, ctx, layer="lights", role="core_glow", preset=key)
    result = {"preset": key, "night": bool(preset.get("night")), "warm_lamps": bool(preset.get("warm_lamps")),
              "available": sorted(catalog.keys()), "seconds": round(time.perf_counter() - start, 3)}
    ctx.extras["lighting"] = result
    ctx.meta["lighting"] = result
    return result


def build_lighting(ctx: BuildContext) -> dict[str, Any]:
    return apply_lighting(ctx)


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_lighting(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
