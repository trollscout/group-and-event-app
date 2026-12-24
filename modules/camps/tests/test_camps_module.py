"""Who may manage camps, checked through the API."""

import pytest

from core.server import today
from core.testing.fakes.services import GOOGLE_ACCOUNT, PROJECT_KEY
from core.testing.plugin import FROM_PROJECT, FROM_SHEET, a_camp, with_email_login

LEADER = 9007


@pytest.fixture
def settings(settings, google_account):
    return settings.model_copy(update={"MODULES": ["camps"], "GOOGLE_SERVICE_ACCOUNT_FILE": google_account})


async def statuses(client, camp_id: int) -> set[int]:
    """What each route answers."""
    return {
        (await client.get("/api/camps")).status_code,
        (await client.post("/api/camps", json=a_camp())).status_code,
        (await client.put(f"/api/camps/{camp_id}", json=a_camp())).status_code,
        (await client.get(f"/api/camps/{camp_id}/participants")).status_code,
        (await client.delete(f"/api/camps/{camp_id}")).status_code,
    }


@pytest.mark.parametrize("source", [FROM_PROJECT, FROM_SHEET])
async def test_lageransvarig_manages_camps(browser, signed_up, source):
    signed_up(9011, 12345)
    client = await browser(LEADER)
    assert [entry["path"] for entry in (await client.get("/api/menu")).json()] == ["/camps"]
    response = await client.post("/api/camps", json=a_camp(source))
    assert response.status_code == 201
    camp_id = response.json()["camp_id"]
    found = (await client.get(f"/api/camps/{camp_id}/participants")).json()
    assert found["participants"] == [{"member_no": 9011, "name": "Alva Ek"}]
    assert found["unknown"] == [12345 if source is FROM_PROJECT else 3]

    changed = a_camp(source, name="Nytt namn")
    assert (await client.put(f"/api/camps/{camp_id}", json=changed)).status_code == 204
    listed = (await client.get("/api/camps")).json()
    assert [(camp["name"], camp["source"]) for camp in listed["camps"]] == [("Nytt namn", source)]
    assert listed["google_address"] == GOOGLE_ACCOUNT

    assert (await client.delete(f"/api/camps/{camp_id}")).status_code == 204
    assert (await client.get("/api/camps")).json()["camps"] == []


@pytest.mark.parametrize(
    "viewer",
    [
        pytest.param(9008, id="lägerkommitté"),
        pytest.param(9001, id="avdelningsledare"),
        pytest.param(9005, id="another role in the group"),
        pytest.param(9003, id="lägeransvarig in another group"),
        pytest.param(9011, id="scout"),
    ],
)
async def test_nobody_else_does(browser, add_camp, viewer):
    camp_id = await add_camp()
    client = await browser(viewer)
    assert await statuses(client, camp_id) == {403}
    assert (await client.get("/api/menu")).json() == []


async def test_nothing_without_signing_in(browser, add_camp):
    assert await statuses(await browser(), await add_camp()) == {401}


async def test_the_key_is_never_shown(browser, add_camp):
    await add_camp()
    assert PROJECT_KEY not in (await (await browser(LEADER)).get("/api/camps")).text


async def test_a_camp_that_is_over_can_be_removed_but_not_changed(browser, add_camp, db):
    camp_id = await add_camp()
    client = await browser(LEADER)
    await db.execute("UPDATE camp SET starts_on = %s, ends_on = %s", (today(), today()))
    assert (await client.put(f"/api/camps/{camp_id}", json=a_camp())).status_code == 204
    await db.execute("UPDATE camp SET starts_on = '2026-07-01', ends_on = '2026-07-08'")
    response = await client.put(f"/api/camps/{camp_id}", json=a_camp())
    assert (response.status_code, response.json()["detail"]) == (409, "camp_is_over")
    assert (await client.get("/api/camps")).json()["camps"][0]["may_change"] is False
    assert (await client.delete(f"/api/camps/{camp_id}")).status_code == 204


async def test_what_is_wrong_with_the_source_is_told(browser):
    client = await browser(LEADER)
    response = await client.post("/api/camps", json=a_camp(key=None))
    assert (response.status_code, response.json()["detail"]) == (422, "key_needed")
    camp_id = (await client.post("/api/camps", json=a_camp(key="wrong"))).json()["camp_id"]
    response = await client.get(f"/api/camps/{camp_id}/participants")
    assert (response.status_code, response.json()["detail"]) == (503, "refused")
    assert (await client.get("/api/camps/12345/participants")).status_code == 404


class TestByEmail:
    @pytest.fixture
    def settings(self, settings, mail_relay):
        return with_email_login(settings, mail_relay)

    async def test_managing_camps_needs_scoutid(self, by_email, add_camp):
        client = await by_email("9007", "kaj.lagerstedt@example.org")
        assert await statuses(client, await add_camp()) == {403}
        assert (await client.get("/api/me")).json()["more_with_scoutid"] is True
