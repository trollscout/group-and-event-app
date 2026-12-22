"""What every answer tells the browser to protect the page."""

import re

import httpx2
import pytest
from httpx2 import ASGITransport

from core.server.app import create_app
from core.server.config import Settings


async def test_only_scouternas_fonts_come_from_elsewhere(browser):
    policy = (await (await browser()).get("/api/installation")).headers["Content-Security-Policy"]
    rules = dict(rule.strip().split(" ", 1) for rule in policy.split(";"))
    assert rules["default-src"] == "'self'"
    assert rules["font-src"] == "https://cdn.scouterna.net"
    assert re.findall(r"https://[^\s;]+", policy) == ["https://cdn.scouterna.net"] * 2


async def test_browsers_are_told_to_use_only_https_when_the_app_is_on_https(settings):
    on_https = Settings(_env_file=None, **settings.model_dump() | {"PUBLIC_URL": "https://example.org"})
    async with httpx2.AsyncClient(
        transport=ASGITransport(create_app(on_https)), base_url="https://example.org"
    ) as c:
        assert (await c.get("/api/installation")).headers["Strict-Transport-Security"] == "max-age=31536000"


async def test_local_http_is_not_told_to_use_https(browser):
    assert "Strict-Transport-Security" not in (await (await browser()).get("/api/installation")).headers


@pytest.fixture
def settings(settings, monkeypatch, tmp_path):
    """A made-up front-end build, so these tests do not depend on `pnpm build`."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-NEW.js").write_text("// script")
    (tmp_path / "index.html").write_text("<!doctype html>")
    monkeypatch.setattr("core.server.app.WEB_BUILD", tmp_path)
    return settings


async def test_built_files_are_kept_but_the_start_page_is_asked_for_again(browser):
    client = await browser()
    assert "immutable" in (await client.get("/assets/index-NEW.js")).headers["Cache-Control"]
    start = await client.get("/food_health/troops/101")
    assert start.text == "<!doctype html>"
    assert start.headers["Cache-Control"] == "no-cache"


async def test_a_file_gone_after_a_deploy_is_not_found(browser):
    assert (await (await browser()).get("/assets/index-OLD.js")).status_code == 404
