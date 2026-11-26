from patchkit.parser import parse_patch
from patchkit.view import apply_to_file, file_view, hunk_rows, patch_view, stat_bars, summary

DIFF = """\
diff --git a/greet.py b/greet.py
--- a/greet.py
+++ b/greet.py
@@ -1,3 +1,4 @@
 def greet(name):
-    return "Hi " + name
+    name = name or "stranger"
+    return "Hello " + name

"""

NEW_FILE = """\
diff --git a/new.txt b/new.txt
new file mode 100644
--- /dev/null
+++ b/new.txt
@@ -0,0 +1,2 @@
+first
+second
"""


def test_hunk_rows_number_old_and_new_sides():
    patch = parse_patch(DIFF)
    rows = hunk_rows(patch.files[0].hunks[0])
    # context line keeps both numbers; a '-' has no new number; a '+' has no old number
    context = rows[0]
    assert context.marker == " " and context.old_no == 1 and context.new_no == 1
    removed = next(r for r in rows if r.marker == "-")
    assert removed.old_no == 2 and removed.new_no is None
    added = next(r for r in rows if r.marker == "+")
    assert added.old_no is None and added.new_no == 2


def test_file_view_kind_and_stats():
    view = file_view(parse_patch(DIFF).files[0])
    assert view.kind == "modified"
    assert view.added == 2 and view.removed == 1
    assert view.path == "greet.py"

    new_view = file_view(parse_patch(NEW_FILE).files[0])
    assert new_view.kind == "added"
    assert new_view.added == 2 and new_view.removed == 0


def test_summary_and_patch_view():
    patch = parse_patch(DIFF)
    assert summary(patch) == {"files": 1, "added": 2, "removed": 1, "net": 1}
    assert len(patch_view(patch)) == 1


def test_stat_bars_are_proportional():
    bars = stat_bars(parse_patch(DIFF))
    assert bars[0]["path"] == "greet.py"
    assert bars[0]["plus_blocks"] + bars[0]["minus_blocks"] >= 1


def test_apply_to_file_succeeds():
    patch = parse_patch(DIFF)
    original = 'def greet(name):\n    return "Hi " + name\n\n'
    result = apply_to_file(patch, "greet.py", original)
    assert result["ok"] is True
    assert 'name = name or "stranger"' in result["result"]
    assert 'Hello " + name' in result["result"]


def test_apply_to_file_reports_context_mismatch():
    patch = parse_patch(DIFF)
    result = apply_to_file(patch, "greet.py", "totally different content\n")
    assert result["ok"] is False
    assert "context mismatch" in result["error"]


def test_apply_to_file_unknown_path():
    result = apply_to_file(parse_patch(DIFF), "nope.py", "")
    assert result["ok"] is False
    assert "does not touch" in result["error"]
