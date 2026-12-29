# Jashore Browser Open-World Prototype

An interactive Three.js visualization of the supplied Jashore OSM extract. It is a
stylized browser prototype, not a complete survey or a photorealistic game.

## Run

```bash
cd jashore_web
npm install
npm run dev
```

The Vite server binds to `0.0.0.0` for the Arena preview. `npm run build` creates
the production bundle in `dist/`.

## Playable features

- Collision-aware third-person roaming with WASD/arrow keys and sprint.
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

The supplied extract contains **50 building-tagged OSM ways**, not every building
in Jashore. Only those building-tagged ways are extruded as OSM buildings. The
additional `public/data/areas.json` file contains **55 mapped area polygons** for
schools, parks, grounds, and similar features.

OSM has no height or `building:levels` tags in this extract. Building heights,
facade windows, rooftop equipment, and other small details are therefore
**illustrative estimates**, not surveyed measurements. Landmark ways that are
campus/open-ground polygons remain area polygons rather than solid building
blocks. The optional **Context** layer adds deterministic procedural massing;
it is off by default, is labeled illustrative, and is never survey data.

To regenerate the area layer from the bundled raw extract:

```bash
python jashore_city/tools/prepare_areas.py
```

OSM data: © OpenStreetMap contributors, ODbL 1.0. See
`jashore_city/data/OSM_ATTRIBUTION.txt`.

## Controls

| Input | Action |
| --- | --- |
| W/A/S/D or arrow keys | Move in walk mode |
| Shift | Sprint |
| Drag | Look / rotate the current camera |
| Mouse wheel | Zoom in orbit or satellite mode |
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

## Validation

The production build and browser checks cover loading, all four missions,
camera modes, map search/focus, context toggling, collision response, and
mobile/short-screen layouts.
