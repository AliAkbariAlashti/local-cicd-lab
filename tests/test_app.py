import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.mark.parametrize("version", [None, "dev", "a" * 40, "b" * 40])
def test_endpoints_and_build_version(monkeypatch, version):
    if version is None:
        monkeypatch.delenv("APP_VERSION", raising=False)
    else:
        monkeypatch.setenv("APP_VERSION", version)
    with TestClient(create_app()) as client:
        assert client.get("/").status_code == 200
        assert client.get("/").json() == {"message": "Hello from version 1", "version": version or "dev"}
        assert client.get("/health").status_code == 200
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/version").status_code == 200
        assert client.get("/version").json() == {"version": version or "dev"}
        assert client.get("/docs").status_code == 200
