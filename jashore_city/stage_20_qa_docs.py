"""Stage 20 - QA and docs: data validation, workspace audit, cleanup and documentation."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403

REQUIRED_DATA_FILES = ("city_manifest.json", "geography.json", "roads.json", "water.json", "landmarks.json",
                       "OSM_ATTRIBUTION.txt")
REQUIRED_FUNCTIONS = {
    "stage_01_foundation": ("BuildContext", "MeshBuilder"),
    "stage_02_data_core": ("CityData", "load_city_data"),
    "stage_03_terrain": ("build",),
    "stage_04_water": ("build",),
    "stage_05_roads": ("build",),
    "stage_06_bridges": ("build",),
    "stage_07_blocks": ("build", "build_blocks", "generate_parcels"),
    "stage_08_buildings": ("build", "build_buildings"),
    "stage_09_landmarks": ("build", "build_landmarks"),
    "stage_10_greenery": ("build", "build_greenery"),
    "stage_11_traffic": ("build", "build_traffic"),
    "stage_12_signals": ("build", "build_signals"),
    "stage_13_crowds": ("build", "build_crowds"),
    "stage_14_boats": ("build", "build_boats"),
    "stage_15_lighting": ("build", "build_lighting"),
    "stage_16_lod_cameras": ("build", "build_lod_cameras"),
    "stage_17_ui": ("register", "unregister"),
    "stage_18_export": ("build", "build_export"),
    "stage_19_reports": ("build", "build_reports"),
    "stage_20_qa_docs": ("build", "build_qa_docs", "clear_city"),
}


def clear_city(scene: Any = None) -> int:
    """Remove every object inside the generated Jashore root collection and its children."""
    if bpy is None:
        return 0
    scene = scene or bpy.context.scene
    root = bpy.data.collections.get(COLLECTIONS["root"])
    if root is None:
        return 0
    removed = 0
    colls = []

    def _collect(coll):
        colls.append(coll)
        for child in coll.children:
            _collect(child)

    _collect(root)
    for obj in list(root.all_objects):
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
            removed += 1
        except Exception:
            pass
    for coll in reversed(colls[1:]):
        try:
            for parent in bpy.data.collections:
                if coll.name in parent.children:
                    parent.children.unlink(coll)
            bpy.data.collections.remove(coll)
        except Exception:
            pass
    return removed


def package_root() -> Path:
    return Path(__file__).resolve().parent


def project_root() -> Path:
    parent = package_root().parent
    # Support both <project>/jashore_city and <project>/script/jashore_city.
    return parent.parent if parent.name == "script" else parent


def audit_modules() -> dict[str, Any]:
    import importlib
    package = __package__ or "jashore_city"
    present, missing, line_counts = [], [], {}
    script_dir = package_root()
    for path in sorted(script_dir.glob("stage_*.py")):
        try:
            line_counts[path.name] = len(path.read_text(encoding="utf-8").splitlines())
        except Exception:
            line_counts[path.name] = 0
    init_file = script_dir / "__init__.py"
    line_counts["__init__.py"] = len(init_file.read_text(encoding="utf-8").splitlines()) if init_file.exists() else 0
    for mod_name, funcs in REQUIRED_FUNCTIONS.items():
        try:
            module = importlib.import_module(f"{package}.{mod_name}")
            absent = [fn for fn in funcs if not hasattr(module, fn)]
            if absent:
                missing.append(f"{mod_name}: {', '.join(absent)}")
            else:
                present.append(mod_name)
        except Exception as exc:
            missing.append(f"{mod_name}: import failed ({exc})")
    return {"module_count": len(present), "present": present, "missing": missing, "line_counts": line_counts,
            "script_lines": sum(line_counts.values())}


def audit_data(ctx: BuildContext) -> dict[str, Any]:
    out = {"files": {}, "missing": []}
    city = ctx.data
    if city is None:
        out["missing"].append("CityData not loaded")
        return out
    for name in REQUIRED_DATA_FILES:
        path = city.data_dir / name
        out["files"][name] = path.exists()
        if not path.exists():
            out["missing"].append(name)
    out["raw_osm_extract"] = (city.data_dir / "osm_jashore_extract.json").exists()
    try:
        out["validation"] = validate_city_data(city)
    except Exception as exc:
        out["validation"] = {"valid": False, "error": str(exc)}
    return out


def write_docs(ctx: BuildContext, audit: dict[str, Any]) -> Path:
    raw = str(ctx.settings.export_directory or "").strip()
    target_dir = Path(raw).expanduser() if raw else project_root()
    target_dir.mkdir(parents=True, exist_ok=True)
    doc_path = target_dir / "DOCS_GENERATED.md"
    counts = {k: v for k, v in audit.get("module_audit", {}).get("line_counts", {}).items()}
    lines = ["# Jashore City Map Generator - Generated Notes", "",
             f"Audit time: {datetime.now(timezone.utc).isoformat(timespec='seconds')}", "",
             "## Installation in Blender", "",
             "1. Zip the `jashore_city` package folder (or the delivered ZIP's `script/jashore_city` folder) and install it via "
             "Edit > Preferences > Add-ons > Install from Disk (select the .zip containing `__init__.py` at its root).",
             "2. Open View3D > Sidebar (N) > Jashore.",
             "3. Set the Data Folder to the delivered `data` directory if the add-on cannot find it automatically.",
             "4. Click **Build Full City**, then use Lighting & Cameras, Export and Reports.", "",
             "## Data folder discovery order", "",
             "`data_dir` scene property > `JASHORE_CITY_DATA` environment variable > `data` next to the `script` folder.",
             "When installed as an add-on archive, set the Data Folder explicitly in the sidebar.", "",
             "## Line audit (this build)", "", "| File | Lines |", "|---|---:|"]
    for name, count in counts.items():
        lines.append(f"| {name} | {count} |")
    lines.append(f"| **Total** | **{sum(counts.values())}** |")
    lines += ["", "## Honest scope note", "",
              "This delivery implements all 20 pipeline stages as modules, but the requested 20,000-line target was not reached in this build. "
              "Street layout, water, landmarks, buildings and scenario layers are procedural and OSM-derived (ODbL); they are illustrative and not survey-grade. "
              "Run the add-on in Blender 5.0.1 and generate a small preset first to verify viewport performance on your machine.", ""]
    doc_path.write_text("\n".join(lines), encoding="utf-8")
    return doc_path


def build_qa_docs(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    ctx.stats  # ensure context lifecycle is initialised
    data_audit = audit_data(ctx)
    module_audit = audit_modules()
    audit = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "data": data_audit,
             "module_audit": module_audit}
    doc_path = write_docs(ctx, audit)
    audit["docs_path"] = str(doc_path)
    validation = data_audit.get("validation", {})
    validation_ok = bool(validation.get("ok", validation.get("valid", False)))
    audit["passed"] = not module_audit["missing"] and not data_audit["missing"] and validation_ok
    ctx.meta["qa"] = audit
    summary = {"passed": audit["passed"], "modules": module_audit["module_count"],
               "missing_modules": module_audit["missing"], "missing_data": data_audit["missing"],
               "script_lines": module_audit["script_lines"], "docs_path": str(doc_path),
               "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["qa_summary"] = summary
    if ctx.settings.strict_qa and not audit["passed"]:
        ctx.warn("Strict QA is enabled and audit did not fully pass: " + "; ".join(module_audit["missing"][:4]))
    return summary


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_qa_docs(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
