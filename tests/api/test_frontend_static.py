from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app


def test_serves_built_frontend_index_when_dist_exists(tmp_path: Path) -> None:
    frontend_dist = tmp_path / "frontend-dist"
    frontend_dist.mkdir()
    (frontend_dist / "index.html").write_text(
        "<!doctype html><html><body><div id='root'>war-room</div></body></html>",
        encoding="utf-8",
    )

    client = TestClient(create_app(frontend_dist=frontend_dist))

    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "war-room" in response.text


def test_serves_frontend_assets_and_api_from_same_app(tmp_path: Path) -> None:
    frontend_dist = tmp_path / "frontend-dist"
    assets_dir = frontend_dist / "assets"
    assets_dir.mkdir(parents=True)
    (frontend_dist / "index.html").write_text(
        "<!doctype html><html><body><script src='/assets/app.js'></script></body></html>",
        encoding="utf-8",
    )
    (assets_dir / "app.js").write_text("console.log('war-room');", encoding="utf-8")

    client = TestClient(create_app(frontend_dist=frontend_dist))

    index_response = client.get("/")
    asset_response = client.get("/assets/app.js")
    health_response = client.get("/health")

    assert index_response.status_code == 200
    assert asset_response.status_code == 200
    assert "console.log('war-room');" in asset_response.text
    assert health_response.status_code == 200
    assert health_response.json() == {"status": "ok"}


def test_skips_frontend_mount_when_dist_is_missing(tmp_path: Path) -> None:
    client = TestClient(create_app(frontend_dist=tmp_path / "missing-dist"))

    response = client.get("/")

    assert response.status_code == 404
