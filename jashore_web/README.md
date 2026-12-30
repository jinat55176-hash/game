# Jashore Browser Open-World Prototype — Phase 1

An interactive Three.js open-world prototype using the supplied Jashore OSM
extract. Phase 1 adds an original procedural player car, arcade driving and
collision physics, a third-person chase camera, and on-foot/vehicle switching.
It is a playable prototype, not a complete survey, an exact GTA4 copy, or a
photorealistic game. Visual refinement and the final beginner delivery PDF are
planned as the next phase.

## Run

```bash
cd jashore_web
npm install
npm run dev
```

The Vite server binds to `0.0.0.0` for the Arena preview. `npm run build` creates
the production bundle in `dist/`. Run the GPU-independent handling tests with:

```bash
npm run test:physics
```

## Playable features

- Collision-aware third-person roaming with WASD/arrow keys and sprint.
- Walk near the original red player car and press `C` to enter it; press `C`
  again to exit. The car has acceleration, braking/reverse, steering, grip,
  handbrake drift, collision response, wheel animation, and a speed/gear HUD.
- Driving uses a third-person chase camera. Drag to look around the car and use
  the mouse wheel to adjust chase distance. Orbit/satellite cameras remain
  available, and photography is intentionally on-foot only in Phase 1.
- Walk, orbit (`O`), and overhead satellite (`V`) cameras; drag to rotate and use
  the mouse wheel for orbit/satellite zoom.
- Click a building to inspect its OSM ID, footprint source, and estimated-height
  note. Double-click or use **Focus camera** for building-level inspection.
- A comprehensive searchable map with roads, water, mapped areas, building
  footprints, landmarks, districts, layer toggles, and click-to-focus navigation.
- Four photography missions, photo capture/album, scoring, and local progress.
- Ambient generated pedestrians, vehicles, and boats (not real people).
- Balanced, high/cinematic, and performance graphics settings.

## Data scope and accuracy

The compact fallback in `public/data` contains **50 building-tagged OSM ways**
and **55 mapped area polygons**. The optional full extract in
`public/full-data` contains **93,381 building polygon parts**, **1,365 water
polygons**, **172 area polygons**, and **2,818 road parts** for the requested
BBBike bbox. It is an OSM-derived visualization dataset, not a complete survey.

The full extract has no direct OSM height tags; 6 buildings use
`building:levels`, and the remaining heights are illustrative estimates. All
height estimates are labeled in `heightSource`/`heightEstimated`. Facade windows,
rooftop equipment, vegetation, and other small details are illustrative, not
surveyed measurements. Landmark ways that are campus/open-ground polygons remain
area polygons rather than solid building blocks. Point-only places are markers,
not invented buildings. The optional **Context** layer adds deterministic
procedural massing; it is off by default, is labeled illustrative, and is never
survey data.

### One-file full dataset download

`google_drive/jashore_complete_osm.zip` contains the original GeoPackage, the
browser-ready `public/full-data` directory, attribution, checksums, and usage
notes. Extract `public/full-data` into `jashore_web/public/full-data` to enable
the full dataset; the app detects it automatically and otherwise uses the compact
fallback. No code execution is needed to open the raw GeoPackage in a GIS app.

To regenerate the area layer from the bundled raw extract:

```bash
python jashore_city/tools/prepare_areas.py
```

OSM data: © OpenStreetMap contributors, ODbL 1.0. See
`jashore_city/data/OSM_ATTRIBUTION.txt`.

## Controls

| Input | Action |
| --- | --- |
| W/A/S/D or arrow keys | Move on foot; accelerate/brake and steer while driving |
| Shift | Sprint on foot; handbrake while driving |
| C | Enter/exit the nearby player vehicle |
| Space | Handbrake while driving (photo capture remains E on foot) |
| Drag | Look / rotate the current camera; orbit the chase camera while driving |
| Mouse wheel | Zoom in orbit/satellite mode or adjust driving chase distance |
| O | Toggle orbit camera |
| V | Toggle satellite camera |
| F | Focus selected object or active mission |
| Click / double-click | Inspect / focus a building |
| P | Toggle photography mode |
| E / Capture | Take a photo in photography mode |
| M | Open comprehensive map |
| B | Open photo album |
| H / F1 | Help |
| Esc | Close a panel / exit photo mode |

## Phase 1 validation and scope

The production build and browser checks cover loading, all four missions,
camera modes, map search/focus, context toggling, collision response, and
mobile/short-screen layouts. The vehicle module also has deterministic tests
for acceleration, braking/reverse, steering, collision response, and handbrake
lateral movement. Browser handling checks use the implemented game render,
not an AI-generated concept image.

Phase 1 is the playable prototype milestone. It does not claim exact GTA4
graphics, assets, physics, or a guaranteed frame rate on the i5-7th-gen/8 GB/
GTX 730 laptop. The next milestone is visual/gameplay refinement, performance
tuning on the actual laptop, separate delivery files, and the beginner PDF with
from-zero placement and run instructions.
