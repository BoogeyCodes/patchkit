"""A FastAPI diff viewer over patchkit.

Paste a unified diff and see it rendered — a summary, a per-file diffstat, and each hunk with old/new
line numbers and coloured add/remove lines — then dry-run **apply** a file's change to pasted content
to check the result. The views reuse :mod:`patchkit.parser` and :mod:`patchkit.view`, and every page
has a JSON twin.
"""

from __future__ import annotations

from importlib import resources
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse

from patchkit.parser import PatchError, parse_patch
from patchkit.view import apply_to_file, patch_view, stat_bars, summary

_SAMPLE = """\
diff --git a/greet.py b/greet.py
index 1a2b3c4..5d6e7f8 100644
--- a/greet.py
+++ b/greet.py
@@ -1,5 +1,6 @@
 def greet(name):
-    return "Hi " + name
+    if not name:
+        name = "stranger"
+    return f"Hello, {name}!"

 print(greet("Ada"))
diff --git a/README.md b/README.md
index 000aaa1..000bbb2 100644
--- a/README.md
+++ b/README.md
@@ -1,2 +1,2 @@
 # demo
-A tiny greeter.
+A friendly greeter with a fallback name.
"""


def _templates():
    directory = resources.files("patchkit") / "templates"
    from fastapi.templating import Jinja2Templates

    return Jinja2Templates(directory=str(directory))


def _render_context(diff: str) -> dict[str, Any]:
    try:
        patch = parse_patch(diff)
    except PatchError as exc:
        return {"diff": diff, "error": str(exc)}
    return {
        "diff": diff,
        "summary": summary(patch),
        "stat": stat_bars(patch),
        "files": patch_view(patch),
        "paths": patch.paths(),
    }


def create_app() -> FastAPI:
    app = FastAPI(title="patchkit — diff viewer")
    templates = _templates()

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request=request, name="index.html", context=_render_context(_SAMPLE))

    @app.post("/", response_class=HTMLResponse)
    def render(request: Request, diff: str = Form("")) -> HTMLResponse:
        context = _render_context(diff) if diff.strip() else {"diff": diff, "error": "paste a unified diff"}
        return templates.TemplateResponse(request=request, name="index.html", context=context)

    @app.post("/api/parse")
    def api_parse(payload: dict[str, Any]) -> JSONResponse:
        try:
            patch = parse_patch(str(payload.get("diff", "")))
        except PatchError as exc:
            return JSONResponse({"valid": False, "error": str(exc)}, status_code=400)
        return JSONResponse(
            {
                "valid": True,
                "summary": summary(patch),
                "stat": [{"path": p, "added": a, "removed": r} for p, a, r in patch.stat()],
                "paths": patch.paths(),
                "one_line": patch.summary(),
            }
        )

    @app.post("/api/apply")
    def api_apply(payload: dict[str, Any]) -> JSONResponse:
        try:
            patch = parse_patch(str(payload.get("diff", "")))
        except PatchError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        path = str(payload.get("path", "")) or (patch.paths()[0] if patch.paths() else "")
        result = apply_to_file(patch, path, str(payload.get("original", "")))
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return app
