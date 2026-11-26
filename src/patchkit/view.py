"""Pure helpers that turn a parsed :class:`Patch` into a render model for the web viewer.

Everything here is a plain function over the model — no FastAPI, no templates — so the HTML view,
the JSON API and the tests all build the same structures. A ``Row`` carries the old/new line numbers
and the marker for one line of a hunk; a ``FileView`` groups a file's rows with its change kind and
stats.
"""

from __future__ import annotations

from dataclasses import dataclass

from patchkit.apply import ApplyError, apply_patch
from patchkit.model import FileChange, Hunk, Patch


@dataclass(frozen=True)
class Row:
    marker: str  # ' ' context, '+' added, '-' removed
    old_no: int | None
    new_no: int | None
    text: str


@dataclass(frozen=True)
class HunkView:
    header: str  # the @@ -a,b +c,d @@ line
    rows: list[Row]


@dataclass(frozen=True)
class FileView:
    path: str
    old_path: str
    kind: str  # "added" | "deleted" | "renamed" | "modified"
    added: int
    removed: int
    hunks: list[HunkView]


def _kind(change: FileChange) -> str:
    if change.is_new:
        return "added"
    if change.is_delete:
        return "deleted"
    if change.is_rename:
        return "renamed"
    return "modified"


def hunk_rows(hunk: Hunk) -> list[Row]:
    """Pair each line of a hunk with its old and new line numbers."""
    old = hunk.old_start
    new = hunk.new_start
    rows: list[Row] = []
    for line in hunk.lines:
        marker, text = line[:1], line[1:]
        if marker == "+":
            rows.append(Row("+", None, new, text))
            new += 1
        elif marker == "-":
            rows.append(Row("-", old, None, text))
            old += 1
        else:  # context (treat anything else as context)
            rows.append(Row(" ", old, new, text))
            old += 1
            new += 1
    return rows


def file_view(change: FileChange) -> FileView:
    return FileView(
        path=change.path,
        old_path=change.old_path,
        kind=_kind(change),
        added=change.added,
        removed=change.removed,
        hunks=[
            HunkView(
                header=f"@@ -{h.old_start},{h.old_count} +{h.new_start},{h.new_count} @@",
                rows=hunk_rows(h),
            )
            for h in change.hunks
        ],
    )


def patch_view(patch: Patch) -> list[FileView]:
    return [file_view(change) for change in patch.files]


def stat_bars(patch: Patch, width: int = 40) -> list[dict[str, object]]:
    """Per-file diffstat with a proportional bar of '+'/'-' blocks, like ``git diff --stat``."""
    peak = max((f.added + f.removed for f in patch.files), default=0)
    bars: list[dict[str, object]] = []
    for change in patch.files:
        total = change.added + change.removed
        scaled = round(total / peak * width) if peak else 0
        plus = round(change.added / total * scaled) if total else 0
        minus = max(0, scaled - plus)
        bars.append(
            {
                "path": change.path,
                "added": change.added,
                "removed": change.removed,
                "plus_blocks": plus,
                "minus_blocks": minus,
            }
        )
    return bars


def summary(patch: Patch) -> dict[str, int]:
    return {
        "files": len(patch.files),
        "added": patch.added,
        "removed": patch.removed,
        "net": patch.net,
    }


def apply_to_file(patch: Patch, path: str, original: str) -> dict[str, object]:
    """Apply ``patch`` to a single file's ``original`` content, returning the result or an error.

    Only the change targeting ``path`` is applied; it is the common single-file case for the viewer.
    """
    change = next((c for c in patch.files if c.path == path or c.old_path == path), None)
    if change is None:
        return {"ok": False, "error": f"the patch does not touch {path!r}"}
    single = Patch(files=[change])
    files = {} if change.is_new else {change.old_path: original}
    try:
        result = apply_patch(single, files)
    except ApplyError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "result": result.get(change.path, ""), "path": change.path}
