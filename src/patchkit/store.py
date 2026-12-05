"""A small SQLite-backed library of saved patches for the review console.

The store keeps each patch's raw diff alongside the summary stats computed when it was saved, plus the
review state layered on top: which files have been marked reviewed, and a free-text note. It is a thin,
thread-safe wrapper around :mod:`sqlite3` so the FastAPI app can share one connection across requests.
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

from patchkit.parser import parse_patch


@dataclass(frozen=True)
class PatchRecord:
    """A saved patch and its review state."""

    id: int
    title: str
    diff: str
    files: int
    added: int
    removed: int
    created_at: str
    note: str
    reviewed_paths: tuple[str, ...]

    @property
    def net(self) -> int:
        return self.added - self.removed


class PatchStore:
    """Persisted patches, keyed by an auto-incrementing id."""

    def __init__(self, path: str = ":memory:") -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._create()

    def _create(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS patches (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    title      TEXT NOT NULL,
                    diff       TEXT NOT NULL,
                    files      INTEGER NOT NULL,
                    added      INTEGER NOT NULL,
                    removed    INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    note       TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS reviewed (
                    patch_id INTEGER NOT NULL REFERENCES patches(id) ON DELETE CASCADE,
                    path     TEXT NOT NULL,
                    PRIMARY KEY (patch_id, path)
                );
                """
            )

    def save(self, title: str, diff: str, *, created_at: str | None = None) -> PatchRecord:
        """Validate and store a patch, returning the saved record.

        Raises :class:`patchkit.parser.PatchError` when the diff does not parse.
        """
        patch = parse_patch(diff)  # validates; raises PatchError on bad input
        title = title.strip() or (patch.paths()[0] if patch.paths() else "untitled patch")
        when = created_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO patches (title, diff, files, added, removed, created_at, note) "
                "VALUES (?, ?, ?, ?, ?, ?, '')",
                (title, diff, len(patch.files), patch.added, patch.removed, when),
            )
            new_id = int(cur.lastrowid or 0)
        record = self.get(new_id)
        assert record is not None
        return record

    def get(self, patch_id: int) -> PatchRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM patches WHERE id = ?", (patch_id,)).fetchone()
            if row is None:
                return None
            reviewed = self._conn.execute(
                "SELECT path FROM reviewed WHERE patch_id = ? ORDER BY path", (patch_id,)
            ).fetchall()
        return self._record(row, tuple(r["path"] for r in reviewed))

    def list(self) -> list[PatchRecord]:
        """All patches, newest first."""
        with self._lock:
            rows = self._conn.execute("SELECT * FROM patches ORDER BY id DESC").fetchall()
            reviewed: dict[int, list[str]] = {}
            for r in self._conn.execute("SELECT patch_id, path FROM reviewed ORDER BY path").fetchall():
                reviewed.setdefault(r["patch_id"], []).append(r["path"])
        return [self._record(row, tuple(reviewed.get(row["id"], ()))) for row in rows]

    def delete(self, patch_id: int) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM patches WHERE id = ?", (patch_id,))
            return cur.rowcount > 0

    def set_reviewed(self, patch_id: int, path: str, reviewed: bool) -> None:
        with self._lock, self._conn:
            if reviewed:
                self._conn.execute(
                    "INSERT OR IGNORE INTO reviewed (patch_id, path) VALUES (?, ?)", (patch_id, path)
                )
            else:
                self._conn.execute("DELETE FROM reviewed WHERE patch_id = ? AND path = ?", (patch_id, path))

    def toggle_reviewed(self, patch_id: int, path: str) -> bool:
        """Flip a file's reviewed flag, returning the new state."""
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT 1 FROM reviewed WHERE patch_id = ? AND path = ?", (patch_id, path)
            ).fetchone()
            if existing:
                self._conn.execute("DELETE FROM reviewed WHERE patch_id = ? AND path = ?", (patch_id, path))
                return False
            self._conn.execute("INSERT INTO reviewed (patch_id, path) VALUES (?, ?)", (patch_id, path))
            return True

    def set_note(self, patch_id: int, note: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE patches SET note = ? WHERE id = ?", (note, patch_id))

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM patches").fetchone()[0])

    def seed(self) -> None:
        """Populate an empty store with a few example patches."""
        if self.count() > 0:
            return
        for i, (title, diff) in enumerate(_SAMPLES):
            # Spread the sample timestamps so the dashboard timeline has shape.
            self.save(title, diff, created_at=f"2026-12-{10 + i:02d}T09:00:00+00:00")

    @staticmethod
    def _record(row: sqlite3.Row, reviewed: tuple[str, ...]) -> PatchRecord:
        return PatchRecord(
            id=row["id"],
            title=row["title"],
            diff=row["diff"],
            files=row["files"],
            added=row["added"],
            removed=row["removed"],
            created_at=row["created_at"],
            note=row["note"],
            reviewed_paths=reviewed,
        )


_SAMPLES: list[tuple[str, str]] = [
    (
        "Add a fallback name to greet()",
        """\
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
""",
    ),
    (
        "Introduce a Settings dataclass",
        """\
diff --git a/app/config.py b/app/config.py
new file mode 100644
index 0000000..aaaaaaa
--- /dev/null
+++ b/app/config.py
@@ -0,0 +1,8 @@
+from dataclasses import dataclass
+
+
+@dataclass(frozen=True)
+class Settings:
+    host: str = "127.0.0.1"
+    port: int = 8000
+    debug: bool = False
diff --git a/app/server.py b/app/server.py
index 2222222..3333333 100644
--- a/app/server.py
+++ b/app/server.py
@@ -1,6 +1,7 @@
-HOST = "127.0.0.1"
-PORT = 8000
+from app.config import Settings
+
+settings = Settings()

 def run():
-    serve(HOST, PORT)
+    serve(settings.host, settings.port)
""",
    ),
    (
        "Remove the legacy retry helper",
        """\
diff --git a/lib/retry.js b/lib/retry.js
deleted file mode 100644
index 4444444..0000000
--- a/lib/retry.js
+++ /dev/null
@@ -1,6 +0,0 @@
-function retry(fn, n) {
-  for (let i = 0; i < n; i++) {
-    try { return fn(); } catch (e) {}
-  }
-  throw new Error("give up");
-}
diff --git a/lib/index.js b/lib/index.js
index 5555555..6666666 100644
--- a/lib/index.js
+++ b/lib/index.js
@@ -1,3 +1,2 @@
-const retry = require("./retry");
 const fetchAll = require("./fetchAll");
-module.exports = { retry, fetchAll };
+module.exports = { fetchAll };
""",
    ),
]
