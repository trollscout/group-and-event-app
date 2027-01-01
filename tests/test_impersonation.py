"""Ines (9005) is it_manager in the group, and Petra (9003) is so in another group.

Lina (9001) leads Bävrarna. Alva (9011) is a scout there. Ture (9999) belongs to another group.
"""

import pytest
from pydantic import ValidationError

from core.server.config import Settings

ADDRESS = "/api/impersonation"


@pytest.fixture
def settings(settings):
    return settings.model_copy(
        update={"ALLOW_IMPERSONATION": True, "IMPERSONATOR_ROLES": ["webmaster", "it_manager"]}
    )


async def become(client, member_no):
    return await client.post(ADDRESS, json={"member_no": member_no})


async def test_seeing_the_app_as_someone_else_and_coming_back(browser):
    client = await browser(9005)
    assert (await become(client, 9001)).status_code == 204
    me = (await client.get("/api/me")).json()
    assert (me["name"], me["impersonated"]) == ("Lina Ledarsson", True)

    assert (await client.delete(ADDRESS)).status_code == 204
    me = (await client.get("/api/me")).json()
    assert (me["name"], me["impersonated"]) == ("Ines Teknik", False)


async def test_a_second_switch_replaces_the_first(browser):
    client = await browser(9005)
    await become(client, 9001)
    await become(client, 9011)
    assert (await client.get("/api/me")).json()["member_no"] == 9011


async def test_the_log_says_who_it_really_was_also_after_a_second_switch(browser, db):
    client = await browser(9005)
    await become(client, 9011)
    await become(client, 9012)
    rows = await db.execute("SELECT actor, subject FROM access_log WHERE action = 'impersonate' ORDER BY id")
    assert await rows.fetchall() == [(9005, 9011), (9005, 9012)]
    await client.delete(ADDRESS)
    assert (await client.get("/api/me")).json()["member_no"] == 9005


async def test_only_those_with_the_role_in_this_group_can_do_it(browser):
    for outsider, status in ((await browser(), 401), (await browser(9999), 403)):
        assert (await outsider.get(ADDRESS)).status_code == status
        assert (await become(outsider, 9001)).status_code == status
        assert (await outsider.get("/api/me")).status_code == status

    for member_no in (9001, 9003, 9011):
        client = await browser(member_no)
        assert (await client.get(ADDRESS)).status_code == 403
        assert (await become(client, 9002)).status_code == 403
        me = (await client.get("/api/me")).json()
        assert (me["member_no"], me["may_impersonate"]) == (member_no, False)


async def test_only_members_of_the_group_can_be_chosen(browser):
    client = await browser(9005)
    assert (await become(client, 9999)).status_code == 404
    me = (await client.get("/api/me")).json()
    assert (me["member_no"], me["may_impersonate"]) == (9005, True)


async def test_the_list_says_who_people_are(browser):
    targets = {target["member_no"]: target for target in (await (await browser(9005)).get(ADDRESS)).json()}
    assert targets[9002] == {
        "member_no": 9002,
        "name": "Omar Skogsmo",
        "troop": "Uggleflocken",
        "roles_in": ["Uggleflocken", "Vargflocken"],
        "home_group": None,
        "roles": [],
    }
    assert targets[9041]["troop"] is None


async def test_signing_out_leaves_nothing_behind(browser):
    client = await browser(9005)
    await become(client, 9011)
    await client.post("/auth/logout")
    assert (await client.get("/api/me")).status_code == 401
    assert (await client.delete(ADDRESS)).status_code == 401


@pytest.mark.parametrize("change", [{"ALLOW_IMPERSONATION": False}, {"IMPERSONATOR_ROLES": ["webmaster"]}])
async def test_losing_the_right_ends_those_under_way(browser, app, settings, change):
    client, untouched = await browser(9005), await browser(9005)
    await become(client, 9001)
    app.state.settings = settings.model_copy(update=change)
    assert (await client.get("/api/me")).status_code == 401
    assert (await untouched.get("/api/me")).status_code == 200


@pytest.mark.parametrize("change", [{"DEMO": False}, {"IMPERSONATOR_ROLES": ""}])
def test_refused_with_real_information_or_without_roles(settings, change):
    with pytest.raises(ValidationError, match="ALLOW_IMPERSONATION needs"):
        Settings(_env_file=None, **settings.model_dump() | change)
