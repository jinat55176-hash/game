"""Jashore City Map Generator - Blender add-on entry point."""
bl_info = {
    "name": "Jashore City Map Generator",
    "author": "Freecode build for the Jashore project",
    "version": (1, 0, 0),
    "blender": (5, 0, 1),
    "location": "View3D > Sidebar > Jashore",
    "description": "Procedural Jashore city map from OpenStreetMap data (20 stages)",
    "category": "Add Mesh",
}

MODULES = (
    "stage_01_foundation", "stage_02_data_core", "stage_03_terrain", "stage_04_water",
    "stage_05_roads", "stage_06_bridges", "stage_07_blocks", "stage_08_buildings",
    "stage_09_landmarks", "stage_10_greenery", "stage_11_traffic", "stage_12_signals",
    "stage_13_crowds", "stage_14_boats", "stage_15_lighting", "stage_16_lod_cameras",
    "stage_17_ui", "stage_18_export", "stage_19_reports", "stage_20_qa_docs",
)


def register():
    import importlib
    for name in MODULES:
        module = importlib.import_module(f"{__name__}.{name}")
        if hasattr(module, "register"):
            module.register()


def unregister():
    import importlib
    for name in reversed(MODULES):
        module = importlib.import_module(f"{__name__}.{name}")
        if hasattr(module, "unregister"):
            module.unregister()
