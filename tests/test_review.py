"""Tests for the split diff model, language classification and library statistics."""

from __future__ import annotations

from patchkit.parser import parse_patch
from patchkit.review import (
    entries_from,
    language_of,
    library_stats,
    split_file_view,
    split_patch_view,
)

_MOD = """\
diff --git a/a.py b/a.py
index 111..222 100644
--- a/a.py
+++ b/a.py
@@ -1,3 +1,3 @@
 keep
-old line
+new line
 tail
"""

_UNEVEN = """\
diff --git a/b.py b/b.py
index 111..222 100644
--- a/b.py
+++ b/b.py
@@ -1,2 +1,4 @@
 head
-gone
+one
+two
+three
"""


def test_split_pairs_a_changed_line_side_by_side():
    patch = parse_patch(_MOD)
    view = split_file_view(patch.files[0])
    rows = view.hunks[0].rows
    # context, then the paired change, then context
    assert rows[0].left_kind == "context" and rows[0].right_kind == "context"
    change = rows[1]
    assert change.left_kind == "del" and change.left_text == "old line"
    assert change.right_kind == "add" and change.right_text == "new line"
    assert change.left_no == 2 and change.right_no == 2


def test_split_pads_the_short_side_with_empty_cells():
    patch = parse_patch(_UNEVEN)
    rows = split_patch_view(patch)[0].hunks[0].rows
    change_rows = [r for r in rows if not (r.left_kind == "context" and r.right_kind == "context")]
    # one deletion vs three additions -> 3 rows, 2 of them empty on the left
    assert len(change_rows) == 3
    assert change_rows[0].left_kind == "del" and change_rows[0].right_kind == "add"
    assert change_rows[1].left_kind == "empty" and change_rows[1].right_text == "two"
    assert change_rows[2].left_kind == "empty" and change_rows[2].right_text == "three"


def test_language_of():
    assert language_of("src/app.py") == "Python"
    assert language_of("web/model.ts") == "TypeScript"
    assert language_of("Program.cs") == "C#"
    assert language_of("Makefile") == "Other"
    assert language_of("a/b/c.unknownext") == "Other"


def test_library_stats_aggregates_totals_and_breakdowns():
    patches = [
        ("2026-12-10T09:00:00+00:00", _MOD),
        ("2026-12-10T10:00:00+00:00", _UNEVEN),
        ("2026-12-12T09:00:00+00:00", _MOD),
    ]
    stats = library_stats(entries_from(patches))
    assert stats["patches"] == 3
    assert stats["file_changes"] == 3
    assert stats["added"] == 1 + 3 + 1
    assert stats["removed"] == 1 + 1 + 1
    assert stats["net"] == stats["added"] - stats["removed"]

    langs = {row["language"]: row for row in stats["languages"]}
    assert "Python" in langs
    assert langs["Python"]["files"] == 3

    # timeline has two days, sorted ascending; the busier day comes with the right totals
    dates = [t["date"] for t in stats["timeline"]]
    assert dates == ["2026-12-10", "2026-12-12"]
    assert stats["timeline"][0]["patches"] == 2
    assert stats["timeline_max"] >= stats["timeline"][1]["added"] + stats["timeline"][1]["removed"]


def test_library_stats_top_files_ranked_by_churn():
    patches = [("2026-12-10T09:00:00+00:00", _UNEVEN), ("2026-12-11T09:00:00+00:00", _UNEVEN)]
    stats = library_stats(entries_from(patches))
    top = stats["top_files"]
    assert top[0]["path"] == "b.py"
    assert top[0]["churn"] == (3 + 1) * 2


def test_entries_from_skips_unparseable():
    entries = entries_from([("2026-12-10T09:00:00+00:00", "not a diff"), ("2026-12-10T09:00:00+00:00", _MOD)])
    assert len(entries) == 1


def test_library_stats_empty_is_safe():
    stats = library_stats([])
    assert stats["patches"] == 0
    assert stats["languages"] == []
    assert stats["timeline"] == []
    assert stats["lang_max_churn"] == 0
    assert stats["timeline_max"] == 0
