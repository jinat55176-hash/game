"""Stage 17 - Blender UI: scene properties, stage operators, export/report buttons and panels."""
from __future__ import annotations

import importlib
import json
import time
import traceback
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

PACKAGE_NAME = __package__ or "jashore_city"
STAGE_BUILD_LABELS = {
    3: "Terrain", 4: "Water", 5: "Road Network", 6: "Bridges", 7: "City Blocks", 8: "Buildings",
    9: "Landmarks", 10: "Greenery", 11: "Traffic", 12: "Signals", 13: "Crowds", 14: "Boats",
    15: "Lighting", 16: "LOD & Cameras", 18: "Export", 19: "Reports", 20: "QA & Docs",
}
BUILD_ORDER = (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 20)
MODULE_BY_STAGE = {
    3: "stage_03_terrain", 4: "stage_04_water", 5: "stage_05_roads", 6: "stage_06_bridges",
    7: "stage_07_blocks", 8: "stage_08_buildings", 9: "stage_09_landmarks", 10: "stage_10_greenery",
    11: "stage_11_traffic", 12: "stage_12_signals", 13: "stage_13_crowds", 14: "stage_14_boats",
    15: "stage_15_lighting", 16: "stage_16_lod_cameras", 18: "stage_18_export", 19: "stage_19_reports",
    20: "stage_20_qa_docs",
}
BUILDER_NAMES = {
    3: ("build_terrain", "build"), 4: ("build_water", "build"), 5: ("build_roads", "build"),
    6: ("build_bridges", "build"), 7: ("build_blocks", "build"), 8: ("build_buildings", "build"),
    9: ("build_landmarks", "build"), 10: ("build_greenery", "build"), 11: ("build_traffic", "build"),
    12: ("build_signals", "build"), 13: ("build_crowds", "build"), 14: ("build_boats", "build"),
    15: ("apply_lighting", "build_lighting", "build"), 16: ("build_lod_cameras", "build"), 18: ("build_export", "build"),
    19: ("build_reports", "build"), 20: ("build_qa_docs", "build"),
}


def builder_for_stage(stage_id: int):
    module_name = MODULE_BY_STAGE.get(int(stage_id))
    if module_name is None:
        return None
    module = importlib.import_module(f"{PACKAGE_NAME}.{module_name}")
    for name in BUILDER_NAMES.get(int(stage_id), ("build",)):
        fn = getattr(module, name, None)
        if callable(fn):
            return fn
    return None


def stage_items(self: Any, context: Any):
    items = []
    for sid in sorted(STAGE_BUILD_LABELS):
        items.append((f"{sid:02d}", f"{sid:02d} - {STAGE_BUILD_LABELS[sid]}", ""))
    return items


def preset_items(self: Any, context: Any):
    return [(k, k.title(), "") for k in DETAIL_PRESETS.keys()]


def lighting_items(self: Any, context: Any):
    return [(k, k.replace("_", " ").title(), "") for k in
            ("MORNING", "DAYLIGHT", "GOLDEN_HOUR", "NIGHT", "RAIN", "FESTIVAL")]


def camera_items(self: Any, context: Any):
    return [(k, k.replace("_", " ").title(), "") for k in ("OVERVIEW", "HERITAGE", "RIVER", "CAMPUS", "BAZAAR")]


def lod_items(self: Any, context: Any):
    return [("AUTO", "Auto", "Pick tier from polygon count"), ("A", "A - High detail", ""),
            ("B", "B - Medium", ""), ("C", "C - Low", "")]


def export_items(self: Any, context: Any):
    return [("GLB", "glTF Binary (.glb)", ""), ("GLTF", "glTF Separate (.gltf+.bin)", ""),
            ("FBX", "FBX (.fbx)", ""), ("OBJ", "Wavefront OBJ (.obj)", ""), ("BLEND", "Blend (.blend)", "")]


if bpy is not None:
    class JASHORE_PG_settings(bpy.types.PropertyGroup):
        data_dir: bpy.props.StringProperty(name="Data Folder", subtype="DIR_PATH", default="",
                                           description="Folder containing roads.json, water.json, landmarks.json and catalogs")
        preset: bpy.props.EnumProperty(name="Detail Preset", items=preset_items, default=1)
        seed: bpy.props.IntProperty(name="Seed", default=2026, min=1, max=99999999)
        terrain_step: bpy.props.FloatProperty(name="Terrain Step (m)", default=72.0, min=20.0, max=200.0)
        max_roads: bpy.props.IntProperty(name="Max Roads", default=900, min=0, max=5000,
                                         description="0 = all OSM road segments")
        max_buildings: bpy.props.IntProperty(name="Max Plots", default=420, min=0, max=4000)
        max_trees: bpy.props.IntProperty(name="Max Trees", default=360, min=0, max=6000)
        traffic_density: bpy.props.FloatProperty(name="Traffic Density", default=0.55, min=0.0, max=1.5)
        crowd_density: bpy.props.FloatProperty(name="Crowd Density", default=0.5, min=0.0, max=1.5)
        boat_count: bpy.props.IntProperty(name="Boats", default=10, min=0, max=80)
        tile_px: bpy.props.IntProperty(name="Texture Tile (px)", default=2048, min=512, max=8192)
        enable_animation: bpy.props.BoolProperty(name="Vehicles & Boats Animate", default=True)
        enable_water_animation: bpy.props.BoolProperty(name="Water Animation", default=True)
        enable_night_lights: bpy.props.BoolProperty(name="Night Lights", default=True)
        enable_lod: bpy.props.BoolProperty(name="Enable LOD Helpers", default=True)
        enable_labels: bpy.props.BoolProperty(name="Labels", default=False)
        enable_clouds: bpy.props.BoolProperty(name="Clouds", default=True)
        enable_report: bpy.props.BoolProperty(name="Report", default=True)
        enable_osm_attribution: bpy.props.BoolProperty(name="OSM Attribution", default=True)
        strict_qa: bpy.props.BoolProperty(name="Strict QA", default=False)
        selected_only_export: bpy.props.BoolProperty(name="Selected Only on Export", default=True)
        lod_active_tier: bpy.props.EnumProperty(name="LOD Tier", items=lod_items, default=0)
        lighting_preset: bpy.props.EnumProperty(name="Lighting", items=lighting_items, default=2)
        camera_tour: bpy.props.EnumProperty(name="Camera Tour", items=camera_items, default=1)
        export_format: bpy.props.EnumProperty(name="Export Format", items=export_items, default=0)
        export_directory: bpy.props.StringProperty(name="Export Folder", subtype="DIR_PATH", default="")
        last_report_path: bpy.props.StringProperty(name="Last Report", default="", subtype="FILE_PATH")
        last_export_path: bpy.props.StringProperty(name="Last Export", default="", subtype="FILE_PATH")

    class JASHORE_PG_state(bpy.types.PropertyGroup):
        last_stage: bpy.props.StringProperty(name="Last Stage", default="")
        last_stats_json: bpy.props.StringProperty(name="Last Stats", default="{}")
        last_warnings: bpy.props.StringProperty(name="Last Warnings", default="")
        last_errors: bpy.props.StringProperty(name="Last Errors", default="")
        last_build_time: bpy.props.FloatProperty(name="Last Build Time", default=0.0)
        build_history_json: bpy.props.StringProperty(name="Build History", default="[]")

    def _settings_from_scene(scene: Any) -> BuildSettings:
        return BuildSettings.from_any(scene.jashore_settings)

    def _persist(ctx: BuildContext, seconds: float) -> None:
        try:
            scene = ctx.scene
            state = scene.jashore_state
            state.last_stage = ctx.stage_id
            state.last_stats_json = json.dumps(dict(ctx.stats), ensure_ascii=False)
            state.last_warnings = " | ".join(ctx.warnings[-6:])
            state.last_errors = " | ".join(ctx.errors[-6:])
            state.last_build_time = float(seconds)
            history = json.loads(state.build_history_json or "[]")
            history.append({"stage": ctx.stage_id, "seconds": round(seconds, 3), "stats": dict(ctx.stats)})
            state.build_history_json = json.dumps(history[-12:], ensure_ascii=False)
            scene.jashore_settings.last_report_path = str(ctx.meta.get("report_path", "") or scene.jashore_settings.last_report_path)
            scene.jashore_settings.last_export_path = str(ctx.meta.get("export_path", "") or scene.jashore_settings.last_export_path)
        except Exception:
            pass

    class JASHORE_OT_apply_preset(bpy.types.Operator):
        bl_idname = "jashore.apply_preset"
        bl_label = "Apply Detail Preset"
        bl_description = "Fill detail sliders from the selected performance/detail preset"
        bl_options = {"REGISTER", "UNDO"}

        def execute(self, context):
            s = context.scene.jashore_settings
            preset = DETAIL_PRESETS.get(s.preset, DETAIL_PRESETS["BALANCED"])
            for key, value in preset.items():
                if hasattr(s, key):
                    try:
                        setattr(s, key, value)
                    except Exception:
                        pass
            self.report({"INFO"}, f"Preset {s.preset} applied")
            return {"FINISHED"}

    class JASHORE_OT_build_stage(bpy.types.Operator):
        bl_idname = "jashore.build_stage"
        bl_label = "Build Selected Stage"
        bl_description = "Run one pipeline stage using the current sidebar settings"
        bl_options = {"REGISTER", "UNDO"}
        stage_id: bpy.props.EnumProperty(name="Stage", items=stage_items, default=0)
        data_dir: bpy.props.StringProperty(name="Data Folder", default="", subtype="DIR_PATH")

        def execute(self, context):
            sid = int(self.stage_id)
            builder = builder_for_stage(sid)
            if builder is None:
                self.report({"ERROR"}, f"Stage {sid:02d} has no build operator (foundation/data/UI only)")
                return {"CANCELLED"}
            start = time.perf_counter()
            ctx = None
            try:
                ctx = make_context(f"{sid:02d}", scene=context.scene,
                                   data_dir=self.data_dir or context.scene.jashore_settings.data_dir or None)
                ctx.settings = _settings_from_scene(context.scene)
                ctx.data = load_city_data(ctx.settings.data_dir if ctx.settings.data_dir else None)
                execute_stage(ctx, STAGE_BUILD_LABELS.get(sid, f"Stage {sid}"), builder)
                _persist(ctx, time.perf_counter() - start)
                persist_build_stats(ctx)
            except Exception as exc:
                tb = traceback.format_exc(limit=4)
                if ctx is not None:
                    ctx.error(str(exc))
                    _persist(ctx, time.perf_counter() - start)
                self.report({"ERROR"}, f"Stage {sid:02d} failed: {exc}")
                log(tb, "ERROR")
                return {"CANCELLED"}
            warnings = len(ctx.warnings)
            self.report({"INFO"}, f"Stage {sid:02d} done in {time.perf_counter() - start:.1f}s" +
                        (f" with {warnings} warnings" if warnings else ""))
            return {"FINISHED"}

    class JASHORE_OT_build_all(bpy.types.Operator):
        bl_idname = "jashore.build_all"
        bl_label = "Build Full City"
        bl_description = "Build terrain, water, roads, bridges, blocks, buildings and all detail stages"
        bl_options = {"REGISTER", "UNDO"}
        data_dir: bpy.props.StringProperty(name="Data Folder", default="", subtype="DIR_PATH")

        def execute(self, context):
            start = time.perf_counter()
            ctx = None
            failures = []
            try:
                ctx = make_context("ALL", scene=context.scene,
                                   data_dir=self.data_dir or context.scene.jashore_settings.data_dir or None)
                ctx.settings = _settings_from_scene(context.scene)
                ctx.data = load_city_data(ctx.settings.data_dir if ctx.settings.data_dir else None)
                for sid in BUILD_ORDER:
                    builder = builder_for_stage(sid)
                    if builder is None:
                        continue
                    try:
                        execute_stage(ctx, STAGE_BUILD_LABELS.get(sid, f"Stage {sid}"), builder)
                    except Exception as exc:
                        ctx.error(f"Stage {sid:02d}: {exc}")
                        failures.append(f"{sid:02d}")
                _persist(ctx, time.perf_counter() - start)
                persist_build_stats(ctx)
            except Exception as exc:
                if ctx is not None:
                    ctx.error(str(exc))
                    _persist(ctx, time.perf_counter() - start)
                self.report({"ERROR"}, f"Build failed: {exc}")
                return {"CANCELLED"}
            msg = f"Jashore built in {time.perf_counter() - start:.1f}s"
            if failures:
                msg += f" (stage failures: {', '.join(failures)})"
            self.report({"WARNING" if failures else "INFO"}, msg)
            return {"FINISHED"}

    class JASHORE_OT_apply_lighting(bpy.types.Operator):
        bl_idname = "jashore.apply_lighting"
        bl_label = "Apply Lighting Preset"
        bl_description = "Apply the selected lighting and atmosphere preset"
        bl_options = {"REGISTER", "UNDO"}

        def execute(self, context):
            try:
                ctx = make_context("15", scene=context.scene)
                ctx.settings = _settings_from_scene(context.scene)
                ctx.data = load_city_data(ctx.settings.data_dir if ctx.settings.data_dir else None)
                builder = builder_for_stage(15)
                execute_stage(ctx, "Lighting", builder, context.scene.jashore_settings.lighting_preset)
                _persist(ctx, 0.0)
            except Exception as exc:
                self.report({"ERROR"}, f"Lighting failed: {exc}")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Lighting preset {context.scene.jashore_settings.lighting_preset} applied")
            return {"FINISHED"}

    class JASHORE_OT_apply_camera(bpy.types.Operator):
        bl_idname = "jashore.apply_camera"
        bl_label = "Apply Camera Tour"
        bl_description = "Create cameras and timeline markers for the selected tour"
        bl_options = {"REGISTER", "UNDO"}

        def execute(self, context):
            try:
                ctx = make_context("16", scene=context.scene)
                ctx.settings = _settings_from_scene(context.scene)
                ctx.data = load_city_data(ctx.settings.data_dir if ctx.settings.data_dir else None)
                builder = builder_for_stage(16)
                execute_stage(ctx, "LOD & Cameras", builder)
                _persist(ctx, 0.0)
            except Exception as exc:
                self.report({"ERROR"}, f"Camera tour failed: {exc}")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Camera tour {context.scene.jashore_settings.camera_tour} ready")
            return {"FINISHED"}

    class JASHORE_OT_export(bpy.types.Operator):
        bl_idname = "jashore.export_scene"
        bl_label = "Export City"
        bl_description = "Export the city as GLB/GLTF/FBX/OBJ/BLEND and write a manifest"
        bl_options = {"REGISTER"}

        def execute(self, context):
            try:
                ctx = make_context("18", scene=context.scene)
                ctx.settings = _settings_from_scene(context.scene)
                ctx.data = load_city_data(ctx.settings.data_dir if ctx.settings.data_dir else None)
                builder = builder_for_stage(18)
                execute_stage(ctx, "Export", builder)
                _persist(ctx, 0.0)
            except Exception as exc:
                self.report({"ERROR"}, f"Export failed: {exc}")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Exported: {ctx.meta.get('export_path', '')}")
            return {"FINISHED"}

    class JASHORE_OT_report(bpy.types.Operator):
        bl_idname = "jashore.write_report"
        bl_label = "Generate Report"
        bl_description = "Write HTML, Markdown and JSON reports for the current build"
        bl_options = {"REGISTER"}

        def execute(self, context):
            try:
                ctx = make_context("19", scene=context.scene)
                ctx.settings = _settings_from_scene(context.scene)
                ctx.data = load_city_data(ctx.settings.data_dir if ctx.settings.data_dir else None)
                builder = builder_for_stage(19)
                execute_stage(ctx, "Reports", builder)
                _persist(ctx, 0.0)
            except Exception as exc:
                self.report({"ERROR"}, f"Report failed: {exc}")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Report written: {ctx.meta.get('report_path', '')}")
            return {"FINISHED"}

    class JASHORE_OT_clear(bpy.types.Operator):
        bl_idname = "jashore.clear_city"
        bl_label = "Clear Generated City"
        bl_description = "Remove all generated Jashore collections and their objects"
        bl_options = {"REGISTER", "UNDO"}

        def execute(self, context):
            removed = 0
            try:
                module = importlib.import_module(f"{PACKAGE_NAME}.stage_20_qa_docs")
                removed = int(module.clear_city(context.scene))
            except Exception as exc:
                self.report({"ERROR"}, f"Clear failed: {exc}")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Removed {removed} generated objects")
            return {"FINISHED"}

    class JASHORE_PT_main(bpy.types.Panel):
        bl_label = "Jashore City"
        bl_idname = "JASHORE_PT_main"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "Jashore"

        def draw(self, context):
            layout = self.layout
            s = context.scene.jashore_settings
            state = context.scene.jashore_state
            col = layout.column(align=True)
            col.label(text="Data & Preset", icon="FILE_FOLDER")
            col.prop(s, "data_dir")
            row = col.row(align=True)
            row.prop(s, "preset", text="")
            row.operator("jashore.apply_preset", text="Apply", icon="PRESET")
            col.prop(s, "seed")
            box = layout.box()
            box.label(text="Build", icon="MOD_BUILD")
            row = box.row(align=True)
            row.operator("jashore.build_all", text="Build Full City", icon="PLAY")
            row.operator("jashore.clear_city", text="", icon="TRASH")
            box.label(text="One Stage (opens stage picker)")
            box.operator_menu_enum("jashore.build_stage", "stage_id", text="Choose Stage...")
            col = layout.column(align=True)
            if state.last_stage:
                col.label(text=f"Last: stage {state.last_stage} in {state.last_build_time:.1f}s", icon="CHECKMARK")
            if state.last_errors:
                col.label(text="Errors: " + state.last_errors[:90], icon="ERROR")
            elif state.last_warnings:
                col.label(text="Warnings: " + state.last_warnings[:90], icon="INFO")
            layout.separator()
            col = layout.column(align=True)
            col.label(text="Lighting & Cameras", icon="LIGHT_SUN")
            col.prop(s, "lighting_preset", text="")
            col.operator("jashore.apply_lighting", icon="SHADING_RENDERED")
            col.prop(s, "camera_tour", text="")
            col.operator("jashore.apply_camera", icon="CAMERA_DATA")
            col = layout.column(align=True)
            col.label(text="Export & Reports", icon="EXPORT")
            col.operator("jashore.export_scene", icon="EXPORT")
            col.operator("jashore.write_report", icon="TEXT")

    class JASHORE_PT_quality(bpy.types.Panel):
        bl_label = "Detail & Quality"
        bl_idname = "JASHORE_PT_quality"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "Jashore"
        bl_parent_id = "JASHORE_PT_main"
        bl_options = {"DEFAULT_CLOSED"}

        def draw(self, context):
            layout = self.layout
            s = context.scene.jashore_settings
            col = layout.column(align=True)
            col.prop(s, "terrain_step")
            col.prop(s, "max_roads")
            col.prop(s, "max_buildings")
            col.prop(s, "max_trees")
            col.prop(s, "traffic_density")
            col.prop(s, "crowd_density")
            col.prop(s, "boat_count")
            col.separator()
            col.prop(s, "enable_animation")
            col.prop(s, "enable_water_animation")
            col.prop(s, "enable_night_lights")
            col.prop(s, "enable_lod")
            col.prop(s, "lod_active_tier")
            col.prop(s, "strict_qa")
            col.separator()
            col.prop(s, "export_format")
            col.prop(s, "export_directory")
            col.prop(s, "selected_only_export")

    UI_CLASSES = (JASHORE_PG_settings, JASHORE_PG_state, JASHORE_OT_apply_preset, JASHORE_OT_build_stage,
                  JASHORE_OT_build_all, JASHORE_OT_apply_lighting, JASHORE_OT_apply_camera,
                  JASHORE_OT_export, JASHORE_OT_report, JASHORE_OT_clear, JASHORE_PT_main, JASHORE_PT_quality)

    _scene_annotations = {
        "jashore_settings": bpy.props.PointerProperty(type=JASHORE_PG_settings),
        "jashore_state": bpy.props.PointerProperty(type=JASHORE_PG_state),
    }
else:
    UI_CLASSES = ()


def register() -> None:
    if bpy is None:
        return
    for cls in UI_CLASSES:
        try:
            bpy.utils.register_class(cls)
        except Exception as exc:
            log(f"UI register skipped {getattr(cls, '__name__', cls)}: {exc}", "WARN")
    if not hasattr(bpy.types.Scene, "jashore_settings"):
        bpy.types.Scene.jashore_settings = bpy.props.PointerProperty(type=JASHORE_PG_settings)
    if not hasattr(bpy.types.Scene, "jashore_state"):
        bpy.types.Scene.jashore_state = bpy.props.PointerProperty(type=JASHORE_PG_state)


def unregister() -> None:
    if bpy is None:
        return
    for prop in ("jashore_settings", "jashore_state"):
        try:
            delattr(bpy.types.Scene, prop)
        except Exception:
            pass
    for cls in reversed(UI_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
