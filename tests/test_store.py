"""Tests for the SQLite patch library."""

from __future__ import annotations

import pytest

from patchkit.parser import PatchError
from patchkit.store import PatchStore

_DIFF = """\
diff --git a/a.py b/a.py
index 111..222 100644
--- a/a.py
+++ b/a.py
@@ -1,2 +1,3 @@
 x = 1
-y = 2
+y = 3
+z = 4
"""


def test_save_computes_and_stores_stats():
    store = PatchStore()
    record = store.save("tweak a.py", _DIFF)
    assert record.id > 0
    assert record.title == "tweak a.py"
    assert record.files == 1
    assert record.added == 2
    assert record.removed == 1
    assert record.net == 1
    assert record.reviewed_paths == ()


def test_title_defaults_to_first_path_when_blank():
    store = PatchStore()
    record = store.save("   ", _DIFF)
    assert record.title == "a.py"


def test_save_rejects_unparseable_diff():
    store = PatchStore()
    with pytest.raises(PatchError):
        store.save("bad", "this is not a diff")
    assert store.count() == 0


def test_get_and_list_newest_first():
    store = PatchStore()
    first = store.save("first", _DIFF)
    second = store.save("second", _DIFF)
    assert store.get(first.id).title == "first"
    assert store.get(9999) is None
    assert [r.id for r in store.list()] == [second.id, first.id]


def test_delete_removes_the_patch_and_its_review_state():
    store = PatchStore()
    record = store.save("x", _DIFF)
    store.set_reviewed(record.id, "a.py", True)
    assert store.delete(record.id) is True
    assert store.get(record.id) is None
    assert store.delete(record.id) is False


def test_reviewed_flags_round_trip():
    store = PatchStore()
    record = store.save("x", _DIFF)
    store.set_reviewed(record.id, "a.py", True)
    assert store.get(record.id).reviewed_paths == ("a.py",)
    store.set_reviewed(record.id, "a.py", False)
    assert store.get(record.id).reviewed_paths == ()


def test_toggle_reviewed_returns_new_state():
    store = PatchStore()
    record = store.save("x", _DIFF)
    assert store.toggle_reviewed(record.id, "a.py") is True
    assert store.get(record.id).reviewed_paths == ("a.py",)
    assert store.toggle_reviewed(record.id, "a.py") is False
    assert store.get(record.id).reviewed_paths == ()


def test_note_round_trips():
    store = PatchStore()
    record = store.save("x", _DIFF)
    store.set_note(record.id, "needs a test")
    assert store.get(record.id).note == "needs a test"


def test_persists_across_connections(tmp_path):
    path = str(tmp_path / "lib.db")
    store = PatchStore(path)
    record = store.save("kept", _DIFF)
    store.set_reviewed(record.id, "a.py", True)

    reopened = PatchStore(path)
    again = reopened.get(record.id)
    assert again is not None
    assert again.title == "kept"
    assert again.reviewed_paths == ("a.py",)


def test_seed_populates_once():
    store = PatchStore()
    store.seed()
    n = store.count()
    assert n >= 3
    store.seed()  # idempotent
    assert store.count() == n
