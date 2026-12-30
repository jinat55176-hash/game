"""Stage 18 - Export: GLB, GLTF, FBX, OBJ and BLEND with a JSON manifest."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403


def _export_dir(ctx: BuildContext) -> Path:
    raw = str(ctx.settings.export_directory or "").strip()
    if raw:
        path = Path(raw).expanduser()
    elif ctx.data is not None:
        path = ctx.data.data_dir.parent / "exports"
    else:
        path = Path.cwd() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _select_export_objects(ctx: BuildContext) -> None:
    root = bpy.data.collections.get(COLLECTIONS["root"])
    if root is None:
        return
    for obj in ctx.scene.objects:
        obj.select_set(False)
    def _walk(coll):
        for obj in coll.objects:
            if obj.type in ("MESH", "CURVE", "LIGHT", "CAMERA", "EMPTY"):
                try:
                    obj.select_set(True)
                except Exception:
                    pass
        for child in coll.children:
            _walk(child)
    _walk(root)
    if root.objects:
        ctx.scene.view_layer.objects.active = root.objects[0]


def build_export(ctx: BuildContext) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender is required for export")
    start = time.perf_counter()
    out_dir = _export_dir(ctx)
    fmt = str(ctx.settings.export_format or "GLB").upper()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    stem = f"jashore_city_{stamp}"
    ctx.extras["export_stats"] = {"objects": 0, "triangles": 0}
    _select_export_objects(ctx)
    selected_only = bool(ctx.settings.selected_only_export)
    export_path = out_dir / f"{stem}.{ {'GLB': 'glb', 'GLTF': 'gltf', 'FBX': 'fbx', 'OBJ': 'obj', 'BLEND': 'blend'}.get(fmt, 'glb') }"
    try:
        if fmt == "GLB":
            bpy.ops.export_scene.gltf(filepath=str(export_path), export_format="GLB", use_selection=selected_only,
                                      export_apply=True, export_cameras=True, export_lights=True)
        elif fmt == "GLTF":
            bpy.ops.export_scene.gltf(filepath=str(export_path), export_format="GLTF_SEPARATE", use_selection=selected_only,
                                      export_apply=True, export_cameras=True, export_lights=True)
        elif fmt == "FBX":
            bpy.ops.export_scene.fbx(filepath=str(export_path), use_selection=selected_only, apply_scale_options="FBX_SCALE_ALL",
                                     bake_anim=True, path_mode="AUTO")
        elif fmt == "OBJ":
            bpy.ops.wm.obj_export(filepath=str(export_path), export_selected_objects=selected_only, apply_modifiers=True)
        elif fmt == "BLEND":
            bpy.ops.wm.save_as_mainfile(filepath=str(export_path), copy=True)
        else:
            raise ValueError(f"Unsupported export format: {fmt}")
    except Exception as exc:
        ctx.warn(f"Exporter {fmt} failed ({exc}); no file was written")
        raise
    stats = {"stage": "18", "format": fmt, "file": str(export_path),
             "size_bytes": export_path.stat().st_size if export_path.exists() else 0,
             "selected_only": selected_only, "generated_utc": stamp,
             "settings": ctx.settings.to_dict() if hasattr(ctx.settings, "to_dict") else {}}
    manifest_path = out_dir / f"{stem}_manifest.json"
    manifest_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    ctx.meta["export_path"] = str(export_path)
    ctx.meta["manifest_path"] = str(manifest_path)
    ctx.extras["export_stats"].update(stats)
    result = {"format": fmt, "export_path": str(export_path), "manifest_path": str(manifest_path),
              "size_bytes": stats["size_bytes"], "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["export"] = result
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_export(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
