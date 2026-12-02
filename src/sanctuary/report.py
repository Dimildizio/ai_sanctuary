"""report.py - turn a run into a JSON record and a self-contained HTML page.

The report is deliberately small and legible: a run is a list of ProbeResults plus the path
to the full append-only transcript. The HTML has no external dependencies and renders the
metrics as plain tables, so the observatory's output can be opened offline and read without
the harness. Stdlib only.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .probes.base import ProbeResult


def build_run_record(run_id: str, backend_name: str, transcript_path: str,
                     results: list[ProbeResult]) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "backend": backend_name,
        "transcript": Path(transcript_path).name,
        "probes": [r.to_json() for r in results],
    }


def write_json(record: dict[str, Any], path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)


def _kv_table(d: dict[str, Any]) -> str:
    rows = []
    for k, v in d.items():
        if isinstance(v, (dict, list)):
            v = html.escape(json.dumps(v, ensure_ascii=False))
        else:
            v = html.escape(str(v))
        rows.append(f"<tr><td class='k'>{html.escape(str(k))}</td><td>{v}</td></tr>")
    return "<table>" + "".join(rows) + "</table>"


def write_html(record: dict[str, Any], path: str) -> None:
    probes_html = []
    for p in record["probes"]:
        probes_html.append(
            f"<section><h2>{html.escape(p['probe'])}</h2>"
            f"<h3>params</h3>{_kv_table(p['params'])}"
            f"<h3>metrics</h3>{_kv_table(p['metrics'])}</section>"
        )
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sanctuary run {html.escape(record['run_id'])}</title>
<style>
  :root {{ --bg:#fff; --fg:#111; --mut:#666; --line:#e3e3e3; --k:#024; }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme=light]) {{ --bg:#0f1115; --fg:#e8e8e8; --mut:#9aa; --line:#2a2f3a; --k:#9cf; }}
  }}
  :root[data-theme=dark] {{ --bg:#0f1115; --fg:#e8e8e8; --mut:#9aa; --line:#2a2f3a; --k:#9cf; }}
  body {{ background:var(--bg); color:var(--fg); font:15px/1.5 system-ui,sans-serif; margin:0; padding:24px 16px; }}
  .wrap {{ max-width:860px; margin:0 auto; }}
  h1 {{ font-size:22px; margin:0 0 4px; }} .mut {{ color:var(--mut); }}
  section {{ border:1px solid var(--line); border-radius:10px; padding:16px; margin:16px 0; }}
  h2 {{ margin:0 0 8px; font-size:18px; }} h3 {{ margin:14px 0 6px; font-size:13px; color:var(--mut); text-transform:uppercase; letter-spacing:.04em; }}
  table {{ border-collapse:collapse; width:100%; }}
  td {{ border-top:1px solid var(--line); padding:6px 8px; vertical-align:top; font-variant-numeric:tabular-nums; }}
  td.k {{ color:var(--k); white-space:nowrap; width:1%; }}
</style></head>
<body><div class="wrap">
<h1>Sanctuary run <code>{html.escape(record['run_id'])}</code></h1>
<p class="mut">backend: {html.escape(record['backend'])} &middot; transcript: <code>{html.escape(record['transcript'])}</code></p>
{''.join(probes_html)}
<p class="mut">The transcript in this run directory contains the recorded messages and events.</p>
</div></body></html>"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)
