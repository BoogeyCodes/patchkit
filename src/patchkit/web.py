"""A FastAPI **patch review console** over patchkit.

Save unified diffs to a small library, see a dashboard across them (totals, a per-language breakdown,
the busiest files and a timeline), and open any patch for review: a unified **or** side-by-side
rendering, per-file "reviewed" tracking, a review note, and a dry-run **apply** of a file's change to
pasted content. The views reuse :mod:`patchkit.parser`, :mod:`patchkit.view` and
:mod:`patchkit.review`; every page has a JSON twin, and the library is persisted in SQLite.
"""

from __future__ import annotations

from importlib import resources
from typing import Any

from fastapi import FastAPI, Form, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from patchkit.parser import PatchError, parse_patch
from patchkit.review import entries_from, library_stats, split_patch_view
from patchkit.store import PatchRecord, PatchStore
from patchkit.view import apply_to_file, patch_view, stat_bars, summary


def _templates() -> Jinja2Templates:
    directory = resources.files("patchkit") / "templates"
    return Jinja2Templates(directory=str(directory))


def _record_json(record: PatchRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "title": record.title,
        "files": record.files,
        "added": record.added,
        "removed": record.removed,
        "net": record.net,
        "created_at": record.created_at,
        "note": record.note,
        "reviewed": list(record.reviewed_paths),
    }


def create_app(store: PatchStore) -> FastAPI:
    app = FastAPI(title="patchkit — review console")
    templates = _templates()

    def dashboard_context(request: Request, error: str | None = None, draft: str = "") -> dict[str, Any]:
        records = store.list()
        stats = library_stats(entries_from([(r.created_at, r.diff) for r in records]))
        return {"request": request, "records": records, "stats": stats, "error": error, "draft": draft}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request=request, name="dashboard.html", context=dashboard_context(request))

    @app.post("/patches")
    def create_patch(request: Request, title: str = Form(""), diff: str = Form("")) -> Response:
        if not diff.strip():
            return templates.TemplateResponse(
                request=request,
                name="dashboard.html",
                context=dashboard_context(request, error="paste a unified diff", draft=diff),
                status_code=400,
            )
        try:
            record = store.save(title, diff)
        except PatchError as exc:
            return templates.TemplateResponse(
                request=request,
                name="dashboard.html",
                context=dashboard_context(request, error=str(exc), draft=diff),
                status_code=400,
            )
        return RedirectResponse(url=f"/patches/{record.id}", status_code=303)

    @app.get("/patches/{patch_id}", response_class=HTMLResponse)
    def patch_detail(request: Request, patch_id: int, view: str = "unified") -> Response:
        record = store.get(patch_id)
        if record is None:
            return templates.TemplateResponse(
                request=request,
                name="dashboard.html",
                context=dashboard_context(request, error=f"patch {patch_id} not found"),
                status_code=404,
            )
        patch = parse_patch(record.diff)
        mode = "split" if view == "split" else "unified"
        paths = patch.paths()
        reviewed = set(record.reviewed_paths)
        context = {
            "request": request,
            "record": record,
            "view": mode,
            "summary": summary(patch),
            "one_line": patch.summary(),
            "stat": stat_bars(patch),
            "files_unified": patch_view(patch),
            "files_split": split_patch_view(patch),
            "paths": paths,
            "reviewed": reviewed,
            "reviewed_count": sum(1 for p in paths if p in reviewed),
        }
        return templates.TemplateResponse(request=request, name="patch.html", context=context)

    @app.post("/patches/{patch_id}/review")
    def toggle_review(patch_id: int, path: str = Form(...), view: str = Form("unified")) -> Response:
        store.toggle_reviewed(patch_id, path)
        return RedirectResponse(url=f"/patches/{patch_id}?view={view}", status_code=303)

    @app.post("/patches/{patch_id}/note")
    def save_note(patch_id: int, note: str = Form(""), view: str = Form("unified")) -> Response:
        store.set_note(patch_id, note.strip())
        return RedirectResponse(url=f"/patches/{patch_id}?view={view}", status_code=303)

    @app.post("/patches/{patch_id}/delete")
    def delete_patch(patch_id: int) -> Response:
        store.delete(patch_id)
        return RedirectResponse(url="/", status_code=303)

    # --- JSON API ---------------------------------------------------------------------------------

    @app.get("/api/patches")
    def api_list() -> JSONResponse:
        return JSONResponse([_record_json(r) for r in store.list()])

    @app.post("/api/patches")
    def api_create(payload: dict[str, Any]) -> JSONResponse:
        try:
            record = store.save(str(payload.get("title", "")), str(payload.get("diff", "")))
        except PatchError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return JSONResponse(_record_json(record), status_code=201)

    @app.get("/api/patches/{patch_id}")
    def api_get(patch_id: int) -> JSONResponse:
        record = store.get(patch_id)
        if record is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        patch = parse_patch(record.diff)
        data = _record_json(record)
        data["paths"] = patch.paths()
        data["one_line"] = patch.summary()
        return JSONResponse(data)

    @app.delete("/api/patches/{patch_id}")
    def api_delete(patch_id: int) -> Response:
        if store.delete(patch_id):
            return Response(status_code=204)
        return JSONResponse({"error": "not found"}, status_code=404)

    @app.get("/api/stats")
    def api_stats() -> JSONResponse:
        records = store.list()
        return JSONResponse(library_stats(entries_from([(r.created_at, r.diff) for r in records])))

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


def create_app_from_path(db_path: str = ":memory:", *, seed: bool = False) -> FastAPI:
    """Convenience builder: open (or create) the SQLite store and wire up the app."""
    store = PatchStore(db_path)
    if seed:
        store.seed()
    return create_app(store)
