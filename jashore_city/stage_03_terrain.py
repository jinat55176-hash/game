"""Stage 03 - Terrain: Jashore alluvial plain, vertex colours, plinth and skirts.

The terrain is a regular metric grid (one Blender unit = one metre) whose heights
come from the shared elevation model in Stage 02. The Bhairab River channel and
canals are carved directly into the grid, so the water meshes in Stage 04 sit in
real depressions instead of hovering over a flat plane.
"""
from __future__ import annotations

import math
import time
from typing import Any, Sequence

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_01_foundation import _set_bsdf_input  # private helper is not included by import *
from .stage_02_data_core import *  # noqa: F401,F403

TERRAIN_COLOR_ATTR = "JSH_Color"
TERRAIN_UV_LAYER = "JSH_MapUV"


# ---------------------------------------------------------------------------
# Mesh + material helpers
# ---------------------------------------------------------------------------
def ensure_vertex_colour_material(name: str = "terrain_vertex_colour", colour_attr: str = TERRAIN_COLOR_ATTR):
    """Principled material driven by a colour attribute; safe across Blender 4/5."""
    if bpy is None:
        raise RuntimeError("Blender is required to create terrain materials")
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    tree = getattr(mat, "node_tree", None)
    if tree is None:
        return mat
    bsdf = tree.nodes.get("Principled BSDF")
    if bsdf is None:
        for node in tree.nodes:
            if getattr(node, "type", "") == "BSDF_PRINCIPLED":
                bsdf = node
                break
    if bsdf is None:
        return mat
    attr = tree.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = colour_attr
    attr.location = (-360, 120)
    try:
        tree.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    except Exception:
        try:
            tree.links.new(attr.outputs[0], bsdf.inputs[0])
        except Exception:
            pass
    _set_bsdf_input(bsdf, ("Roughness",), 0.92)
    _set_bsdf_input(bsdf, ("Metallic",), 0.0)
    mat.diffuse_color = (0.23, 0.32, 0.16, 1.0)
    mat["jashore_material"] = True
    return mat


def _grid_axes(bounds: dict[str, float], step: float) -> tuple[list[float], list[float]]:
    width = bounds["xmax"] - bounds["xmin"]
    depth = bounds["ymax"] - bounds["ymin"]
    nx = max(4, int(math.ceil(width / step)))
    ny = max(4, int(math.ceil(depth / step)))
    xs = [bounds["xmin"] + width * i / nx for i in range(nx + 1)]
    ys = [bounds["ymin"] + depth * j / ny for j in range(ny + 1)]
    return xs, ys


def terrain_grid_stats(city: CityData, step: float) -> dict[str, Any]:
    xs, ys = _grid_axes(city.bounds, max(20.0, step))
    nx, ny = len(xs) - 1, len(ys) - 1
    cells = nx * ny
    return {
        "nx": nx, "ny": ny, "cols": nx + 1, "rows": ny + 1,
        "vertices": (nx + 1) * (ny + 1), "cells": cells,
        "triangles": cells * 2, "step": step,
        "spacing_x": (city.bounds["xmax"] - city.bounds["xmin"]) / nx,
        "spacing_y": (city.bounds["ymax"] - city.bounds["ymin"]) / ny,
        "width_m": city.bounds["xmax"] - city.bounds["xmin"],
        "depth_m": city.bounds["ymax"] - city.bounds["ymin"],
    }


def _terrain_mesh_data(city: CityData, xs: Sequence[float], ys: Sequence[float]):
    """Build vertex, face, colour and UV arrays without touching bpy."""
    cols, rows = len(xs), len(ys)
    verts: list[tuple[float, float, float]] = []
    colors: list[float] = []
    uvs: list[tuple[float, float]] = []
    min_z, max_z = 1e9, -1e9
    b = city.bounds
    width = max(1.0, b["xmax"] - b["xmin"])
    depth = max(1.0, b["ymax"] - b["ymin"])
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            z = terrain_elevation(city, x, y, include_ponds=True)
            # Keep a tiny raised rim outside the city edge so the map reads as
            # a physical model when viewed from the side in Blender.
            edge = min(x - b["xmin"], b["xmax"] - x, y - b["ymin"], b["ymax"] - y)
            if edge < 1.0:
                z += 0.12
            verts.append((x, y, z))
            min_z, max_z = min(min_z, z), max(max_z, z)
            r, g, bl = terrain_color(city, x, y)
            # Subtle per-vertex value variation avoids flat-looking grass.
            shade = 0.92 + 0.16 * hash01(round(x * 0.25), round(y * 0.25), seed=13)
            colors.extend((clamp01(r * shade), clamp01(g * shade), clamp01(bl * shade), 1.0))
            uvs.append(((x - b["xmin"]) / width, (y - b["ymin"]) / depth))
    faces: list[tuple[int, int, int, int]] = []
    for j in range(rows - 1):
        row0 = j * cols
        row1 = (j + 1) * cols
        for i in range(cols - 1):
            faces.append((row0 + i, row0 + i + 1, row1 + i + 1, row1 + i))
    return verts, faces, colors, uvs, min_z, max_z


def _create_terrain_object(ctx: BuildContext, xs: Sequence[float], ys: Sequence[float], coll: Any):
    verts, faces, colors, uvs, min_z, max_z = _terrain_mesh_data(ctx.data, xs, ys)
    mesh = bpy.data.meshes.new("Terrain_Jashore_Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update(calc_edges=True)
    # Vertex colour attribute
    colour_attr = None
    try:
        colour_attr = mesh.color_attributes.new(name=TERRAIN_COLOR_ATTR, type="FLOAT_COLOR", domain="POINT")
        colour_attr.data.foreach_set("color", colors)
        mesh.color_attributes.active_color = colour_attr
    except Exception as exc:
        ctx.warn(f"Vertex colours could not be assigned: {exc}")
    # UV layer
    try:
        uv_layer = mesh.uv_layers.new(name=TERRAIN_UV_LAYER)
        loops = mesh.loops
        uv_layer.data.foreach_set("uv", [c for loop in loops for c in uvs[loop.vertex_index]])
    except Exception as exc:
        ctx.warn(f"Terrain UV layer could not be created: {exc}")
    material = ensure_vertex_colour_material("terrain_vertex_colour", TERRAIN_COLOR_ATTR)
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new("Terrain_Jashore", mesh)
    coll.objects.link(obj)
    tag_object(obj, ctx, layer="terrain", category="ground")
    obj[f"{PROP_PREFIX}min_z"] = round(min_z, 3)
    obj[f"{PROP_PREFIX}max_z"] = round(max_z, 3)
    ctx.count("objects")
    ctx.count("terrain_vertices", len(verts))
    ctx.count("terrain_faces", len(faces))
    ctx.count("triangles", len(faces) * 2)
    return obj, min_z, max_z


# ---------------------------------------------------------------------------
# Plinth, skirts and boundary frame
# ---------------------------------------------------------------------------
def _build_plinth(ctx: BuildContext, coll: Any, min_z: float) -> Any:
    city = ctx.data
    b = city.bounds
    cx = (b["xmin"] + b["xmax"]) * 0.5
    cy = (b["ymin"] + b["ymax"]) * 0.5
    width = b["xmax"] - b["xmin"] + 36.0
    depth = b["ymax"] - b["ymin"] + 36.0
    top = -0.45
    bottom = -8.5
    height = top - bottom
    mb = MeshBuilder("Terrain_Plinth")
    mb.add_box_base((cx, cy), (width, depth), bottom, height, "terrain_plinth",
                    top_mat="terrain_plinth", bottom=True)
    # Decorative datum bands around the base, like an architectural model.
    for z_band, band_h, inset, mat in ((bottom + 0.35, 0.5, 0.0, "metal_dark"),
                                       (bottom + 1.10, 0.16, 0.02, "brass"),
                                       (top - 0.42, 0.16, 0.0, "metal_dark")):
        mb.add_box_base((cx, cy), (width + inset, depth + inset), z_band, band_h, mat)
    obj = mb.to_object(ctx, "Terrain_Plinth", coll)
    tag_object(obj, ctx, layer="plinth", category="base")
    ctx.count("plinth_faces", mb.face_count())
    return obj


def _build_boundary_skirt(ctx: BuildContext, coll: Any, xs: Sequence[float], ys: Sequence[float]) -> Any:
    """Thin vertical skirt joining terrain edges down to the plinth top."""
    city = ctx.data
    skirt = MeshBuilder("Terrain_Skirt")
    top_z_join = -0.38
    mat = "terrain_plinth"

    def edge_pts(points):
        return [(x, y, max(top_z_join + 0.1, terrain_elevation(city, x, y))) for x, y in points]

    south = edge_pts([(x, ys[0]) for x in xs])
    north = edge_pts([(x, ys[-1]) for x in xs])
    west = edge_pts([(xs[0], y) for y in ys])
    east = edge_pts([(xs[-1], y) for y in ys])

    def add_band(top_points, flip: bool):
        for a, b in zip(top_points, top_points[1:]):
            if flip:
                skirt.add_quad((b[0], b[1], top_z_join), (a[0], a[1], top_z_join), a, b, mat)
            else:
                skirt.add_quad((a[0], a[1], top_z_join), (b[0], b[1], top_z_join), b, a, mat)

    add_band(south, True)
    add_band(north, False)
    add_band(west, False)
    add_band(east, True)
    obj = skirt.to_object(ctx, "Terrain_Edge_Skirt", coll)
    tag_object(obj, ctx, layer="terrain_edge")
    return obj


def _build_survey_markers(ctx: BuildContext, coll: Any) -> Any:
    """Four brass corner markers with metric tick bands around the terrain."""
    city = ctx.data
    b = city.bounds
    mb = MeshBuilder("Terrain_Survey_Markers")
    inset = 26.0
    corners = [(b["xmin"] + inset, b["ymin"] + inset), (b["xmax"] - inset, b["ymin"] + inset),
               (b["xmax"] - inset, b["ymax"] - inset), (b["xmin"] + inset, b["ymax"] - inset)]
    for x, y in corners:
        z = terrain_elevation(city, x, y)
        mb.add_cylinder((x, y, z), 1.8, 0.28, 12, "brass", top_mat="gold")
        mb.add_cylinder((x, y, z + 0.28), 1.15, 2.6, 10, "brass", top_mat="gold", top_radius=0.55)
        mb.add_sphere((x, y, z + 3.05), 0.5, 10, 5, "gold")
    # Compass arrow pointing north at the south-west corner.
    nx, ny = b["xmin"] + 95.0, b["ymin"] + 55.0
    nz = max(terrain_elevation(city, nx, ny), 0.0)
    mb.add_box((nx, ny, nz + 0.1), (5.0, 24.0, 0.2), "brass", top_mat="gold")
    mb.add_cylinder((nx, ny + 18.0, nz + 0.2), 7.5, 0.25, 3, "gold")
    obj = mb.to_object(ctx, "Terrain_Survey_Markers", coll)
    tag_object(obj, ctx, layer="terrain_marks")
    ctx.count("survey_markers", 4)
    return obj


# ---------------------------------------------------------------------------
# Elevation profile ribbon (used by docs and as a visual datum on the edge)
# ---------------------------------------------------------------------------
def elevation_profile(city: CityData, samples: int = 48) -> list[dict[str, float]]:
    b = city.bounds
    y = (b["ymin"] + b["ymax"]) * 0.5
    out = []
    for i in range(max(2, samples)):
        x = b["xmin"] + (b["xmax"] - b["xmin"]) * i / (samples - 1)
        out.append({"x": round(x, 1), "z": round(terrain_elevation(city, x, y), 3),
                    "river": round(city.distance_to_river(x, y, 120.0), 1)})
    return out


def _build_elevation_profile_strip(ctx: BuildContext, coll: Any) -> Any | None:
    """A small readable east-west section strip mounted on the south plinth face."""
    city = ctx.data
    b = city.bounds
    profile = elevation_profile(city, 64)
    mb = MeshBuilder("Terrain_Section_Strip")
    y = b["ymin"] - 19.2
    base_z = -3.35
    x0 = -120.0
    scale_x = 240.0 / max(1.0, b["xmax"] - b["xmin"])
    scale_z = 8.0
    mb.add_box((0.0, y, base_z - 0.5), (260.0, 0.35, 2.0), "sign_white")
    prev = None
    for i, s in enumerate(profile):
        x = x0 + (s["x"] - b["xmin"]) * scale_x
        z = base_z + 0.3 + (s["z"] + 3.2) * scale_z
        if prev is not None:
            mb.add_quad((prev[0], y - 0.22, prev[1]), (x, y - 0.22, z),
                        (x, y - 0.22, base_z - 0.25), (prev[0], y - 0.22, base_z - 0.25), "terrain_urban")
        prev = (x, z)
    obj = mb.to_object(ctx, "Terrain_Section_Strip", coll)
    tag_object(obj, ctx, layer="terrain_legend")
    return obj


# ---------------------------------------------------------------------------
# Public builder
# ---------------------------------------------------------------------------
def build_terrain(ctx: BuildContext) -> dict[str, Any]:
    """Create the Jashore terrain, plinth, skirt and survey markers."""
    if bpy is None:
        raise RuntimeError("Blender is required to build terrain")
    city = ctx.data
    step = clamp(float(ctx.settings.terrain_step or 72.0), 25.0, 220.0)
    coll = reset_stage_collection(ctx, "terrain")
    xs, ys = _grid_axes(city.bounds, step)
    stats = terrain_grid_stats(city, step)
    start = time.perf_counter()
    terrain_obj, min_z, max_z = _create_terrain_object(ctx, xs, ys, coll)
    _build_plinth(ctx, coll, min_z)
    _build_boundary_skirt(ctx, coll, xs, ys)
    _build_survey_markers(ctx, coll)
    if ctx.settings.enable_labels:
        _build_elevation_profile_strip(ctx, coll)
    elapsed = time.perf_counter() - start
    ctx.extras["terrain_step"] = step
    ctx.extras["terrain_bounds"] = dict(city.bounds)
    ctx.extras["terrain_min_z"] = min_z
    ctx.extras["terrain_max_z"] = max_z
    ctx.meta["terrain"] = {**stats, "min_z": round(min_z, 3), "max_z": round(max_z, 3),
                           "seconds": round(elapsed, 3)}
    ctx.count("terrain_builds")
    ctx.scene[f"{PROP_PREFIX}terrain_min_z"] = round(min_z, 3)
    ctx.scene[f"{PROP_PREFIX}terrain_max_z"] = round(max_z, 3)
    return {"object": terrain_obj.name if terrain_obj else None, **stats,
            "min_z": round(min_z, 3), "max_z": round(max_z, 3)}


def terrain_report(city: CityData, settings: BuildSettings | None = None) -> dict[str, Any]:
    step = clamp(float(getattr(settings, "terrain_step", 72.0) or 72.0), 25.0, 220.0)
    stats = terrain_grid_stats(city, step)
    samples = []
    b = city.bounds
    for fx in (0.1, 0.3, 0.5, 0.7, 0.9):
        for fy in (0.1, 0.5, 0.9):
            x = b["xmin"] + (b["xmax"] - b["xmin"]) * fx
            y = b["ymin"] + (b["ymax"] - b["ymin"]) * fy
            samples.append(round(terrain_elevation(city, x, y), 2))
    return {**stats, "height_samples": samples, "min_sample": min(samples), "max_sample": max(samples)}


def sample_terrain_profile(city: CityData, a: Sequence[float], b: Sequence[float], samples: int = 24
                           ) -> list[tuple[float, float, float]]:
    """Return [(x, y, z)] along a straight section, handy for bridges and ramps."""
    out = []
    for i in range(max(2, samples)):
        t = i / (samples - 1)
        x = lerp(a[0], b[0], t)
        y = lerp(a[1], b[1], t)
        out.append((x, y, terrain_elevation(city, x, y)))
    return out


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_terrain(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
