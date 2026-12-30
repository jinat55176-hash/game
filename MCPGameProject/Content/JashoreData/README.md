# Jashore prototype data

`missions.json` uses coordinates from the supplied `jashore_city/data/landmarks.json`.
The game uses **100 Unreal units per metre** (1 Unreal unit = 1 cm), matching the
character capsule and camera settings. The source data is illustrative OSM-derived
data, not survey-grade geography; see `OSM_ATTRIBUTION.txt`.

If the JSON is unavailable in a packaged build, the native component falls back to
the same four mission definitions. For a shipping build, include this directory as
an additional non-asset data directory or move the definitions into a DataTable.
