"""Who may read what about a camp's participants."""

from datetime import timedelta

import pytest

from core.server import today
from core.testing.plugin import with_email_login
from modules.food_health.tests.test_food_health import SWIMS, fill_in, settings  # noqa: F401

LEADER, COMMITTEE = 9007, 9008
CAMPS = "/api/food_health/camps"
FOOD = {"special_diet": "ja", "diet_details": "Inga nötter"}
EVERYTHING = FOOD | {"health_consent": "ja", "medication": "ja", "medication_details": "Astmamedicin"} | SWIMS


@pytest.fixture
def camp_with(add_camp, signed_up):
    """`await camp_with(9011)` makes a camp with Alva on it and returns its id."""

    async def make(*participants: int) -> int:
        signed_up(*participants)
        return await add_camp()

    return make


async def end(db, camp_id: int, days_ago: int) -> None:
    ended = today() - timedelta(days=days_ago)
    await db.execute("UPDATE camp SET starts_on = %s, ends_on = %s WHERE id = %s", (ended, ended, camp_id))


async def test_lageransvarig_reads_everything_about_the_participants_and_nobody_else(browser, camp_with):
    for member_no in (9011, 9022, 9031):
        await fill_in(browser, member_no, EVERYTHING)
    camp_id = await camp_with(9011, 9022, 9012)
    camp = (await (await browser(LEADER)).get(f"{CAMPS}/{camp_id}")).json()
    answers = {person["member_no"]: person["answer"] for person in camp["participants"]}
    assert set(answers) == {9011, 9022, 9012}
    assert answers[9011]["answers"] == answers[9022]["answers"] == EVERYTHING
    assert answers[9012] is None
    assert (camp["only_food"], camp["unknown"]) == (False, [])


async def test_lagerkommitte_reads_only_the_food_section(browser, camp_with):
    await fill_in(browser, 9011, EVERYTHING)
    camp_id = await camp_with(9011)
    response = await (await browser(COMMITTEE)).get(f"{CAMPS}/{camp_id}")
    camp = response.json()
    assert camp["participants"][0]["answer"]["answers"] == FOOD
    assert camp["only_food"] is True
    assert "Astmamedicin" not in response.text


async def test_leaders_who_take_part_are_read_too(browser, camp_with):
    await fill_in(browser, 9001, EVERYTHING)
    camp_id = await camp_with(9001)
    camp = (await (await browser(LEADER)).get(f"{CAMPS}/{camp_id}")).json()
    assert camp["participants"][0]["answer"]["answers"] == EVERYTHING


@pytest.mark.parametrize(
    "viewer",
    [
        pytest.param(9011, id="a participant"),
        pytest.param(9001, id="the participant's own leader"),
        pytest.param(9005, id="another role in the group"),
        pytest.param(9003, id="lägeransvarig in another group"),
    ],
)
async def test_nobody_without_a_camp_role_reaches_a_camp(browser, camp_with, viewer):
    camp_id = await camp_with(9011)
    client = await browser(viewer)
    assert (await client.get(CAMPS)).json() == []
    assert (await client.get(f"{CAMPS}/{camp_id}")).status_code == 404


async def test_nothing_without_signing_in(browser, camp_with):
    camp_id = await camp_with(9011)
    client = await browser()
    assert (await client.get(CAMPS)).status_code == 401
    assert (await client.get(f"{CAMPS}/{camp_id}")).status_code == 401


async def test_a_camp_role_gives_no_access_outside_the_camp(browser, camp_with):
    await fill_in(browser, 9011, EVERYTHING)
    await camp_with(9011)
    for viewer in (LEADER, COMMITTEE):
        client = await browser(viewer)
        assert (await client.get("/api/food_health/members/9011")).status_code == 404
        assert (await client.get("/api/food_health/troops/101")).status_code == 404


async def test_a_camp_can_be_read_for_a_week_after_it_ends(browser, db, camp_with):
    camp_id = await camp_with(9011)
    client = await browser(LEADER)
    await end(db, camp_id, days_ago=7)
    assert (await client.get(f"{CAMPS}/{camp_id}")).status_code == 200
    await end(db, camp_id, days_ago=8)
    assert (await client.get(f"{CAMPS}/{camp_id}")).status_code == 404
    assert (await client.get(CAMPS)).json() == []


async def test_a_participant_who_is_not_in_scoutnet_is_told_of(browser, camp_with):
    camp_id = await camp_with(9011, 12345)
    camp = (await (await browser(LEADER)).get(f"{CAMPS}/{camp_id}")).json()
    assert [person["member_no"] for person in camp["participants"]] == [9011]
    assert (camp["unknown"], camp["unknown_in"]) == ([12345], "project")


async def test_reading_a_camp_is_recorded_for_each_answer_read(browser, db, camp_with):
    await fill_in(browser, 9011, EVERYTHING)
    camp_id = await camp_with(9011, 9012)
    await (await browser(COMMITTEE)).get(f"{CAMPS}/{camp_id}")
    await (await browser(9001)).get(f"{CAMPS}/{camp_id}")  # refused, so nothing was read
    rows = await db.execute("SELECT actor, action, module, subject FROM access_log ORDER BY id")
    assert (await rows.fetchall())[1:] == [(COMMITTEE, "read", "food_health", 9011)]


class TestTheWaitingList:
    @pytest.fixture
    def settings(self, settings):  # noqa: F811
        return settings.model_copy(update={"SCOUTNET_WAITING_LIST": True})

    async def test_they_are_read_only_once_they_take_part(self, browser, camp_with):
        await fill_in(browser, 9051, EVERYTHING)
        client = await browser(LEADER)
        assert "Hugo" not in (await client.get(f"{CAMPS}/{await camp_with(9011)}")).text
        camp = (await client.get(f"{CAMPS}/{await camp_with(9051)}")).json()
        assert camp["participants"][0]["answer"]["answers"] == EVERYTHING


class TestByEmail:
    @pytest.fixture
    def settings(self, settings, mail_relay):  # noqa: F811
        return with_email_login(settings, mail_relay)

    async def test_a_camp_role_needs_scoutid(self, browser, by_email, camp_with):
        camp_id = await camp_with(9011)
        client = await by_email("9007", "kaj.lagerstedt@example.org")
        assert (await client.get(CAMPS)).json() == []
        assert (await client.get(f"{CAMPS}/{camp_id}")).status_code == 404
        assert (await client.get("/api/me")).json()["more_with_scoutid"] is True
