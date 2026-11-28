from fastapi.testclient import TestClient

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


def client() -> TestClient:
    return TestClient(create_app())


def test_index_renders_the_sample_diff():
    r = client().get("/")
    assert r.status_code == 200
    assert "greet.py" in r.text
    assert "Diffstat" in r.text


def test_post_renders_a_pasted_diff():
    r = client().post("/", data={"diff": DIFF})
    assert r.status_code == 200
    assert "greet.py" in r.text
    assert "Hello" in r.text and "+ name" in r.text  # the added line is rendered (quote is HTML-escaped)


def test_post_invalid_diff_shows_error():
    r = client().post("/", data={"diff": "not a diff at all"})
    assert r.status_code == 200
    assert "Could not parse" in r.text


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
    ok = c.post("/api/apply", json={"diff": DIFF, "path": "greet.py",
                                    "original": 'def greet(name):\n    return "Hi " + name\n'}).json()
    assert ok["ok"] is True
    assert 'Hello " + name' in ok["result"]

    bad = c.post("/api/apply", json={"diff": DIFF, "path": "greet.py", "original": "wrong\n"})
    assert bad.status_code == 400
    assert bad.json()["ok"] is False


def test_healthz():
    assert client().get("/healthz").json()["status"] == "ok"
