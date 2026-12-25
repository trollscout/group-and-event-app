import pytest

from core.server.app import load_module


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={"MODULES": ["smoke"]})


async def test_a_module_is_found_by_its_folder(browser):
    client = await browser(9011)
    assert (await client.get("/api/menu")).json() == [{"name": "smoke", "path": "/smoke", "label": "Test"}]
    # Its table is there too, or this would fail.
    assert (await client.get("/api/smoke")).json() == {"rows": 0}


async def test_its_route_needs_someone_signed_in(browser):
    assert (await (await browser()).get("/api/smoke")).status_code == 401


def test_a_module_without_a_folder_stops_the_app():
    with pytest.raises(ValueError, match="no module named 'gone'. Available: smoke"):
        load_module("gone")
