"""Everyone signed in sees the stations, and no one else."""

import pytest


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={"MODULES": ["stations"]})


async def test_everyone_signed_in_sees_them(browser):
    client = await browser(9011)
    assert (await client.get("/api/stations")).json()[0]["name"] == "Paddling"
    menu = (await client.get("/api/menu")).json()
    assert menu == [{"name": "stations", "path": "/stations", "label": "Stationer"}]


async def test_they_need_someone_signed_in(browser):
    assert (await (await browser()).get("/api/stations")).status_code == 401
