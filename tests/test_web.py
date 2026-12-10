from fastapi.testclient import TestClient

from patchkit.store import PatchStore
from patchkit.web import create_app

DIFF = """\
diff --git a/greet.py b/greet.py
--- a/greet.py
+++ b/greet.py
@@ -1,2 +1,2 @@
 def greet(name):
-    return "Hi " + name
+    return "Hello " + name
"""

MULTI = """\
diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -1,2 +1,3 @@
 x = 1
-y = 2
+y = 3
+z = 4
diff --git a/web/app.ts b/web/app.ts
--- a/web/app.ts
+++ b/web/app.ts
@@ -1,1 +1,1 @@
-const a = 1;
+const a = 2;
"""


def client() -> TestClient:
    # A fresh in-memory store per client keeps tests isolated.
    return TestClient(create_app(PatchStore()))


def seeded_client() -> TestClient:
    store = PatchStore()
    store.seed()
    return TestClient(create_app(store))


def test_dashboard_renders_empty_state():
    r = client().get("/")
    assert r.status_code == 200
    assert "Library" in r.text
    assert "No patches yet" in r.text


def test_dashboard_shows_saved_patches_and_stats():
    r = seeded_client().get("/")
    assert r.status_code == 200
    assert "greet.py" in r.text
    assert "Churn by language" in r.text
    assert "Busiest files" in r.text


def test_save_patch_redirects_to_review_and_persists():
    c = client()
    r = c.post("/patches", data={"title": "my change", "diff": MULTI}, follow_redirects=False)
    assert r.status_code == 303
    loc = r.headers["location"]
    page = c.get(loc)
    assert page.status_code == 200
    assert "my change" in page.text
    assert "a.py" in page.text and "web/app.ts" in page.text


def test_save_invalid_diff_shows_error():
    r = client().post("/patches", data={"title": "x", "diff": "not a diff"})
    assert r.status_code == 400
    assert "Could not parse" in r.text or "paste a unified diff" in r.text


def test_review_split_view_renders_two_columns():
    c = client()
    loc = c.post("/patches", data={"diff": DIFF}, follow_redirects=False).headers["location"]
    unified = c.get(loc + "?view=unified")
    split = c.get(loc + "?view=split")
    assert unified.status_code == 200 and split.status_code == 200
    assert "class=\"diff split\"" in split.text
    assert "class=\"diff split\"" not in unified.text


def test_mark_file_reviewed_updates_progress():
    c = client()
    loc = c.post("/patches", data={"diff": MULTI}, follow_redirects=False).headers["location"]
    pid = int(loc.rsplit("/", 1)[-1])
    c.post(f"/patches/{pid}/review", data={"path": "a.py", "view": "unified"}, follow_redirects=False)
    page = c.get(loc)
    assert "1/2 files reviewed" in page.text


def test_save_note_persists():
    c = client()
    loc = c.post("/patches", data={"diff": DIFF}, follow_redirects=False).headers["location"]
    pid = int(loc.rsplit("/", 1)[-1])
    c.post(f"/patches/{pid}/note", data={"note": "looks good", "view": "unified"}, follow_redirects=False)
    assert "looks good" in c.get(loc).text


def test_delete_patch():
    c = client()
    loc = c.post("/patches", data={"diff": DIFF}, follow_redirects=False).headers["location"]
    pid = int(loc.rsplit("/", 1)[-1])
    c.post(f"/patches/{pid}/delete", follow_redirects=False)
    assert c.get(loc).status_code == 404


def test_unknown_patch_is_404():
    assert client().get("/patches/999").status_code == 404


def test_api_patches_crud():
    c = client()
    created = c.post("/api/patches", json={"title": "api", "diff": DIFF})
    assert created.status_code == 201
    pid = created.json()["id"]

    listing = c.get("/api/patches").json()
    assert any(p["id"] == pid for p in listing)

    got = c.get(f"/api/patches/{pid}").json()
    assert got["paths"] == ["greet.py"]
    assert got["one_line"].startswith("1 file changed")

    assert c.delete(f"/api/patches/{pid}").status_code == 204
    assert c.get(f"/api/patches/{pid}").status_code == 404


def test_api_create_invalid_is_400():
    r = client().post("/api/patches", json={"title": "x", "diff": "garbage"})
    assert r.status_code == 400
    assert r.json()["ok"] is False


def test_api_stats_reports_the_library():
    c = seeded_client()
    stats = c.get("/api/stats").json()
    assert stats["patches"] >= 3
    assert stats["added"] > 0
    assert isinstance(stats["languages"], list)


def test_api_parse_summary():
    data = client().post("/api/parse", json={"diff": DIFF}).json()
    assert data["valid"] is True
    assert data["summary"] == {"files": 1, "added": 1, "removed": 1, "net": 0}
    assert data["paths"] == ["greet.py"]


def test_api_parse_invalid_is_400():
    r = client().post("/api/parse", json={"diff": "garbage"})
    assert r.status_code == 400
    assert r.json()["valid"] is False


def test_api_apply_success_and_mismatch():
    c = client()
    ok = c.post(
        "/api/apply",
        json={"diff": DIFF, "path": "greet.py", "original": 'def greet(name):\n    return "Hi " + name\n'},
    ).json()
    assert ok["ok"] is True
    assert 'Hello " + name' in ok["result"]

    bad = c.post("/api/apply", json={"diff": DIFF, "path": "greet.py", "original": "wrong\n"})
    assert bad.status_code == 400
    assert bad.json()["ok"] is False


def test_healthz():
    assert client().get("/healthz").json()["status"] == "ok"
