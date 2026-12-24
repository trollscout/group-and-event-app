"""The access rules in docs/project-brief.md, checked through the API."""

from pathlib import Path

import pytest

from core.server.auth import AccessLogger
from core.testing.plugin import with_email_login

# A form of the tests' own, so that nobody breaks them by changing a question. Answers to it follow.
CONTENT = Path(__file__).parent / "content"
SWIMS = {"swims": True}
ANSWERS = {"special_diet": "ja", "allergies": ["nuts"], "diet_details": "Allergisk mot jordnötter"} | SWIMS
NOTHING = {"special_diet": "nej"} | SWIMS


@pytest.fixture
def settings(settings):
    return settings.model_copy(update={"MODULES": ["food_health"], "CONTENT_DIR": CONTENT})


async def fill_in(browser, member_no: int, answers: dict = ANSWERS) -> None:
    client = await browser(member_no)
    address = f"/api/food_health/members/{member_no}"
    answer = (await client.get(address)).json()["answer"]
    response = await client.put(address, json={"answers": answers, "based_on": answer and answer["updated_at"]})
    assert response.status_code == 204


async def answer_of(client, member_no: int = 9011) -> dict | None:
    return (await client.get(f"/api/food_health/members/{member_no}")).json()["answer"]


async def remove(client, member_no: int, based_on: str):
    return await client.delete(f"/api/food_health/members/{member_no}", params={"based_on": based_on})


async def test_member_fills_in_and_reads_their_own(browser):
    client = await browser(9011)
    assert (await answer_of(client)) is None
    await fill_in(browser, 9011, {"special_diet": "ja", "diet_details": "  Inga nötter "} | SWIMS)
    answer = await answer_of(client)
    assert answer["answers"] == {"special_diet": "ja", "diet_details": "Inga nötter"} | SWIMS


async def test_nothing_to_report_is_an_answer(browser):
    await fill_in(browser, 9011, NOTHING)
    assert (await answer_of(await browser(9011)))["answers"] == NOTHING


async def test_answers_that_do_not_fit_the_form_are_refused(browser, db):
    client = await browser(9011)
    body = {"answers": {"diet_details": "Inga nötter"} | SWIMS, "based_on": None}
    response = await client.put("/api/food_health/members/9011", json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == [{"question": "special_diet", "problem": "required"}]
    assert (await answer_of(client)) is None
    assert await (await db.execute("SELECT * FROM access_log")).fetchall() == []


async def test_answers_to_questions_not_shown_are_not_kept(browser):
    await fill_in(browser, 9011, NOTHING | {"diet_details": "Inga nötter"})
    assert (await answer_of(await browser(9011)))["answers"] == NOTHING


async def test_the_form_is_for_everyone_signed_in_and_reading_it_is_not_recorded(browser, db):
    form = (await (await browser(9012)).get("/api/food_health/form")).json()
    assert form["id"] == "food_health"
    # A checkbox here and a choice in the module's example, so this is the form that answers are checked against.
    assert form["sections"][2]["items"][0]["type"] == "checkbox"
    assert await (await db.execute("SELECT * FROM access_log")).fetchall() == []


class TestWithoutAFormOfTheGroup:
    @pytest.fixture
    def settings(self, settings):
        return settings.model_copy(update={"CONTENT_DIR": None})

    async def test_the_modules_example_is_used(self, browser):
        form = (await (await browser(9012)).get("/api/food_health/form")).json()
        assert form["sections"][2]["items"][0]["type"] == "choice"


async def test_leader_reads_their_own_troop(browser):
    await fill_in(browser, 9011)
    troop = (await (await browser(9001)).get("/api/food_health/troops/101")).json()
    answers = {scout["member_no"]: scout["answer"] for scout in troop["scouts"]}
    assert troop["name"] == "Bävrarna"
    assert answers[9011]["answers"] == ANSWERS
    assert answers[9012] is None
    assert 9001 not in answers


@pytest.mark.parametrize(
    "viewer",
    [
        pytest.param(9012, id="another scout in the troop"),
        pytest.param(9002, id="leader of another troop"),
        pytest.param(9003, id="medlemsregistrerare in the troop"),
    ],
)
async def test_others_cannot_read_a_scout(browser, viewer):
    await fill_in(browser, 9011)
    client = await browser(viewer)
    assert (await client.get("/api/food_health/members/9011")).status_code == 404
    assert (await client.get("/api/food_health/troops/101")).status_code == 404


async def test_assisterande_ledare_cannot_read_their_troop(browser):
    await fill_in(browser, 9031)
    assert (await (await browser(9002)).get("/api/food_health/troops/103")).status_code == 200
    client = await browser(9006)
    assert (await client.get("/api/food_health/members/9031")).status_code == 404
    assert (await client.get("/api/food_health/troops/103")).status_code == 404


async def test_leaders_cannot_read_each_other(browser):
    await fill_in(browser, 9001)
    assert (await (await browser(9004)).get("/api/food_health/members/9001")).status_code == 404


async def test_a_troop_list_leaves_out_its_other_leaders(browser):
    """Lina belongs to Bävrarna and leads it. Ravi also leads it, so he must not get her answer."""
    await fill_in(browser, 9001)
    await fill_in(browser, 9011)
    troop = (await (await browser(9004)).get("/api/food_health/troops/101")).json()
    shown = {scout["member_no"] for scout in troop["scouts"]}
    assert 9011 in shown
    assert 9001 not in shown


async def test_refusal_does_not_reveal_who_is_a_member(browser):
    client = await browser(9012)
    hidden, missing = [await client.get(f"/api/food_health/members/{no}") for no in (9011, 12345)]
    assert (hidden.status_code, hidden.json()) == (missing.status_code, missing.json())


async def test_leader_reads_but_does_not_change(browser):
    response = await (await browser(9001)).put(
        "/api/food_health/members/9011", json={"answers": NOTHING, "based_on": None}
    )
    assert response.status_code == 403
    response = await (await browser(9002)).put(
        "/api/food_health/members/9011", json={"answers": NOTHING, "based_on": None}
    )
    assert response.status_code == 404


async def test_answers_are_encrypted_in_the_database(browser, db):
    await fill_in(browser, 9011)
    (stored,) = await (await db.execute("SELECT answers_encrypted FROM food_health_answer")).fetchone()
    # A question id, since JSON escapes å, ä and ö and a Swedish word would be missing even unencrypted.
    assert b"special_diet" not in stored


async def test_every_read_and_change_is_recorded(browser, db):
    await fill_in(browser, 9011)
    await (await browser(9001)).get("/api/food_health/troops/101")
    await (await browser(9002)).get("/api/food_health/members/9011")  # refused, so nothing was read
    rows = await db.execute("SELECT actor, action, module, subject FROM access_log ORDER BY id")
    assert await rows.fetchall() == [(9011, "change", "food_health", 9011), (9001, "read", "food_health", 9011)]


async def test_nothing_is_recorded_when_the_access_log_is_off(app, browser, db):
    app.state.access_log = AccessLogger(on=False)
    await fill_in(browser, 9011)
    await (await browser(9001)).get("/api/food_health/troops/101")
    assert await (await db.execute("SELECT * FROM access_log")).fetchall() == []


async def test_nothing_without_signing_in(browser):
    client = await browser()
    for path in (
        "/api/food_health/members/9011",
        "/api/food_health/troops",
        "/api/food_health/troops/101",
        "/api/food_health/form",
    ):
        assert (await client.get(path)).status_code == 401
    assert (
        await client.put("/api/food_health/members/9011", json={"answers": NOTHING, "based_on": None})
    ).status_code == 401
    assert (await remove(client, 9011, "2027-01-01T12:00:00Z")).status_code == 401


@pytest.mark.parametrize(
    ("viewer", "troops"),
    [
        pytest.param(9002, ["Uggleflocken", "Vargflocken"], id="avdelningsledare and vice"),
        pytest.param(9004, ["Bävrarna"], id="ledare in a troop they do not belong to"),
        pytest.param(9006, [], id="assisterande ledare"),
        pytest.param(9003, [], id="medlemsregistrerare"),
        pytest.param(9011, [], id="scout"),
    ],
)
async def test_the_troops_a_leader_may_read_are_listed(browser, viewer, troops):
    client = await browser(viewer)
    assert [troop["name"] for troop in (await client.get("/api/food_health/troops")).json()] == troops
    assert (await client.get("/api/menu")).json() == [
        {"name": "food_health", "path": "/food_health", "label": "Mat och hälsa"}
    ]


async def test_a_save_over_a_newer_answer_is_refused(browser):
    """Both guardians open the form, and the second one to save would otherwise undo the first."""
    first, second = await browser(9011), await browser(9011)
    await fill_in(browser, 9011, NOTHING)
    opened = [(await answer_of(client)) for client in (first, second)]
    based_on = opened[0]["updated_at"]

    body = {"answers": ANSWERS, "based_on": based_on}
    assert (await first.put("/api/food_health/members/9011", json=body)).status_code == 204
    response = await second.put("/api/food_health/members/9011", json={"answers": NOTHING, "based_on": based_on})
    assert (response.status_code, response.json()["detail"]) == (409, "changed_since")
    answer = await answer_of(second)
    assert answer["answers"] == ANSWERS

    body = {"answers": NOTHING, "based_on": answer["updated_at"]}
    assert (await second.put("/api/food_health/members/9011", json=body)).status_code == 204


async def test_a_first_answer_over_one_saved_meanwhile_is_refused(browser):
    client = await browser(9011)
    await fill_in(browser, 9011)
    response = await client.put("/api/food_health/members/9011", json={"answers": NOTHING, "based_on": None})
    assert response.status_code == 409


async def test_health_answers_are_kept_only_by_those_asked_for_them(browser):
    health = {"medication": "ja", "medication_details": "Astmamedicin"}
    await fill_in(browser, 9011, NOTHING | health)
    client = await browser(9011)
    assert (await answer_of(client))["answers"] == NOTHING
    answer = await answer_of(client)
    body = {"answers": NOTHING | {"health_consent": "ja"} | health, "based_on": answer["updated_at"]}
    assert (await client.put("/api/food_health/members/9011", json=body)).status_code == 204
    kept = (await answer_of(client))["answers"]
    assert kept == NOTHING | {"health_consent": "ja"} | health


async def test_a_member_removes_all_their_answers(browser, db):
    await fill_in(browser, 9011)
    client = await browser(9011)
    answer = await answer_of(client)
    assert (await remove(client, 9011, answer["updated_at"])).status_code == 204
    assert (await answer_of(client)) is None
    assert await (await db.execute("SELECT * FROM food_health_answer")).fetchall() == []
    troop = (await (await browser(9001)).get("/api/food_health/troops/101")).json()
    assert {scout["member_no"]: scout["answer"] for scout in troop["scouts"]}[9011] is None
    rows = await db.execute("SELECT actor, action, subject FROM access_log ORDER BY id")
    assert (await rows.fetchall())[2] == (9011, "change", 9011)


async def test_answers_changed_after_they_were_shown_are_not_removed(browser):
    await fill_in(browser, 9011, NOTHING)
    client = await browser(9011)
    shown = (await answer_of(client))["updated_at"]
    await fill_in(browser, 9011)
    response = await remove(client, 9011, shown)
    assert (response.status_code, response.json()["detail"]) == (409, "changed_since")
    assert (await answer_of(client))["answers"] == ANSWERS


@pytest.mark.parametrize(
    ("viewer", "status"),
    [
        pytest.param(9001, 403, id="leader of the troop"),
        pytest.param(9002, 404, id="leader of another troop"),
        pytest.param(9012, 404, id="another scout in the troop"),
    ],
)
async def test_nobody_else_removes_a_members_answers(browser, viewer, status):
    await fill_in(browser, 9011)
    answer = await answer_of(await browser(9011))
    assert (await remove(await browser(viewer), 9011, answer["updated_at"])).status_code == status
    assert (await answer_of(await browser(9011))) is not None


class TestByEmail:
    """Signed in by email, everyone reaches only their own (docs/email-login.md, rule 12)."""

    @pytest.fixture
    def settings(self, settings, mail_relay):
        return with_email_login(settings, mail_relay)

    async def test_a_leader_signed_in_by_email_sees_only_their_own(self, browser, by_email):
        await fill_in(browser, 9011)
        client = await by_email("9001", "lina.ledarsson@example.org")
        assert (await client.get("/api/food_health/troops/101")).status_code == 404
        assert (await client.get("/api/food_health/members/9011")).status_code == 404
        assert (await client.get("/api/food_health/members/9001")).status_code == 200
        assert (await client.get("/api/food_health/troops")).json() == []
        assert (await client.get("/api/me")).json()["more_with_scoutid"] is True

    async def test_a_scout_signed_in_by_email_misses_nothing(self, by_email):
        client = await by_email("9011", "johan.ek@example.org")
        assert (await client.get("/api/me")).json()["more_with_scoutid"] is False

    async def test_the_answer_and_the_log_say_which_address_was_used(self, by_email, db):
        client = await by_email("9011", "johan.ek@example.org")
        body = {"answers": ANSWERS, "based_on": None}
        assert (await client.put("/api/food_health/members/9011", json=body)).status_code == 204
        answer = await answer_of(client)
        assert (answer["updated_with"], answer["updated_address_field"]) == ("email", "guardian_2")
        rows = await db.execute("SELECT actor, action, signed_in_with, address_field FROM access_log ORDER BY id")
        assert await rows.fetchall() == [
            (9011, "change", "email", "guardian_2"),
            (9011, "read", "email", "guardian_2"),
        ]


class TestWithTheWaitingList:
    @pytest.fixture
    def settings(self, settings):
        return settings.model_copy(update={"SCOUTNET_WAITING_LIST": True})

    async def test_they_fill_in_their_own(self, browser):
        await fill_in(browser, 9051)
        assert (await answer_of(await browser(9051), 9051))["answers"] == ANSWERS

    # A leader of one troop, a leader of two, and two without a troop, of whom the first has a group role.
    @pytest.mark.parametrize("viewer", [9001, 9002, 9005, 9041])
    async def test_nobody_else_can_read_them(self, browser, viewer):
        await fill_in(browser, 9051)
        client = await browser(viewer)
        assert (await client.get("/api/food_health/members/9051")).status_code == 404

    async def test_they_cannot_read_others(self, browser):
        await fill_in(browser, 9011)
        client = await browser(9051)
        assert (await client.get("/api/food_health/members/9011")).status_code == 404
        assert (await client.get("/api/food_health/troops")).json() == []
