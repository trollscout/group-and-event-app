"""The group's logo, a file named logo in the app's folder."""

import httpx2
import pytest
from httpx2 import ASGITransport

from core.server.app import create_app, find_logo

PNG = b"\x89PNG\r\n\x1a\n"


async def test_the_logo_is_shown_to_everyone(settings, tmp_path, monkeypatch):
    (tmp_path / "logo.png").write_bytes(PNG)
    monkeypatch.setattr("core.server.app.APP_FOLDER", tmp_path)
    app = create_app(settings)
    async with httpx2.AsyncClient(transport=ASGITransport(app), base_url="http://localhost") as signed_out:
        assert (await signed_out.get("/api/installation")).json()["logo"] is True
        logo = await signed_out.get("/api/logo")
    assert logo.status_code == 200
    assert logo.content == PNG
    assert logo.headers["Content-Type"] == "image/png"
    assert logo.headers["Cache-Control"] == "no-cache"


async def test_without_a_logo_there_is_none(settings, tmp_path, monkeypatch):
    monkeypatch.setattr("core.server.app.APP_FOLDER", tmp_path)
    async with httpx2.AsyncClient(
        transport=ASGITransport(create_app(settings)), base_url="http://localhost"
    ) as client:
        assert (await client.get("/api/installation")).json()["logo"] is False
        assert (await client.get("/api/logo")).status_code == 404


def test_a_file_that_is_not_a_picture_is_no_logo(tmp_path):
    (tmp_path / "logo.txt").write_text("not a picture")
    assert find_logo(tmp_path) is None


def test_two_logos_stop_the_app(tmp_path):
    (tmp_path / "logo.png").write_bytes(PNG)
    (tmp_path / "logo.svg").write_text("<svg/>")
    with pytest.raises(ValueError, match="logo.png, logo.svg"):
        find_logo(tmp_path)
