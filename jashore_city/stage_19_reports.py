"""Stage 19 - Reports: JSON, Markdown and HTML summaries of the current city build."""
from __future__ import annotations

import html
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .stage_01_foundation import *  # noqa: F401,F403
from .stage_02_data_core import *  # noqa: F401,F403


def _report_dir(ctx: BuildContext) -> Path:
    raw = str(ctx.settings.export_directory or "").strip()
    if raw:
        base = Path(raw).expanduser()
    elif ctx.data is not None:
        base = ctx.data.data_dir.parent / "reports"
    else:
        base = Path.cwd() / "reports"
    base.mkdir(parents=True, exist_ok=True)
    return base


def collect_report_data(ctx: BuildContext) -> dict[str, Any]:
    city = ctx.data
    summary = city.summary() if city is not None else {}
    validation = validate_city_data(city) if city is not None else {}
    coverage = feature_coverage(city) if city is not None else []
    scene_objects = []
    if bpy is not None:
        for obj in ctx.scene.objects:
            stage = obj.get(f"{PROP_PREFIX}stage", "")
            if stage:
                scene_objects.append({"name": obj.name, "type": obj.type, "stage": str(stage),
                                      "triangles": int(obj.get(f"{PROP_PREFIX}triangles", 0) or 0)})
    stage_stats: dict[str, int] = {}
    for item in scene_objects:
        stage_stats[item["stage"]] = stage_stats.get(item["stage"], 0) + 1
    return {
        "title": "Jashore City Map - Build Report", "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "blender_version": getattr(getattr(bpy, "app", None), "version_string", "not running inside Blender") if bpy else "not running inside Blender",
        "settings": ctx.settings.to_dict() if hasattr(ctx.settings, "to_dict") else {},
        "data_summary": summary, "validation": validation, "coverage": coverage,
        "scene": {"objects_with_stage_tag": len(scene_objects), "by_stage": dict(sorted(stage_stats.items())),
                  "alembic": {}},
        "build_stats": dict(ctx.stats), "warnings": list(ctx.warnings), "errors": list(ctx.errors),
        "meta": {k: v for k, v in ctx.meta.items() if isinstance(v, (str, int, float, bool, list, dict))},
        "attribution": "Map data (c) OpenStreetMap contributors, ODbL 1.0. Coordinates are illustrative, not survey-grade.",
    }


def _markdown(data: dict[str, Any]) -> str:
    lines = [f"# {data['title']}", "", f"Generated: {data['generated_utc']}  ", f"Blender: {data['blender_version']}", "",
             "## Data summary", ""]
    for key, value in data["data_summary"].items():
        if not isinstance(value, (dict, list)):
            lines.append(f"- **{key}**: {value}")
    lines += ["", "## Scene objects by stage", "", "| Stage | Objects |", "|---|---:|"]
    for stage, count in data["scene"]["by_stage"].items():
        lines.append(f"| {stage} | {count} |")
    lines += ["", "## Build statistics", "", "| Counter | Value |", "|---|---:|"]
    for key, value in sorted(data["build_stats"].items()):
        lines.append(f"| {key} | {value} |")
    if data["warnings"]:
        lines += ["", "## Warnings", ""] + [f"- {w}" for w in data["warnings"]]
    if data["errors"]:
        lines += ["", "## Errors", ""] + [f"- {e}" for e in data["errors"]]
    lines += ["", "## Attribution", "", data["attribution"], ""]
    return "\n".join(lines)


def _html(data: dict[str, Any]) -> str:
    esc = html.escape
    rows = "".join(f"<tr><td>{esc(str(k))}</td><td>{esc(str(v))}</td></tr>" for k, v in sorted(data["build_stats"].items()))
    cov = "".join(f"<tr><td>{esc(str(c.get('feature', c.get('label', ''))))}</td><td>{esc(str(c.get('status', c.get('covered', ''))))}</td></tr>" for c in data["coverage"] if isinstance(c, dict))
    warns = "".join(f"<li>{esc(w)}</li>" for w in data["warnings"]) or "<li>None</li>"
    errs = "".join(f"<li>{esc(e)}</li>" for e in data["errors"]) or "<li>None</li>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(data['title'])}</title><style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:0;background:#f4f1ea;color:#1e2a27;line-height:1.5}}
main{{max-width:960px;margin:0 auto;padding:28px 20px 60px}}h1{{font-size:1.7rem;margin:0 0 4px}}
.meta{{color:#5b655f;font-size:.9rem}}section{{background:#fff;border:1px solid #dcd6c8;border-radius:10px;padding:18px 20px;margin-top:18px}}
h2{{font-size:1.1rem;margin:0 0 10px}}table{{border-collapse:collapse;width:100%;font-size:.92rem}}
td,th{{text-align:left;padding:6px 8px;border-bottom:1px solid #e8e3d8}}td:last-child{{text-align:right;font-variant-numeric:tabular-nums}}
code{{background:#eef0eb;padding:1px 5px;border-radius:4px}}footer{{margin-top:20px;font-size:.82rem;color:#5b655f}}
</style></head><body><main><h1>{esc(data['title'])}</h1>
<p class="meta">Generated {esc(data['generated_utc'])} &middot; Blender {esc(str(data['blender_version']))}</p>
<section><h2>Build statistics</h2><table>{rows or '<tr><td colspan="2">No build counters were recorded yet.</td></tr>'}</table></section>
<section><h2>Feature coverage</h2><table>{cov or '<tr><td colspan="2">No coverage data.</td></tr>'}</table></section>
<section><h2>Warnings</h2><ul>{warns}</ul><h2>Errors</h2><ul>{errs}</ul></section>
<section><h2>Data summary</h2><pre><code>{esc(json.dumps(data['data_summary'], indent=2, ensure_ascii=False))}</code></pre></section>
<footer>{esc(data['attribution'])}</footer></main></body></html>"""


def build_reports(ctx: BuildContext) -> dict[str, Any]:
    start = time.perf_counter()
    out_dir = _report_dir(ctx)
    data = collect_report_data(ctx)
    json_path = out_dir / "jashore_report.json"
    md_path = out_dir / "jashore_report.md"
    html_path = out_dir / "jashore_report.html"
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    md_path.write_text(_markdown(data), encoding="utf-8")
    html_path.write_text(_html(data), encoding="utf-8")
    ctx.meta["report_path"] = str(html_path)
    ctx.meta["report_files"] = [str(json_path), str(md_path), str(html_path)]
    result = {"report_path": str(html_path), "json_path": str(json_path), "markdown_path": str(md_path),
              "seconds": round(time.perf_counter() - start, 3)}
    ctx.meta["reports"] = result
    return result


def build(ctx: BuildContext) -> dict[str, Any]:
    return build_reports(ctx)


def register() -> None:
    pass


def unregister() -> None:
    pass
