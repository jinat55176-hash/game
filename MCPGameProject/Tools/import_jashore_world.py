"""Import a generated Jashore FBX into an Unreal 5.5 editor map.

Run this function from Unreal Editor's Python console after compiling the
MCPGameProject module::

    import sys
    sys.path.append(r"C:/path/to/game/MCPGameProject/Tools")
    from import_jashore_world import import_jashore_world
    import_jashore_world(r"C:/path/to/jashore_city.fbx", editor_scale=100.0)

The script is intentionally editor-only. It is not executed by the game runtime.
"""

import os

import unreal


IMPORT_FOLDER = "/Game/Jashore/Imported"
MAP_PATH = "/Game/Jashore/JashoreMap"


def _configure_import_options(options, editor_scale):
    """Set options when present, keeping the script usable across UE 5.x updates."""
    settings = {
        "set_editor_scale": editor_scale,
        "set_import_mesh": True,
        "set_import_animations": False,
        "set_import_materials": True,
        "set_import_textures": True,
        "set_import_as_skeletal": False,
        "set_create_physics_asset": False,
        "set_replace_existing": True,
    }
    for method_name, value in settings.items():
        if hasattr(options, method_name):
            getattr(options, method_name)(value)


def import_jashore_world(fbx_path, editor_scale=100.0):
    """Import FBX static meshes and place them in /Game/Jashore/JashoreMap.

    editor_scale=100 converts the generator's metre-based FBX coordinates to
    Unreal centimetres. Verify the imported bounds before disabling the fallback
    ground. Existing imported actors with the same labels are not duplicated.
    """
    fbx_path = os.path.abspath(fbx_path)
    if not os.path.isfile(fbx_path):
        raise FileNotFoundError("Jashore FBX not found: " + fbx_path)

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    options = unreal.FbxImportOptions()
    _configure_import_options(options, editor_scale)
    asset_tools.import_fbx(fbx_path, IMPORT_FOLDER, options)

    if not unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH):
        unreal.EditorLevelLibrary.new_level(MAP_PATH)
    unreal.EditorLevelLibrary.load_level(MAP_PATH)

    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    asset_data = registry.get_assets_by_path(
        IMPORT_FOLDER, recursive=True, include_only_on_disk_assets=False)
    existing_labels = {
        actor.get_actor_label() for actor in unreal.EditorLevelLibrary.get_all_level_actors()
    }
    placed = 0
    for data in asset_data:
        if data.asset_class != "StaticMesh":
            continue
        mesh = unreal.load_asset(data.object_path)
        if not isinstance(mesh, unreal.StaticMesh):
            continue
        label = "Jashore_" + mesh.get_editor_property("asset_name")
        if label in existing_labels:
            continue
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            "StaticMeshActor", unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0))
        actor.set_editor_property("static_mesh", mesh)
        actor.set_actor_label(label)
        existing_labels.add(label)
        placed += 1

    # The native game mode can spawn this actor automatically. If it is placed
    # here, disable the fallback ground after checking the imported map bounds.
    try:
        world_actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            "MCPGameProject.JashoreWorld",
            unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0))
        world_actor.set_editor_property("bCreateFallbackGround", False)
        world_actor.set_actor_label("Jashore_World")
    except Exception as exc:
        print("Jashore world actor setup skipped: " + str(exc))

    unreal.EditorLevelLibrary.save_current_level()
    print("Jashore import complete: %d static mesh actors placed in %s" % (placed, MAP_PATH))
    return placed
