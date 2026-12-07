"""Pure helpers for the review console: a side-by-side diff model, file-language classification, and
cross-patch library statistics for the dashboard.

Like :mod:`patchkit.view`, everything here is a plain function over the model — no FastAPI, no SQL — so
the HTML, the JSON API and the tests all compute the same structures.
"""

from __future__ import annotations

from dataclasses import dataclass

from patchkit.model import FileChange, Hunk, Patch
from patchkit.parser import PatchError, parse_patch

# --- side-by-side (split) diff ------------------------------------------------------------------


@dataclass(frozen=True)
class SplitRow:
    left_no: int | None
    left_text: str | None  # None marks an empty cell (no counterpart on this side)
    left_kind: str  # "context" | "del" | "empty"
    right_no: int | None
    right_text: str | None
    right_kind: str  # "context" | "add" | "empty"


@dataclass(frozen=True)
class SplitHunk:
    header: str
    rows: list[SplitRow]


@dataclass(frozen=True)
class SplitFileView:
    path: str
    old_path: str
    kind: str
    added: int
    removed: int
    hunks: list[SplitHunk]


def _kind(change: FileChange) -> str:
    if change.is_new:
        return "added"
    if change.is_delete:
        return "deleted"
    if change.is_rename:
        return "renamed"
    return "modified"


def split_rows(hunk: Hunk) -> list[SplitRow]:
    """Pair a hunk's deletions and insertions into left/right columns.

    A run of removed lines is zipped against the following run of added lines, so a changed line shows
    its old text on the left and new text on the right; any surplus on either side gets an empty cell.
    """
    old, new = hunk.old_start, hunk.new_start
    rows: list[SplitRow] = []
    dels: list[tuple[int, str]] = []
    adds: list[tuple[int, str]] = []

    def flush() -> None:
        for i in range(max(len(dels), len(adds))):
            left = dels[i] if i < len(dels) else None
            right = adds[i] if i < len(adds) else None
            rows.append(
                SplitRow(
                    left_no=left[0] if left else None,
                    left_text=left[1] if left else None,
                    left_kind="del" if left else "empty",
                    right_no=right[0] if right else None,
                    right_text=right[1] if right else None,
                    right_kind="add" if right else "empty",
                )
            )
        dels.clear()
        adds.clear()

    for line in hunk.lines:
        marker, text = line[:1], line[1:]
        if marker == "-":
            dels.append((old, text))
            old += 1
        elif marker == "+":
            adds.append((new, text))
            new += 1
        else:
            flush()
            rows.append(SplitRow(old, text, "context", new, text, "context"))
            old += 1
            new += 1
    flush()
    return rows


def split_file_view(change: FileChange) -> SplitFileView:
    return SplitFileView(
        path=change.path,
        old_path=change.old_path,
        kind=_kind(change),
        added=change.added,
        removed=change.removed,
        hunks=[
            SplitHunk(
                header=f"@@ -{h.old_start},{h.old_count} +{h.new_start},{h.new_count} @@",
                rows=split_rows(h),
            )
            for h in change.hunks
        ],
    )


def split_patch_view(patch: Patch) -> list[SplitFileView]:
    return [split_file_view(change) for change in patch.files]


# --- language classification --------------------------------------------------------------------

_LANGUAGES: dict[str, str] = {
    "py": "Python", "pyi": "Python",
    "js": "JavaScript", "mjs": "JavaScript", "cjs": "JavaScript", "jsx": "JavaScript",
    "ts": "TypeScript", "tsx": "TypeScript",
    "cs": "C#", "go": "Go", "rs": "Rust", "rb": "Ruby", "java": "Java", "kt": "Kotlin",
    "c": "C", "h": "C", "cpp": "C++", "cc": "C++", "hpp": "C++",
    "css": "CSS", "scss": "CSS", "html": "HTML", "sql": "SQL", "sh": "Shell",
    "json": "JSON", "yml": "YAML", "yaml": "YAML", "toml": "TOML",
    "md": "Markdown", "rst": "Markdown", "txt": "Text",
}


def language_of(path: str) -> str:
    """A human language name for a file path, by its extension."""
    name = path.rsplit("/", 1)[-1]
    if "." not in name:
        return "Other"
    ext = name.rsplit(".", 1)[-1].lower()
    return _LANGUAGES.get(ext, "Other")


# --- cross-patch library statistics (for the dashboard) -----------------------------------------


@dataclass(frozen=True)
class LibraryEntry:
    """One saved patch reduced to what the dashboard needs: its date and parsed diff."""

    created_at: str
    patch: Patch


def entries_from(records: list[tuple[str, str]]) -> list[LibraryEntry]:
    """Build dashboard entries from (created_at, diff) pairs, skipping anything that no longer parses."""
    out: list[LibraryEntry] = []
    for created_at, diff in records:
        try:
            out.append(LibraryEntry(created_at, parse_patch(diff)))
        except PatchError:
            continue
    return out


def library_stats(entries: list[LibraryEntry], *, top: int = 8) -> dict[str, object]:
    """Aggregate totals, a per-language breakdown, the busiest files, and a per-day timeline."""
    added = sum(e.patch.added for e in entries)
    removed = sum(e.patch.removed for e in entries)
    file_changes = sum(len(e.patch.files) for e in entries)

    by_lang: dict[str, dict[str, int]] = {}
    by_file: dict[str, dict[str, int]] = {}
    by_day: dict[str, dict[str, int]] = {}

    for entry in entries:
        day = entry.created_at[:10]
        bucket = by_day.setdefault(day, {"patches": 0, "added": 0, "removed": 0})
        bucket["patches"] += 1
        bucket["added"] += entry.patch.added
        bucket["removed"] += entry.patch.removed
        for change in entry.patch.files:
            lang = language_of(change.path)
            lb = by_lang.setdefault(lang, {"files": 0, "added": 0, "removed": 0})
            lb["files"] += 1
            lb["added"] += change.added
            lb["removed"] += change.removed
            fb = by_file.setdefault(change.path, {"added": 0, "removed": 0})
            fb["added"] += change.added
            fb["removed"] += change.removed

    churn = added + removed
    languages = sorted(
        (
            {
                "language": lang,
                "files": v["files"],
                "added": v["added"],
                "removed": v["removed"],
                "churn": v["added"] + v["removed"],
                "share": round((v["added"] + v["removed"]) / churn * 100) if churn else 0,
            }
            for lang, v in by_lang.items()
        ),
        key=lambda d: d["churn"],
        reverse=True,
    )
    top_files = sorted(
        (
            {"path": path, "added": v["added"], "removed": v["removed"], "churn": v["added"] + v["removed"]}
            for path, v in by_file.items()
        ),
        key=lambda d: d["churn"],
        reverse=True,
    )[:top]
    timeline = [
        {"date": day, "patches": v["patches"], "added": v["added"], "removed": v["removed"]}
        for day, v in sorted(by_day.items())
    ]

    return {
        "patches": len(entries),
        "file_changes": file_changes,
        "added": added,
        "removed": removed,
        "net": added - removed,
        "languages": languages,
        "lang_max_churn": languages[0]["churn"] if languages else 0,
        "top_files": top_files,
        "timeline": timeline,
        "timeline_max": max((t["added"] + t["removed"] for t in timeline), default=0),
    }
