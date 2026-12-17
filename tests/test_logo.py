"""The group's logo, named by LOGO_FILE."""

import httpx2
import pytest
from httpx2 import ASGITransport
from pydantic import ValidationError

from core.server.app import create_app
from core.server.config import Settings

PNG = b"\x89PNG\r\n\x1a\n"


def with_logo(settings: Settings, logo: object) -> Settings:
    return Settings(_env_file=None, **settings.model_dump() | {"LOGO_FILE": logo})


async def test_the_logo_is_shown_to_everyone(settings, tmp_path):
    (tmp_path / "logo.png").write_bytes(PNG)
    app = create_app(with_logo(settings, tmp_path / "logo.png"))
    async with httpx2.AsyncClient(transport=ASGITransport(app), base_url="http://localhost") as signed_out:
        assert (await signed_out.get("/api/installation")).json()["logo"] is True
        logo = await signed_out.get("/api/logo")
    assert logo.status_code == 200
    assert logo.content == PNG
    assert logo.headers["Content-Type"] == "image/png"
    assert logo.headers["Cache-Control"] == "no-cache"


async def test_without_a_logo_there_is_none(browser):
    client = await browser()
    assert (await client.get("/api/installation")).json()["logo"] is False
    assert (await client.get("/api/logo")).status_code == 404


def test_an_empty_setting_means_no_logo(settings):
    assert with_logo(settings, "").LOGO_FILE is None


@pytest.mark.parametrize("name", ["missing.png", "logo.txt"])
def test_a_logo_that_is_not_a_picture_stops_the_app(settings, tmp_path, name):
    (tmp_path / "logo.txt").write_text("not a picture")
    with pytest.raises(ValidationError, match="LOGO_FILE"):
        with_logo(settings, tmp_path / name)
