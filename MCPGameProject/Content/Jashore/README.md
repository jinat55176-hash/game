# Jashore Unreal map

The native prototype includes a fallback ground and mission logic, but the full
city geometry is imported separately from the generated Blender scene.

1. Export the desired Jashore scene as FBX from Blender (the balanced scene is
   preferable for a denser prototype).
2. Compile `MCPGameProject` in Unreal Engine 5.5.
3. In Unreal Editor's Python console, call
   `Tools/import_jashore_world.py::import_jashore_world` with the FBX path and
   `editor_scale=100.0`.
4. Open `/Game/Jashore/JashoreMap`, inspect bounds and collision, and disable the
   `Jashore_World` fallback ground only after the imported ground is visible.
5. Set the map game mode override to `JashoreGameModeBase` if it is not inherited
   from the project default.

The FBX and generated `.uasset`/`.umap` files are intentionally not committed as
large generated artifacts. Keep source assets in your normal asset storage and
use the import script to recreate them.
