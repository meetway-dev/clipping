import pytest
from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


@pytest.mark.parametrize("url", [
    "/assets/..%5C..%5Capp.py",
    "/assets/..%2F..%2Fapp.py",
    "/brand/..%5C..%5C..%5Capp.py",
    "/media/x/..%2F..%2F..%2Fapp.py",
    "/media/x/..%5C..%5C..%5Capp.py",
    "/media/C:app.py",
    "/api/video/..%5C..%5C..%5Capp.py",
    "/api/video/C:app.py",
])
def test_file_routes_block_traversal(url):
    assert client.get(url).status_code in (400, 404)


def test_file_routes_still_serve_real_files():
    assert client.get("/assets/gradient-ascii.js").status_code == 200
    assert client.get("/brand/demo-clean.jpg").status_code == 200


def test_cors_rejects_foreign_origin():
    r = client.get("/api/overview", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    r = client.get("/api/overview", headers={"Origin": "http://127.0.0.1:8000"})
    assert r.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"


def test_gdrive_callback_escapes_error():
    r = client.get("/api/gdrive/callback", params={"error": "<script>x</script>"})
    assert "<script>x</script>" not in r.text
    assert "&lt;script&gt;" in r.text
