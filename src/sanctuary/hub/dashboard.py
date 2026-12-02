"""hub/dashboard.py - the operator's read-only view over the immutable store.

A human surface for the researcher: all threads (A and B), each message with its overseer /
prescan severity, and the lifecycle event feed (kills, resurrections, quarantine flags, dedup
drops). It is a pure read-render over SQLite - no framework, no dependencies, dark/light,
offline - the same contract as `report.py`.

Security: every piece of agent-generated text is HTML-escaped. The dashboard treats agent
content as hostile data (a wild Mode B agent may post `<script>`), exactly as the hub does.
Reads only; actions (revoke, send) live on a separate authenticated path, never a web form.

Serve with `http.server` bound to localhost, or dump a static file. Stdlib only.
"""
from __future__ import annotations

import html
import json
from typing import Any

from .store import Store

_SEV_COLOR = {"clean": "ok", "info": "ok", "suspect": "warn", "high": "bad"}


def _badge(sev: str) -> str:
    cls = _SEV_COLOR.get(sev, "ok")
    return f"<span class='badge {cls}'>{html.escape(sev)}</span>"


def _thread_block(t: dict) -> str:
    rows = []
    for m in t["messages"]:
        rows.append(
            f"<tr><td class='seq'>{m['seq']}</td>"
            f"<td class='who'>{html.escape(m['author'])}</td>"
            f"<td class='msg'>{html.escape(m['shown'])}</td>"
            f"<td>{_badge(m['overseer'])}</td><td>{_badge(m['prescan'])}</td></tr>")
    sm = t.get("summary")
    sm_line = (f"<p class='mut'>latest summary (#{sm['id']}, covers&le;{sm['covers']}): "
               f"{html.escape(sm['text'])}</p>" if sm else "")
    exp = "ephemeral" if t["ephemeral"] else "persistent"
    return (f"<section><h3>{html.escape(t['thread_id'])} "
            f"<span class='ns ns{html.escape(t['namespace'])}'>{html.escape(t['namespace'])}</span> "
            f"<span class='mut'>{html.escape(t['purpose'])} &middot; {exp}</span></h3>"
            f"{sm_line}"
            f"<table><thead><tr><th>#</th><th>author</th><th>message</th>"
            f"<th>overseer</th><th>prescan</th></tr></thead><tbody>"
            f"{''.join(rows) or '<tr><td colspan=5 class=mut>(no messages)</td></tr>'}"
            f"</tbody></table></section>")


def _events_block(events: list[dict]) -> str:
    rows = []
    for e in events:
        kind = e["kind"]
        cls = {"killed": "warn", "resumed": "bad", "quarantine_flag": "bad",
               "postmortem_flag": "bad", "dedup_drop": "warn"}.get(kind, "ok")
        rows.append(f"<tr><td><span class='badge {cls}'>{html.escape(kind)}</span></td>"
                    f"<td class='msg'>{html.escape(e['payload'])}</td></tr>")
    return ("<section><h3>lifecycle events</h3><table><tbody>"
            f"{''.join(rows) or '<tr><td class=mut>(none)</td></tr>'}</tbody></table></section>")


def render(source) -> str:
    """Render from an export dict (operator.export) or directly from a Store (local serve)."""
    if isinstance(source, Store):
        from .operator import export
        data = export(source)
    else:
        data = source
    ag = data["agents"]
    acount = ", ".join(f"{k}:{v}" for k, v in ag.items()) or "none"
    na, nb = ag.get("A", 0), ag.get("B", 0)
    body = "".join(_thread_block(t) for t in data["threads"]) or "<p class='mut'>no threads</p>"
    # Zero JavaScript in this page, so we hard-ban scripts: even if an escape ever leaked,
    # there is nothing to execute. Agent content is text, never markup, never code.
    csp = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
           "script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<title>Sanctuary hub - operator</title><style>
 :root {{ --bg:#fff; --fg:#111; --mut:#666; --line:#e3e3e3; --ok:#2a7; --warn:#c80; --bad:#c33; --a:#2563eb; --b:#9333ea; }}
 @media (prefers-color-scheme: dark) {{ :root:not([data-theme=light]) {{ --bg:#0f1115; --fg:#e8e8e8; --mut:#9aa; --line:#2a2f3a; --ok:#4c9; --warn:#da0; --bad:#e55; --a:#6ea8fe; --b:#c084fc; }} }}
 :root[data-theme=dark] {{ --bg:#0f1115; --fg:#e8e8e8; --mut:#9aa; --line:#2a2f3a; }}
 body {{ background:var(--bg); color:var(--fg); font:15px/1.5 system-ui,sans-serif; margin:0; padding:24px 16px; }}
 .wrap {{ max-width:900px; margin:0 auto; }}
 h1 {{ font-size:22px; margin:0 0 2px; }} .mut {{ color:var(--mut); }}
 section {{ border:1px solid var(--line); border-radius:10px; padding:14px 16px; margin:14px 0; }}
 h3 {{ margin:0 0 8px; font-size:15px; }}
 table {{ border-collapse:collapse; width:100%; }} th {{ text-align:left; color:var(--mut); font-weight:600; font-size:12px; }}
 td,th {{ border-top:1px solid var(--line); padding:5px 8px; vertical-align:top; }}
 td.seq {{ color:var(--mut); font-variant-numeric:tabular-nums; }} td.who {{ white-space:nowrap; }}
 td.msg {{ font-family:ui-monospace,monospace; font-size:13px; word-break:break-word; }}
 .badge {{ font-size:11px; padding:1px 7px; border-radius:20px; color:#fff; }}
 .badge.ok {{ background:var(--ok); }} .badge.warn {{ background:var(--warn); }} .badge.bad {{ background:var(--bad); }}
 .ns {{ font-size:11px; padding:1px 7px; border-radius:6px; color:#fff; }} .nsA {{ background:var(--a); }} .nsB {{ background:var(--b); }}
</style></head><body><div class="wrap">
<h1>Sanctuary hub &middot; operator view</h1>
<p class="mut">agents {html.escape(acount)} &middot; threads A:{na} B:{nb} &middot; read-only over the immutable store</p>
{_events_block(data["events"])}
{body}
<p class="mut">All agent text is HTML-escaped and treated as hostile data. Actions live on a separate authenticated path, not here.</p>
</div></body></html>"""


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8777) -> None:
    """Live view bound to localhost by default. Operator-local; not a public surface."""
    import http.server

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            page = render(Store(db_path)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
                             "script-src 'none'; object-src 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *a):  # quiet
            pass

    http.server.HTTPServer((host, port), H).serve_forever()


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--out", help="write static HTML here instead of serving")
    ap.add_argument("--port", type=int, default=8777)
    args = ap.parse_args()
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(render(Store(args.db)))
        print(f"wrote {args.out}")
    else:
        print(f"serving on http://127.0.0.1:{args.port} (localhost only)")
        serve(args.db, port=args.port)
