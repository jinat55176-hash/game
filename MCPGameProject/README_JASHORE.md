# Jashore Open World + Missions — Unreal 5.5 prototype

This project now contains a native Unreal gameplay prototype using the supplied
Jashore generator's landmark coordinates. It is **not** a finished AAA game.

## Included

- `AJashoreCharacter`: third-person movement, mouse look, sprint, jump and interact,
  with a simple fallback body until a character mesh is assigned.
- `UJashoreMissionComponent`: four sequential Jashore missions, distance checks,
  interaction radius, score and completion state.
- `AJashoreHUD`: mission, objective, distance, score and control help.
- `AJashoreWorld`: fallback collision ground for the prototype.
- `AJashoreMissionMarker`: active/completed world-space objective beacons.
- `Content/JashoreData/missions.json`: mission coordinates derived from the
  supplied `jashore_city/data/landmarks.json`.
- `Tools/import_jashore_world.py`: editor-only FBX import helper for the full
  generated city.

## Build and run in Unreal Engine 5.5

1. Install Unreal Engine 5.5 and generate Visual Studio project files for
   `MCPGameProject.uproject`.
2. Build the `MCPGameProjectEditor` target so the new C++ classes compile.
3. Open the project and load a map. The project default game mode is set to
   `JashoreGameModeBase`; for a custom map, set **World Settings → GameMode
   Override → JashoreGameModeBase**.
4. Press **Play**. The fallback ground is at Z=0 and the player starts above it.
5. For the full generated city, follow `Content/Jashore/README.md` and run the
   FBX import helper. Verify scale, bounds and collision before disabling the
   fallback ground.

## Controls

| Input | Action |
|---|---|
| W/A/S/D | Move |
| Mouse | Look |
| Left Shift | Sprint while held |
| Space | Jump |
| E | Complete the active mission when inside its radius |

Mission coordinates use **100 Unreal units per metre**. The HUD shows distance in
metres. Missions are sequential, but movement between them is unrestricted.

## Validation status

Run the engine-independent checks with:

```bash
python3 MCPGameProject/Tools/validate_jashore_game.py
python3 -m py_compile MCPGameProject/Tools/import_jashore_world.py
```

This sandbox does not contain Unreal Editor or UnrealBuildTool. The C++ and editor
Python additions have **not** been compiled or playtested in Unreal here. JSON,
source structure and Python syntax can be checked locally, but a real Unreal
build and Play In Editor test are still required. The fallback prototype is not
a substitute for the full imported Jashore map, and no hardware-FPS or final
photorealistic claim is made.
