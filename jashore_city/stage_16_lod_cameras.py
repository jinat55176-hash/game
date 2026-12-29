"""Stage 16 - LOD proxies and camera tours."""
from __future__ import annotations

import math
import time
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

DEFAULT_TOURS: tuple[dict[str, Any], ...] = (
    {"id": "OVERVIEW", "name": "City Overview", "camera": "Cam_Overview", "shots": [
        {"name": "overview", "location": (-2600.0, -3900.0, 2300.0), "target": (0.0, 300.0, 30.0), "lens": 32.0},
    ]},
    {"id": "HERITAGE", "name": "Heritage Core", "camera": "Cam_Heritage", "shots": [
        {"name": "collectorate", "location": (-1050.0, -820.0, 190.0), "target": (-180.0, 90.0, 28.0), "lens": 28.0},
        {"name": "town_hall", "location": (420.0, -620.0, 130.0), "target": (-90.0, -30.0, 20.0), "lens": 30.0},
        {"name": "mosque", "location": (-520.0, -300.0, 150.0), "target": (-200.0, 65.0, 22.0), "lens": 28.0},
    ]},
    {"id": "RIVER", "name": "Bhairab River", "camera": "Cam_River", "shots": [
        {"name": "river_north", "location": (650.0, 1500.0, 260.0), "target": (-250.0, 500.0, -2.0), "lens": 29.0},
        {"name": "bridge", "location": (330.0, -170.0, 95.0), "target": (260.0, 20.0, 2.0), "lens": 32.0},
    ]},
    {"id": "CAMPUS", "name": "Campus and Airport", "camera": "Cam_Campus", "shots": [
        {"name": "just", "location": (-5100.0, 1250.0, 260.0), "target": (-5760.0, 690.0, 12.0), "lens": 37.0},
        {"name": "airport", "location": (-4400.0, 3150.0, 360.0), "target": (-5360.0, 2270.0, 8.0), "lens": 40.0},
    ]},
    {"id": "BAZAAR", "name": "Bazaar Walk", "camera": "Cam_Bazaar", "shots": [
        {"name": "board_market", "location": (790.0, 1020.0, 110.0), "target": (455.0, 1290.0, 12.0), "lens": 27.0},
        {"name": "new_market", "location": (760.0, 1880.0, 120.0), "target": (390.0, 1590.0, 12.0), "lens": 27.0},
    ]},
)


def tour_catalog(ctx: BuildContext) -> list[dict[str, Any]]:
    tours = [dict(t) for t in DEFAULT_TOURS]
    if ctx.data is not None:
        external = ctx.data.camera_tours()
        if external:
            tours = external
    return tours


def _find_tour(tours: list[dict[str, Any]], tour_id: str) -> dict[str, Any]:
    key = str(tour_id or "").upper()
    for tour in tours:
        if str(tour.get("id", "")).upper() == key:
            return tour
    return tours[0]


def _look_at(obj: Any, target: tuple[float, float, float]) -> None:
    from mathutils import Vector
    direction = Vector(target) - Vector(obj.location)
    if direction.length < 1e-5:
        return
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _apply_lod(ctx: BuildContext) -> dict[str, Any]:
    enabled = bool(ctx.settings.enable_lod)
    tier = str(ctx.settings.lod_active_tier or "AUTO").upper()
    touched = 0
    simplified = 0
    for obj in ctx.scene.objects:
        if obj.type != "MESH":
            continue
        try:
            stage = str(obj.get(f"{PROP_PREFIX}stage", ""))
            faces = len(obj.data.polygons)
            tier_for_obj = tier if tier in ("A", "B", "C") else ("A" if faces < 2500 else ("B" if faces < 14000 else "C"))
            obj[f"{PROP_PREFIX}lod_tier"] = tier_for_obj
            if enabled and tier_for_obj in ("B", "C") and stage in ("08", "09", "10", "13") and faces > 3000:
                # Lightweight collapse proxy for far views: keep the original and hide it only when the user asks.
                if not any(mod.type == "DECIMATE" for mod in obj.modifiers):
                    mod = obj.modifiers.new("JSH_LOD_Decimate", "DECIMATE")
                    mod.ratio = 0.45 if tier_for_obj == "C" else 0.65
                    mod.show_viewport = False
                    mod.show_render = False
                simplified += 1
            touched += 1
        except Exception:
            continue
    return {"lod_enabled": enabled, "tier": tier, "tagged_meshes": touched, "decimate_ready": simplified}


def _apply_cameras(ctx: BuildContext, coll: Any, tour_id: str | None) -> dict[str, Any]:
    tours = tour_catalog(ctx)
    active_tour = _find_tour(tours, tour_id or ctx.settings.camera_tour or "HERITAGE")
    created = 0
    active_camera = None
    for tour in tours:
        cam_name = str(tour.get("camera") or f"Cam_{tour.get('id', 'Tour')}")
        shots = tour.get("shots") or []
        if not shots:
            continue
        # Only the selected tour camera is created, keeping the scene light; all tour cameras are still listed in metadata.
        if str(tour.get("id")) != str(active_tour.get("id")):
            continue
        for shot in shots:
            obj_name = f"{cam_name}_{shot.get('name', 'shot')}"
            data = bpy.data.cameras.new(obj_name + "_Data")
            data.lens = float(shot.get("lens", 32.0))
            data.clip_start = 0.5
            data.clip_end = 14000.0
            cam = bpy.data.objects.new(obj_name, data)
            cam.location = tuple(float(v) for v in shot.get("location", (0.0, -500.0, 200.0)))
            _look_at(cam, tuple(float(v) for v in shot.get("target", (0.0, 0.0, 0.0))))
            coll.objects.link(cam)
            tag_object(cam, ctx, layer="cameras", tour=tour.get("id"), shot=shot.get("name", ""))
            created += 1
            if active_camera is None:
                active_camera = cam
    if active_camera is not None:
        try:
            ctx.scene.camera = active_camera
        except Exception:
            pass
    # Timeline markers correspond to shots of the active tour (frames 1, 91, 181...).
    try:
        for marker in list(ctx.scene.timeline_markers):
            if marker.name.startswith("JSH_"):
                ctx.scene.timeline_markers.remove(marker)
        for idx, shot in enumerate(active_tour.get("shots") or []):
            marker = ctx.scene.timeline_markers.new(f"JSH_{shot.get('name', idx + 1)}", frame=1 + idx * 90)
            obj = bpy.data.objects.get(f"{active_tour.get('camera')}_{shot.get('name', 'shot')}")
            if obj is not None:
                marker.camera = obj
    except Exception:
        pass
    return {"active_tour": active_tour.get("id"), "active_camera": active_camera.name if active_camera else None,
            "cameras_created": created, "tours_available": [t.get("id") for t in tours]}


def build_lod_cameras(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    coll = reset_stage_collection(ctx, "cameras")
    lod = _apply_lod(ctx)
    cameras = _apply_cameras(ctx, coll, None)
    result = {"lod": lod, "cameras": cameras, "seconds": round(time.perf_counter() - start, 3)}
    ctx.extras["lod_cameras"] = result
    ctx.meta["lod_cameras"] = result
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_lod_cameras(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
