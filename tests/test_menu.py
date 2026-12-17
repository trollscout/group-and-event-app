"""Each module decides whether someone sees it, and the core puts the answers together."""

import pytest
from fastapi import APIRouter

from core.server import MenuEntry, Module


async def leaders_only(viewer, members):
    return MenuEntry(path="/leaders", label="För ledare") if viewer.troop_roles else None


async def everyone(viewer, members):
    return MenuEntry(path="/everyone", label="För alla")


@pytest.fixture
def settings(settings, monkeypatch):
    """Two made-up modules, so that the core is tested without any real one."""
    made_up = {
        "leaders": Module(name="leaders", router=APIRouter(), menu=leaders_only),
        "everyone": Module(name="everyone", router=APIRouter(), menu=everyone),
    }
    monkeypatch.setattr("core.server.app.load_module", made_up.__getitem__)
    return settings.model_copy(update={"MODULES": ["leaders", "everyone"]})


async def test_each_module_decides_whether_it_is_shown(browser):
    leader = (await (await browser(9001)).get("/api/menu")).json()
    assert [module["name"] for module in leader] == ["leaders", "everyone"]
    scout = (await (await browser(9011)).get("/api/menu")).json()
    assert scout == [{"name": "everyone", "path": "/everyone", "label": "För alla"}]


async def test_the_menu_needs_someone_signed_in(browser):
    assert (await (await browser()).get("/api/menu")).status_code == 401
